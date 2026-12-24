# Characterization report — per-spec-row evidence index

**Generated 2026-09-18 against `main` at `1d78689`.** This is the
authoritative characterization summary for this repo: one place that indexes
every row of the ratified spec's interface-requirement table
([`spec/usb2-phy.md`](../spec/usb2-phy.md) §6) against the evidence records
that exist, per PVT corner, with the record id behind every entry. It
supersedes [`docs/baseline.md`](baseline.md) as the authoritative summary;
that document is kept as the original point-in-time synthesis record it
always was, not deleted.

## Headline

> **Eleven of the 14 full-speed requirement rows of `spec/usb2-phy.md` §6 have
> a committed PASS record at schematic level (§6-04…§6-11, §6-14, §6-16 and
> §6-17). A separate post-layout record confirms the §6-14 pull-up trim
> criterion at two corners. Three rows read `NO EVIDENCE` — the three PLL
> rows (§6-01…§6-03).**

Three handles are not requirement rows since the operator ruling of
2026-12-22 on #865, which ratified Decisions 2 and 3 of
[DR-0003](../spec/decision-records/0003-analog-port-scope-and-squelch-disposition.md).
The two squelch rows (§6-12, §6-13) are high-speed stretch scope, and §6-15
is the host-side load the benches apply. None of the three is graded here.
The ruling added no evidence: §6-17 is the `LineState` half of the old
§6-13, and it started at `NO EVIDENCE`. It left it on 2026-12-24 with #900,
after the operator ratified a skew window for the row
([DR-0018](../spec/decision-records/0018-single-ended-receiver-output-skew-window.md)).

The eleven PASS rows rest on the analog sim records of §1.1 (the `sim/*`
experiments, 45-point and 225-point PVT matrices, plus `klt yield` Monte
Carlo for §6-09 and §6-11), on §6-16 from the 2026-12-21 re-run of the
pull-up bench, and on §6-17 from the 2026-12-24 re-run of the edge-skew
bench, both named in §2. They are **schematic-level**: xschem-exported
netlists, no layout, no parasitic extraction, no regulator, not a signoff or
catalog-tier claim. The 45-point matrix is process {tt, ff, ss, fs, sf} x
temperature {-40, 27, 100} C x supply {3.0, 3.3, 3.6} V; the 225-point matrix
repeats it for the five pinned-library resistor/capacitor parameter sets
(`spec/decision-records/0005-resistor-sheet-resistance-corner-coverage.md`).

The fourteen `flow/smoke-utmi_stub/records/` evidence records are a different
thing: the toolchain experiment (`rtl/utmi_stub.v`, nine flip-flops, all
fourteen `design.anchors_design_claim: false`). They are evidence about the
**toolchain**, that synthesis → P&R → STA → extract → LVS → DRC →
post-layout functional verification runs, reports, and can be linted across
six corners. They are evidence about **nothing in `spec/usb2-phy.md`**, and §3
presents their numbers as toolchain-smoke results, labelled as such.

The real UTMI digital datapath (`rtl/usb_utmi_top.v` and the modules it
instantiates) has separate digital physical-flow and functional-verification
records. See §4 for the scope of those records.

## 1. Evidence records this report indexes

| Record id | Corner | Landed in | Issue / PR | Stages | Supersedes |
|---|---|---|---|---|---|
| [`20260915-113028-7d56be5-ff_100C_1v95`](../flow/smoke-utmi_stub/records/20260915-113028-7d56be5-ff_100C_1v95.md) | `ff_100C_1v95` | `9281bc4` | #11 / PR #55 | synth, P&R, STA, extract, LVS, DRC | — |
| [`20260915-113028-7d56be5-ff_n40C_1v95`](../flow/smoke-utmi_stub/records/20260915-113028-7d56be5-ff_n40C_1v95.md) | `ff_n40C_1v95` | `9281bc4` | #11 / PR #55 | synth, P&R, STA, extract, LVS, DRC | — |
| [`20260915-113028-7d56be5-ss_100C_1v60`](../flow/smoke-utmi_stub/records/20260915-113028-7d56be5-ss_100C_1v60.md) | `ss_100C_1v60` | `9281bc4` | #11 / PR #55 | synth, P&R, STA, extract, LVS, DRC | — |
| [`20260915-113028-7d56be5-ss_n40C_1v60`](../flow/smoke-utmi_stub/records/20260915-113028-7d56be5-ss_n40C_1v60.md) | `ss_n40C_1v60` | `9281bc4` | #11 / PR #55 | synth, P&R, STA, extract, LVS, DRC | — |
| [`20260915-113028-7d56be5-tt_025C_1v80`](../flow/smoke-utmi_stub/records/20260915-113028-7d56be5-tt_025C_1v80.md) | `tt_025C_1v80` | `9281bc4` | #11 / PR #55 | synth, P&R, STA, extract, LVS, DRC | — (superseded, see below) |
| [`20260915-113028-7d56be5-tt_100C_1v80`](../flow/smoke-utmi_stub/records/20260915-113028-7d56be5-tt_100C_1v80.md) | `tt_100C_1v80` | `9281bc4` | #11 / PR #55 | synth, P&R, STA, extract, LVS, DRC | — |
| [`20260915-132956-9281bc4-tt_025C_1v80`](../flow/smoke-utmi_stub/records/20260915-132956-9281bc4-tt_025C_1v80.md) | `tt_025C_1v80` | `6cb5cc6` | #37 / PR #57 | the six above **+ functional_verification** | `20260915-113028-7d56be5-tt_025C_1v80` |
| [`20260918-214755-fb60e2c-ff_100C_1v95`](../flow/smoke-utmi_stub/records/20260918-214755-fb60e2c-ff_100C_1v95.md) | `ff_100C_1v95` | `e7aca0b` | #59 / PR #65 | synth, P&R (**+ PDN**), STA, extract, LVS (**+ power_connectivity**), DRC | `20260915-113028-7d56be5-ff_100C_1v95` |
| [`20260918-214755-fb60e2c-ff_n40C_1v95`](../flow/smoke-utmi_stub/records/20260918-214755-fb60e2c-ff_n40C_1v95.md) | `ff_n40C_1v95` | `e7aca0b` | #59 / PR #65 | synth, P&R (**+ PDN**), STA, extract, LVS (**+ power_connectivity**), DRC | `20260915-113028-7d56be5-ff_n40C_1v95` |
| [`20260918-214755-fb60e2c-ss_100C_1v60`](../flow/smoke-utmi_stub/records/20260918-214755-fb60e2c-ss_100C_1v60.md) | `ss_100C_1v60` | `e7aca0b` | #59 / PR #65 | synth, P&R (**+ PDN**), STA, extract, LVS (**+ power_connectivity**), DRC | `20260915-113028-7d56be5-ss_100C_1v60` |
| [`20260918-214755-fb60e2c-ss_n40C_1v60`](../flow/smoke-utmi_stub/records/20260918-214755-fb60e2c-ss_n40C_1v60.md) | `ss_n40C_1v60` | `e7aca0b` | #59 / PR #65 | synth, P&R (**+ PDN**), STA, extract, LVS (**+ power_connectivity**), DRC | `20260915-113028-7d56be5-ss_n40C_1v60` |
| [`20260918-214755-fb60e2c-tt_025C_1v80`](../flow/smoke-utmi_stub/records/20260918-214755-fb60e2c-tt_025C_1v80.md) | `tt_025C_1v80` | `e7aca0b` | #59 / PR #65 | synth, P&R (**+ PDN**), STA, extract, LVS (**+ power_connectivity**), DRC | `20260915-132956-9281bc4-tt_025C_1v80` (superseded in turn, see below) |
| [`20260918-214755-fb60e2c-tt_100C_1v80`](../flow/smoke-utmi_stub/records/20260918-214755-fb60e2c-tt_100C_1v80.md) | `tt_100C_1v80` | `e7aca0b` | #59 / PR #65 | synth, P&R (**+ PDN**), STA, extract, LVS (**+ power_connectivity**), DRC | `20260915-113028-7d56be5-tt_100C_1v80` |
| [`20260919-001148-0f7636d-tt_025C_1v80`](../flow/smoke-utmi_stub/records/20260919-001148-0f7636d-tt_025C_1v80.md) | `tt_025C_1v80` | `75a03b7` | #63 / PR #68 | the six above **+ functional_verification** | `20260918-214755-fb60e2c-tt_025C_1v80` |

All fourteen: `experiment: smoke-utmi_stub`,
`design.hdl_toplevel: utmi_stub`, `design.sources: ["rtl/utmi_stub.v"]`,
`design.anchors_design_claim: false`.

The index reads as three landings. The first sweep (`9281bc4`, #11 / PR #55)
produced the six `…-7d56be5-…` records; #37 / PR #57 re-minted the nominal
corner with a `functional_verification` stage on top of it. Issue #59 then
added a power grid to `flow/request-par-utmi_stub.json` and re-ran the full
six-corner flow (`e7aca0b`, PR #65), so the six `…-fb60e2c-…` records
supersede everything before them; issue #63 re-ran the post-layout
functional regression against that post-PDN netlist and minted
`20260919-001148-0f7636d-tt_025C_1v80` (`75a03b7`, PR #68) through
`run_flow.py`'s own record machinery.

**Current record per corner**: `20260918-214755-fb60e2c-<corner>` at
`ss_n40C_1v60`, `ss_100C_1v60`, `tt_100C_1v80`, `ff_n40C_1v95` and
`ff_100C_1v95`, and `20260919-001148-0f7636d-tt_025C_1v80` at the nominal
corner. Every earlier record is superseded. Superseded records are kept (the
append-only rule in [`flow/README.md`](../flow/README.md) — records are never
edited or deleted) and are indexed here for completeness, not as live
evidence.

The corner set is the six committed corners of
[`spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md`](../spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md)
Decision 5, mirrored in [`flow/corners.json`](../flow/corners.json):
`ss_n40C_1v60`, `ss_100C_1v60`, `tt_025C_1v80`, `tt_100C_1v80`,
`ff_n40C_1v95`, `ff_100C_1v95`. Both physical sweeps ran the full matrix —
every one of those twelve records has all six corners in its
`corner_matrix.run`, no subset. The two functional-verification records
(`…-9281bc4-…`, `…-0f7636d-…`) list only `tt_025C_1v80` there, and say so in
their own `corner_matrix.subset_justification`: they do not re-run the
physical flow, they add a nominal-corner-only stage on top of the sweep
whose physical results they carry forward.

### 1.1 Analog sim records re-qualified under open_pdks `f6eeac7` (#152)

The open_pdks pin moved from `c6d73a35…` to `f6eeac7d…` in #151. The cited
analog sim records were re-run as **new** records (full grids through
`klt sim`, batch backend, one `environment.remote` job id each); each new
record's `Supersedes` names the `c6d73a3` record. The old records are
unchanged and remain as historical evidence under the retired pin. The digital
flow records are re-qualified in §1.2.

| Experiment (variant) | Superseded (`c6d73a3`) | New (`f6eeac7`) | Grid | Status |
|---|---|---|---|---|
| `diff-receiver-sensitivity` | `20261009-121939-0555da1` | `20261020-172719-ca4a45a` | 45 | PASS |
| `diff-receiver-sensitivity` (resistor-sets) | `20261010-094000-0d51889` | `20261020-173124-ca4a45a` | 225 | PASS |
| `dplus-pullup-tolerance` | `20261009-172948-d85f0dc` | `20261020-174332-ca4a45a` | 45 | PASS |
| `dplus-pullup-tolerance` (resistor-sets) | `20261010-014615-8ebfb55` | `20261020-174658-ca4a45a` | 225 | PASS |
| `driver-signal-quality` | `20261009-182102-e232b2f` | `20261020-181618-ca4a45a` | 45 | PASS |
| `driver-static` | `20261009-185058-e232b2f` | `20261020-194710-ca4a45a` | 45 | PASS |
| `se-receiver-dm-thresholds` | `20261009-142853-484240f` | `20261020-202908-ea63f5c` | 45 | PASS |
| `se-receiver-dm-thresholds` (resistor-sets) | `20261010-090217-0d51889` | `20261020-203356-ea63f5c` | 225 | PASS |
| `se-receiver-dp-thresholds` | `20261009-142213-484240f` | `20261020-204606-ea63f5c` | 45 | PASS |
| `se-receiver-dp-thresholds` (resistor-sets) | `20261010-074010-0d51889` | `20261020-205102-ea63f5c` | 225 | PASS |

**Movement table.** Every measurement at every corner was compared between
each superseded/new pair (306 measurement series over 1,170 corner points;
each pair has an identical corner set). Result: **no measurement moved at all**
(max |delta| = 0, bit-identical values) and no check changed verdict, so no
result crossed its spec/tolerance and no movement issue is needed. This is
consistent with the evidence: the model library hash is unchanged across the
re-pin (`lib_sha256` `17c208a6…` in both the old and new records), so the
re-pin changed the PDK revision identity without changing the ngspice model
files these decks include.

Not re-run: the driver-signal-quality records dated `20261016-*-59ec9c0`
fail `sim/check_records.py` ("frozen corners.json: PDK identity …
c6d73a35… was retired") on `main` already; they are not cited references and
are left untouched.

### 1.2 Digital flow records re-qualified under open_pdks `f6eeac7` (#152)

The `flow/smoke-utmi_stub` six-corner sweep was re-run through
`flow/run_flow.py`, and `flow/utmi-top` through `flow/run_synth_utmi_top.py`,
as **new** records; each names its predecessor in `supersedes`. The nominal
corner's functional-verification record was re-minted by
`flow/postlayout_verify_utmi_stub.py` on top of the new nominal record. Old
records, `flow/drc-deck-coverage.json` and the old artifacts are untouched.
The `layout/utmi_stub.*` copies were overwritten by the nominal run, as every
run of `run_flow.py` does; they are the nominal corner's committed outputs.

**DRC deck held constant.** The installed `klt` (`0.7.1.dev2430`) ships a
different curated deck than the one `flow/drc-deck-coverage.json` describes
(`content_hash sha256:a903acb1…`, klt `0.5.0`). So the DRC stage alone ran
through `uvx --from klayout-tools==0.5.0 klt drc` (`run_flow.py --drc-klt-from`),
and the other stages ran on the installed `klt`. Each new record lists the
`klt` version per stage in `provenance.klt_version_by_stage`. The 0.5.0 deck
ran on the `f6eeac7` tree's GDS without problems.

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `smoke-utmi_stub` (6 corners) | `20260918-214755-fb60e2c-<corner>` | `20261022-072118-57ba26c-<corner>` | synth, P&R, STA, extract, LVS, DRC |
| `smoke-utmi_stub` (`tt_025C_1v80`) | `20260919-001148-0f7636d-tt_025C_1v80` | `20261022-072504-57ba26c-tt_025C_1v80` | the six stages + post-layout functional verification (2/2 pass) |
| `utmi-top` | `20261017-193151-1e192d8-tt_025C_1v80` | `20261022-072453-57ba26c-tt_025C_1v80` | synthesis-only + RTL / gate-level FV |

`20261022-072404-57ba26c-tt_025C_1v80` is an intermediate functional-verification
record, minted before a help-text edit to the driver made its input hash stale;
`…072504…` supersedes it. It is kept because records are append-only.

**Movement table.** Every numeric and verdict field the section 3 table reports
was compared between each superseded/new pair:

| Field | All six corners | Movement |
|---|---|---|
| synthesized instances / area | 9 / 225.216 µm² | none |
| die area / utilization | 500.48 µm² / 51.5 % | none |
| routed wirelength | 485 → 494 µm | +9 µm (+1.9 %), no spec row |
| timing | `unconstrained` | none |
| DRC | clean (0) | none |
| LVS / power connectivity | match | none |
| LVS net correspondence | `VGND` → `TXREADY` pairing absent from the new `lvs-report.json` (klt 0.7.1.dev) | behavior change in the tool, an improvement; `flow/README.md`'s present-tense disclosure still describes the 0.4.0/0.5.0 records |
| `utmi-top` synthesis | 939 cells, 311 flip-flops, 11931.4432 µm² | none |
| `utmi-top` gate-level FV | 25/26 pass | none, the same single failure as the predecessor |

The wirelength change comes with a different clock-leaf assignment in
`layout/utmi_stub.asbuilt.v`. It cannot be attributed to the PDK pin alone:
the non-DRC stages also ran on a newer `klt` (`0.7.1.dev2430`) than the
predecessors (`0.5.0`), and the PDK pin and the `klt` version were not varied
separately. No spec row constrains wirelength and no verdict changed, so no
movement issue is filed. The `utmi-top` gate-level FV failure predates this
re-run and is unchanged.

### 1.3 Digital flow records re-minted for the extraction request (#929)

`klt extract` is now driven by a `klt.extract.request/1` document in place of
a repo-local one translated into flags. The three committed request files are
hashed inputs of the records, so the thirteen standing ones were re-minted:
the stub and physical records at `bf0d553`, and the post-layout one at
`4d49ed0`, which adds those records.

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `smoke-utmi_stub` (6 corners) | `20261022-072118-57ba26c-<corner>`; at `tt_025C_1v80`, `20261022-072504-57ba26c-tt_025C_1v80` | `20261223-014129-bf0d553-<corner>` | synth, P&R, STA, extract, LVS, DRC |
| `smoke-utmi_stub` (`tt_025C_1v80`) | `20261223-014129-bf0d553-tt_025C_1v80` | `20261223-014443-bf0d553-tt_025C_1v80` | the six stages + post-layout functional verification (2/2 pass) |
| `utmi-top` physical (6 corners) | `20261222-180034-a1712fd-<corner>` | `20261223-015922-bf0d553-<corner>` | P&R, STA, extract, LVS, DRC, and ERC at `tt_025C_1v80` |
| `utmi-top` post-layout | `20261222-180521-a1712fd-tt_025C_1v80` | `20261223-020406-4d49ed0-tt_025C_1v80` | parasitics, SDF, annotated FV (38/38 pass) |

**No measured value moved.** Every verdict, count and margin equals the
superseded record's. For `utmi-top` the GDS, routed DEF, as-built netlist,
extracted netlist and SPEF are byte-identical to the files already committed;
the SDF differs only in its date stamp.

For the stub the non-DRC stages also moved from klt `0.7.1.dev2430` to the
pinned `0.10.0`. Its GDS, DEF and as-built netlist are byte-identical, and
`layout/utmi_stub.extracted.spice` gained seven comment lines that klt `0.10.0`
writes with either form of input (`abstract-cell n-well body pin bound to the
restored well conductor`). DRC stayed on klt `0.5.0` in both flows.

### 1.4 Real-top records re-minted without the dead-metal rows (#940)

`omit_dead_metal` is now set in the two `klt extract` requests of the real top
(`flow/README.md`, "What the extraction requests set, and why"). The seven
standing records hash those files, so they were re-minted: the physical ones
at `9a990f9`, and the post-layout one at `82677ed`, which adds them.

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` physical (6 corners) | `20261223-015922-bf0d553-<corner>` | `20261223-025601-9a990f9-<corner>` | P&R, STA, extract, LVS, DRC, and ERC at `tt_025C_1v80` |
| `utmi-top` post-layout | `20261223-020406-4d49ed0-tt_025C_1v80` | `20261223-025929-82677ed-tt_025C_1v80` | parasitics, SDF, annotated FV (38/38 pass) |

**No measured value moved.** Every verdict, count and margin equals the
superseded record's. The GDS, routed DEF, as-built netlist, extracted netlist
and SPEF are byte-identical to the files already committed; the SDF differs
only in its date stamp. The extraction reports no longer list each dead-metal
cluster. Their totals per layer are the superseded reports' totals.

### 1.5 The layout of record moved to the build that closes at all six corners (#902)

[Decision record 0017](../spec/decision-records/0017-utmi-top-layout-of-record.md)
makes the `ss_n40C_1v60` build the layout of record: the one committed under
`layout/usb_utmi_top.*`, and the DEF every corner's record times. Before it
each record timed its own per-corner rebuild and the nominal build was the one
committed. The seven standing records were re-minted at `135e3fd`, which adds
this section and carries the flow change:

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` physical (6 corners) | `20261223-025601-9a990f9-<corner>` | `20261224-025257-135e3fd-<corner>` | four STA sessions on the committed DEF at every corner; P&R, extract, LVS and DRC on each corner's own rebuild; ERC at `ss_n40C_1v60` |
| `utmi-top` post-layout | `20261223-025929-82677ed-tt_025C_1v80` | `20261224-030551-135e3fd-tt_025C_1v80` | parasitics, SDF, annotated FV (38/38 pass) |

**What moved.** The committed stream is now the `ss_n40C_1v60` build's, byte
for byte the stream that corner's superseded record already described: GDS
`sha256:58158c8a…` (was `6646daa9…`) and routed DEF `sha256:9e8b2654…` (was
`08181836…`). Every corner's `timing` now measures that DEF, and all six pass:
setup WNS +1.296 to +5.348 ns and hold WNS +0.103 to +0.191 ns, with no TNS.
On the superseded records the six verdicts were about six different rebuilds,
and the nominal build, the one committed, read setup −0.462 ns and hold
−0.048 ns at `ss_n40C_1v60` under the gating request. The new `tt_025C_1v80`
record reads setup +4.292 ns and hold +0.153 ns on the committed layout.

**What did not move.** Each corner's rebuild is the build it was: its
`stages.place_and_route`, `stages.extract`, `stages.lvs` and `stages.drc`
equal the superseded record's, apart from the scratch paths of the worktree
they ran in. On the new stream LVS matches with power match, DRC is clean,
and the ERC supply read is clean (0 findings, one island per supply). The
post-layout regression passes 38/38 with the SDF annotated, and the full suite
passes 38/40 with the two declared white-box tests failing. No request,
constraint or check changed, and item 5 (digital) stays uncited.

### 1.6 Real-top records re-minted for the sampler's start-of-packet fix (#1000)

`rtl/usb_bit_sync.v` dropped the bit strobe that coincided with a
transition's detection, so the synthesized netlist moved: 924 to 931 cells at
the same 312 flip-flops, 11912.68 to 11947.71 µm² (+0.29 %). A changed netlist
is a new layout, never a re-pin. The eight standing records were re-minted at
`0ccc780`, which carries the fix and the tests that found it:

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` synthesis-only | `20261222-081112-7ceb48f-tt_025C_1v80` | `20261224-103031-0ccc780-tt_025C_1v80` | two byte-identical syntheses; RTL suite 40/40; gate-level 39/40, the standing white-box failure |
| `utmi-top` physical (6 corners) | `20261224-025257-135e3fd-<corner>` | `20261224-105930-0ccc780-<corner>` | P&R, extract, LVS and DRC on each corner's own rebuild; four STA sessions on the committed DEF at every corner; ERC at `ss_n40C_1v60` |
| `utmi-top` post-layout | `20261224-030551-135e3fd-tt_025C_1v80` | `20261224-110814-0ccc780-tt_025C_1v80` | parasitics, SDF, annotated FV (38/38 pass) |

**What moved.** The committed stream is the `ss_n40C_1v60` build's: GDS
`sha256:01167c85…` (was `58158c8a…`) and routed DEF `sha256:452a4b4a…` (was
`9e8b2654…`). On that DEF all six corners pass with the figures the superseded
records read, to the fourth decimal: setup WNS +1.296 to +5.348 ns and hold
WNS +0.103 to +0.191 ns, no TNS -- the worst setup path, a register-to-register
path in the framer, and the worst hold path, a removal check in the CDC, are
the paths the superseded records name (the framer's instances are renumbered
with the netlist) at the same delays. The `ss_n40C_1v60` corner's own rebuild grew with the seven cells:
core area 29480.8 to 29559.6 µm², die 31178.7 to 31267.1 µm², utilization
44.50 to 44.30 %, wirelength 23906 to 24213 µm, its route-stage worst slack
0.316 to 0.322 ns. Both clock trees stand as before (269 registers on
`clk_144`, 43 on `clk_utmi`). On the new stream LVS matches with power match,
DRC is clean (0 violations, the pinned deck) and the ERC supply read is clean
(0 findings). The recorded generator was re-run once more for the item 2
attestation and reproduced the four committed files byte for byte. The
post-layout regression passes 38/38 with the SDF annotated, and the full suite
passes 38/40 with the two declared white-box tests failing. No request,
constraint or check changed, and item 5 (digital) stays uncited.

### 1.7 Real-top records re-minted for the duration-qualified EOP (#999)

`rtl/usb_rx_framer.v` now ends a packet on the duration of the EOP's SE0,
read on every `clk_144` cycle, where it looked at the line once per recovered
bit, and `rtl/usb_rx_path.v` passes the sampler's transition pulse and the two
thresholds down. So the synthesized netlist moved: 931 to 992 cells, 312 to
323 flip-flops, 11947.71 to 12395.64 µm² (+3.75 %). A changed netlist is a
new layout, never a re-pin. The eight standing records were re-minted at
`077ac39`, which carries the RTL and the tests that found it:

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` synthesis-only | `20261224-103031-0ccc780-tt_025C_1v80` | `20261224-171527-077ac39-tt_025C_1v80` | two byte-identical syntheses; RTL suite 40/40; gate-level 39/40, the standing white-box failure |
| `utmi-top` physical (6 corners) | `20261224-105930-0ccc780-<corner>` | `20261224-174237-077ac39-<corner>` | P&R, extract, LVS and DRC on each corner's own rebuild; four STA sessions on the committed DEF at every corner; ERC at `ss_n40C_1v60` |
| `utmi-top` post-layout | `20261224-110814-0ccc780-tt_025C_1v80` | `20261224-180411-077ac39-tt_025C_1v80` | parasitics, SDF, annotated FV (38/38 pass) |

**What moved.** The committed stream is the `ss_n40C_1v60` build's: GDS
`sha256:82a3f12f…` (was `01167c85…`) and routed DEF `sha256:dd5e22d6…` (was
`452a4b4a…`). On that DEF all six corners pass, with less setup margin than
the superseded records read: setup WNS +0.363 to +5.256 ns (was +1.296 to
+5.348 ns) and hold WNS +0.067 to +0.185 ns (was +0.103 to +0.191 ns), no
TNS. The worst setup path is a register-to-register path in the framer, as
before, and now `sync_shreg[6]` to `active_cycles[31]` at `ss_n40C_1v60`
(was a framer path at `ss_100C_1v60`): the SYNC match that clears the
missing-EOP watchdog counter, whose logic this issue did not change. The
worst hold path is the removal check in the CDC the superseded records name,
at its delay. The `ss_n40C_1v60` corner's own rebuild grew with the 61
cells: core area 29559.6 to 30589.3 µm², die 31267.1 to 32412.6 µm²,
utilization 44.30 to 44.44 %, wirelength 24213 to 24951 µm, and
place-and-route's own route-stage estimate reads −0.414 ns (was +0.322 ns);
the gating figure is `klt sta` on the committed DEF, which reads +0.363 ns
setup and +0.103 ns hold at that corner. The clock trees stand as before
with eleven more registers on `clk_144` (280, was 269; 43 on `clk_utmi`). On
the new stream LVS matches with power match, DRC is clean (0 violations, the
pinned deck) and the ERC supply read is clean (0 findings). The recorded
generator was re-run once more for the item 2 attestation and reproduced
the four committed files byte for byte. The post-layout regression passes
38/38 with the SDF annotated, and the full suite passes 38/40 with the two
declared white-box tests failing. No request, constraint or check changed,
and item 5 (digital) stays uncited.

## 2. `spec/usb2-phy.md` §6 — per-row evidence index

Rows are cited by the handle in the `Row` column of §6's table, written
`§6-NN`. Until 2026-12-22 the spec did not number its rows and the handles
were this report's own, counted top-to-bottom. The spec then adopted them as
fixed, so that moving the squelch rows renumbered nothing (DR-0003, addendum
of 2026-12-22). Nothing in `spec/` is modified by this report.

`Evidence record(s)` names the current record for the row (all under
`sim/<experiment>/records/`; superseded records are indexed in §1.1, not
here). `Coverage` is the corner count of the record: **45** = the 45-point PVT
matrix, **225** = the 225-point resistor-set matrix, **MC** = Monte Carlo
mismatch, n = 400 per corner, at `tt` (27 C, 3.3 V) and the binding corner.
Every PASS below is **schematic-level** (no layout parasitics, not
post-layout, not signoff). `NO EVIDENCE` means exactly that — not "fails",
not "passes". `LOAD CONDITION` marks the one row that states a condition of
verification and has no pass or fail of its own.

| Row | Sibling block | Interface requirement | Target value | Evidence record(s) | Coverage | Verdict |
|---|---|---|---|---|---|---|
| §6-01 | PLL | Reference input | 12 MHz ±0.25% (2500 ppm) crystal/resonator | none | — | NO EVIDENCE |
| §6-02 | PLL | Output jitter (cycle-to-cycle, feeding oversampling clock) | < 5% of one bit period (< 4.17 ns at 144 MHz) | none | — | NO EVIDENCE |
| §6-03 | PLL | Oversampling ratio delivered to bit/edge sync logic | 12× minimum | none | — | NO EVIDENCE |
| §6-04 | Current-mode drivers | Output voltage swing, static | VOH 2.8–3.6 V, VOL 0.0–0.3 V | `driver-static` [`20261020-194710-ca4a45a`](../sim/driver-static/records/20261020-194710-ca4a45a.md) (nominal loads), [`20261222-203015-d83d7fb`](../sim/driver-static/records/20261222-203015-d83d7fb.md) (nominal and endpoint loads), [`20261010-070333-23e660b`](../sim/driver-static/records/20261010-070333-23e660b.md) (nominal loads, earlier PDK pin) | 45, 225 nominal | PASS for VOH and VOL at the [loads measured on each matrix](#external-load-coverage) |
| §6-05 | Current-mode drivers | Driver output resistance | 28–44 Ω | `driver-static` `20261020-194710-ca4a45a` (45), [`20261010-070333-23e660b`](../sim/driver-static/records/20261010-070333-23e660b.md) (225, earlier PDK pin) | 45, 225 | PASS at 45 points. FAIL at 27 of 225 resistor-set points. |
| §6-06 | Current-mode drivers | Rise/fall time | 4–20 ns (10%–90%), matched within 10% | `driver-signal-quality` `20261020-181618-ca4a45a` | 45 | PASS (schematic-level) |
| §6-07 | Current-mode drivers | Output signal crossover voltage | 1.3–2.0 V | `driver-signal-quality` `20261020-181618-ca4a45a` | 45 | PASS (schematic-level) |
| §6-08 | Current-mode drivers | Control interface from UTMI layer | drive enable, OE, TxD+/TxD− | `driver-static` `20261020-194710-ca4a45a` (drive-enable/OE truth table) | 45 | PASS (analog side, schematic-level) |
| §6-09 | Differential receivers | Differential input sensitivity | \|(D+) − (D−)\| > 200 mV | `diff-receiver-sensitivity` `20261020-172719-ca4a45a` (45), `20261020-173124-ca4a45a` (225); `diff-receiver-mismatch` `20261020-202512-a78d2ac` (MC) | 45, 225, MC | PASS (schematic-level) |
| §6-10 | Differential receivers | Common-mode input range | 0.8–2.5 V | `diff-receiver-sensitivity` `20261020-172719-ca4a45a` (45), `20261020-173124-ca4a45a` (225), at VCM 0.8 / 1.65 / 2.5 V | 45, 225 | PASS (schematic-level) |
| §6-11 | Differential receivers | Single-ended receiver thresholds | VIH > 2.0 V, VIL < 0.8 V | `se-receiver-dp-thresholds` `20261020-204606-ea63f5c` (45), `20261020-205102-ea63f5c` (225); `se-receiver-dm-thresholds` `20261020-202908-ea63f5c` (45), `20261020-203356-ea63f5c` (225); `se-receiver-mismatch` `20261020-202608-a78d2ac` (MC) | 45, 225, MC | PASS (schematic-level) |
| §6-17 | Differential receivers | Single-ended receiver output interface to UTMI layer | 1-bit `LineState` status per line (D+, D−), at the oversampling rate; each output within 20.833 ns of `RXD`'s edge, either side (DR-0018) | `receiver-edge-skew` [`20261224-025400-9115eb0`](../sim/receiver-edge-skew/records/20261224-025400-9115eb0.md) (the 24 single-ended-to-differential offsets) | 45 | PASS (schematic-level, the skew window only) |
| §6-14 | Pull-up/pull-down and termination | FS device D+ pull-up | 1.5 kΩ ±5% to regulated 3.0–3.6 V | `dplus-pullup-tolerance` [`20261020-174332-ca4a45a`](../sim/dplus-pullup-tolerance/records/20261020-174332-ca4a45a.md) (45), [`20261020-174658-ca4a45a`](../sim/dplus-pullup-tolerance/records/20261020-174658-ca4a45a.md) (225); at 14.25 kΩ `dplus-pullup-load-14k25` [`20261222-203019-d83d7fb`](../sim/dplus-pullup-load-14k25/records/20261222-203019-d83d7fb.md) (45), [`20261222-204823-b08cc8e`](../sim/dplus-pullup-load-14k25/records/20261222-204823-b08cc8e.md) (225); at 15.75 kΩ `dplus-pullup-load-15k75` [`20261222-203023-d83d7fb`](../sim/dplus-pullup-load-15k75/records/20261222-203023-d83d7fb.md) (45), [`20261222-204827-b08cc8e`](../sim/dplus-pullup-load-15k75/records/20261222-204827-b08cc8e.md) (225) | 45, 225 | PASS (schematic-level, [host load 15 kΩ ±5%](#external-load-coverage)) |
| §6-15 | Pull-up/pull-down and termination | Host-side load condition: downstream port pull-downs | 15 kΩ ±5% on each of D+/D− | applied at nominal 15 kΩ by `dplus-pullup-tolerance` and `driver-static`, and at the endpoint loads by the records under [External load coverage](#external-load-coverage); not a measured result | — | LOAD CONDITION (not graded) |
| §6-16 | Pull-up/pull-down and termination | Control interface from UTMI layer | 1-bit pull-up enable/disable | `dplus-pullup-tolerance` [`20261221-192209-55ced69`](../sim/dplus-pullup-tolerance/records/20261221-192209-55ced69.md) (enabled and disabled states, PU_EN at 0 or VPU); at 14.25 and 15.75 kΩ the four endpoint records of §6-14 | 45; 45, 225 at the endpoints | PASS (analog side, schematic-level, [host load 15 kΩ ±5%](#external-load-coverage)) |

**Moved out of the full-speed table** by DR-0003 Decision 2 (ratified
2026-12-22). The two rows are listed so their handles stay traceable. No
evidence is owed against either until the trigger in `spec/usb2-phy.md` §8.1
fires, and none exists.

| Row | Block | Interface requirement | Target value (historical, as ratified) | Evidence record(s) | Status |
|---|---|---|---|---|---|
| §6-12 | Squelch / envelope detector | Squelch detection threshold | 100–200 mV differential envelope | none | HIGH-SPEED STRETCH (not owed) |
| §6-13 | Squelch / envelope detector | Output interface to UTMI layer | 1-bit `SQUELCH`, at the oversampling rate | none | HIGH-SPEED STRETCH (not owed) |

**Scope notes on the PASS rows.**

- The eleven PASS grades in the table use schematic-derived netlists
  (`design/netlist/*.spice`). A separate §6-14 extraction run passed all
  52 schematic-to-extracted comparisons. Its best trim codes gave 1492.80 Ω
  at tt, 3.30 V, 27 °C and 1478.02 Ω at fs_hl, 3.00 V, 100 °C. Post-layout
  coverage in that run is limited to those two corners.
  [Pull-up extraction record](../sim/dplus-pullup-pex/records/20261124-011843-274376a.md)
- §6-17 is the **skew window only**. The operator ratified it on 2026-12-23
  for this row alone, after the 2026-12-21 measurements it grades
  ([DR-0018](../spec/decision-records/0018-single-ended-receiver-output-skew-window.md)).
  The record bounds each single-ended output against `RXD`, the
  differential receiver's output, which the row's text does not name. Over
  the 45 corners the outputs reach VDD/2 at most 13.48 ns after `RXD`
  (`off_dm`, 20 ns edge, 2.0 V crossover, K → J, ss, −40 °C, 3.00 V) and at
  most 6.40 ns before it, inside the ±20.833 ns window with 7.35 ns and
  14.43 ns to spare. The record's crossing times, its both-low and
  both-high intervals (up to 2.56 ns and 16.44 ns) and `RXD`'s own delay
  carry no bound. The row's static levels are §6-11's.
- The 45-point driver records for §6-04…§6-08 use typical resistor and
  capacitor parameters. The [225-point nominal-load record](../sim/driver-static/records/20261010-070333-23e660b.md)
  also varied those parameters under the earlier open_pdks pin (`c6d73a35`).
  D+ and D− met the §6-04 VOH and VOL limits at all 225 points. Overall, 198
  points passed and 27 failed. All 68 violations were on the §6-05
  output-resistance checks.
- §6-08 is the **analog side only**: the driver honors the drive-enable/OE
  truth table. The UTMI-side obligation is separate (see below).
- §6-09, §6-11: the Monte Carlo records cover local device mismatch only
  (`vary=mismatch`); global process spread is the separate corner axis. In
  `se-receiver-mismatch` the D+ and D− populations are numerically identical
  (same netlist, same seed), so they count as one population, not two
  independent draws (the record discloses this).

**Why three rows have no evidence** — one reason, and it matters:

- **§6-01…§6-03 — PLL.** The PLL is never designed here; it is consumed by
  pinned reference to `2AMLogic/sky130-pll` (`CLAUDE.md`). No PLL record is
  indexed by this report.

**The three handles that are not requirement rows:**

- **§6-12, §6-13 — squelch.** High-speed stretch scope, not full-speed
  commitments (DR-0003 Decision 2, ratified 2026-12-22). The squelch /
  envelope detector has no source block and is not in the porting plan. No
  squelch evidence exists and none is claimed. Section 6 retains the
  ratified target and citation verbatim and labels both historical. Its
  note on row 6-12 names Tables 7-3 and 7-7 as the basis for the 150 mV
  upper limit, which the ratified 200 mV bound exceeds, and sets no
  replacement. The conflict is documented in the
  [DR-0003 citation check](../spec/decision-records/0003-analog-port-scope-and-squelch-disposition.md#the-citation-check-decision-2-asked-a-ratifier-to-make).
- **§6-15 — host pull-downs.** A load condition (DR-0003 Decision 3,
  ratified 2026-12-22). A single-role FS device has no downstream-port
  pull-downs, and none is built here. The pull-up bench (`dplus-pullup-tolerance`) and its
  mismatch and post-layout variants load D+ with 15 kΩ to ground. The
  driver bench (`driver-static`) uses that load for its `voh_*` reading.
  The driver also measures VOH with 1.5 kΩ to 3.6 V (`voh15_*`). Both
  readings are graded against §6-04 pending DR-0004. These are the
  nominal fixtures. The [external load assessment](#external-load-coverage)
  names the records measured at the project and ECN endpoints and lists the
  cases still unmeasured.

**The digital side of §6-08, §6-09, §6-10, §6-17 and §6-16.**
`rtl/usb_utmi_top.v` declares ports for §6-08 (`tx_drive_en`, `tx_oe`,
`tx_dp`, `tx_dn`), for the digitized pad-level inputs behind §6-17
(`dp`, `dm` → `LineState`), and since #866 the input the receive path
recovers the data from, `rxd`, the differential receiver's output of
§6-09 / §6-10 (`spec/decision-records/0015`, proposed): the two rows'
leaf now has its consumer, and the single-ended pair qualifies each cell
and reports SE0, EOP, reset and suspend
(`verification/test_usb_utmi_top.py`, section 7). Since #859 it also
drives `pullup_en` from synchronized `TermSelect`.
[`verification/request-usb-utmi_top.json`](../verification/request-usb-utmi_top.json)
runs the cycle-exact `test_pullup_enable_*` tests for reset, attach and suspend
sequencing. Those tests support the §6-16 digital row
`pullup-control-interface`. The §6 table cites the pull-up bench's static
analog measurements, and the 1.8 V to VPU level shift belongs to integration.

### External load coverage

The downstream port supplies a pull-down on each of D+ and D−. The
project specifies 14.25–15.75 kΩ (15 kΩ ±5%). The benches use 15 kΩ.
[Issue #916](https://github.com/2AMLogic/sky130-usb2-phy/issues/916)
tracks the endpoint runs below. The USB-IF resistor ECN, page 5,
amends Table 7-7 to allow 14.25–24.80 kΩ per line. The 24.80 kΩ case below
checks interoperability. Adopting that value as a project target would require
a separate decision. [Operator ruling on DR-0003](https://github.com/2AMLogic/sky130-usb2-phy/issues/865#issuecomment-7961919009)
· [Application in PR #901](https://github.com/2AMLogic/sky130-usb2-phy/pull/901)
· [USB-IF specification bundle, `resistor_ecn.pdf`](https://www.usb.org/sites/default/files/usb_20_20250603.zip)

Each case below names the record that measures it. 14.25 and 15.75 kΩ are
the project fixture's ±5% endpoints. 24.80 kΩ is the ECN interoperability
case: its result is a measurement, and no verdict in the §6 table rests on
it. All endpoint measurements below passed their schematic-level, deterministic checks.
The cases still unmeasured are listed at the end of this section.

**§6-04 — static driver.** One 45-corner record measures every load, each on
its own copy of the driver:
[`driver-static` `20261222-203015-d83d7fb`](../sim/driver-static/records/20261222-203015-d83d7fb.md).
The two endpoint loads are the repeat tests the sibling TX-DC row specifies.
D+ and D− read the same value at every corner. The nominal VOH and VOL
values equal those of `20261120-231636-18ee366` at every corner. Keep both
VOH measurements while DR-0004 is proposed. [Driver fixture](../sim/driver-static/testbench/driver_static_tb.spice)
· [DR-0004](../spec/decision-records/0004-fs-driver-voh-vol-load-conditions.md)
· [Sibling TX-DC row](https://github.com/2AMLogic/sg13g2-usb2-phy/blob/2123d6a/spec/target-spec.md)

| Driven level on each pin | Load | Kind of load | Grade | Recorded range, 45 corners | Result |
|---|---|---|---|---|---|
| High, `voh_*` | 15 kΩ to ground | nominal fixture | VOH 2.8–3.6 V | 2.99206–3.59288 V | PASS |
| High, `voh15_*` | 1.5 kΩ to 3.6 V | literal §6-04 reading | VOH 2.8–3.6 V | 3.012–3.600 V | PASS |
| High, `voh_14k25_*` | 14.25 kΩ to ground | endpoint | VOH 2.8–3.6 V | 2.99164–3.59251 V | PASS |
| Low, `vol_*` | 1.5 kΩ to 3.6 V | nominal fixture | VOL 0–0.3 V | 0.06901–0.09746 V | PASS |
| Low, `vol_1k425_*` | 1.425 kΩ to 3.6 V | endpoint | VOL 0–0.3 V | 0.07258–0.10247 V | PASS |

**§6-14 — enabled D+ pull-up.** At each load and corner, `PU_EN = VPU` and
D+ is measured for all 16 trim codes. `R_eff = R_load × (VPU − V(D+)) / V(D+)`
uses the applied resistance in ohms, and at least one code must give
1,425–1,575 Ω inclusive. Each endpoint load has its own bench. One value per
bench sets the deck's resistors, `trim.load_ohm` and the two end-code
calculations, and a test fails when a committed file disagrees, so the
grader cannot multiply by a resistance the deck did not apply. The 15 kΩ
bench is unchanged. Each bench selects trim per corner and omits the
regulator and trim storage. [Load-bench renderer](../sim/make_dplus_pullup_load_tb.py)
· [Deck and grader consistency tests](../sim/tests/test_dplus_pullup_loads.py)
· [15 kΩ fixture](../sim/dplus-pullup-tolerance/testbench/dplus_pullup_tb.spice)

| Host load | Kind of load | 45-point PVT record | Best-code R_eff, 45 corners | 225-point resistor-set record | Best-code R_eff, 225 points |
|---|---|---|---|---|---|
| 14.25 kΩ | project fixture, −5% endpoint | `dplus-pullup-load-14k25` [`20261222-203019-d83d7fb`](../sim/dplus-pullup-load-14k25/records/20261222-203019-d83d7fb.md), PASS | 1,475.39–1,527.45 Ω | [`20261222-204823-b08cc8e`](../sim/dplus-pullup-load-14k25/records/20261222-204823-b08cc8e.md), PASS | 1,468.13–1,531.46 Ω |
| 15 kΩ | project fixture, nominal | `dplus-pullup-tolerance` [`20261221-192209-55ced69`](../sim/dplus-pullup-tolerance/records/20261221-192209-55ced69.md), PASS | 1,474.97–1,527.05 Ω | [`20261020-174658-ca4a45a`](../sim/dplus-pullup-tolerance/records/20261020-174658-ca4a45a.md), PASS | 1,467.41–1,531.29 Ω |
| 15.75 kΩ | project fixture, +5% endpoint | `dplus-pullup-load-15k75` [`20261222-203023-d83d7fb`](../sim/dplus-pullup-load-15k75/records/20261222-203023-d83d7fb.md), PASS | 1,474.57–1,526.68 Ω | [`20261222-204827-b08cc8e`](../sim/dplus-pullup-load-15k75/records/20261222-204827-b08cc8e.md), PASS | 1,466.75–1,530.73 Ω |
| 24.80 kΩ | ECN interoperability case, not a project target | `dplus-pullup-load-24k80` [`20261222-203026-d83d7fb`](../sim/dplus-pullup-load-24k80/records/20261222-203026-d83d7fb.md), PASS | 1,473.88–1,527.20 Ω | [`20261222-204837-b08cc8e`](../sim/dplus-pullup-load-24k80/records/20261222-204837-b08cc8e.md), PASS | 1,467.90–1,530.50 Ω |

At every load, two or three codes are inside the window at each of the
45 corners and two to four at each of the 225 points. The best code is
6–10 over the 45 corners and 1–14 over the 225 points, as at 15 kΩ.

**§6-16 — analog enable/disable.** The enabled check is the §6-14
measurement at the same host load. The disabled check sets `PU_EN = 0` at
trim codes 0 and 15 into the same load and requires both D+ readings to be
≤ 0.8 V. That bound is an engineering check taken from the §6-11 receiver
VIL. The interface row has no ratified number. The records are those of
the §6-14 table.

| Host load | Kind of load | Largest D+ with `PU_EN = 0`, 45 corners | Largest D+, 225 points | Result against ≤ 0.8 V |
|---|---|---|---|---|
| 14.25 kΩ | project fixture, −5% endpoint | 0.111 mV | 0.111 mV | PASS |
| 15 kΩ | project fixture, nominal | 0.117 mV | 0.117 mV | PASS |
| 15.75 kΩ | project fixture, +5% endpoint | 0.123 mV | 0.123 mV | PASS |
| 24.80 kΩ | ECN interoperability case, not a project target | 0.193 mV | 0.193 mV | PASS |

Forcing D+ to 0 V or VPU measures leakage current. It has no ratified
current limit and does not depend on the host load, so it stays in the
15 kΩ bench. The digital `pullup-control-interface` tests cover reset,
attach and suspend sequencing.

**Not measured at the endpoint loads.**

- Pull-up local mismatch: the Monte Carlo bench keeps 15 kΩ. [Mismatch fixture](../sim/dplus-pullup-mismatch/testbench/dplus_pullup_mc_tb.spice)
- Extracted pull-up: the extracted-netlist bench keeps 15 kΩ. [Extracted fixture](../sim/dplus-pullup-pex/testbench/dplus_pullup_pex_tb.spice)
- Static driver VOH at 15.75 kΩ and at 24.80 kΩ is unmeasured: the
  [driver fixture](../sim/driver-static/testbench/driver_static_tb.spice)
  applies no such load. No §6 verdict rests on either: the §6-04 PASS is
  scoped to the loads measured. The VOH window is not expected to bind
  at either load. That is an argument from the circuit, not a
  measurement. The §6-04 VOH fixtures for the host pull-down loads,
  `voh_*` and `voh_14k25_*`, are resistors to ground, and the driver is
  powered from `vsup` alone (3.0, 3.3 or 3.6 V over the 45 corners), so
  the pad cannot settle above `vsup`, which is 3.6 V at most: the
  ceiling of the VOH window. A lighter resistor draws less
  current than 15 kΩ at the same pad voltage, so the driver's pull-up
  drops less and VOH settles no lower than its 15 kΩ value at that
  corner. The lowest of those is 2.99206 V, above the 2.8 V floor. The
  recorded 14.25 kΩ endpoint, a heavier load, reads lower at both ends
  (2.99164–3.59251 V against 2.99206–3.59288 V), the direction this
  argument predicts. The margin to the ceiling narrows as the load
  lightens. Closing this gap needs a new `driver-static` case.
- Static driver VOH at 14.25 kΩ and VOL at 1.425 kΩ have 45-point PVT
  coverage only. The 225-point run used the nominal loads. Static VOH
  and VOL have no Monte Carlo record at any load.
- One trim code held across voltage, temperature and host load: every
  pull-up record selects the best code per corner.

## 3. Per-corner results from the landed records (toolchain-smoke scope)

**Read this table with §1's scope statement attached to every cell.** It
characterizes `rtl/utmi_stub.v` — nine flip-flops — not the USB 2.0 PHY. It
is reproduced here because the report would otherwise be citing records
without saying what is in them.

| Corner | Current record | Fmax | Synth cells | Synth area (µm²) | Die (µm²) | Core (µm²) | Util (%) | Wirelength (µm) | STA verdict | DRC | LVS |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `ss_n40C_1v60` | `20260918-214755-fb60e2c-ss_n40C_1v60` | not derivable | 9 | 225.216 | 768.953 | 500.48 | 51.5 | 485 | `unconstrained` | clean (0) | match |
| `ss_100C_1v60` | `20260918-214755-fb60e2c-ss_100C_1v60` | not derivable | 9 | 225.216 | 768.953 | 500.48 | 51.5 | 485 | `unconstrained` | clean (0) | match |
| `tt_025C_1v80` | `20260919-001148-0f7636d-tt_025C_1v80` | not derivable | 9 | 225.216 | 768.953 | 500.48 | 51.5 | 485 | `unconstrained` | clean (0) | match |
| `tt_100C_1v80` | `20260918-214755-fb60e2c-tt_100C_1v80` | not derivable | 9 | 225.216 | 768.953 | 500.48 | 51.5 | 485 | `unconstrained` | clean (0) | match |
| `ff_n40C_1v95` | `20260918-214755-fb60e2c-ff_n40C_1v95` | not derivable | 9 | 225.216 | 768.953 | 500.48 | 51.5 | 485 | `unconstrained` | clean (0) | match |
| `ff_100C_1v95` | `20260918-214755-fb60e2c-ff_100C_1v95` | not derivable | 9 | 225.216 | 768.953 | 500.48 | 51.5 | 485 | `unconstrained` | clean (0) | match |

The nominal corner's row cites the functional-verification record, whose
physical stages are carried forward unchanged from
`20260918-214755-fb60e2c-tt_025C_1v80` (`physical_stages_copied_from` in the
record), so all six rows describe the same post-PDN physical build.

Also identical across all six corners: `route_drc_violation_count: 0`,
`antenna_violation_count: 0`, `clock_skew_ns: 0`, extraction
`26 nets / 25 pins / 0 devices`, LVS `error_count: 0` with the single
warnings-only `topology.power_only_pruned` mismatch every record carries, and
the synthesized cell breakdown `9× sky130_fd_sc_hd__dfrtp_1`. Tool versions
behind these numbers: Yosys `0.69+post`, OpenROAD `26Q3-2276-g4a7cf9b22a`,
KLayout `0.30.12`, `klt` `0.5.0`.

Utilisation and wirelength are the two figures that moved when issue #59
added the power grid (50.25% → 51.5%, 407 µm → 485 µm). The only thing that
changed between the two sweeps is `flow/request-par-utmi_stub.json`'s new
`power` block: the build now inserts tapcells and places fillers explicitly,
which occupy core area the earlier build left empty, and routes met1/met4/met5
straps, which add metal. The netlist is the same nine flip-flops either way.
Die and core area are unchanged — the floorplan is fixed by the request, not
inferred from the design.

### Fmax — why the column says "not derivable"

Every record's `timing.verdict` is `unconstrained` and every timing field is
OpenSTA's unconstrained sentinel, literally `1e+39` ns, at every corner.
`utmi_stub` is nine flip-flops whose D inputs are primary input ports and
whose Q outputs are primary output ports: there is no register-to-register
path to time, and neither `klt place-and-route` nor `klt sta` exposes
`set_input_delay`/`set_output_delay` or a caller-supplied SDC
([klayout-tools#1865](https://github.com/2AMLogic/klayout-tools/issues/1865)).
`1e+39` is a positive number, so a naive `wns >= 0` gate would read it as
enormous margin; `flow/check_records.py` refuses any record that calls it a
pass, and so does this report. **No Fmax figure is available at any corner,
for the stub or for anything else.**

### Area — what the numbers are and are not

The area columns are real measurements of the stub. They are identical across
all six corners because the design is nine flip-flops of a single cell type:
synthesis was run per-corner against that corner's own liberty deck
(`sky130_fd_sc_hd__<corner>`, hashes in each record) and mapped the same nine
`dfrtp_1` instances every time, and P&R was likewise re-run per corner from
the same netlist with the same seed (`1`), producing an identical floorplan.
This is expected for a design this trivial; it is not a sign that corners
were shared or copied.

### Power — a grid that is checked for connectivity, and no power number

There is a real power distribution network, and there is no power
measurement. Those are two separate facts and both are load-bearing.

**The grid exists and is checked.** `flow/request-par-utmi_stub.json`
declares a `power` block, so every current record's
`stages.place_and_route.power` reads `pdn: true` with met1 `FOLLOWPIN` rails,
met4 and met5 straps, met1↔met4 and met4↔met5 connects,
`sky130_fd_sc_hd__tapvpwrvgnd_1` tapcells and the four `fill_*` filler
masters. `klt lvs` reports its separate `power_connectivity` verdict beside
the signal-only compare, and at every one of the six corners it is `match` —
57 instances, zero findings, each supply pin resolved against the net named
in the committed `request-lvs-utmi_stub.json` (see
[`flow/README.md`](../flow/README.md) → "The power-connectivity rule"). That
is a *connectivity* verdict: the supplies reach the cells that need them.

**No committed record contains a power number, at any corner.** The flow has
six stages (synthesis, P&R, STA, extraction, LVS, DRC) plus the nominal
corner's functional-verification stage, and none of them performs power
analysis — no IR drop, no electromigration, no dynamic or leakage figure.
The grid's geometry was chosen to be a working, checkable PDN on this PDK,
not a budgeted one. The post-layout functional run compiles the cell library
**without** `USE_POWER_PINS`, because OpenROAD's as-built `write_verilog`
omits supply connectivity from the netlist it simulates; that is a property
of the netlist format, not a statement that the design is unpowered, and
that stage makes no claim about supplies either way. Power is unmeasured,
not "measured and fine".

### Post-layout functional verification (record `20260919-001148-0f7636d-tt_025C_1v80`)

This stage is standing evidence, not history: it lives on the current
nominal-corner record and it was run against the netlist committed today.

- `functional_verification.status: pass`, 2 of 2 tests, 0 failed, 0 skipped,
  `random_seed: 1`, Icarus 12.0 + cocotb 2.1.0.
- Design under test: `layout/utmi_stub.asbuilt.v` — the as-built gate-level
  netlist, which that record's own LVS stage proves structurally equivalent
  to `layout/utmi_stub.extracted.spice`.
- Testbench: `verification/test_utmi_stub.py`, unmodified from the pre-layout
  run — re-targeted at a different design under test only.
- `sdf_back_annotation: false`. No post-route SDF exists for this design, so
  this is a zero-delay functional-only re-verification, **not** a
  timing-annotated one.
- Nominal corner only: this stage exists at `tt_025C_1v80` and nowhere else.
  The other five corners have no functional-verification stage.

It closes nothing in §6. It is evidence that the post-layout
re-verification *pipeline* works, on the stub.

**This is a standing claim about the committed netlist** (issue #63). The
original `…-9281bc4-…` record named the *pre-PDN*
`layout/utmi_stub.asbuilt.v` as an input and was superseded by issue #59's
PDN re-run, which left the nominal-corner record with no
`functional_verification` stage at all;
`flow/postlayout_verify_utmi_stub.py` now mints its own record through
`run_flow.py`'s record machinery, and the run above is against the post-PDN
netlist that is committed today. The `…-9281bc4-…` figures stand as history
against the netlist they name, and say nothing about the current one.

### Standing caveats that travel with every DRC/LVS verdict above

- The DRC deck is `klt`'s curated sky130 deck (47 rules), not the PDK-native
  signoff deck, with ten enumerated coverage gaps pinned by content hash in
  [`flow/drc-deck-coverage.json`](../flow/drc-deck-coverage.json). Each run
  additionally reports its own per-run coverage: for these records, 10 rules
  never executed (their layers are absent from the stream) and 21 layers
  present in the stream that no rule references — down from 22/18 on the
  pre-PDN records, because the PDN puts real geometry on met4/met5/via3/via4,
  so the rules that reference those layers now execute. A `clean` verdict
  must be read together with both numbers.
- LVS is a KLayout `NetlistComparer` graph-isomorphism compare against P&R's
  own as-built netlist, not against the pre-CTS synthesis netlist.
- Upstream tool gaps filed while producing these records:
  [#1865](https://github.com/2AMLogic/klayout-tools/issues/1865),
  [#1866](https://github.com/2AMLogic/klayout-tools/issues/1866),
  [#1867](https://github.com/2AMLogic/klayout-tools/issues/1867),
  [#1868](https://github.com/2AMLogic/klayout-tools/issues/1868),
  [#2073](https://github.com/2AMLogic/klayout-tools/issues/2073),
  [#2076](https://github.com/2AMLogic/klayout-tools/issues/2076).

## 4. The real UTMI RTL: what exists, and what it is not evidence of

The digital UTMI layer is implemented, simulated, synthesized and routed, and
that is genuinely different from the stub. It is still not §6 row evidence,
for a specific reason: **every §6 row is a requirement on an analog block or
on the PLL**, stating what the digital side needs from it, and a record of
`usb_utmi_top` measures neither. Where a row also has a digital side, §2
describes it.

- What exists: `rtl/usb_utmi_top.v` (the integration top, issue #52/PR #53)
  over `rtl/usb_tx_serializer.v` / `rtl/usb_rx_path.v` and their submodules,
  with cocotb testbenches under `verification/`
  (`request-usb-utmi_top.json`, `request-usb-rx.json`, `request-usb-tx.json`,
  `request-usbfs-model.json`, plus the stub's own) run in CI via
  `npm run check:ci` — see
  [`verification/README.md`](../verification/README.md).
- What that is: RTL-level functional simulation against a behavioral
  ideal-transceiver model, which is exactly the floor `spec/usb2-phy.md` §7
  sets for this milestone.
- What that is **not**: a place-and-route, timing, LVS, DRC or post-layout
  result for the real datapath, at any corner. Those are the flow records
  below. And an RTL simulation against a behavioral model cannot, even in
  principle, evidence an electrical row like §6-04's voltage swing or §6-05's
  output resistance.

**The flow records, named by rule.** Experiment `utmi-top`
([`flow/utmi-top/records/`](../flow/utmi-top/records/)) holds the real top's
flow records. Each one has `design.hdl_toplevel: usb_utmi_top` and
`design.anchors_design_claim: true`, and each is one of three kinds
(`record_kind`). The standing record of a kind is the newest record of that
kind at the corner the kind is read from: `ss_n40C_1v60` for `physical` (the
layout of record, decision record 0017) and `tt_025C_1v80` for the other
two. A record id starts with its
timestamp, so that is the last one in name order. The flow chains records by
the same rule (`latest_record_of_kind` in
[`flow/run_flow.py`](../flow/run_flow.py)). This section names no record id
and copies no count from a run, so a re-mint has nothing to update here.
Records are append-only and each names the one it `supersedes`, so the
account of every earlier run is in the records.

- `synthesis-only`: the gate-level netlist
  [`design/netlist/usb_utmi_top.v`](../design/netlist/usb_utmi_top.v), mapped
  to `sky130_fd_sc_hd` at the nominal corner. The record gives the cell and
  flip-flop counts, the area and the structural findings
  (`stages.synthesize`), and two runs of `verification/test_usb_utmi_top.py`:
  on the RTL, and on the netlist with zero-delay cell models. It declares
  place and route, STA, extraction, LVS and DRC `not_run`.
- `physical`: one record per committed corner. Each times the layout of
  record -- the `ss_n40C_1v60` build, committed as `layout/usb_utmi_top.*`,
  the same DEF at every corner -- and also records that corner's own
  place-and-route rebuild with its extraction, LVS and DRC, a tool-load
  exercise that is not a verdict of record. The `ss_n40C_1v60` record's
  DRC, LVS and ERC supply read are the ones of record.
- `postlayout-verification`: the same suite re-run on the as-built netlist
  `layout/usb_utmi_top.asbuilt.v`, with post-route delays back-annotated from
  the committed layout, at the nominal corner.

Two disclosures apply whichever records are standing:

- The design has **two clocks** — `clk_144` (144 MHz) and `clk_utmi`
  (30 MHz) — and `klt synthesize`'s single `clock_period_ns` describes
  neither separately, so the synthesis record makes no timing claim for
  either domain. The latest physical record at each corner declares both
  clocks to place and route and to `klt sta`, in asynchronous clock groups.
  Each domain is timed and the crossing between them is not. Every physical and
  post-layout record states that it claims no timing closure (`claims.timing_closure: false`).
- `verification/test_usb_utmi_top.py` is run unmodified, and its white-box
  tests read RTL-internal nets by name (`dut.term_select_144` and others).
  Where a gate-level netlist does not keep a name, the test raises
  `AttributeError` before it asserts anything. That is a hierarchy dependence
  of the white-box tests, reported as a failure and not worked around. The
  synthesis record lists the tests that fail this way on the synthesized
  netlist (`stages.gate_level_functional_verification.failing_tests`). The
  post-layout record runs the suite twice on the as-built netlist: the full
  suite, recorded as the disclosure
  (`stages.functional_verification_full_suite`), and the cited run
  (`stages.functional_verification`), which is the full suite minus the
  white-box tests declared in `flow/postlayout_verify_utmi_top.py`. Its
  `testcase_selection.excluded` lists each excluded test, the nets it reads
  and how it failed.

**Signoff citations of the routed top (#118).** The T1 report cites the
standing `physical` record of `usb_utmi_top` for the digital partition's
items 3 (DRC), 4 (LVS) and 11 (power delivery, structural), each re-hashed
against the committed `layout/usb_utmi_top.*` artifacts by `signoff/check.py`.
The gate fails if the manifest cites the artifacts of any other record
(`check_digital_native`), so the citation follows a re-mint with no edit
here. Item 5 (digital) is deliberately uncited: no corner's
`timing.coverage.item_5_eligible` is true (the I/O ports carry no ratified
timing budget, klayout-tools#1865). Since decision record 0017 the six
standing records time the one committed layout, which passes setup and hold
at all six corners under the gating request; that does not make a corner
eligible while its I/O endpoints stay unconstrained.
[`signoff/README.md`](../signoff/README.md) gives every digital item's
citation and status. None of these citations is a §6 row result.

For §6-16, the `pullup_en` tests described in §2 exercise digital sequencing.
The §6 analog evidence table covers the pull-up's static response to
`PU_EN`. Verifying the 1.8 V to VPU level shift requires integration
evidence.

## 5. Provenance

This report is a derived artifact. Everything below is re-derivable with the
commands in §6.

**Generated against**: `main` @ `1d78689` (`1d7868992bc689ac826defb968d474bc3f7a5cb7`).

**Cited evidence records**, hashes as listed in
[`flow/smoke-utmi_stub/records/MANIFEST.sha256`](../flow/smoke-utmi_stub/records/MANIFEST.sha256):

| Record | sha256 |
|---|---|
| `20260915-113028-7d56be5-ff_100C_1v95.md` | `0d37a87e3e89f15f9ff7f4c0b95ae0b31f80f1cd8c4253a734b3ea0e5ef22bc1` |
| `20260915-113028-7d56be5-ff_n40C_1v95.md` | `d378ab259eb3196f048dc7fbbfe30fc1990c7b462eb92ca31173b5534d811892` |
| `20260915-113028-7d56be5-ss_100C_1v60.md` | `626b79f1452f8ed8cf87e1110a237cd8aa9e531896ce69f1fe4d339b31d0c738` |
| `20260915-113028-7d56be5-ss_n40C_1v60.md` | `976c49affcf28a98996da47d1dd48a16ee85ef6539ce1e45b1824b673c4c671c` |
| `20260915-113028-7d56be5-tt_025C_1v80.md` | `a428a1b2b9b86eaf480543ae5ef8bd98540b460b215593360f569b2cfd803849` |
| `20260915-113028-7d56be5-tt_100C_1v80.md` | `417bd4c25748e73ddc911bad037cf005b185f3a201d802530e1c128be6b4aa3c` |
| `20260915-132956-9281bc4-tt_025C_1v80.md` | `99138f03129d4ff503fae4860254eb3e40f0b2518e88983f2dbe46499d0059b1` |
| `20260918-214755-fb60e2c-ff_100C_1v95.md` | `451a5ac5dcfbdae8c20d52749be1deed84102fb1ee71e0885f5c77f841261077` |
| `20260918-214755-fb60e2c-ff_n40C_1v95.md` | `7b81695aa581d8b1094b2b22c330938c8fb31cf887377625d4cf6064f769760b` |
| `20260918-214755-fb60e2c-ss_100C_1v60.md` | `d2b63b0b880654b5fb16d9c62925c56723b4f6c437440e0b2ffe99bb849cccf8` |
| `20260918-214755-fb60e2c-ss_n40C_1v60.md` | `f3432de97325ab85332409378b4740031d8dc13f4a578513544d34c6e32116d4` |
| `20260918-214755-fb60e2c-tt_025C_1v80.md` | `d5df38cd0d49517030d4d729b0a02f2695283a728fe4f136a2ff9fdb2206c072` |
| `20260918-214755-fb60e2c-tt_100C_1v80.md` | `aac6e8d4a7039dc89fa21875acbf48554ce102c5a2e97023bae0313bda2c9b6d` |
| `20260919-001148-0f7636d-tt_025C_1v80.md` | `7da73afc47fa85c56905b74f600935a9b16a30ac546fd98ed43dacf2e26eb6c3` |

**Commits behind those records**: `9281bc4` (#11 / PR #55, six-corner sweep,
flow run at revision `7d56be5`), `6cb5cc6` (#37 / PR #57, post-layout
functional verification, flow run at revision `9281bc4`), `e7aca0b` (#59 /
PR #65, power-grid re-run across all six corners, flow run at revision
`fb60e2c`), and `75a03b7` (#63 / PR #68, re-minted post-layout
functional-verification record against the post-PDN netlist, flow run at
revision `0f7636d`). A record's `git_revision` is the revision the flow *ran
at* — necessarily the parent of the commit that adds it.

**RTL sources on `main` @ `1d78689`**, with the record that measures each:

| Source | sha256 | Measured by |
|---|---|---|
| `rtl/utmi_stub.v` | `b11cf0e00737eff6a01a76a37e08a0508a22827a1a438c3194d891c31750d548` | all fourteen records (`provenance.inputs`) |
| `rtl/usb_utmi_top.v` | `da74d9a87c09317719cff4be9a2ebf315038bddab7336c25725c811bf2a290c1` | no physical-flow record |
| `rtl/usb_tx_serializer.v` | `62f097bcb5c4feee2d1f6ce20f3744fc8d7898ac34a9424fa487a9529deceaca` | no physical-flow record |
| `rtl/usb_tx_framer.v` | `ee88fd2b593fa631a212d41fd00034422e7a8e99caaee96184d943475080952e` | no physical-flow record |
| `rtl/usb_bit_stuffer.v` | `8987568b5bf36d0bfa649c2cb8bfbe7c06a2a3c22df3491d5548820a917ce0c4` | no physical-flow record |
| `rtl/usb_nrzi_encoder.v` | `9ab1f95a877aab538d13784fa02e7c260d173cac851b4c9e9fa78d25ea01bf39` | no physical-flow record |
| `rtl/usb_rx_path.v` | `a87bf71fc3eca750ef3ec1a1f3e8997d7209a4a7ecb4467398d9d138ad696e75` | no physical-flow record |
| `rtl/usb_rx_framer.v` | `2cec795c15feae44da651c8b55063c816bed2398cdfb9760ba6884bc9d6e286b` | no physical-flow record |
| `rtl/usb_rx_cdc.v` | `215cf4620894de0fe36df0b6fe92d1a012528de19a340a2bf2d6565907407d66` | no physical-flow record |
| `rtl/usb_bit_destuffer.v` | `03fc67bcec9eaece476ed46a7cb41fab4000bcd49e18cc7c7bf60f016f1ffc51` | no physical-flow record |
| `rtl/usb_nrzi_decoder.v` | `aa7eef14d8b00c6969ff375007ce34b960a9e2bd8f337d18590d902edad426c3` | no physical-flow record |
| `rtl/usb_bit_sync.v` | `361f9c615d3ef030584384de2f04fe29f43f4b9eb9da8ab95e3e15afdbb3a145` | no physical-flow record |
| `rtl/usb_linestate.v` | `beb5a2f4c30e74d7cd883de9d241edccf5cd8631fcfd0df056d277b2234222a7` | no physical-flow record |

`rtl/utmi_stub.v`'s hash above matches the `provenance.inputs` hash recorded
in all fourteen records, so the freshness rule holds as of `1d78689`: the
evidence still describes the source it names. The other twelve files appear
in no record's `provenance.inputs` at all — that is the "no design-anchored
evidence" finding, stated as a hash comparison rather than a claim.

**Spec source indexed**: `spec/usb2-phy.md` §6 as it stands with DR-0003
Decisions 2 and 3 applied (2026-12-22, #865) and with DR-0018's timing
window for §6-17 (2026-12-23, #900). The file's sha256 when indexed
was `88f1562e3910e9f70e3b3c2f3846848c7d9dc7d15b10dc34bc5cd9d777ca76ba`
(re-read 2026-12-24).
That §6 carries 17 handles: 15 rows in the full-speed table (14 requirements
and the host-load condition §6-15) and the two high-speed stretch rows
(§6-12, §6-13). §2 reads each handle from the `Row` column, so a handle
travels with its row. The `1d78689` snapshot named elsewhere in this section
had 16 table rows and no `Row` column, and the report assigned its handles
by table position. §2 no longer indexes that snapshot.

## 6. Refreshing this report

This report is a manual aggregation, refreshable by the procedure below (a
lint/CI staleness check can follow later; there is none today, so re-run this
whenever `spec/usb2-phy.md` §6 or `flow/*/records/` changes).

```bash
# 1. Validate the evidence trail first. This enforces the append-only rule,
#    the MANIFEST hashes, and the freshness rule (every provenance.inputs
#    hash re-checked against the current tree). If it fails, fix that before
#    touching this report -- a stale record must be re-run, never re-hashed.
python3 flow/check_records.py

# 2. Re-derive the per-corner table in section 3.
python3 - <<'PY'
import glob, json, re
for path in sorted(glob.glob("flow/smoke-utmi_stub/records/*.md")):
    meta = json.loads(re.search(r"<!-- record-meta\n(.*?)\n-->", open(path).read(), re.S).group(1))
    st, par = meta["stages"], meta["stages"]["place_and_route"]
    print(" | ".join(str(x) for x in (
        meta["corner"], meta["record_id"], meta["design"]["anchors_design_claim"],
        st["synthesize"]["instance_count"], st["synthesize"]["area_um2"],
        par["die_area_um2"], par["core_area_um2"], par["utilization_pct"],
        par["wirelength_um"], meta["timing"]["verdict"], meta["timing"]["worst_slack_ns"],
        st["drc"]["status"], st["lvs"]["status"], meta["supersedes"])))
PY

# 3. Read section 2's handles from the first column of the section 6 tables.
#    The full-speed table has 14 requirements and one host-load condition.
#    The stretch table contains the two deferred high-speed rows.
awk '/^## 6\./,/^## 7\./ {
  if (/^\| Row \|/) scope = "full-speed requirement"
  if (/^\| Former row \|/) scope = "high-speed stretch"
  if (/^\| 6-[0-9][0-9] \|/) {
    print ($0 ~ /^\| 6-15 \|/ ? "host-load condition" : scope), $0
  }
}' spec/usb2-phy.md

# 4. Re-derive section 5's provenance block.
git rev-parse HEAD
cat flow/smoke-utmi_stub/records/MANIFEST.sha256
sha256sum rtl/*.v
sha256sum spec/usb2-phy.md   # the spec snapshot section 2 indexes

# 5. Re-derive "which sources any record actually measures".
python3 - <<'PY'
import glob, json, re
measured = set()
for path in glob.glob("flow/smoke-utmi_stub/records/*.md"):
    meta = json.loads(re.search(r"<!-- record-meta\n(.*?)\n-->", open(path).read(), re.S).group(1))
    measured.update(i["path"] for i in meta["provenance"]["inputs"] if i["path"].startswith("rtl/"))
print("measured by at least one record:", sorted(measured))
PY
```

**Rules for a refresh**, so a later pass cannot quietly launder the scope:

1. A record may only move a §6 row off `NO EVIDENCE` if it is a committed
   PASS record whose claim names that row and whose netlist or RTL is the
   design the row is about (for a `flow/` record, `design.anchors_design_claim`
   is `true` **and** `design.sources` name that RTL; for a `sim/` record, the
   claim and `design/netlist/*.spice` provenance). Say its scope
   (schematic-level, post-layout) in the table.
2. A `smoke-utmi_stub` record never evidences a spec row, whatever its
   verdicts say.
3. `unconstrained` timing is never an Fmax and never a pass.
4. Nothing under `spec/` is edited to make this report's verdicts look
   better. Spec changes go through `spec/` with a decision record.

## 7. Relationship to `docs/baseline.md`

[`docs/baseline.md`](baseline.md) stays as the original point-in-time
synthesis/cell-count record for `utmi_stub.v` (2026-08-05) and for
`usb_tx_serializer.v` (2026-08-08), both at the nominal corner only and both
predating `flow/`'s evidence-record convention. It is history, and useful as
the only synthesis number this repo has for real TX-path RTL — that
`usb_tx_serializer.v` figure (142 cells, 1518.9568 µm², `tt_025C_1v80`) is a
`klt synthesize` measurement, not a record under the `flow/` convention, and
carries no corner sweep, no P&R, no timing, no LVS/DRC and no content-hashed
provenance. It is therefore cited here as background, not as §6 row evidence.
This report is the authoritative characterization summary.
