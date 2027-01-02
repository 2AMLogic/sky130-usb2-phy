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
`receiver-edge-skew` (#871, the three receivers timed together; #900, row 6-17's
skew window) and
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
model library SHA-256 `17c208a6...e075f64`. Both runners (`run_corners.py` and
`run_mismatch.py`) refuse to run (exit 3) if the submitting host's PDK differs from
the pin, in its open_pdks revision or in its library hash, and a PASS record must
show the klt envelope reporting the same library hash and open_pdks version.

The preflight behind `--check-env` and both runners (`check_env`) reads the installed
library once. The section mapping, the name of every `.lib` section the library declares
(the Monte Carlo runner checks `tt_mm` and its siblings against them) and the `lib_sha256`
the pin and the execution-host checks compare all come from that one read's bytes, so a
library replaced on disk mid-preflight cannot be checked as one file and recorded as
another (issue #796).

Both runners make one verified identity of that preflight (`runner.verified_pdk`): the
matrix's PDK name and library path, the revision the tree was held to and the digest the
read measured, refused unless that digest is the pinned one. The refusal comes before a
work directory exists, so nothing is staged, submitted or (for `run_mismatch.py
--from-work`) collected, with or without `--no-write`. The identity is the record's `pdk`
field, and the Monte Carlo runner holds every report's executed models to it, so a record
cannot carry an identity its run was not checked against: a submitter's library and its
reports agreeing with each other is not enough, because the envelope's
`models_lib_sha256` is the submitter's own (issue #2113). `--check-env` stays a
diagnostic: it prints the digest it measured and does not compare it with the pin.

## Layout

```
sim/
  corners.json                 the 45-point matrix + PDK identity (id pvt45-mos)
  corners-resistor-sets.json   the supplemental 225-point resistor-set matrix (id pvt225-mos-rc)
  run_corners.py               runner (stdlib only): --list, --check-env, <experiment>
  check_records.py             toolchain-free record lint (also run by `npm run lint`)
  make_se_receiver_tb.py       renders the single-ended receiver inputs and the receiver PEX requests and decks (--check)
  make_receiver_skew_tb.py     shared source rendering the receiver-edge-skew deck and tb.json (--check)
  make_dplus_pullup_load_tb.py renders the three host-load endpoint benches and refreshes the D+ pull-up PEX deck and probes (--check)
  make_pex_dut_shims.py        refresh the five schematic-leg PEX DUTs from design/netlist (--check)
  make_driver_pex_tb.py        refreshes the driver's post-layout signal-quality request, both post-layout decks and the mismatch campaign's shared probes and stimulus cards from the schematic benches (--check)
  tb_targets.py                shared by the four make_*_tb.py generators: the argument parser (--check or nothing; --help and a usage error write no file) and the check / rewrite loop; for the driver and SE receiver, also the probe lookup and render-before-write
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
`Record ID, Status, Claim, Netlist provenance, Corner matrix run,
Statistical convention, Result, Links (cites the evidence.json SHA-256),
Timestamp / author, Supersedes`. `Status` is exactly `PASS` or `FAIL` in the
records of every bench with a `testbench/tb.json` or `testbench/mc.json`,
where the lint rejects any other value. `diff-driver-pex` has neither file, so
its records are outside that check: their ids end in `-static` or `-sq`, and
`Status` opens with `FAIL`, `ERROR` or `REFUSED`, then says what the run
returned. Do not select records by matching `PASS|FAIL`. A record that is not
`PASS` (backend error, missing or failed corners) is valid evidence and is
kept. `Status` grades the run as a whole, so such a record never counts as a
pass for its grid. What its run measured, if anything, is in the record's
body: see "Reading a record that is not `PASS`" below.

**Which record to read.** This file describes the benches; it does not copy
the outcome of any run. For the records cited against a spec row, read
[`docs/characterization.md`](../docs/characterization.md): section 2 indexes
them by row, and section 1.1 pairs each record re-run under the current
open_pdks pin with the record it superseded. For anything else, open the
`records/` directory the bench's `Records:` line names, then:

1. Match `Claim` and `Corner matrix run` (`Corners run` in a Monte Carlo
   record) to the experiment variant and coverage you are checking: the
   45-point PVT matrix, the 225-point resistor-set matrix (`--variant
   resistor-sets`), a post-layout corner subset, one Monte Carlo corner. A
   bench can hold several histories, one per grid or claim, each with its own
   chain of replacements, so the newest record in the directory is not the
   answer for every grid.
2. Within that history, read a record that no later record names in its
   `Supersedes` field, and follow those links to trace what it replaced.
3. More than one record can match: a re-run that names no predecessor leaves
   the earlier record standing beside it. `Status` and the `Result` line tell
   them apart. Among `PASS` records, `Result` says what the run was graded
   against, for example "inside the ratified limits and engineering criteria"
   for a run whose request carried spec-row limits (see "Spec-row limits in
   the request"). A record with any other `Status` needs its body read as
   well, as follows.

**Reading a record that is not `PASS`.** `Status` is one verdict on the whole
run. It does not say whether the run measured anything, and the word used
does not either: the `diff-driver-pex` records write `ERROR` and `REFUSED`
there as well as `FAIL`, and an `ERROR` record can hold values for most of
its rows. Read the body for three things.

- **What the run returned.** A run that returned no measurements is not
  coverage. A returned value is evidence of what was measured, whatever the
  `Status`, at the corners or samples that returned it. Where to look depends
  on the bench that wrote the record:
  - A corner record with a "Measurement ranges over the grid" section gives
    there, for each measurement, the number of corners with a value and the
    extremes. No rows, or a sentence saying that no corner produced a
    measurement, means nothing was returned, and "Failures" gives the backend
    error or each corner's error status. A count below the grid size means
    the measurement is missing at the other corners, which "Failures" names.
    The "n/N corners" in `Result` counts the corners that passed (every
    measurement finite and inside its bounds), not the corners that returned
    values.
  - A corner record without that section (`smoke-inverter`'s) puts its first
    problems inline in `Result`; the evidence its `Links` field names has
    each corner's status and measurements.
  - A Monte Carlo record gives, under "Yield per receiver and corner", the
    samples each yield rests on (`n`) and the samples that errored. No rows
    there means no yield was graded, and "Failures" says why.
  - A post-layout record sets schematic and extracted values side by side,
    row by row. Where its table lists only some rows, the record says so, and
    the stored `klt pex` envelope has them all.
- **What was checked.** A returned value is a pass only against a check that
  was applied to it. In a corner record the Method section states the bounds
  and checks (a record without one applies the bounds in its frozen
  `tb.json`), and a limit-carrying record lists the declared limits under
  "Spec limits (envelope) and harness cross-check". A checked measurement
  with a value at every corner and no line under "Failures" held across the
  grid; one that missed is listed there by corner. For a measurement the
  Method reports as data, with no bound or check, the count shows where it
  was measured and nothing more: no line under "Failures" is not a pass. A
  Monte Carlo record gives each row's limits and the `status` of its yield;
  the row passes only if it also has no line under "Failures", where the
  harness lists an insufficient sample size, errored samples and a negative
  control it required and did not detect. A post-layout record names each
  graded row's bound in its Method or beside the row, and a pass count taken
  from `klt pex` includes rows that carry no limit. A `PASS` record is read
  the same way: `PASS` says every check its Method states held, and a
  measurement reported with no check was measured, not passed.
- **What the record rules out.** "Failures" also lists any problem with the
  run as a whole (a provenance or PDK-identity check), which qualifies
  everything the record measured. A record can also say, in `Status`, `Claim`
  or its closing scope line, what its values do not support: no
  `diff-driver-pex` record is item-7 citable evidence, whichever of its rows
  passed.

**Snapshot convention**: the snapshot is the netlist *as simulated*. A deck with
in-deck `.include` lines is frozen with each included file inlined after it, in the
one shared format all runners emit (`snapshot_body` in `sim/harness/runner.py`: a
`* ---- included: <path> ----` banner line, then the file's bytes), so the snapshot
reproduces the simulated circuit -- a deck whose DUT sits behind an `.include` has no
device cards by itself -- and is never byte-identical to the deck staged into the
artifact store, which would trip the artifact manifest check on every re-run. A deck with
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
`sim/.work/.stage/<bench>/<record-id>/` (git-ignored), stores them all with one
`klt artifact put --name-prefix <bench>/<record-id>` call (each object is named
`<bench>/<record-id>/<its path under that directory>`), and commits only:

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

**No fallback.** Needs `$KLT_ARTIFACT_BROKER` (never written to the repo or argv), a klt whose
`artifact put` takes `--name-prefix` (klayout-tools 0.10.1 or later) and a reachable broker; all
three are checked before anything is simulated. Otherwise the run exits 4 with nothing committed,
and no flag commits bytes instead. If the put fails after the grid, the staged files stay under
`sim/.work/.stage/`. klt writes its manifest only after the last upload succeeded, so a failed put
leaves none behind: `run_store_evidence.py` can be run again on the same staged directory, and
objects the store already holds are not sent twice (issue #2075). klt names a file by its real path,
so it refuses a staged symlink to a non-empty file before anything is uploaded.
Zero-byte files cannot be stored (a manifest entry needs size >= 1); they are listed in the table
with size 0. The manifest klt wrote is read once, after the put: the committed bytes, the
Stored evidence table and the citation digest all come from that one read, so the scratch manifest
cannot change between its validation and its publication, and no runner reopens the published file
to cite it (issue #799). The manifest must list the uploaded files and nothing else, once each: an
entry for a file that was not staged, for a zero-byte file or with no name, or an uploaded file with
no entry, fails the run (exit 4) with nothing published, so no file gets a table row for bytes that
were not uploaded (issue #2117). The manifest klt wrote then stays beside the staged directory as
`<run-id>.manifest.json`, and `run_store_evidence.py` refuses that run ID while it is there.
A staged directory of nothing but zero-byte files puts nothing, so klt
writes no manifest: `run_store_evidence.py` exits 3 with nothing written rather than a summary
with no manifest to cite.

**Published once.** Every file a run publishes (the manifest, the netlist snapshot,
`records/<id>.md`, `campaigns/<run-id>.md`) goes through one writer, `write_new` in
`sim/harness/evidence_store.py`, which creates the file and fails if the path is taken. The runners
still look for existing evidence before the put, but only to save a wasted upload: another run with
the same id can publish while this one uploads, and a check made before the upload cannot see that.
The file already there is kept byte for byte. The run that came second names the occupied path
and stops: exit 4 for the manifest, 3 for a record or summary, and for a snapshot 3 from
`run_corners.py` and 4 from a post-layout runner. Nothing is rolled back: its staged files stay,
and so does anything it had already published (the manifest comes first, then a corner run's
snapshot, then the record or summary). Store the run again under a new id (issue #2118).

Fetch with `klt artifact get`; check with `klt artifact verify manifests/artifacts/<name>.manifest.json`
(needs the broker, so CI does not run it). CI (`scripts/check_artifact_manifests.py`, in `lint.sh`)
validates schema, `artifact:` URIs only, that every object in `<bench>-<run-id>.manifest.json` is
named `<bench>/<run-id>/<path>` for that one run (`<path>` may be nested, as a post-layout run's
per-corner files are), and that no stored object is also committed: by file name or by sha256
under a directory named `<run-id>` anywhere in the tree, or by sha256 as a file named
`<run-id>.<ext>`. The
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
- a netlist snapshot with no `records/<record-id>.md` of its own name, in every
  bench, whatever its testbench files are called. `diff-driver-pex` has no
  `tb.json`, so the record fields above are not checked there, but each of its
  snapshots still needs its record file (issue #2032). A PEX runner writes the
  snapshot before the separate store step, so a run abandoned in between
  leaves one: delete it by hand, since once merged it is append-only;
- a `PASS` record whose raw envelope does not re-derive as a complete grid:
  exactly the 45 matrix tuples once each, every simulation `pass`, every
  expected measurement finite and inside the `tb.json` bounds, a request that
  is the sky130 matrix (no gf180 library, `typical`, 125 C or +-10 % supply),
  a batch job id, and a snapshot hash equal to the envelope's netlist hash;
- for the Monte Carlo experiments (`testbench/mc.json`, see "diff-receiver-mismatch,
  se-receiver-mismatch" below): a record whose requests are not the batch, mismatch-only,
  staged-pinned-model requests `mc.json` generates, whose control deck is not the nominal deck
  plus the declared skew, whose reports do not show the pinned models executed on every shard
  or do not list the batch jobs its `evidence.json` names,
  whose sample sets do not pin the committed reports by hash, whose `klt yield` reports do
  not re-grade as a PASS (yield claim, sample size, detected negative control, non-zero spread),
  or whose yield reports account, in the nominal or negative-control leg of a measurement, for a
  sample count other than the one `mc.json` requests.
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

Records: `smoke-inverter/records/`.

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
exactly the requested corners x measurements pairs (36 rows by default, 810 with `--full`), each once -- rows
lifted from unrequested corners of the 45-point reference fail, not pass
vacuously.

After a schematic export, run `python3 sim/make_pex_dut_shims.py` from the
repository root. It refreshes the shim that each leaf bench's request decks
(`testbench/tb*.json`) `.include`, resolving paths as the PEX runner does, and
refuses a target outside those testbench directories. It preserves each shim's preamble, sorts the exported pins
into the deck's alphabetical instance order, and copies every byte after the
declaration from the export. A changed pin set stops the refresh before any
file is written. To list stale shims without writing, run
`python3 sim/make_pex_dut_shims.py --check`. The Python CI suite runs this check.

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
diff-receiver-pex <stage-dir>` into `campaigns/`.

Records: `diff-receiver-pex/records/`.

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

The signal-quality circuit, probe expressions and analysis are edited once, in
`driver-signal-quality/testbench/tb.json` and the deck it names. From the repository
root, `python3 sim/make_driver_pex_tb.py` refreshes both post-layout inputs. It
copies the analysis into `tb-sq.json` and looks up each selected probe's `spice`
expression by name. The request keeps its probe selection and order, raw units,
limits, corners and all other fields. Each selected schematic probe must have a
nonblank `spice` string and no `expr` key, since the schematic runner gives `expr`
precedence. An invalid probe stops the refresh before any file is written.
A current request keeps its bytes and modification time.

The same command refreshes the Monte Carlo campaign that measures this bench,
`driver-matching-mismatch/testbench/mc.json`. Its `match` and `xover` receivers
take the analysis and, by the same lookup, the `spice` of the ten probes they
select: four edge times, four rise/fall ratios and two crossover voltages. Each
receiver keeps its own probe selection and order (independent of `tb-sq.json`'s),
scales, limits and control, and the campaign its corners, seeds and execution
settings. A missing campaign file, a campaign without either receiver or an
invalid probe stops the refresh before any file is written. A current campaign
keeps its bytes and modification time, and so its item 9 pin. After editing the
analysis or a shared probe, rerun the generator and refresh the item 9 pins for
any changed testbench inputs (`signoff/README.md`); a recorded campaign keeps the
`mc.json` it archived, so its results stay those of the earlier definitions.

The deck both receivers name, `driver-matching-mismatch/testbench/driver_mc_tb.spice`,
repeats the stimulus of instance `xa`, so the same command refreshes its nine
stimulus cards from the signal-quality deck, out of the read the post-layout deck
is rendered from: the supply `vsup`, the input sources `vctl`, `btxdp` and `btxdm`,
the instance `xa`, the 50 pF loads `cdp` and `cdm`, and the supply-normalized line
voltages `bdpn` and `bdmn`. Each card is replaced where it stands, and `xa`'s nets
are moved, by pin name, into the pin order of the DUT the receivers include. Every
other line is the deck's own and is left as written: its header, the `rldp` and
`rldm` load resistors, and the `.param rload_ohm` card that the 330 ohm and 180 ohm
controls replace. The enable/disable instances `xb` and `xc` stay out. The deck and
the DUT are located as the mismatch runner opens them, by their literal names beside
`mc.json`. Both receivers must name the same netlist and include, the netlist must
be an existing deck of the campaign's own bench whose title line begins
`* driver-matching-mismatch -- `, and that deck and the signal-quality deck must
each hold every one of the nine cards exactly once; otherwise the refresh stops
before any file is written. Cards are counted as ngspice names devices, without
regard to letter case: `CDM` beside `cdm` is a second card of that name, and a lone
`CDM` is not the spelling the decks share, so both are refused. A current deck keeps
its bytes and modification time,
and so its item 9 pin. After editing a stimulus card (a line load, say), rerun the
generator and refresh the item 9 pins as above; a recorded campaign keeps the decks
it archived.

The generator copies the circuit cards into the deck named by `tb-sq.json`,
keeping that deck's preamble and DUT `.include` and moving each driver instance's
nets, by pin name, into the shim's pin order. The Python CI suite runs `--check`
to report stale files without rewriting them.

The static circuit is likewise edited once, in `driver-static/testbench/tb.json`
and the deck it names, and rendered into the deck `tb-static.json` names
(`driver_static_pex_tb.spice`), preamble, DUT `.include` and pin remapping as
above. The static request is read for that deck name only and is never rewritten.
The two heavier-load endpoint fixtures of #916 (`voh14k25_*`, 14.25 kohm VOH;
`vol1k425_*`, 1.425 kohm VOL) stay on the schematic bench: their six cards are the
only cards left out, since the post-layout request selects none of their probes.
Each of the six must be in the schematic deck exactly once, counted and spelled as
the stimulus cards above are, or the refresh stops
before writing any file; an edit confined to them does not reach the post-layout
deck. Either direction of drift in any other card is caught by `--check` and
repaired by a refresh.

By default, or with `--bench both`, the runner finishes static and then signal
quality and returns the first nonzero exit code. Each bench reads its own
committed record before it submits, so a record that cannot be read refuses
that bench alone (exit 2, nothing submitted) and the other bench still runs
(issue #2116).

Both benches extract with `--resistance-graph --resistance-network`
(`Bench.resistance_graph` and `Bench.resistance_network`; the second requires the
first, enforced where the `Bench` is built). The driver's two pad leads (DP, DM:
one device face and one promoted top-level pin) are the shape the legacy
per-fragment series sum over-charges -- a wide, short contacted device head counted
along its long axis. On a klt that carries klayout-tools#7028 and #7029 (0.10.0
does) the resistance graph solves each as a two-terminal path between its device
face and its pin, `klt pex` writing that `selected_resistance_ohm` as the net's
lumped R. Every other net keeps its established model unless the network mode
reduces it; `extraction.resistance_graph` in each envelope lists the outcome per
net. The benches run at the default graph caps: raising them is not a harness
option, because the extraction then does not return in usable time (the
`-static` records give the timings).

```bash
python3 sim/diff-driver-pex/run.py --dry-run    # pre-flight, no extraction
python3 sim/diff-driver-pex/run.py              # batch runs, equivalence gates, staging
python3 sim/diff-driver-pex/run.py --bench static    # one bench only
```

On klt 0.10.12 the extraction still writes the legacy star on 13 nets
(record `20261229-095024-49c22f8-static`, netlist only; klayout-tools#11991).
Allow hours for it: each bench took close to two hours to extract on a loaded
8-vCPU host.

Records: `diff-driver-pex/records/`, one history per bench (record ids end in
`-static` or `-sq`). **No record there is item-7 citable evidence**: each says
so in its own Status, where it also names the upstream issue that owns the gap
it met. Upstream owner of the gap the latest records met: klayout-tools#10135
(earlier ones: klayout-tools#7028, kernel direction; klayout-tools#7029, graph
terminal on a promoted pin; klayout-tools#9965). `run.py` calls the `klt` first
on `PATH`, so a producer newer than the host tool is a throwaway install placed
there (signoff/README.md "How to re-run the grading"); each record names its
producer. Evidence in the fleet artifact store (`campaigns/`, no `corners/`
committed).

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

For the pull-up, `make_dplus_pullup_load_tb.py` copies the nominal 15 kohm
tolerance bench's sweep, SPICE probes and two disabled-voltage maxima into
the PEX request. It also copies the nominal circuit into the PEX deck, keeping
the PEX header and DUT `.include` and reordering each pull-up instance to match
the shim's pins. Run `python3 sim/make_dplus_pullup_load_tb.py --check` to
check freshness, or omit `--check` to refresh the PEX inputs and host-load benches.

All five leaves use the equivalence gate in `sim/harness/pex_equivalence.py`,
covered by `sim/tests/test_pex_equivalence.py`. The gate requires an envelope
containing every requested (corner, measurement) pair exactly once, with finite
schematic values matching the committed reference at relative deviation <=
1e-6. Each delta row matches one requested pair only: a request naming a pair
twice (two units whose supplies round to one corner id, a repeated measurement
name) is credited once and fails on the second occurrence (issue #2072). Rows
from any other corner in the reference fail the gate. Four of the
five leaves additionally require the envelope's own top-level status to be
`pass`; the two driver benches (`Bench.check_nonzero_envelope`) do not, because
their extracted leg is expected to fail and that status reports it -- their
equivalence verdict, and so their exit code, covers the schematic leg alone.
That exception needs a measured envelope, one carrying a `delta` list. When
`klt pex` refuses before simulating (a missing layout, for instance) it exits
nonzero and writes its error object to the envelope path. The runner then exits
2 for a driver bench as for any other: it keeps the command, stdout, stderr and
that error JSON, and skips the comparison and the snapshot (issue #2090).
The single-ended receiver benches carry 7
of the committed bench's 8 measurements: `vref_v` probes a DUT-internal node by
name and is not extraction-portable (2AMLogic/klayout-tools#6990). `run.py` also
grades the extracted leg (`grading.json` in each run's manifest): the differential
receiver against the sensitivity bench's 18 checks per corner (RXD highs at
least 90% and lows at most 10% of that corner's supply at each common mode),
the single-ended receivers against their window/output-level checks, the pull-up through
`sim/harness/trim.py` over the 16 extracted code voltages.

Each leaf calls `sim/harness/pex_runner.py` with its leaf name, committed
reference record and bench directory. The runner reads the deck path from the
request and the pin-order shim path from the deck's `.include`. It stages those
files relative to the testbench directory. The include parsing and path expansion
rules live in `sim/harness/pex_inputs.py`, which the deck generators import too.
When an input lives elsewhere in the repository, it stages the request, deck and
direct includes at their repository-relative paths under the run's
`repo-inputs/` directory. The driver also names
the static and signal-quality variants for its requests and run IDs.
`sim/tests/test_pex_runner.py` exercises all five entry points. The single-ended
receivers share extracted-leg grading in `sim/harness/se_receiver_pex.py`.
The differential receiver and pull-up supply their own evaluators in `run.py`.
The receivers and the pull-up's disabled-state checks, which report raw values
and grade scaled ones, build each such row with `pex_runner.check_row`.
Each graded leaf hands its per-corner
evaluator to `Bench` as `grade_corner(cid, supply, raw, reference_tb)`. For
every bench the runner reads the committed reference record once, with the run's
inputs and before it submits to KLT, and passes the decoded document to the
equivalence gate: an edit to that record while the job runs does not change the
values the schematic leg is compared with. It reads the schematic reference
testbench the same way for a graded bench, so a run is graded against the
limits in force at its launch: an edit to that file while the job runs does not
change them. KLT never reads either file, so neither is among the inputs
compared on return. A record or rules that cannot be read -- missing, invalid
JSON or not a JSON object -- make the runner exit 2 for that bench and submit
nothing; a combined driver run still goes on to its other bench (issue #2116).
A dry run reads neither file, and the driver benches do not read the testbench.
The runner then passes it to
`pex_runner.grade_corners`, the one report assembly in
`sim/harness/pex_runner.py`: it
reads each requested corner's id, supply and raw extracted measurements through
`pex_equivalence.extracted_corners`, the one traversal in
`sim/harness/pex_equivalence.py`, calls the evaluator for each, and writes the
corners in request order with the verdict reduced over every visited check. The traversal is a view
of the delta rows for grading, and the equivalence gate there stays the authority
on which rows are valid and on the exit code. The driver benches
write `equivalence.json` only.

When KLT returns `not_checked` with extracted measurements, the graded benches
stage `equivalence.json` and `grading.json` and show KLT's warnings. The status
check in `equivalence.json` fails, the extracted grades carry `diagnostic_only`,
and the runner exits 2. This covers model-set differences even when every
schematic value matches the reference.

The three receiver benches also carry `testbench/tb-full.json`: the same
request at every corner of the leaf's committed schematic reference (45 points
for the differential receiver, 225 resistor-set points for each single-ended
receiver). `options.timeout_s` allows 900 seconds per simulation, matching the
default requests. `batch.job_timeout_s` sets a 3,600-second wall-clock limit per
job. With a fleet ceiling of 3,600 seconds, KLT 0.10.12 plans one job per leg.
That release caps each launch attempt at 900 seconds. `--wait-for-capacity`
controls the retry budget for capacity refusals.
Use `--full` to select this request for equivalence and extracted grading.
Add `--dry-run` to pre-flight the request before submission.

```bash
python3 sim/diff-receiver-pex/run.py --full
python3 sim/se-receiver-dp-pex/run.py --full
python3 sim/se-receiver-dm-pex/run.py --full
```

Cold start (one leaf shown; the other two differ only in directory):

```bash
python3 sim/se-receiver-dp-pex/run.py --dry-run    # pre-flight, no extraction
python3 sim/se-receiver-dp-pex/run.py              # batch run, equivalence gate, staging
```

Records: `se-receiver-dp-pex/records/`, `se-receiver-dm-pex/records/`,
`dplus-pullup-pex/records/`. Evidence in the fleet artifact store via
`python3 sim/run_store_evidence.py <bench> <stage-dir>`.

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
not a token substitution of one file.

The generator also refreshes the sweep and seven probes in each short and full
single-ended PEX request from the threshold definitions. After editing those
definitions, run `python3 sim/make_se_receiver_tb.py` from the repository root.
`--check` (run by `sim/tests`) reports stale generated inputs.

It also renders the two single-ended PEX decks, taking the supply, current probe,
input source and half-rail reference from the same template as the threshold and
Monte Carlo decks. Every deck wires its DUT instance line from one pin-to-node map
per leaf, keyed in the schematic export's pin order: the threshold deck follows that
order, the Monte Carlo deck moves only the output node, and the PEX deck takes the
keys in alphabetical order, the order `klt extract` writes the header in. On every
refresh the generator reads each PEX deck's shim once and refuses (exit 2, before
any write) a shim that does not declare exactly those pins in that order, so the
schematic and extracted legs of a `klt pex` run always connect the same net to the
same pin. `make_pex_dut_shims.py --check` stays the independent check on the shim
itself.

The `se-receiver-mismatch` campaign file (`testbench/mc.json`) takes each
receiver's sweep and the `spice` of its three probes from the same definitions,
on the Monte Carlo deck's own output node (`rxddp` / `rxddm`; the threshold
strings probe `rxdp` / `rxdm` and must not be copied verbatim). Only those fields
are refreshed: probe order, limits, the negative control, corners, seeds and
execution settings stay as written, so a clean refresh leaves the file (and its
item 9 pin) untouched.

The same command refreshes the sweep and all 18 measurements in both differential
receiver PEX requests from `diff-receiver-sensitivity/testbench/tb.json`, and the
sweep and the `spice` of the nine probes the `diff-receiver-mismatch` campaign
selects from that same bench (its `vth_*`, `rxd_p200_*` and `rxd_m200_*` rows; the
campaign keeps its own selection and order, limits, control, corners and seeds).
The requests and the campaign read one table of the 18 probes, built by the lookup
the driver generator uses: each probe must have a nonblank `spice` string and no
`expr` key. The schematic runner gives `expr` precedence, so a probe carrying both
would measure one thing on the schematic bench and another after layout and under
mismatch. An invalid probe stops the refresh before any file is written.
After editing that bench, rerun the generator and refresh the item 9 pins for any
changed testbench inputs (`signoff/README.md`).

It also renders `diff-receiver-pex/testbench/diff_receiver_pex_tb.spice` from the
deck that `diff-receiver-sensitivity/testbench/tb.json` names: the stimulus cards
are copied, the three receiver instances are reordered to the DUT shim's pin
order, and the generator writes the PEX header. Each deck keeps its own DUT
`.include`; a refresh is refused unless that include resolves, from the path the
request names, to a `differential_receiver` shim in the extracted pin order. Make
stimulus edits in the sensitivity deck and PEX header edits in the generator.

The six stimulus cards the Monte Carlo deck shares with that deck (`vsup`, `vd`,
`ehalf`, `vcm08`, `vcm165`, `vcm25`) are refreshed in
`diff-receiver-mismatch/testbench/diff_receiver_mc_tb.spice` from the sensitivity
deck too: the campaign's `diff` receiver names that deck, and only those six lines
are replaced, in place. Everything else in the deck stays as written: its header,
its direct VDD connections (no `vi*` current sense), the `skew_v` split and the
0.25 V negative control, so a clean refresh leaves the file (and its item 9 pin)
untouched. Edit those six sources in the sensitivity deck, never in the Monte
Carlo deck: an edit there alone is stale to `--check` and a refresh overwrites
it. The cards are read by the parser the driver generator uses
(`swap_cards` in `make_pex_dut_shims.py`), which finds a source by its name in any
letter case and ends every card it copies with a newline, so a source on an
unterminated last line of the sensitivity deck still lands on a line of its own.
A source that is missing, declared twice (`VCM25` beside `vcm25` counts) or
continued by a `+` line in either
deck, or a receiver whose `netlist` is not an existing deck under the campaign's
own `testbench/`, is refused (exit 2) before any file is written.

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
  the image's tree would execute. With staging the executed models are the submitter's files, and
  the runner refuses a submitter whose library is not the pinned (`f6eeac7`) one before it stages
  anything (`runner.verified_pdk`, the PVT runner's check); `mismatch.pdk_problems` fails a record
  whose report does not show `models_staged` on every shard, the pinned `provenance.pdk.version`
  and the pinned library hash.
  The shards are read by `results.batch_hosts`, the lookup the corner runner takes its job id
  from: a shard entry that is not an object counts as a shard that staged nothing, and a report
  must carry a batch job id for every shard, as a corner report must (#2093).
  Those checks see only the shards a report lists, so a report's job ids must also be the ones the
  batch envelope names for its request, in order (`mismatch.job_id_problems`): klt fills the
  envelope's `job_ids` from the report it collected, and a shard deleted whole from the report is
  a job only the envelope still names. The runner compares the two before it grades a report (exit
  2 with `--no-write`, otherwise a `FAIL` record that keeps the report and the envelope's ids), and
  `mismatch_lint` compares a committed report with the `job_ids` its `evidence.json` kept. A shard
  klt itself never reported is in neither list, and this cannot see it (#2120).
- The 400-sample requests are sharded (`remote.hosts: 4`, `batch.max_concurrent_jobs: 2`) because the
  fleet kills a job at its whole-job ceiling (3600 s) and loses every unit of it.
- Mismatch reaches the devices used here (g5v0d10v5 MOS and res_xhigh_po_1p41): each yield report's
  `distribution.stddev` of the threshold is non-zero, and `mismatch.grade` fails a record whose
  `spread_measures` have zero spread.
- `--from-work <dir>` grades and records a batch-set that already finished (for example when the
  harness stopped after the fleet did its work) without resubmitting; it byte-compares the requests and
  decks with what `mc.json` generates and the record says it was collected that way.
- A report must hold the samples its request asked for. `klt yield` grades the rows it is given (399
  draws are as sufficient to it as 400) and the record header states the requested counts, so the
  runner counts each report's Monte Carlo rows against its request's `monte_carlo.n` before it grades
  it (`mismatch.sample_count_problems`, the rule `mismatch_lint` applies to a committed report). A
  missing draw or an extra one is a finding: exit 2 with `--no-write`, otherwise a `FAIL` record that
  keeps the report as the evidence. In a `--from-work` collection such a report ranks as incomplete,
  beside one with an errored sample, so a short retry never replaces a full report (issue #2102).
  The runner is the only place this is checked for a stored record: the lint cannot count samples
  whose bytes are in the artifact store.
- Each leg of a yield measurement must account for the samples its request asked for as well. A
  draw can be in a report with one measurement's reading missing from it, which the count of draws
  above cannot see, and `klt yield` passes that measurement over 399 readings with a `sufficient`
  sample size. `mismatch.grade` therefore holds every measurement's nominal leg to `monte_carlo.n`
  and its negative control to `monte_carlo.n_control` (`mismatch.accounting_problems`): a leg
  accounts for the `n` its yield is over plus the errored, unmeasurable, censored and inconclusive
  samples klt left out of it. A control klt marks `not_applicable` reports no count and is held to
  none. A leg a sample short or one over is a finding naming the measurement, the leg and both
  counts. The run is still graded and is a `FAIL`: exit 1 with `--no-write`, otherwise a `FAIL`
  record that keeps the reports and the yield report. `mismatch_lint` applies the same rule to a
  committed yield report, as an error with the evidence, and as with the count of draws the runner
  is the only check a stored record gets. Equal counts do not show that one draw's reading was not
  repeated in place of another's (issue #2128).
- `--corner <id>` (repeatable) runs and **records** only the corners it names, so a campaign too big
  for one session lands one corner per record (`--corner tt` on `driver-matching-mismatch` is 4
  requests instead of 16). This is sound because `mc.json`'s statistical convention already makes each
  (receiver, corner) its own population with nothing pooled across corners: a corner-scoped record is
  a complete claim about the corners it covers and says nothing about the rest. What makes that
  readable rather than a loophole:
  - the record declares its coverage (`evidence.json` `corners`), and **Corners run** and **Result**
    say "covers N of the M corner(s) mc.json declares", naming the corners the record makes no claim
    about, so a partial record cannot be skim-read as a full one;
  - `mismatch_lint` derives campaign and yield completeness from that declaration instead of the full
    matrix, and checks the declaration: against the frozen `mc.json` for committed evidence, and for
    stored evidence against the committed manifest (`stored_coverage`, from the campaign object names)
    plus the record's own coverage statement — an undeclared corner id, an altered corner definition
    under a declared id, a duplicate, a **missing or empty** declaration, corners the manifest ran but
    the record does not claim, and a coverage statement other than the one the runner writes are all
    rejected, so the lint cannot be satisfied by declaring less coverage than was run;
  - within a covered corner both paths hold the record to one campaign list
    (`mismatch_lint._campaigns`: a nominal and a negative-control request for every receiver, what the
    runner stages and never records a subset of). A stored record whose manifest archived the live
    `mc.json` and lacks one of those request objects is rejected, naming it — one nominal request no
    longer stands for its corner (issue #2132). The reports stay optional: a `FAIL` record of a
    campaign that returned none still has both requests;
  - coverage is only the corner axis. Row coverage for sign-off is still decided by the manifest
    `spec_rows` citations (`signoff/README.md` item 6), so a partial record cannot flip a row to `met`.
  - an unknown id is an error naming the declared ids, and a repeated id selects once.

  Note `run_corners.py --corner` (the PVT runner) means something different and has the opposite
  recordability: there it is a `--no-write` debug subset of *process sections*. Here it selects by
  **corner id** from `mc.json` and is recordable. `--only` is the `run_mismatch.py` flag that stays
  unrecordable; it narrows campaign stems *within* the selected corners and never widens them.

The D+ and D- receivers are identical netlists and both campaigns use seed 166, so their sample sets are
numerically identical: one population counted for two receivers, not two independent draws (the record says so).

These campaigns are local mismatch only, at two corners per receiver; they do not replace the corner records and
say nothing about layout.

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
the corner definitions are compared too, every claimed corner must have the nominal and the
control request of each receiver among the manifest's objects (issue #2132), and a record covering
fewer corners than `mc.json` declares must carry, in **Corners run** and in **Result**, the
statement the runner writes for it (`mismatch.coverage_clause`). Otherwise the check degrades to
corner ids plus the record's own
statement, compared with the one the runner writes for the declared corners and the corners the
statement makes no claim about — nothing committed records the frozen corner set, so those are
taken on the record's word and a missing statement passes), and fails a record
that also commits `campaigns/<record-id>/`; like stored corner records, it cannot re-derive
PASS/FAIL from the bytes.

## dplus-pullup-mismatch, driver-matching-mismatch (Monte Carlo, T1 item 6, #223)

Same harness, runner and lint as `diff-receiver-mismatch` above (`run_mismatch.py`, `harness/mismatch.py`;
no registry change was needed, an experiment is any directory with `testbench/mc.json`). Seed 166, n = 400 per
corner, n = 50 deterministic negative control, `target_yield` 0.99 at 95 % confidence, batch backend only.
A measurement without a `limits` entry (edge times, per-code resistances) is a helper and is not graded.

- **`dplus-pullup-mismatch`**. One pull-up per sample with the
  trim code as the DC sweep variable, so all 16 codes see the same die (trim-at-test). Graded per sample:
  `best_err_ohm` <= 75 ohm and `n_in_window` >= 1 (1.425-1.575 kohm with the 15 kohm load). Corners: `tt`
  and the 45-point binding corner `ff` / 100 C / 3.3 V (largest best-code error, 27.05 ohm). **The pinned PDK has no
  mismatch model for `sky130_fd_pr__res_generic_po`** (checked: the subcircuit is a bare resistor and the global `rp1`
  spread is off in the `*_mm` sections), so the ladder spread is the testbench's own model, not a PDK claim:
  each of the five ladder resistors draws an independent relative error with sigma = A_R / sqrt(W*L),
  A_R = 1 %.um, an engineering assumption (the wrapper is `testbench/dplus_pullup_mm.spice`, generated by
  `testbench/make_mm_netlist.py`; a test checks it is current). The negative control is 1 kohm in series. Any
  result depends on the assumed A_R; global sheet-resistance spread is in the 225-point records, not here.
- **`driver-matching-mismatch`** (declared and tested, recorded one corner per record).
  Its analysis and ten probe expressions are those of `driver-signal-quality/testbench/tb.json`, and the
  nine stimulus cards of its deck (supply, inputs, instance `xa`, the 50 pF loads, the normalized line
  voltages) are those of the deck that file names:
  edit them there and run `python3 sim/make_driver_pex_tb.py`, whose `--check` the Python CI suite runs.
  At `sf40v36` and `fs100v36` the 180 ohm crossover control lands inside the window, so the row has no
  working sensitivity control there — `spec/decision-records/0008-xover-negative-control-load.md`
  measures the load dependence at all four corners and proposes re-deriving the control at 100 ohm,
  pending operator ratification. Receiver `match` grades the four rise/fall ratios (0.9-1.1), receiver `xover` grades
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

Records: `dplus-pullup-mismatch/records/`, `driver-matching-mismatch/records/` (the driver's cover one corner
each: match `Corners run`).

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

`n_nonmonotonic` is data, not a check, and nothing in a result says which pad
a voltage was probed on. A `vdp_cNN_v` card that reads another code's pad is
graded as code NN, and the corner can then pass on a code whose own resistance
is outside the window. `sim/tests/test_dplus_pullup_loads.py` therefore checks
the committed deck and request of all four loads (this bench and the three
host-load endpoints below) without the renderer: for each trim code, the
instance holding that code, its load resistor and the probe graded as that code
are on one pad.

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
the limit-carrying re-run. Only the claim changed: a record made before #864
does not state the interface row in its `Claim`.

Records: `dplus-pullup-tolerance/records/`. No Monte Carlo is run, and
**the pinned PDK's five bare process sections all use the typical resistor parameter set**
(`res_typical__cap_typical`), so the 45-point grid covers MOS corners and the resistor
temperature coefficient but not the resistor sheet-resistance spread; see "Resistor-set
coverage" below for the supplemental 225-point matrix, which also reproduces the
design-basis check in `design/README.md`. Provenance:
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
measurements. `--check` exits 1 when a committed file is stale;
`sim/tests/test_tb_generator_cli.py` runs it against the committed files, and
`sim/tests/test_dplus_pullup_loads.py` compares the three places in those
files with each other. The nominal bench is not rendered and keeps its
15 kohm.

What each load measures is read from the nominal bench, not repeated in the
renderer: `dplus-pullup-tolerance/testbench/tb.json` supplies the DC sweep and
the 20 probes the loads share with it (the pad voltage of each of the 16 trim
codes, and the release voltage and load current at both trim extremes). A
change to that sweep or to one of those probes makes `--check` report the
three load requests stale, and a refresh carries it into them. A shared probe
that is missing there, has a blank `spice` or also carries an `expr` key is
refused before any file is written. The nominal bench's six other probes read
sources the load decks do not have and are not copied. Because a wrong node in
the nominal file would now reach every load, `test_dplus_pullup_loads.py`
checks the four release probes against the deck wiring in the committed files
of all four benches, without the renderer.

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

Records: `dplus-pullup-load-14k25/records/`, `dplus-pullup-load-15k75/records/`,
`dplus-pullup-load-24k80/records/`, each with a 45-point history and a
225-point resistor-set one (`--variant resistor-sets`).
`docs/characterization.md`, "External load coverage", sets the three loads
beside the 15 kohm bench. The harness derives `r_cNN_ohm` from `V(DP)` as the
`.meas` card prints it (six significant figures); the two `expr` values are
computed by ngspice before printing, so the two agree only to the precision of
the printed voltage.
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

Records: `driver-signal-quality/records/`, `driver-static/records/`.
No Monte Carlo; resistor and MIM-capacitor process spread is not in the 45-point grid
(typical parameter set in all five sections; see "Resistor-set coverage"). Provenance: `reuse.lock.json` stamps
the gf180 driver schematic, netlist, testbench and record that were read; the sky130
decks are new except for the carried 50 pF load, stimulus and measurement
definitions named in `driver_tb.spice`. Device reasons: `design/README.md`.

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
missing measurement and fails the corner. Since #900 the bench states row 6-17,
the single-ended receiver output interface to the UTMI layer, as its claim and
grades it: DR-0018 (ratified 2026-12-23, for that row alone) requires each
single-ended output to switch within 3 `clk_144` cycles of RXD's edge, on either
side, so each of the 24 `off_dp_*` / `off_dm_*` carries a tb.json check of
+/-20.833 ns (3 / 144 MHz = 20.8333 ns, rounded down) and maps to the row in
`harness/spec_limits.py`, so the request carries the same limit for `klt sim` to
grade. `t_pad_*`, the crossing times, `both_low_*` and `both_high_*` carry no
bound and are reported, not graded: the ruling gives none for the two overlap
intervals or for RXD's own delay.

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

Records: `receiver-edge-skew/records/`. Two PASS records stand side by side,
neither superseding the other. `20261221-193725-dbac1c8` (#871) is the
measurement with no timing graded; it is the record `docs/bit-sync-budget.md`
section 7 and DR-0015 quote. `20261224-025400-9115eb0` (#900, batch job
`klt-sim-6e822d9d8d15`) states row 6-17 as its claim: a PASS means every
corner produced 180 finite measurements, every output crossed VDD/2 exactly
once per window, the stimulus crossed at its nominal voltage and each of the
24 offsets lies within +/-20.833 ns of RXD, graded by `klt sim` from the
request's limits and re-derived by the harness with no disagreement. It
simulates the same netlist (its snapshot is byte-identical) and reproduces
all 180 measurement ranges of the first record exactly: latest 13.48 ns
(`off_dm_e20_c2p0_kj_ns`, `ss_-40c_3.00v`), earliest 6.40 ns before RXD
(`off_dm_e20_c2p0_jk_ns`, `sf_-40c_3.00v`). Two records before it,
`20261224-022035-2865997` and `20261224-023306-e5e71a2`, are the fleet's
capacity refusals (`batch_no_capacity`; the pile-up is tracked as
2AMLogic/2am#10172): FAIL, no corner ran, nothing measured. The
pre-submit bound of 900 s x 45 + 120 s exceeds the fleet's 3600 s whole-job
ceiling on paper; the grid is submitted under the default `warn` mode, as the
driver benches are. The measured offsets and overlap intervals, by stimulus and
transition, are in `docs/bit-sync-budget.md` section 7 and, for every
measurement with the corners that set its range, in the record itself.

Mechanism (a local single-corner probe, an unrecorded observation, not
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

Cross-check result (the issue's second acceptance criterion; record
`20261221-193725-dbac1c8` points here for it): `recompute.py` on the
committed snapshot at `tt_27c_3.30v`, compared with the same run's `.meas`
values and with the record's values fetched from the artifact store: 180 of
180 quantities agree, worst 0.485 ps between the waveform and `.meas` on a
crossing time and 7e-12 mV on the crossover voltage; the record's values equal
the local run's to the printed precision. Repeated on 2026-12-24 for record
`20261224-025400-9115eb0` (#900), on its committed snapshot and against its
own stored `report.json`: the same 180 of 180 quantities, worst 0.485 ps and
7.11e-12 mV, and the record's values equal to the local run's at the printed
precision.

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
  simulated with corner- and temperature-dependent results (each record's
  Provenance names the ngspice that executed it).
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
`claim` and `record` prose). `dplus-pullup-tolerance`, `diff-receiver-sensitivity`, `se-receiver-dp-thresholds` and `se-receiver-dm-thresholds` have one.
Checks, stimulus, analysis and netlist are the base experiment's; only matrix, claim and record prose differ, and every
bound is unchanged. A complete record is the 225 unique PVT/section points (differential receiver: 3 common modes each =
675 combinations).

Records: each bench's own `records/` directory, beside its 45-point history. A 225-point record's `Corner matrix run`
reads "225 points" and names `sim/corners-resistor-sets.json`; pick it out with "Which record to read" under "Layout".

This is deterministic schematic evidence over the PDK's
global resistor/capacitor corner sets plus drawn-width tolerances (they are not resistor-only sections); per-device resistor
mismatch (including independent R1/R2 divider mismatch), Monte Carlo, layout parasitics and signoff are not covered.

`driver-static` and `driver-signal-quality` (#135) also declare a `resistor-sets` variant (bounds and
checks unchanged). The `driver-signal-quality` grid exceeds one fleet job's 3600 s whole-job ceiling, so
it runs as 8 independent shard jobs (`--hosts 8`; the record's job id lists all eight) with the
per-corner timeout at 2400 s in `tb.json` (raised from 1500 s, which a corner at -40 C exceeded; no
bound or check changed). The runner pins the submitting host's klt to the checked install through
`PDK_ROOT` in its own environment.
