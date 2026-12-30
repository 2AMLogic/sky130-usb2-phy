# spec

Ratified specification and decision records.

```
spec/
  README.md               this file
  usb2-phy.md              ratified target specification
  architecture.md          block diagram and partition table
  decision-records/
    TEMPLATE.md             copy this to start a new record
    NNNN-<slug>.md           one record per topic, numbered sequentially
```

- [`usb2-phy.md`](usb2-phy.md) — **ratified target specification** (2026-08-05,
  issue #1). Signaling/speed target, UTMI interface, reference clock and PLL
  jitter budget, supply architecture, analog sub-block interface
  requirements, verification scope, and the decision log for each of those.
  This is the authoritative document — start here.
- [`architecture.md`](architecture.md) — block diagram and partition table
  (issue #2; partition revised by issue #106 / DR-0003: analog blocks are
  ported in-tree from `gf180-usb2-phy`, the PLL is a pinned reference to
  `sky130-pll`). Its analog interface numbers are cross-checked against
  `usb2-phy.md` §6 and agree with it. The per-block port plan is
  [`docs/porting-plan.md`](../docs/porting-plan.md).
- [`decision-records/`](decision-records/) — where **post-ratification**
  decisions land. Per CLAUDE.md, "Spec changes go through `spec/` with a
  decision record; agents do not relax the ratified spec to make results
  pass" — `usb2-phy.md` and `architecture.md` are not edited to fill a gap
  or make a result pass; instead a decision record here extends or, where it
  must, supersedes named sections of those documents, citing them by number.
  See [`decision-records/TEMPLATE.md`](decision-records/TEMPLATE.md) for the
  format and the numbering rule.

## Decision records

| Record | Title | Status |
|---|---|---|
| [0001](decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md) | Clocking, CDC discipline, jitter metric, and PVT envelope | Proposed |
| [0002](decision-records/0002-shared-protocol-rtl-master-and-interfaces.md) | Shared USB protocol RTL — master, classification, and canonical interfaces | Proposed |
| [0003](decision-records/0003-analog-port-scope-and-squelch-disposition.md) | Analog partition ported in-tree; squelch and 15 kΩ row disposition | Ratified: Decision 1 (operator ruling 2026-10-08), Decisions 2–3 (operator ruling 2026-12-22) |
| [0004](decision-records/0004-fs-driver-voh-vol-load-conditions.md) | FS driver VOH/VOL load conditions | Proposed |
| [0005](decision-records/0005-resistor-sheet-resistance-corner-coverage.md) | Resistor sheet-resistance corner coverage for recorded analog evidence | Proposed |
| [0006](decision-records/0006-disabled-pad-leakage-envelope.md) | Disabled-pad voltage envelope and leakage budget for the FS line driver | Proposed |
| [0007](decision-records/0007-retired-pdk-pin-records-through-extension.md) | Extend the retired open_pdks pin's `records_through` to 20261016 | Ratified (operator ruling 2026-10-21) |
| [0008](decision-records/0008-xover-negative-control-load.md) | Re-derive the `driver-matching-mismatch` xover negative-control load | Proposed |
| [0009](decision-records/0009-netlist-delta-disclosure-lint.md) | Netlist-delta disclosure lint for superseding records | Proposed |
| [0010](decision-records/0010-bit-stuffing-count-opens-on-the-final-sync-one.md) | The bit-stuffing count opens on SYNC's final 1 | Proposed |
| [0011](decision-records/0011-utmi-top-io-timing-budget.md) | I/O timing budget for the UTMI top (`usb_utmi_top`) | Proposed |
| [0012](decision-records/0012-pullup-enable-sequencing.md) | The D+ pull-up enable: what drives it, and what it survives | Proposed |
| [0013](decision-records/0013-pll-lvs-status.md) | LVS status of the pinned `sky130-pll` reference | Proposed |
| [0014](decision-records/0014-utmi-105-port-table-reconciliation.md) | The UTMI port table against the primary UTMI 1.05 text | Decision 4 ratified (#1077); other decisions proposed |
| [0015](decision-records/0015-pad-side-receive-interface.md) | The pad-side receive interface: `rxd` carries the data, the single-ended pair qualifies it | Proposed |
| [0016](decision-records/0016-fs-pad-capacitance-and-receiver-hysteresis.md) | Full-speed pad capacitance and single-ended receiver hysteresis | Proposed |
| [0017](decision-records/0017-utmi-top-layout-of-record.md) | The `usb_utmi_top` layout of record is the build that closes at all six corners | Proposed |
| [0018](decision-records/0018-single-ended-receiver-output-skew-window.md) | A skew window for the single-ended receiver outputs, row 6-17 only | Ratified (operator ruling 2026-12-23) |
| [0019](decision-records/0019-driver-matching-crossover-yield-feasibility.md) | Driver matching and crossover yield: schematic-level levers studied, none closes the gap | Proposed |

A record is never deleted or rewritten once ratified — a later change
supersedes it with a new record rather than editing history in place.
