# 0010: The bit-stuffing count opens on SYNC's final 1

- **Status**: proposed
- **Date**: 2026-12-20
- **Decided by**: Builder agent, issue #846 (the request is the
  `sg13g2-usb2-phy` consumer's). This record follows the usual ratification
  path — two reviews, then the operator — and is **not** self-ratified by
  the PR that adds it.
- **Related**: #846,
  `0002-shared-protocol-rtl-master-and-interfaces.md` (Decision 2 names
  the two modules this changes vendorable-shared; Decision 3 fixes their
  canonical interfaces, which this record leaves byte-for-byte as they
  are; Decision 6 is the consumer contract the re-pin below follows),
  `rtl/usb_bit_stuffer.v`, `rtl/usb_bit_destuffer.v`,
  `verification/usbfs/stuffing.py`, `verification/usbfs/packets.py`

## Context

The shared bit stuffer and destuffer (DR-0002 Decision 2) opened every
packet's consecutive-ones count at zero. Verified at `origin/main`
`ff94564e` (2026-12-20): `rtl/usb_bit_stuffer.v`'s `sof` branch did
`run <= bit_in ? 3'd1 : 3'd0`, `rtl/usb_bit_destuffer.v` held `ones_run`
at `3'd0` while `enable` was low, and `verification/usbfs/stuffing.py`
opened `run = 0` on the bit list it was given while `packets.py` stuffed
only the post-SYNC fields. The two module headers said so ("reset the
consecutive-ones run counter", "start each packet's run counter fresh at
0, not carrying over any count from SYNC").

SYNC is not neutral to that count. The two §7.1.9 statements this repo
already records are that a zero is inserted after every six consecutive
ones (`verification/golden/vectors.json`, `bit_stuffing_six_ones`) and
that SYNC's NRZI field is `KJKJKJKK` (`nrzi_sync`), whose data is
`0000 0001`: the field ends on a `1`. Issue #846 reads the section as
starting the count at SYNC, so the run the first post-SYNC bit continues
is already at one. This record adds no quotation of its own beyond those
two; whether the section says so in words is the reviewers' reading to
make, and the request, the curation and the Champion review all take it
that way.

For a post-SYNC stream beginning `0xFF`, a transmitter that starts at zero
inserts the stuffed zero after six payload ones. With the final SYNC one,
the wire carries seven consecutive ones. In cocotb, the old receive path
also started at zero and delivered `FF 00` from that wire. When the
transmitter counted the final SYNC one, it inserted the stuffed zero after
five payload ones, and the old receive path decoded the same transmitted
bytes as `DF 01`. Both runs kept `RxError` low.

## Decision

The count opens at one, in the shared modules and in the reference model
that checks them. Port lists are unchanged (DR-0002 Decision 3).

1. **TX** (`rtl/usb_bit_stuffer.v`): the `sof` pulse marks the first
   post-SYNC bit; its branch now reads `run <= bit_in ? 3'd2 : 3'd0`. A
   first bit of `1` continues SYNC's run, a first bit of `0` resets it.
   `stuff_pending_after` is unchanged: with `sof` and a `1` the run after
   the bit is 2, never 5, so no lookahead is possible there.
2. **RX** (`rtl/usb_bit_destuffer.v`): while `enable` is low the run is
   held at `3'd1` (and resets to it), so every packet's count opens at
   one on SOP lock. The `!enable` pass-through is unchanged: the SYNC bits
   are never enabled, SYNC's final `1` is counted and not forwarded.
   Idle length contributes nothing, because the hold is re-applied every
   unlocked cycle; an earlier packet's run cannot carry into the next.
   `rx_active` rises two `clk_144` cycles after the final SYNC bit's
   `data_strobe` and the next `data_strobe` is a recovered bit period
   later, so the opening value is in place before the first post-SYNC bit
   is counted.
3. **Model**: `stuffing.stuff()` and `stuffing.destuff()` take a `run`
   opening count (an integer 0..5, default 0, so both stay the general
   rule on any stream). `packets.SYNC_RUN` is 1 and
   `packets.stuff_field()` / `packets.destuff_field()` apply it;
   `packets.build()`, `packets.parse()`, the new `packets.build_byte_stream()`
   and `scenarios.flip_crc_bit()` / `find_stuff_before_eop_payload()` go
   through them. `packets.build_byte_stream()` is `build()` without the
   PID/fields/CRC structure: the reference for the byte-level codec the
   serializer and receive path frame when handed bytes directly.
4. **Golden vectors**: `bit_stuffing_sync_one_carried` (a first byte
   `0xFF` stuffed after five of its own ones) and
   `wire_first_byte_ff_after_sync` (its line states: five K, then four J
   after SYNC); `bit_stuffing_six_ones` gains `start_run: 0` so the
   opening count of every stuffing vector is stated.

**What this supersedes and extends.** It supersedes the "fresh at 0"
statements in the two module headers, which this change rewrites. It
extends DR-0002 Decision 3's description of `sof` as "the per-packet run
reset": the pulse is now a per-packet run reopen at one. The canonical
interfaces, DR-0001 and every other DR-0002 decision are untouched. It
**relaxes no row of `spec/usb2-phy.md`**: that spec names bit
stuffing/destuffing (§7) and states no opening count, so there is no row
to relax.

## Alternatives considered

- **A port or parameter selecting either count** — rejected in curation:
  the section has one count, and a switch keeps the zero opening
  reachable.
- **Counting SYNC's 1 in `usb_tx_framer.v` / `usb_rx_framer.v`** —
  rejected: the framers are architecture-bound and not shared (DR-0002
  Decisions 2 and 4); the request is for the shared modules, which is
  where the consumers' vectors look.
- **Keep the modules at zero and record the divergence on each
  consumer** — rejected: DR-0002 Decision 6 makes the consumers' spec the
  master's behaviour, so a known-wrong master is a defect here, not a
  consumer-side preference.

## Consequences

- **Where the change is visible.** The wire encoding first changes at five
  leading post-SYNC ones, when TX inserts a stuffed zero. If TX starts at
  zero and sends exactly five leading ones, the updated RX can discard the
  following data zero as stuffing while `RxError` stays low. A sixth
  leading payload one from that TX is the seventh consecutive one on the
  wire and asserts `RxError`.
- **Where it is not: every PID-led packet is unchanged on the wire.**
  Measured, not assumed: a PID byte is its 4-bit type then the type's
  complement, LSB-first, so it holds a `0` within its first five bits
  (the most leading ones any of the sixteen nibbles has is four) and the
  count is back to zero before it can reach six.
  `test_usbfs_model.py::test_pid_led_packets_are_invariant_to_the_sync_one`
  holds this, and it is why no standing scenario's line states moved and
  `stuff_before_eop_data_packet` stays at payload `0xF9`. A conformant
  receiver therefore reads this repo's PID-led packets as it did before;
  the correction is to the shared codec's contract, which is what the
  consumers vendor and check.
- **Verified by** (cocotb, Icarus 13.0): TX
  `test_first_byte_ones_continues_the_sync_one` (the golden wire, cell
  for cell, and not the zero-opened one),
  `test_first_bit_zero_still_resets_the_run`,
  `test_each_packet_reopens_the_run_on_its_own_sync`; RX
  `test_first_byte_ones_is_destuffed_from_the_sync_one`,
  `test_run_of_seven_ones_with_the_sync_one_asserts_rxerror`,
  `test_sync_one_count_ignores_idle_and_earlier_packets`. Each of the
  first-kind failed on the zero-opening RTL before the change and passes
  after. Not verified here: interoperation with any third-party USB
  device or host.
- **Compatibility with transmitters that start at zero.** In cocotb, the
  updated RX delivered only `1F` when that TX sent `1F 00` and kept
  `RxError` low. The final SYNC one and the five payload ones fill the
  receiver's count, so it consumes the next data zero as a stuffed bit.
  With six or more leading payload ones, the updated RX flags the
  seventh-one violation. Both ends need to count the final SYNC one to
  agree on the encoding of these streams.
- **The gate-level netlist changes**, so the standing synthesis, physical
  and post-layout records that pin the RTL hashes are re-minted with this
  change.
- **Consumers re-pin themselves.** `sg13g2-usb2-phy` vendors diverged
  copies of the two modules and re-pins to the merged commit; the gf180
  twin's byte-matching `reuse-check.py` will report these two files until
  it re-pins. That is the adaptation cost DR-0002 Decision 6 says a
  master-side change carries; this record is where it is recorded. This
  repo's `reuse.lock.json` pins siblings, not its own modules, and is
  unchanged.

This record introduces no numeric design target; the behaviour it decides
is verified by the testbenches named above.
