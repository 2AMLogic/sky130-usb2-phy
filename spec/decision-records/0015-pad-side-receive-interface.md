# 0015: The pad-side receive interface — `rxd` carries the data, the single-ended pair qualifies it

- **Status**: proposed
- **Date**: 2026-12-22
- **Decided by**: Builder agent, issue #866. This record follows the usual
  ratification path and is **not** self-ratified by the PR that adds it.
- **Related**: #866, #110 (single-ended receivers), #111 (differential
  receiver), #871 (edge skew between the three outputs),
  `0001-clocking-cdc-jitter-metric-and-pvt-envelope.md` (Decision 1's 12x
  hard-resync recovery; Decision 3's asynchronous pad inputs; Decision 4's
  port table), `0002-shared-protocol-rtl-master-and-interfaces.md` (Decision 4
  classifies `usb_bit_sync.v` as architecture-bound; the adaptation cost of an
  interface a consumer sees),
  `spec/usb2-phy.md` §6 differential-receiver rows and §7,
  `docs/bit-sync-budget.md` sections 7 and 8,
  `sim/receiver-edge-skew/records/20261221-193725-dbac1c8.md`,
  `rtl/usb_bit_sync.v`, `rtl/usb_rx_path.v`, `rtl/usb_utmi_top.v`,
  `verification/test_usb_utmi_top.py`.

## Context

The three receivers are ported in-tree and measured: the differential
receiver's leaf is `.subckt differential_receiver VDD VSS DP DM RXD`, with
`RXD = 1` for J (`design/README.md`), and the single-ended D+ and D-
receivers' are `se_receiver_dp VDD VSS DP RXDP` and `se_receiver_dm VDD VSS
DM RXDM`. Until this change the digital top took two pad-side inputs, `dp`
and `dm`, and recovered data from `dp`: `rtl/usb_bit_sync.v` re-anchored its
phase counter on every `dp` transition and sampled `dp` as the bit level.
The only leaf outputs that could feed `dp` and `dm` were the single-ended
receivers', so the assembled PHY would have accepted USB data through them
and the sensitivity and common-mode evidence of `spec/usb2-phy.md` §6 rows
6-09 and 6-10 would have described a leaf the data path never used.
`docs/porting-plan.md` and `design/README.md` both named the missing `RXD`
input as an integration item without an owner.

Two measurements make the matter concrete:

- **The receivers' thresholds are not the differential crossover.** A
  compliant driver crosses at 1.3 to 2.0 V (`spec/usb2-phy.md` §6, driver
  crossover row); the single-ended threshold is 1.2505 to 1.5136 V over the
  45 corners (`docs/porting-plan.md`, #110), and USB 2.0 lets it lie anywhere
  between 0.8 V and 2.0 V. At the slowest edge a D+ transition therefore
  crosses its single-ended threshold at a different instant from the
  differential crossing, early in one direction and late in the other.
- **It is measured.** `sim/receiver-edge-skew` (#871) drove the three
  receivers from one stimulus over 45 corners, at 4 ns and 20 ns edges and
  1.3 / 1.65 / 2.0 V crossovers: the single-ended outputs switch up to
  13.48 ns after `RXD` and up to 6.40 ns before it, read both high for up to
  16.44 ns and both low for up to 2.56 ns around a transition
  (`docs/bit-sync-budget.md` section 7). 13.48 ns is 1.9 cycles of 144 MHz.

## USB 2.0 basis

Quoted as read for issue #866 and re-read for its review, from usb.org's
`usb_20.pdf` (sha256 `d39698a33486c399124af92bd02e4f978fd9a836b5cf4e52e6e4633eb1d89f61`),
section 7.1.4.1, printed pages 139 to 140, on 2026-12-21. The text was not
re-read on the host this record was written on.

- "A differential input receiver must be used to accept the USB data
  signal", with the single-ended receivers "in addition".
- At a full-speed transition both lines may sit below VIH(min) for up to
  14 ns (TFST), and the receiver logic must ensure that this "is not
  interpreted as an SE0".

`spec/usb2-phy.md` §6 already rests its differential-receiver rows on that
section: sensitivity at |(D+) − (D−)| > 200 mV, common mode 0.8 to 2.5 V,
and the single-ended thresholds VIH > 2.0 V, VIL < 0.8 V "used for SE0/EOP
detection". The rows say what each receiver does; none says which one the
UTMI layer takes the data from. That is the gap this record fills.

## Decision (proposed)

The decision **extends** `spec/usb2-phy.md` §6's differential-receiver
block with the interface to the UTMI layer, and DR-0001 Decision 4's
pad-side interface of `usb_utmi_top`. It changes no ratified value and
DR-0001 Decision 1's recovery mechanism not at all: the same 12x
oversampling, the same hard resync on every transition, the same
`CENTER_PHASE`. Only the signal it tracks changes.

1. **Three pad-side inputs.** `usb_utmi_top` (and `usb_rx_path` inside it)
   takes `rxd`, the differential receiver's output (1 for J), beside `dp`
   and `dm`, the single-ended receivers' outputs. Each crosses through the
   2-flop synchronizer `usb_bit_sync.v` already gives the pad inputs
   (DR-0001 Decision 3: the pads are asynchronous to every local clock).
2. **`rxd` carries the data.** Every `rxd` transition is an NRZI transition
   and re-anchors the phase counter; each recovered cell is sampled at
   `rxd`'s level.
3. **The single-ended pair qualifies, and reports the bus state.** At the
   same sample, a cell counts as data only if `dp_sync != dm_sync`
   (`bit_is_jk`). SE0 and EOP (`usb_rx_framer.v`: two SE0 samples then a J
   sample), bus reset (SE0 for 2.5 us), suspend (J for 3 ms) and `LineState`
   are read from the pair, as §6 assigns them. None of them is the data.
4. **`rxd` in SE0 and SE1 is not relied on.** With D+ and D- equal the
   differential receiver defines no output. A cell sampled in either state
   has `bit_is_jk` 0 and is not decoded, and the sampler either re-anchors
   on an `rxd` toggle at an SE0 edge or free-runs to the same bit centres;
   both are verified.
5. **The skew the receive path tolerates.** Each single-ended output may
   switch up to three `clk_144` cycles (20.8 ns at 144 MHz) after `rxd`'s
   edge, and no earlier than three cycles before it. The RTL's own bounds,
   derived in `docs/bit-sync-budget.md` section 8, are six cycles late and
   five early; the record keeps three cycles in hand on the late side and
   two on the early side for what the RTL simulation does not model (clock
   jitter, metastability resolution, clock-tree delay). The measured maxima
   are 1.9 cycles late and 0.9 early; the 14 ns of section 7.1.4.1 is 2.0
   cycles.
6. **Not in this record.** The 3.3 V to 1.8 V level shifters for the three
   outputs, the pads, and the top-level floorplan. DR-0011's I/O timing
   budget lists the two pad-side inputs it was written against; it gains
   `rxd` as a third asynchronous exception in its own change.
7. **The shared sampler's default does not move.** `usb_bit_sync.v` takes
   the choice as a parameter, `RECOVER_FROM_RXD`, whose default (0) is the
   behaviour a consumer that reuses the module with the same ports already
   has: recover from `dp`. The Sky130 receive path sets 1. The parameter is
   recorded in `rtl/README.md` as DR-0002 requires for an interface a
   consumer sees.

## Alternatives considered

- **Keep recovering from `dp` and record that as the decision** — not
  chosen: section 7.1.4.1 requires the differential receiver, and the bit
  timing would move with the edge direction by the receivers' skew.
- **Connect `RXD` to `dp` and drop the single-ended receivers** — not
  chosen: SE0, EOP and bus-reset detection need both single-ended levels,
  and `LineState` is the raw pair (DR-0001 Decision 4).
- **Qualify each cell from `rxd` with a timeout, and no pair** — not
  chosen: SE0 is not a differential state; only the single-ended receivers
  see it.
- **Make `RECOVER_FROM_RXD = 1` the sampler's default** — not chosen: it
  changes the behaviour of a module a consumer reuses as it stands. At the
  default parameter the selects fold away and the sampler's netlist is what
  it was.
- **A second sampler module for `rxd`** — not chosen: two modules to keep
  in step for the sake of a parameter, and a larger interface change for
  the consumer than an added input it need not connect.
- **Leave the input for the assembly issue** — not chosen: the port list
  was being budgeted (#861) and the routed evidence re-minted (#859), so
  waiting would have cost a second pass over both.

## Consequences

- **The port list gains one input**, so the routed digital evidence is
  re-minted in the same change: the synthesis record (with DR-0009's
  netlist-delta disclosure), the six-corner physical records, the
  post-layout record, the item 1 and item 2 attestations and the pins.
- **DR-0011's table is one port short.** Its pad-side input row, its
  Decision 5 (`false_path_from: ["dp", "dm"]`), its count of first-stage
  capture pins and its `false_path` list name two inputs; `rxd` is a third
  of the same class, and one more unconstrained capture pin in every STA
  session until that record is revised. The timing verdicts do not change:
  the pad inputs were unconstrained before and are unconstrained now.
- **Every testbench that drives a receive path drives `rxd`.** The ideal
  transceiver drives it as a copy of `dp`, which is exactly what a path that
  recovered from `dp` always saw, so the existing suites keep their
  behaviour and their expected values.
- **What recovery from `rxd` buys, stated exactly.** In RTL simulation at
  the measured skew, a path that recovers from `dp` also receives the
  packet: the difference is margin, not a byte error. Recovering from `rxd`,
  the displacement never reaches the sampler, and the sampler keeps its full
  five-cycle margin before the next transition (34.7 ns, before the
  frequency-offset and jitter allocations). Recovering from `dp`, the
  difference between a falling and a rising edge's displacement comes
  straight out of that margin: 15.3 ns of it at the measured worst pair,
  and the packet is lost at three cycles each way, in the one arrangement
  of the pair that is J/K again before the next sample. Section 7.1.4.1
  and the two §6 rows are the reason for the change; the margin is what it
  buys.
- **For the consumer** of `usb_bit_sync.v`: an added input it need not
  connect, and no change in behaviour at the default parameter. Its next
  re-pin carries that, as `rtl/README.md` records.
- **If the operator rules for another tolerance** in clause 5: the
  tolerance is one constant in `verification/test_usb_utmi_top.py`
  (`SKEW_TOLERANCE_CYCLES`), the sweep that pins it, and this record's
  clause 5; no RTL changes.
- **Every claim here is a simulation claim.** The RTL was verified in
  Icarus: the displaced-edge, both-low, SE0-level and tolerance-sweep tests
  of `verification/test_usb_utmi_top.py`, the EOP-window and bus-reset
  checks of `verification/test_usb_rx.py`, and on the 4x falling-edge
  schedule of `usb_bit_sync.v` (`RECOVER_FROM_RXD = 1`,
  `verification/request-usb-bit-sync-rxd.json`) the check that a cell's J/K
  qualification is the captured single-ended pair whatever `rxd` reads
  while the line is SE0 or SE1, each reading its driven stimulus back to
  prove the displacement it asked for was applied. The negative
  control (`verification/request-usb-utmi_top-dp-recovery.json`) builds the
  `dp`-recovery configuration and shows the two properties that separate
  the configurations. The tolerance of clause 5 is a **design target** until
  the re-minted evidence runs the same port-level tests on the gate-level
  and SDF-annotated netlists at the nominal corner; nothing is measured in
  silicon, and the level shifters and interconnect between the receivers
  and these inputs are not in any of it.

### Follow-up to clause 3 (issue #1011)

The RX framer uses the single-ended pair for bus reset and the idle-J
interval that releases SYNC hold after an abort. Under the 2026-12-26
operator ruling the link times suspend from `LineState`. The PHY's
`SuspendM` input continues to control the line drivers.
