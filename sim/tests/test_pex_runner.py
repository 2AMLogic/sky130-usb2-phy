"""Every leaf pex entry point routes to the one shared runner.

The refactors this suite pins: issue #419 folded sim/se-receiver-dp-pex/run.py and
sim/se-receiver-dm-pex/run.py (two 238-line copies) onto one shared implementation;
issue #425 moved that implementation to sim/harness/pex_runner.py and put the two
remaining leaf runners on it -- sim/diff-receiver-pex/run.py, which also gave up
its count-only inline equivalence gate for the shared exact-pair gate, and
sim/dplus-pullup-pex/run.py. Each entry point supplies thin `Bench` configs (plus,
for the pull-up, its own extracted-leg trim evaluator). Issue #664 took the
envelope-to-grading translation both graded benches each carried -- delta rows to
per-corner raw measurements -- into `pex_equivalence.extracted_corners`; issue
#1067 took the report assembly after it -- corners in request order, the verdict
over every visited check -- into `pex_runner.grade_corners`, which calls
each bench's per-corner evaluator; issue #2097 moved the read of the rules those
evaluators grade against out of that assembly to before the submission, so an
edit made while the job runs cannot change a run's limits; issue #2116 moved the
read of the committed record the schematic leg is compared with there too, so an
unreadable record refuses that bench before it submits -- a combined driver run
goes on to its other bench -- and a mid-run edit cannot change the comparison.
What must not regress:
each entry point still selects its OWN layout, testbench and reference record,
stages and freezes its snapshot beneath its OWN bench directory, composes the
snapshot as deck + inlined includes, keeps the latest committed per-bench
snapshot byte-for-byte, and preserves the exit-code contract -- 0 for a
matching schematic leg, 3 for a mismatching one (for every bench, also when the delta's rows are lifted from
corners the bench never requested), 4 for a re-written run id, 2 for a refused
klt pex call -- plus the grading verdicts (grading failures do not change the
exit code; only equivalence does).

Toolchain-free: the klt pex call is faked with an envelope whose schematic leg
lifts (corner, measurement) values verbatim from the bench's own committed
reference record (the same shape sim/tests/test_pex_equivalence.py builds:
`conftest.pex_envelope`), runs
land in a scratch repo + stage directory, and every byte compared against is
committed in this tree.
"""

import copy
import dataclasses
import datetime
import json
import math
import os
import shutil
import sys
import types
from pathlib import Path

import pytest
from conftest import load_entry, pex_envelope, reference_of, track_calls, track_opens

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))

import make_driver_pex_tb  # noqa: E402
import make_se_receiver_tb  # noqa: E402
from harness import evidence_lint, pex_equivalence, pex_inputs, pex_runner, results, runner  # noqa: E402


ENTRY = {bench: load_entry(bench) for bench in (
    "diff-receiver-pex", "se-receiver-dp-pex", "se-receiver-dm-pex", "dplus-pullup-pex",
    "diff-driver-pex")}
DRIVER = ENTRY["diff-driver-pex"]
CONFIGS = {name: mod.BENCH for name, mod in ENTRY.items() if mod is not DRIVER}
CONFIGS.update({f"{cfg.bench}-{cfg.variant}": cfg for cfg in DRIVER.BENCHES})
RID = "20261201-120000-deadbee"  # frozen clock + faked git sha; never a committed run id
EXTRACTED = b"* klt extraction output\n"
TT = "tt/3.300V/27C"
# What `klt pex` 0.10.18 prints on stderr, and writes to --envelope-out as well, when it
# refuses before simulating (here a missing layout): an error object, no status, no delta.
KLT_ERROR = json.dumps({"schema_version": 1, "error": {
    "command": "pex",
    "message": "extraction failed: file not found: layout/analog/leaf/leaf.gds"}}, indent=2) + "\n"

# Per bench, the committed facts each entry point must keep (sim/README.md): the
# leaf, the binding corners requested beside tt, the equivalence row count and
# one unrequested reference corner whose rows passed a count-only gate.
FACTS = {
    "diff-receiver-pex": {"leaf": "differential_receiver", "binding": ["sf/3.000V/100C"],
                          "rows": 36, "unrequested": "ff/3.000V/-40C"},
    "se-receiver-dp-pex": {"leaf": "se_receiver_dp", "binding": ["ff_lh/3.000V/100C"],
                           "rows": 14, "unrequested": "sf/3.000V/100C"},
    "se-receiver-dm-pex": {"leaf": "se_receiver_dm", "binding": ["ff_lh/3.000V/100C"],
                           "rows": 14, "unrequested": "sf/3.000V/100C"},
    "dplus-pullup-pex": {"leaf": "dplus_pullup", "binding": ["fs_hl/3.000V/100C"],
                         "rows": 52, "unrequested": "sf/3.000V/100C"},
    "diff-driver-pex-static": {"leaf": "differential_driver",
                               "binding": ["fs/3.600V/-40C", "sf/3.600V/-40C"],
                               "rows": 171, "unrequested": "tt/3.000V/-40C"},
    "diff-driver-pex-sq": {"leaf": "differential_driver",
                           "binding": ["fs/3.600V/100C", "sf/3.600V/-40C", "fs/3.000V/100C"],
                           "rows": 204, "unrequested": "tt/3.000V/-40C"},
}
# grading checks per run (per corner: 18 differential or 8 single-ended checks, 2 voff bounds + 1 trim)
CHECKS = {"diff-receiver-pex": 36, "se-receiver-dp-pex": 16, "se-receiver-dm-pex": 16, "dplus-pullup-pex": 6}
# each graded bench's own end-of-run lines over a passing grading (Bench.summarize);
# the pull-up's best codes are the committed schematic leg through sim/harness/trim.py
SUMMARY = {
    "diff-receiver-pex": ["extracted-leg grading: PASS (36 checks)"],
    "se-receiver-dp-pex": ["extracted-leg grading: PASS (16 checks)"],
    "se-receiver-dm-pex": ["extracted-leg grading: PASS (16 checks)"],
    "dplus-pullup-pex": ["extracted trim at tt/3.300V/27C: PASS (best code 8: 1480.33 ohm)",
                         "extracted trim at fs_hl/3.000V/100C: PASS (best code 14: 1467.41 ohm)"],
}


def cfg_of(bench):
    return CONFIGS[bench]


def requested_corner_ids(tb):
    """Read corners in request order, independently of the gate's expected pairs."""
    return list(dict.fromkeys(map(pex_equivalence.unit_corner_id, tb["corners"]["units"])))


def envelope_from_reference(cfg, *, corners=None, tb=None):
    """A synthetic klt pex envelope, built fresh on every call, over `corners`
    (default: exactly this bench's requested corners) x its measurements, schematic
    values lifted verbatim from its own committed record (`conftest.pex_envelope`).
    A caller that already decoded the request passes it as `tb`."""
    tb = json.loads(cfg.tb().read_text()) if tb is None else tb
    names = [m["name"] for m in tb["measurements"]]
    if corners is None:
        corners = requested_corner_ids(tb)
    return pex_envelope(reference_of(cfg), corners, names)


def mutated_measurement(cfg, cid, name, replace):
    """One measurement perturbed alike in both legs, from a fresh decode of the
    bench's request, a fresh envelope and a private copy of the record's `cid`
    corner (the record itself is shared between cases: `conftest.reference_of`):
    the (`cid`, `name`) schematic sample and its extracted delta value both become
    `replace(value)`, or are both removed when `replace` is None. Returns
    (request, envelope, schematic corner, delta row)."""
    tb = json.loads(cfg.tb().read_text())
    env = envelope_from_reference(cfg, tb=tb)
    corner = copy.deepcopy(next(c for c in reference_of(cfg)["corners"] if c["corner_id"] == cid))
    sample = next(m for m in corner["measurements"] if m["name"] == name)
    delta = next(r for r in env["delta"] if (r["corner_id"], r["spec_row"]) == (cid, name))
    if replace is None:
        corner["measurements"].remove(sample)
        del delta["extracted_value"]
    else:
        sample["value"] = delta["extracted_value"] = replace(sample["value"])
    return tb, env, corner, delta


def mismatch_first_tt_row(env):
    """Push the first TT row's schematic leg off the record; returns its name."""
    row = next(r for r in env["delta"] if r["corner_id"] == TT)
    row["schematic_value"] *= 1.001  # >> the 1e-6 gate
    return row["spec_row"]


def fake_klt(monkeypatch, envelope, returncode=0, on_submit=None, refusal=None,
             refusal_in_envelope=False):
    """Replace every subprocess the shared runner launches: `klt pex` writes the
    fixture envelope to the request's --envelope-out (or answers a dry-run); git
    answers a fixed short sha. With `refusal`, only the submission is refused: a
    dry-run is accepted with exit 0, while a non-dry-run call exits `returncode`
    with that stderr, no stdout and no output files -- except, with
    `refusal_in_envelope`, the same text at --envelope-out, which is where KLT
    also writes the error object of a refusal it makes before simulating. Returns
    the recorded klt command lines."""
    calls = []

    def run(cmd, *a, **k):
        if cmd[0] == "git":
            return types.SimpleNamespace(returncode=0, stdout="deadbeef99\n", stderr="")
        calls.append(cmd)
        if refusal is not None and "--dry-run" not in cmd:
            if refusal_in_envelope:
                Path(cmd[cmd.index("--envelope-out") + 1]).write_text(refusal)
            return types.SimpleNamespace(returncode=returncode, stdout="", stderr=refusal)
        stdout = json.dumps({"status": "accepted", "testbenches": [
            {"sim": {"units": [{"corner_id": "tt/3.300V/27C"}, {"corner_id": "ff_lh/3.000V/100C"}]}}]})
        if "--dry-run" not in cmd:
            assert envelope is not None, "unexpected KLT extraction without a fixture envelope"
            if on_submit:
                on_submit(Path(cmd[3]))
            Path(cmd[cmd.index("-o") + 1]).write_bytes(EXTRACTED)
            out = Path(cmd[cmd.index("--envelope-out") + 1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(envelope))
        return types.SimpleNamespace(returncode=0 if refusal is not None else returncode,
                                     stdout=stdout, stderr="")

    monkeypatch.setattr(pex_runner.subprocess, "run", run)
    return calls


def freeze_clock(monkeypatch):
    """Pin the run id: a frozen UTC clock and `fake_klt`'s git sha make every run
    mint RID, so a re-run of the same second is provably the same run id."""
    class Frozen(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 1, 12, 0, 0, tzinfo=tz)

    monkeypatch.setattr(pex_runner, "datetime",
                        types.SimpleNamespace(datetime=Frozen, timezone=datetime.timezone))


def scratch_repo(tmp_path, cfg):
    """A scratch repo shaped for one bench: its committed testbench bytes at their
    real relative paths, so `main(..., repo=scratch)` never writes into this tree."""
    tb_dir = tmp_path / "repo" / "sim" / cfg.bench / "testbench"
    shutil.copytree(cfg.tb().parent, tb_dir)
    return tmp_path / "repo"


def committed_snapshot(cfg):
    """The snapshot the bench's standing (newest) record froze. Evidence is append-only,
    so superseded runs' snapshots stay committed; the run id sorts chronologically."""
    snaps = sorted((cfg.bench_dir() / "netlist-snapshots").glob(f"*{cfg.suffix}.spice"))
    assert snaps, "no committed netlist snapshot for this bench"
    return snaps[-1]


def requested_deck(cfg, repo=pex_runner.REPO):
    request = cfg.tb(repo)
    return request.parent / json.loads(request.read_text())["netlist"]


def composed_snapshot(cfg, repo):
    """The bytes the shared runner must freeze for this bench in `repo`: the deck,
    then each in-deck include inlined behind its banner."""
    deck = requested_deck(cfg, repo)
    return runner.snapshot_body(deck.parent, deck.name, pex_inputs.deck_includes(deck.read_text()))


def reference_copy(tmp_path, monkeypatch, cfg):
    """`cfg` selecting a private copy of its schematic record, with the live rules
    `Bench.load_reference_tb` reads beside it, at their repo-relative paths under a
    scratch root the runner takes for the repository: a test can edit or damage the
    record a run is compared with, or the rules a run is graded against. Returns
    (config, rules path). Called again for another committed config, the copy
    lands under the same root."""
    root = tmp_path / "reference"
    # the committed tree, not the patched REPO: a second call finds the first root there
    report = root / cfg.reference_report.relative_to(SIM.parent)
    rules = report.parents[2] / "testbench" / "tb.json"
    for source, dest in ((cfg.reference_report, report),
                         (cfg.reference_report.parents[2] / "testbench" / "tb.json", rules)):
        dest.parent.mkdir(parents=True)
        shutil.copy(source, dest)
    monkeypatch.setattr(pex_runner, "REPO", root)
    return dataclasses.replace(cfg, reference_report=report), rules


def invoke(cfg, argv, repo):
    if cfg.variant:
        # a driver bench stands in for its variant among the driver's benches
        benches = tuple(cfg if b.variant == cfg.variant else b for b in DRIVER.BENCHES)
        return DRIVER.main(benches, ["--bench", cfg.variant, *argv], repo=repo)
    return ENTRY[cfg.bench].main(cfg, argv, repo=repo)


def run_main(cfg, monkeypatch, tmp_path, envelope):
    calls = fake_klt(monkeypatch, envelope)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    rc = invoke(cfg, ["--stage-dir", str(tmp_path / "work")], repo=scratch)
    return calls, scratch, tmp_path / "work" / (RID + cfg.suffix), rc


@pytest.mark.parametrize("bench", list(FACTS))
def test_each_entry_point_owns_its_leaf_facts(bench):
    """Every per-bench fact matches the committed one
    and every referenced file exists in the tracked tree at its leaf-named path."""
    cfg, facts = cfg_of(bench), FACTS[bench]
    assert cfg.bench + cfg.suffix == bench and cfg.leaf == facts["leaf"]
    assert cfg.gds().is_file() and cfg.leaf in str(cfg.gds())
    deck = requested_deck(cfg)
    shim, = pex_inputs.deck_includes(deck.read_text())
    assert cfg.tb().is_file() and deck.is_file() and (deck.parent / shim).is_file()
    reference = {"static": "driver-static", "sq": "driver-signal-quality"}.get(
        cfg.variant, bench.removesuffix("-pex"))
    assert cfg.reference_report.is_file()
    assert cfg.reference_report.relative_to(SIM).parts[0].startswith(reference)
    assert cfg.bench_dir(Path("scratch")) == Path("scratch/sim") / cfg.bench
    requested = requested_corner_ids(json.loads(cfg.tb().read_text()))
    assert requested == [TT, *facts["binding"]] and facts["unrequested"] not in requested


def test_bench_configs_cover_five_distinct_leaves():
    benches = list(CONFIGS.values())
    assert len({p.leaf for p in benches}) == len({p.bench for p in benches}) == 5
    decks = {requested_deck(p) for p in benches}
    assert len({deck.parent / inc for deck in decks for inc in pex_inputs.deck_includes(deck.read_text())}) == 5
    assert len(decks) == len({p.reference_report for p in benches}) == 6
    # Only the driver writes equivalence.json alone. Both single-ended receivers share an evaluator.
    assert {p.bench for p in benches if p.grade_corner is None} == {"diff-driver-pex"}
    assert cfg_of("se-receiver-dp-pex").grade_corner is cfg_of("se-receiver-dm-pex").grade_corner
    assert cfg_of("dplus-pullup-pex").grade_corner is not cfg_of("se-receiver-dp-pex").grade_corner
    # only the pull-up supplies its own report lines; every other bench takes the default
    assert {p.bench for p in benches
            if p.summarize is not pex_runner.grading_summary} == {"dplus-pullup-pex"}
    # only the driver's two benches extract with the resistance graph: its pad leads are
    # the wide, short contacted heads the legacy per-fragment series sum over-charges
    assert {p.bench + p.suffix for p in benches if p.resistance_graph} == {
        "diff-driver-pex-static", "diff-driver-pex-sq"}
    assert {p.bench + p.suffix for p in benches if p.resistance_network} == {
        "diff-driver-pex-static", "diff-driver-pex-sq"}
    assert all(p.resistance_graph for p in benches if p.resistance_network)
    # only the driver's extracted leg is expected to fail: every other bench still
    # requires a passing envelope status
    assert {p.bench + p.suffix for p in benches if p.check_nonzero_envelope} == {
        "diff-driver-pex-static", "diff-driver-pex-sq"}


def test_pex_cmd_pairs_the_network_flag_with_the_graph_flag(tmp_path):
    """`--resistance-network` requires `--resistance-graph` (klt refuses the one
    without the other), and on klt 0.10.9 -- which carries the klayout-tools#9966
    fix that groups each card terminal's faces and landings onto one node -- it is
    what moves the multi-terminal nets the graph alone left on the legacy star onto
    a Kron-reduced terminal network. The shared command builder emits the two
    together, graph first, on the batch and the dry-run forms alike; a bench that
    asks for the network without the graph is refused where the config is built."""
    cfg = cfg_of("diff-driver-pex-static")
    for backend, dry_run in (("batch", False), ("batch", True), ("local", False)):
        cmd = pex_runner.pex_cmd(cfg, cfg.tb(), tmp_path, backend, 600, dry_run)
        assert cmd.index("--resistance-graph") < cmd.index("--resistance-network")
    graph_only = dataclasses.replace(cfg, resistance_network=False)
    cmd = pex_runner.pex_cmd(graph_only, cfg.tb(), tmp_path, "batch", 600, False)
    assert "--resistance-graph" in cmd and "--resistance-network" not in cmd
    with pytest.raises(ValueError, match="resistance_network requires resistance_graph"):
        dataclasses.replace(cfg_of("diff-receiver-pex"), resistance_network=True)


@pytest.mark.parametrize("bench", list(ENTRY))
def test_no_entry_point_keeps_a_private_copy_of_the_flow(bench):
    """The consolidation itself: an entry point owns its `Bench` -- and at most its
    own grading -- never a private runner or equivalence gate. The count-only
    `check_equivalence` sim/diff-receiver-pex carried until #425 must not come back,
    and no entry point launches klt or git on its own."""
    mod = ENTRY[bench]
    assert mod.main is pex_runner.main and mod.Bench is pex_runner.Bench
    for name in ("head_sha", "deck_includes", "write_snapshot", "pex_cmd", "check_equivalence",
                 "extracted_corners"):
        assert not hasattr(mod, name), name
    source = Path(mod.__file__).read_text()
    assert "subprocess" not in source and "argparse" not in source


@pytest.mark.parametrize("bench", list(FACTS))
def test_matching_leg_grades_and_freezes_under_the_own_bench(tmp_path, monkeypatch, capsys, bench):
    """The happy path per entry point: own GDS and testbench in the klt command, own
    reference record in equivalence.json, grading exactly where the bench has an
    evaluator, exit 0, and the snapshot -- the shared composition -- under its own
    bench directory."""
    cfg, facts = cfg_of(bench), FACTS[bench]
    loads = track_calls(monkeypatch, pex_runner.Bench, "load_reference_tb")
    env = envelope_from_reference(cfg)
    reads = track_opens(monkeypatch, [cfg.reference_report], reads_only=True)
    calls, scratch, stage, rc = run_main(cfg, monkeypatch, tmp_path, env)
    assert rc == 0, capsys.readouterr().err
    # the committed record is read once per run
    assert reads == [cfg.reference_report]
    # the grading rules are read once per graded run; the driver never reads them
    assert loads == ([(cfg,)] if bench in CHECKS else [])
    # own layout and own request, never a sibling leaf's
    cmd = calls[-1]
    assert cmd[2:4] == [str(cfg.gds(scratch)), str(cfg.tb(scratch))]
    assert ("--resistance-graph" in cmd) == cfg.resistance_graph
    assert ("--resistance-network" in cmd) == cfg.resistance_network
    assert (stage / "extracted-netlist.spice").read_bytes() == EXTRACTED
    assert cmd[cmd.index("--top"):cmd.index("--top") + 2] == ["--top", cfg.leaf]
    joined = " ".join(cmd)
    for other, of in FACTS.items():
        if of["leaf"] != cfg.leaf:
            assert f"{of['leaf']}/{of['leaf']}.gds" not in joined and f"sim/{cfg_of(other).bench}/" not in joined
    # own committed reference record
    equiv = json.loads((stage / "equivalence.json").read_text())
    assert equiv["equivalent"] and len(equiv["rows"]) == facts["rows"]
    assert equiv["reference_record"] == str(cfg.reference_report.relative_to(pex_runner.REPO))
    assert equiv["rel_tol"] == pex_equivalence.REL_TOL
    # grading iff the bench supplies an evaluator
    out = capsys.readouterr().out
    if bench in CHECKS:
        grading = json.loads((stage / "grading.json").read_text())
        assert grading["all_pass"] and grading["leaf"] == cfg.leaf and grading["leg"] == "extracted"
        assert sum(len(c["checks"]) for c in grading["corners"].values()) == CHECKS[bench]
        assert set(grading["corners"]) == {TT, *facts["binding"]}
        assert all(line in out for line in SUMMARY[bench])
    else:
        assert not (stage / "grading.json").exists()
        assert "grading" not in out and "trim" not in out
    assert f"equivalence vs {equiv['reference_record']}: OK ({facts['rows']} rows)" in out
    assert f"store with: python3 sim/run_store_evidence.py {cfg.bench} {stage}" in out
    # staged bench inputs and the snapshot land in the own bench directory
    snap = cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}{cfg.suffix}.spice"
    assert snap.read_bytes() == composed_snapshot(cfg, scratch)
    assert snap.read_bytes() == committed_snapshot(cfg).read_bytes()
    deck = requested_deck(cfg, scratch)
    for f in (cfg.tb(scratch), deck, *(deck.parent / inc for inc in pex_inputs.deck_includes(deck.read_text()))):
        assert (stage / f.name).read_bytes() == f.read_bytes()


@pytest.mark.parametrize("bench", list(FACTS))
def test_a_run_abandoned_before_the_store_step_fails_the_evidence_lint(tmp_path, monkeypatch, bench):
    """The runner freezes the snapshot into the tracked tree and leaves the store step to a
    separate command. A run that stops there has a snapshot and no record, and the evidence
    lint refuses it under every entry point -- the driver's two variants too, whose testbenches
    are not named `tb.json` and whose snapshots the lint used to pass over (issue #2032). Adding
    a record file of the run's id, and nothing else, is what clears the finding."""
    cfg = cfg_of(bench)
    _, scratch, _, rc = run_main(cfg, monkeypatch, tmp_path, envelope_from_reference(cfg))
    assert rc == 0
    shutil.copy(SIM / "corners.json", scratch / "sim" / "corners.json")
    rid = RID + cfg.suffix
    assert evidence_lint.lint_all(scratch / "sim") == [
        f"{cfg.bench}: netlist-snapshots/{rid}.spice: no summary record cites it"]
    record = cfg.bench_dir(scratch) / "records" / f"{rid}.md"
    record.parent.mkdir()
    record.write_text("")
    assert not any("netlist-snapshots/" in p for p in evidence_lint.lint_all(scratch / "sim"))


def test_staging_and_snapshot_follow_the_requested_deck_and_its_includes(tmp_path, monkeypatch):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    request = cfg.tb(scratch)
    tb = json.loads(request.read_text())
    old_deck = request.parent / tb["netlist"]
    old_shim = request.parent / "differential_receiver_pex_dut.spice"

    tb["netlist"] = "revised/receiver.spice"
    request.write_text(json.dumps(tb))
    deck = request.parent / tb["netlist"]
    deck.parent.mkdir()
    shim = deck.parent / "revised dut.spice"
    shim.write_bytes(b"* revised DUT\n" + old_shim.read_bytes())
    deck.write_bytes(old_deck.read_bytes().replace(old_shim.name.encode(), shim.name.encode()))

    fake_klt(monkeypatch, envelope_from_reference(cfg))
    freeze_clock(monkeypatch)
    stage = tmp_path / "work" / RID
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 0
    for path in (request, deck, shim):
        assert (stage / path.relative_to(request.parent)).read_bytes() == path.read_bytes()
    assert not (stage / old_deck.name).exists() and not (stage / old_shim.name).exists()
    snap = cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}.spice"
    assert snap.read_bytes() == (deck.read_bytes() + b"\n* ---- included: revised dut.spice ----\n"
                                 + shim.read_bytes())


@pytest.mark.parametrize("shared_deck", [False, True], ids=["shared-include", "shared-deck"])
def test_staging_and_snapshot_follow_sibling_inputs(tmp_path, monkeypatch, shared_deck):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    request = cfg.tb(scratch)
    tb = json.loads(request.read_bytes())
    original_deck = request.parent / tb["netlist"]
    original_include, = pex_inputs.deck_includes(original_deck.read_text())

    deck = original_deck
    if shared_deck:
        deck = request.parent.parent / "shared" / original_deck.name
        deck.parent.mkdir()
        tb["netlist"] = os.path.relpath(deck, request.parent)
        request.write_text(json.dumps(tb))
    dut = request.parent.parent / "devices" / original_include
    dut.parent.mkdir()
    dut.write_bytes((original_deck.parent / original_include).read_bytes() + b"\n* shared DUT\n")
    include = os.path.relpath(dut, deck.parent)
    deck.write_text(original_deck.read_text().replace(original_include, include))

    submitted = {}

    def read_inputs(submitted_request):
        submitted_tb = json.loads(submitted_request.read_bytes())
        submitted_deck = (submitted_request.parent / submitted_tb["netlist"]).resolve()
        submitted_include, = pex_inputs.deck_includes(submitted_deck.read_text())
        submitted_dut = (submitted_deck.parent / submitted_include).resolve()
        assert (submitted_request, submitted_deck, submitted_dut) == (request, deck, dut)
        for path in (submitted_request, submitted_deck, submitted_dut):
            submitted[path] = path.read_bytes()

    fake_klt(monkeypatch, envelope_from_reference(cfg), on_submit=read_inputs)
    freeze_clock(monkeypatch)
    stage = tmp_path / "work" / RID
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 0
    for path in (request, deck, dut):
        staged = stage / "repo-inputs" / path.relative_to(scratch)
        assert staged.read_bytes() == submitted[path]
    assert (stage / "extracted-netlist.spice").read_bytes() == EXTRACTED
    snap = cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}.spice"
    banner = f"\n* ---- included: {include} ----\n".encode()
    assert snap.read_bytes() == submitted[deck] + banner + submitted[dut]


@pytest.mark.parametrize("absolute", [False, True], ids=["relative", "absolute"])
def test_staging_and_snapshot_use_klt_expanded_paths(tmp_path, monkeypatch, absolute):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    request = cfg.tb(scratch)
    tb = json.loads(request.read_bytes())
    original_deck = request.parent / tb["netlist"]
    original_include, = pex_inputs.deck_includes(original_deck.read_text())

    deck = request.parent / "selected deck" / original_deck.name
    include_root = request.parent if absolute else deck.parent
    dut = include_root / "selected DUT" / original_include
    monkeypatch.setenv("PEX_DECK_DIR", str(deck.parent) if absolute else deck.parent.name)
    monkeypatch.setenv("PEX_DUT_DIR", str(dut.parent) if absolute else dut.parent.name)
    tb["netlist"] = "${PEX_DECK_DIR}/" + deck.name
    include = "$PEX_DUT_DIR/" + dut.name
    request.write_text(json.dumps(tb))
    deck.parent.mkdir()
    deck.write_text(original_deck.read_text().replace(original_include, include))
    dut.parent.mkdir()
    dut.write_bytes((original_deck.parent / original_include).read_bytes() + b"\n* selected DUT\n")

    # Literal-path files exercise the silent evidence mismatch as well as lookup.
    literal_deck = request.parent / tb["netlist"]
    literal_deck.parent.mkdir()
    literal_deck.write_bytes(deck.read_bytes() + b"\n* stale deck\n")
    for parent in (deck.parent, literal_deck.parent):
        literal_dut = parent / include
        literal_dut.parent.mkdir()
        literal_dut.write_bytes(b"* stale DUT\n")

    submitted = {}

    def read_inputs(submitted_request):
        submitted_tb = json.loads(submitted_request.read_bytes())
        submitted_deck = submitted_request.parent / os.path.expandvars(submitted_tb["netlist"])
        submitted_include, = pex_inputs.deck_includes(submitted_deck.read_text())
        submitted_dut = submitted_deck.parent / os.path.expandvars(submitted_include)
        assert (submitted_deck, submitted_dut) == (deck, dut)
        for path in (submitted_request, submitted_deck, submitted_dut):
            submitted[path.relative_to(request.parent)] = path.read_bytes()

    fake_klt(monkeypatch, envelope_from_reference(cfg), on_submit=read_inputs)
    freeze_clock(monkeypatch)
    stage = tmp_path / "work" / RID
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 0
    for name in (request.name, deck.relative_to(request.parent), dut.relative_to(request.parent)):
        path = Path(name)
        assert (stage / path).is_file(), f"KLT selected {path}, but it was not staged"
        assert (stage / path).read_bytes() == submitted[path]
    assert not (stage / literal_deck.relative_to(request.parent)).exists()
    assert (stage / "extracted-netlist.spice").read_bytes() == EXTRACTED
    snap = cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}.spice"
    deck_bytes = submitted[deck.relative_to(request.parent)]
    dut_bytes = submitted[dut.relative_to(request.parent)]
    include_name = os.path.relpath(dut, deck.parent).encode()
    assert snap.read_bytes() == deck_bytes + b"\n* ---- included: " + include_name + b" ----\n" + dut_bytes


@pytest.mark.parametrize("dependency", ["nested-include", "local-models"])
def test_submitted_request_resolves_local_dependencies(tmp_path, monkeypatch, dependency):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    request = cfg.tb(scratch)
    tb = json.loads(request.read_bytes())
    if dependency == "nested-include":
        deck = request.parent / tb["netlist"]
        shim_name, = pex_inputs.deck_includes(deck.read_text())
        shim = deck.parent / shim_name
        shim.write_bytes(shim.read_bytes() + b'\n.include "bias.spice"\n')
        path = shim.parent / "bias.spice"
    else:
        tb["models"] = {"lib": "local-models.spice"}
        request.write_text(json.dumps(tb))
        path = request.parent / tb["models"]["lib"]
    data = b"* local dependency\n"
    path.write_bytes(data)

    def read_dependency(submitted_request):
        submitted_tb = json.loads(submitted_request.read_bytes())
        if dependency == "nested-include":
            submitted_deck = submitted_request.parent / submitted_tb["netlist"]
            submitted_shim_name, = pex_inputs.deck_includes(submitted_deck.read_text())
            submitted_shim = submitted_deck.parent / submitted_shim_name
            include, = pex_inputs.deck_includes(submitted_shim.read_text())
            resolved = submitted_shim.parent / include
        else:
            resolved = submitted_request.parent / submitted_tb["models"]["lib"]
        assert resolved.read_bytes() == data

    fake_klt(monkeypatch, envelope_from_reference(cfg), on_submit=read_dependency)
    freeze_clock(monkeypatch)
    assert invoke(cfg, ["--stage-dir", str(tmp_path / "work")], scratch) == 0


@pytest.mark.parametrize("bench,generator", [
    ("diff-receiver-pex", make_se_receiver_tb),
    ("diff-driver-pex-sq", make_driver_pex_tb),
    ("diff-driver-pex-static", make_driver_pex_tb),
])
def test_current_refresh_during_submission_preserves_snapshot(tmp_path, monkeypatch, bench, generator):
    cfg = cfg_of(bench)
    for tb in SIM.glob("*/testbench"):
        shutil.copytree(tb, tmp_path / "sim" / tb.relative_to(SIM))
    shutil.copytree(SIM.parent / "design/netlist", tmp_path / "design/netlist")
    monkeypatch.setattr(generator, "SIM", tmp_path / "sim")
    expected = composed_snapshot(cfg, tmp_path)

    def refresh(submitted_request):
        assert submitted_request == cfg.tb(tmp_path)
        assert generator.main([]) == 0

    fake_klt(monkeypatch, envelope_from_reference(cfg), on_submit=refresh)
    freeze_clock(monkeypatch)
    stage = tmp_path / "work" / (RID + cfg.suffix)
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], tmp_path) == 0
    equiv = json.loads((stage / "equivalence.json").read_text())
    assert equiv["equivalent"] and len(equiv["rows"]) == FACTS[bench]["rows"]
    snap = cfg.bench_dir(tmp_path) / "netlist-snapshots" / f"{RID}{cfg.suffix}.spice"
    assert snap.read_bytes() == expected


@pytest.mark.parametrize("changed", ["request", "deck", "include", "restored"])
def test_worktree_edits_after_submission_refuse_snapshot(tmp_path, monkeypatch, capsys, changed):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    request = cfg.tb(scratch)
    submitted = {}
    edited = None

    def edit_after_read(submitted_request):
        nonlocal edited
        tb = json.loads(submitted_request.read_bytes())
        deck = submitted_request.parent / tb["netlist"]
        shim_name, = pex_inputs.deck_includes(deck.read_text())
        shim = deck.parent / shim_name
        for path in (submitted_request, deck, shim):
            submitted[path.name] = path.read_bytes()

        edited = {"request": request, "deck": deck, "include": shim, "restored": shim}[changed]
        if changed == "request":
            (request.parent / "other.spice").write_text("* replacement circuit\n")
            request.write_text(json.dumps(dict(tb, netlist="other.spice")))
        else:
            edited.write_text("* edited circuit\n")
        if changed == "restored":
            edited.write_bytes(submitted[edited.name])

    fake_klt(monkeypatch, envelope_from_reference(cfg), on_submit=edit_after_read)
    freeze_clock(monkeypatch)
    stage = tmp_path / "work" / RID
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 2
    assert f"testbench input changed: {edited}" in capsys.readouterr().err
    for name, data in submitted.items():
        assert (stage / name).read_bytes() == data
    assert (stage / "extracted-netlist.spice").read_bytes() == EXTRACTED
    assert (stage / "pex-envelope.json").is_file()
    assert not (stage / "equivalence.json").exists()
    snap = cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}.spice"
    assert not snap.exists()


def test_each_staged_circuit_input_is_opened_once_after_submission(
    tmp_path, monkeypatch
):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    deck = requested_deck(cfg, scratch)
    (shim,) = pex_inputs.deck_includes(deck.read_text())
    extra = deck.parent / "extra.spice"
    extra.write_bytes(b"* another include\n")
    with deck.open("a") as stream:
        stream.write(f'\n.include "{extra.name}"\n.include "{extra.name}"\n')
    expected = composed_snapshot(cfg, scratch)

    stage = tmp_path / "work" / RID
    paths = [stage / name for name in (deck.name, shim, extra.name)]
    opened = track_opens(monkeypatch, paths)
    fake_klt(
        monkeypatch, envelope_from_reference(cfg), on_submit=lambda _: opened.clear()
    )
    freeze_clock(monkeypatch)
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 0
    assert sorted(opened) == sorted(paths)
    snap = cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}.spice"
    assert snap.read_bytes() == expected


def test_staged_include_edit_before_comparison_refuses_snapshot(
    tmp_path, monkeypatch, capsys
):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    deck = requested_deck(cfg, scratch)
    (shim,) = pex_inputs.deck_includes(deck.read_text())
    stage = tmp_path / "work" / RID

    def edit_staged_include(_request):
        (stage / shim).write_bytes(b"* changed during submission\n")

    fake_klt(monkeypatch, envelope_from_reference(cfg), on_submit=edit_staged_include)
    freeze_clock(monkeypatch)
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 2
    assert f"testbench input changed: {deck.parent / shim}" in capsys.readouterr().err
    assert not (stage / "equivalence.json").exists()
    assert not (cfg.bench_dir(scratch) / "netlist-snapshots").exists()


def test_staged_include_replaced_during_grading_freezes_compared_bytes(
    tmp_path, monkeypatch
):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    deck = requested_deck(cfg, scratch)
    (shim,) = pex_inputs.deck_includes(deck.read_text())
    expected = composed_snapshot(cfg, scratch)
    stage = tmp_path / "work" / RID
    check_equivalence = pex_equivalence.check_equivalence
    replacement = b"* replacement after input comparison\n"

    def grade_with_replacement(*args, **kwargs):
        (stage / shim).write_bytes(replacement)
        return check_equivalence(*args, **kwargs)

    monkeypatch.setattr(pex_equivalence, "check_equivalence", grade_with_replacement)
    fake_klt(monkeypatch, envelope_from_reference(cfg))
    freeze_clock(monkeypatch)
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 0
    assert (stage / shim).read_bytes() == replacement
    snap = cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}.spice"
    assert snap.read_bytes() == expected


@pytest.mark.parametrize(("source", "name", "expand"), [
    ("deck", "extracted-netlist.spice", False),
    ("include", "extracted-netlist.spice", False),
    ("deck", "equivalence.json", False),
    ("include", "klt-pex/dut.spice", False),
    ("include", "KLT-PEX/dut.spice", False),
    ("deck", "extracted-netlist.spice", True),
    ("include", "extracted-netlist.spice", True),
])
def test_output_name_collision_refused_before_submission(tmp_path, monkeypatch, capsys, source,
                                                         name, expand):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    request = cfg.tb(scratch)
    tb = json.loads(request.read_text())
    deck = request.parent / tb["netlist"]
    target = request.parent / name
    target.parent.mkdir(parents=True, exist_ok=True)
    declared = name
    if expand:
        monkeypatch.setenv("PEX_INPUT", name)
        declared = "${PEX_INPUT}"
    if source == "deck":
        target.write_bytes(deck.read_bytes())
        request.write_text(json.dumps(dict(tb, netlist=declared)))
    else:
        shim, = pex_inputs.deck_includes(deck.read_text())
        target.write_bytes((deck.parent / shim).read_bytes())
        deck.write_text(deck.read_text().replace(shim, declared))
    calls = fake_klt(monkeypatch, None)
    freeze_clock(monkeypatch)
    stage = tmp_path / "work" / RID
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 2
    assert f"conflicts with run output {Path(name).parts[0]}" in capsys.readouterr().err
    assert not calls
    assert not (stage / name).exists()
    assert not (cfg.bench_dir(scratch) / "netlist-snapshots").exists()


def test_existing_run_directory_preserves_its_extracted_output(tmp_path, monkeypatch):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    stage = tmp_path / "work" / RID
    stage.mkdir(parents=True)
    extracted = stage / "extracted-netlist.spice"
    extracted.write_bytes(b"* extraction from the run in progress\n")
    calls = fake_klt(monkeypatch, None)
    freeze_clock(monkeypatch)
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 4
    assert not calls
    assert extracted.read_bytes() == b"* extraction from the run in progress\n"


@pytest.mark.parametrize("bench", list(FACTS))
def test_mismatching_schematic_leg_exits_3(tmp_path, monkeypatch, capsys, bench):
    cfg, facts = cfg_of(bench), FACTS[bench]
    env = envelope_from_reference(cfg)
    name = mismatch_first_tt_row(env)
    _, _, stage, rc = run_main(cfg, monkeypatch, tmp_path / bench, env)
    assert rc == 3
    equiv = json.loads((stage / "equivalence.json").read_text())
    assert not equiv["equivalent"]
    bad = [r for r in equiv["rows"] if r["verdict"] == "MISMATCH"]
    assert [(r["corner_id"], r["measurement"]) for r in bad] == [(TT, name)]
    captured = capsys.readouterr()
    assert f"1 MISMATCH(ES) ({facts['rows']} rows)" in captured.out
    # every bench echoes its mismatching rows on stderr (the drift #425 closed:
    # the pull-up runner had dropped this printout)
    assert f"  {TT} {name}: committed=" in captured.err
    if bench in CHECKS:
        # the extracted leg still grades: the mismatch is schematic-only
        assert json.loads((stage / "grading.json").read_text())["all_pass"]


@pytest.mark.parametrize("bench", list(FACTS))
def test_rows_lifted_from_an_unrequested_corner_exit_3(tmp_path, monkeypatch, capsys, bench):
    """The count-only gap #425 closed: a passing envelope with the right number of
    rows and the committed reference value in each, but the requested binding
    corner replaced by a corner of the same reference the bench never asked for.
    sim/diff-receiver-pex's inline gate exited 0 on this shape; every entry point
    must now exit 3."""
    cfg, facts = cfg_of(bench), FACTS[bench]
    env = envelope_from_reference(cfg, corners=[TT, *facts["binding"][:-1], facts["unrequested"]])
    n_meas = sum(r["corner_id"] == facts["unrequested"] for r in env["delta"])
    assert len(env["delta"]) == facts["rows"] and env["status"] == "pass"  # what a count-only gate checks
    _, _, stage, rc = run_main(cfg, monkeypatch, tmp_path / bench, env)
    assert rc == 3
    equiv = json.loads((stage / "equivalence.json").read_text())
    assert not equiv["equivalent"]
    verdicts = [r["verdict"] for r in equiv["rows"]]
    # Each substituted row produces one unexpected and one missing pair.
    assert sum(v.startswith("missing delta row") for v in verdicts) == n_meas
    assert sum(v.startswith("delta row is not a requested") for v in verdicts) == n_meas
    assert verdicts.count("ok") == facts["rows"] - n_meas
    assert f"{2 * n_meas} MISMATCH(ES) ({facts['rows'] + n_meas} rows)" in capsys.readouterr().out


@pytest.mark.parametrize(("full", "repeat", "ok_rows", "missing"), [
    (False, "supply", 36, 18), (False, "unit", 36, 18), (False, "name", 36, 2),
    (True, "supply", 810, 18), (True, "unit", 810, 18), (True, "name", 810, 45)],
    ids=["tb-supply-collision", "tb-repeated-unit", "tb-repeated-name",
         "tb-full-supply-collision", "tb-full-repeated-unit", "tb-full-repeated-name"])
def test_a_request_naming_one_pair_twice_exits_3(tmp_path, monkeypatch, capsys, full, repeat,
                                                  ok_rows, missing):
    """Issue #2072: the shared gate credited one delta row to every expected pair of
    the same (corner id, measurement), so a request naming a pair twice passed on
    the unmodified request's envelope -- the differential receiver runner exited 0
    with 54 ok rows over 36 delta rows. Each row now matches one pair: a second tt
    unit (at 3.30049 V, the same 3.300V corner id), the repeated unit or the
    repeated measurement name finds its rows taken, and the runner exits 3 on
    either differential receiver request. The extracted grader still reads every
    requested corner off the original envelope."""
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    request = cfg.tb(scratch, full=full)
    original = json.loads(request.read_text())
    submitted = copy.deepcopy(original)
    tt = next(u for u in submitted["corners"]["units"] if pex_equivalence.unit_corner_id(u) == TT)
    if repeat == "supply":
        submitted["corners"]["units"].append({**tt, "supply_v": {"vsup": 3.30049}})
    elif repeat == "unit":
        submitted["corners"]["units"].append(dict(tt))
    else:
        submitted["measurements"].append(dict(submitted["measurements"][0]))
    request.write_text(json.dumps(submitted))
    env = envelope_from_reference(cfg, tb=original)
    assert len(env["delta"]) == ok_rows < len(
        pex_equivalence.expected_pairs(submitted)) == ok_rows + missing
    fake_klt(monkeypatch, env)
    freeze_clock(monkeypatch)
    argv = ["--full"] if full else []
    assert invoke(cfg, [*argv, "--stage-dir", str(tmp_path / "work")], scratch) == 3
    stage = tmp_path / "work" / RID
    assert (stage / request.name).read_bytes() == request.read_bytes()
    equiv = json.loads((stage / "equivalence.json").read_text())
    assert not equiv["equivalent"]
    verdicts = [r["verdict"] for r in equiv["rows"]]
    assert verdicts.count("ok") == ok_rows
    assert sum(v.startswith("missing delta row") for v in verdicts) == missing
    assert len(verdicts) == ok_rows + missing
    assert f"{missing} MISMATCH(ES) ({ok_rows + missing} rows)" in capsys.readouterr().out
    grading = json.loads((stage / "grading.json").read_text())
    assert set(grading["corners"]) == set(requested_corner_ids(original))
    assert grading["corners"][TT]["supply_v"] == (3.30049 if repeat == "supply" else 3.3)


@pytest.mark.parametrize(("results", "expected"), [((2, 3), 2), ((3, 4), 3), ((0, 4), 4)])
@pytest.mark.parametrize("argv", [[], ["--bench", "both"]])
def test_both_driver_benches_run_and_return_the_first_error(monkeypatch, argv, results, expected):
    calls = []
    outcomes = iter(results)

    def run_bench(cfg, args, repo):
        calls.append(cfg.variant)
        return next(outcomes)

    monkeypatch.setattr(pex_runner, "run_bench", run_bench)
    assert DRIVER.main(DRIVER.BENCHES, argv) == expected
    assert calls == ["static", "sq"]


@pytest.mark.parametrize("cfg", DRIVER.BENCHES, ids=lambda cfg: cfg.variant)
def test_driver_stages_negative_extracted_evidence(tmp_path, monkeypatch, cfg):
    # klt returns a nonzero exit and a top-level status of fail (static) / error (sq)
    # for failing extracted rows, as both committed runs recorded. The retained
    # envelope is staged and only the schematic leg decides the exit code.
    status = {"static": "fail", "sq": "error"}[cfg.variant]
    env = envelope_from_reference(cfg)
    env["delta"][0].update(status=status, extracted_value=None)
    env.update(status=status, passed=len(env["delta"]) - 1, failed=int(status == "fail"),
               errored=int(status == "error"))
    fake_klt(monkeypatch, env, returncode=3 if status == "fail" else 4)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    stage = tmp_path / "work" / f"{RID}{cfg.suffix}"
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == 0
    assert json.loads((stage / "pex-envelope.json").read_text()) == env
    equivalence = json.loads((stage / "equivalence.json").read_text())
    assert equivalence["equivalent"]
    assert all(r["verdict"] == "ok" for r in equivalence["rows"])


@pytest.mark.parametrize("cfg", DRIVER.BENCHES, ids=lambda cfg: cfg.variant)
def test_driver_schematic_mismatch_still_exits_3_under_a_failing_envelope(
        tmp_path, monkeypatch, cfg):
    env = envelope_from_reference(cfg)
    mismatch_first_tt_row(env)
    env.update(status="fail", failed=1)
    fake_klt(monkeypatch, env, returncode=3)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    assert invoke(cfg, ["--stage-dir", str(tmp_path / "work")], scratch) == 3


def test_explicit_none_summarize_prints_no_grading_lines(tmp_path, monkeypatch, capsys):
    """`summarize=None` suppresses the report lines, not the grading document."""
    cfg = dataclasses.replace(cfg_of("se-receiver-dp-pex"), summarize=None)
    _, _, stage, rc = run_main(cfg, monkeypatch, tmp_path, envelope_from_reference(cfg))
    assert rc == 0
    assert "extracted-leg grading" not in capsys.readouterr().out
    assert json.loads((stage / "grading.json").read_text())["all_pass"]


@pytest.mark.parametrize("bench", ["se-receiver-dp-pex", "se-receiver-dm-pex"])
def test_receiver_extracted_leg_failure_is_graded_not_exit_changing(
        tmp_path, monkeypatch, capsys, bench):
    """Preserved behavior: an extracted-leg bound violation FAILs its check in
    grading.json while the exit code stays 0 -- only equivalence sets exit 3."""
    cfg = cfg_of(bench)
    env = envelope_from_reference(cfg)
    row, = [r for r in env["delta"] if (r["corner_id"], r["spec_row"]) == (TT, "rxd_low_max_v")]
    row["extracted_value"] = 1.0  # > 0.33 V
    _, _, stage, rc = run_main(cfg, monkeypatch, tmp_path, env)
    assert rc == 0
    assert "extracted-leg grading: FAIL (16 checks)" in capsys.readouterr().out
    grading = json.loads((stage / "grading.json").read_text())
    assert not grading["all_pass"]
    failed = [c for corner in grading["corners"].values() for c in corner["checks"]
              if c["verdict"] == "FAIL"]
    assert [(c["corner_id"], c["check"]) for c in failed] == \
        [(TT, "rxd_low_max_v <= 0.1*VDD")]
    assert list(failed[0]) == ["corner_id", "check", "value", "verdict", "bound"]
    assert failed[0]["bound"] == "<= 0.33 V"


@pytest.mark.parametrize("polarity", ["dp", "dm"])
@pytest.mark.parametrize(
    "name,replace,failed_rows",
    [
        ("rxd_low_max_v", lambda v: False, ["rxd_low_max_v"]),
        ("rxd_low_max_v", lambda v: 0.30000000000000004, ["rxd_low_max_v"]),
        ("rxd_low_max_v", lambda v: 0.3, []),
        ("rxd_high_min_v", lambda v: float("inf"), ["rxd_high_min_v"]),
        ("vth_v", None, ["vth_v", "vth_last_v equals"]),
        ("vth_last_v", lambda v: "invalid", ["vth_last_v strictly", "vth_last_v equals"]),
        ("vth_v", lambda v: 0.8, ["vth_v", "vth_last_v equals"]),
        ("vth_last_v", lambda v: 2.0, ["vth_last_v strictly", "vth_last_v equals"]),
        ("vth_last_v", lambda v: v + 0.00099, []),
        ("vth_last_v", lambda v: v + 0.00101, ["vth_last_v equals"]),
        ("isup_ua", lambda v: 500e-6, []),
        ("isup_ua", lambda v: 501e-6, ["isup_ua"]),
    ],
)
def test_receiver_extracted_and_schematic_checks_agree(polarity, name, replace, failed_rows):
    cfg = cfg_of(f"se-receiver-{polarity}-pex")
    cid = FACTS[cfg.bench]["binding"][0]
    tb, env, corner, delta = mutated_measurement(cfg, cid, name, replace)

    thresholds = json.loads((SIM / f"se-receiver-{polarity}-thresholds/testbench/tb.json").read_text())
    points, problems = results.evaluate({"corners": [corner]}, [results.corner_key(corner)], thresholds)
    grading = pex_runner.grade_corners(cfg, env, tb, thresholds)
    schematic_pass = points[0]["status"] == "ok"
    assert schematic_pass == (not failed_rows), problems
    assert grading["all_pass"] == schematic_pass
    checks = grading["corners"][cid]["checks"]
    failed = [r["check"] for r in checks if r["verdict"] == "FAIL"]
    assert len(failed) == len(failed_rows)
    assert all(label.startswith(prefix) for label, prefix in zip(failed, failed_rows))
    assert len(checks) == 8 and len(grading["corners"][TT]["checks"]) == 8
    assert all(r["verdict"] == "pass" for r in grading["corners"][TT]["checks"])
    raw = delta.get("extracted_value")
    reported = next(r for r in checks if r["check"].startswith(name + " "))["value"]
    assert reported == (None if raw == float("inf") else raw)


@pytest.mark.parametrize("name", ["voff_d1_v", "voff_d0_v"])
@pytest.mark.parametrize(
    "replace,passes",
    [
        (lambda v: False, False),
        (lambda v: 0.8, True),
        (lambda v: 0.8001, False),
        (lambda v: float("-inf"), False),
        (lambda v: float("inf"), False),
        (lambda v: float("nan"), False),
        (lambda v: "invalid", False),
        (None, False),
    ],
    ids=["bool", "edge", "above", "-inf", "inf", "nan", "str", "missing"],
)
def test_pullup_extracted_and_schematic_checks_agree(name, replace, passes):
    """The pull-up's evaluator grades its two disabled-state bounds through the
    shared results.scaled_measurements / rule_problems over the committed bench's
    tb.json, so the extracted leg and the bench's own results.evaluate -- against
    the reference record's frozen tb.json, whose checks carry the same voff
    bounds -- read every perturbation of a voff row alike: a boolean, a
    non-finite float, a non-number or a missing value FAILs the check instead of
    passing it, raising, or leaking a value JSON cannot carry."""
    cfg = cfg_of("dplus-pullup-pex")
    binding = FACTS[cfg.bench]["binding"][0]
    tb, env, corner, delta = mutated_measurement(cfg, binding, name, replace)

    frozen_tb = json.loads((cfg.reference_report.parent / "tb.json").read_text())
    points, problems = results.evaluate({"corners": [corner]}, [results.corner_key(corner)], frozen_tb)
    grading = pex_runner.grade_corners(cfg, env, tb, cfg.load_reference_tb())
    schematic_pass = points[0]["status"] == "ok"
    assert schematic_pass == passes, problems
    assert grading["all_pass"] == schematic_pass
    checks = grading["corners"][binding]["checks"]
    failed = [r["check"] for r in checks if r["verdict"] == "FAIL"]
    assert failed == ([] if passes else [f"{name} <= 0.8 V"])
    assert [r["check"] for r in checks[:2]] == ["voff_d1_v <= 0.8 V", "voff_d0_v <= 0.8 V"]
    assert all(r["bound"] == "<= 0.8 V" for r in checks[:2])
    assert len(checks) == 3 and checks[2]["verdict"] == "pass"
    assert grading["corners"][binding]["trim_problems"] == []
    assert len(grading["corners"][binding]["r_eff_ohm"]) == 16
    assert all(r["verdict"] == "pass" for r in grading["corners"][TT]["checks"])
    raw = delta.get("extracted_value")
    reported = next(r for r in checks if r["check"] == f"{name} <= 0.8 V")["value"]
    assert reported == (None if isinstance(raw, float) and not math.isfinite(raw) else raw)
    json.dumps(grading, allow_nan=False)  # grading.json is strictly JSON


def test_pullup_trim_bound_and_resistances_follow_reference_settings():
    cfg = cfg_of("dplus-pullup-pex")
    bench_tb = cfg.load_reference_tb()
    bench_tb["trim"].update(codes=8, load_ohm=14250)

    env = envelope_from_reference(cfg)
    tb = json.loads(cfg.tb().read_text())
    grading = pex_runner.grade_corners(cfg, env, tb, bench_tb)
    for cid, vpu, raw in pex_equivalence.extracted_corners(env, tb):
        corner = grading["corners"][cid]
        assert corner["checks"][-1]["bound"] == "trim.analyse over the 8 code voltages at the 14.25 kohm load"
        expected = {}
        for code in range(8):
            vdp = raw[f"vdp_c{code:02d}_v"]
            expected[f"c{code:02d}"] = 14250 * (vpu - vdp) / vdp
        assert corner["r_eff_ohm"] == pytest.approx(expected)


def test_pullup_trim_grading_pass_or_fail_never_changes_the_exit_code(
        tmp_path, monkeypatch, capsys):
    """The pull-up's own evaluator on the extracted leg, three ways, none of which
    moves the exit code (only equivalence sets exit 3): the committed schematic leg
    taken as the extracted leg trims into the window at both corners (PASS);
    halving every tt code voltage roughly doubles R_eff, so no code lands in the
    window (FAIL, best code reported); no tt code voltage at all is a FAIL that
    lists the problems instead of a best code."""
    cfg, binding = cfg_of("dplus-pullup-pex"), FACTS["dplus-pullup-pex"]["binding"][0]
    codes = {f"vdp_c{k:02d}_v" for k in range(16)}

    def tt_code_rows(delta):
        return [r for r in delta if r["corner_id"] == TT and r["spec_row"] in codes]

    def with_tt_codes(env, mutate):
        env = copy.deepcopy(env)
        for r in tt_code_rows(env["delta"]):
            r["extracted_value"] = mutate(r["extracted_value"])
        return env

    def trim_check(grading, cid):
        return grading["corners"][cid]["checks"][-1]

    base = envelope_from_reference(cfg)

    # PASS: every code finite-positive, 3 codes in the window at tt and 2 at the
    # binding corner; best codes as the committed bench's evaluator picks them
    _, _, stage, rc = run_main(cfg, monkeypatch, tmp_path / "pass", base)
    out = capsys.readouterr().out
    grading = json.loads((stage / "grading.json").read_text())
    assert rc == 0 and grading["all_pass"]
    for cid, n_in, code, r_ohm in ((TT, 3, 8, 1480.33), (binding, 2, 14, 1467.41)):
        corner = grading["corners"][cid]
        assert corner["trim_problems"] == [] and len(corner["r_eff_ohm"]) == 16
        assert trim_check(grading, cid)["bound"] == "trim.analyse over the 16 code voltages at the 15 kohm load"
        assert trim_check(grading, cid)["verdict"] == "pass"
        assert trim_check(grading, cid)["value"]["n_in_window"] == n_in
        assert trim_check(grading, cid)["value"]["best"]["code"] == code
        assert f"extracted trim at {cid}: PASS (best code {code}: {r_ohm:.2f} ohm)" in out

    # A voltage row's raw value shaped like a trim value fails its own bound only:
    # the summary reads the best code from the trim row
    for i, raw in enumerate(({"best": {"code": 99, "r_ohm": 1.0}}, {"best": "invalid"})):
        env = copy.deepcopy(base)
        next(r for r in env["delta"]
             if (r["corner_id"], r["spec_row"]) == (TT, "voff_d1_v"))["extracted_value"] = raw
        _, _, stage, rc = run_main(cfg, monkeypatch, tmp_path / f"object-voff-{i}", env)
        out = capsys.readouterr().out
        assert rc == 0
        grading = json.loads((stage / "grading.json").read_text())
        checks = grading["corners"][TT]["checks"]
        assert [c["verdict"] for c in checks] == ["FAIL", "pass", "pass"]
        assert checks[0]["value"] == raw
        assert trim_check(grading, TT)["value"]["best"]["code"] == 8
        assert f"extracted trim at {TT}: PASS (best code 8: 1480.33 ohm)" in out

    # FAIL, nothing in the window: R_eff about doubles, every code still valid
    env = with_tt_codes(base, lambda v: v / 2)
    _, _, stage, rc = run_main(cfg, monkeypatch, tmp_path / "fail-window", env)
    out = capsys.readouterr().out
    assert rc == 0  # a grading FAIL never sets the exit code
    grading = json.loads((stage / "grading.json").read_text())
    assert not grading["all_pass"]
    corner = grading["corners"][TT]
    assert trim_check(grading, TT)["verdict"] == "FAIL"
    assert trim_check(grading, TT)["value"]["n_in_window"] == 0
    assert all(r > 1575 for r in corner["r_eff_ohm"].values())
    assert len(corner["trim_problems"]) == 1
    assert corner["trim_problems"][0].startswith("no trim code inside [1425, 1575] ohm")
    assert all(c["verdict"] == "pass" for c in corner["checks"][:2])  # the voff bounds hold
    assert trim_check(grading, binding)["verdict"] == "pass"  # the other corner is untouched
    best = trim_check(grading, TT)["value"]["best"]
    assert f"extracted trim at {TT}: FAIL (best code {best['code']}: {best['r_ohm']:.2f} ohm)" in out
    assert f"extracted trim at {binding}: PASS (best code 14: 1467.41 ohm)" in out

    # FAIL, no valid code: every tt code voltage missing
    env = with_tt_codes(base, lambda _v: None)
    _, _, stage, rc = run_main(cfg, monkeypatch, tmp_path / "fail-missing", env)
    out = capsys.readouterr().out
    assert rc == 0
    grading = json.loads((stage / "grading.json").read_text())
    corner = grading["corners"][TT]
    assert trim_check(grading, TT)["verdict"] == "FAIL"
    assert trim_check(grading, TT)["value"] == {"n_in_window": 0, "best": None}
    assert corner["r_eff_ohm"] == {f"c{k:02d}": None for k in range(16)}
    assert corner["trim_problems"] == \
        [f"code {k}: no finite positive R_eff (V(DP)=None, VPU=3.3)" for k in range(16)]
    assert f"extracted trim at {TT}: FAIL {corner['trim_problems']}" in out


def test_second_write_of_the_same_run_id_is_refused(tmp_path, monkeypatch, capsys):
    """The writer raises on a duplicate snapshot and the entry point reports it after PEX."""
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    composed = composed_snapshot(cfg, scratch)
    bench_dir = cfg.bench_dir(scratch)
    snap = pex_runner.write_snapshot(bench_dir, RID, composed)
    assert snap == bench_dir / "netlist-snapshots" / f"{RID}.spice"
    assert snap.read_bytes() == composed
    with pytest.raises(FileExistsError, match="append-only"):
        pex_runner.write_snapshot(bench_dir, RID, b"replacement")
    assert snap.read_bytes() == composed

    prior_snapshot = b"* snapshot from the previous run\n"
    snap.write_bytes(prior_snapshot)
    calls = fake_klt(monkeypatch, envelope_from_reference(cfg))
    freeze_clock(monkeypatch)
    rc = invoke(cfg, ["--stage-dir", str(tmp_path / "work")], repo=scratch)
    assert any(cmd[:2] == ["klt", "pex"] and "--dry-run" not in cmd for cmd in calls)
    assert rc == 4
    assert str(snap) in capsys.readouterr().err
    assert snap.read_bytes() == prior_snapshot


@pytest.mark.parametrize("bench", ["diff-receiver-pex", "se-receiver-dp-pex", "se-receiver-dm-pex"])
def test_full_receiver_request_covers_the_reference(tmp_path, monkeypatch, bench):
    cfg = cfg_of(bench)
    request = cfg.tb(full=True)
    tb = json.loads(request.read_text())
    reference = reference_of(cfg)
    reference_ids = [c["corner_id"] for c in reference["corners"]]
    pairs = pex_equivalence.expected_pairs(tb)
    assert set(pairs) == {(cid, name) for cid in reference_ids
                          for name in (m["name"] for m in tb["measurements"])}
    assert len(tb["corners"]["units"]) == len(reference_ids)
    assert tb["options"]["timeout_s"] == 900
    assert tb["batch"] == {"job_timeout_s": 3600}
    env = envelope_from_reference(cfg, corners=reference_ids, tb=tb)
    calls = fake_klt(monkeypatch, env)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    assert invoke(cfg, ["--full", "--stage-dir", str(tmp_path / "work")], repo=scratch) == 0
    assert calls[-1][3] == str(cfg.tb(scratch, full=True))
    stage = tmp_path / "work" / RID
    assert (stage / "tb-full.json").read_bytes() == request.read_bytes()
    grading = json.loads((stage / "grading.json").read_text())
    assert grading["all_pass"] and set(grading["corners"]) == set(reference_ids)


@pytest.mark.parametrize("bench", ["dplus-pullup-pex", "diff-driver-pex-static", "diff-driver-pex-sq"])
def test_full_unavailable_without_request(tmp_path, capsys, bench):
    cfg = cfg_of(bench)
    with pytest.raises(SystemExit) as help_exit:
        invoke(cfg, ["--help"], repo=scratch_repo(tmp_path, cfg))
    assert help_exit.value.code == 0
    assert "--full" not in capsys.readouterr().out
    with pytest.raises(SystemExit) as invalid:
        invoke(cfg, ["--full"], repo=tmp_path / "repo")
    assert invalid.value.code == 2
    assert "unrecognized arguments: --full" in capsys.readouterr().err


@pytest.mark.parametrize(("edit", "minimum"), [(None, 2.97), ("during", 2.97), ("before", 2.64)],
                         ids=["no-edit", "edit-during-the-job", "edit-before-launch"])
def test_full_differential_output_is_graded_against_the_rules_read_at_launch(
        tmp_path, monkeypatch, edit, minimum):
    """Issue #2097: the request carries no supply-relative limit, so the extracted
    RXD levels are graded against the schematic bench's live rules alone. A 2.80 V
    high at the 3.3 V tt corner fails the 0.9*VDD rule (2.97 V) and would pass at
    0.8*VDD (2.64 V). The runner reads the rules once, before it submits: relaxing
    them while the job runs leaves this run's limit and its one failing check
    (809/810) in place, where the grader that read them after KLT returned scored
    810/810 on an unchanged request, envelope and equivalence.json. Relaxing them
    before launch is the run's own limit. The exit code follows equivalence alone."""
    base = cfg_of("diff-receiver-pex")
    cfg, rules = reference_copy(tmp_path, monkeypatch, base)
    tb = json.loads(base.tb(full=True).read_text())
    corners = [c["corner_id"] for c in reference_of(base)["corners"]]
    name = "rxd_pos_min_cm0p80_v"
    assert "limits" not in next(m for m in tb["measurements"] if m["name"] == name)
    relaxed = json.loads(rules.read_text())
    assert relaxed["checks"][name] == {"min": 0.9, "per_supply": True}
    relaxed["checks"][name]["min"] = 0.8
    env = envelope_from_reference(base, corners=corners, tb=tb)
    row, = [r for r in env["delta"] if (r["corner_id"], r["spec_row"]) == (TT, name)]
    row["extracted_value"] = 2.80
    if edit == "before":
        rules.write_text(json.dumps(relaxed))
    reads = track_opens(monkeypatch, [rules], reads_only=True)

    def job_running(_request):
        assert reads == [rules], "the rules are read before the submission"
        if edit == "during":
            rules.write_text(json.dumps(relaxed))

    fake_klt(monkeypatch, env, on_submit=job_running)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    assert invoke(cfg, ["--full", "--stage-dir", str(tmp_path / "work")], repo=scratch) == 0
    assert reads == [rules]
    stage = tmp_path / "work" / RID
    equiv = json.loads((stage / "equivalence.json").read_text())
    assert equiv["equivalent"] and len(equiv["rows"]) == 810
    grading = json.loads((stage / "grading.json").read_text())
    checks = [r for c in grading["corners"].values() for r in c["checks"]]
    assert len(checks) == 810
    graded, = [r for r in checks if (r["corner_id"], r["check"]) == (TT, name)]
    assert list(graded) == ["corner_id", "check", "value", "bound", "verdict"]
    assert graded["value"] == 2.80 and graded["bound"]["min"] == pytest.approx(minimum)
    failed = [r for r in checks if r["verdict"] == "FAIL"]
    assert failed == ([graded] if minimum > 2.80 else [])
    assert grading["all_pass"] == (not failed)


@pytest.mark.parametrize("damage", ["missing", "invalid-json"])
def test_unreadable_grading_rules_refuse_a_graded_run_before_submission(
        tmp_path, monkeypatch, capsys, damage):
    """The rules are read with the run's inputs, so a run that could not be graded
    exits 2 with the file named and nothing submitted, instead of failing after KLT
    returned. The dry run reads no rules and is still accepted."""
    cfg, rules = reference_copy(tmp_path, monkeypatch, cfg_of("diff-receiver-pex"))
    if damage == "missing":
        rules.unlink()
    else:
        rules.write_text("{")
    calls = fake_klt(monkeypatch, None)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    argv = ["--stage-dir", str(tmp_path / "work")]
    assert invoke(cfg, ["--dry-run", *argv], repo=scratch) == 0
    assert invoke(cfg, argv, repo=scratch) == 2
    assert ["--dry-run" in cmd for cmd in calls] == [True]
    assert str(rules) in capsys.readouterr().err
    assert not (tmp_path / "work" / RID / "command.txt").exists()
    assert not (cfg.bench_dir(scratch) / "netlist-snapshots").exists()


@pytest.mark.parametrize("damage", ["missing", "invalid-json", "array"])
@pytest.mark.parametrize("bench", list(FACTS))
def test_unreadable_reference_report_refuses_the_run_before_submission(
        tmp_path, monkeypatch, capsys, bench, damage):
    """Issue #2116: the committed record the schematic leg is compared with is read
    with the run's inputs, as the grading rules are, and the gate takes that
    document. A record that is missing, invalid JSON or not an object exits 2 with
    the file named and nothing submitted, under every entry point -- the driver
    benches included, which read no rules. The dry run reads no record and is
    still accepted."""
    cfg, _ = reference_copy(tmp_path, monkeypatch, cfg_of(bench))
    if damage == "missing":
        cfg.reference_report.unlink()
    else:
        cfg.reference_report.write_text({"invalid-json": "{", "array": "[]"}[damage])
    calls = fake_klt(monkeypatch, None)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    argv = ["--stage-dir", str(tmp_path / "work")]
    assert invoke(cfg, ["--dry-run", *argv], repo=scratch) == 0
    assert invoke(cfg, argv, repo=scratch) == 2
    assert ["--dry-run" in cmd for cmd in calls] == [True]
    assert str(cfg.reference_report) in capsys.readouterr().err
    assert not (tmp_path / "work" / (RID + cfg.suffix) / "command.txt").exists()
    assert not (cfg.bench_dir(scratch) / "netlist-snapshots").exists()


@pytest.mark.parametrize(("edit", "expected"), [(None, 3), ("during", 3), ("before", 0)],
                         ids=["unchanged", "raised-during-the-job", "raised-before-launch"])
def test_driver_schematic_comparison_holds_the_record_read_at_launch(
        tmp_path, monkeypatch, capsys, edit, expected):
    """Issue #2116: the record is read once, before the submission. Against a
    private copy of the static record, the envelope carries the first tt schematic
    value (tt_dp_d00_e00_v, 1.65 V in the record) raised by 0.1%, far over the
    1e-6 gate. With the record unchanged, or raised to the same value while the
    job runs, the run is compared against the record as it stood at launch and
    exits 3 -- where the gate that read the record after KLT returned scored the
    mid-run edit equivalent. Raised before launch, it is the record the run was
    launched with: exit 0."""
    base = cfg_of("diff-driver-pex-static")
    cfg, _ = reference_copy(tmp_path, monkeypatch, base)
    env = envelope_from_reference(base)
    name = mismatch_first_tt_row(env)
    row = next(r for r in env["delta"] if (r["corner_id"], r["spec_row"]) == (TT, name))
    assert (name, row["schematic_value"]) == ("tt_dp_d00_e00_v", pytest.approx(1.65 * 1.001))
    record = json.loads(cfg.reference_report.read_text())
    sample = next(m for c in record["corners"] if c["corner_id"] == TT
                  for m in c["measurements"] if m["name"] == name)
    assert sample["value"] == 1.65
    sample["value"] = row["schematic_value"]
    if edit == "before":
        cfg.reference_report.write_text(json.dumps(record))

    def job_running(_request):
        assert reads == [cfg.reference_report], "the record is read before the submission"
        if edit == "during":
            cfg.reference_report.write_text(json.dumps(record))

    reads = track_opens(monkeypatch, [cfg.reference_report], reads_only=True)
    fake_klt(monkeypatch, env, on_submit=job_running)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    assert invoke(cfg, ["--stage-dir", str(tmp_path / "work")], repo=scratch) == expected
    assert reads == [cfg.reference_report]
    # whichever edit was made is on disk after the run; only its timing escapes it
    assert (json.loads(cfg.reference_report.read_text()) == record) == (edit is not None)
    stage = tmp_path / "work" / (RID + cfg.suffix)
    equiv = json.loads((stage / "equivalence.json").read_text())
    assert equiv["equivalent"] == (expected == 0)
    bad = [(r["corner_id"], r["measurement"]) for r in equiv["rows"] if r["verdict"] != "ok"]
    assert len(equiv["rows"]) == 171 and bad == ([(TT, name)] if expected else [])
    assert (cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}{cfg.suffix}.spice").is_file()
    verdict = "OK" if expected == 0 else "1 MISMATCH(ES)"
    assert f"equivalence vs {cfg.reference_report.relative_to(pex_runner.REPO)}: " \
           f"{verdict} (171 rows)" in capsys.readouterr().out


def test_model_mismatch_retains_nominal_measurements_for_diagnostic_grading(
        tmp_path, monkeypatch, capsys):
    cfg = cfg_of("diff-receiver-pex")
    scratch = scratch_repo(tmp_path, cfg)
    request = cfg.tb(scratch, full=True)
    tb = json.loads(request.read_text())
    tb["corners"]["units"] = [unit for unit in tb["corners"]["units"]
                              if pex_equivalence.unit_corner_id(unit) == TT]
    request.write_text(json.dumps(tb))

    warning = "model comparability is not established: `model_mismatch` (kind: model_set)"
    env = envelope_from_reference(cfg, corners=[TT], tb=tb)
    env.update(status="not_checked", warnings=[warning], model_mismatch={
        "kind": "model_set",
        "reference_only": ["sky130_fd_pr__res_xhigh_po_1p41"],
        "extracted_only": ["sky130_fd_pr__res_xhigh_po"],
    })
    fake_klt(monkeypatch, env, returncode=4)
    freeze_clock(monkeypatch)
    stage = tmp_path / "work" / RID
    assert invoke(cfg, ["--full", "--stage-dir", str(stage.parent)], repo=scratch) == 2
    assert warning in capsys.readouterr().err
    assert json.loads((stage / "pex-envelope.json").read_text()) == env
    equiv = json.loads((stage / "equivalence.json").read_text())
    assert not equiv["equivalent"]
    assert equiv["rows"][0]["verdict"] == "envelope status 'not_checked' != 'pass'"
    assert len(equiv["rows"]) == 19
    assert all(row["verdict"] == "ok" for row in equiv["rows"][1:])
    grading = json.loads((stage / "grading.json").read_text())
    assert grading["diagnostic_only"] and grading["all_pass"]
    assert list(grading["corners"]) == [TT]
    assert len(grading["corners"][TT]["checks"]) == 18
    assert (cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}.spice").is_file()


def test_unmeasured_envelope_exits_without_grades(tmp_path, monkeypatch):
    cfg = cfg_of("diff-receiver-pex")
    env = {"status": "not_checked", "passed": 0, "delta": []}
    fake_klt(monkeypatch, env, returncode=4)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    stage = tmp_path / "work" / RID
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], repo=scratch) == 2
    assert json.loads((stage / "pex-envelope.json").read_text()) == env
    assert not (stage / "grading.json").exists()
    assert not (cfg.bench_dir(scratch) / "netlist-snapshots").exists()


@pytest.mark.parametrize("bench", list(FACTS))
def test_dry_run_is_a_pre_flight_without_extraction(tmp_path, monkeypatch, capsys, bench):
    cfg = cfg_of(bench)
    loads = track_calls(monkeypatch, pex_runner.Bench, "load_reference_tb")
    calls = fake_klt(monkeypatch, None)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    rc = invoke(cfg, ["--dry-run", "--stage-dir", str(tmp_path / "work")], repo=scratch)
    assert rc == 0 and not loads
    cmd = calls[-1]
    assert "--dry-run" in cmd and "-o" not in cmd and "--envelope-out" not in cmd
    assert ("--resistance-graph" in cmd) == cfg.resistance_graph
    assert ("--resistance-network" in cmd) == cfg.resistance_network
    assert str(cfg.gds(scratch)) in cmd and cmd[cmd.index("--top") + 1] == cfg.leaf
    assert (tmp_path / "work" / f"dry-run{cfg.suffix}" / "dry-run-stdout.json").is_file()
    assert "dry-run: status=accepted" in capsys.readouterr().out
    assert not (cfg.bench_dir(scratch) / "netlist-snapshots").exists()


def assert_refused_without_comparison(cfg, scratch, stage, refusal, error_json):
    """What a refused submission leaves: the command, KLT's (empty) stdout and its
    stderr, its error object where it wrote one -- and nothing the runner derives
    from a measured run, in the stage dir or in the tracked tree."""
    assert (stage / "command.txt").is_file()
    assert (stage / "pex-stdout.json").read_text() == ""
    assert (stage / "pex-stderr.txt").read_text() == refusal
    if error_json:
        assert (stage / "pex-envelope.json").read_text() == refusal
    else:
        assert not (stage / "pex-envelope.json").exists()
    assert not (stage / "equivalence.json").exists() and not (stage / "grading.json").exists()
    assert not (cfg.bench_dir(scratch) / "netlist-snapshots").exists()


@pytest.mark.parametrize("error_json", [False, True], ids=["no-envelope", "error-json"])
@pytest.mark.parametrize("bench", list(FACTS))
def test_klt_pex_failure_keeps_its_evidence_and_exits_2(tmp_path, monkeypatch, capsys, bench,
                                                        error_json):
    """A refused klt pex call keeps its command, stdout and stderr under the stage dir
    as committed evidence and exits 2, with nothing compared and no snapshot frozen.
    KLT refuses in two forms: a non-zero exit with no envelope, and -- when it refuses
    before simulating, as for a missing layout -- a non-zero exit with its error
    object written to the envelope path. The second is a refusal under every entry
    point, the driver's two included: `check_nonzero_envelope` retains a measured
    failing envelope, and an error object carries no delta to measure (issue #2090).
    The evidence lint has nothing to object to afterwards."""
    cfg = cfg_of(bench)
    refusal = KLT_ERROR if error_json else "boom"
    fake_klt(monkeypatch, None, returncode=1, refusal=refusal, refusal_in_envelope=error_json)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    assert invoke(cfg, ["--dry-run", "--stage-dir", str(tmp_path / "work")], repo=scratch) == 0
    capsys.readouterr()
    rc = invoke(cfg, ["--stage-dir", str(tmp_path / "work")], repo=scratch)
    stage = tmp_path / "work" / (RID + cfg.suffix)
    assert rc == 2
    assert_refused_without_comparison(cfg, scratch, stage, refusal, error_json)
    report = capsys.readouterr()
    assert "klt pex failed (exit 1" in report.err
    assert "MISMATCH" not in report.out and "equivalence" not in report.out
    shutil.copy(SIM / "corners.json", scratch / "sim" / "corners.json")
    assert evidence_lint.lint_all(scratch / "sim") == []


def test_both_driver_benches_refused_before_simulation_exit_2_with_nothing_compared(
        tmp_path, monkeypatch, capsys):
    """The run issue #2090 reproduced: the driver layout is missing, so KLT refuses
    both benches before simulating and leaves its error object at each envelope path.
    The combined run finishes both, keeps both sets of diagnostics and exits 2. It
    used to go on to the schematic comparison, count every requested pair as missing
    (171 static + 204 signal-quality mismatches, exit 3) and freeze two snapshots
    that no record cited."""
    fake_klt(monkeypatch, None, returncode=1, refusal=KLT_ERROR, refusal_in_envelope=True)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, DRIVER.BENCHES[0])
    assert DRIVER.main(DRIVER.BENCHES, ["--stage-dir", str(tmp_path / "work")], repo=scratch) == 2
    for cfg in DRIVER.BENCHES:
        stage = tmp_path / "work" / (RID + cfg.suffix)
        assert_refused_without_comparison(cfg, scratch, stage, KLT_ERROR, True)
    report = capsys.readouterr()
    assert report.err.count("klt pex failed (exit 1") == 2
    assert "MISMATCH" not in report.out and "committed=" not in report.err
    shutil.copy(SIM / "corners.json", scratch / "sim" / "corners.json")
    assert evidence_lint.lint_all(scratch / "sim") == []


def test_missing_static_report_cannot_stop_the_signal_quality_bench(tmp_path, monkeypatch, capsys):
    """The run issue #2116 reproduced through the real bench loop, where
    `test_both_driver_benches_run_and_return_the_first_error` stubs `run_bench`:
    KLT is mocked and the committed static record
    is absent. The static bench reached its submission and then raised
    FileNotFoundError reading that record inside the equivalence call -- an
    exception, which the loop's first-error policy has no return code for -- so
    the run ended there and the signal-quality bench never started. The record is
    read before the submission now: the static bench exits 2 with nothing
    submitted, the loop goes on to the signal-quality bench, all 204 comparisons
    pass, and the combined command returns 2."""
    static, _ = reference_copy(tmp_path, monkeypatch, DRIVER.BENCHES[0])
    sq, _ = reference_copy(tmp_path, monkeypatch, DRIVER.BENCHES[1])
    static.reference_report.unlink()
    calls = fake_klt(monkeypatch, envelope_from_reference(sq))
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, DRIVER.BENCHES[0])
    work = tmp_path / "work"
    assert DRIVER.main((static, sq), ["--stage-dir", str(work)], repo=scratch) == 2
    # only the signal-quality request reached KLT
    assert [cmd[3] for cmd in calls] == [str(sq.tb(scratch))]
    report = capsys.readouterr()
    assert str(static.reference_report) in report.err
    record = sq.reference_report.relative_to(pex_runner.REPO)
    assert f"equivalence vs {record}: OK (204 rows)" in report.out
    # the static bench submitted nothing and froze nothing
    refused = work / (RID + static.suffix)
    assert not (refused / "command.txt").exists() and not (refused / "pex-envelope.json").exists()
    assert not (refused / "equivalence.json").exists()
    snapshots = sq.bench_dir(scratch) / "netlist-snapshots"
    assert [s.name for s in snapshots.iterdir()] == [f"{RID}{sq.suffix}.spice"]
    # the signal-quality bench ran to completion
    stage = work / (RID + sq.suffix)
    equiv = json.loads((stage / "equivalence.json").read_text())
    assert equiv["equivalent"] and len(equiv["rows"]) == 204
    assert all(r["verdict"] == "ok" for r in equiv["rows"])


@pytest.mark.parametrize("cfg", DRIVER.BENCHES, ids=lambda cfg: cfg.variant)
@pytest.mark.parametrize(("envelope", "expected"), [
    ({"status": "error", "delta": []}, 3),
    ({"status": "error"}, 2),
    ({"status": "error", "delta": None}, 2),
    ({"status": "error", "delta": {}}, 2),
    ({"status": "error", "delta": "none"}, 2),
], ids=["empty-list", "absent", "null", "object", "string"])
def test_driver_exception_needs_a_delta_list(tmp_path, monkeypatch, cfg, envelope, expected):
    """The driver's non-zero exit is a measured run only when the envelope carries a
    delta list, whatever its status says. An empty list still reaches the gate,
    which reports every requested pair missing (exit 3, snapshot frozen); any other
    shape is a refusal that stops before the comparison."""
    fake_klt(monkeypatch, envelope, returncode=4)
    freeze_clock(monkeypatch)
    scratch = scratch_repo(tmp_path, cfg)
    stage = tmp_path / "work" / (RID + cfg.suffix)
    assert invoke(cfg, ["--stage-dir", str(stage.parent)], scratch) == expected
    assert json.loads((stage / "pex-envelope.json").read_text()) == envelope
    snapshot = cfg.bench_dir(scratch) / "netlist-snapshots" / f"{RID}{cfg.suffix}.spice"
    if expected == 2:
        assert not (stage / "equivalence.json").exists() and not snapshot.exists()
        return
    rows = json.loads((stage / "equivalence.json").read_text())["rows"]
    assert len(rows) == FACTS[cfg.bench + cfg.suffix]["rows"] and snapshot.is_file()
    assert {r["verdict"] for r in rows} == {
        "missing delta row (requested pair absent from the envelope)"}


@pytest.mark.parametrize("variant", ["static", "sq"])
def test_single_driver_bench_selection_runs_only_that_bench(monkeypatch, variant):
    calls = []
    monkeypatch.setattr(pex_runner, "run_bench",
                        lambda cfg, args, repo: calls.append(cfg.variant) or 0)
    assert DRIVER.main(DRIVER.BENCHES, ["--bench", variant]) == 0
    assert calls == [variant]


@pytest.mark.parametrize("bench", list(CHECKS))
def test_graded_benches_share_one_reference_and_corner_traversal(monkeypatch, bench):
    """Each evaluator grades the probed corner inputs against the one reference the
    caller passes, and the report assembly reads no rules of its own."""
    cfg = cfg_of(bench)
    env = envelope_from_reference(cfg)
    tb = json.loads(cfg.tb().read_text())
    binding = FACTS[bench]["binding"][0]
    real = pex_equivalence.extracted_corners
    reference_tb = cfg.load_reference_tb()
    calls, references = [], []

    def probe(envelope, request):
        calls.append((envelope, request))
        for cid, supply, raw in real(envelope, request):
            if cid == TT:
                yield cid, supply, dict.fromkeys(raw)  # nothing measured: every check FAILs
            else:
                yield cid, 2 * supply, raw

    def evaluate(cid, supply, raw, reference):
        references.append(reference)
        return cfg.grade_corner(cid, supply, raw, reference)

    monkeypatch.setattr(pex_equivalence, "extracted_corners", probe)
    lookups = track_calls(monkeypatch, pex_runner.Bench, "load_reference_tb")
    probed = dataclasses.replace(cfg, grade_corner=evaluate)
    grading = pex_runner.grade_corners(probed, env, tb, reference_tb)
    assert not lookups
    assert calls == [(env, tb)]
    assert len(references) == 2 and all(r is reference_tb for r in references)
    assert list(grading["corners"]) == [TT, binding]
    assert [c["supply_v"] for c in grading["corners"].values()] == [3.3, 6.0]
    tt_checks = grading["corners"][TT]["checks"]
    assert len(tt_checks) == CHECKS[bench] // 2 and all(r["verdict"] == "FAIL" for r in tt_checks)
    assert not grading["all_pass"]


def test_shared_report_helper_keeps_an_earlier_failure_under_a_repeated_corner_id(monkeypatch):
    """Issue #1067: the report helper reduces the verdict over every visited
    corner, not over the displayed entries. When the traversal yields a corner id
    twice, the later visit's entry is the one displayed, but a failing earlier
    visit still fails the grading."""
    env, tb, reference = object(), object(), object()  # only the stubs read these
    calls = []

    def traversal(envelope, request):
        calls.append((envelope, request))
        yield "first", 3.0, {"verdict": "FAIL"}
        yield "other", 3.3, {"verdict": "pass"}
        yield "first", 3.6, {"verdict": "pass"}

    def corner(cid, supply, raw, reference_tb):
        assert reference_tb is reference
        return {"checks": [{"corner_id": cid, "verdict": raw["verdict"]}]}

    monkeypatch.setattr(pex_equivalence, "extracted_corners", traversal)
    cfg = dataclasses.replace(cfg_of("diff-receiver-pex"), grade_corner=corner)
    grading = pex_runner.grade_corners(cfg, env, tb, reference)
    assert calls == [(env, tb)]
    assert list(grading["corners"]) == ["first", "other"]
    assert grading["corners"]["first"] == {
        "supply_v": 3.6, "checks": [{"corner_id": "first", "verdict": "pass"}]}
    assert not grading["all_pass"]
