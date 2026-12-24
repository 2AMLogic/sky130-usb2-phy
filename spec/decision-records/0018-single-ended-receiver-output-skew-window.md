# 0018: A skew window for the single-ended receiver outputs, row 6-17 only

- **Status**: ratified (operator ruling, 2026-12-23, on #900, option `skew-window`)
- **Date**: 2026-12-24 (the window was ratified 2026-12-23)
- **Number**: filed as 0017, renumbered 0018 before merge because
  [`0017-utmi-top-layout-of-record.md`](0017-utmi-top-layout-of-record.md)
  landed on `main` first. The `receiver-edge-skew` records dated 2026-12-24
  and their stored reports say "DR-0017"; they mean this record, and are left
  as written because recorded evidence is append-only.
- **Decided by**: operator (rjwalters), ruling on #900 in an attended decision
  round; recorded by the Builder agent for that issue.
- **Related**: #900, #865 (DR-0003 Decision 2, which re-homed the row), #871
  (the `receiver-edge-skew` bench), #866, #110 (single-ended receivers),
  #111 (differential receiver),
  [`0003-analog-port-scope-and-squelch-disposition.md`](0003-analog-port-scope-and-squelch-disposition.md)
  (Decision 2),
  [`0015-pad-side-receive-interface.md`](0015-pad-side-receive-interface.md)
  (clause 5 states the same window as a proposal; the record stays
  proposed),
  [`spec/usb2-phy.md`](../usb2-phy.md) §6 row 6-17 and §4 (the 144 MHz
  oversampling clock),
  [`docs/bit-sync-budget.md`](../../docs/bit-sync-budget.md) sections 7 and 8,
  `sim/receiver-edge-skew/records/20261221-193725-dbac1c8.md`,
  [the EE review of #901](https://github.com/2AMLogic/sky130-usb2-phy/pull/901#issuecomment-7965670151).

## Context

[DR-0003](0003-analog-port-scope-and-squelch-disposition.md) Decision 2,
ratified 2026-12-22 on #865, moved the two squelch rows to the high-speed
stretch scope and re-homed the `LineState` half of the former squelch
output-interface row to the single-ended receivers, as row 6-17 of
[`spec/usb2-phy.md`](../usb2-phy.md) §6: "Single-bit `LineState` status per
line (D+ and D−), sampled at the oversampling clock rate". The row says what
each single-ended receiver presents at its output and how often the UTMI
layer samples it. It names no time by which an output must be valid.

The EE review of the pull request that wrote the row found what that leaves
open. The oversampling clock of §4 has a period of 6.94 ns. The threshold
records behind row 6-11 establish only each output's static logic levels.
The edge-skew bench (#871) measures the outputs' timing but, no limit being
ratified, grades none of it: on a 20 ns K-to-J edge crossing at 2.0 V at
`ss`, −40 °C, 3.00 V, `RXDP` and `RXDM` both read high for 16.44 ns, which
is 2.4 oversampling periods. The pull request declared the analog side of
the row a gap that would close only against "a ratified receiver settling
or skew bound and a record that grades row 6-17 against it", and named #900
as its owner.

What is measured, from record `20261221-193725-dbac1c8` (schematic level,
the 45-point matrix, 50 fF on each output, 4 ns and 20 ns line edges, pad
crossovers at 1.3 / 1.65 / 2.0 V): each single-ended output reaches VDD/2
up to 13.48 ns after `RXD` (`off_dm`, 20 ns, 2.0 V, K → J, `ss_-40c_3.00v`)
and up to 6.40 ns before it (`off_dm`, 20 ns, 2.0 V, J → K,
`sf_-40c_3.00v`). In cycles of 144 MHz that is 1.9 late and 0.9 early. The
offset grows with the distance between the single-ended receiver's
reference voltage and the pad crossover (`sim/README.md`,
`receiver-edge-skew`).

DR-0015 clause 5 states the tolerance the receive path was written to:
each single-ended output within three `clk_144` cycles (20.8 ns) of `rxd`'s
edge, either way. [`docs/bit-sync-budget.md`](../../docs/bit-sync-budget.md)
section 8 derives the RTL's own bounds, six cycles late and five early, and
keeps the rest in hand for what the RTL simulation does not model: clock
jitter, metastability resolution in the first synchronizer stage and
clock-tree delay.

The operator ranked the window against two other readings of the row's
analog side and ruled for it
([ruling](https://github.com/2AMLogic/sky130-usb2-phy/issues/900#issuecomment-8016465657)):
"option `skew-window`: the 3-cycle (20.8 ns) window is ratified for row 6-17
only."

### USB 2.0 basis

Quoted from DR-0015's reading of section 7.1.4.1, printed pages 139 to 140,
of usb.org's `usb_20.pdf` (sha256
`d39698a33486c399124af92bd02e4f978fd9a836b5cf4e52e6e4633eb1d89f61`). The
text was not re-read on the host this record was written on.

- "A differential input receiver must be used to accept the USB data
  signal", with the single-ended receivers "in addition".
- At a full-speed transition both lines may sit below VIH(min) for up to
  14 ns (TFST), and the receiver logic must ensure that this "is not
  interpreted as an SE0".

None of the readings recorded in this repository's decision records
(DR-0015, DR-0016) finds a skew limit between the single-ended outputs and
the differential one, or a settling time for a single-ended receiver's
output. The 14 ns of TFST is the nearest figure they quote: a property of
the line at a transition, 2.0 cycles of 144 MHz, and covered by the window
below. The window is this repository's own bound.

## Decision

The decision **extends** [`spec/usb2-phy.md`](../usb2-phy.md) §6 row 6-17.
It adds one bound to that row. It changes no other row of §6, nothing in §4,
and nothing in DR-0003.

1. **The window.** Each single-ended output, `RXDP` and `RXDM`, reaches its
   logic threshold within three `clk_144` cycles of the differential
   receiver's `RXD` edge, on either side: |t_RXDx − t_RXD| ≤ 3 / 144 MHz,
   i.e. 20.833 ns (20.8333 ns rounded down). The threshold is each output's
   crossing of VDD/2. The bound holds in both transition directions, at
   either end of the line edge time and crossover ranges of rows 6-06 and
   6-07.
2. **Row 6-17 only.** The window binds row 6-17 alone. It is not a receiver
   delay budget for any other row, and it does not bound `RXD`'s own delay.
3. **The reference edge is `RXD`.** The row's text names the oversampling
   clock rate and no reference edge; this record supplies one. `RXD` is the
   differential receiver's output, the signal USB 2.0 §7.1.4.1 requires for
   the data and the one DR-0015 clause 2 proposes to recover the data from.
   That this record ratifies the reference for row 6-17 does not ratify
   DR-0015.
4. **Written after the measurements.** The bound was chosen with record
   `20261221-193725-dbac1c8` in hand, and it covers every offset that record
   measured: 7.35 ns to spare on the late side, 14.43 ns on the early side.
   A record that passes it shows that the receivers meet the tolerance the
   receive path was designed to. It does not show that the bound was derived
   without knowledge of the data, because it was not.
5. **What the window does not bound.** The interval within a transition in
   which both single-ended outputs read high (up to 16.44 ns measured) or
   both read low (up to 2.56 ns), the crossing times themselves, and the
   static output levels, which row 6-11's records cover.
6. **DR-0015 stays proposed.** Only its clause 5 window is ratified, and
   only as row 6-17's bound. Its other clauses stay a proposal: the three
   pad-side inputs, `rxd` carrying the data, and the single-ended pair
   qualifying each cell.

## Alternatives considered

- **Grade static levels only.** Cite the row from each output's static
  logic levels, which the threshold records measure. Not chosen: a level
  says nothing about the 16.44 ns at a transition in which both outputs
  read high, and that interval is what a sampler at 6.94 ns sees.
- **Require one-period resolution.** Bound each single-ended output to
  settle within one oversampling period, 6.94 ns, of `RXD`. Not chosen: the
  measured offset reaches 13.48 ns, 1.9 periods, on the slowest line edge,
  and the receive path is written to take three cycles either way
  (`docs/bit-sync-budget.md` section 8). A one-period bound would fail the
  receivers as built, and no receive-path requirement behind it was
  ratified.

## Consequences

- **Row 6-17 becomes gradeable.** `receiver-edge-skew` states the row in
  its claim and maps its 24 `off_dp_*` and `off_dm_*` measurements to this
  window, in the request, which `klt sim` grades per corner, and in the
  tb.json checks, from which the harness re-derives each verdict. The
  record's crossing times and both-low / both-high intervals are reported
  and not graded. A record is cited for the row only if its claim names the
  row and it passes at all 45 corners.
- **What a pass rests on**, stated so that the credit is not read too
  widely: schematic-derived netlists, ideal line sources, 50 fF on each
  output (no load is ratified), VDD/2 as the decision level, deterministic
  PVT corners with no mismatch and typical passive parameters, and nothing
  between the receiver outputs and the UTMI inputs. The level shifters and
  the interconnect are integration items
  ([`architecture.md`](../architecture.md)).
- **Timing is bounded against `RXD` only.** An integrator who times the
  single-ended outputs against the pad, or against a clock, gets no number
  from this record.
- **The both-high indication at a transition is not bounded.** Whether the
  UTMI logic reads it correctly is the digital side's question (DR-0015
  clause 3 and its RTL tests, proposed).
- **A later failure is not repaired here.** If a receiver change or an
  extracted netlist moves an offset past 20.833 ns, the record fails. The
  answer is a design change or a new decision record, not an edit to this
  one.
- **The spec's hash moves.** The three row files under `signoff/spec/` pin
  `spec/usb2-phy.md` by content hash. They are re-read and re-pinned in the
  change that applies this record.
- **Every numeric value here is a design target** until a testbench
  verifies it. The verification is the 45-corner `receiver-edge-skew`
  record, in simulation at schematic level. Nothing is measured in silicon.
