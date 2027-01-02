"""Shared post-layout (klt pex) runner for the leaf benches.

Each entry point supplies its leaf and committed schematic reference. The
request names the deck, whose direct includes identify the files to freeze.
The differential driver supplies two requests in one bench directory.
Each run captures its request, deck and direct includes before submitting
the original request against the committed leaf GDS. This preserves KLT's
relative dependency resolution. The runner verifies the source inputs after
KLT returns before using the captured files for evidence. It checks the schematic
leg against the reference, grades the extracted leg where the bench supplies an
evaluator, and stages evidence for sim/run_store_evidence.py. The committed
reference record is read once with those inputs, before the submission, and so
are a graded bench's rules, the schematic bench's live testbench: KLT never
reads either, so nothing would compare them on its return, and an edit made
while the job runs can change neither the values the schematic leg is compared
with nor the limits that run is graded against.

    python3 sim/<bench>/run.py --dry-run    # pre-flight, no extraction
    python3 sim/<bench>/run.py              # batch run, equivalence gate, staging

The equivalence gate (sim/harness/pex_equivalence.py) compares every delta row's
schematic_value with the committed record's raw report at relative deviation
<= 1e-6 and exits 3 on any mismatch: the deck restructure (in-deck DUT .include,
pin-order shim, reordered instance line) is trusted only while the schematic leg
reproduces the committed numbers. The gate derives the expected (corner id,
measurement) pairs from the bench's own requested corners x measurements and
fails on any missing, duplicate, unexpected or non-finite row -- the committed
reference covers far more corners than a bench requests (45 for the differential
receiver and driver, 225 for the three smaller leaves). Rows from unrequested
corners fail the gate.

grading.json is written only for a bench whose `Bench` carries `grade_corner`:
the single-ended receivers' checks (sim/harness/se_receiver_pex.py), differential
receiver sensitivity and pull-up trim (their respective run.py files). The
driver writes only equivalence.json. klt pex grades only the request's declared supply-absolute
limits, so a bench's supply-relative or cross-row criteria are evaluated there,
per corner, on the requested corners' raw extracted measurements as
`pex_equivalence.extracted_corners` reads them from the delta rows (the one
traversal behind every graded bench). Around those checks, `grade_corners` is the
one report assembly behind every graded bench: it takes the bench's schematic
reference testbench as loaded before the submission, consumes that traversal once,
writes each corner's supply and the bench's per-corner details in request order,
and reduces the verdict over every visited check. A grading FAIL never changes
the exit code -- only equivalence does -- and `Bench.summarize` adds its lines over
the grading to the end-of-run report: `grading_summary` by default, a bench's own
formatter when it supplies one, nothing for an explicit None.

For a bench with `check_nonzero_envelope` (the differential driver, whose extracted
leg is expected to fail) a nonzero `klt pex` exit and a fail/error envelope status are
retained and staged, and the equivalence verdict covers the schematic leg alone, so
exit 0 keeps its meaning. That holds only for an envelope carrying a `delta` list, the
report of a run that got as far as measuring. When `klt pex` refuses before simulating
(a missing layout, say) it writes its error object to the envelope path instead. That
has no `delta`, so it is a refusal here as for every other bench: exit 2, nothing
compared and no snapshot frozen.

A graded bench also stages its reports when KLT returns `not_checked` with extracted
measurements, such as when the device model sets differ. The equivalence gate still
requires `pass`, the extracted grades are marked diagnostic, and the runner exits 2.

For a bench with `resistance_graph` (the differential driver) the `klt pex` call adds
`--resistance-graph`, and the extracted leg simulates the graph-solved lumped R of
every two-terminal net the graph solves in place of the legacy per-fragment series sum.

For a bench with `resistance_network` (which requires `resistance_graph`; the differential
driver) the call adds `--resistance-network` too: every solved graph with three or more
ports whose faces and landings map onto the emitted card terminals is written as its
Kron-reduced terminal network in place of the legacy star (klayout-tools#9966, first in
the klt 0.10.9 release). The per-net outcome -- `reduced`, `scalar` or `legacy`, with its
fallback reason -- is read from `extraction.resistance_graph.nets[].network` in the
envelope, never assumed from the flag.

Exit codes: 0, the schematic leg is equivalent; 2, the inputs could not be staged,
or the reference record or a graded bench's rules could not be read (nothing is
submitted for that bench), the inputs changed during the run, or klt pex refused
or failed (its stdout/stderr kept under the stage dir);
3, the schematic leg is not equivalent; 4, the run's stage or snapshot already exists.

The run's netlist is frozen as sim/<bench>/netlist-snapshots/<run-id>.spice in the
bench's own directory, composed by the shared harness helper (`compose_snapshot`: deck
bytes, then each in-deck `.include` target inlined behind a
`* ---- included: <path> ----` banner). The snapshot differs from the deck staged
into the artifact store and is written into the tracked tree immediately. The store
step is a separate command: if a run is abandoned before `python3 sim/run_store_evidence.py`
mints its summary, the stray snapshot must be deleted by hand --
`sim/harness/evidence_lint.py` fails CI on any snapshot file no summary record cites.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from . import pex_equivalence, results
from .pex_inputs import deck_includes, expand_input_path
from .runner import compose_snapshot, write_snapshot

REPO = Path(__file__).resolve().parents[2]
REL_TOL = pex_equivalence.REL_TOL
# Top-level paths owned by the batch runner and its klt pex invocation, by role.
# Declare each name here only: the KLT arguments and the writes look it up.
RUN_OUTPUTS = {
    "command": "command.txt",
    "netlist": "extracted-netlist.spice",
    "envelope": "pex-envelope.json",
    "outdir": "klt-pex",
    "stdout": "pex-stdout.json",
    "stderr": "pex-stderr.txt",
    "equivalence": "equivalence.json",
    "grading": "grading.json",
}
# Staged inputs may not take these top-level names, in any letter case.
RESERVED_NAMES = frozenset(name.casefold() for name in RUN_OUTPUTS.values())


def grading_summary(grading: dict) -> list[str]:
    """The default end-of-run grading line (`Bench.summarize`): verdict and check count."""
    return [f"extracted-leg grading: {'PASS' if grading['all_pass'] else 'FAIL'} "
            f"({sum(len(c['checks']) for c in grading['corners'].values())} checks)"]


@dataclass(frozen=True)
class Bench:
    """One leaf's per-bench facts; everything else in the pex flow is shared.

    Paths are derived against a repo root (the real tree by default) so the
    self-tests can drive `main` against a scratch copy without writing into the
    tracked tree.

    `grade_corner(cid, supply, raw, reference_tb)`, when given, is the bench's
    evaluator for one extracted corner, from which `grade_corners` assembles the
    grading.json document (None: the bench writes only equivalence.json).
    `summarize(grading)` returns the lines over that
    document for the end-of-run report: `grading_summary` unless the bench supplies
    its own, or nothing for an explicit None.
    """

    leaf: str               # klt pex --top and the layout/analog/<leaf>/ GDS dir
    bench: str              # sim/<bench> directory; also the run_store_evidence name
    reference_report: Path  # this leaf's committed schematic record (raw report)
    grade_corner: Callable[[str, float, dict, dict], dict] | None = None
    summarize: Callable[[dict], Iterable[str]] | None = grading_summary
    variant: str = ""       # distinguishes tb-<variant>.json and its staged run and snapshot
    # Drivers: klt pex exits nonzero with envelope status fail/error for the failing
    # extracted leg. Retain that envelope, and judge only the schematic leg (the
    # envelope-status row is skipped); every other bench keeps both checks. A nonzero
    # exit whose envelope has no `delta` list is still a refusal (exit 2).
    check_nonzero_envelope: bool = False
    # Pass `--resistance-graph`: klt pex then writes each two-terminal net's
    # graph-solved `selected_resistance_ohm` as its lumped R instead of the legacy
    # per-fragment series sum, which charges a wide, short contacted device head
    # along its long axis. The driver's pad leads (DP, DM: one device face, one
    # promoted pin) are that shape; a net the graph does not solve keeps the legacy value.
    resistance_graph: bool = False
    resistance_network: bool = False

    def __post_init__(self) -> None:
        if self.resistance_network and not self.resistance_graph:
            raise ValueError(f"{self.bench}{self.suffix}: resistance_network requires resistance_graph")

    @property
    def suffix(self) -> str:
        return f"-{self.variant}" if self.variant else ""

    def gds(self, repo: Path = REPO) -> Path:
        return repo / f"layout/analog/{self.leaf}/{self.leaf}.gds"

    def bench_dir(self, repo: Path = REPO) -> Path:
        return repo / "sim" / self.bench

    def tb(self, repo: Path = REPO, *, full: bool = False) -> Path:
        stem = "tb-full" if full else "tb"
        return self.bench_dir(repo) / "testbench" / f"{stem}{self.suffix}.json"

    def load_reference_tb(self) -> dict:
        """Load the live testbench for <schematic bench>/corners/<run>/report.json."""
        return read_json_object(self.reference_report.parents[2] / "testbench/tb.json")


def read_json_object(path: Path) -> dict:
    """The JSON object at `path`: the one decoder of every file this runner reads
    besides its staged inputs -- the committed reference record, the grading rules
    and the envelope KLT returns. A missing file, invalid JSON or any other root
    raises with the path named."""
    try:
        document = json.loads(path.read_text())
    except ValueError as exc:  # An OSError names the file itself.
        raise ValueError(f"{path}: {exc}") from exc
    if not isinstance(document, dict):
        raise ValueError(f"{path}: expected a JSON object, found {type(document).__name__}")
    return document


def grade_corners(cfg: Bench, envelope: dict, tb: dict, reference_tb: dict) -> dict:
    """The grading.json document of a graded bench, assembled around its own checks.

    `cfg.grade_corner(cid, supply, raw, reference_tb)` takes each requested corner
    as `pex_equivalence.extracted_corners` yields it (the one traversal, consumed
    here) with the caller's `reference_tb`, and returns that corner's
    entry -- `checks`, its own check rows, and whatever else it records per corner.
    Entries are written in
    request order under `{"supply_v": supply, ...}`, so of a repeated corner id
    the later entry is the displayed one, while `all_pass` is reduced over every
    visited corner's checks and keeps the earlier failure.

    Nothing is read from disk here. `run_bench` loads `cfg.load_reference_tb()`
    once, before it submits to KLT, so the limits are those in force at launch.
    """
    corners: dict[str, dict] = {}
    all_pass = True
    for cid, supply, raw in pex_equivalence.extracted_corners(envelope, tb):
        entry = cfg.grade_corner(cid, supply, raw, reference_tb)
        corners[cid] = {"supply_v": supply, **entry}
        all_pass = all_pass and all(r["verdict"] == "pass" for r in entry["checks"])
    return {"leaf": cfg.leaf, "leg": "extracted", "all_pass": all_pass, "corners": corners}


def check_verdict(name: str, rule: dict, meas: dict, supply: float) -> str:
    """Grade a scaled measurement at the corner supply. A missing measurement fails."""
    passed = name in meas and not results.rule_problems(name, rule, meas, supply)
    return "pass" if passed else "FAIL"


def check_row(cid: str, supply: float, meas: dict, name: str, rule: dict,
              label: str, value: object, bound: str) -> dict:
    """One `checks` row of a `grade_corners` entry, graded by a schematic bench rule.

    The verdict uses the scaled measurements in `meas`. The row displays `value`
    in the evaluator's units, with a non-finite float written as null.
    """
    if isinstance(value, float) and not math.isfinite(value):
        value = None  # JSON has no representation for infinity or NaN.
    return {"corner_id": cid, "check": label, "value": value,
            "verdict": check_verdict(name, rule, meas, supply), "bound": bound}


def head_sha(repo: Path = REPO) -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo,
                          capture_output=True, text=True, check=True).stdout.strip()[:7]


def input_stamp(path: Path) -> tuple[int, int, int, int, int]:
    """Identify the source file and catch edits even if its bytes are restored."""
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def stage_inputs(request: Path, stage: Path, repo: Path):
    """Capture the submitted files and stage their bytes in a shared directory layout."""
    repo = Path(os.path.abspath(repo))
    captured: dict[Path, tuple[Path, tuple[int, ...], bytes]] = {}

    def capture(source: Path) -> bytes:
        if source not in captured:
            # Normalize the destination only. KLT opens the source path as written.
            location = Path(os.path.abspath(source))
            if not location.is_relative_to(repo):
                raise ValueError(f"testbench input {source} is outside the repository")
            captured[source] = location, input_stamp(source), source.read_bytes()
        return captured[source][2]

    tb = json.loads(capture(request))
    deck = request.parent / expand_input_path(tb["netlist"])
    includes = [deck.parent / expand_input_path(target)
                for target in deck_includes(capture(deck).decode())]
    for include in includes:
        capture(include)

    base = Path(os.path.abspath(request.parent))
    stage_base = stage
    if any(not location.is_relative_to(base) for location, _, _ in captured.values()):
        # Mirror the repository layout so sibling references stay inside the run.
        base, stage_base = repo, stage / "repo-inputs"

    staged = {}
    for source, (location, stamp, data) in captured.items():
        dest = stage_base / location.relative_to(base)
        top = dest.relative_to(stage).parts[0]
        if top.casefold() in RESERVED_NAMES:
            raise ValueError(f"testbench input {source} conflicts with run output {top}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_file():
            if dest.read_bytes() != data:
                raise ValueError(f"testbench input {source} conflicts with staged input {dest}")
        else:
            dest.write_bytes(data)
        staged[source] = dest, stamp

    staged_deck = staged[deck][0]
    staged_includes = [staged[include][0] for include in includes]
    return tb, staged_deck, staged_includes, staged


def pex_cmd(cfg: Bench, request: Path, stage: Path, backend: str, wait: int, dry_run: bool,
            repo: Path = REPO) -> list[str]:
    cmd = ["klt", "pex", str(cfg.gds(repo)), str(request),
           "--top", cfg.leaf, "--pdk", "sky130A", "--deck", "sky130",
           "--backend", backend]
    if cfg.resistance_graph:
        cmd.append("--resistance-graph")
    if cfg.resistance_network:
        cmd.append("--resistance-network")
    if backend == "batch":
        cmd += ["--wait-for-capacity", str(wait)]
    if dry_run:
        cmd += ["--dry-run"]
    else:
        cmd += ["-o", str(stage / RUN_OUTPUTS["netlist"]),
                "--envelope-out", str(stage / RUN_OUTPUTS["envelope"]),
                "--outdir", str(stage / RUN_OUTPUTS["outdir"])]
    return cmd + ["--format", "json"]


def main(cfg: Bench | tuple[Bench, ...], argv=None, repo: Path = REPO) -> int:
    benches = (cfg,) if isinstance(cfg, Bench) else cfg
    ap = argparse.ArgumentParser(
        description=f"Post-layout (klt pex) runner for the {benches[0].leaf} leaf. See sim/README.md.")
    ap.add_argument("--dry-run", action="store_true", help="klt pex pre-flight, nothing extracted")
    ap.add_argument("--backend", choices=("batch", "local"), default="batch")
    ap.add_argument("--wait-for-capacity", type=int, default=600)
    if all(b.tb(repo, full=True).is_file() for b in benches):
        ap.add_argument("--full", action="store_true",
                        help="submit testbench/tb-full.json (the committed reference's full corner set)")
    else:
        ap.set_defaults(full=False)
    ap.add_argument("--stage-dir", type=Path, default=repo / "sim/.work" / benches[0].bench)
    if len(benches) > 1:
        ap.add_argument("--bench", choices=[b.variant for b in benches] + ["both"], default="both")
    args = ap.parse_args(argv)
    if len(benches) > 1 and args.bench != "both":
        benches = tuple(b for b in benches if b.variant == args.bench)

    first_error = 0
    for bench in benches:
        if bench.variant:
            print(f"[{bench.variant}] {bench.tb(repo, full=args.full).name}")
        result = run_bench(bench, args, repo)
        if result and not first_error:
            first_error = result
    return first_error


def run_bench(cfg: Bench, args: argparse.Namespace, repo: Path) -> int:
    started = time.monotonic()
    request = cfg.tb(repo, full=args.full)
    if args.dry_run:
        stage = args.stage_dir / f"dry-run{cfg.suffix}"
        stage.mkdir(parents=True, exist_ok=True)
        cmd = pex_cmd(cfg, request, stage, args.backend, args.wait_for_capacity, True, repo)
        r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        (stage / "dry-run-stdout.json").write_text(r.stdout)
        (stage / "dry-run-stderr.txt").write_text(r.stderr)
        if r.returncode != 0:
            print(f"dry-run refused (exit {r.returncode}): {r.stderr.strip()[-400:]}", file=sys.stderr)
            return 2
        envelope = json.loads(r.stdout)
        print(f"dry-run: status={envelope.get('status')} "
              f"units={[u['corner_id'] for u in envelope['testbenches'][0]['sim']['units']]}")
        return 0

    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    rid = f"{timestamp}-{head_sha(repo)}{cfg.suffix}"
    stage = args.stage_dir.resolve() / rid
    try:
        stage.mkdir(parents=True)
    except FileExistsError:
        print(f"error: {stage} exists; evidence is append-only", file=sys.stderr)
        return 4
    try:
        tb, deck, includes, staged = stage_inputs(request, stage, repo)
        # KLT never reads the reference record or the grading rules, so nothing
        # compares them on its return. Read both here: an edit during the job must
        # change neither this run's comparison nor its limits.
        reference_report = read_json_object(cfg.reference_report)
        reference_tb = None if cfg.grade_corner is None else cfg.load_reference_tb()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"cannot stage testbench {request}: {exc}", file=sys.stderr)
        return 2

    # KLT resolves model libraries and nested includes relative to their source files.
    cmd = pex_cmd(cfg, request, stage, args.backend, args.wait_for_capacity, False, repo)
    (stage / RUN_OUTPUTS["command"]).write_text(" ".join(cmd) + "\n")
    print(f"submitting klt pex (backend {args.backend}); stage {stage}")
    r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
    elapsed = time.monotonic() - started
    (stage / RUN_OUTPUTS["stdout"]).write_text(r.stdout)
    (stage / RUN_OUTPUTS["stderr"]).write_text(r.stderr)
    envelope_path = stage / RUN_OUTPUTS["envelope"]
    try:
        envelope = read_json_object(envelope_path)
    except (OSError, ValueError) as exc:
        print(f"klt pex failed (exit {r.returncode}, {elapsed:.0f}s). Cannot read "
              f"{envelope_path.name} ({exc}). Stdout and stderr kept under {stage}.",
              file=sys.stderr)
        return 2

    # A nonzero exit is decided here, once. Two kinds of envelope are a measured run
    # and go on to the comparison; every other one is a refusal.
    diagnostic_only = False
    if r.returncode:
        if cfg.check_nonzero_envelope and isinstance(envelope.get("delta"), list):
            # The driver's failing extracted leg. The error object KLT writes here when
            # it refuses before simulating has no delta, so it is not mistaken for one.
            # An empty list still reaches the gate, which reports every pair missing.
            print(f"klt pex exited {r.returncode}; checking and staging the returned envelope",
                  file=sys.stderr)
        elif (
            not cfg.check_nonzero_envelope
            and cfg.grade_corner is not None
            and envelope.get("status") == "not_checked"
            and envelope.get("passed", 0) > 0
        ):
            # KLT retains the passing delta-row count when model comparability qualifies
            # a measured envelope as not_checked. An unmeasured envelope has no passing rows.
            diagnostic_only = True
            print(f"klt pex exited {r.returncode} with status not_checked. "
                  "Staging diagnostic grades and returning exit 2.", file=sys.stderr)
            for warning in envelope.get("warnings") or []:
                print(warning, file=sys.stderr)
        else:
            print(f"klt pex failed (exit {r.returncode}, {elapsed:.0f}s); envelope and stderr "
                  f"kept under {stage} (a failed attempt is committed evidence per AC 6)",
                  file=sys.stderr)
            return 2
    staged_bytes = {}
    try:
        for source, (dest, stamp) in staged.items():
            if dest not in staged_bytes:
                staged_bytes[dest] = dest.read_bytes()
            if (
                input_stamp(source) != stamp
                or source.read_bytes() != staged_bytes[dest]
            ):
                raise ValueError(f"testbench input changed: {source}")
    except (OSError, ValueError) as exc:
        print(f"cannot use PEX result: {exc}", file=sys.stderr)
        return 2

    ok, rows = pex_equivalence.check_equivalence(envelope, tb, reference_report,
                                                 require_pass_status=not cfg.check_nonzero_envelope)
    (stage / RUN_OUTPUTS["equivalence"]).write_text(json.dumps(
        {"reference_record": str(cfg.reference_report.relative_to(REPO)), "rel_tol": REL_TOL,
         "equivalent": ok, "rows": rows}, indent=1) + "\n")
    grading = None if cfg.grade_corner is None else grade_corners(cfg, envelope, tb, reference_tb)
    if grading is not None:
        if diagnostic_only:
            grading["diagnostic_only"] = True
        (stage / RUN_OUTPUTS["grading"]).write_text(json.dumps(grading, indent=1) + "\n")
    included_bytes = [
        (os.path.relpath(path, deck.parent), staged_bytes[path]) for path in includes
    ]
    body = compose_snapshot(staged_bytes[deck], included_bytes)
    try:
        write_snapshot(cfg.bench_dir(repo), rid, body)
    except FileExistsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4

    bb = envelope.get("body_bias") or {}
    mm = envelope.get("model_mismatch")
    bad = [r_ for r_ in rows if r_["verdict"] != "ok"]
    print(f"klt pex status={envelope.get('status')} corners={envelope.get('corner_count')} "
          f"delta rows pass/fail/error={envelope.get('passed')}/{envelope.get('failed')}/"
          f"{envelope.get('errored')} body_bias={bb.get('status')} "
          f"model_mismatch={'present' if mm else 'null'} elapsed={elapsed:.0f}s")
    print(f"equivalence vs {cfg.reference_report.relative_to(REPO)}: "
          f"{'OK' if ok else f'{len(bad)} MISMATCH(ES)'} ({len(rows)} rows)")
    if grading is not None and cfg.summarize is not None:
        for line in cfg.summarize(grading):
            print(line)
    for r_ in bad[:10]:
        print(f"  {r_['corner_id']} {r_['measurement']}: committed={r_['committed']} "
              f"schematic={r_['schematic']}", file=sys.stderr)
    print(f"evidence staged under {stage}; netlist frozen to netlist-snapshots/{rid}.spice; "
          f"store with: python3 sim/run_store_evidence.py {cfg.bench} {stage}")
    if diagnostic_only:
        return 2
    return 0 if ok else 3
