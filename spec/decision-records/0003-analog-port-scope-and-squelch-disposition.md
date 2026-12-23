# 0003: Analog partition ported in-tree; squelch and 15 kohm row disposition

- **Status**: Decision 1 **ratified** (operator ruling, 2026-10-08, on #40).
  Decisions 2 and 3 **ratified as proposed** (operator ruling, 2026-12-22, on
  #865, option `ratify-both`). They were proposed on 2026-10-09 and changed
  no ratified target in the PR that added this record. The PR that records
  their ratification applies them: see the
  [addendum of 2026-12-22](#addendum-2026-12-22-decisions-2-and-3-ratified-and-the-usb-20-citation-check).
- **Date**: 2026-10-09 (Decisions 2 and 3 ratified 2026-12-22)
- **Decided by**: Decision 1: operator (rjwalters), recorded by the Builder
  agent for issue #106. Decisions 2 and 3: proposed by the Builder agent,
  issue #106; ratified by the operator (rjwalters), ruling on issue #865,
  recorded by the Builder agent for that issue.
- **Related**: #40 (analog partition, where the ruling was made), #106 (this
  record and the porting plan), #865 (ratification of Decisions 2 and 3),
  #23 (T1 tracker),
  [`docs/porting-plan.md`](../../docs/porting-plan.md),
  `0001-clocking-cdc-jitter-metric-and-pvt-envelope.md` (PVT envelope and
  PLL jitter metric this record leaves unchanged).

## Context

`spec/usb2-phy.md` (ratified 2026-08-05) and `spec/architecture.md` assign
every analog block to "sibling canary" repositories, and `CLAUDE.md` told
agents not to design a driver or receiver here. For two months no such
sky130 repository appeared (#40's dependency re-checks, 2026-09-26 to
2026-10-08). On 2026-10-08 the operator ruled on #40
([comment](https://github.com/2AMLogic/sky130-usb2-phy/issues/40#issuecomment-6066642841)):
the analog blocks are **ported from `gf180-usb2-phy` into this
repository**, no new sibling repositories are created, and the PLL remains
a pinned reference to `sky130-pll`.

Porting the analog partition exposed two §6 rows that no source block
covers and that need a decision rather than a silent drop:

- **Squelch / envelope detector** (two rows: detection threshold 100-200 mV;
  output interface to the UTMI layer). `gf180-usb2-phy` has no such block:
  its spec
  ([`spec/usb2-device-phy.md` §4 at `0aab249`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/spec/usb2-device-phy.md))
  excludes it as a high-speed feature.
- **Downstream port pull-downs, 15 kohm +/-5 % on each of D+/D-.** These are
  host-side resistors; this block is a single-role FS device (§3).

## Decision 1 (ratified): analog partition is ported in-tree; PLL by pinned reference

Ownership changes; no numeric target changes.

| Block | Before | After |
|---|---|---|
| FS line driver ("current-mode drivers" in §6) | sibling canary, not yet designed | ported from `gf180-usb2-phy` into this repo (#112) |
| Differential receiver | sibling canary | ported in-tree (#111) |
| Single-ended receivers (D+, D-) | part of "differential receivers", sibling canary | ported in-tree (#110) |
| D+ pull-up and termination | sibling canary (pad ring) | ported in-tree (#113) |
| PLL / oversampling clock source | sibling canary, not yet designed | pinned reference to `2AMLogic/sky130-pll`; never designed here |
| Squelch / envelope detector | sibling canary | no source block; see Decision 2 |

This **supersedes** the ownership statements (not the values) in:

- `CLAUDE.md` "Scope discipline" bullet (edited in the same PR).
- `spec/architecture.md`: "Why this document exists", the block diagram's
  analog labels, the scope-boundary paragraph, the partition table, the
  "Interface requirements" heading and prose, and "First buildable slice"
  (edited in the same PR; the standalone digital slice is kept).
- `spec/usb2-phy.md` §1 scope paragraph and §6 introduction and first-column
  heading (edited in the same PR; every Target-value cell is byte-identical).
- `spec/usb2-phy.md` §5 last paragraph ("an implementation decision for
  whichever sibling canary block owns the pad ring"), §7 ("when the analog
  sibling blocks land") and §8.3 ("levied on the sibling PLL canary repo"):
  **not edited**. Read them as: the 3.3 V device flavour is owed by the port
  issues in this repo (#110 to #113); §7's trigger is the port issues'
  evidence landing; §8.3's PLL sibling is `sky130-pll`.

Reuse is recorded per the workspace convention
([2am `REUSE.md`](https://github.com/2AMLogic/2am/blob/main/REUSE.md)): the
fleet manifest already carries `ported_from: [gf180-usb2-phy]` and
`consumes: [sky130-pll]`; `reuse.lock.json` pins the upstream files read
(`mode: fetched`) at full commits.

## Decision 2 (proposed 2026-10-09, ratified 2026-12-22): squelch rows are high-speed scope, not FS requirements

**Proposal.** Move both §6 squelch / envelope detector rows out of the FS
commitment and into the high-speed stretch scope governed by §8.1's trigger,
and re-home the `LineState` half of the output-interface row to the
single-ended receivers' output interface. Until this proposal is ratified,
both rows stay in §6 exactly as ratified, and
`docs/characterization.md` keeps reporting them.

**Rationale (FS versus HS).**

- In USB 2.0 Chapter 7 the squelch threshold is a high-speed receiver
  parameter (V_HSSQ). An HS receiver needs it because HS idle is SE0 with
  both lines terminated near 0 V, so "is a packet present" can only be
  answered by a differential-envelope detector.
- At full speed, every line condition the PHY must recognise is a static
  logic level read by the receivers this repo is porting: idle is the J
  state held by the device's 1.5 kohm D+ pull-up; start of packet is the
  J-to-K transition; EOP and bus reset are SE0, detected by the two
  single-ended receivers; resume is a K state; suspend is idle J held for
  3 ms, a timer on `LineState`. None of these needs an envelope detector.
- This repo's digital side already generates `RxActive` from SYNC
  detection (`rtl/usb_rx_framer.v`), not from a squelch input, and
  `LineState` from the digitised D+/D- levels (`rtl/usb_linestate.v`);
  `rtl/usb_bit_sync.v` documents that it deliberately consumes no squelch
  input. The squelch row's stated purpose, "Feeds RxActive generation in the UTMI
  layer", is an HS-PHY arrangement.
- The source being ported reached the same conclusion independently and
  excludes squelch.
- `CLAUDE.md` "Full-speed first": an HS requirement must not drive FS
  architecture before FS works. Building an envelope detector now would be
  exactly that.

**Not verified by this record.** The ratified row cites "Table 7-2" for the
100-200 mV value. This record does not re-check that citation or that value
against the USB 2.0 text; a ratifier should, since it bears on whether the
row was ever an FS number.

## Decision 3 (proposed 2026-10-09, ratified 2026-12-22): the 15 kohm pull-down row is a verification load, not a device element

**Proposal.** Read §6 "Downstream port pull-downs, 15 kohm +/-5 % on each of
D+/D-" as the host-side load against which this device's pull-up, driver
and receivers are verified, not as resistors this block instantiates. A
single-role FS device does not have downstream-port pull-downs; the host
does. The source being ported treats them the same way (its pull-up
testbench loads D+ with 15 kohm to ground). #113 models them as a
testbench load and builds no on-die pull-downs. The ratified row is
unchanged until this is ratified.

## Alternatives considered

- **Justify the squelch rows for FS and build an envelope detector.** Not
  chosen: no FS line condition needs one (Decision 2), no source block
  exists, and it would be an HS-driven addition to the FS architecture.
- **Drop the squelch rows in this PR.** Not chosen: `CLAUDE.md` forbids
  relaxing the ratified spec without a decision record and ratification.
  The rows stay; only a proposal is made.
- **Keep the analog partition in sibling repositories.** Overruled by the
  operator on 2026-10-08: no sky130 repository builds a USB driver or
  receivers, and creating repositories is an operator decision.
- **Build on-die 15 kohm pull-downs to satisfy the row literally.** Not
  chosen: they would load D+ of a device that is never a downstream port,
  and the source design does not have them.

## Consequences

- The port issues (#109 harness, #110 single-ended receivers, #111
  differential receiver, #112 driver, #113 pull-up and termination) can be
  curated and built here. The four gf180 driver failures (rise/fall time,
  crossover voltage, rise/fall matching, aggregate FS signal quality) are
  inherited as open risks; the gf180 differential-receiver failure is not,
  because the source fixed it at the pinned commit.
- This repo now owns analog device choices on sky130 that §5 had assigned to
  a pad-ring sibling: the 3.3 V MOS flavour and every resistor flavour.
  The porting plan records the candidates without deciding them.
- Integration work appears that no sibling would have absorbed: 3.3 V to
  1.8 V level shifting at the analog/digital boundary, a pull-up supply
  source, and a trim-code source. Each is listed in the porting plan as an
  integration blocker, not a planning blocker.
- If Decision 2 is ratified: a follow-up edits §6 to move the squelch rows
  to HS stretch scope, edits `spec/architecture.md`'s partition row, and
  re-grades `docs/characterization.md` (which is content-hashed by
  `signoff/check.py`, so it is not edited in this PR). If it is rejected, a
  squelch block must be specified and a port issue filed, because no source
  block exists.
- If Decision 3 is ratified: §6's 15 kohm row is reworded as a load
  condition and `docs/characterization.md` row §6-15 is re-classified.
- No value in this record is a verified result. The rationale in Decision 2
  is a reading of the USB 2.0 FS signalling rules and of this repo's RTL, not
  a testbench result; per `CLAUDE.md`, no claim without a testbench.

## Addendum 2026-12-22: Decisions 2 and 3 ratified, and the USB 2.0 citation check

Added by the Builder agent for issue #865. The text of Decisions 2 and 3
above is as proposed on 2026-10-09. This addendum changed only their
headings and this record's header. Sentences above that say a row stands
"until this is ratified" describe the state before 2026-12-22.

### The ruling

On 2026-12-22 the operator (rjwalters) ruled on #865 in an attended decision
round, choosing option `ratify-both`: "Ratify Decisions 2 and 3 as
proposed"
([resolution](https://github.com/2AMLogic/sky130-usb2-phy/issues/865#issuecomment-7961919009),
[ruling](https://github.com/2AMLogic/sky130-usb2-phy/issues/865#issuecomment-7961920908)).
The options not chosen were to ratify Decision 3 alone, to reject
Decision 2 and keep squelch as a full-speed deliverable, and to defer.

### The citation check Decision 2 asked a ratifier to make

Decision 2 left one thing unverified: whether the ratified squelch row's
"Table 7-2" citation and 100-200 mV value match the USB 2.0 text. The check
was made twice against one file, by agents reading the PDF's text layer:
the Architect for the #865 proposal (2026-12-21), and the Builder recording
this ruling (2026-12-22). No human has confirmed the pages, and neither
reading is a testbench result.

- **File**: `usb_20.pdf` from the USB-IF's `usb_20_20250603.zip`
  (<https://www.usb.org/document-library/usb-20-specification>), sha256
  `d39698a33486c399124af92bd02e4f978fd9a836b5cf4e52e6e4633eb1d89f61`. The
  file is not committed to this repository. Page numbers are the printed
  ones (PDF page minus 28).

| Ratified row | What the USB 2.0 text says |
|---|---|
| Squelch detection threshold, 100-200 mV, basis "Table 7-2" | Table 7-2 is "Low-/full-speed Signaling Levels" (p. 145, one page) and has no squelch entry. Table 7-3, "High-speed Signaling Levels" (pp. 147-148; the entry is on p. 148), defines the "High-speed Squelch State": the receiver must indicate squelch at a differential magnitude of 100 mV or less, and must not indicate it at 150 mV or more. Table 7-7, under "Input Levels for High-speed" (p. 178), gives V_HSSQ as 100 mV minimum, 150 mV maximum. Table 7-1 (p. 123) describes the transmission envelope detector the same way. |
| Downstream port pull-downs, 15 kohm +/-5 % on each of D+/D- | Table 7-7 (p. 180) names the parameter "Bus Pull-down Resistor on Downstream Facing Port", R_PD, 15 kohm +/-5 % (14.25 to 15.75 kohm). Table 7-1 (p. 123) says the pull-down resistors "are required only in downstream facing transceivers". |

Both readings agree with each other and with the two decisions: the text
treats the squelch threshold as a high-speed receiver parameter, and the
pull-downs as the downstream port's. The ratified squelch row's table number
and its 200 mV upper bound do not match the text. The ruling ratified a
move, not a correction, so the row is carried into the high-speed stretch
scope with the original target (100–200 mV) and citation (Table 7-2), both
cells verbatim. §6 labels the stretch table's two value columns historical,
and a note under that table names Tables 7-3 and 7-7 as the basis for the
150 mV upper limit. The label is there because the range reaches 200 mV:
read as a current target, it would admit a detector that still indicates
squelch at 175 mV, which those tables do not allow. Neither the label nor
the note sets a replacement value. Before a high-speed commitment under
§8.1, the ratifier must resolve the 200 mV versus 150 mV discrepancy and the
table reference. That is a separate ratification decision.

The pull-down entry above describes the original USB 2.0 text. The
USB-IF's *Pull-up/pull-down Resistors* ECN (`resistor_ecn.pdf`, p. 5,
in the same specification bundle) amends Table 7-7 to allow 14.25–24.80
kΩ on each downstream line. Decision 3 retained the project's 15 kΩ ±5%
load condition. The nominal fixture alone establishes no result at
either end of the ECN range.

### What the PR for #865 applied

This record's Consequences for Decisions 2 and 3, and nothing beyond them.

| Handle | Before | After |
|---|---|---|
| 6-12, squelch detection threshold | row of the §6 full-speed table | §6 "High-speed stretch scope (not a commitment)", governed by §8.1's trigger, with the ratified 100–200 mV target and Table 7-2 citation retained verbatim under column headings that label them historical |
| 6-13, squelch output interface (`SQUELCH`/`LineState`) | row of the §6 full-speed table | `SQUELCH` half: high-speed stretch scope. `LineState` half: new row 6-17 |
| 6-15, downstream port pull-downs | "Downstream port pull-downs" | same handle, reworded "Host-side load condition: downstream port pull-downs"; the target cell (15 kohm +/-5 % on each of D+/D-) is byte-identical |
| 6-17, single-ended receiver output interface | did not exist | "Single-bit `LineState` status per line (D+ and D-), sampled at the oversampling clock rate", under the receivers |

- **Row handles are now written in §6.** Evidence cites §6 rows as `6-NN`,
  which until now meant the row's position in a table with no id column.
  Committed sim records, which are append-only, cite rows by that position
  (`6-14` and `6-16` in the `dplus-pullup-tolerance` records, for one), so
  removing two rows from the table would have renumbered rows those records
  already name.
  §6's table gained a `Row` column carrying the handles as they were, and a
  rule that a handle is never renumbered or reused. `6-12` and `6-13` are
  retired with the squelch rows; the re-homed half took the next unused
  handle, `6-17`, so that no handle names two different requirements over
  time. No target value is involved.
- **`spec/architecture.md`**: the squelch and pull-up partition rows, the
  block diagram's note, and the two sentences that called these questions
  open.
- **Compliance review.** The §7 trigger now names the full-speed assembly
  (PLL, drivers and receivers). Section 8.5 refers to that trigger. The
  separate high-speed trigger in §8.1 governs the two squelch rows.
- **`docs/characterization.md`** is re-graded for §6-12, §6-13, §6-15 and
  §6-17, and the files under `signoff/` that mirror §6 follow.

### How the rows are accounted in T1 item 5 (analog)

The item's declared row set is `signoff/spec/analog-rows.json`.

- **6-12 and 6-13 leave the set.** They are not full-speed commitments, so
  no full-speed evidence is owed against them.
- **6-15 leaves the set as a condition.** A load has no pass or fail of its
  own. It is applied at its nominal 15 kohm by the benches it conditions:
  `dplus-pullup-tolerance` and its mismatch and post-layout variants (D+ to
  ground), and `driver-static` (the `voh_*` reading). The latter also
  grades `voh15_*` with 1.5 kohm to 3.6 V against 6-04 while DR-0004
  awaits ratification. The receiver threshold benches force pad voltage.
  The sibling [SG13G2 TX-DC row](https://github.com/2AMLogic/sg13g2-usb2-phy/blob/2123d6a/spec/target-spec.md)
  repeats VOH at 14.25 kohm to ground and VOL at 1.425 kohm to 3.6 V.
  The SKY130 runs this record relied on use nominal loads only. Issue #865
  explicitly deferred endpoint measurements, and #916 has since recorded
  them for the driver and D+ pull-up. The characterization report names
  those records and lists the cases still unmeasured. [External load coverage](../../docs/characterization.md#external-load-coverage)
- **6-17 enters the set as a declared gap, owned by #900.** It is not
  cited. The single-ended receiver threshold records measure each output's
  static logic levels at 45 corners, as engineering criteria under a claim
  scoped to the threshold row (6-11). `receiver-edge-skew` measures the
  outputs' edge timing and grades no timing value, because no receiver
  delay is ratified. Closing #900 requires a ratified settling or skew
  bound and a record that grades the interface against it. The 144 MHz
  digital sampling rate alone supplies no analog timing limit. The digital side of the
  row needs no new digital row: `LineState` reporting and sampling at the
  oversampling clock are already the digital rows `utmi-core-signal-set`
  and `oversampling-ratio` (`signoff/spec/digital-rows.json`).

After this change the item's declared gaps are the three PLL rows (6-01 to
6-03, owned by `2AMLogic/sky130-pll#830`) and 6-17. The item still reads
`unmet`: ratifying a disposition is not evidence, and no row gained any.
