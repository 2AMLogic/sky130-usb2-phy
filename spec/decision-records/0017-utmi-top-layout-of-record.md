# 0017: The `usb_utmi_top` layout of record is the build that closes at all six corners

- **Status**: proposed
- **Date**: 2026-12-24
- **Decided by**: Operator ruling (@rjwalters, 2026-12-23, attended
  `/fleet:decide` round `20261223-r49`, `r49-q59`; the operator approved the
  round's recommendation): option `a` of [issue #902](https://github.com/2AMLogic/sky130-usb2-phy/issues/902).
  The PR adding this record does not ratify it.

## Context

[Decision record 0001](0001-clocking-cdc-jitter-metric-and-pvt-envelope.md),
Decision 5, commits a six-corner PVT set for `usb_utmi_top`. The physical
flow (`flow/run_physical_utmi_top.py`) ran place-and-route once per corner,
timed each corner's own rebuild, and copied only the nominal corner's build
(`tt_025C_1v80`) into `layout/`. Six passing records therefore described six
different layouts, and the layout the signoff manifest bound for items 2, 3,
4, 7 and 11 (digital) was not one of the layouts that passed.

That was measured, not inferred. Under the gating STA request
(`flow/request-sta-usb_utmi_top.json`: both clocks, asynchronous groups,
ideal clocks) the layout committed on `main` up to this decision
(`layout/usb_utmi_top.def`, sha256 `08181836ea541341…`) read at
`ss_n40C_1v60`: setup WNS -0.462 ns (TNS -0.644 ns over 3 endpoints) and
hold WNS -0.048 ns (TNS -0.144 ns over 3 endpoints). In the same run
(`20261223-025601-9a990f9`) the `ss_n40C_1v60` rebuild is the only one of
the six whose own cross-corner sweep is non-negative at every liberty corner
(setup +0.119 to +5.020 ns, hold +0.140 to +0.282 ns). A layout that closes
at all six committed corners existed in the flow's output; it was not the
one committed.

Nothing in the ratified specification said which build is *the* layout. The
"nominal corner's build goes into `layout/`" rule was a flow convention
(`flow/README.md`), and changing it moves signoff evidence, so it is a
decision rather than a build step.

## Decision

1. **Layout of record.** The `ss_n40C_1v60` place-and-route build of
   `usb_utmi_top` is the layout of record: the stream
   `flow/request-par-usb_utmi_top.json` produces from
   `design/netlist/usb_utmi_top.v` at that corner, seed 1. Its routed GDS,
   routed DEF, as-built gate-level netlist and extracted netlist are the four
   files committed as `layout/usb_utmi_top.{gds,def,asbuilt.v,extracted.spice}`.
2. **One DEF, six verdicts.** Every committed corner's `physical` record
   times that one DEF with the gating `klt sta` request at that corner's
   liberty deck. A standing `physical` record whose gating STA envelope read
   a DEF other than the committed `layout/usb_utmi_top.def` fails the flow
   lint (`flow/check_records.py`).
3. **SDF delay corner.** The post-layout record stays at `tt_025C_1v80`:
   `layout/usb_utmi_top.spef` and `layout/usb_utmi_top.sdf` are derived from
   the layout-of-record stream at `tt_025C_1v80`, as before. The ruling moves
   the stream; it asks for no other delay corner.
4. **What the nominal corner still is.** `tt_025C_1v80` remains the
   synthesis corner (`flow/run_synth_utmi_top.py`; the standing
   `synthesis-only` record is resolved there) and the post-layout delay
   corner (Decision 3 above). It is no longer the corner whose build is
   committed.
5. **Convention replaced.** This replaces the rule in `flow/README.md` that
   the nominal corner's build is copied into `layout/`. It extends no row of
   [`spec/usb2-phy.md`](../usb2-phy.md) and relaxes no constraint: every
   timing request, clock period and gate is unchanged, and the standing
   records now report the layout that is actually committed.

The per-corner rebuilds stay in the flow as what they are documented to be,
a tool-load exercise. Their place-and-route sweep, and the extraction, LVS
and DRC of a rebuild, are not a timing or physical verdict on the layout of
record, and the records say so. The verdicts of record are the gating STA on
the committed DEF (`timing`, every corner) and the DRC, LVS and ERC of the
`ss_n40C_1v60` record (items 3, 4 and 11 digital).

**Reversal.** Swap the labels back: re-commit the nominal build as the
layout of record, re-mint the six `physical` records and the post-layout
record on it, and re-bind items 2, 3, 4, 7 and 11 (digital).

## Alternatives considered

- **Keep the nominal layout of record and track its slow-corner shortfall** —
  leaves a known setup and hold failure at `ss_n40C_1v60` on the committed
  layout, and leaves item 5 (digital) uncitable on it.
- **Add a place-and-route hold margin only** — addresses hold, not the
  nominal build's setup shortfall at the slow corners, and leaves six
  records describing six layouts.
- **Time only the `ss_n40C_1v60` corner on the committed DEF and keep five
  per-corner verdicts** — rejected by the ruling's own terms: all six corners
  are gated on the one DEF, so a record's verdict is always about the layout
  in the tree.

## Consequences

- **What becomes possible.** T1 item 5 (digital) can be cited on one layout
  once an I/O timing budget is ratified and the 36 unconstrained endpoints
  are constrained ([decision record 0011](0011-utmi-top-io-timing-budget.md)).
  The item stays uncited until then; this decision does not touch it.
- **What moves.** The `layout/` stream, the ERC report, the six `physical`
  records, the post-layout record with its SPEF and SDF, the item 2 stream
  attestation (its generator command now names `ss_n40C_1v60`), the
  citations of items 3, 4, 7 and 11 (digital), and the signoff report.
  Every prior record stays as it was written; records are append-only.
- **What becomes harder.** A standing non-`ss_n40C_1v60` record no longer
  carries the verdict on its own rebuild, so a reader looking for how a
  rebuild behaves across corners reads `stages.place_and_route` of that
  record for the tool exercise it is, not `timing`.
- **What is not claimed.** Timing closure. The gating request leaves every
  UTMI I/O endpoint unconstrained (`constraint_completeness: incomplete`),
  so the six verdicts cover the two clocked domains only. The post-layout
  regression still simulates one delay corner and checks no setup or hold
  limit (Icarus applies no `TIMINGCHECK`).

Every figure in this record is evidence read from committed records and
envelopes under `flow/utmi-top/`; the records this decision re-mints carry
their own.
