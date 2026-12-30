# verification

cocotb testbenches and Icarus cross-checks. Recorded results are append-only
evidence.

## CI coverage (`.github/workflows/ci.yml`)

Every pull request and push to `main` runs `npm run check:ci`
(`scripts/check-ci.sh`) via GitHub Actions. On a clean `ubuntu-latest`
runner, CI installs pytest and Icarus Verilog, then runs
`uv tool install 'klayout-tools[functional-verification]'` to install
`klt` with its compatible cocotb dependency (`docs/environment-setup.md`
§§2–3). The suite runs both verification layers.

- Layer 1/3 (`verification/test_usbfs_model.py`, pytest) — protocol
  reference + packet builders.
- Layer 2 + RTL (`klt functional-verification` against every
  `verification/request-*.json`) — the cocotb/Icarus testbenches, one
  request per suite; each suite's request and command are given in its own
  section below. `scripts/check-ci.sh` globs `request-*.json`, so a new
  request file is picked up by CI with no edit to the script, and when
  `klt` is absent the runner's skip warning names that same glob — so no
  summary of the coverage needs a parallel edit.

**Not installed in CI, on purpose:** Yosys and the sky130A
PDK (`ciel enable`), the other two pieces of
`docs/environment-setup.md`'s full bootstrap. `npm run check:ci` never calls
`klt synthesize` — none of the `request-*.json` files drive a synthesis
request, and none of the RTL under test instantiates `sky130_fd_sc_hd`
cells — so the synthesis smoke test in `docs/environment-setup.md` §8 /
`docs/baseline.md` is out of scope for this CI job. If a future issue folds
a synthesis check into `npm run check:ci`, this job's toolchain bootstrap
will need those two steps added back in.

## Harness plumbing

- `test_utmi_stub.py` — cocotb testbench for `rtl/utmi_stub.v`, a trivial
  registered pass-through (not real UTMI protocol logic — see issue #3).
  Proves the digital verification/synthesis harness (cocotb + Icarus,
  Yosys against `sky130_fd_sc_hd`, both through `klt`) works end-to-end in
  this repo, copied from the working pattern in `2AMLogic/sky130-modexp`
  rather than invented fresh.
- `request-utmi_stub.json` — `klt functional-verification` request driving
  `test_utmi_stub.py` against `utmi_stub.v` via Icarus.

Run it with:

```bash
klt functional-verification verification/request-utmi_stub.json --format json
```

See `docs/environment-setup.md` for the toolchain setup this requires, and
`docs/baseline.md` for the synthesis cell-count measurement.

## `usbfs`: the behavioral ideal-transceiver model and FS protocol reference

`spec/usb2-phy.md` §7 sets the verification floor for this repo's current
milestone as a bit-exact UTMI-level cocotb suite checked **against a
behavioral ideal-transceiver stub that reproduces DP/DM-level signaling
without electrical simulation**. `usbfs/` (issue #10) is that stub, plus the
USB 2.0 full-speed (FS) protocol reference it's built on — a reusable Python
package, independent of any RTL, so the TX-path and RX-path RTL issues (#12,
#13) check against one shared reference instead of each writing their own
throwaway NRZI/stuffing helper.

**What it is:**

- **Layer 1 — protocol reference** (pure functions, no cocotb, no
  simulator): `usbfs/nrzi.py`, `usbfs/stuffing.py`, `usbfs/crc.py`,
  `usbfs/pid.py`, `usbfs/linestate.py`, `usbfs/timing.py`. NRZI encode/decode,
  bit stuffing/destuffing (including the stuff-bit-immediately-before-EOP
  edge case), CRC5/CRC16, SYNC pattern, PID encoding, J/K/SE0/SE1 line
  states, and the bit-timing model (including the non-ideality knobs)
  live here.
- **Layer 2 — DP/DM bus-functional model** (cocotb): `usbfs/transceiver.py`.
  `IdealTransceiver` drives a DP/DM pair at USB FS (12 Mbps)
  bit timing: SOP (SYNC), EOP, inter-packet delay, idle, reset (SE0 hold),
  and suspend (J hold) sequencing. `SplitReceiverTransceiver` drives the
  three receiver outputs of the pad-side receive interface -- `rxd` and the
  single-ended pair -- from one `LineState` sequence, with the pair
  displaced against `rxd` by a `ReceiverSkew` (issue #866).
- **Layer 3 — packet/traffic builders**: `usbfs/packets.py` (SYNC + PID +
  fields + CRC + EOP construction/parsing for token, data, and handshake
  packets) and `usbfs/scenarios.py` (the named stimulus scenarios and
  negative-control mutations below).
- **Golden fixtures**: `usbfs/golden.py` decodes the literal wire vectors in
  `golden/vectors.json` that more than one bench compares against.

**What it deliberately does *not* model** (§7's boundary, and CLAUDE.md's
scope-discipline rule): driver output resistance, rise/fall time, crossover
voltage, squelch thresholds, or any other electrical behavior. No cable, no
analog front end. The two adjustable knobs
(`usbfs.timing.TimingConfig.freq_offset_ppm` / `bit_jitter_ns`) are
*behavioral* timing perturbations, not electrical ones — a bounded per-bit
timing offset is in scope here; a slew rate is not. Both default to zero, so
the §7 "ideal transceiver" case is the default, and non-ideality is opt-in.

### Stimulus scenarios and negative controls

`usbfs/scenarios.py` builds named scenarios: a maximum-length (64-byte, FS
bulk max) payload, a maximum-length (1023-byte, FS isochronous max) payload
(added by issue #13, for the worst-case drift-accumulation window decision
record #9's RX-FIFO-depth derivation uses), a payload chosen to force a
bit-stuff immediately before EOP, an all-ones payload (maximum stuffing
density), an all-zeros payload (maximum NRZI transition density), a token
packet used as the base case for a corrupted-CRC negative control, and a
packet used as the base case for a truncated-packet negative control.

Every scenario is paired with a **negative control** — one of three
mutations (`flip_crc_bit`, `missing_stuff_bit`, `invert_nrzi_polarity`) or
`truncate` — demonstrated in `test_usbfs_model.py` to **fail** when applied
and to **pass** when it is not. A suite that cannot fail is not evidence.

### Seed convention

`usbfs.scenarios.RANDOM_SEED` (`20260807`) is the single recorded seed used
by every pseudo-random scenario in `scenarios.py` and every randomized
round-trip test in `test_usbfs_model.py` (`ROUND_TRIP_SAMPLE_COUNT = 500`
samples per property test). Re-running the suite is bit-exact reproducible;
changing the seed or sample count is a deliberate, reviewable edit, not
something that happens implicitly.

### Golden vectors

`golden/vectors.json` holds the known-answer vectors, each carrying its own
`provenance` field: either a citation into the USB 2.0 Spec Rev 2.0 (with
section number) or the CRC RevEng catalogue, or — where no published vector
was available in this environment — an explicit statement of how this repo
derived the value (e.g. `token_crc5_worked_example`, `stuff_before_eop_data_packet`,
both reproduced from first principles by helper functions the test suite
also exercises, not just hand-typed). The bit-stuffing vectors state the
count they open on (`start_run`): `bit_stuffing_six_ones` is the general
rule from zero, `bit_stuffing_sync_one_carried` the same rule from SYNC's
final `1`, and `wire_first_byte_ff_after_sync` its line states, which the
TX and RX benches both check the RTL against.

### Running it cold — Layer 1/3 (pytest, no simulator required)

```bash
cd verification
python3 -m pip install pytest   # if not already available
python3 -m pytest test_usbfs_model.py -v
```

This exercises Layers 1 and 3 only (`usbfs/transceiver.py`, the cocotb BFM,
is never imported by this file or by `usbfs/__init__.py`) — it runs
identically whether or not cocotb or a simulator is installed at all.

### Running it cold — Layer 2 (cocotb, through `klt`)

Layer 2 has no suite of its own: the wire-loopback suite that once tested
the model by itself compiled no RTL and was removed (#1001). The model is
exercised by the RTL suites that drive it — `test_usb_rx.py` (which turns
the frequency-offset knob on as well), `test_usb_rx_watchdog.py`,
`test_usb_utmi_top.py` and `test_usb_utmi_top_dp_recovery.py`, directly or
through `monitors.py` — each run by `klt functional-verification` against a
live simulator process, with its request and command in its own section
below. Install Icarus and `klt` with the `functional-verification` extra as
described in `docs/environment-setup.md` §§2–3, and run from the repo root.

## `test_usb_rx_cdc.py`: directed RX FIFO-full checks (issue #164)

Drives `rtl/usb_rx_cdc.v` directly so the write side can run back to back
while `clk_utmi` is stopped (the full receive path never presents that).

```bash
klt functional-verification verification/request-usb-rx-cdc.json --format json
```

It covers the registered `full_q` flag that replaced the combinational
`wr_en -> full -> wr_en` loop: fill to capacity with no overwrite (first 8
bytes survive, later offers are dropped), reset mid-fill clears `full_q`, and
the write side accepts bytes again after a full FIFO is drained.

It also sweeps the last received byte against `RxActive` (issue #1086): 96
clock phases by 15 gaps between the last write and the source level's fall,
with ordinary write-pointer capture and with the first synchronizer stage one
edge late (a digital model), plus two multi-byte packets in succession. A
link gated by `RxActive` must receive every byte, one interval per packet,
and each fall is bounded from above.

## `test_usb_rx_eop_boundary.py`: the last byte through the receive path (issue #1086)

One ACK through `rtl/usb_rx_path.v` with an 82 ns or a two-bit-time EOP SE0,
over 129 phase schedules, with ordinary and late capture. The PID must arrive
inside `RxActive`. The log reports how long after the SE0->J transition
`RxActive` falls (figures in DR-0001 Decision 3).

```bash
klt functional-verification verification/request-usb-rx-eop-boundary.json --format json
```

## `test_usb_rx.py`: the FS receive-path RTL suite (issue #13)

`rtl/usb_bit_sync.v` .. `rtl/usb_rx_cdc.v` (see `rtl/README.md`'s module
table), integrated as `rtl/usb_rx_path.v`, checked against `usbfs`'s
reference model with non-ideality knobs turned **on** — the point of issue
#13 is specifically the frequency-offset behavior, not just zero-offset
bit-exactness.

```bash
klt functional-verification verification/request-usb-rx.json --format json
```

What it covers (mapping to issue #13's acceptance criteria):

- **Bit-exact zero-offset reception** for every scenario in
  `usbfs.scenarios` (`test_zero_offset_*`), including the 1023-byte FS
  isochronous max-length payload (`usbfs.scenarios.max_length_isochronous_payload`,
  added by this issue).
- **Frequency-offset tolerance**: ±0.25% (2500 ppm) each endpoint alone
  (`test_offset_host_plus_quarter_percent` / `_minus_quarter_percent`), and
  ±0.5% combined with host/device offset in opposite directions, both
  pairings (`test_offset_combined_half_percent_host_fast` /
  `_host_slow`) — against the max-length isochronous payload, per the
  decision record's own FIFO-depth worst-case window.
- **Offset sweep**: `test_offset_sweep_finds_first_failure` locates the
  design's actual first-failing combined offset (measured well beyond the
  required ±0.5% bound); see `docs/bit-sync-budget.md` for the full
  derivation and the measured result.
- **SOP lock from all 12 oversampling phases**
  (`test_sop_lock_all_oversample_phases`). That test moves the packet's
  start across one `clk_144` period counted from reset, which leaves the
  cycle the first SYNC transition is detected in where it was: the phase
  counter is anchored at reset and again at the last transition before the
  packet.
- **A packet's start at every sampler phase** (issue #1000)
  (`test_packet_start_at_every_sampler_phase`): two handshake packets, the
  second started after a gap stepped across one bit time in 96 steps of
  0.868 ns (an eighth of a `clk_144` period), the gap counted from the end
  of the first packet's EOP, one bit time after the transition that last
  anchored the counter. Each packet must come back with its byte and no
  `RxError` at every step. Before the fix a centre sample that fell in the
  cycle the first SYNC transition was detected took the new level there and
  the re-anchored counter took the same cell again: the first SYNC bit
  decoded as a transition and then as no transition, SYNC never matched,
  and the packet vanished without `RxActive` or `RxError` -- 14 of the 96
  gaps in this bench (seven where the second packet was lost, three the
  first, four both). The same test runs on the 4x schedule through
  `request-usb-rx-4x.json` below.
- **Bit-stuff violation -> `RxError`, no silent corruption**
  (`test_bit_stuff_violation_asserts_rxerror`, paired with a negative
  control, `test_no_bit_stuff_violation_on_clean_all_ones`).
- **After an abort the SYNC search waits** (issue #1020). A bit-stuff
  violation drops `RxActive` while the transmitter is still sending the
  packet, and the framer searched the remainder for SYNC as it searches
  idle: seven zeros closed by a one in it raised a second `RxActive` no
  transmitter started, and where an EOP followed, the tail reached the
  link as a second, error-free packet. `rtl/usb_rx_framer.v` now holds the
  search from an abort until an EOP on the line or sixteen bit times of
  idle J. Three tests, each driving the abandoned packet, its EOP, the
  two-bit-time minimum inter-packet gap and a legal packet, and requiring
  one `RxActive` interval, no byte after the abort and the next packet
  byte-exact with `RxError` clear
  (`test_abandoned_packet_is_not_searched_for_sync_before_its_eop`,
  `test_abandoned_packet_with_a_long_tail_is_not_searched_for_sync`,
  `test_packet_corrupted_in_one_bit_is_not_searched_for_sync`). Before the
  fix `RxActive` rose twice, five times and twice before the next packet.
  The first is the issue's own stimulus, `C3 FF 00 00 5A A5` sent
  unstuffed; the second repeats it four times, a tail with four SYNC-like
  sequences; the third is a conforming packet with one stuffed 0 flipped to
  a 1, whose fourteen bit times of J are the longest one corrupted bit
  makes and less than the sixteen that release the hold.
- **The destuffing count opens on SYNC's final `1`**
  (`spec/decision-records/0010`): the golden `wire_first_byte_ff_after_sync`
  cells (five K then four J after SYNC) and a longer stream come back as
  the bytes sent, SYNC's `1` counted and never delivered
  (`test_first_byte_ones_is_destuffed_from_the_sync_one`); a wire stuffed
  from a count of zero on the same bytes is a run of seven ones with
  SYNC's and asserts `RxError`
  (`test_run_of_seven_ones_with_the_sync_one_asserts_rxerror`); and the
  opening count is the same after a long idle, after an earlier packet
  that left the run non-zero, and alone
  (`test_sync_one_count_ignores_idle_and_earlier_packets`).
- **EOP detection / `RxActive` deassertion at the correct byte boundary**
  (`test_eop_deasserts_rxactive_at_correct_boundary`, paired with negative
  controls `test_eop_window_check_rejects_dropped_rxactive`): `RxActive`
  must form exactly one contiguous interval whose observed fall lands in
  the window bounded by the driven EOP's SE0-to-J transition and the EOP
  end plus the receive path's documented synchronization latency — a
  boundary independent of the monitored trace, which replaces the circular
  trailing-sum check issue #441 found there (a mid-packet drop and an
  early final drop both fail the check even with correct bytes).
- **`LineState` matches the driven sequence** (`test_linestate_matches_driven_sequence`,
  using a latency-agnostic de-duplicated-subsequence comparison — see the
  test file's module docstring for why an absolute-timestamp comparison
  would be too tight given the CDC latency involved).
- **Bus reset (sustained SE0) / suspend (sustained idle J) detection**
  (`test_bus_reset_detected_on_sustained_se0`, `test_suspend_detected_on_sustained_idle_j`).
- **A short EOP is received at every phase and rate** (issue #999)
  (`test_short_eop_is_received_over_all_phases_and_rate_tolerances`): USB
  2.0 lets a full-speed receiver see as little as 82 ns of SE0 in an EOP
  (TFEOPR, Table 7-9, "Must accept as valid EOP") where a transmitter
  sends 160 to 175 ns (TFEOPT), and the detector this issue replaces
  wanted SE0 at two bit strobes a bit time apart, so it missed every EOP
  shorter than about 125 ns and the packet ended as a bit-stuff
  violation. An SE0 of 82, 95, 110, 125, 140, 155, 170 or 175 ns ends the
  packet at each of the 12 oversampling phases, at nominal timing and at
  both ends of the ±2500 ppm rate tolerance (section 7.1.11) with host
  and device offset in opposite directions: 576 of 576 cases byte-exact,
  no `RxError`, no `BusReset`, `RxActive` down inside the EOP window. No
  phase is left out; the scenario's own packet locks the SYNC at each one
  first (#1000 is fixed).
- **A short EOP behind a displaced pair**
  (`test_short_eop_is_received_with_the_pair_displaced`): the same 82 ns
  EOP with the single-ended pair three `clk_144` cycles behind `rxd`
  (the window of `spec/decision-records/0018`) at every phase, with `rxd`
  holding its last level through the SE0, reading it as K and reading it
  as J -- 72 of 72 received the same way. The `rxd` transition that ends
  the SE0 then falls eight cycles into the run the pair shows, the least
  margin the detector's threshold has over an SE0 that must be accepted.
- **14 ns of SE0 at a transition is not an EOP** (issue #999)
  (`test_se0_of_14_ns_at_a_transition_is_not_an_eop`): both lines low for
  the full 14 ns of TFST (section 7.1.4.1: "Logic in the receiver must
  ensure that that this is not interpreted as an SE0") at every
  transition of a packet, at each of the 12 phases for two packets: the
  packet is received byte-exact, `RxActive` forms one interval inside the
  EOP window, and `BusReset` never asserts.

`verification/usbfs/timing.py`'s `TimingConfig` gained an
`allow_out_of_spec` escape hatch (default `False`, existing behavior
unchanged) used only by the offset sweep, which deliberately drives beyond
the physical USB FS tolerance to find where the design actually breaks —
see that parameter's docstring.

Since #866 the suite drives `rxd`, the differential receiver's output, as an
ideal copy of `dp` (`IdealTransceiver(drive_rxd=...)`), which is what a path
that recovered from `dp` always saw, so the expected values above are
unchanged. One test drives the single-ended pair displaced against `rxd`
instead:

- **The pad-side receive interface** (`spec/decision-records/0015`):
  `test_displaced_single_ended_edges_are_received_and_are_not_se0` drives
  a transition-every-bit packet with the pair displaced by the measured
  worst case of `sim/receiver-edge-skew` (11.03 / -5.19 / -2.96 / 13.48 ns)
  and then held both low for the full 14 ns of USB 2.0 section 7.1.4.1 at
  every transition; the packet is received byte-exact, `RxActive` forms one
  interval inside the EOP window, and `BusReset` never asserts.

## `test_usb_bit_sync.py`: the 4x falling-edge capture schedule (issue #841)

`rtl/usb_bit_sync.v` alone, elaborated with `FALLING_EDGE_CAPTURE = 1`
(the request's `parameters` block) on a 48 MHz reference — four cycles per
12 Mb/s bit. The default 12x path is not exercised here; `test_usb_rx.py`
above is its regression.

```bash
klt functional-verification verification/request-usb-bit-sync.json --format json
```

Expectations are edge-indexed. With `R0` the first rising edge whose first
synchronizer stage captures a transition and `F_k` the falling edge between
`R_k` and `R_{k+1}`, bit `j` (0 to 6) is the line level at `F_{R0 + 4j + 1}`
and is reported, with `bit_strobe`, for the cycle starting at
`R_{R0 + 4j + 4}`. The bench derives `R0` from when it drives each
transition and reads expected levels off the driven line at each falling
edge, never from a DUT internal.

The same bench runs a second time through the sampler's `rxd` path
(`RECOVER_FROM_RXD = 1`, issue #866), with `rxd` driven as an ideal copy of
`dp`, so the expected values are the same:

```bash
klt functional-verification verification/request-usb-bit-sync-rxd.json --format json
```

It shows the RXD synchronizers work under the falling-edge schedule; that
the sampler takes the data from `rxd` and not from `dp` is shown on the
144 MHz path, below. In that build the captured level is `rxd`'s, and
`bit_is_jk` stays the captured single-ended pair (the last test below).

- **No strobe until a transition** after reset, and none on a line that
  stays idle.
- **Seven captures on a stable line**, then no more, with the transition
  driven just before and just after a rising reference edge (the schedule
  moves out by one cycle for the latter).
- **Re-anchoring**: a later transition restarts the schedule, and a capture
  still in flight is reported with the level it took at its falling edge
  even though `dp_sync`/`dm_sync` have already changed; a transition that
  lands before the first capture has been taken drops that pending capture.
- **The capture in flight in the detection cycle** (issue #1000)
  (`test_edge_cycle_capture_is_dropped_once_it_holds_the_new_level`): with
  a transition two cycles after the anchor, the anchor's bit 0 is still in
  flight in the cycle the transition is detected in, and it took the level
  at `F_{R0 + 1}`. Driven before `R0 + 2`, the transition comes after that
  falling edge, the capture holds K and is reported (the test above);
  driven just after `R_(R0 + 1)`, it comes before it, the capture already
  holds J, and reporting it beside the re-anchored schedule's own first
  capture would sample the new cell twice, so it is dropped. On the unfixed
  sampler the strobes landed two cycles apart, both J.
- **EOP reconstruction**: SE0, SE0, J after a J and after a K (K to SE0
  toggles no dp, so the running schedule samples it), and all of J, K, SE0
  and SE1 recovered as `{bit_level, bit_level ^ bit_is_jk}`.
- **The J/K qualification is the single-ended pair, not `rxd`**
  (`test_jk_qualification_is_the_single_ended_pair_not_rxd`): SE1 after a K
  and SE0 after a J (and the two other pairings), driven one cell into a
  running schedule with `rxd` held at the level of the J or K before it,
  which is what a differential receiver with hysteresis does where D+ and
  D- are equal. Every strobe carries `bit_is_jk` equal to the captured
  `dp ^ dm`, so each equal-state cell reads 0; `rxd` is read back at each
  capture. Written against the `rxd` build, where the captured level is
  `rxd`'s and `rxd ^ dm` would have called two of the four cases a data
  cell; on the `dp` build the invariant is checked alone, since `dp` is
  the anchor there and two of the transitions re-anchor on it.

### The 4x schedule through the receive path (issue #1000)

`usb_rx_path` built with `FALLING_EDGE_CAPTURE = 1`, so the whole receive
path runs the 4x schedule on a 48 MHz `clk_144`, and the packet-start sweep
of `test_usb_rx.py` runs on it alone:

```bash
klt functional-verification verification/request-usb-rx-4x.json --format json
```

Result: all 96 gaps received. The issue's own 4x check had found the
schedule clean; this bench did not. The cause was the capture in flight in
the detection cycle (the last test above), which the first SYNC transition
can meet while the schedule is still running from the previous packet's
EOP: when the transition fell in the first half of the cycle before its
`R0` and the old schedule had a capture in the detection cycle, that
capture already held the new level and was reported two cycles before the
re-anchored one. On the sampler as #1000 found it, 11 of the 96 gaps lost
the second packet that way, and the 12x fix alone did not move that
number.

### A short EOP on the 4x schedule, and the two negative controls (issue #999)

The EOP tests above have three more requests. CI globs them like the rest
(`scripts/check-ci.sh`) and runs them one at a time, as a local run should:
four requests started together in one checkout failed within seconds on
assertions each passes alone, all writing `verification/.klt/`. Runs that
must overlap take distinct `-o` directories.

```bash
klt functional-verification verification/request-usb-rx-eop-4x.json --format json
klt functional-verification verification/request-usb-rx-eop-strobe.json --format json
klt functional-verification verification/request-usb-rx-eop-single-sample.json --format json
```

- **`request-usb-rx-eop-4x.json`** builds the receive path on the 4x
  falling-edge capture schedule at 48 MHz as `request-usb-rx-4x.json`
  does, with the EOP's thresholds for that clock (`EOP_SE0_MIN_CYCLES = 3`,
  `EOP_SE0_QUIET_MIN_CYCLES = 2`: a cycle is 20.8 ns, 14 ns at most one
  cycle and 82 ns at least three). `test_usb_rx_4x.py` runs the short-EOP
  sweep and the 14 ns transition on it: 576 of 576 and 24 of 24.
- **`request-usb-rx-eop-strobe.json`** builds the detector issue #999
  retired (`EOP_STROBE_QUALIFY = 1`: the line at each bit strobe, SE0, SE0,
  J), as the negative control of the duration-qualified one.
  `test_usb_rx_eop_strobe.py` shows it receiving the transmitter's own EOP
  at all 24 cases and missing an SE0 of 82 ns and of 130 ns at all 24: the
  packet is not lost at SYNC, and it ends in `RxError` with the wrong
  bytes.
- **`request-usb-rx-eop-single-sample.json`** builds the duration-qualified
  detector with a threshold of one cycle, the control that accepts a
  single low sample. `test_usb_rx_eop_single_sample.py` shows it receiving
  the 82 ns EOP at every phase and cutting the packet at the 14 ns
  both-low of a K to J transition at every phase, `RxActive` falling
  before the EOP's own SE0 begins.

The three benches count `RxError` from the first sample `RxActive` is high
on: the framer holds `rx_error` from a packet that raised it until the next
SYNC locks, and each of these follows a packet that raised it.

### The missing-EOP watchdog (issue #1004)

A packet that never ends is abandoned `MAX_PACKET_CYCLES` clk_144 cycles
after SYNC, with `RxActive` low and `RxError` set. `test_usb_rx_watchdog.py`
drives it from two builds of the receive path:

```bash
klt functional-verification verification/request-usb-rx-watchdog.json --format json
klt functional-verification verification/request-usb-rx-watchdog-long.json --format json
```

- **`request-usb-rx-watchdog.json`** sets the limit to 2000 cycles. SYNC and
  a stream of zeros with no EOP makes `RxActive` fall, with `RxError`, one
  limit after SYNC while the line is still toggling; the 20 bytes received by
  then are the stream's and none follows. After idle, and with no reset, the
  next packet is received byte-exact with `RxError` clear. As a negative
  control, a data packet ending within ten bit times under the limit is
  received with no `RxError`.
- **`request-usb-rx-watchdog-long.json`** keeps the default limit, 200 000
  cycles, longer than the run: the same stream leaves `RxActive` high, so the
  timeout above is the watchdog's. It also asserts that the default exceeds
  the longest legal full-speed packet, 115 511 cycles with worst-case bit
  stuffing and rate offset (the arithmetic is in the module docstring).

Across the rest of the stream and the whole idle after it, `RxActive` rises
once and falls once, and no byte follows the fall (issue #1020). No EOP
ever comes here, so the SYNC search is held from the watchdog until sixteen
bit times of idle J; the test drives twenty before the next packet. Before
the hold the search locked on the stream's zeros closed by the first '1' of
the idle and raised a second, byte-less packet at 26 500 ns that ended in
`RxError`.

### Data-edge jitter (`test_usb_rx_jitter.py`, issue #1005)

```bash
klt functional-verification verification/request-usb-rx-jitter.json --format json
```

`usb_rx_path` at its default parameters, with each data transition written
at a chosen offset from the ideal bit grid (not `TimingConfig`'s random
`bit_jitter_ns`, which accumulates), `dp`/`dm` switching with `rxd`. The
USB 2.0 receiver jitter limits are quoted in the module docstring. Four
tests, each reading the `rxd` transitions back from the pin:

- 936 cases inside the limits (next-transition 18.5 and 20.83 ns, paired 9
  and 12 ns, 12 phases, both ends of +/-2500 ppm), each byte-exact with one
  `RxActive` interval and no `RxError`;
- the seven-bit stuffed run and the one-bit cells are driven both short and
  long;
- the bound sweep of one one-bit cell (result in
  `docs/bit-sync-budget.md`, section 9);
- the negative control: a 40 ns cell is lost at every phase.

It takes about three minutes. An ideal 144 MHz clock: no clock jitter or
gate delay.

## `test_usb_tx.py`: the FS transmit-path harness (issue #12)

The first real PHY RTL testbench in this repo (everything above is either
toolchain plumbing or the shared reference model). `test_usb_tx.py` drives
`rtl/usb_tx_serializer.v` (which instantiates `rtl/usb_tx_framer.v`,
`rtl/usb_bit_stuffer.v`, and `rtl/usb_nrzi_encoder.v` — see `rtl/README.md`)
through its UTMI TX handshake and checks the line-state driver interface
**bit-identically** against `usbfs.packets`/`usbfs.scenarios` — never
against a helper written inside the RTL testbench itself, so a passing
comparison only ever means "the RTL agrees with the independently-verified
reference," not "the RTL agrees with its own author."

**What it covers**, driven by every scenario in `usbfs.scenarios` plus
issue #12's own required edge cases:

- Bit-exact DP/DM output for the maximum-length FS bulk payload (64 bytes),
  the maximum-length FS isochronous payload (1023 bytes — added to the
  shared `usbfs.scenarios` library by issue #13, but still a scenario this
  suite's "every scenario in the library" criterion covers), the
  maximum-stuffing (all-ones) and maximum-transition (all-zeros)
  payloads, a token packet, and a truncated-packet base case.
- The stuff-bit-immediately-before-EOP edge case, asserted explicitly (not
  merely covered incidentally by a longer payload).
- The stuffing count opens on SYNC's final `1`
  (`spec/decision-records/0010`): a first byte of `0xFF` goes out as the
  golden `wire_first_byte_ff_after_sync` cells, five K then four J after
  SYNC, and not as the wire a count opening at zero produces
  (`test_first_byte_ones_continues_the_sync_one`); a first bit of `0`
  still resets the count (`test_first_bit_zero_still_resets_the_run`);
  and back-to-back packets each reopen it (`test_each_packet_reopens_the_run_on_its_own_sync`).
  These drive bare byte streams through `packets.build_byte_stream()` --
  no PID byte has more than four leading ones, so the PID-led scenarios
  above are identical on the wire under either opening count
  (`test_usbfs_model.py::test_pid_led_packets_are_invariant_to_the_sync_one`).
- `TxReady` back-pressure timing: a stimulus with one isolated, unambiguous
  mid-byte stuff bit, verifying the byte-request interval stretches by
  exactly one bit-time when (and only when) a stuff bit falls within that
  byte's own 8 bits. Deliberately avoids `all_ones_payload()` for this
  specific check — see the test's own docstring for why its dense,
  boundary-straddling stuffing pattern is a bad fit for a *per-byte*
  timing comparison (the content itself, including that exact pattern, is
  still fully bit-exact-verified by the payload test above).
- The bit-stuffing/NRZI bypass mode (`OpMode == 2'b10`, raw/transparent
  test mode).
- A negative control: `usbfs.scenarios.missing_stuff_bit()` (the same
  mutation `test_usbfs_model.py` uses) is demonstrated to disagree with the
  RTL's correct output, proving the suite's bit-exact comparison can
  actually fail, not just always pass.
- Bounded TX line-state capture (issue #475): the once-per-bit-time
  capture loop both TX-side suites use lives in `verification/monitors.py`
  (`collect_tx_line_states`, taking the serializer's clock explicitly).
  Both waits — for `tx_oe` to assert and for it to release — are bounded
  in clock cycles, with defaults sized from the longest packet the
  reference model defines (worst-case-stuffed 1023-byte FS isochronous
  max, with 2x headroom), so a driver that never enables or never
  releases fails with a diagnostic naming *which* wait expired instead of
  hanging the regression. The successive-ACK test exercises assertion and
  release on the final allowed edge. The stuck-high test checks that a
  five-cycle release limit expires during the first bit. The collector
  requires a positive integer number of clock cycles per bit.

Run it with:

```bash
klt functional-verification verification/request-usb-tx.json --format json
```

See `docs/baseline.md` for the measured synthesis result (cell count and
area) for this design.

## `test_usb_utmi_top.py`: the UTMI digital top, end to end (issue #52)

`rtl/usb_utmi_top.v` — the integration top that instantiates
`usb_tx_serializer.v` and `usb_rx_path.v` unmodified and adds the TX-side
30↔144 MHz CDC (`rtl/README.md` has the module table). This is the first
suite that drives **only the top's own ports**: the 30 MHz UTMI interface on
one side, the pad-side `rxd`/`dp`/`dm`/`tx_*` on the other, so the CDC and
both datapaths are exercised together. `rxd`, the differential receiver's
output, is driven as an ideal copy of `dp` everywhere except in the
pad-side receive interface tests below.

```bash
klt functional-verification verification/request-usb-utmi_top.json --format json
```

What it covers (41 tests; issue #52's acceptance criteria, then the
pad-side receive interface):

- **DP/DM loopback** (`test_loopback_*`): a packet is handed to the UTMI TX
  ports at 30 MHz, transmitted, wired back from `tx_dp`/`tx_dn` into
  `dp`/`dm`, and checked as it re-emerges on `RxValid`/`DataIn`. Three
  independent `usbfs` comparisons per packet — the transmitted line states
  equal `scenario.states`, `usbfs.packets.parse()` of them equals
  `scenario.fields`, and the received bytes equal the
  `usbfs.packets.raw_field_bits()` byte stream the link handed over —
  including the stuff-bit-before-EOP, all-ones and all-zeros payloads, a
  64-byte FS bulk-max payload, and a token packet.
- **RX-only and TX-only replays** (`test_rx_only_*` / `test_tx_only_*`) of
  the same scenario list `test_usb_rx.py` and `test_usb_tx.py` use, now
  through the top's ports (and hence through the CDC).
- **`OpMode` at the top's ports**: `2'b10` bit-stuffing/NRZI bypass
  (`test_opmode_bypass_at_top_ports`) and `2'b01` non-driving
  (`test_opmode_non_driving_at_top_ports`), plus the `SuspendM` driver gate
  (`test_suspendm_disables_the_line_drivers`) — each paired with a positive
  control on the identical stimulus, so a gate stuck permanently off could
  not pass.
- **CDC structure**: synchronizer depth of every 30→144 MHz crossing
  (`test_control_input_synchronizer_depth_is_two`,
  `test_txvalid_lags_dataout_by_the_skew_guard_flop`) and the one-byte-per-
  acknowledge property of the 144→30 MHz `TxReady` crossing
  (`test_txready_is_exactly_one_utmi_cycle_per_byte`).
- **`TxValid` rising as a packet ends** (issue #1069,
  `test_txvalid_rising_as_a_packet_ends_loses_no_byte`): the idle gap
  between two packets is swept across the end of the first one, at all 12
  alignments of the two clocks, for four first packets. Each run must send
  one merged packet or both packets whole, with one `TxReady` per byte.
- **A negative control**
  (`test_negative_control_over_advancing_link_corrupts_packet`): a link
  controller that advances more than one byte per acknowledge — exactly what
  a mis-designed `TxReady` crossing would cause — must produce a packet that
  does *not* match the reference.

Mutation-tested against the RTL (recorded here as evidence the suite can
fail, not just pass): replacing the toggle-based `TxReady` crossing with a
plain 2-flop level synchronizer fails the loopback and the one-byte-per-
acknowledge test; dropping the `TxValid` skew-guard flop, or collapsing a
control synchronizer to one flop, fails the corresponding depth test.

### The pad-side receive interface (issue #866, `spec/decision-records/0015`)

The receive path takes bit timing and the bit level from `rxd` (USB 2.0
section 7.1.4.1) and reads the single-ended pair for the J/K qualification
of each sampled cell, SE0 and EOP, bus reset, suspend and `LineState`. The
stimulus is `usbfs.transceiver.SplitReceiverTransceiver`: `rxd` switches at
the differential crossover, the pair switches a `ReceiverSkew` later or
earlier, and every test reads the driven writes back to prove the
displacement it asked for was applied. All port-level, so they also run on
the gate-level and SDF-annotated netlists (`flow/postlayout_verify_utmi_top.py`).

- **The pair alone recovers nothing**
  (`test_single_ended_pair_alone_recovers_nothing`): with `rxd` held at
  idle J a full packet on `dp`/`dm` produces no SOP, no byte and no error,
  while `LineState` reports the driven K and SE0; the same packet with
  `rxd` beside the pair is received byte-exact.
- **`rxd`'s level in SE0 is not relied on**
  (`test_rxd_level_in_se0_is_not_relied_on`): EOP after a J and after a K
  data cell, with `rxd` held through the SE0 pair, and with it reading K
  there so that it re-anchors the sampler on entry and on exit.
- **Displaced edges** (`test_displaced_edges_*`, seven cases): the four
  corners `docs/bit-sync-budget.md` section 7 names from
  `sim/receiver-edge-skew` and the per-direction extremes of its 20 ns /
  2.0 V stimulus, each on a transition-every-bit packet.
- **Both lines low at a transition is not an EOP**
  (`test_both_lines_low_at_a_transition_is_not_an_eop`): 14 ns, the
  TFST of section 7.1.4.1, at every transition.
- **The tolerated skew** (`test_single_ended_displacement_within_three_cycles_is_received`):
  each single-ended output one, two and three `clk_144` cycles from `rxd`,
  in five arrangements of the pair (`SKEW_TOLERANCE_CYCLES = 3`).

## `test_usb_utmi_top_dp_recovery.py`: the negative control of the receive interface (issue #866)

The top built with `RECOVER_FROM_RXD = 0`, the configuration
`spec/decision-records/0015` retires (bit timing and the bit level from
the single-ended `dp`). Two tests that pass exactly when it shows what that
configuration does, so the tests above cannot pass for a reason other than
their `rxd` input:

- a packet on `dp`/`dm` alone, `rxd` idle, **is** received;
- the pair at the tolerated skew (three cycles, D+ falling late and rising
  early, D- early) is **not** received -- at the measured skew this
  configuration also receives in RTL simulation; the difference there is
  the margin `docs/bit-sync-budget.md` section 8 derives.

```bash
klt functional-verification verification/request-usb-utmi_top-dp-recovery.json --format json
```

Each is paired with a positive control on the zero-displacement packet,
which that build must receive.
