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

The `flow/smoke-utmi_stub/records/` evidence records are a different thing:
the toolchain experiment (`rtl/utmi_stub.v`, a nine-flip-flop smoke test, with
`design.anchors_design_claim: false`). They are evidence about the
**toolchain** and about **nothing in `spec/usb2-phy.md`**. This report does
not copy their results; §3 says where to read them.

The real UTMI digital datapath (`rtl/usb_utmi_top.v` and the modules it
instantiates) has separate digital physical-flow and functional-verification
records. See §4 for the scope of those records.

## 1. Evidence records this report indexes

§2 names the analog sim records row by row, and §1.1 gives the account of
their re-qualification. §1.2 to §1.15 date the digital flow re-mints.

The stub's records are in
[`flow/smoke-utmi_stub/records/`](../flow/smoke-utmi_stub/records/). The
standing record for a corner is the one that no other record `supersedes`.
Superseded records are kept, under the append-only rule in
[`flow/README.md`](../flow/README.md), and are not live evidence. The
committed corners are listed in [`flow/corners.json`](../flow/corners.json)
(decision record
[0001](../spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md),
Decision 5).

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
run of `run_flow.py` then did, and were the nominal corner's committed
outputs. The stub's driver was retired in #1013 and the copies removed in
#1022; the records keep their hashes and the files remain in git history.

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

**Movement table.** The stub records' numeric and verdict fields, and the
`utmi-top` results, were compared between each superseded/new pair:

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
`layout/utmi_stub.asbuilt.v` (since removed, #1022). It cannot be attributed
to the PDK pin alone:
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
`layout/utmi_stub.extracted.spice` (since removed, #1022) gained seven comment
lines that klt `0.10.0` writes with either form of input (`abstract-cell n-well body pin bound to the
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

### 1.8 Real-top records re-minted for the wire-loopback suite's removal (#1001)

The DP/DM wire-loopback cocotb suite is gone: it compiled no RTL, and the
RTL suites already drive the transceiver model it was built to prove. With
it `IdealTransceiver` lost its monitor side, so two standing records hash a
changed testbench file: the synthesis-only record names
`verification/test_usb_utmi_top.py`, and the post-layout record names that
file and `verification/usbfs/transceiver.py`. Both were re-minted at
`4197422`, which carries the removal. The six physical records name neither
file and stand.

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` synthesis-only | `20261224-171527-077ac39-tt_025C_1v80` | `20261225-192150-4197422-tt_025C_1v80` | two byte-identical syntheses; RTL suite 40/40; gate-level 39/40, the standing white-box failure |
| `utmi-top` post-layout | `20261224-180411-077ac39-tt_025C_1v80` | `20261225-192741-4197422-tt_025C_1v80` | parasitics, SDF, annotated FV (38/38 pass) |

**No measured value moved.** The netlist is byte-identical to the committed
`design/netlist/usb_utmi_top.v` (992 cells, 323 flip-flops, 12395.64 µm²)
and the SPEF to the committed `layout/usb_utmi_top.spef`. The post-layout
regression passes 38/38 with the SDF annotated and the full suite 38/40 with
the same two declared white-box tests failing. The SDF-producing session
reads the slacks the superseded record read, setup +3.870 ns and hold
+0.116 ns, and the SDF differs only in its date stamp. No request,
constraint or check changed, and item 5 (digital) stays uncited.

### 1.9 Real-top records re-minted for the SYNC search held after an abort (#1020)

`rtl/usb_rx_framer.v` no longer searches the remainder of an abandoned packet
for SYNC: from a bit-stuff violation or the watchdog until an EOP or sixteen
bit times of idle J, the match is masked. That adds one flip-flop, and
`rtl/usb_rx_path.v` passes the new parameter down. So the synthesized netlist
moved: 992 to 980 cells, 323 to 324 flip-flops, 12395.64 to 12495.73 µm²
(+0.81 %). A changed netlist is a new layout, never a re-pin. The eight
standing records were re-minted at `4d9a248`, which carries the RTL and the
tests that found it, under the pinned klt 0.10.0:

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` synthesis-only | `20261225-192150-4197422-tt_025C_1v80` | `20261226-040151-4d9a248-tt_025C_1v80` | two byte-identical syntheses; RTL suite 40/40; gate-level 39/40, the standing white-box failure; the netlist-delta disclosure of DR-0009 |
| `utmi-top` physical (6 corners) | `20261224-174237-077ac39-<corner>` | `20261226-044522-4d9a248-<corner>` | P&R, extract, LVS and DRC on each corner's own rebuild; four STA sessions on the committed DEF at every corner; ERC at `ss_n40C_1v60` |
| `utmi-top` post-layout | `20261225-192741-4197422-tt_025C_1v80` | `20261226-045412-4d9a248-tt_025C_1v80` | parasitics, SDF, annotated FV (38/38 pass) |

**What moved.** The committed stream is the `ss_n40C_1v60` build's: GDS
`sha256:29cb997b…` (was `82a3f12f…`) and routed DEF `sha256:fc6cae2d…` (was
`dd5e22d6…`). On that DEF all six corners pass, with more setup margin than
the superseded records read: setup WNS +0.997 to +5.202 ns (was +0.363 to
+5.256 ns) and hold WNS +0.072 to +0.197 ns (was +0.067 to +0.185 ns), no
TNS. The worst setup path is a register-to-register path in the framer, as
before, `_876_` to `_803_` at `ss_n40C_1v60`, and the worst hold path the
removal check in the CDC the superseded records name; the lowest hold margin
is now at `ff_n40C_1v95`. The `ss_n40C_1v60` corner's own rebuild: core area
30669.4 µm² (was 30589.3), die 32668.8 µm² (was 32412.6), utilization 44.64 %
(was 44.44 %), wirelength 25404 µm (was 24951), and place-and-route's own
route-stage estimate reads +0.155 ns setup (was −0.414 ns); the gating figure
is `klt sta` on the committed DEF, which reads +0.997 ns setup and +0.111 ns
hold at that corner. The clock trees stand as before with one more register
on `clk_144` (281, was 280; 43 on `clk_utmi`). On the new stream LVS matches
with power match, DRC is clean (0 violations, the pinned deck) and the ERC
supply read is clean (0 findings). The recorded generator was re-run once
more for the item 2 attestation and reproduced the four committed files byte
for byte. The post-layout regression passes 38/38 with the SDF annotated, and
the full suite passes 38/40 with the two declared white-box tests failing. No
request, constraint or check changed, and item 5 (digital) stays uncited.

### 1.10 The layout-of-record record re-minted with the compact ERC report (#954)

The real top's ERC report, `layout/erc-supply-report-usb_utmi_top.json`, was
the largest tracked file (9.5 MB, 280,000 lines) and every layout change
rewrote it. The driver's read now passes `--omit-antenna-tables`, which
keeps the passing gates' rows out of `gates[]` and counts every gate under
`antenna_summary.gates` (`layout/README.md`). Only the layout-of-record
corner's record carries the read, so only that record was re-minted, at
`3aefd84`, the commit that carries the driver change. The post-layout record
names the layout-of-record physical record as its producing run, so it was
re-minted after it:

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` physical (`ss_n40C_1v60` alone) | `20261226-044522-4d9a248-ss_n40C_1v60` | `20261226-174539-3aefd84-ss_n40C_1v60` | P&R, STA, extract and LVS used klt 0.10.0. DRC used the coverage-pinned klt 0.5.0. ERC used klt 0.10.12. |
| `utmi-top` post-layout | `20261226-045412-4d9a248-tt_025C_1v80` | `20261226-175458-3aefd84-tt_025C_1v80` | parasitics, SDF, annotated FV under the pinned klt 0.10.0 (38/38 pass; full suite 38/40, the two declared white-box tests) |

**No measured value moved.** P&R and extraction under klt 0.10.0 wrote
the committed GDS, routed DEF, as-built netlist and extracted netlist byte
for byte, and the record's timing (+0.997 ns setup, +0.111 ns hold), P&R,
LVS and DRC figures equal the superseded record's. The SPEF is byte-identical
and the SDF differs only in its date stamp. The five other corners' standing
records (`20261226-044522-4d9a248-<corner>`) time that same DEF and stand.
The ERC report is 0.5 MB and 14,000 lines, with
`antenna_tables_omitted: true`, one exempt row in `gates[]` and
`antenna_summary.gates` summing to `gate_count` (3,406 `pass_partial`, 1
`exempt`). Under klt 0.10.12 its status is `clean_partial`, not
`violations`: the VPWR tie-cell gate is exempt as a gate on a supply net
(`klayout-tools#9453`) instead of reading `violate`. Items 3, 4 and 11
(digital) cite the new physical record's envelopes and item 7 (digital) the
new post-layout record's, and the verdict is unchanged at 17 of 22.

### 1.11 Real-top records re-minted for the `TxReady` qualification (#1069)

`rtl/usb_utmi_top.v` now acknowledges a byte only if `TxValid` was high on
the edge on which the framer sampled it. Before, a next packet raising
`TxValid` as one ended got a `TxReady` for a byte never taken, and went out
without its first byte. The fix adds one flip-flop, `txvalid_144_q`. So the
synthesized netlist moved: 980 to 995 cells, 324 to 325 flip-flops, 12495.73
to 12496.99 µm². The eight records below were re-minted at `27cc274`, which
carries the RTL and the test that shows the defect, under klt 0.10.0:

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` synthesis-only | `20261226-040151-4d9a248-tt_025C_1v80` | `20261228-191115-27cc274-tt_025C_1v80` | two byte-identical syntheses; RTL suite 41/41; gate-level 40/41, the standing white-box failure; the netlist-delta disclosure of DR-0009 |
| `utmi-top` physical (`ss_n40C_1v60`) | `20261226-174539-3aefd84-ss_n40C_1v60` | `20261228-194430-27cc274-ss_n40C_1v60` | P&R, STA, extract, LVS, DRC and ERC |
| `utmi-top` physical (other 5 corners) | `20261226-044522-4d9a248-<corner>` | `20261228-194430-27cc274-<corner>` | P&R, STA, extract, LVS and DRC |
| `utmi-top` post-layout | `20261226-175458-3aefd84-tt_025C_1v80` | `20261228-195420-27cc274-tt_025C_1v80` | parasitics, SDF, annotated FV (39/39 pass; full suite 39/41, the two declared white-box tests) |

**What moved.** The committed stream is the `ss_n40C_1v60` build's: GDS
`sha256:c6fe02ec…` (was `29cb997b…`) and routed DEF `sha256:834edf4c…` (was
`fc6cae2d…`). On that DEF all six corners pass: setup WNS +1.237 to
+5.367 ns (was +0.997 to +5.202 ns) and hold WNS +0.103 to +0.191 ns (was
+0.072 to +0.197 ns), no TNS. The clock trees have one more register on
`clk_144` (282, was 281; 43 on `clk_utmi`). On the new stream LVS matches,
DRC is clean against the pinned deck and the ERC report reads `clean_partial`
with no violating gate. The recorded generator was re-run once more for the
item 2 attestation and reproduced the four committed layout files byte for
byte. No request, constraint or check changed, item 5 (digital) stays
uncited, and the verdict is unchanged at 17 of 22.

### 1.12 Post-layout record re-minted for the parser's PID decode (#1136)

`verification/usbfs/packets.py` now passes the destuffed bits to the PID
decoder without slicing them first. The file is a hashed input of the real
top's post-layout record, so that record alone was re-minted, at `b1f6d72`,
under klt 0.10.0:

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` post-layout | `20261228-195420-27cc274-tt_025C_1v80` | `20261230-042344-b1f6d72-tt_025C_1v80` | parasitics, SDF, annotated FV (39/39 pass; full suite 39/41, the two declared white-box tests) |

The committed layout did not move. `layout/usb_utmi_top.sdf` changed in its
`(DATE …)` stamp. Item 7 (digital) cites the new record, and the verdict is
unchanged at 17 of 22.

### 1.13 Post-layout record re-minted for the parser's token fields (#1131)

`verification/usbfs/packets.py` now builds the SOF frame number and the token
address and endpoint bits with `bits_of_int`. The file is a hashed input of the
real top's post-layout record, so that record alone was re-minted, at
`d696428`, under klt 0.10.0:

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` post-layout | `20261230-042344-b1f6d72-tt_025C_1v80` | `20261230-072827-d696428-tt_025C_1v80` | parasitics, SDF, annotated FV (39/39 pass; full suite 39/41, the two declared white-box tests) |

The committed layout did not move. `layout/usb_utmi_top.sdf` changed in its
`(DATE …)` stamp. Item 7 (digital) cites the new record, and the verdict is
unchanged at 17 of 22.

### 1.14 Records re-minted for the shared RX monitor (#1238)

`verification/monitors.py` now holds the one RX sampling loop, with the
packet-only `RxError` attribution behind a flag that `test_usb_utmi_top.py`
does not set. The file is a hashed input of both of the real top's records that
run that suite, so the two were re-minted, at `ac8d48c`:

| Experiment | Superseded | New | Scope |
|---|---|---|---|
| `utmi-top` synthesis-only | `20261228-191115-27cc274-tt_025C_1v80` | `20261230-081440-ac8d48c-tt_025C_1v80` | two byte-identical syntheses, same netlist `sha256:eb5707b4…`; RTL suite 41/41; gate-level 40/41, the standing white-box failure |
| `utmi-top` post-layout | `20261230-072827-d696428-tt_025C_1v80` | `20261230-082231-ac8d48c-tt_025C_1v80` | parasitics, SDF, annotated FV (39/39 pass; full suite 39/41, the two declared white-box tests) |

The netlist and the committed layout did not move. `layout/usb_utmi_top.sdf`
changed in its `(DATE …)` stamp. Item 7 (digital) cites the new post-layout
record, and the verdict is unchanged at 17 of 22.

### 1.15 Receiver skew offset re-mint (2026-12-30, #1188)

Removing the previous-level argument from `ReceiverSkew.offset` changed the
UTMI testbench and its transceiver model. Both records below were produced
with klt 0.10.0 at `c476cc8`, after merging the shared RX monitor.

| Experiment | Superseded record | New record |
|---|---|---|
| UTMI synthesis | `20261230-081440-ac8d48c-tt_025C_1v80` | `20261230-102100-c476cc8-tt_025C_1v80` |
| UTMI post-layout | `20261230-082231-ac8d48c-tt_025C_1v80` | `20261230-102817-c476cc8-tt_025C_1v80` |

Both synthesis runs reproduced the committed netlist byte for byte (995 cells,
325 flip-flops). The RTL suite passed 41/41. The pre-layout gate suite passed
40/41, with one synchronizer-depth test reading an internal RTL name.

At `tt_025C_1v80`, extraction reproduced the committed SPEF. The SDF changed
only in its date stamp. All 39 port-observable tests passed with SDF annotation.
The full suite passed 39/41, with the two documented internal-name failures.

### 1.16 Real-top records re-minted for the narrowed framer shift registers (#1363)

`rtl/usb_rx_framer.v` now stores seven history bits in each of its two receive
shift registers; the SYNC and byte windows are each those seven bits plus the
arriving `out_bit`. The framer is sequentially equivalent to its predecessor
under all five parameter sets the requests use. The synthesized netlist is
also sequentially equivalent to the previous one and keeps 325 flip-flops, but
ABC re-mapped its logic (995 to 999 cells, 12496.99 to 12476.97 um2), so this
is a new layout.

| Experiment | Superseded record | New record |
|---|---|---|
| `utmi-top` synthesis-only | `20261230-102100-c476cc8-tt_025C_1v80` | `20261230-130840-e6ebd68-tt_025C_1v80` |
| `utmi-top` physical (6 corners) | `20261228-194430-27cc274-<corner>` | `20261230-134043-6470923-<corner>` |
| `utmi-top` post-layout | `20261230-102817-c476cc8-tt_025C_1v80` | `20261230-134855-bc84c60-tt_025C_1v80` |

The committed stream is GDS `sha256:b5abafde…` (was `c6fe02ec…`) and routed
DEF `sha256:456f0d33…` (was `834edf4c…`). All six corners pass on it: setup
WNS +1.237 to +5.367 ns and hold WNS +0.103 to +0.191 ns, no TNS. The worst
setup and hold slacks at `ss_n40C_1v60` are unchanged (+1.237 ns in the
framer, +0.103 ns in the CDC). The `ss_n40C_1v60` rebuild's die area moved
from 32672.4 to 32621.8 um2, its wirelength from 25204 to 25776 um and its
route-stage slack estimate from +0.795 to +0.170 ns; the gating figure is
`klt sta` on the committed DEF. LVS matches with power match, DRC is clean and
the ERC supply read is clean. The recorded generator was re-run for the item 2
attestation and reproduced the four committed layout files byte for byte. The
SDF-producing session reads setup +4.023 ns and hold +0.223 ns (were +3.990
and +0.193). The annotated regression passes 39/39 and the full suite 39/41,
with the two documented internal-name failures. The RTL suite passes 41/41 and
the pre-layout gate suite 40/41. No request, constraint or check changed.

### 1.17 Post-layout record re-minted for the shared scenario helper (#1404)

`verification/usbfs/scenarios.py` now builds and parses every scenario through
one helper; the scenarios it returns are unchanged. The file is a hashed input
of the real top's post-layout record, so that record was re-minted with klt
0.10.0 at `3a8251b`. The synthesis and physical records do not hash the file
and stand.

| Experiment | Superseded record | New record |
|---|---|---|
| UTMI post-layout | `20261230-134855-bc84c60-tt_025C_1v80` | `20261230-145957-3a8251b-tt_025C_1v80` |

At `tt_025C_1v80`, the SDF changed only in its date stamp. All 39
port-observable tests passed with SDF annotation. The full suite passed 39/41,
with the two documented internal-name failures.

### 1.18 Post-layout verification after the parser CRC change (#1450)

The USB packet parser now checks the CRC directly on the received bits after
the PID. The new run pins `verification/usbfs/packets.py` from `399a8990`
and supersedes `20261230-145957-3a8251b-tt_025C_1v80`.
[Post-layout record](../flow/utmi-top/records/20261230-163047-399a899-tt_025C_1v80.md)

At `tt_025C_1v80`, extraction reproduced the previous SPEF byte for byte.
The SDF changed only in its date stamp. All 39 port-observable tests passed
with SDF annotation. The full suite passed 39 of 41 tests, with the two
documented CDC tests raising `AttributeError` on RTL-internal names.

### 1.19 Real-top records re-minted for the sized watchdog counter (#1502)

`rtl/usb_rx_framer.v` now sizes the missing-EOP watchdog counter from
`MAX_PACKET_CYCLES`: 18 bits at the default, was 32. The abort cycle is
unchanged. The synthesized netlist is sequentially equivalent to its
predecessor on reachable states (the proof is stated in the synthesis record)
and moves from 325 to 311 flip-flops, 999 to 923 cells.

| Experiment | Superseded record | New record |
|---|---|---|
| `utmi-top` synthesis-only | `20261230-130840-e6ebd68-tt_025C_1v80` | `20261230-183252-1cc6c11-tt_025C_1v80` |
| `utmi-top` physical (6 corners) | `20261230-134043-6470923-<corner>` | `20261230-190832-082884e-<corner>` |
| `utmi-top` post-layout | `20261230-185153-a08390e-tt_025C_1v80` | `20261230-193442-a532c6a-tt_025C_1v80` |

The committed stream is GDS `sha256:8fb7330d…` (was `b5abafde…`) and routed
DEF `sha256:b430af01…` (was `456f0d33…`). All six corners pass on it: setup
WNS +1.623 to +5.479 ns (was +1.237 to +5.367 ns) and hold WNS +0.103 to
+0.191 ns, no TNS. The `ss_n40C_1v60` rebuild's die area moved from 32621.8 to
31065.8 um2 and its wirelength from 25776 to 23641 um. LVS matches with power
match, DRC is clean and the ERC supply read is `clean_partial`, as before. The
recorded generator was re-run for the item 2 attestation and reproduced the
four committed layout files byte for byte. The annotated regression passes
39/39 and the full suite 39/41, with the two documented internal-name
failures. The RTL suite passes 41/41 and the pre-layout gate suite 40/41. No
request, constraint or check changed.

### 1.20 FS-only interface after removal of `XcvrSelect` (#1077)

The 39-bit UTMI top includes the sized RX watchdog from §1.19. Removing
`XcvrSelect` reduced the mapped cell count from 923 to 920. Both netlists
have 311 flip-flops. Mapped area changed from 11,868.88 to 11,887.65 µm².
Yosys proved equivalence on every retained output at RTL and after mapping.
All 41 UTMI tests passed at RTL and on the synthesized netlist.
[Synthesis record](../flow/utmi-top/records/20261230-210930-ff90a05-tt_025C_1v80.md)

All six corners timed the same routed DEF. Setup WNS ranged from +1.293 to
+5.479 ns and hold WNS from +0.103 to +0.191 ns. Total negative slack
was zero throughout. The 36 unconstrained I/O endpoints at each corner
keep digital signoff item 5 ineligible. DRC reported zero violations and
LVS matched, including the supply nets. A second run of the layout-of-record
generator reproduced the GDS, DEF, as-built Verilog and extracted SPICE
byte for byte. [Layout-of-record results](../flow/utmi-top/records/20261230-211743-ff90a05-ss_n40C_1v60.md)

At the nominal delay corner, all 39 port-observable tests passed with SDF
annotation. The full suite passed 39 of 41 tests. The two CDC structure
tests reported the missing RTL names `term_select_144` and `txvalid_144`.
[Post-layout record](../flow/utmi-top/records/20261230-212425-5f67e0e-tt_025C_1v80.md)

### 1.21 UTMI port-level and RTL structure suites (#980)

All 39 port-level tests passed on RTL, on the synthesized netlist and in
one SDF-annotated run on §1.20's routed layout. Both synthesis runs
reproduced the committed netlist byte for byte. The routed run used §1.20's
SPEF and SDF with their extraction and STA reports verified by hash.
The two RTL checks of the retained control synchronizers and the TXValid
skew guard passed in their own request.

[Synthesis record](../flow/utmi-top/records/20261230-215816-3e143ea-tt_025C_1v80.md) ·
[Post-layout record](../flow/utmi-top/records/20261230-220439-3e143ea-tt_025C_1v80.md)

### 1.22 Post-layout verification after the shared token CRC5 check (#1653)

The USB packet parser now applies one length check and one CRC5 check to SOF
and address tokens. The new run pins `verification/usbfs/packets.py` from
`5642904` and supersedes `20261230-220439-3e143ea-tt_025C_1v80`.
[Post-layout record](../flow/utmi-top/records/20261231-010431-5642904-tt_025C_1v80.md)

At `tt_025C_1v80`, extraction reproduced the previous SPEF byte for byte.
The SDF changed only in its date stamp. All 39 port-level tests passed with
SDF annotation.

### 1.23 UTMI verification after grouping the stimulus cell writes (#1732)

The UTMI suite now groups the driven writes by bit cell in one pass instead of
rescanning every event for each cell. The assertions are unchanged. The new
runs pin the edited `verification/test_usb_utmi_top.py` and supersede
`20261230-215816-3e143ea-tt_025C_1v80` and
`20261231-010431-5642904-tt_025C_1v80`.
[Synthesis record](../flow/utmi-top/records/20261231-044700-7be667e-tt_025C_1v80.md) ·
[Post-layout record](../flow/utmi-top/records/20261231-045357-56a945a-tt_025C_1v80.md)

At `tt_025C_1v80`, all 39 port-level tests passed on the RTL, on the synthesized
netlist and on the as-built netlist with SDF annotation. The SDF changed only in
its date stamp.

### 1.24 Post-layout verification after the shared seeded payload generator (#1720)

The max-length bulk and isochronous scenario builders now draw their payloads
from one seeded helper. The new run pins `verification/usbfs/scenarios.py`
from this change and supersedes `20261231-045357-56a945a-tt_025C_1v80`.
[Post-layout record](../flow/utmi-top/records/20261231-054929-b834958-tt_025C_1v80.md)

At `tt_025C_1v80`, extraction reproduced the previous SPEF byte for byte.
The SDF changed only in its date stamp. All 39 port-level tests passed with
SDF annotation.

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

## 3. The `utmi_stub` records (toolchain-smoke scope)

The `smoke-utmi_stub` records characterize `rtl/utmi_stub.v`, not the USB 2.0
PHY, and **evidence no §6 spec row**. Their per-corner results are not copied
here. Read them from the standing record of each corner (§1): each states them
in prose and in its `record-meta` block, with its own disclosures, and
[`flow/README.md`](../flow/README.md) describes the flow that produced them.

These limits hold for every flow record, the stub's and the real top's:

- An `unconstrained` timing verdict is never an Fmax and never a pass.
- **No committed record contains a power number, at any corner.** Power is
  unmeasured, not "measured and fine".
- A `clean` DRC verdict is that of `klt`'s curated sky130 deck, not the
  PDK-native signoff deck. The deck's coverage gaps are listed in
  [`flow/drc-deck-coverage.json`](../flow/drc-deck-coverage.json), and each
  run reports its own per-run coverage, which must be read with the verdict.
- An LVS `match` is a compare against place and route's own as-built netlist,
  not against the pre-CTS synthesis netlist.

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
  plus the stub's own) run in CI via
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
- The entire port-level suite in `verification/test_usb_utmi_top.py` runs on
  RTL, on the synthesized netlist and in one SDF-annotated run on the
  as-built netlist. The synchronizer-depth checks in
  `verification/test_usb_utmi_top_cdc_depth.py` run only in a separate
  RTL request.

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

**Record and source hashes** are not copied here. Each experiment's
`records/MANIFEST.sha256` under [`flow/`](../flow/) holds its record hashes,
and each record pins the sources it measured in `provenance.inputs`.
[`flow/check_records.py`](../flow/check_records.py) checks both.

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

# 2. Read section 2's handles from the first column of the section 6 tables.
#    The full-speed table has 14 requirements and one host-load condition.
#    The stretch table contains the two deferred high-speed rows.
awk '/^## 6\./,/^## 7\./ {
  if (/^\| Row \|/) scope = "full-speed requirement"
  if (/^\| Former row \|/) scope = "high-speed stretch"
  if (/^\| 6-[0-9][0-9] \|/) {
    print ($0 ~ /^\| 6-15 \|/ ? "host-load condition" : scope), $0
  }
}' spec/usb2-phy.md

# 3. Re-derive section 5's provenance block.
git rev-parse HEAD
sha256sum spec/usb2-phy.md   # the spec snapshot section 2 indexes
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
