# sim/ -- analog simulation harness and append-only evidence

Analog testbenches, the 45-point sky130 PVT matrix, and the evidence records
produced from them (ngspice, run through `klt sim`). Results are **append-only
evidence**: a record is never edited or deleted; a re-run, even one that
corrects a mistake, mints a new record id and leaves the old one byte-identical.

This directory is the harness plus one experiment directory per block port (see
[`docs/porting-plan.md`](../docs/porting-plan.md)): `smoke-inverter` (harness
acceptance only), `diff-receiver-sensitivity` (#111, first block) and
`se-receiver-dp-thresholds` / `se-receiver-dm-thresholds` (#110) and
`dplus-pullup-tolerance` (#113) and `driver-signal-quality` / `driver-static` (#112) and
`receiver-edge-skew` (#871, the three receivers timed together) and
`dplus-pullup-load-14k25` / `-15k75` / `-24k80` (#916, the pull-up at the
host-load endpoints).

## Provenance and master

- **Master: `2AMLogic/gf180-usb2-phy` @ `0aab24943aa1379026ccebb8e5746580f1eb7947`**
  (`sim/run_corners.py`, `sim/harness/`, `sim/README.md`, `sim/check_records.py`).
  Under REUSE.md "Which repo is master", rule 1 (lineage): this repo's analog
  blocks are ported from `gf180-usb2-phy`, so it is the immediate master.
  Its harness is itself a port of `2AMLogic/gf180-bandgap`'s `sim/harness/`
  (the ancestor `CLAUDE.md` "Harness bootstrap" names); that ancestry is
  documented there and not re-derived here.
- **Nothing is vendored byte-for-byte, and that is deliberate.** The upstream
  modules (`corners.py`, `pdk.py`, `klt_backend.py`, `runner.py`, `report.py`,
  `testbench.py`, `cli.py`, `evidence_lint.py`) embed gf180 constants (the
  `sm141064.ngspice` library, the nine-section gf180 bundles, 125 C and +-10 %
  defaults) and import one another and `verification/check_records.py`, so no
  file is PDK-neutral enough to carry unchanged into a `sim/harness/common/`
  directory. Putting a gf180 file under a "byte-identical" stamp, or editing it
  and calling it vendored, would both misstate provenance. Instead the
  mechanics were re-implemented compactly for sky130 and every upstream file
  read is stamped with its SHA-256 in [`reuse.lock.json`](../reuse.lock.json)
  (`mode: fetched`, full commit). Extracting a PDK-neutral core that both repos
  can vendor needs an upstream refactor and is tracked as a follow-up, not done
  here.
- Carried **mechanics**: experiment/record layout, `<record-id>` and
  `<corner-id>` grammars, one `klt sim` corners request per grid, per-corner log
  retention, append-only rule. **Replaced by sky130 configuration**: model
  library, process sections, PVT axes ([`corners.json`](corners.json)).
  **Not carried**: the local ngspice grid runner (`-j`), passive-skew corner
  bundles, the `typical` alias, `klt_measure` plumbing.

## The corner matrix

[`corners.json`](corners.json) is the single source for request generation,
`--list`, the lint and the tests; there is no second grid.

| Axis | Values | Source |
|---|---|---|
| Process | `tt ff ss fs sf` | `.lib` sections of open_pdks `sky130A` `libs.tech/ngspice/sky130.lib.spice` (confirmed present on this host by `--check-env`) |
| Temperature | -40, 27, 100 C | `spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md` Decision 5 (-40...100 C; no 125 C) |
| I/O supply | 3.0, 3.3, 3.6 V | same record: I/O supply 3.0-3.6 V, `spec/usb2-phy.md` section 5 |

5 x 3 x 3 = **45** unique tuples, swept via the supply source `vsup`
(`klt sim` re-targets it per corner with `alter`). Decision 5's STA corner
matrix covers the 1.8 V core cells only and says the 3.3 V I/O PVT signoff
belongs to the analog blocks; this matrix is that I/O-rail envelope. No
envelope change was made. Corner ids: `<process>_<temp>c_<supply>v`, e.g.
`ss_-40c_3.00v`, `tt_27c_3.30v`, `ff_100c_3.60v`.

PDK identity pinned in `corners.json`: open_pdks
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` (from the ciel-installed tree's `SOURCES` file; records made under the previous pin are listed in `sim/pdk-pins.json`),
model library SHA-256 `17c208a6...e075f64`. The runner refuses to run if the
submitting host's PDK differs from the pin, and a PASS record must show the
klt envelope reporting the same library hash and open_pdks version.

The preflight behind `--check-env` and both runners (`check_env`) reads the installed
library once. The section mapping, the name of every `.lib` section the library declares
(the Monte Carlo runner checks `tt_mm` and its siblings against them) and the `lib_sha256`
the pin and the execution-host checks compare all come from that one read's bytes, so a
library replaced on disk mid-preflight cannot be checked as one file and recorded as
another (issue #796).

## Layout

```
sim/
  corners.json                 the 45-point matrix + PDK identity (id pvt45-mos)
  corners-resistor-sets.json   the supplemental 225-point resistor-set matrix (id pvt225-mos-rc)
  run_corners.py               runner (stdlib only): --list, --check-env, <experiment>
  check_records.py             toolchain-free record lint (also run by `npm run lint`)
  make_se_receiver_tb.py       shared source rendering the se-receiver dp/dm testbench inputs (--check)
  make_receiver_skew_tb.py     shared source rendering the receiver-edge-skew deck and tb.json (--check)
  make_dplus_pullup_load_tb.py shared source rendering the three dplus-pullup-load-* decks and tb.json (--check)
  harness/                     matrix.py results.py runner.py evidence_lint.py append_only.py
  tests/                       toolchain-free tests (pytest)
  <experiment-slug>/           e.g. smoke-inverter
    testbench/                 tb.json (analysis, measurements, harness bounds) + netlist body
    netlist-snapshots/<record-id>.spice   frozen netlist as simulated (an in-deck .include is inlined; see the snapshot convention below)
    corners/<record-id>/       evidence directory for one run:
        evidence.json            manifest: status, job id, versions, PDK identity, SHA-256 of every file
        request.json             the resolved `klt sim` request
        report.json              the raw klt result envelope
        tb.json corners.json     testbench and matrix as of the run
        klt-stderr.txt
        <corner-id>.log          raw ngspice log, one per corner
    records/<record-id>.md     append-only summary record
```

`<record-id>` = `<YYYYMMDD>-<HHMMSS>-<short-git-sha>`. A record has the fields
`Record ID, Status (PASS|FAIL), Claim, Netlist provenance, Corner matrix run,
Statistical convention, Result, Links (cites the evidence.json SHA-256),
Timestamp / author, Supersedes`. A `FAIL` record (backend error, missing or
failed corners) is valid evidence and is kept; it never counts as coverage.

**Snapshot convention**: the snapshot is the netlist *as simulated*. A deck with
in-deck `.include` lines is frozen with each included file inlined after it, in the
one shared format all runners emit (`snapshot_body` in `sim/harness/runner.py`: a
`* ---- included: <path> ----` banner line, then the file's bytes), so the snapshot
reproduces the simulated circuit -- a deck whose DUT sits behind an `.include` has no
device cards by itself -- and is never byte-identical to the deck staged into the
artifact store, which would trip `committed_duplicates` on every re-run. A deck with
no in-deck `.include` freezes as the bare deck bytes. A runner refuses to overwrite
an existing snapshot: evidence is append-only.

## Running

```bash
python3 sim/run_corners.py --check-env          # PDK, library, the five sections
python3 sim/run_corners.py --list               # the 45 points

# Debug one corner locally (never recorded):
python3 sim/run_corners.py smoke-inverter --backend local \
    --corner ss --temp -40 --supply 3.6 --no-write

# The full grid: one `klt sim` request, submitted explicitly to the batch fleet.
python3 sim/run_corners.py smoke-inverter
```

Rules the runner enforces: the 45-point grid is a single `klt sim --backend
batch` request (`KLT_SIM_BACKEND=batch` on dispatch hosts) and is **never** run
as a local ngspice grid; a batch error fails the run (a `FAIL` record keeps the
attempt) and does not fall back to local; a subset can only be a local
single-corner `--no-write` probe.

Reproduce a record: re-run the command above on a host with the pinned PDK; it
mints a new record id. Compare corner values with the old record's
`report.json`. Never edit the old one. To supersede, pass
`--supersedes <record-id>`.

### Spec-row limits in the request (`harness/spec_limits.py`, issue #401)

The grader credits a spec row only for a bound `klt sim` itself checked: an
envelope whose request declared no `limits` grades `no_limits_checked`, however
this repo's own post-hoc records read. For a bench mapped in `BENCH_ROWS`,
`run_corners.py` writes `measurements[].limits` into the request, generated
from the ratified row table `signoff/spec/analog-rows.json` (`ROW_BOUNDS`
holds each row's numbers once; a bench maps measurement names to row ids, never
to values), and fails closed if the mapping references a row the table does not
declare, a measurement the testbench does not define, or a tb.json check that
is not the row's own numbers. After the run the harness re-derives the same
verdicts from the tb.json checks and the record states both sides
("Spec limits (envelope) and harness cross-check"); any per-corner
disagreement is a problem that fails the record. Engineering-only bounds
(truth tables, leakage, per-supply logic levels) stay harness checks: klt
limits are absolute `min`/`max`, and a spec row without a number (6-08, 6-10,
6-16) is evidenced by the envelope's other rows rather than a limit. A mapped
measurement may be a derived `expr` (ngspice evaluates it after the
analysis; `dplus-pullup-tolerance`'s two extreme-code resistances are the
first example) -- klt grades an `expr` entry's `limits` exactly like a
`.meas` card's.

## Stored evidence (fleet artifact store)

New recorded runs do not commit their raw outputs. `run_corners.py` stages the request, frozen
testbench/matrix, klt report and stderr, every per-corner `.log` and `evidence.json` under
`sim/.work/.stage/<bench>/<record-id>/` (git-ignored), puts each object with
`klt artifact put --manifest manifests/artifacts/<bench>-<record-id>.manifest.json`, and commits only:

- `manifests/artifacts/<bench>-<record-id>.manifest.json` (every `uri` is `artifact:<key>`),
- `sim/<bench>/records/<record-id>.md` with a **Stored evidence** table (name, size, sha256),
- the netlist snapshot `netlist-snapshots/<record-id>.spice` (small, source-like; stays in
  git; the snapshot convention above applies here too: a bench with an in-deck `.include`
  freezes the included file inlined, and the runner writes it -- never by hand).

The frozen `tb.json` and `corners.json` of a `run_corners.py` record are the bytes the run loaded
its configuration from: the runner reads each live file once, before it builds the request, and
stages those bytes, so a testbench or matrix edited while the grid runs cannot put inputs the run
did not use into the record (issue #779).

`python3 sim/run_store_evidence.py <bench> <staged-dir>` does the same for a staged campaign
directory (e.g. Monte Carlo output under `sim/.work/`), writing `sim/<bench>/campaigns/<run-id>.md`.

**No fallback.** Needs `$KLT_ARTIFACT_BROKER` (never written to the repo or argv), a klt with
`artifact put` (klayout-tools `7e3561f` or later) and a reachable broker; all three are checked
before anything is simulated. Otherwise the run exits 4 with nothing committed, and no flag commits
bytes instead. If a put fails after the grid, the staged files stay under `sim/.work/.stage/`.
Zero-byte files cannot be stored (a manifest entry needs size >= 1); they are listed in the table
with size 0. The manifest klt wrote is read once, after the last put: the committed bytes, the
Stored evidence table and the citation digest all come from that one read, so the scratch manifest
cannot change between its validation and its publication, and no runner reopens the published file
to cite it (issue #799). A staged directory of nothing but zero-byte files puts nothing, so klt
writes no manifest: `run_store_evidence.py` exits 3 with nothing written rather than a summary
with no manifest to cite.

Fetch with `klt artifact get`; check with `klt artifact verify manifests/artifacts/<name>.manifest.json`
(needs the broker, so CI does not run it). CI (`scripts/check_artifact_manifests.py`, in `lint.sh`)
validates schema, `artifact:` URIs only, and that no stored object's bytes are also committed. The
record lint checks a stored record's manifest citation and table, and every stored campaign
summary's, in any experiment (issue #806); it cannot re-derive the PASS verdict
from raw bytes it does not have. Re-derive from `klt artifact get` output when auditing. Historical
committed `corners/<record-id>/` evidence is unchanged and still linted in full; the `.gitignore` log
exception was dropped so new logs cannot be re-admitted.

## Append-only rule and lint

`python3 sim/check_records.py --base-ref <ref>` (wired into
`.github/scripts/lint.sh`, hence `npm run lint` and the `flow-records` CI job,
which already fetches full history and exports `FLOW_LINT_BASE_REF`) needs only
python3 and git. It fails on:

- any file under `sim/*/records/`, `netlist-snapshots/`, `corners/`, `campaigns/` that is
  modified, deleted or renamed relative to the merge base with the base ref
  (new files are fine); an unresolvable base ref also **fails**. That posture
  — merge base, fail closed — lives in `harness/append_only.py`, which
  `flow/check_records.py` calls for the digital-flow evidence too, so one rule
  has one implementation (issue #276);
- missing record fields, an id/filename mismatch, a snapshot or evidence
  directory no record cites, a missing or hash-mismatched referenced file;
- a `PASS` record whose raw envelope does not re-derive as a complete grid:
  exactly the 45 matrix tuples once each, every simulation `pass`, every
  expected measurement finite and inside the `tb.json` bounds, a request that
  is the sky130 matrix (no gf180 library, `typical`, 125 C or +-10 % supply),
  a batch job id, and a snapshot hash equal to the envelope's netlist hash;
- for the Monte Carlo experiments (`testbench/mc.json`, see "diff-receiver-mismatch,
  se-receiver-mismatch" below): a record whose requests are not the batch, mismatch-only,
  staged-pinned-model requests `mc.json` generates, whose control deck is not the nominal deck
  plus the declared skew, whose reports do not show the pinned models executed on every shard,
  whose sample sets do not pin the committed reports by hash, or whose `klt yield` reports do
  not re-grade as a PASS (yield claim, sample size, detected negative control, non-zero spread).
- a stored campaign summary (`campaigns/*.md`, issue #806) with no manifest citation, one
  naming a file not in the repo or by a sha256 it does not hash to, or a Stored evidence table
  that does not list exactly the manifest's objects. Every experiment's summaries are checked,
  whatever testbench it has and without a `records/<id>.md` of their own: a standalone
  summary, a superseded run kept for its stored bytes included, is an evidence record in its
  own right.

Self-tests: `python3 -m pytest sim/tests` (matrix, request, mocked batch
success/failure, git-fixture append-only cases). CI never submits a job.

## smoke-inverter

Harness acceptance only: one thick-oxide (`sky130_fd_pr__nfet_g5v0d10v5` /
`pfet_g5v0d10v5`, W 1/2 um, L 0.5 um) CMOS inverter at the I/O rail in three
static states (output high, output low, self-biased switching threshold).
Measurements: `voh_v`, `vol_v`, `vm_v`, `isup_ua`. The bounds in `tb.json`
(for example VOH within 5 % of the rail, VM between 0.3 and 0.7 of the rail,
a 3 % VM spread across the grid so that corner sections and temperature are
shown to take effect) are harness plausibility bounds, **not** USB electrical
claims. Measurements are `.meas dc` cards over a two-point dummy sweep.

Records: see `sim/smoke-inverter/records/`. The first attempt
(`20261009-092814-47b5f79`) is kept as failed evidence: the fleet runner
(klt 0.5.0) refused a 0.7.0 client request, so all 45 corners errored.

## diff-receiver-sensitivity

The sky130 differential receiver (`design/differential_receiver.sch`) at
common-mode 0.8 / 1.65 / 2.5 V, one receiver instance per common-mode point in
one deck, so the single 45-corner `klt sim` request yields 135 individually
named PVT x common-mode results (`*_cm0p80_*`, `*_cm1p65_*`, `*_cm2p50_*`).
The method, thresholds and output bounds are declared in
`testbench/tb.json` (`record.method`, `checks`) and repeated in every record.
`tb.json` extensions used here (all optional; smoke omits them):

- `include`: design netlists appended to the deck body, so the immutable
  snapshot contains the exact circuit simulated.
- `record`: prose for the record (`netlist_provenance`,
  `statistical_convention`, `bounds`, `footer`, `method`, `detailed`).
  Defaults are the smoke wording, so smoke records render exactly as before;
  `detailed` adds per-measurement ranges and lists every failure with its
  corner id.
  Since the limit-carrying re-run (issue #401), `diff-receiver-sensitivity`'s
  request carries `measurements[].limits` for row 6-09 (the input-referred
  threshold at each of the three common-mode conditions; 6-10 has no number
  and is evidenced by those limits holding at every condition); see
  "Spec-row limits in the request".

Records: `diff-receiver-sensitivity/records/`. No Monte Carlo is run; each
record says so. Record `20261009-121939-0555da1` ran on fleet runner klt 0.5.0
against client 0.7.0 (its provenance line shows the client; `report.json` has
`runner_compatibility: mismatch`, version check `warn`); all 45 corners
returned finite `.meas` values in the raw logs. Record
`20261020-172719-ca4a45a` supersedes it: the same 45 points on fleet runner klt
0.7.0, `runner_compatibility: match`, with no version-check override in its
request (the history is under Known limits).

## diff-receiver-pex

Post-layout (parasitic-extraction) evidence for the differential receiver, and
the repo's first `klt pex` bench (#281). One `klt pex` call runs **two legs**
from the same request (`testbench/tb.json`, the sensitivity bench's
measurements, analysis and checks): a schematic leg and an extracted leg of the
committed leaf GDS (`layout/analog/differential_receiver/
differential_receiver.gds`). The DUT is reached through exactly one in-deck
`.include` in `testbench/diff_receiver_pex_tb.spice` -- `klt pex` requires the
deck itself to carry the DUT reference and refuses a request-level `include`
array. On the schematic leg that `.include` names
`testbench/differential_receiver_pex_dut.spice`, a shim equal to
`design/netlist/differential_receiver.spice` except that the `.subckt` pin
order is reordered to the extracted header's, so one positional instance line
serves both legs. Electrical identity is not assumed: the equivalence gate, the
shared exact-pair gate every leaf bench uses (`sim/harness/pex_equivalence.py`,
described under the other leaf benches below), requires the run's schematic leg
to reproduce the committed 45-point sensitivity report
(`diff-receiver-sensitivity/corners/20261020-172719-ca4a45a/report.json`) at
relative deviation <= 1e-6, an envelope status of `pass`, and a delta carrying
exactly the requested corners x measurements pairs (36 rows), each once -- rows
lifted from unrequested corners of the 45-point reference fail, not pass
vacuously.

Cold start:

```bash
python3 sim/diff-receiver-pex/run.py --dry-run    # pre-flight, no extraction
python3 sim/diff-receiver-pex/run.py              # batch run, equivalence gate, staging
```

The default grid is a deliberate two-corner subset (`tt_27c_3.30v` plus
`sf_100c_3.00v`, the binding corner of the committed 45-point record), not the
frozen matrix: a subset cannot be committed as `corners.json`
(`sim/harness/matrix.py` approves only `pvt45-mos` and `pvt225-mos-rc`), so raw
evidence lives in the fleet artifact store (manifest under
`manifests/artifacts/`, fetch with `klt artifact get`; no `corners/` directory
is committed), staged with `python3 sim/run_store_evidence.py
diff-receiver-pex <stage-dir>` into `campaigns/`, with records under
`diff-receiver-pex/records/`.

## diff-driver-pex

Post-layout (parasitic-extraction) evidence for the FS line driver leaf
(#404), built on the #281 method: each bench's committed request restructured
with exactly one in-deck `.include` (the swap point), a pin-order shim
(`testbench/differential_driver_pex_dut.spice` -- the design netlist with the
`.subckt` pins in the extracted header's alphabetical order) and the deck's
instance lines reordered to the same sequence. One `klt pex` call per bench
(static: `tb-static.json`, rows 6-04/6-05/6-08 at tt + `fs_-40c_3.60v` +
`sf_-40c_3.60v`; signal quality: `tb-sq.json`, rows 6-06/6-07 with the
decision-record 0008 crossover load, at tt + `fs_100c_3.60v` +
`sf_-40c_3.60v` + `fs_100c_3.00v` -- each bench's binding corners, derived
from its committed 45-point record's margins). The shared equivalence gate
checks exactly the corner and measurement pairs requested in `tb-static.json`
or `tb-sq.json`, and -- because the driver's extracted leg is expected to fail
-- skips the envelope-status row these two benches would otherwise fail on: the
verdict and the exit code cover the schematic leg alone, and the extracted
outcome is read from the record's `klt pex` status, never from the exit code.
The committed runs reproduced all 171 static pairs and all
204 signal-quality pairs at zero relative deviation. By default, or with
`--bench both`, the runner finishes static and then signal quality and returns
the first nonzero exit code.

Both benches extract with `--resistance-graph --resistance-network`
(`Bench.resistance_graph` and `Bench.resistance_network`; the second requires the
first, enforced where the `Bench` is built). The driver's two pad leads (DP, DM:
one device face and one promoted top-level pin) are the shape the legacy
per-fragment series sum over-charges -- a wide, short contacted device head counted
along its long axis -- and on klt 0.10.0 (which carries klayout-tools#7028 and
#7029) the resistance graph solves each as a two-terminal path between its device
face and its pin, `klt pex` writing that `selected_resistance_ohm` as the net's
lumped R: `RDP_t0` 26.93 ohm and `RDM_t0` 27.18 ohm, against 790.1 / 790.4 ohm from
the same release's legacy kernel and 1993.2 / 1993.5 ohm from the klt 0.9.3 producer
of the first records. Every other net keeps its established model unless the network
mode reduces it: on klt 0.10.0 the graph solved two-terminal nets only, so of the
leaf's 47 nets 14 fell back `graph_too_large` (both supply rails and 12 wide
internal nets) and 31 fell back `terminal_count_not_two`, and
`--resistance-network` replaced none of them (31 x `terminal_mismatch`);
`extraction.resistance_graph` in each envelope lists the outcome per net.

```bash
python3 sim/diff-driver-pex/run.py --dry-run    # pre-flight, no extraction
python3 sim/diff-driver-pex/run.py              # batch runs, equivalence gates, staging
python3 sim/diff-driver-pex/run.py --bench static    # one bench only
```

The records `20261121-013701-e0b9d95-static` FAIL and
`20261121-015751-e0b9d95-sq` ERROR (klt 0.9.3, legacy extraction) are **not**
item-7 citable evidence: the MIM capacitors and both resistor families extract
cleanly on the curated deck (`cap_mim` 4:4, re-bound to the same wrapper subckt),
but every pad-referred row was dominated by the parasitics-model artifact of which
the graph mode removes the pad-lead share only. `attribution_walk.py` reproduces the
legacy extractor's number from the GDS alone and attributes it per fragment.
Upstream owners: klayout-tools#7028 (kernel direction) and klayout-tools#7029
(graph terminal on a promoted pin). Record `20261216-232644-c6efd11-static`
(REFUSED: a recorded tool refusal, not a measurement) closed the graph-mode route on
klt 0.10.0: the graph solved the two pad leads and nothing else, and a single-corner
attribution probe showed the residual legacy arms -- led by each series resistor's
inner-head arm, 124.5 / 157.8 ohm -- still setting the pad-referred rows at five to
seven times their schematic values. Upstream owner of that gap: klayout-tools#9965.

**Measured on klt 0.10.9 (records `20261221-110559-99ee65e-static` FAIL and
`20261221-113007-99ee65e-sq` ERROR, both benches on the batch fleet; the
producer is a throwaway klt 0.10.9 first on `PATH`, per signoff/README.md "How to
re-run the grading").** The #9965 fix (klayout-tools#9966) moves 26 of the 47 nets
onto a Kron-reduced terminal network, so the static leg measures the same three
corners it always did (153/171 rows pass; rows 6-05 VOL and 6-08 output resistance
fail at 5.4-8.1x their schematic values, numerically the 2026-12-16 probe at tt) and
the signal-quality leg measures where it used to error (164/204 pass; rise/fall
23.5-30.1 ns against 4-20 ns, cross-line ratios 0.80-0.85 and 1.10-1.12 against
0.9-1.1, crossover 2.13 V against 2.0 V at `fs_100c_3.60v`). The residual is a
different gap from #9965's: the graph refuses both pad-current nets (`$22`,
`$36`, 1432 graph terminals each) and the output-stage gate nets (`$16`, `$30`,
87 each; `$15`, `$29`, 141 each) against the default 64-terminal cap. The cap
counts every via landing before the #9966 card-terminal grouping is applied at
emission, so 17 nets keep the legacy star (13 `graph_too_large`, 4
`pair_resistance_unavailable`). A cap raise is not a harness option: with `--resistance-graph-max-terminals 256` the
extraction had not returned after 2400 s on one core (556 s at default caps), as
the 2026-12-16 all-caps probe had not in 2335 s. Upstream owner:
klayout-tools#10135. The attribution probes stored with each record show what the
residual carries: nulling all 1,281 legacy star arms and keeping the graph-derived
networks and the pad-lead scalars restores every graded signal-quality row at tt
and brings VOL inside its bound, while output resistance still reads about 62 ohm
against the 28-44 ohm bound on the graph-solved pad leads alone -- a projection that
a clean extraction would miss row 6-08 for a reason of the layout, to be confirmed
only by that clean extraction. Neither record is item-7 citable. Evidence in the
fleet artifact store (`campaigns/`, no `corners/` committed).

## se-receiver-dp-pex, se-receiver-dm-pex, dplus-pullup-pex

Post-layout (parasitic-extraction) evidence for the two single-ended receivers
and the D+ pull-up (#403), one bench per leaf, each following the
diff-receiver-pex pattern above: one `klt pex` call runs the schematic and the
extracted leg of the committed leaf GDS from the same request, through a
pin-order shim (the design netlist with only the `.subckt` declaration line
reordered to the extracted header's alphabetical pin order; the deck's DUT
instance lines carry their nets in that order) and exactly one in-deck
`.include`. Each bench is a deliberate two-corner subset: `tt_27c_3.30v` plus
the binding corner of the leaf's committed 225-point resistor-set record
(`ff_lh_100c_3.00v` for both receivers, `fs_hl_100c_3.00v` for the pull-up) --
the binding corner may be a resistor-set section, which the request expresses
as that section's process name.

All five leaves use the equivalence gate in `sim/harness/pex_equivalence.py`,
covered by `sim/tests/test_pex_equivalence.py`. The gate requires an envelope
containing every requested (corner, measurement) pair exactly once, with finite
schematic values matching the committed reference at relative deviation <=
1e-6. Rows from any other corner in the reference fail the gate. Four of the
five leaves additionally require the envelope's own top-level status to be
`pass`; the two driver benches (`Bench.check_nonzero_envelope`) do not, because
their extracted leg is expected to fail and that status reports it -- their
equivalence verdict, and so their exit code, covers the schematic leg alone.
The receiver benches carry 7
of the committed bench's 8 measurements: `vref_v` probes a DUT-internal node by
name and is not extraction-portable (2AMLogic/klayout-tools#6990). `run.py` also
grades the extracted leg (`grading.json` in each run's manifest): the receivers
against the bench's own window/output-level checks, the pull-up through
`sim/harness/trim.py` over the 16 extracted code voltages.

Each leaf calls `sim/harness/pex_runner.py` with its leaf name, committed
reference record and bench directory. The runner reads the deck path from the
request and the pin-order shim path from the deck's `.include`. It stages those
files relative to the testbench directory. When an input lives elsewhere in the
repository, it stages the request, deck and direct includes at their repository-
relative paths under the run's `repo-inputs/` directory. The driver also names
the static and signal-quality variants for its requests and run IDs.
`sim/tests/test_pex_runner.py` exercises all five entry points. The single-ended
receivers share extracted-leg grading in `sim/harness/se_receiver_pex.py`.
The pull-up's trim evaluator lives in its own `run.py`. Both read each requested
corner's id, supply and raw extracted measurements through
`pex_equivalence.extracted_corners`, the one traversal in `sim/harness/pex_equivalence.py`;
it is a view of the delta rows for grading, and the equivalence gate there stays
the authority on which rows are valid and on the exit code. The differential
receiver and driver write `equivalence.json` only.

Cold start (one leaf shown; the other two differ only in directory):

```bash
python3 sim/se-receiver-dp-pex/run.py --dry-run    # pre-flight, no extraction
python3 sim/se-receiver-dp-pex/run.py              # batch run, equivalence gate, staging
```

Outcome as committed: both receivers PASS (threshold moves -1.1 mV at tt,
+0.1 mV at the binding corner; every extracted-leg check holds); the pull-up
FAILS its ratified window at both corners -- the committed layout's contacted
poly heads add ~1.6-2.1 kohm per ladder-node stub, so no trim code reaches
[1425, 1575] ohm (best code 15 at 3720.78 ohm at tt); bounded layout iteration
in issue #414. Records under each bench's `records/`, evidence in the fleet
artifact store via `python3 sim/run_store_evidence.py <bench> <stage-dir>`.

## se-receiver-dp-thresholds, se-receiver-dm-thresholds

The sky130 single-ended D+ / D- receivers (`design/se_receiver_dp.sch`,
`design/se_receiver_dm.sch`), one experiment per line: the line input swept
0-3.0 V in 1 mV steps at each of the 45 PVT corners. Measured: the first
rising crossing of the output through VDD/2 (`vth_v`) and the last crossing
in either direction (`vth_last_v`), the output maximum over 0-0.8 V and
minimum over 2.0-3.0 V, the 0.8 V / 2.0 V boundary probes, the internal
`VREF` and the supply current. Two check keys were added to `tb.json`
`checks` for this row (both optional, used nowhere else):

- `gt` / `lt`: exclusive bounds. The ratified row needs the threshold
  *strictly* inside (0.8, 2.0) V, and `min` / `max` are inclusive, so an
  endpoint value would otherwise pass.
- `same_as: {"measure": <name>, "tol": <abs>}`: the measurement must equal
  another measurement of the same corner within `tol`. Used to require
  `vth_last_v == vth_v` within one sweep step, so a response that crosses
  more than once (non-monotonic) fails, as does an inverted one (no rising
  crossing at all).

Since the limit-carrying re-run (issue #401), both benches' requests carry
`measurements[].limits` for row 6-11 on `vth_v` (the row's inclusive
0.8/2.0 V endpoints; the tb.json check stays strictly `gt`/`lt`, so an
endpoint value would pass the envelope and fail the harness cross-check --
surfaced per corner, never absorbed); see
"Spec-row limits in the request".

Records: `se-receiver-dp-thresholds/records/`, `se-receiver-dm-thresholds/records/`.
No Monte Carlo is run; each record says so. The first 45-point pair,
`20261009-142213-484240f` (D+) and `20261009-142853-484240f` (D-), ran on fleet
runner klt 0.5.0 against client 0.7.0 with the version check in `warn` mode, as
above; `20261020-204606-ea63f5c` and `20261020-202908-ea63f5c` supersede them
(fleet runner klt 0.7.0, `runner_compatibility: match`).

The D+ / D- pair is not hand-synchronised: `sim/make_se_receiver_tb.py` renders
both `tb.json` files and all four `se_rx_*_tb.spice` decks (these two and the
two `se-receiver-mismatch` Monte Carlo decks) from one per-leaf parameterisation.
The threshold decks cross-reference their *sibling* experiment, so the pair is
not a token substitution of one file. `--check` (run by `sim/tests`) fails if a
committed copy is edited by hand.

## diff-receiver-mismatch, se-receiver-mismatch (Monte Carlo, T1 item 6)

The statistical evidence for the two receiver rows that mismatch limits by construction
(#166): `spec/usb2-phy.md` section 6 "Differential input sensitivity" (|(D+) - (D-)| > 200 mV)
and "Single-ended receiver thresholds" (VIH > 2.0 V, VIL < 0.8 V, read as in the
deterministic records: threshold strictly inside (0.8 V, 2.0 V) and valid output levels
beyond). The deterministic 45- and 225-point records above are corner evidence and say so;
these experiments add the local-mismatch Monte Carlo that item 6 asks for. They are separate
experiment directories (`testbench/mc.json`, not `tb.json`), so the PVT lint above does not
apply to them; `harness/mismatch_lint.py` does, and `sim/check_records.py` runs both.

Per receiver (the differential receiver; the D+ and the D- single-ended receivers) and per
corner there is one `klt sim` Monte Carlo request (`vary: mismatch`, seed 166, n = 400
samples; the `*_mm` library sections, which set `mc_mm_switch = 1`) and one **negative-control**
request (n = 50, same deck and seeds, one fixed skew declared in `mc.json`: a 0.25 V
differential input offset for the receiver; R2 length 14 -> 60, a divider-ratio skew, for the
single-ended receivers). `klt yield-samples` pairs each control with its nominal campaign and
`klt yield` grades the pair against the row limits (exclusive bounds, VDD-relative output
levels at the corner supply) with `target_yield` 0.99 at 95 % confidence. Each (receiver,
corner) is its own population; nothing is pooled across corners or across D+/D-.

Corners: `tt_mm` at 27 C / 3.3 V, and the binding corner read from the 45-point records
(`mc.json` `corners[].basis`): differential receiver `sf_mm` / 100 C / 3.0 V (largest
|threshold| at common-mode 2.5 V), single-ended receivers `ff_mm` / 100 C / 3.0 V (lowest
threshold, closest to VIL). Global process spread stays on the corner axis; the mismatch
campaign runs at those two corners, not across the 45-point grid.

Sample size: with zero failures the exact lower bound reaches 0.99 only from n = 368
(`required_n_for_target`); n = 400 is the smallest round count that can support the claim, and
the precision target (+/-0.01) needs 183. A failing row is recorded as failing; a larger n
does not rescue it.

Reproduce (the campaigns are submitted to the batch fleet, never run locally):

```bash
# `klt yield` needs the klt_yield_native extension. It is on PyPI (klt-yield-native 0.1.0,
# 2026-11-05), reached by the `yield` extra -- install it into a throwaway venv inside the
# worktree, never into the host tools (see the worker rules). The host klt on a loom-worker
# is NOT yield-capable, so --klt must point at that venv:
#   uv venv --python 3.12 <venv>
#   uv pip install --python <venv>/bin/python "klayout-tools[yield]"
# Prebuilt wheels cover Linux x86_64 and macOS arm64 only. On another platform, or for a klt
# revision that is not on PyPI, build the extension from a klayout-tools checkout instead:
#   maturin build --release -j 2 -o <wheel-dir>      # in klayout-tools native/yield
#   uv pip install --python <venv>/bin/python <klayout-tools checkout> <wheel>
python3 sim/run_mismatch.py --list
python3 sim/run_mismatch.py diff-receiver-mismatch --klt <venv>/bin/klt --max-in-flight 3 --capacity-retries 3
python3 sim/run_mismatch.py se-receiver-mismatch  --klt <venv>/bin/klt --max-in-flight 3 --capacity-retries 3
```

Choices worth knowing:

- `options.stage_model_inputs` is set on every request. The fleet image's PDK stamp can lag the
  submitter's pin (after the #151 re-pin it still reports open_pdks `c6d73a3`), so without staging
  the image's tree would execute. With staging the executed models are the submitter's (pinned
  `f6eeac7`) files; `mismatch.pdk_problems` fails a record whose report does not show
  `models_staged` on every shard, the pinned `provenance.pdk.version` and the pinned library hash.
- The 400-sample requests are sharded (`remote.hosts: 4`, `batch.max_concurrent_jobs: 2`) because the
  fleet kills a job at its whole-job ceiling (3600 s) and loses every unit of it.
- Mismatch reaches the devices used here (g5v0d10v5 MOS and res_xhigh_po_1p41): each yield report's
  `distribution.stddev` of the threshold is non-zero, and `mismatch.grade` fails a record whose
  `spread_measures` have zero spread.
- `--from-work <dir>` grades and records a batch-set that already finished (for example when the
  harness stopped after the fleet did its work) without resubmitting; it byte-compares the requests and
  decks with what `mc.json` generates and the record says it was collected that way.
- `--corner <id>` (repeatable) runs and **records** only the corners it names, so a campaign too big
  for one session lands one corner per record (`--corner tt` on `driver-matching-mismatch` is 4
  requests instead of 16). This is sound because `mc.json`'s statistical convention already makes each
  (receiver, corner) its own population with nothing pooled across corners: a corner-scoped record is
  a complete claim about the corners it covers and says nothing about the rest. What makes that
  readable rather than a loophole:
  - the record declares its coverage (`evidence.json` `corners`), and **Corners run** says "covers N
    of the M corner(s) mc.json declares", naming the corners it makes no claim about, so a partial
    record cannot be skim-read as a full one;
  - `mismatch_lint` derives campaign and yield completeness from that declaration instead of the full
    matrix, and checks the declaration: against the frozen `mc.json` for committed evidence, and for
    stored evidence against the committed manifest (`stored_coverage`, from the campaign object names)
    plus the record's own coverage clause — an undeclared corner id, an altered corner definition under
    a declared id, a duplicate, a **missing or empty** declaration, and corners the manifest ran but the
    record does not claim are all rejected, so the lint cannot be satisfied by declaring less coverage
    than was run;
  - coverage is only the corner axis. Row coverage for sign-off is still decided by the manifest
    `spec_rows` citations (`signoff/README.md` item 6), so a partial record cannot flip a row to `met`.
  - an unknown id is an error naming the declared ids, and a repeated id selects once.

  Note `run_corners.py --corner` (the PVT runner) means something different and has the opposite
  recordability: there it is a `--no-write` debug subset of *process sections*. Here it selects by
  **corner id** from `mc.json` and is recordable. `--only` is the `run_mismatch.py` flag that stays
  unrecordable; it narrows campaign stems *within* the selected corners and never widens them.

The D+ and D- receivers are identical netlists and both campaigns use seed 166, so their sample sets are
numerically identical: one population counted for two receivers, not two independent draws (the record says so).

Result at the time of writing (see the records for the numbers): every receiver/corner population has 400/400
samples inside the row limits (empirical yield 1, exact 95 % lower bound 0.9908 >= 0.99), the declared negative
control is `detected` for every measurement it is expected to degrade, and the threshold spread from mismatch is
7 - 11 mV (1-sigma) against a margin of 120 - 200 mV: the worst case is the differential receiver at common-mode 2.5 V
at the binding corner, threshold -75.6 mV (sigma 10.8 mV), 11.6 sigma from the 200 mV limit. This is local mismatch only, at
two corners per receiver; it does not replace the corner records and says nothing about layout.

Records: `diff-receiver-mismatch/records/`, `se-receiver-mismatch/records/`. Records minted before
the artifact store keep their raw evidence (requests, decks, klt reports, sample sets, limits files,
`klt yield` reports) in `<experiment>/campaigns/<record-id>/`, hashed by `evidence.json`. The lint
reads each committed deck once: the `evidence.json` digest, the klt report's netlist hash and the
nominal/control skew comparison (decoded from those bytes) all judge that one read, so a deck
swapped while the lint runs cannot pass one of those checks and fail another (issue #738). Each
committed klt report is read once too: the `evidence.json` digest, the report's run checks (sample
count, seed, executed PDK) and the sample set's derivation pins all judge the one read the file map
verified (issue #753). So is every other JSON document the verdict is derived from -- the frozen
`mc.json`, each request, and each yield report, sample set and limits file (issue #757); the batch
bookkeeping (`klt-batch-set*.json`) and the klt transcript are hashed for `evidence.json` only.

New recorded runs store those files, plus `evidence.json`, in the artifact store (as the corner
runner does, see "Stored evidence") and commit only `records/<record-id>.md` and
`manifests/artifacts/<experiment>-<record-id>.manifest.json`; nothing is written under
`campaigns/`. The frozen `mc.json` is the bytes the run loaded: the runner reads the live spec
once, before it builds the requests (or compares them, for `--from-work`), and stages those bytes,
so a spec edited while the fleet runs cannot be archived as the one the run used (issue #791).
`run_mismatch.py` checks the store before it submits anything and exits 4 with
nothing written if it is unusable; `--no-write` does not need the store. `mismatch_lint` checks a
stored record's manifest citation and Stored evidence table, cross-checks its `Corners run`
coverage declaration against the committed manifest (`stored_coverage`: the campaign object names
reveal which corners ran; when the manifest's `mc.json` sha256 equals the live `testbench/mc.json`
the corner definitions are compared too, otherwise the check degrades to corner ids plus the
record's own coverage clause, checked for internal consistency only: `covers all M` must equal the
declared count and `covers N of the M` must name exactly the `M - N` corners it makes no claim
about, distinct and disjoint from the declared ids — nothing committed records the frozen corner
set, so a degraded-mode record's `M` is taken on the record's word rather than measured against
the live spec), and fails a record
that also commits `campaigns/<record-id>/`; like stored corner records, it cannot re-derive
PASS/FAIL from the bytes.

## dplus-pullup-mismatch, driver-matching-mismatch (Monte Carlo, T1 item 6, #223)

Same harness, runner and lint as `diff-receiver-mismatch` above (`run_mismatch.py`, `harness/mismatch.py`;
no registry change was needed, an experiment is any directory with `testbench/mc.json`). Seed 166, n = 400 per
corner, n = 50 deterministic negative control, `target_yield` 0.99 at 95 % confidence, batch backend only.
A measurement without a `limits` entry (edge times, per-code resistances) is a helper and is not graded.

- **`dplus-pullup-mismatch`** (recorded: `dplus-pullup-mismatch/records/20261029-123112-2573ff3.md`). One pull-up per sample with the
  trim code as the DC sweep variable, so all 16 codes see the same die (trim-at-test). Graded per sample:
  `best_err_ohm` <= 75 ohm and `n_in_window` >= 1 (1.425-1.575 kohm with the 15 kohm load). Corners: `tt`
  and the 45-point binding corner `ff` / 100 C / 3.3 V (largest best-code error, 27.05 ohm). **The pinned PDK has no
  mismatch model for `sky130_fd_pr__res_generic_po`** (checked: the subcircuit is a bare resistor and the global `rp1`
  spread is off in the `*_mm` sections), so the ladder spread is the testbench's own model, not a PDK claim:
  each of the five ladder resistors draws an independent relative error with sigma = A_R / sqrt(W*L),
  A_R = 1 %.um, an engineering assumption (the wrapper is `testbench/dplus_pullup_mm.spice`, generated by
  `testbench/make_mm_netlist.py`; a test checks it is current). Result: a passing code exists in 400/400 samples at
  both corners (see the record for the numbers); the control (1 kohm in series) is `detected`. The result
  depends on the assumed A_R; global sheet-resistance spread is in the 225-point record, not here.
- **`driver-matching-mismatch`** (declared and tested, recorded one corner per record — all four corners:
  `tt` is recorded as PASS — record `20261115-040553-f76df63`, both receivers, controls `detected`;
  `sf40v36` is run and recorded as FAIL (`records/20261115-064022-f76df63.md`) —
  mismatch puts 11-13 % of samples' rise/fall ratios above the 1.1 bound, far short of the 0.99 yield target (empirical
  yield 0.87-0.90), and the 180 ohm crossover control lands just inside 1.3-2.0 V at this corner, so its verdict is
  `not_detected`;
  `fs100v36` is run and recorded as match PASS / xover FAIL (`records/20261115-172039-45b6298.md`) —
  the mismatch tail pushes about a third of samples' crossovers past the 2.0 V bound (empirical yield
  0.6675 / 0.655 against the 0.99 target), exactly where the 7 mV deterministic margin sits, and the
  180 ohm crossover control cannot pull the crossover below 1.3 V at 3.6 V, so its verdict is
  `not_detected`; the FAIL is recorded as evidence, not waived;
  at both of those corners the 180 ohm crossover control lands inside the window, so the row has no
  working sensitivity control there — `spec/decision-records/0008-xover-negative-control-load.md`
  measures the load dependence at all four corners and proposes re-deriving the control at 100 ohm,
  pending operator ratification;
  `fs100v30` is run and recorded as match FAIL / xover PASS (`records/20261115-141134-38bdad2.md`) —
  the mismatch tail of all four rise/fall ratios crosses the 0.9 lower bound (3-4 of 400 samples per
  ratio, worst 0.8755) while both crossover rows PASS with empirical yield 1; the FAIL is recorded as
  evidence, not waived). Receiver `match` grades the four rise/fall ratios (0.9-1.1), receiver `xover` grades
  the crossover voltage (1.3-2.0 V; graded because the 45-point record leaves 7 mV at fs / 100 C / 3.6 V). Corners:
  `tt`, `fs100v36` (crossover binding), `sf40v36` (high-side ratio, 1.0772) and `fs100v30` (low-side ratio,
  0.9278). Two receivers because no single deterministic control degrades both rows while keeping every
  measurement measurable (a 330 ohm load moves the ratios to about 1.5 but leaves the crossovers at about 1.44 V; a
  180 ohm load moves both crossovers to 1.26 V but the 90 % level is never reached). Sizing: a 100-sample shard of
  this transient took about an hour on the fleet, so `mc.json` shards the nominal campaigns 8 ways. All 16 requests
  at once need more fleet time than one session holds, so run it **one corner per record** with `--corner`
  (each run is 4 requests; the record names the corners it covers and claims nothing about the others):

  ```bash
  python3 sim/run_mismatch.py driver-matching-mismatch --corner tt \
      --klt <venv>/bin/klt --max-in-flight 3 --capacity-retries 3
  # then fs100v36, sf40v36, fs100v30 the same way (#223's children)
  ```

  Dropping `--corner` runs and records all four corners in one pass, as the other experiments do.

## dplus-pullup-tolerance

The sky130 trimmed D+ pull-up (`design/dplus_pullup.sch`) with the host's 15 kohm
on D+, at every one of its 16 trim codes, across the 45 PVT corners; plus the
disabled state. One deck holds 16 enabled instances (one hard-wired trim code
each) and four disabled ones, so a single `klt sim` request returns all raw
`V(DP)` values (`vdp_cNN_v`) and the disabled-state voltages and currents per
corner (`.meas dc` over the two-point dummy sweep, as in the other experiments).

Reproduce (the grid is submitted to the batch fleet, never run locally):

```bash
python3 sim/run_corners.py dplus-pullup-tolerance
# single-corner local debug, never recorded:
python3 sim/run_corners.py dplus-pullup-tolerance --backend local \
    --corner ss --temp 100 --supply 3.0 --no-write
```

Existential best-trim evaluation: `tb.json` gained one optional block, `trim`
(`codes`, `measure_prefix`, `load_ohm`, `target_ohm`, `lo_ohm`, `hi_ohm`), handled
by `harness/trim.py` and called from `results.evaluate`, so the runner and the
record lint apply the same rule. Per corner: `R_eff = (VPU - V(DP)) /
(V(DP)/R_load)` for every code; a code with a non-finite, non-positive-current
or `V(DP) >= VPU` measurement has no resistance and fails the corner; the corner
passes only if all 16 codes are valid **and at least one** lies in the inclusive
`[lo_ohm, hi_ohm]` window (the bound is not applied to every code). The best
code minimises `|R_eff - target_ohm|` with ties to the lowest code. Derived data
(`r_cNN_ohm`, `best_code`, `best_r_ohm`, `best_err_ohm`, `n_in_window`,
`step_cNN_ohm`, `step_min_ohm`, `step_max_ohm`, `range_ohm`, `n_nonmonotonic`) are
stored in `evidence.json` next to the preserved raw measurements in `report.json`.
Another optional `record` key, `corner_table`, prints a per-corner table of chosen
derived columns in the record.

Since the limit-carrying re-run (issue #401), the request also carries row
6-14's window as `measurements[].limits` the envelope itself grades: the two
extreme-code resistances are derived on the execution host as `expr`
measurements (`r_c00_ohm`, `r_c15_ohm` -- ngspice evaluates
`15000*(V(VDD)-V(DP))/V(DP)` after the analysis; `vecmin` reduces over the
dummy two-point sweep, whose points are identical) with one-sided reachability
bounds: `r_c00_ohm` >= 1425 ohm (the largest per-code resistance must reach at
least the window floor) and `r_c15_ohm` <= 1575 ohm (the smallest at most its
ceiling). The two bounds say the ladder *spans* the window -- necessary, not
sufficient: a straddling ladder with no code inside passes both and only the
harness trim analysis above ("no trim code inside") turns spanning into
compliance; the record states both verdicts. The harness-integrity spread
check moved from `r_c00_ohm` to `range_ohm` (the ladder's trim span) when
`r_c00_ohm` gained the ratified bound; see "Spec-row limits in the request".

Since issue #864 the bench's claim also states the **analog side of the
control-interface row** (`6-16`, 'Control interface from UTMI layer'), in the
shape the driver bench states its own interface row (`6-08`): enabled
(`PU_EN` = VPU) the ladder reaches the window, which is the resistance row's
own measurement; disabled (`PU_EN` = 0) D+ is released against the host load,
at or below 0.8 V at both trim extremes. 0.8 V is the ratified single-ended
receiver VIL, used as an engineering criterion and graded by the tb.json
checks: the interface row has no ratified number, so the request carries no
limit for it. The bench holds `PU_EN` at 0 or VPU. Reset, attach and suspend
sequencing belongs to the digital row `pullup-control-interface` (#859).
Integration owns the 1.8 V to VPU level shift.
The request, the checks and the netlist are unchanged from
the limit-carrying re-run: record `20261221-192209-55ced69` (PASS 45/45, job
`klt-sim-7a6b3ad1c146`) is the record of that claim, and it reproduces
`20261123-021530-1a917d6`'s 45 corners exactly.
`20261221-190447-de63462` is a FAIL attempt the fleet refused for capacity
(`batch_no_capacity`, the 600 s capacity wait exhausted) before any
simulation; it is kept and is not coverage.

Records: `dplus-pullup-tolerance/records/`. The first two attempts
(`20261009-172121-d85f0dc`, `20261009-172711-d85f0dc`) are FAIL records: the batch
fleet refused the job (`batch_no_capacity`, no capacity in any of the 30 pools)
before any simulation; they are kept and are not coverage. The third
(`20261009-172948-d85f0dc`) is the PASS 45/45 record. No Monte Carlo is run, and
**the pinned PDK's five bare process sections all use the typical resistor parameter set**
(`res_typical__cap_typical`), so the 45-point grid covers MOS corners and the resistor
temperature coefficient but not the resistor sheet-resistance spread; see
`design/README.md` for the separate, unrecorded design-basis check and "Resistor-set
coverage" below for the supplemental 225-point matrix. Provenance:
`reuse.lock.json` stamps the gf180 source files read (schematic, netlist, design
notes, testbench, record); the sky130 deck and evaluator are new code, not
byte-copies, and the existential selection is this port's own addition.

## dplus-pullup-load-14k25, dplus-pullup-load-15k75, dplus-pullup-load-24k80

The same pull-up, trim sweep and release check as `dplus-pullup-tolerance`,
with a different resistor from D+ to ground: one bench per applied load
(issue #916; `docs/characterization.md`, "External load coverage").

| Bench | Applied load | What the load is |
|---|---|---|
| `dplus-pullup-load-14k25` | 14,250 ohm | project host-load fixture, lower endpoint (15 kohm -5 %) |
| `dplus-pullup-load-15k75` | 15,750 ohm | project host-load fixture, upper endpoint (15 kohm +5 %) |
| `dplus-pullup-load-24k80` | 24,800 ohm | upper bound of the USB-IF resistor ECN range: an interoperability case, not a project target |

`R_eff = R_load x (VPU - V(DP)) / V(DP)`, so a grader that multiplies by a
resistance the deck did not apply reports a number that is not the pull-up's
resistance (off by the ratio of the two loads). The three benches are
therefore not hand-written: `sim/make_dplus_pullup_load_tb.py` renders each
deck and `tb.json` from one value per bench, which is the only source of the
deck's 18 load resistors, `trim.load_ohm` and the constant in the two `expr`
measurements. `--check` exits 1 when a committed file is stale, and
`sim/tests/test_dplus_pullup_loads.py` runs it and also compares the three
places in the committed files with each other. The nominal bench is not
rendered and keeps its 15 kohm.

```bash
python3 sim/make_dplus_pullup_load_tb.py --check
python3 sim/run_corners.py dplus-pullup-load-14k25
python3 sim/run_corners.py dplus-pullup-load-15k75
python3 sim/run_corners.py dplus-pullup-load-24k80
python3 sim/run_corners.py dplus-pullup-load-24k80 --variant resistor-sets   # 225 points
# single-corner local debug, never recorded:
python3 sim/run_corners.py dplus-pullup-load-24k80 --backend local \
    --corner ss --temp 100 --supply 3.0 --no-write
```

Each bench holds 16 enabled instances (`PU_EN` = VPU, one trim code each) and
two disabled ones (`PU_EN` = 0, TRIM = 1111 and 0000), all into the bench's
load. Grading is the nominal bench's, unchanged: at least one code inside the
inclusive 1,425-1,575 ohm window at every corner (the `trim` block), row
6-14's two reachability limits on `r_c00_ohm` / `r_c15_ohm` in the request,
and D+ at or below 0.8 V when disabled. 0.8 V is an engineering check taken
from the row 6-11 VIL and carries no envelope limit. The forced-D+ leakage
conditions of the nominal bench do not depend on the load and are not
repeated. No harness code changed: `spec_limits.BENCH_ROWS` maps each bench
to the same two roles as the nominal bench.

Records, 45-point matrix (2026-12-22, HEAD `d83d7fb`, one fleet job each, all PASS 45/45):

| Bench | Record | Job | Best-code `R_eff` over 45 corners | Largest released D+ |
|---|---|---|---|---|
| `dplus-pullup-load-14k25` | `20261222-203019-d83d7fb` | `klt-sim-4ae5a665f0ea` | 1,475.39-1,527.45 ohm | 0.111 mV |
| `dplus-pullup-load-15k75` | `20261222-203023-d83d7fb` | `klt-sim-1fc14310c7c1` | 1,474.57-1,526.68 ohm | 0.123 mV |
| `dplus-pullup-load-24k80` | `20261222-203026-d83d7fb` | `klt-sim-7df0bbd9e30c` | 1,473.88-1,527.20 ohm | 0.193 mV |

At every corner and load the best code is 6-10 and two or three codes are in
the window, as at 15 kohm (`dplus-pullup-tolerance` `20261221-192209-55ced69`:
1,474.97-1,527.05 ohm, 0.117 mV). The largest released D+ is at `fs_100c_3.60v`
at each load. The harness derives `r_cNN_ohm` from `V(DP)` as the `.meas` card
prints it (six significant figures); the two `expr` values are computed by
ngspice before printing. The two differ by up to 4e-5 relative (0.06 ohm) at
24.80 kohm, against a smallest margin of 47 ohm to a window edge.

Records, 225-point resistor-set matrix (`--variant resistor-sets`, 2026-12-22,
HEAD `b08cc8e`, one fleet job each, all PASS 225/225):

| Bench | Record | Job | Best-code `R_eff` over 225 points | Largest released D+ |
|---|---|---|---|---|
| `dplus-pullup-load-14k25` | `20261222-204823-b08cc8e` | `klt-sim-76de36e9f1da` | 1,468.13-1,531.46 ohm | 0.111 mV |
| `dplus-pullup-load-15k75` | `20261222-204827-b08cc8e` | `klt-sim-2e5eb34a4470` | 1,466.75-1,530.73 ohm | 0.123 mV |
| `dplus-pullup-load-24k80` | `20261222-204837-b08cc8e` | `klt-sim-96dca761652d` | 1,467.90-1,530.50 ohm | 0.193 mV |

Over the 225 points the best code is 1-14 and two to four codes are in the
window at every load, as at 15 kohm (`dplus-pullup-tolerance`
`20261020-174658-ca4a45a`: 1,467.41-1,531.29 ohm). The smallest margin to a
window edge is 41 ohm.
No Monte Carlo and no extracted netlist: `dplus-pullup-mismatch` and
`dplus-pullup-pex` keep the 15 kohm load.

## driver-signal-quality, driver-static

The sky130 FS line driver (`design/differential_driver.sch`, pins `VDD VSS TXDP
TXDM DRVEN OE DP DM`, inputs in the `VDD` domain). Two experiments, one deck each,
one `klt sim` request per 45-corner grid; no new harness code (`gt`/`lt`/`same_as`
and `per_supply` checks from earlier experiments are reused).

- `driver-signal-quality` (transient, 300 ns): 50 pF per line, no resistor.
  Rise/fall time per line and direction, four matching pairings, rising and
  falling crossover, single-crossing, masked-slope monotonicity; plus
  enable/disable transitions into a pad forced to VDD/2 (engineering data).
  Since the limit-carrying re-run (issue #401), `driver-signal-quality`'s
  request carries `measurements[].limits` for rows 6-06 (rise/fall time and
  matching) and 6-07 (crossover voltage) from the ratified row table; see
  "Spec-row limits in the request".
- `driver-static` (one DC sweep of the leakage-forcing source): VOH (15 kohm to
  ground and, as the literal reading of the ratified row, 1.5 kohm to 3.6 V), VOL
  (1.5 kohm to 3.6 V), total output resistance high and low, the 16-combination
  enable truth table (both lines), disabled-pad leakage over 0-3.6 V forcing.
  VOH/VOL load readings: `spec/decision-records/0004-fs-driver-voh-vol-load-conditions.md`
  (proposed). Since issue #916 the deck also holds the two heavier-load
  endpoints on their own driver instances: VOH into 14.25 kohm to ground
  (`voh_14k25_dp_v` / `voh_14k25_dm_v`) and VOL into 1.425 kohm to 3.6 V
  (`vol_1k425_dp_v` / `vol_1k425_dm_v`), graded against the same row 6-04
  bounds. The nominal fixtures (`voh_*`, `vol_*`) and the literal reading
  (`voh15_*`) keep their names, loads and checks, and the record's Method
  names the load behind each measurement. Since the limit-carrying re-run (issue #401), `driver-static`'s request
  carries `measurements[].limits` for rows 6-04 (VOH/VOL) and 6-05 (output
  resistance) from the ratified row table; see "Spec-row limits in the request".

```bash
python3 sim/run_corners.py driver-signal-quality
python3 sim/run_corners.py driver-static
# single-corner local debug, never recorded:
python3 sim/run_corners.py driver-static --backend local \
    --corner tt --temp 27 --supply 3.3 --no-write
```

Records: `driver-signal-quality/records/` (`20261009-182102-e232b2f` PASS 45/45, batch
job `klt-sim-cfe0e1417464`; `20261009-181037-e232b2f` and `20261009-181100-e232b2f`
are FAIL attempts the fleet refused: `BATCH_MAX_CONCURRENT_INSTANCES` then
`batch_no_capacity`) and `driver-static/records/` (`20261009-185058-e232b2f` PASS
45/45, job `klt-sim-d7588a09de82`; `20261009-181043-e232b2f` FAIL, fleet at its
instance limit). FAIL attempts are kept and are not coverage; no local grid was run.
The endpoint record is `20261222-203015-d83d7fb` (PASS 45/45, job
`klt-sim-44b82ba14386`): VOH into 14.25 kohm 2.99164-3.59251 V and VOL into
1.425 kohm 0.07258-0.10247 V on both lines. The nominal VOH, VOL and
output-resistance values equal `20261120-231636-18ee366`'s at all 45 corners
(VOH 2.99206-3.59288 V, VOL 0.06901-0.09746 V). Of the 2,565 readings the two
records share, 34 differ, all disabled-pad leakage data: by at most 0.34 pA on
picoamp currents and 5e-5 relative on the forward-biased junction current.
No Monte Carlo; resistor and MIM-capacitor process spread is not in the 45-point grid
(typical parameter set in all five sections; see "Resistor-set coverage"). Provenance: `reuse.lock.json` stamps
the gf180 driver schematic, netlist, testbench and record that were read; the sky130
decks are new except for the carried 50 pF load, stimulus and measurement
definitions named in `driver_tb.spice`. Results and device reasons:
`design/README.md`.

## receiver-edge-skew

Edge timing skew between the three full-speed receiver outputs, measured together
(#871): the differential receiver (`RXD`) and the D+ / D- single-ended receivers
(`RXDP`, `RXDM`, `design/se_receiver_dp.sch`, `design/se_receiver_dm.sch`), each
loaded with 50 fF, all driven by the same D+/D- stimulus so the digital receive path
has measured edge offsets to exercise (`docs/bit-sync-budget.md` section 7). One
transient deck (300 ns, max step 10 ps) holds six (edge rate, crossover) sets, each
one D+/D- pair feeding all three leaves: 180 measurements per corner, one `klt sim`
request for the 45-point grid. `sim/make_receiver_skew_tb.py` renders the deck and
the tb.json from one parameterisation (`--check`, run by `sim/tests`, fails on a
hand edit), as `make_se_receiver_tb.py` does for the threshold pair.

Stimulus per set: line levels 0 V and the corner supply, J state (D+ high, D- low)
until 100 ns, J -> K at 100 ns, K state until 200 ns, K -> J at 200 ns. Both lines
are linear ramps of the same slope with a 10 %-90 % time of 4 ns (`e4`) or 20 ns
(`e20`), the two bounds of the ratified rise/fall row; the D- ramp is displaced by
delta = T x (1 - 2 Vx / VDD) against the D+ ramp so the lines cross at the absolute
voltage Vx in both transitions at every supply, Vx in {1.3, 1.65, 2.0} V (`c1p3`,
`c1p65`, `c2p0`): the two bounds and the midpoint of the ratified crossover row. The
crossover matters because the single-ended-to-differential offset scales with
VREF - Vx (VREF is about 0.425 x VDD), so every reported offset names its Vx. The
obtained crossover is measured (`v_pad_*_v`) and checked within +/-10 mV of Vx.

What is reported, per set and transition (`_jk` / `_kj`), every crossing at VDD/2
of the corner supply within its transition window (90-180 ns, 190-290 ns):
`t_pad_*` the D+/D- crossover time; `t_rxd_*`, `t_rxdp_*`, `t_rxdm_*` the three
output crossings; `off_dp_*` = t_rxdp - t_rxd and `off_dm_*` = t_rxdm - t_rxd,
signed; `both_low_*`, the time both single-ended outputs read low, and
`both_high_*`, the time both read high (the two never overlap and their difference
is off_dm - off_dp for J -> K, off_dp - off_dm for K -> J). Which side the overlap
falls on is the measurement's outcome, not its premise, so both are reported.
Flags: `t_*_first_*` (CROSS=1) and `t_*_last_*` (CROSS=LAST) must equal the directed
crossing within 1 ps, so a chattering output or one whose first crossing runs the
wrong way fails the corner and is named; a crossing the simulator cannot find is a
missing measurement and fails the corner. No receiver-delay or skew limit is
ratified: the timing measurements carry no bound, nothing maps to a spec row, and
the record is a schematic measurement at the stated loading, not a graded claim.

```bash
python3 sim/run_corners.py receiver-edge-skew
# single-corner local debug, never recorded:
python3 sim/run_corners.py receiver-edge-skew --backend local \
    --corner tt --temp 27 --supply 3.3 --no-write
# cross-check: re-derive one corner's offsets and intervals from the waveform
python3 sim/receiver-edge-skew/recompute.py --corner tt --temp 27 --supply 3.3
```

The cross-check (`sim/receiver-edge-skew/recompute.py`) is the issue's second
acceptance criterion: it runs one corner of the committed netlist locally (a single
`ngspice -b`, never recorded), dumps every simulator time point of the measured
nodes, re-finds each crossing by linear interpolation between its bracketing points
and compares the offsets and both intervals with the same run's `.meas` values
and, given `--report`, with the recorded values at that corner.

Records: `receiver-edge-skew/records/`. Record `20261221-193725-dbac1c8` is PASS
45/45 (batch job `klt-sim-b0870e9355f3`, client klt 0.10.11 against fleet
ngspice 47, `--klt-runner-version-check warn`, about five minutes on the fleet;
the pre-submit bound of 900 s x 45 + 120 s exceeds the fleet's 3600 s whole-job
ceiling on paper and was submitted under the default `warn` mode, as the driver
benches were). PASS means every corner produced 180 finite measurements, every
output crossed VDD/2 exactly once per window and the stimulus crossed at its
nominal voltage; no timing value is graded. What the record shows, as a
schematic measurement at 50 fF (`off_*` positive: the single-ended output
reaches VDD/2 after RXD; every range is over the 45 corners):

- The single-ended output that **falls** lags RXD: in J -> K, RXDP after RXD by
  -1.04 (20 ns, 1.3 V, `ff_100c_3.60v`) to 11.03 ns (20 ns, 2.0 V,
  `ss_-40c_3.00v`); in K -> J, RXDM after RXD by -1.03 (20 ns, 1.3 V,
  `fs_100c_3.60v`) to 13.48 ns (20 ns, 2.0 V, `ss_-40c_3.00v`), the largest
  offset in the record, about 1.9 cycles of the 144 MHz oversampling clock.
  The single-ended output that **rises** sits closer to RXD: RXDM rising in
  J -> K within -6.40 (20 ns, 2.0 V, `sf_-40c_3.00v`) and +1.75 ns (20 ns,
  1.3 V, `fs_100c_3.60v`), RXDP rising in K -> J within -4.30 (20 ns, 2.0 V,
  `ff_100c_3.00v`) and +1.53 ns (20 ns, 1.3 V, `fs_100c_3.60v`). The lag grows
  with Vx and with the edge time, as (VREF - Vx) / slope predicts. The largest
  lag for every stimulus is at `ss_-40c_3.00v`. At the 2.0 V crossover, the
  largest rising leads occur at `sf_-40c_3.00v` for RXDM and `ff_100c_3.00v`
  for RXDP.
- **Both single-ended outputs low** (`both_low_*`): zero at all 45 corners in
  ten of the twelve cases, including every 4 ns case. Only the 1.3 V crossover at
  20 ns shows it, at 21 corners, all at 3.3 V or 3.6 V where Vx is below VREF
  (about 0.425 x VDD): 0.07 (`ss_100c_3.30v`) to 2.56 ns (`fs_100c_3.60v`), the
  same interval in both transitions.
- **Both single-ended outputs high** (`both_high_*`, an SE1 indication): 0.89
  (4 ns, 1.3 V, `ff_100c_3.60v`) to 16.44 ns (K -> J, 20 ns, 2.0 V,
  `ss_-40c_3.00v`) at all 45 corners in the other ten cases, and 0 to 4.77 ns at
  24 corners for 20 ns, 1.3 V. The issue's premise, that the pair can both read
  low during a transition, holds only at the slow edge rate and the low
  crossover; everywhere else the pair overlaps high instead.
- At the nominal corner (`tt_27c_3.30v`), J -> K then K -> J: 4 ns / 1.3 V
  `off_dp` 2.26 / 0.14, `off_dm` -0.60 / 3.06, both high 2.86 / 2.91 ns; 4 ns /
  2.0 V 3.45 / -0.02, -1.54 / 5.01, 4.98 / 5.04 ns; 20 ns / 1.3 V 0.49 / 0.78,
  0.22 / 1.05, 0.27 / 0.27 ns; 20 ns / 2.0 V 6.66 / -2.80, -4.22 / 8.07,
  10.87 / 10.87 ns; both low 0 throughout.
- Mechanism (a local single-corner probe, an unrecorded observation, not
  evidence): a single-ended receiver recognises an input falling from VDD
  later than one rising from 0 V. At `tt_27c_3.30v`, 4 ns edges, 1.3 V, the
  input's VREF crossing to the output crossing VDD/2 is 6.2 ns for the D+
  receiver, whose input falls, and 3.1 ns for the D- receiver, whose input
  rises; from the D+/D- crossover RXD takes 3.8 ns falling and 3.0 ns rising.
  With the input high the tail node sits near 2 V and the mirror bias
  (`LOADDIODE`) near 2.26 V; once the input falls, that bias recovers only as
  fast as its near-threshold diode device charges it, so AMPOUT falls slowly,
  whereas a rising input turns its device on hard and pulls the bias down
  quickly. The rising single-ended output therefore leads the falling one in
  both transitions, which is the both-high overlap; the differential receiver,
  whose two inputs both move, sits between the two.
- Cross-check (the issue's second acceptance criterion): `recompute.py` on the
  committed snapshot at `tt_27c_3.30v`, compared with the same run's `.meas`
  values and with the record's values fetched from the artifact store: 180 of
  180 quantities agree, worst 0.485 ps between the waveform and `.meas` on a
  crossing time and 7e-12 mV on the crossover voltage; the record's values equal
  the local run's to the printed precision.

No local grid was run; the single-corner probes above are debug runs.

## Known limits

- **Fleet runner version check.** The 16 runs of 2026-10-09 and 2026-10-10
  whose envelope is committed met a klt 0.5.0 fleet runner with a 0.7.0 client
  (`runner_compatibility: mismatch`; tracked at `2AMLogic/klayout-tools`
  #2851, #2948 and #2917, all since closed), and 11 of them are PASS records
  made with `--klt-runner-version-check warn`. Every committed envelope from
  2026-10-16 on reports `match`, so the commands in this file run under klt's
  default check (`enforce`), which refuses the job when the runner and the
  client differ in major.minor; the harness records that refusal as a FAIL.
  Pass `--klt-runner-version-check warn` for one run only, when the fleet
  image lags the client, and give the reason where that record is described:
  under `warn` the job runs anyway and the skew is only reported in the
  envelope afterwards.
- **Execution-host PDK identity is client-reported.** The envelope's
  `models_lib_sha256` and `provenance.pdk` come from the submitting host; they
  are checked against the pin but do not independently prove the fleet's PDK.
  What does show the fleet resolved the sky130 sections is that all 45 corners
  simulated with corner- and temperature-dependent results (ngspice 46 on the
  fleet vs 42 locally, recorded per record).
- `git.dirty` in `evidence.json` is true for records minted before commit; the
  frozen netlist, request, tb and matrix copies and their hashes are the
  reproducibility anchor.

## Resistor-set coverage (#126, `spec/decision-records/0005-resistor-sheet-resistance-corner-coverage.md`, proposed)

`corners.json` (45 points) uses `tt ff ss fs sf`, all of which load
`r+c/res_typical__cap_typical.spice`; it does not cover resistor sheet resistance. The
pinned library's `ll`, `hh`, `hl`, `lh` (bare, `tt` MOS) and `<mos>_ll|hh|hl|lh` sections
select the low/high resistor sets; they also change the capacitor set and the `tol_*` drawn-width
tolerances, so they are not resistor-only, and they are the PDK's global corners (not per-device
spread or mismatch). `corners-resistor-sets.json` crosses all 25 sections (5 MOS x {typical, ll,
hh, hl, lh}) with the same 3 temperatures and 3 supplies: **225** points. Only the two approved
configurations in `harness/matrix.py` (`APPROVED_MATRICES`) load, whether from the repo or from the
corners file frozen in a historical record; the runner refuses a library whose section includes
differ from the approved mapping, and `evidence.json` stores the mapping and includes.

    python3 sim/run_corners.py --list --matrix pvt225-mos-rc
    python3 sim/run_corners.py --check-env --matrix pvt225-mos-rc
    python3 sim/run_corners.py dplus-pullup-tolerance --variant resistor-sets   # batch only, recorded
    python3 sim/run_corners.py diff-receiver-sensitivity --variant resistor-sets   # 225 points x 3 common modes = 675
    python3 sim/run_corners.py se-receiver-dp-thresholds --variant resistor-sets
    python3 sim/run_corners.py se-receiver-dm-thresholds --variant resistor-sets

An experiment opts in with a `variants` entry in its `tb.json` (it may override only `matrix_id`,
`claim` and `record` prose). `dplus-pullup-tolerance`, `diff-receiver-sensitivity`, `se-receiver-dp-thresholds` and `se-receiver-dm-thresholds` have one. Pull-up: record `20261010-014615-8ebfb55` is PASS 225/225 on the
batch backend (job `klt-sim-10dfd5d87262`; fleet runner klt 0.5.0 vs client 0.7.0, run with
`--klt-runner-version-check warn`; the default `enforce` attempt `20261010-014506-8adcaaf` was
refused for the skew with all 225 corners `error`). The earlier records
`20261010-011518-cf49e32`, `-011907-cb1d9ce`, `-012518-9f1c2dd`, `-013051-9f1c2dd` and
`-013733-8adcaaf` are FAIL attempts the fleet refused for capacity (batch_no_capacity); they are kept
and are not coverage.

Receivers (#136), all with `--klt-runner-version-check warn` (same fleet-runner klt 0.5.0 vs client 0.7.0 skew; the default `enforce`
attempts `20261010-073830-0d51889` (D+) errored all 225 corners for it). Checks, stimulus, analysis and netlist are the
base experiment's; only matrix, claim and record prose differ, and every bound is unchanged. Each record is
the complete 225 unique PVT/section points (differential: 3 common modes each = 675 combinations), PASS, batch:

| experiment | record | job | measured worst case over the 225 points |
|---|---|---|---|
| `diff-receiver-sensitivity` | `20261010-094000-0d51889` | `klt-sim-457636169781` | vth -76.5 mV (sf_hh 3.0 V 100 C, cm 2.5 V) to -12.5 mV; limit (-200, +200) mV; supply current 9.5-81.7 uA |
| `se-receiver-dp-thresholds` | `20261010-074010-0d51889` | `klt-sim-4640313c847e` | vth 1.250 V (ff_lh 3.0 V 100 C) to 1.514 V (ss_hl 3.6 V -40 C); limit exclusive (0.8, 2.0) V; single crossing at all points; supply current 76-159 uA |
| `se-receiver-dm-thresholds` | `20261010-090217-0d51889` | `klt-sim-b6118d9c04c7` | identical to D+ (same corners, same values) |

Output levels met the unchanged 0.1/0.9 x VDD bounds everywhere. Failed attempts (`batch_no_capacity`, fleet concurrency cap, and the
version-skew runs above) are kept as FAIL records and are not coverage. This is deterministic schematic evidence over the PDK's
global resistor/capacitor corner sets plus drawn-width tolerances (they are not resistor-only sections); per-device resistor
mismatch (including independent R1/R2 divider mismatch), Monte Carlo, layout parasitics and signoff are not covered.
The legacy 45-point receiver records are unchanged.

`driver-static` and `driver-signal-quality` (#135) now declare a `resistor-sets` variant (bounds and
checks unchanged). `driver-static`: record `20261010-070333-23e660b` is a complete 225-point FAIL
(198/225 points pass, 68 problems at 27 failing points, batch job `klt-sim-32c9b2c0c856`). The
inclusive 28-44 ohm output-resistance row is violated on both sides: 46 low-side violations
(26.33-27.94 ohm, 17 points, all at -40 C on `ll`/`lh` sections) and 22 high-side violations
(44.38-46.55 ohm, 10 points, on `hh`/`hl` sections with ss/fs/sf MOS at 100 C, mostly 3.0 V). `driver-signal-quality`: record `20261016-184100-59ec9c0` is a complete 225-point FAIL
(223/225 points pass; 4 problems at 2 failing points: crossover voltage above the unchanged 2.0 V
maximum at `fs_ll` and `fs_hl`, 100 C, 3.6 V, rising and falling; see the record for values). The grid
exceeds one fleet job's 3600 s whole-job ceiling, so it ran as 8 independent shard jobs
(`--hosts 8`; the record's job id lists all eight) with the per-corner timeout raised from 1500 s to
2400 s in `tb.json` (a corner at -40 C needed more than 1500 s; no bound or check changed). The
earlier attempts `20261010-084706-23e660b` (`batch_no_capacity`), `20261010-090542-23e660b`
(`batch_job_timeout`), `20261016-175635-59ec9c0` (refused pre-submit, job over the ceiling),
`20261016-175832-59ec9c0` (3 corners hit the 1500 s timeout; two fleet jobs failed; the submitting host
read an unpinned PDK install), and `20261016-183930-59ec9c0` (all shards failed on the fleet because a
PDK path was shipped in the request) are infrastructure failures, kept and not coverage. The runner
now pins the submitting host's klt to the checked install through `PDK_ROOT` in its own environment.
