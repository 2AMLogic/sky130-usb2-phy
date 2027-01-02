"""Mismatch Monte Carlo evidence goes to the artifact store: fail-closed run, manifest record, lint.

`klt artifact put`, the broker and every other klt verb are stubbed; nothing here reaches a store.
"""

import datetime
import hashlib
import json
import re
import shutil
import sys
from collections import Counter
from functools import partial
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from conftest import fake_put_files, publish_during_upload, track_opens
from harness import (evidence_store as es, matrix as mx, mismatch as mm,
                     mismatch_lint as ml, runner)
from harness.integrity import sha256_bytes as sha
from test_mismatch import (BOTH_LEGS, DIFF_CAMPAIGN, EXPERIMENTS, PINNED_LIBRARY, PINS, install_pinned_pdk,
                           leg_counts, miscount, synth_spec, ycontrol, ymeas)

REPO = Path(__file__).resolve().parents[2]
REAL_PREFLIGHT = es.preflight
REAL_CHECK_ENV = runner.check_env_with_sections
SIM = Path(__file__).resolve().parents[1]
ENV = {"open_pdks_commit": PINS["open_pdks_commit"], "lib_sha256": PINS["lib_sha256"], "lib": mx.NGSPICE_LIB,
       "path": "/pdk/sky130A"}
# the identity `runner.verified_pdk` makes of ENV: what a run holds its reports to and records
PDK = {"name": mx.PDK_NAME, "open_pdks_commit": PINS["open_pdks_commit"], "lib_sha256": PINS["lib_sha256"],
       "lib": mx.NGSPICE_LIB}


@pytest.fixture
def tree(tmp_path, monkeypatch):
    sim = tmp_path / "sim"
    exp = sim / "x-mismatch"
    (exp / "testbench").mkdir(parents=True)
    (exp / "testbench/mc.json").write_text(json.dumps(synth_spec()))
    (exp / "testbench/t.spice").write_text("* deck\nXR2 a b L=14 mult=1\n")
    shutil.copy(SIM / "corners.json", sim / "corners.json")
    monkeypatch.setattr(mx, "SIM_DIR", sim)
    monkeypatch.setattr(runner, "WORK_DIR", sim / ".work")
    monkeypatch.setattr(runner, "check_env_with_sections", lambda m: (dict(ENV), ["tt_mm"]))
    monkeypatch.setattr(runner, "_git", lambda *a: "abc1234")
    return exp


def written(exp):
    sim = exp.parent
    return sorted(str(p.relative_to(sim.parent)) for d in (sim, sim.parent / "manifests") if d.exists()
                  for p in d.rglob("*") if p.is_file() and ".work" not in p.parts)


@pytest.mark.parametrize("why", ["broker unset", "put verb missing", "broker unreachable"])
def test_unusable_store_fails_before_anything_is_submitted(tree, monkeypatch, why):
    def down():
        raise es.StoreUnavailable(why)

    monkeypatch.setattr(es, "preflight", down)
    monkeypatch.setattr(mm, "_run", lambda *a, **k: pytest.fail("a klt command ran before the store check"))
    before = written(tree)
    with pytest.raises(es.StoreUnavailable):
        mm.run("x-mismatch", "klt", None, 4, True)
    assert written(tree) == before and not (runner.WORK_DIR / "x-mismatch").exists()


def test_no_write_does_not_need_the_store(tree, monkeypatch):
    monkeypatch.setattr(es, "preflight", lambda: pytest.fail("--no-write must not touch the store"))
    monkeypatch.setattr(mm, "_run", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("submitted")))
    with pytest.raises(RuntimeError, match="submitted"):
        mm.run("x-mismatch", "klt", None, 4, False)


def test_batch_submits_staged_names_and_matches_envelope_basenames(tree, monkeypatch, capsys):
    monkeypatch.setattr(mm, "REQUEST_SUFFIX", ".batch.json")
    names = ["r-tt-nominal.batch.json", "r-tt-control.batch.json"]

    def batch(cmd, cwd, env):
        assert cmd[3:cmd.index("--max-in-flight")] == names
        assert all((cwd / name).is_file() for name in names)
        # KLT can qualify request paths and return campaigns out of submission order.
        entries = [{"request": str(cwd / name), "error": name} for name in reversed(names)]
        return CompletedProcess(cmd, 1, json.dumps({"requests": entries}), "")

    monkeypatch.setattr(mm, "_run", batch)
    assert mm.run("x-mismatch", "klt", None, 4, False) == 2
    output = capsys.readouterr().out
    for name in names:
        assert f'{name.removesuffix(".batch.json")}: campaign did not complete: "{name}"' in output


def test_real_preflight_broker_unset_blocks_a_recorded_run(tree, monkeypatch):
    monkeypatch.setattr(es, "preflight", REAL_PREFLIGHT)  # undo the conftest stub
    monkeypatch.delenv(es.BROKER_ENV, raising=False)
    with pytest.raises(es.StoreUnavailable, match="not set"):
        mm.run("x-mismatch", "klt", None, 4, True)


def test_run_mismatch_exits_4_when_store_unavailable(monkeypatch, capsys):
    sys.path.insert(0, str(REPO / "sim"))
    import run_mismatch

    def boom(*a, **k):
        raise es.StoreUnavailable("no broker")

    monkeypatch.setattr(mm, "run", boom)
    assert run_mismatch.main(["diff-receiver-mismatch"]) == 4
    assert "nothing was recorded" in capsys.readouterr().err


# ---- grading + recording with every klt verb stubbed -----------------------------------------

ENVELOPES = {"klt-batch-set.json": b"{}", "klt-stderr.txt": b""}  # what a run hands the recorder beside `graded`'s campaigns


def graded(tree, monkeypatch, spec, corners, rid):
    work = runner.WORK_DIR / "x-mismatch" / rid
    work.mkdir(parents=True, exist_ok=True)
    (work / "klt-batch-set.json").write_bytes(ENVELOPES["klt-batch-set.json"])
    campaigns = []
    for c in corners:
        for kind in ("nominal", "control"):
            stem = mm.campaign_stem("r", c, kind)
            inputs = {f"{stem}.request.json": b"{}", f"{stem}.spice": f"* {kind}\n".encode()}
            for name, data in inputs.items():
                (work / name).write_bytes(data)
            report = f"{stem}.report.json"
            (work / report).write_text("{}")
            campaigns.append({"receiver": "r", "corner": c, "kind": kind, "stem": stem, "job_ids": ["j"],
                              "report": report, "report_bytes": b"{}", "exec_pdk": {}, "inputs": inputs})
    yld = {"status": "pass", "measurements": [ymeas("vth"), ymeas("lvl", negative_control=None)]}

    def fake_run(cmd, cwd, env=None):
        out = json.dumps(yld) if cmd[1] == "yield" else "{}"
        return type("P", (), {"returncode": 0, "stdout": out, "stderr": ""})()

    monkeypatch.setattr(mm, "_run", fake_run)
    monkeypatch.setattr(runner, "tool_version", lambda c: "klt test")
    return spec, rid, work, campaigns


def frozen(exp):
    """The bytes of the spec a fixture wrote: what a run loaded from `testbench/mc.json`."""
    return (exp / "testbench/mc.json").read_bytes()


def record(tree, monkeypatch):
    spec, rid, work, campaigns = graded(tree, monkeypatch, synth_spec(), ["tt"], "20261023-120000-abc1234")
    status = mm._grade_and_record(spec, frozen(tree), tree, work, rid, __import__("datetime").datetime.now(), "klt",
                                  PDK, campaigns, [], True, "", covered=spec["corners"], envelopes=ENVELOPES)
    return status, rid


def test_recorded_campaign_commits_manifest_and_record_but_no_raw_bytes(tree, monkeypatch):
    status, rid = record(tree, monkeypatch)
    assert status == 0
    assert not (tree / "campaigns").exists()
    man = json.loads(es.manifest_path("x-mismatch", rid).read_text())
    assert man["entries"] and all(e["uri"].startswith("artifact:") for e in man["entries"])
    assert f"x-mismatch/{rid}/evidence.json" in {e["name"] for e in man["entries"]}
    text = (tree / "records" / f"{rid}.md").read_text()
    assert "## Stored evidence" in text and "manifest sha256" in text and "/campaigns/" not in text
    assert sorted(written(tree)) == [f"manifests/artifacts/x-mismatch-{rid}.manifest.json",
                                     "sim/corners.json",
                                     f"sim/x-mismatch/records/{rid}.md",
                                     "sim/x-mismatch/testbench/mc.json", "sim/x-mismatch/testbench/t.spice"]
    assert ml.lint_experiment(tree) == []


def test_put_failing_after_the_grid_commits_nothing_and_keeps_staged_bytes(tree, monkeypatch):
    def refused(paths, prefix, root, manifest):
        raise es.StoreUnavailable("klt artifact put failed (exit 1)")

    monkeypatch.setattr(es, "put_files", refused)
    before = written(tree)
    with pytest.raises(es.StoreUnavailable):
        record(tree, monkeypatch)
    assert written(tree) == before
    assert list((runner.WORK_DIR / ".stage/x-mismatch").glob("*/evidence.json"))  # kept for a retry


def test_a_manifest_entry_the_campaign_did_not_upload_commits_nothing_and_keeps_staged_bytes(tree, monkeypatch):
    """klt's manifest has a two-byte entry under the name of the campaign's empty `klt-stderr.txt`,
    which is listed, never uploaded: the record would give that file two rows."""
    monkeypatch.setattr(es, "put_files", partial(fake_put_files, extra=[("klt-stderr.txt", b"xx")]))
    before = written(tree)
    with pytest.raises(es.StoreUnavailable, match=r"/klt-stderr\.txt', which this run did not upload"):
        record(tree, monkeypatch)
    assert written(tree) == before
    stage = next((runner.WORK_DIR / ".stage/x-mismatch").glob("*/evidence.json")).parent  # kept for a retry
    assert (stage / "klt-stderr.txt").read_bytes() == b""


def test_lint_flags_altered_manifest_and_committed_campaign_dir(tree, monkeypatch):
    _, rid = record(tree, monkeypatch)
    mp = es.manifest_path("x-mismatch", rid)
    (tree / "campaigns" / rid).mkdir(parents=True)
    assert any("campaigns/" in p and "stored evidence" in p for p in ml.lint_experiment(tree))
    (tree / "campaigns" / rid).rmdir()
    mp.write_text(mp.read_text() + "\n")
    assert any("sha256 does not match" in p for p in ml.lint_experiment(tree))
    mp.unlink()
    assert any("is missing" in p for p in ml.lint_experiment(tree))


def test_rerun_of_a_stored_record_is_refused(tree, monkeypatch):
    _, rid = record(tree, monkeypatch)
    with pytest.raises(mm.MismatchError, match="append-only"):
        record(tree, monkeypatch)


# ---- the frozen spec is the bytes the run loaded (#791) -----------------------------------------

FINISHED, RUN = "20261023-110000-abc1234", "20261023-120000-abc1234"
SAMPLES = '{ "description": "offset in µV", "samples": [] }\n\n'
YLD = {"status": "pass", "measurements": [ymeas("vth"), ymeas("lvl", negative_control=None)]}


KINDS = ("nominal", "control")
# the samples each kind's request asks for: the `monte_carlo.n` `build_request` gives it
REQUESTED = {"nominal": synth_spec()["monte_carlo"]["n"], "control": synth_spec()["monte_carlo"]["n_control"]}


def campaign_report(kind, job_id, *, lib_sha256=PINS["lib_sha256"], last=None, samples=None):
    """A synthetic `klt sim` report of `kind`'s campaign over the pinned PDK, written with CRLF line
    endings: the Monte Carlo samples its request asks for (or `samples` of them: a report that lost
    draws, or returned extra), every one `pass` except the last, which takes `last` (a lost,
    interrupted or errored sample)."""
    rows = [{"status": "pass", "monte_carlo": {"sample_index": i}}
            for i in range(REQUESTED[kind] if samples is None else samples)]
    if last:
        rows[-1]["status"] = last
    return json.dumps({
        "environment": {"models_lib_sha256": lib_sha256, "monte_carlo": {"seed": 7},
                        "remote": {"job_id": job_id, "instance_type": "c7i", "lifecycle": "spot",
                                   "worker_environment": {"pdk": {"models_staged": True,
                                                                  "stamp_text": "open_pdks old"}}}},
        "provenance": {"pdk": {"version": f"open_pdks {PINS['open_pdks_commit']}"}},
        "corners": rows},
        indent=2).replace("\n", "\r\n").encode()


def stub_klt(monkeypatch, *, failed_verb=None, lib_sha256=PINS["lib_sha256"]):
    """Every klt verb a run calls, on synthetic output: `sim --batch-set` finishes each request's
    report under `-o out`, its models library digest `lib_sha256`, and names it in the envelope.
    Returns the files read by `yield`."""
    consumed = {}

    def run(cmd, cwd, env=None):
        out = ""
        if cmd[1] == failed_verb:
            return CompletedProcess(cmd, 1, "", f"{failed_verb} failed")
        if cmd[1] == "sim":
            envelope = {"requests": []}
            for arg in cmd:
                if arg.endswith(".request.json"):
                    stem = arg.removesuffix(".request.json")
                    (cwd / "out" / f"{stem}.request").mkdir(parents=True)
                    (cwd / "out" / f"{stem}.request" / "report.json").write_bytes(
                        campaign_report(stem.rsplit("-", 1)[-1], f"klt-sim-{stem}", lib_sha256=lib_sha256))
                    envelope["requests"].append({"request": arg, "report": f"out/{stem}.request/report.json",
                                                 "job_ids": [f"klt-sim-{stem}"]})
            out = json.dumps(envelope)
        elif cmd[1] == "yield-samples":
            out = SAMPLES
        elif cmd[1] == "yield":
            for name in (cmd[2], cmd[cmd.index("--limits") + 1]):
                consumed[name] = (cwd / name).read_bytes()
            out = json.dumps(YLD)
        return CompletedProcess(cmd, 0, out, "")

    monkeypatch.setattr(mm, "_run", run)
    monkeypatch.setattr(runner, "tool_version", lambda c: "klt test")
    return consumed


def edit_spec_after_loading(tree, monkeypatch):
    """From the moment the run has loaded `mc.json` (`check_env` runs after the load, before a
    request is built) the live file says 85 C. Returns the path and the loaded bytes."""
    path = tree / "testbench/mc.json"
    loaded = path.read_bytes()
    check_env_with_sections, untracked_open = runner.check_env_with_sections, Path.open

    def edit(matrix):
        env = check_env_with_sections(matrix)
        spec = json.loads(loaded)
        spec["corners"][0]["temperature_c"] = 85.0
        with untracked_open(path, "w") as fh:  # the edit is the test's write, not one of the run's reads
            fh.write(json.dumps(spec))
        return env

    monkeypatch.setattr(runner, "check_env_with_sections", edit)
    return path, loaded


@pytest.mark.parametrize("collected", [False, True], ids=["fresh-submission", "from-work"])
def test_spec_edited_after_loading_is_frozen_as_loaded(tree, monkeypatch, collected):
    """`mc.json` is rewritten once the run has loaded it (27 C -> 85 C). The requests and the PASS
    record still carry the loaded corner, and the staged `mc.json` and its digest in evidence.json
    and in the published manifest are the loaded bytes -- CRLF line endings and all -- because the
    run reads the spec once, before the edit. The stored-record lint accepts the result."""
    path = tree / "testbench/mc.json"
    path.write_bytes(json.dumps(synth_spec(), indent=1).replace("\n", "\r\n").encode() + b"\r\n")
    stub_klt(monkeypatch)
    finished = None
    if collected:
        # what a previous run left finished under .work/: requests and decks equal to what the live
        # spec generates, so the collection compares equal and resubmits nothing
        monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: FINISHED)
        assert mm.run("x-mismatch", "klt", None, 4, False) == 0
        finished = runner.WORK_DIR / "x-mismatch" / FINISHED
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RUN)
    path, loaded = edit_spec_after_loading(tree, monkeypatch)
    opened = track_opens(monkeypatch, {path})
    assert mm.run("x-mismatch", "klt", None, 4, True,
                  from_work=[finished] if finished else None) == 0
    assert opened == [path]
    assert json.loads(path.read_text())["corners"][0]["temperature_c"] == 85.0  # the edit happened
    stage = runner.WORK_DIR / ".stage/x-mismatch" / RUN
    request = json.loads((stage / "r-tt-nominal.request.json").read_text())
    assert request["corners"]["temperature_c"] == [27.0]
    assert (stage / "mc.json").read_bytes() == loaded
    digest = hashlib.sha256(loaded).hexdigest()
    evidence = json.loads((stage / "evidence.json").read_bytes())
    assert evidence["status"] == "PASS" and evidence["files"]["mc.json"] == digest
    assert [c["temperature_c"] for c in evidence["corners"]] == [27.0]
    entries = json.loads(es.manifest_path("x-mismatch", RUN).read_text())["entries"]
    assert next(e["sha256"] for e in entries if e["name"] == f"x-mismatch/{RUN}/mc.json") == digest
    rec = (tree / "records" / f"{RUN}.md").read_text()
    assert "- **Status**: PASS" in rec and "tt: tt_mm / 27 C / 3.3 V" in rec
    assert f"| `x-mismatch/{RUN}/mc.json` | {len(loaded)} | `{digest}` |" in rec
    assert ("collected (`--from-work`)" in rec) is collected
    assert ml.lint_experiment(tree) == []


# ---- the manifest and the record are created exclusively (#2118) -------------------------------

@pytest.mark.parametrize("taken,code", [("manifest", 4), ("record", 3)])
def test_run_mismatch_keeps_a_file_published_during_its_upload(tree, monkeypatch, capsys, taken, code):
    """Another run with this record id publishes the manifest or the record while this run uploads,
    after its check for existing evidence. That file keeps the other run's bytes and the command
    names it and stops: exit 4 and no record when the manifest was taken, exit 3 with its own
    manifest left published when the record was. The staged evidence is kept."""
    sys.path.insert(0, str(REPO / "sim"))
    import run_mismatch

    stub_klt(monkeypatch)
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RUN)
    published = {"manifest": es.manifest_path("x-mismatch", RUN), "record": tree / "records" / f"{RUN}.md"}
    prior = b"published by another run with the same id\n"
    publish_during_upload(monkeypatch, published[taken], prior)
    assert run_mismatch.main(["x-mismatch"]) == code
    captured = capsys.readouterr()
    assert f"{published[taken]} exists; evidence is append-only" in captured.err and "record:" not in captured.out
    assert published[taken].read_bytes() == prior
    stage = runner.WORK_DIR / ".stage" / "x-mismatch"
    if taken == "manifest":
        assert not published["record"].exists()
    else:
        assert published["manifest"].read_bytes() == (stage / f"{RUN}.manifest.json").read_bytes()
    assert (stage / RUN / "evidence.json").is_file()


# ---- stored-path corner-coverage lint (#292) --------------------------------------------------

RID = "20261114-120000-abc1234"


def spec4():
    s = synth_spec()
    s["corners"] = [{"id": cid, "process": proc, "temperature_c": t, "supply_v": v, "basis": "b"}
                    for cid, proc, t, v in (("tt", "tt_mm", 27.0, 3.3), ("binding", "ff_mm", 100.0, 3.3),
                                            ("fs100v36", "fs_mm", 100.0, 3.6), ("sf40v36", "sf_mm", 40.0, 3.6))]
    return s


def make_exp(tmp_path, spec=None):
    spec = synth_spec() if spec is None else spec
    exp = tmp_path / "sim" / "x-mismatch"
    (exp / "testbench").mkdir(parents=True, exist_ok=True)
    (exp / "testbench/mc.json").write_text(json.dumps(spec))
    return exp


def entry(name, body=b"x"):
    sha = hashlib.sha256(body).hexdigest()
    return {"name": name, "sha256": sha, "size": max(len(body), 1), "kind": "evidence",
            "producer": {"tool": "klt", "version": "test", "loom.repo": "r", "commit": "c"},
            "uri": f"artifact:store/{sha}"}


def write_manifest(repo, name, entries):
    """Writes `manifests/artifacts/<name>` under `repo`; `(its sha256, the parsed manifest)`."""
    path = repo / "manifests" / "artifacts" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema_version": 1, "entries": entries}, indent=2) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest(), json.loads(path.read_text())


def campaign_entries(rid, corners):
    return [entry(f"x-mismatch/{rid}/{mm.campaign_stem('r', c, k)}.request.json")
            for c in corners for k in ("nominal", "control")]


def sfields(rid=RID, corners_run=None, result="PASS -- ok", sha="0" * 64,
            manifest=f"x-mismatch-{RID}.manifest.json"):
    return {"Record ID": rid, "Status": "PASS",
            "Corners run": corners_run if corners_run is not None
            else "tt: tt_mm / 27 C / 3.3 V (covers all 1 corner(s) mc.json declares)",
            "Result": result,
            "Links": f"sim/x-mismatch/testbench/, manifests/artifacts/{manifest} (manifest sha256 `{sha}`)"}


def test_stored_full_coverage_record_passes(tmp_path):
    exp = make_exp(tmp_path)
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [mc_entry := entry(f"x-mismatch/{RID}/mc.json",
                                             (exp / "testbench/mc.json").read_bytes()),
                           *campaign_entries(RID, ["tt"])])
    assert ml.stored_coverage(sfields(sha=msha), RID, exp, data) == []


def test_stored_corner_scoped_record_passes(tmp_path):
    exp = make_exp(tmp_path, spec4())
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", (exp / "testbench/mc.json").read_bytes()),
                           *campaign_entries(RID, ["tt"])])
    clause = ("covers 1 of the 4 corner(s) mc.json declares and makes no claim about "
              "`binding`, `fs100v36`, `sf40v36`")
    problems = ml.stored_coverage(sfields(sha=msha, corners_run=f"tt: tt_mm / 27 C / 3.3 V ({clause})",
                                          result=f"PASS -- ok -- this record {clause}"), RID, exp, data)
    assert problems == []


def test_stored_record_declaring_fewer_corners_than_its_manifest_shows_is_rejected(tmp_path):
    exp = make_exp(tmp_path, spec4())
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", (exp / "testbench/mc.json").read_bytes()),
                           *campaign_entries(RID, ["tt", "binding", "fs100v36", "sf40v36"])])
    clause = "covers 1 of the 4 corner(s) mc.json declares and makes no claim about `binding`, `fs100v36`, `sf40v36`"
    problems = ml.stored_coverage(sfields(sha=msha, corners_run=f"tt: tt_mm / 27 C / 3.3 V ({clause})",
                                          result=f"PASS -- ok -- this record {clause}"), RID, exp, data)
    assert any("does not claim to cover" in p and "binding" in p for p in problems), problems


def test_stored_coverage_declaration_fails_closed(tmp_path):
    exp = make_exp(tmp_path)
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", (exp / "testbench/mc.json").read_bytes()),
                           *campaign_entries(RID, ["tt"])])
    empty = ml.stored_coverage(sfields(sha=msha, corners_run="no corner declarations here"),
                               RID, exp, data)
    assert any(f"{RID}: Corners run must declare the corners it covers" in p for p in empty), empty
    unknown = ml.stored_coverage(sfields(sha=msha, corners_run="zz: tt_mm / 27 C / 3.3 V"),
                                 RID, exp, data)
    assert any(f"{RID}: Corners run covers corner(s) ['zz'], which the live mc.json does not declare" in p
               for p in unknown), unknown
    dup = ml.stored_coverage(sfields(sha=msha, corners_run="tt: tt_mm / 27 C / 3.3 V; tt: tt_mm / 27 C / 3.3 V"),
                             RID, exp, data)
    assert any(f"{RID}: Corners run declares covered corner 'tt' more than once" in p for p in dup), dup


def test_stored_record_claims_corner_with_no_manifest_evidence(tmp_path):
    exp = make_exp(tmp_path, spec4())
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", (exp / "testbench/mc.json").read_bytes()),
                           *campaign_entries(RID, ["tt"])])
    clause = "covers 2 of the 4 corner(s) mc.json declares and makes no claim about `fs100v36`, `sf40v36`"
    problems = ml.stored_coverage(
        sfields(sha=msha,
                corners_run=f"tt: tt_mm / 27 C / 3.3 V; binding: ff_mm / 100 C / 3.3 V ({clause})",
                result=f"PASS -- ok -- this record {clause}"), RID, exp, data)
    assert any("shows no campaign evidence" in p and "binding" in p for p in problems), problems


def two_receivers():
    s = synth_spec()
    s["receivers"].append(dict(s["receivers"][0], id="r2"))
    return s


TT_BINDING = ("covers 2 of the 4 corner(s) mc.json declares and makes no claim about `fs100v36`, `sf40v36`")


@pytest.mark.parametrize(("spec", "claim", "requests", "missing"), [
    (synth_spec, {}, campaign_entries(RID, ["tt"])[:1], ["r-tt-control.request.json"]),
    (two_receivers, {}, campaign_entries(RID, ["tt"]), ["r2-tt-control.request.json", "r2-tt-nominal.request.json"]),
    (spec4, {"corners_run": f"tt: tt_mm / 27 C / 3.3 V; binding: ff_mm / 100 C / 3.3 V ({TT_BINDING})",
             "result": f"PASS -- ok -- this record {TT_BINDING}"},
     campaign_entries(RID, ["tt", "binding"])[:3], ["r-binding-control.request.json"]),
], ids=["control", "receiver", "second-corner"])
def test_stored_record_lacking_a_request_of_a_claimed_corner_is_rejected(tmp_path, spec, claim, requests, missing):
    """A claimed corner is whole only with the nominal and the control request of every receiver
    (`ml._campaigns`, the list `derive` holds committed evidence to): one nominal request used to
    cover its corner (#2132). A manifest that froze another mc.json keeps the older check, because
    the run's receivers are then unknown."""
    exp = make_exp(tmp_path, spec())
    name = f"x-mismatch-{RID}.manifest.json"
    msha, data = write_manifest(tmp_path, name, [entry(f"x-mismatch/{RID}/mc.json",
                                                       (exp / "testbench/mc.json").read_bytes()), *requests])
    assert ml.stored_coverage(sfields(sha=msha, **claim), RID, exp, data) == [
        f"{RID}: the cited manifest lacks campaign request(s) {missing}: a covered corner needs a nominal and a "
        "control request for every receiver mc.json declares"]
    msha, data = write_manifest(tmp_path, name, [entry(f"x-mismatch/{RID}/mc.json", b"frozen-but-different"),
                                                 *requests])
    assert ml.stored_coverage(sfields(sha=msha, **claim), RID, exp, data) == []


def test_stored_manifest_without_campaign_objects_fails_closed(tmp_path):
    exp = make_exp(tmp_path)
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", (exp / "testbench/mc.json").read_bytes()),
                           entry(f"x-mismatch/{RID}/evidence.json")])
    problems = ml.stored_coverage(sfields(sha=msha), RID, exp, data)
    assert any("no mismatch campaign object" in p for p in problems), problems


@pytest.mark.parametrize(("corners_run", "finding"), [
    ("tt: ff_mm / 27 C / 3.3 V", "covered corner 'tt' differs from the corner the live mc.json declares"),
    ("tt: not-a-definition", "its definition cannot be compared with the live mc.json"),
])
def test_stored_byte_exact_definitions_use_the_spec_as_first_read(tmp_path, monkeypatch, corners_run, finding):
    exp = make_exp(tmp_path)
    spec_path = exp / "testbench/mc.json"
    frozen = spec_path.read_bytes()
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                                [entry(f"x-mismatch/{RID}/mc.json", frozen), *campaign_entries(RID, ["tt"])])
    opened = track_opens(monkeypatch, {spec_path}, replacement=frozen + b"\n")
    problems = ml.stored_coverage(sfields(sha=msha, corners_run=corners_run), RID, exp, data)
    assert any(finding in p for p in problems), problems
    assert opened == [spec_path]


@pytest.mark.parametrize("contents", [None, b"{"], ids=["missing", "invalid-json"])
def test_stored_coverage_reports_unreadable_live_spec(tmp_path, contents):
    spec_path = tmp_path / "testbench/mc.json"
    if contents is not None:
        spec_path.parent.mkdir()
        spec_path.write_bytes(contents)
    unreadable, coverage = ml.stored_coverage(sfields(), RID, tmp_path, {"entries": []})
    assert unreadable.startswith(f"{RID}: unreadable JSON mc.json (")
    assert coverage == (f"{RID}: live testbench/mc.json is missing or not a {mm.SCHEMA} document; "
                        "corner coverage cannot be checked")


def test_stored_degraded_mode_still_checks_ids_and_clause(tmp_path):
    exp = make_exp(tmp_path, spec4())
    clause = "covers 1 of the 4 corner(s) mc.json declares and makes no claim about `binding`, `fs100v36`, `sf40v36`"
    sha1, d1 = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", b"frozen-but-different"),
                           *campaign_entries(RID, ["tt"])])
    assert ml.stored_coverage(sfields(sha=sha1, corners_run=f"tt: zz_mm / 99 C / 9.9 V ({clause})",
                                      result=f"PASS -- ok -- this record {clause}"), RID, exp, d1) == []
    sha2, d2 = write_manifest(tmp_path, f"x-mismatch-{RID}-b.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", b"frozen-but-different"),
                           *campaign_entries(RID, ["tt", "binding"])])
    problems = ml.stored_coverage(sfields(sha=sha2, manifest=f"x-mismatch-{RID}-b.manifest.json",
                                          corners_run=f"tt: zz_mm / 99 C / 9.9 V ({clause})",
                                          result=f"PASS -- ok -- this record {clause}"), RID, exp, d2)
    assert any("does not claim to cover" in p and "binding" in p for p in problems), problems


SOME = "covers {} of the {} corner(s) mc.json declares and makes no claim about {}"
TT_OF_4 = SOME.format(1, 4, "`binding`, `fs100v36`, `sf40v36`")
TT_OF_3 = SOME.format(1, 3, "`binding`, `fs100v36`")
ALL_1 = "covers all 1 corner(s) mc.json declares"


def scoped(msha, corners_run=TT_OF_4, result=TT_OF_4):
    """The fields of a stored record of corner `tt` with these coverage statements (None: left out)."""
    return sfields(sha=msha, result="PASS -- ok" + (f" -- this record {result}" if result else ""),
                   corners_run=f"tt: tt_mm / 27 C / 3.3 V ({corners_run + '; ' if corners_run else ''}"
                               "each corner a separate Monte Carlo population)")


@pytest.mark.parametrize(("place", "field"), [("Corners run", "corners_run"), ("Result", "result")])
@pytest.mark.parametrize(("same_spec", "said", "want"), [
    # the run's mc.json is the live one: only the statement the runner writes for it will do
    (True, None, TT_OF_4),
    (True, "covers all 4 corner(s) mc.json declares", TT_OF_4),
    (True, SOME.format(1, 4, "`binding`, `fs100v36`"), TT_OF_4),
    (True, SOME.format(1, 4, "`sf40v36`, `fs100v36`, `binding`"), TT_OF_4),
    (True, f"{ALL_1}; makes no claim about `binding`", TT_OF_4),
    # mc.json has changed since: the statement is held to the corners the record itself names
    (False, "covers all 4 corner(s) mc.json declares", ALL_1),
    (False, f"{ALL_1} and makes no claim about `binding`", SOME.format(1, 2, "`binding`")),
    (False, f"{ALL_1}; makes no claim about `binding`", SOME.format(1, 2, "`binding`")),
    (False, "covers 2 of the 4 corner(s) mc.json declares", ALL_1),
    (False, SOME.format(1, 4, "`binding`, `fs100v36`"), TT_OF_3),
    (False, SOME.format(1, 4, "`tt`, `binding`, `fs100v36`"), TT_OF_3),
    (False, SOME.format(1, 4, "`binding`, `binding`, `fs100v36`"), TT_OF_3),
])
def test_stored_coverage_statement_other_than_the_runners_is_rejected(tmp_path, place, field, same_spec, said, want):
    exp = make_exp(tmp_path, spec4())
    frozen = (exp / "testbench/mc.json").read_bytes() if same_spec else b"frozen-but-different"
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                                [entry(f"x-mismatch/{RID}/mc.json", frozen), *campaign_entries(RID, ["tt"])])
    assert ml.stored_coverage(scoped(msha), RID, exp, data) == []
    has = said.split("; ") if said else "no coverage statement"
    assert ml.stored_coverage(scoped(msha, **{field: said}), RID, exp, data) == [
        f"{RID}: {place} must state the record's coverage as {want!r}; it has {has}"
        + ("" if same_spec else " (frozen mc.json differs from live; statement checked for internal consistency only)")]


def test_stored_degraded_mode_ignores_a_corner_added_to_the_live_spec_after_mint(tmp_path):
    exp = make_exp(tmp_path, spec4())
    frozen = (exp / "testbench/mc.json").read_bytes()
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", frozen),
                           *campaign_entries(RID, ["tt"])])
    spec = json.loads((exp / "testbench/mc.json").read_text())
    spec["corners"].append({"id": "ss125v30", "process": "ss_mm", "temperature_c": 125.0,
                            "supply_v": 3.0, "basis": "b"})
    (exp / "testbench/mc.json").write_text(json.dumps(spec))
    clause = ("covers 1 of the 4 corner(s) mc.json declares and makes no claim about "
              "`binding`, `fs100v36`, `sf40v36`")
    problems = ml.stored_coverage(sfields(sha=msha, corners_run=f"tt: tt_mm / 27 C / 3.3 V ({clause})",
                                          result=f"PASS -- ok -- this record {clause}"), RID, exp, data)
    assert problems == [], problems


@pytest.mark.parametrize("statement", [f" ({ALL_1})", ""], ids=["covers-all-1", "no-statement"])
def test_stored_degraded_mode_full_coverage_clause_is_internal_only(tmp_path, statement):
    exp = make_exp(tmp_path, spec4())
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", b"frozen-but-different"),
                           *campaign_entries(RID, ["tt"])])
    problems = ml.stored_coverage(sfields(sha=msha, corners_run=f"tt: tt_mm / 27 C / 3.3 V{statement}"),
                                  RID, exp, data)
    assert problems == [], problems


def test_stored_byte_exact_mode_still_rejects_a_clause_stale_against_the_live_spec(tmp_path):
    exp = make_exp(tmp_path, spec4())
    spec = json.loads((exp / "testbench/mc.json").read_text())
    spec["corners"].append({"id": "ss125v30", "process": "ss_mm", "temperature_c": 125.0,
                            "supply_v": 3.0, "basis": "b"})
    (exp / "testbench/mc.json").write_text(json.dumps(spec))
    msha, data = write_manifest(tmp_path, f"x-mismatch-{RID}.manifest.json",
                          [entry(f"x-mismatch/{RID}/mc.json", (exp / "testbench/mc.json").read_bytes()),
                           *campaign_entries(RID, ["tt"])])
    clause = ("covers 1 of the 4 corner(s) mc.json declares and makes no claim about "
              "`binding`, `fs100v36`, `sf40v36`")
    problems = ml.stored_coverage(sfields(sha=msha, corners_run=f"tt: tt_mm / 27 C / 3.3 V ({clause})",
                                          result=f"PASS -- ok -- this record {clause}"), RID, exp, data)
    want = SOME.format(1, 5, "`binding`, `fs100v36`, `sf40v36`, `ss125v30`")
    assert problems == [f"{RID}: {f} must state the record's coverage as {want!r}; it has {[clause]}"
                        for f in ("Corners run", "Result")], problems


def two_stored_records(tmp_path):
    """An experiment with two stored records citing one manifest each, frozen against the live spec.

    Each declares a corner definition the spec does not, so the byte-exact comparison shows in the
    findings and a record compared in degraded mode shows none.
    """
    exp = make_exp(tmp_path)
    frozen = (exp / "testbench/mc.json").read_bytes()
    rids = [RID, "20261114-130000-abc1234"]
    (exp / "records").mkdir()
    for rid in rids:
        name = f"x-mismatch-{rid}.manifest.json"
        msha, data = write_manifest(tmp_path, name, [entry(f"x-mismatch/{rid}/mc.json", frozen),
                                                     *campaign_entries(rid, ["tt"])])
        fields = dict.fromkeys(ml.REQUIRED_FIELDS, "x")
        fields.update(sfields(rid, "tt: ff_mm / 27 C / 3.3 V", sha=msha, manifest=name))
        fields.update({"Record ID": rid, "Status": "PASS", "Supersedes": "none"})
        (exp / "records" / f"{rid}.md").write_text(
            "\n".join([f"- **{k}**: {v}" for k, v in fields.items()]
                      + ["", "## Stored evidence", *es.stored_table(data["entries"]), ""]))
    return exp, rids, frozen


def test_records_of_one_experiment_share_one_capture_of_the_live_spec(tmp_path, monkeypatch):
    exp, rids, frozen = two_stored_records(tmp_path)
    spec_path = exp / "testbench/mc.json"
    differs = [f"{r}: covered corner 'tt' differs from the corner the live mc.json declares" for r in rids]
    opened = track_opens(monkeypatch, {spec_path}, replacement=frozen + b"\n")
    assert ml.lint_experiment(exp) == differs
    assert opened == [spec_path]
    # a new lint captures anew: it sees the replacement, which selects degraded mode
    assert ml.lint_experiment(exp) == []
    assert opened == [spec_path, spec_path]


@pytest.mark.parametrize("contents", [None, b"{"], ids=["missing", "invalid-json"])
def test_an_unreadable_live_spec_is_reported_under_each_record(tmp_path, monkeypatch, contents):
    exp, rids, _ = two_stored_records(tmp_path)
    spec_path = exp / "testbench/mc.json"
    if contents is None:
        spec_path.unlink()
    else:
        spec_path.write_bytes(contents)
    opened = track_opens(monkeypatch, {spec_path})
    problems = ml.lint_experiment(exp)
    for rid in rids:
        assert any(p.startswith(f"{rid}: unreadable JSON mc.json (") for p in problems), problems
        assert any(p.startswith(f"{rid}: live testbench/mc.json is missing") for p in problems), problems
    assert opened == [spec_path]


def test_an_unresolved_manifest_never_opens_the_live_spec(tmp_path, monkeypatch):
    exp, rids, _ = two_stored_records(tmp_path)
    for rid in rids:
        (tmp_path / f"manifests/artifacts/x-mismatch-{rid}.manifest.json").unlink()
    opened = track_opens(monkeypatch, {exp / "testbench/mc.json"})
    assert len(ml.lint_experiment(exp)) == len(rids)
    assert opened == []


@pytest.fixture
def tree4(tmp_path, monkeypatch):
    sim = tmp_path / "sim"
    exp = sim / "x-mismatch"
    (exp / "testbench").mkdir(parents=True)
    (exp / "testbench/mc.json").write_text(json.dumps(spec4()))
    shutil.copy(SIM / "corners.json", sim / "corners.json")
    monkeypatch.setattr(mx, "SIM_DIR", sim)
    monkeypatch.setattr(runner, "WORK_DIR", sim / ".work")
    monkeypatch.setattr(runner, "check_env_with_sections", lambda m: (dict(ENV), ["tt_mm"]))
    monkeypatch.setattr(runner, "_git", lambda *a: "abc1234")
    return exp


def test_corner_scoped_stored_record_lints_clean_end_to_end(tree4, monkeypatch):
    spec, rid, work, campaigns = graded(tree4, monkeypatch, spec4(), ["tt"], "20261114-130000-abc1234")
    status = mm._grade_and_record(spec, frozen(tree4), tree4, work, rid, datetime.datetime.now(), "klt", PDK,
                                  campaigns, [], True, "", covered=[spec["corners"][0]], envelopes=ENVELOPES)
    assert status == 0
    assert ml.lint_experiment(tree4) == []


def test_full_stored_record_edited_to_under_declare_is_rejected(tree4, monkeypatch):
    spec, rid, work, campaigns = graded(tree4, monkeypatch, spec4(),
                                        ["tt", "binding", "fs100v36", "sf40v36"], "20261114-130000-abc1234")
    status = mm._grade_and_record(spec, frozen(tree4), tree4, work, rid, datetime.datetime.now(), "klt", PDK,
                                  campaigns, [], True, "", covered=spec["corners"], envelopes=ENVELOPES)
    assert status == 0
    assert ml.lint_experiment(tree4) == []  # as minted: full coverage, byte-exact frozen spec
    rec = tree4 / "records" / f"{rid}.md"
    clause = ("covers 1 of the 4 corner(s) mc.json declares and makes no claim about "
              "`binding`, `fs100v36`, `sf40v36`")
    text = re.sub(r"(?m)^- \*\*Corners run\*\*:.*$",
                  f"- **Corners run**: tt: tt_mm / 27 C / 3.3 V ({clause}; each corner a separate "
                  "Monte Carlo population)", rec.read_text())
    text = re.sub(r"(?m)^- \*\*Result\*\*:.*$",
                  f"- **Result**: PASS -- every row measurement meets its yield claim -- this record {clause}",
                  text)
    rec.write_text(text)
    problems = ml.lint_experiment(tree4)
    assert any("does not claim to cover" in p and "binding" in p for p in problems), problems


def test_stored_table_matching_only_a_citation_outside_links_is_rejected(tree4, monkeypatch):
    spec, rid, work, campaigns = graded(tree4, monkeypatch, spec4(), ["tt"], "20261114-130000-abc1234")
    status = mm._grade_and_record(spec, frozen(tree4), tree4, work, rid, datetime.datetime.now(), "klt", PDK,
                                  campaigns, [], True, "", covered=[spec["corners"][0]], envelopes=ENVELOPES)
    assert status == 0
    mp = es.manifest_path("x-mismatch", rid)
    opened = track_opens(monkeypatch, {mp})
    assert ml.lint_experiment(tree4) == []
    assert opened == [mp]  # the Links manifest, once
    # another record's manifest: cited from Claim, which precedes Links, and its table swapped in
    other = [entry(f"x-mismatch/{RID}/evidence.json"), entry(f"x-mismatch/{RID}/mc.json", b"another run")]
    osha, _ = write_manifest(tree4.parent.parent, f"x-mismatch-{RID}.manifest.json", other)
    rec = tree4 / "records" / f"{rid}.md"
    text = rec.read_text().replace(
        "- **Claim**: ", f"- **Claim**: manifests/artifacts/x-mismatch-{RID}.manifest.json "
        f"(manifest sha256 `{osha}`); ", 1)
    head, _, tail = text.partition("## Stored evidence\n")
    _, _, rest = tail.partition("\nFetch with")
    rec.write_text(head + "\n".join(es.stored_table(other)) + "\n" + rest)
    opened.clear()
    problems = ml.lint_experiment(tree4)
    assert opened == [mp], opened
    assert any(f"{rid}: Stored evidence table lacks manifest object(s)" in p for p in problems), problems
    assert any(f"{rid}: Stored evidence table lists object(s) not in the manifest" in p for p in problems), problems


# ---- one read per record (#723) ------------------------------------------------------------------

@pytest.fixture
def corner_scoped(tree4, monkeypatch):
    """A corner-scoped stored record minted into `tree4` as `(experiment, record path)`; it lints clean."""
    spec, rid, work, campaigns = graded(tree4, monkeypatch, spec4(), ["tt"], "20261114-130000-abc1234")
    status = mm._grade_and_record(spec, frozen(tree4), tree4, work, rid, datetime.datetime.now(), "klt", PDK,
                                  campaigns, [], True, "", covered=[spec["corners"][0]], envelopes=ENVELOPES)
    assert status == 0
    return tree4, tree4 / "records" / f"{rid}.md"


def test_a_stored_record_is_read_once(corner_scoped, monkeypatch):
    """`lint_experiment` opens a stored record once: the header check and the Stored evidence
    table check read the same text, where the table check reopened the file the header had just
    parsed."""
    exp, rec = corner_scoped
    opened = track_opens(monkeypatch, {rec})
    assert ml.lint_experiment(exp) == []
    assert opened == [rec]


def test_a_record_replaced_after_its_first_read_cannot_supply_the_table(corner_scoped, monkeypatch):
    """The header fields and the table come from the same read. Parsed from one read and taken
    from another, a record replaced in between had the manifest its Links cites resolved from
    one version and its table checked against the replacement's."""
    exp, rec = corner_scoped
    other = [entry(f"x-mismatch/{RID}/evidence.json"), entry(f"x-mismatch/{RID}/mc.json", b"another run")]
    head, _, tail = rec.read_text().partition("## Stored evidence\n")
    _, _, rest = tail.partition("\nFetch with")
    opened = track_opens(monkeypatch, {rec}, (head + "\n".join(es.stored_table(other)) + "\n" + rest).encode())
    assert ml.lint_experiment(exp) == []
    assert opened == [rec]


# ---- one read of the PDK pin file per lint, on demand (#759) -------------------------------------


def test_a_stored_record_never_opens_the_pdk_pin_file(corner_scoped, monkeypatch):
    """Only a committed campaign is judged against a pin: a Monte Carlo record citing stored
    evidence is checked by its manifest, table and declared coverage alone, so the invocation's
    reader of `sim/pdk-pins.json` is never asked (#759)."""
    exp, _ = corner_scoped
    opened = track_opens(monkeypatch, {mx.PDK_PINS_JSON})
    assert ml.lint_experiment(exp) == []
    assert opened == []


# ---- one read of each selected campaign report (#793) --------------------------------------------

RUN_ID = "20261217-120000-abc1234"
STEM = {kind: mm.campaign_stem("r", "tt", kind) for kind in KINDS}


def incomplete(kind):
    """The finding on `kind`'s campaign when its report did not simulate every sample."""
    return (f"{STEM[kind]}: not every sample simulated (a lost, interrupted or errored sample); "
            "the report is kept as the evidence of that")


def miscounted(kind, samples):
    """The finding on `kind`'s campaign when its report holds `samples` Monte Carlo samples, not
    the ones its request asks for."""
    return f"{STEM[kind]}: report has {samples} Monte Carlo samples, request asked for {REQUESTED[kind]}"


def unpinned(kind, job_id=None):
    """The same campaign's report under another model library digest."""
    return campaign_report(kind, job_id or f"klt-sim-swapped-{kind}", lib_sha256="0" * 64)


def restaged(kind):
    """What another writer leaves in place of `kind`'s staged report once it has been read for
    grading: `unpinned`, under a job id of its own."""
    return unpinned(kind, f"klt-sim-restaged-{kind}")


def work_dir(name):
    return runner.WORK_DIR / "x-mismatch" / name


def selected(work):
    """The reports the campaign block reads: a submission's own `klt sim` output, or the copies
    a `--from-work` collection took from the finished batch-set directories."""
    return {kind: work / "out" / f"{STEM[kind]}.request" / "report.json" for kind in KINDS}


# how an envelope can spell one request path: klt echoes the path as the submission gave it
BARE, DOT_SLASH, ABSOLUTE = "{name}", "./{name}", "{dir}/{name}"


def requested(spelling, directory, kind):
    """The request path of `kind`'s campaign as `directory`'s envelope spells it."""
    return spelling.format(dir=directory, name=f"{STEM[kind]}.request.json")


def batch_set_dir(name, exp, reports, *, request_newline=None, spelling=BARE, envelope_jobs=None):
    """A work directory as a finished `klt sim --batch-set` leaves it: each submitted campaign's
    deck and request as mc.json generates them, and `reports` ({kind: report bytes}) where the
    envelope names them, each beside a `klt.log` naming its directory and campaign. A kind
    `reports` leaves out was not submitted (a retry of one request); one it maps to None was, and
    finished without a report. The envelope spells each request path as `spelling` and uses
    `envelope_jobs[kind]` when supplied, otherwise the report's single job id. Returns
    `(directory, the envelope klt printed)`: the run's own directory for a submission, an earlier
    one to collect with `--from-work`."""
    d = work_dir(name)
    spec = synth_spec()
    rcv, corner = spec["receivers"][0], spec["corners"][0]
    d.mkdir(parents=True)
    requests = []
    nominals: dict[tuple[str, ...], str] = {}
    for kind in KINDS:
        if kind not in reports:
            continue
        stem = STEM[kind]
        request = mm.build_request(spec, rcv, corner, kind == "control", f"{stem}.spice")
        (d / f"{stem}.spice").write_bytes(mm.build_body(exp, rcv, kind == "control", nominals))
        (d / f"{stem}.request.json").write_text(json.dumps(request, indent=2) + "\n", newline=request_newline)
        if reports[kind] is None:
            requests.append({"request": requested(spelling, d, kind), "report": None, "job_ids": [],
                             "error": "lost to a Spot reclaim"})
            continue
        out = d / "out" / f"{stem}.request"
        out.mkdir(parents=True)
        (out / "report.json").write_bytes(reports[kind])
        (out / "klt.log").write_text(f"{name} {kind}\n")
        job_ids = (envelope_jobs or {}).get(kind)
        if job_ids is None:
            job_ids = [json.loads(reports[kind])["environment"]["remote"]["job_id"]]
        requests.append({"request": requested(spelling, d, kind), "report": f"out/{stem}.request/report.json",
                         "job_ids": job_ids})
    envelope = json.dumps({"requests": requests})
    (d / "klt-batch-set.json").write_text(envelope)
    (d / "klt-stderr.txt").write_text("")
    return d, envelope


def track_output_copies(monkeypatch, work):
    """`(copied, deleted)`: the (source, destination) of every directory tree copied into `work`'s
    `out/` and every tree deleted from it, in order."""
    out = work / "out"
    real_copytree, real_rmtree = shutil.copytree, shutil.rmtree
    copied, deleted = [], []

    def copytree(src, dst, *args, **kwargs):
        if out in Path(dst).parents:
            copied.append((Path(src), Path(dst)))
        return real_copytree(src, dst, *args, **kwargs)

    def rmtree(path, *args, **kwargs):
        if out in Path(path).parents:
            deleted.append(Path(path))
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(shutil, "copytree", copytree)
    monkeypatch.setattr(shutil, "rmtree", rmtree)
    return copied, deleted


def klt_stubbed(monkeypatch, envelope, consumed, replaced=None, stderr="", yld=None):
    """Every klt verb stands in and the record id is fixed: `sim --batch-set` prints `envelope`
    for the reports already on disk (None: a collection resubmits nothing), `yield-samples` hands
    back the staged report bytes it was given in `consumed` by staged name, `yield` passes.
    `replaced` is the kind whose staged report another writer overwrites (`restaged`) right after
    `yield-samples` read it.
    `stderr` is what `sim --batch-set` writes to its standard error.
    `yld` is the report `yield` prints in place of one whose legs account for every sample the
    requests ask for."""
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RUN_ID)
    monkeypatch.setattr(runner, "tool_version", lambda cmd: "klt test")
    yld = yld or {"status": "pass", "measurements": [ymeas("vth"), ymeas("lvl", negative_control=None)]}

    def fake_run(cmd, cwd, env=None):
        if cmd[1] == "sim":
            assert envelope, "a collection resubmitted a request"
            out = envelope
        elif cmd[1] == "yield-samples":
            consumed[cmd[2]] = (cwd / cmd[2]).read_bytes()
            consumed[cmd[4]] = (cwd / cmd[4]).read_bytes()
            if replaced:
                (cwd / f"{STEM[replaced]}.report.json").write_bytes(restaged(replaced))
            out = "{}"
        else:
            out = json.dumps(yld)
        return type("P", (), {"returncode": 0, "stdout": out, "stderr": stderr if cmd[1] == "sim" else ""})()

    monkeypatch.setattr(mm, "_run", fake_run)


def evidence():
    """The evidence manifest the run handed to the artifact writer."""
    return json.loads((runner.WORK_DIR / ".stage" / "x-mismatch" / RUN_ID / "evidence.json").read_text())


def stored(rid=RUN_ID):
    """{member name: sha256} for the evidence the artifact store received."""
    entries = json.loads(es.manifest_path("x-mismatch", rid).read_text())["entries"]
    return {e["name"].removeprefix(f"x-mismatch/{rid}/"): e["sha256"] for e in entries}


@pytest.mark.parametrize("replaced", [pytest.param(None, id="original"), "samples", "limits", "yield"])
@pytest.mark.parametrize("collected", [False, True], ids=["fresh-submission", "from-work"])
def test_stored_yield_matches_the_graded_files(tree, tmp_path, monkeypatch, collected, replaced):
    import run_mismatch

    consumed = stub_klt(monkeypatch)
    spec = synth_spec()
    limits = mm.resolve_limits(spec, spec["receivers"][0], spec["corners"][0])
    expected = {}
    for member, text in (("samples", SAMPLES), ("limits", json.dumps(limits, indent=2) + "\n"),
                         ("yield", json.dumps(YLD, indent=2) + "\n")):
        reference = tmp_path / f"r-tt.{member}.json"
        reference.write_text(text)
        expected[reference.name] = reference.read_bytes()

    args = ["x-mismatch"]
    if collected:
        monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: FINISHED)
        assert run_mismatch.main([*args, "--no-write"]) == 0
        assert not (runner.WORK_DIR / ".stage").exists()
        for name, raw in expected.items():
            assert (work_dir(FINISHED) / name).read_bytes() == raw
        consumed.clear()
        args += ["--from-work", str(work_dir(FINISHED))]

    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RUN_ID)
    work = work_dir(RUN_ID)
    reads = track_opens(monkeypatch, [work / name for name in expected], reads_only=True)
    replacement = b'{"status":"fail","measurements":[]}\n'
    if replaced:
        grade = mm.grade

        def grade_then_replace(*args):
            result = grade(*args)
            (work / f"r-tt.{replaced}.json").write_bytes(replacement)
            return result

        monkeypatch.setattr(mm, "grade", grade_then_replace)

    assert run_mismatch.main(args) == 0
    assert sorted(path.name for path in reads) == sorted(consumed)
    recorded = evidence()
    row, = recorded["yields"]
    assert recorded["status"] == "PASS" and row["yield_status"] == "pass"
    assert row["measurements"]["vth"]["status"] == "pass"
    assert consumed == {row[k]: expected[row[k]] for k in ("samples", "limits")}
    members = stored()
    for key in ("samples", "limits", "yield"):
        name = row[key]
        assert name == f"r-tt.{key}.json"
        raw = expected[name]
        assert (work / name).read_bytes() == (replacement if key == replaced else raw)
        assert (runner.WORK_DIR / ".stage" / "x-mismatch" / RUN_ID / name).read_bytes() == raw
        assert recorded["files"][name] == members[name] == sha(raw)


@pytest.mark.parametrize("failed_verb", ["yield-samples", "yield"])
def test_yield_inputs_without_a_yield_row_stay_in_work(tree, monkeypatch, failed_verb):
    import run_mismatch

    stub_klt(monkeypatch, failed_verb=failed_verb)
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RUN_ID)
    assert run_mismatch.main(["x-mismatch"]) == 1
    work = work_dir(RUN_ID)
    assert (work / "r-tt.limits.json").is_file()
    assert (work / "r-tt.samples.json").is_file() == (failed_verb == "yield")
    recorded = evidence()
    assert recorded["yields"] == []
    names = {"r-tt.limits.json", "r-tt.samples.json", "r-tt.yield.json"}
    assert names.isdisjoint(recorded["files"]) and names.isdisjoint(stored())


def assert_graded_and_stored(consumed, chosen):
    """`yield-samples` graded and the evidence writer stored exactly `chosen` ({kind: report
    bytes}), and the executed PDK recorded for each campaign is the pinned one."""
    staged = {f"{STEM[kind]}.report.json": raw for kind, raw in chosen.items()}
    assert consumed == staged
    assert {name: stored()[name] for name in staged} == {name: sha(raw) for name, raw in staged.items()}
    assert [c["exec_pdk"]["models_lib_sha256"] for c in evidence()["campaigns"]] == [PINS["lib_sha256"]] * 2


def test_grading_and_upload_use_the_supplied_report_names(tree, monkeypatch):
    spec, rid, work, campaigns = graded(tree, monkeypatch, synth_spec(), ["tt"], RUN_ID)
    staged = {}
    for campaign in campaigns:
        kind = campaign["kind"]
        name = f"{kind}.json"
        staged[name] = campaign_report(kind, f"job-{kind}")
        (work / name).write_bytes(staged[name])
        campaign["report"], campaign["report_bytes"] = name, staged[name]
    consumed = {}
    klt_stubbed(monkeypatch, None, consumed)

    assert mm._grade_and_record(spec, frozen(tree), tree, work, rid, datetime.datetime.now(), "klt",
                                PDK, campaigns, [], True, "", covered=spec["corners"], envelopes=ENVELOPES) == 0
    assert consumed == staged
    members = stored()
    for name, raw in staged.items():
        assert members[name] == sha(raw)


def test_a_missing_control_skips_grading_and_omits_the_report(tree, monkeypatch):
    reports = {k: campaign_report(k, f"job-{k}") for k in KINDS}
    work, envelope = batch_set_dir(RUN_ID, tree, reports)
    selected(work)["control"].unlink()
    consumed = {}
    klt_stubbed(monkeypatch, envelope, consumed)

    assert mm.run("x-mismatch", "klt", None, 4, True) == 1
    assert consumed == {}
    flags = {c["kind"]: c["report"] for c in evidence()["campaigns"]}
    assert flags["nominal"] is True and flags["control"] is False
    members = stored()
    assert members[f"{STEM['nominal']}.report.json"] == sha(reports["nominal"])
    assert f"{STEM['control']}.report.json" not in members
    # the lint asks a stored record for every request, never for a report: both requests were kept
    assert {f"{STEM[k]}.request.json" for k in KINDS} <= set(members)
    assert ml.lint_experiment(tree) == []


@pytest.mark.parametrize("kind", KINDS)
def test_a_submitted_report_is_read_once_and_its_checked_bytes_are_graded_and_stored(tree, monkeypatch, kind):
    """A submission's selected report is opened once by the campaign block that judges it: the
    bytes read are checked for completeness, decoded for the executed PDK, staged -- as those
    bytes -- for `klt yield-samples` and handed to the evidence writer. Read three times, a
    report swapped after the first open was staged, graded and provenance-checked as the swapped
    one while its completeness was judged on the first; opened again, it is what these asserts
    see in place of the report that was checked. The staged work file is replaced after grading:
    the archived report and its digest are still the graded bytes (#1440)."""
    reports = {k: campaign_report(k, f"klt-sim-{k}") for k in KINDS}
    work, envelope = batch_set_dir(RUN_ID, tree, reports)
    consumed = {}
    name = f"{STEM[kind]}.report.json"
    klt_stubbed(monkeypatch, envelope, consumed, replaced=kind)
    opened = track_opens(monkeypatch, {selected(work)[kind]}, unpinned(kind))
    status = mm.run("x-mismatch", "klt", None, 4, True)
    assert opened == [selected(work)[kind]]
    assert (work / name).read_bytes() == restaged(kind)
    assert_graded_and_stored(consumed, reports)
    assert status == 0


@pytest.mark.parametrize(("spelled", "respelled"),
                         [(BARE, BARE), (BARE, DOT_SLASH), (DOT_SLASH, BARE), (BARE, ABSOLUTE)],
                         ids=["same-spelling", "dot-slash-retry", "dot-slash-first", "absolute-retry"])
@pytest.mark.parametrize("kind", KINDS)
def test_a_collected_report_is_read_once_and_the_last_complete_candidate_is_the_one_graded(tree, monkeypatch,
                                                                                           kind, spelled,
                                                                                           respelled):
    """`--from-work` over two finished batch-sets, the later one completing the nominal campaign
    and returning an incomplete control: the control is taken from the earlier one. The copy the
    campaign block reads is read once, whatever directory it was collected from, and the bytes
    `yield-samples` graded and the evidence writer stored are that copy's. Each selected output
    directory is copied once, auxiliary files included, and no copy is deleted (#977). Every
    attempt's saved request and deck is read once, and compared with the bytes this run generated:
    the files it wrote are opened only to write them and, afterwards, by the evidence writer
    (#1306). The winning source report is replaced just before it is staged: the bytes that ranked it
    are still the ones graded and stored (#1331), also when the staged work file is replaced after
    grading (#1440). The two envelopes may spell one request path differently (`x`, `./x`, an
    absolute path): the attempts are still one campaign with one output directory, and the
    collected envelope has one entry for it, spelled as the winning envelope spelled it, the
    replacement last, with that attempt's job ids (#2069)."""
    earlier = {k: campaign_report(k, f"klt-sim-earlier-{k}") for k in KINDS}
    later = {"nominal": campaign_report("nominal", "klt-sim-later-nominal"),
             "control": campaign_report("control", "klt-sim-later-control", last="error")}
    first, _ = batch_set_dir("earlier", tree, earlier, spelling=spelled)
    second, _ = batch_set_dir("later", tree, later, spelling=respelled)
    consumed = {}
    name = f"{STEM[kind]}.report.json"
    klt_stubbed(monkeypatch, None, consumed, replaced=kind)
    work = work_dir(RUN_ID)
    opened = track_opens(monkeypatch, {selected(work)[kind]}, unpinned(kind), reads_only=True)
    copied, deleted = track_output_copies(monkeypatch, work)
    names = [f"{STEM[k]}{suffix}" for k in KINDS for suffix in (".request.json", ".spice")]
    saved = [d / name for d in (first, second) for name in names]
    saved_reads = track_opens(monkeypatch, saved, reads_only=True)
    generated_reads = track_opens(monkeypatch, {work / name for name in names}, reads_only=True)
    reads_at_first_copy = []
    tracked_copytree = shutil.copytree
    winner = selected({"nominal": second, "control": first}[kind])[kind]

    def copytree(src, dst, *args, **kwargs):
        reads_at_first_copy.append(len(generated_reads))
        if Path(src) == winner.parent:
            winner.write_bytes(unpinned(kind))  # another writer replaces the report that won
        return tracked_copytree(src, dst, *args, **kwargs)

    monkeypatch.setattr(shutil, "copytree", copytree)
    status = mm.run("x-mismatch", "klt", None, 4, True, from_work=[first, second])
    assert sorted(saved_reads) == sorted(saved)
    assert reads_at_first_copy[0] == 0  # every comparison precedes the copies
    assert sorted(generated_reads) == sorted(work / name for name in names)  # the evidence writer's
    sources = {"nominal": second, "control": first}
    assert sorted(copied) == sorted((selected(d)[k].parent, selected(work)[k].parent) for k, d in sources.items())
    assert deleted == []
    assert {k: (selected(work)[k].parent / "klt.log").read_text() for k in KINDS} == {
        "nominal": "later nominal\n", "control": "earlier control\n"}
    assert opened == [selected(work)[kind]]
    assert_graded_and_stored(consumed, {"nominal": later["nominal"], "control": earlier["control"]})
    assert (work / name).read_bytes() == restaged(kind)
    assert status == 0
    collected = json.loads((work / "klt-batch-set.json").read_text())["requests"]
    assert [(r["request"], r["from"], r["job_ids"]) for r in collected] == [
        (requested(spelled, first, "control"), "earlier", ["klt-sim-earlier-control"]),
        (requested(respelled, second, "nominal"), "later", ["klt-sim-later-nominal"])]
    assert {c["kind"]: c["job_ids"] for c in evidence()["campaigns"]} == {
        "nominal": ["klt-sim-later-nominal"], "control": ["klt-sim-earlier-control"]}
    for k, d in enumerate((first, second)):
        assert (work / f"klt-batch-set-{k}.json").read_bytes() == (d / "klt-batch-set.json").read_bytes()


@pytest.mark.parametrize("respelled", [BARE, DOT_SLASH, ABSOLUTE], ids=["same-spelling", "dot-slash", "absolute"])
def test_a_retry_that_returns_no_report_leaves_the_earlier_complete_one_selected(tree, monkeypatch, respelled):
    """The nominal campaign is submitted again alone and the retry is lost: its envelope entry
    names no report. The earlier complete report stays the one graded and stored, however the
    retry's envelope spells the request path, and the collected envelope keeps one entry per
    campaign. Keyed by the path as spelled, a `./x` retry added a third entry, which was the one
    read for the campaign and hid the complete report (#2069)."""
    earlier = {k: campaign_report(k, f"klt-sim-earlier-{k}") for k in KINDS}
    first, _ = batch_set_dir("earlier", tree, earlier)
    second, _ = batch_set_dir("later", tree, {"nominal": None}, spelling=respelled)
    consumed = {}
    klt_stubbed(monkeypatch, None, consumed)
    work = work_dir(RUN_ID)
    copied, _ = track_output_copies(monkeypatch, work)

    assert mm.run("x-mismatch", "klt", None, 4, True, from_work=[first, second]) == 0

    assert_graded_and_stored(consumed, earlier)
    assert sorted(copied) == sorted((selected(first)[k].parent, selected(work)[k].parent) for k in KINDS)
    collected = json.loads((work / "klt-batch-set.json").read_text())["requests"]
    assert [(r["request"], r["from"], r["job_ids"]) for r in collected] == [
        (requested(BARE, first, k), "earlier", [f"klt-sim-earlier-{k}"]) for k in KINDS]


def test_a_retry_that_returns_no_report_leaves_the_earlier_incomplete_one_selected(tree, monkeypatch):
    """The nominal campaign did not simulate every sample, is submitted again alone, and the retry
    is lost. The earlier report is still the one graded and stored, with its job id and a yield
    report: the run FAILs on that report's own finding alone, where it used to drop the report
    and record a campaign that did not complete. The record states the rule that kept it (#2098)."""
    earlier = {"nominal": campaign_report("nominal", "klt-e-n", last="error"),
               "control": campaign_report("control", "klt-e-c")}
    first, _ = batch_set_dir("earlier", tree, earlier)
    second, _ = batch_set_dir("later", tree, {"nominal": None})
    consumed = {}
    klt_stubbed(monkeypatch, None, consumed)

    assert mm.run("x-mismatch", "klt", None, 4, True, from_work=[first, second]) == 1

    assert_graded_and_stored(consumed, earlier)
    recorded = evidence()
    assert recorded["status"] == "FAIL" and recorded["problems"] == [incomplete("nominal")]
    assert {c["kind"]: c["job_ids"] for c in recorded["campaigns"]} == {"nominal": ["klt-e-n"], "control": ["klt-e-c"]}
    assert [(y["receiver"], y["corner"]) for y in recorded["yields"]] == [("r", "tt")]
    assert "r-tt.yield.json" in stored()
    record = (tree / "records" / f"{RUN_ID}.md").read_text()
    assert ("a campaign takes its report from the last directory with a complete one (every sample simulated), "
            "or from the last with any report when none is complete") in record


# How a campaign's attempts rank, best first. A report with an errored sample (`incomplete`), one
# a draw short of its request and one a draw over it are incomplete all the same (#2102).
ATTEMPTS = {"complete": 0, "incomplete": 1, "short": 1, "excess": 1, "none": 2}


@pytest.mark.parametrize("later", ATTEMPTS)
@pytest.mark.parametrize("earlier", ATTEMPTS)
def test_a_campaign_keeps_its_best_attempt_and_the_later_of_two_equals(tree, monkeypatch, earlier, later):
    """The nominal campaign is attempted twice, each attempt returning a complete report, an
    incomplete one, or none. A complete report beats an incomplete one and any report beats none;
    the later attempt wins otherwise, so a retry that is no worse replaces the first (#2098). A
    report that does not hold the samples its request asks for is incomplete, every row of it
    simulated or not (#2102)."""
    def attempt(state, job_id):
        if state == "none":
            return None
        samples = REQUESTED["nominal"] + {"short": -1, "excess": 1}.get(state, 0)
        return campaign_report("nominal", job_id, samples=samples, last="error" if state == "incomplete" else None)

    first, _ = batch_set_dir("earlier", tree, {"nominal": attempt(earlier, "klt-e-n"),
                                               "control": campaign_report("control", "klt-e-c")})
    second, _ = batch_set_dir("later", tree, {"nominal": attempt(later, "klt-l-n")})
    klt_stubbed(monkeypatch, None, {})

    mm.run("x-mismatch", "klt", None, 4, True, from_work=[first, second])

    collected = json.loads((work_dir(RUN_ID) / "klt-batch-set.json").read_text())["requests"]
    kept = {Path(r["request"]).name: r["from"] for r in collected}
    best = "earlier" if ATTEMPTS[earlier] < ATTEMPTS[later] else "later"
    assert kept == {f"{STEM['nominal']}.request.json": best, f"{STEM['control']}.request.json": "earlier"}


def test_recovery_stores_the_envelope_used_for_job_ids(tree, monkeypatch):
    import run_mismatch

    reports = {k: campaign_report(k, f"original-{k}") for k in KINDS}
    finished, envelope = batch_set_dir("finished", tree, reports)
    source = finished / "klt-batch-set.json"
    original = envelope.encode() + b"\r\n"
    source.write_bytes(original)
    opened = track_opens(monkeypatch, {source}, original.replace(b"original-", b"replacement-"))
    klt_stubbed(monkeypatch, None, {})

    assert run_mismatch.main(["x-mismatch", "--from-work", str(finished)]) == 0

    assert {c["kind"]: c["job_ids"] for c in evidence()["campaigns"]} == {k: [f"original-{k}"] for k in KINDS}
    name = "klt-batch-set-0.json"
    assert (work_dir(RUN_ID) / name).read_bytes() == original
    assert stored()[name] == sha(original)
    assert opened == [source]


@pytest.mark.parametrize("record", [True, False], ids=["recorded", "no-write"])
@pytest.mark.parametrize("collected", [False, True], ids=["fresh-submission", "from-work"])
def test_stored_envelopes_are_the_ones_this_run_staged(tree, tmp_path, monkeypatch, collected, record):
    """The work copies of the envelopes and the klt transcript are replaced, and an unrelated numbered
    envelope appears, after the job ids are selected: the digests and member list still come from the
    staged bytes."""
    import run_mismatch

    reports = {k: campaign_report(k, f"original-{k}") for k in KINDS}
    args = ["x-mismatch"] + ([] if record else ["--no-write"])
    if collected:
        sources = []
        for name, newline in (("first", b"\r\n"), ("second", b"\n")):
            finished, envelope = batch_set_dir(name, tree, reports)
            (finished / "klt-batch-set.json").write_bytes(envelope.encode() + newline)
            (finished / "klt-stderr.txt").write_bytes(name.encode() + b" log" + newline)
            sources.append(finished)
        originals = {f"klt-batch-set-{k}.json": (d / "klt-batch-set.json").read_bytes()
                     for k, d in enumerate(sources)}
        args += ["--from-work", *map(str, sources)]
        envelope = None
        transcript = "--- first ---\nfirst log\n--- second ---\nsecond log\n"
    else:
        _, envelope = batch_set_dir(RUN_ID, tree, reports)
        originals = {}
        transcript = "submitted\nwaited\n"
    klt_stubbed(monkeypatch, envelope, {}, stderr="" if collected else transcript)
    work = work_dir(RUN_ID)
    staged = {}
    grade_and_record = mm._grade_and_record

    def replace_then_grade(*a, **kwargs):
        for name in ("klt-batch-set.json", "klt-stderr.txt", *originals):
            staged[name] = (work / name).read_bytes()
            (work / name).write_bytes(b'{"requests": []}')
        (work / "klt-batch-set-9.json").write_bytes(b'{"requests": []}')
        return grade_and_record(*a, **kwargs)

    monkeypatch.setattr(mm, "_grade_and_record", replace_then_grade)
    before = written(tree)

    assert run_mismatch.main(args) == 0

    combined = staged["klt-batch-set.json"]
    expected = tmp_path / "expected-klt-stderr.txt"
    expected.write_text(transcript)
    log = expected.read_bytes()
    assert staged == {"klt-batch-set.json": combined, "klt-stderr.txt": log, **originals}
    if collected:
        assert combined == (json.dumps(json.loads(combined), indent=2) + "\n").encode()
    else:
        assert combined == envelope.encode()
    if not record:
        assert written(tree) == before
        assert not (runner.WORK_DIR / ".stage").exists()
        return
    assert {c["kind"]: c["job_ids"] for c in evidence()["campaigns"]} == {k: [f"original-{k}"] for k in KINDS}
    for members in (evidence()["files"], stored()):
        assert {n: d for n, d in members.items() if n.startswith(("klt-batch-set", "klt-stderr"))} == {
            n: sha(raw) for n, raw in staged.items()}


def test_recovery_rejects_a_malformed_envelope_before_staging_it(tree, monkeypatch):
    reports = {k: campaign_report(k, f"job-{k}") for k in KINDS}
    finished, _ = batch_set_dir("finished", tree, reports)
    (finished / "klt-batch-set.json").write_bytes(b'{"requests": [')
    klt_stubbed(monkeypatch, None, {})

    with pytest.raises(json.JSONDecodeError):
        mm.run("x-mismatch", "klt", None, 4, True, from_work=[finished])
    assert not (work_dir(RUN_ID) / "klt-batch-set-0.json").exists()


@pytest.mark.parametrize("suffix", [".request.json", ".spice"])
def test_recovery_refuses_to_publish_a_replaced_work_input(tree, monkeypatch, capsys, suffix):
    import run_mismatch

    finished, _ = batch_set_dir("finished", tree, {k: campaign_report(k, f"job-{k}") for k in KINDS})
    klt_stubbed(monkeypatch, None, {})
    name = f"{STEM['nominal']}{suffix}"
    work = work_dir(RUN_ID)
    replacement = (finished / name).read_bytes() + b"\n"
    grade_and_record = mm._grade_and_record

    def replace_then_grade(*args, **kwargs):
        # Another writer replaces the work file after recovery compared the saved inputs.
        (work / name).write_bytes(replacement)
        return grade_and_record(*args, **kwargs)

    monkeypatch.setattr(mm, "_grade_and_record", replace_then_grade)
    before = written(tree)
    assert run_mismatch.main(["x-mismatch", "--from-work", str(finished)]) == 3
    assert f"{work}: {name} differs from what mc.json generates now" in capsys.readouterr().err
    assert written(tree) == before
    assert not (runner.WORK_DIR / ".stage").exists()


@pytest.mark.parametrize("saved_newline", ["\r\n", "\n"], ids=["matching-CRLF", "mismatched-LF"])
def test_recovery_compares_legacy_text_mode_request_bytes(tree, monkeypatch, capsys, saved_newline):
    import run_mismatch

    reports = {k: campaign_report(k, f"job-{k}") for k in KINDS}
    finished, _ = batch_set_dir("finished", tree, reports, request_newline=saved_newline)
    klt_stubbed(monkeypatch, None, {})
    monkeypatch.setattr(mm.os, "linesep", "\r\n")  # emulate the host that used CRLF for write_text

    status = run_mismatch.main(["x-mismatch", "--from-work", str(finished)])
    name = f"{STEM['nominal']}.request.json"
    if saved_newline == "\r\n":
        assert status == 0
        saved = (finished / name).read_bytes()
        assert (work_dir(RUN_ID) / name).read_bytes() == saved
        assert stored()[name] == sha(saved)
    else:
        assert status == 3
        assert f"{finished}: {name} differs from what mc.json generates now" in capsys.readouterr().err


@pytest.mark.parametrize("suffix", [".request.json", ".spice"])
def test_a_candidate_that_would_not_be_selected_is_still_compared_with_the_spec(tree, monkeypatch, suffix):
    """A later attempt whose control is incomplete loses to the earlier complete one, and its
    request and deck are byte-compared all the same: a difference stops the collection, before
    any output directory is copied (#977)."""
    first, _ = batch_set_dir("earlier", tree, {k: campaign_report(k, f"klt-sim-earlier-{k}") for k in KINDS})
    second, _ = batch_set_dir("later", tree, {
        k: campaign_report(k, f"klt-sim-later-{k}", last="error" if k == "control" else None) for k in KINDS})
    edited = second / f"{STEM['control']}{suffix}"
    edited.write_bytes(edited.read_bytes() + b"\n")
    klt_stubbed(monkeypatch, None, {})
    copied, _ = track_output_copies(monkeypatch, work_dir(RUN_ID))
    with pytest.raises(mm.MismatchError, match=re.escape(f"{edited.name} differs from what mc.json generates now")):
        mm.run("x-mismatch", "klt", None, 4, True, from_work=[first, second])
    assert copied == []


@pytest.mark.parametrize("collected", [False, True], ids=["submitted", "collected"])
def test_an_incomplete_selected_report_keeps_its_finding(tree, monkeypatch, collected):
    """A selected report that did not simulate every sample keeps its finding, on a submission
    and on a collection whose only candidate is incomplete: the run FAILs, states that finding
    alone, and keeps the report as the evidence."""
    reports = {k: campaign_report(k, f"klt-sim-{k}", last="error" if k == "control" else None) for k in KINDS}
    finished, envelope = batch_set_dir("unfinished" if collected else RUN_ID, tree, reports)
    consumed = {}
    klt_stubbed(monkeypatch, None if collected else envelope, consumed)
    assert mm.run("x-mismatch", "klt", None, 4, True,
                  from_work=[finished] if collected else None) == 1
    assert evidence()["status"] == "FAIL" and evidence()["problems"] == [incomplete("control")]
    assert consumed[f"{STEM['control']}.report.json"] == reports["control"]
    assert stored()[f"{STEM['control']}.report.json"] == sha(reports["control"])


@pytest.mark.parametrize("collected", [False, True], ids=["submitted", "collected"])
def test_a_malformed_selected_report_is_staged_before_parsing(tree, monkeypatch, collected):
    reports = {kind: campaign_report(kind, f"klt-sim-{kind}") for kind in KINDS}
    finished, envelope = batch_set_dir("truncated" if collected else RUN_ID, tree, reports)
    malformed = b'{\r\n  "corners": ['
    selected(finished)["control"].write_bytes(malformed)
    klt_stubbed(monkeypatch, None if collected else envelope, {})
    work = work_dir(RUN_ID)
    source = selected(work)["control"]
    opened = track_opens(monkeypatch, {source}, reads_only=True)

    with pytest.raises(json.JSONDecodeError):
        mm.run("x-mismatch", "klt", None, 4, True,
               from_work=[finished] if collected else None)

    assert opened == [source]
    assert (work / f"{STEM['control']}.report.json").read_bytes() == malformed


@pytest.mark.parametrize("earlier_complete", [True, False], ids=["loses", "selected"])
def test_a_collected_report_that_cannot_be_read_is_incomplete_and_surfaces_if_selected(tree, monkeypatch,
                                                                                       earlier_complete):
    """A later control report whose read fails loses to an earlier complete one. With no complete
    candidate it is the one selected, and the read error is raised rather than read again (#1331)."""
    first, _ = batch_set_dir("earlier", tree, {
        k: campaign_report(k, f"earlier-{k}", last=None if earlier_complete or k == "nominal" else "error")
        for k in KINDS})
    second, _ = batch_set_dir("later", tree, {k: campaign_report(k, f"later-{k}") for k in KINDS})
    unreadable = selected(second)["control"]
    real_read_bytes = Path.read_bytes
    failed = []

    def read_bytes(path):
        if path == unreadable and not failed:
            failed.append(path)
            raise PermissionError(f"cannot read {path}")
        return real_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    consumed = {}
    klt_stubbed(monkeypatch, None, consumed)
    if earlier_complete:
        assert mm.run("x-mismatch", "klt", None, 4, True, from_work=[first, second]) == 0
        assert consumed[f"{STEM['control']}.report.json"] == real_read_bytes(selected(first)["control"])
    else:
        with pytest.raises(PermissionError, match="cannot read"):
            mm.run("x-mismatch", "klt", None, 4, True, from_work=[first, second])
        assert consumed == {}
    assert failed == [unreadable]


# ---- a report holds the samples its request asked for (#2102) -------------------------------------

MISCOUNTS = pytest.mark.parametrize("extra", [-1, 1], ids=["one-short", "one-extra"])


@pytest.mark.parametrize("record", [True, False], ids=["recorded", "no-write"])
@pytest.mark.parametrize("collected", [False, True], ids=["submitted", "collected"])
@MISCOUNTS
@pytest.mark.parametrize("kind", KINDS)
def test_a_report_without_the_samples_its_request_asked_for_fails_the_run(tree, monkeypatch, capsys, kind, extra,
                                                                          collected, record):
    """One draw is missing from a campaign's report, or one too many is in it, and every row
    that is there simulated: `klt yield` grades such a report as sufficient, and the record
    header states the requested counts (400 draws, 50 for the control). The run states the count
    instead, on a submission and on a collection whose only candidate it is: exit 2 with nothing
    graded when it is not recorded; recorded, a FAIL stating that finding alone, with both
    reports graded and kept as the evidence."""
    samples = REQUESTED[kind] + extra
    reports = {k: campaign_report(k, f"klt-sim-{k}", samples=samples if k == kind else None) for k in KINDS}
    finished, envelope = batch_set_dir("finished" if collected else RUN_ID, tree, reports)
    consumed = {}
    klt_stubbed(monkeypatch, None if collected else envelope, consumed)
    before = written(tree)

    status = mm.run("x-mismatch", "klt", None, 4, record, from_work=[finished] if collected else None)

    finding = miscounted(kind, samples)
    assert f"BATCH ERROR: {finding}\n" in capsys.readouterr().out
    if not record:
        assert status == 2 and consumed == {} and written(tree) == before
        assert not (runner.WORK_DIR / ".stage").exists()
        return
    assert status == 1
    assert evidence()["status"] == "FAIL" and evidence()["problems"] == [finding]
    assert_graded_and_stored(consumed, reports)
    text = (tree / "records" / f"{RUN_ID}.md").read_text()
    assert "- **Status**: FAIL" in text and f"## Failures\n\n- {finding}\n" in text
    assert ml.lint_experiment(tree) == []


def test_a_miscounted_report_with_an_errored_sample_states_both_findings(tree, monkeypatch):
    """A control report a draw short whose last sample errored: the count and the errored sample
    are separate findings, the count first."""
    samples = REQUESTED["control"] - 1
    reports = {"nominal": campaign_report("nominal", "klt-sim-nominal"),
               "control": campaign_report("control", "klt-sim-control", samples=samples, last="error")}
    _, envelope = batch_set_dir(RUN_ID, tree, reports)
    klt_stubbed(monkeypatch, envelope, {})

    assert mm.run("x-mismatch", "klt", None, 4, True) == 1
    assert evidence()["problems"] == [miscounted("control", samples), incomplete("control")]


@MISCOUNTS
@pytest.mark.parametrize("kind", KINDS)
def test_a_retry_with_another_sample_count_does_not_replace_the_full_report(tree, monkeypatch, kind, extra):
    """A campaign's first attempt returned every sample its request asks for; it is submitted
    again alone and the retry's report is a draw short, or a draw over, every row of it
    simulated. The full report stays the one graded and stored and the run passes. Ranked by the
    status of its rows alone, the retry was as complete as the first, replaced it as the later of
    two equals and was graded as the whole campaign."""
    earlier = {k: campaign_report(k, f"klt-sim-earlier-{k}") for k in KINDS}
    first, _ = batch_set_dir("earlier", tree, earlier)
    retry = campaign_report(kind, f"klt-sim-later-{kind}", samples=REQUESTED[kind] + extra)
    second, _ = batch_set_dir("later", tree, {kind: retry})
    consumed = {}
    klt_stubbed(monkeypatch, None, consumed)

    assert mm.run("x-mismatch", "klt", None, 4, True, from_work=[first, second]) == 0

    assert_graded_and_stored(consumed, earlier)
    assert evidence()["status"] == "PASS" and evidence()["problems"] == []
    collected = json.loads((work_dir(RUN_ID) / "klt-batch-set.json").read_text())["requests"]
    assert sorted((r["from"], r["complete"], *r["job_ids"]) for r in collected) == sorted(
        ("earlier", True, f"klt-sim-earlier-{k}") for k in KINDS)


def submit_committed_experiment(name, tmp_path, monkeypatch, *, short=None, off=None):
    """`name`, a committed experiment, submitted `--no-write` over every corner it declares, the
    fleet and `klt yield` standing in. Each report holds the draws its request asks for, less one
    in the last report of kind `short`. Each yield report passes every measurement the limits
    name, both legs accounting for the counts `mc.json` requests; `off`, a `(leg, extra)`, puts
    the last measurement's `leg` of the last (receiver, corner) `extra` samples off its request.
    Returns `(exit status, spec, {stem: samples asked for}, {stem: samples drawn})`."""
    spec = mm.load_spec(SIM / name)
    mc = spec["monte_carlo"]
    monkeypatch.setattr(mx, "SIM_DIR", SIM)
    monkeypatch.setattr(runner, "WORK_DIR", tmp_path)
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RUN_ID)
    monkeypatch.setattr(runner, "check_env_with_sections",
                        lambda matrix: (dict(ENV), [c["process"] for c in spec["corners"]]))
    asked, drawn = {}, {}
    last_pair = f"{spec['receivers'][-1]['id']}-{spec['corners'][-1]['id']}.samples.json"

    def klt(cmd, cwd, env=None):
        out = "{}"
        if cmd[1] == "sim":
            requests = [arg for arg in cmd if arg.endswith(mm.REQUEST_SUFFIX)]
            lost = [arg for arg in requests if short and arg.endswith(f"-{short}{mm.REQUEST_SUFFIX}")][-1:]
            entries = []
            for arg in requests:
                stem = arg.removesuffix(mm.REQUEST_SUFFIX)
                asked[stem] = json.loads((cwd / arg).read_text())["monte_carlo"]["n"]
                drawn[stem] = asked[stem] - (arg in lost)
                report = f"out/{stem}.request/report.json"
                (cwd / report).parent.mkdir(parents=True)
                (cwd / report).write_bytes(campaign_report(stem.rsplit("-", 1)[-1], f"klt-sim-{stem}",
                                                           samples=drawn[stem]))
                entries.append({"request": arg, "report": report, "job_ids": [f"klt-sim-{stem}"]})
            out = json.dumps({"requests": entries})
        elif cmd[1] == "yield":
            limits = json.loads((cwd / cmd[cmd.index("--limits") + 1]).read_text())
            counts = [{"nominal": mc["n"], "negative-control": mc["n_control"]} for _ in limits["measurements"]]
            if off and cmd[2] == last_pair:
                counts[-1][off[0]] += off[1]
            out = json.dumps({"status": "pass", "measurements": [
                ymeas(m, n=held["nominal"], negative_control=ycontrol(n=held["negative-control"]))
                for m, held in zip(limits["measurements"], counts)]})
        return CompletedProcess(cmd, 0, out, "")

    monkeypatch.setattr(mm, "_run", klt)

    return mm.run(name, "klt", None, 4, False), spec, asked, drawn


@pytest.mark.parametrize("short", [None, *KINDS], ids=["complete", "short-nominal", "short-control"])
@pytest.mark.parametrize("name", EXPERIMENTS)
def test_every_committed_experiment_counts_the_samples_its_requests_ask_for(name, short, tmp_path, monkeypatch,
                                                                            capsys):
    """Each committed experiment over every corner it declares, the fleet and `klt yield` standing
    in: every staged request asks for the count its `mc.json` configures for its kind; a
    submission whose reports hold those counts passes; one whose last nominal (or control) report
    is a draw short exits 2, naming that campaign and the two counts."""
    status, spec, asked, drawn = submit_committed_experiment(name, tmp_path, monkeypatch, short=short)

    mc = spec["monte_carlo"]
    assert asked == {mm.campaign_stem(r["id"], c["id"], k): mc[key] for r in spec["receivers"]
                     for c in spec["corners"] for k, key in zip(KINDS, ("n", "n_control"))}
    findings = [f"{stem}: report has {drawn[stem]} Monte Carlo samples, request asked for {n}"
                for stem, n in asked.items() if drawn[stem] != n]
    out = capsys.readouterr().out
    if short is None:
        assert status == 0 and findings == [] and "BATCH ERROR" not in out
        assert "status PASS; problems: 0\n" in out
    else:
        assert status == 2 and len(findings) == 1 and f"BATCH ERROR: {findings[0]}\n" in out


# ---- each leg of a yield measurement accounts for the samples its request asked for (#2128) -------

@pytest.mark.parametrize("record", [True, False], ids=["recorded", "no-write"])
@pytest.mark.parametrize("collected", [False, True], ids=["submitted", "collected"])
@MISCOUNTS
@BOTH_LEGS
def test_a_yield_leg_without_the_samples_its_request_asked_for_fails_the_run(tree, monkeypatch, capsys, leg,
                                                                             requested, extra, collected, record):
    """Both reports hold every draw their requests ask for, each simulated on the host the
    envelope names, so the batch checks find nothing. One reading of `vth` is missing from a
    leg, or one too many is in it, and `klt yield` passes the measurement with a sufficient
    sample size. The run is graded and is a FAIL on that finding alone (exit 1), on a submission
    and on a collection. Recorded, the FAIL record states it and keeps both reports and the
    yield report as the evidence, the digest as klt reported it, and the stored record lints
    clean; unrecorded, nothing is written."""
    total = requested + extra
    yld = {"status": "pass", "measurements": [leg_counts(leg, n=total), ymeas("lvl", negative_control=None)]}
    reports = {k: campaign_report(k, f"klt-sim-{k}") for k in KINDS}
    finished, envelope = batch_set_dir("finished" if collected else RUN_ID, tree, reports)
    consumed = {}
    klt_stubbed(monkeypatch, None if collected else envelope, consumed, yld=yld)
    before = written(tree)

    status = mm.run("x-mismatch", "klt", None, 4, record, from_work=[finished] if collected else None)

    finding = f"r-tt: {miscount(leg, total, requested)}"
    out = capsys.readouterr().out
    assert status == 1 and "BATCH ERROR" not in out
    assert f"  {'r-tt':<16} yield status pass; problems 1\nstatus FAIL; problems: 1\n  - {finding}\n" in out
    assert consumed == {f"{STEM[k]}.report.json": raw for k, raw in reports.items()}
    if not record:
        assert written(tree) == before and not (runner.WORK_DIR / ".stage").exists()
        return
    assert evidence()["status"] == "FAIL" and evidence()["problems"] == [finding]
    assert_graded_and_stored(consumed, reports)
    row, = evidence()["yields"]
    spec = synth_spec()
    assert row["yield_status"] == "pass"
    assert row["measurements"] == mm.grade(spec["receivers"][0], yld, spec["monte_carlo"])[0]
    assert row["measurements"]["vth"]["n"] == (total if leg == "nominal" else REQUESTED["nominal"])
    assert stored()[row["yield"]] == sha((json.dumps(yld, indent=2) + "\n").encode())
    text = (tree / "records" / f"{RUN_ID}.md").read_text()
    assert "- **Status**: FAIL" in text and f"## Failures\n\n- {finding}\n" in text
    assert ml.lint_experiment(tree) == []


def test_a_report_a_draw_short_and_the_yield_over_it_are_separate_findings(tree, monkeypatch):
    """The last draw is gone whole from the nominal report, and the yield klt derives from the
    399 left accounts for 399 samples of each measurement. A recorded run states the report's
    count, then the count of each measurement's leg as it grades the pair."""
    samples = REQUESTED["nominal"] - 1
    reports = {"nominal": campaign_report("nominal", "klt-sim-nominal", samples=samples),
               "control": campaign_report("control", "klt-sim-control")}
    _, envelope = batch_set_dir(RUN_ID, tree, reports)
    yld = {"status": "pass", "measurements": [ymeas("vth", n=samples), ymeas("lvl", n=samples, negative_control=None)]}
    klt_stubbed(monkeypatch, envelope, {}, yld=yld)

    assert mm.run("x-mismatch", "klt", None, 4, True) == 1
    assert evidence()["problems"] == [
        miscounted("nominal", samples),
        *(f"r-tt: {miscount('nominal', samples, REQUESTED['nominal'], name)}" for name in ("vth", "lvl"))]


@MISCOUNTS
@pytest.mark.parametrize(("leg", "key"), [("nominal", "n"), ("negative-control", "n_control")],
                         ids=["nominal", "negative-control"])
@pytest.mark.parametrize("name", EXPERIMENTS)
def test_every_committed_experiment_fails_a_yield_leg_that_miscounts_its_request(name, leg, key, extra, tmp_path,
                                                                                 monkeypatch, capsys):
    """Each committed experiment as above with every report complete, so nothing stops the run
    before grading: one measurement of one (receiver, corner) whose yield report accounts for a
    sample too few, or one too many, in one leg fails the run on that finding alone (exit 1),
    held to the count `mc.json` configures for the leg. Every other pair is graded as before."""
    status, spec, asked, drawn = submit_committed_experiment(name, tmp_path, monkeypatch, off=(leg, extra))

    rcv, corner = spec["receivers"][-1], spec["corners"][-1]
    requested = spec["monte_carlo"][key]
    finding = f"{rcv['id']}-{corner['id']}: {miscount(leg, requested + extra, requested, list(rcv['limits'])[-1])}"
    out = capsys.readouterr().out
    pairs = len(spec["receivers"]) * len(spec["corners"])
    assert asked == drawn and "BATCH ERROR" not in out
    assert out.count("; problems 0\n") == pairs - 1 and out.count("yield status pass; problems 1\n") == 1
    assert status == 1 and out.endswith(f"status FAIL; problems: 1\n  - {finding}\n")


DIFF_TT = {k: mm.campaign_stem("diff", "tt", k) for k in KINDS}


def readings(report):
    """How many readings of each measurement the draws of the klt report at `report` hold."""
    return Counter(m["name"] for row in json.loads(report.read_text())["corners"] for m in row["measurements"])


def replay_committed_diff_tt(tmp_path, monkeypatch, edit):
    """A scratch copy of the recorded differential campaign's `tt` batch-set, `edit(kind, report)`
    applied to each of its two reports, collected with `--corner tt --from-work --no-write` under
    a stubbed klt. `yield-samples` and `yield` stand in as klt 0.10.18 behaves on these reports:
    the committed yield report, each measurement's `n` and its control's `n` the readings of it
    the staged nominal and control reports hold (as committed, 400 and 50 of each). Returns
    `(exit status, the sample sets handed to klt yield, {kind: the samples its request asks for})`."""
    import run_mismatch

    source = tmp_path / "finished"
    (source / "out").mkdir(parents=True)
    for name in ("klt-batch-set.json", "klt-stderr.txt",
                 *(f"{stem}{suffix}" for stem in DIFF_TT.values() for suffix in (".spice", mm.REQUEST_SUFFIX))):
        shutil.copy(DIFF_CAMPAIGN / name, source / name)
    requested = {}
    for k, stem in DIFF_TT.items():
        requested[k] = json.loads((source / f"{stem}{mm.REQUEST_SUFFIX}").read_text())["monte_carlo"]["n"]
        report = json.loads((DIFF_CAMPAIGN / f"{stem}{mm.REPORT_SUFFIX}").read_text())
        assert len(report["corners"]) == requested[k]
        edit(k, report)
        staged = source / "out" / f"{stem}.request" / "report.json"
        staged.parent.mkdir()
        staged.write_text(json.dumps(report))
    monkeypatch.setattr(mx, "SIM_DIR", SIM)
    monkeypatch.setattr(runner, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RUN_ID)
    monkeypatch.setattr(runner, "check_env_with_sections", lambda matrix: (dict(ENV), ["tt_mm"]))
    graded = []

    def klt(cmd, cwd, env=None):
        assert cmd[1] != "sim", "a collection resubmitted a request"
        out = "{}"
        if cmd[1] == "yield-samples":
            out = json.dumps({"readings": {"nominal": readings(cwd / cmd[2]),
                                           "control": readings(cwd / cmd[cmd.index("--negative-control") + 1])}})
        elif cmd[1] == "yield":
            graded.append(cmd[2])
            held = json.loads((cwd / cmd[2]).read_text())["readings"]
            yld = json.loads((DIFF_CAMPAIGN / "diff-tt.yield.json").read_text())
            for m in yld["measurements"]:
                m["n"], m["negative_control"]["n"] = held["nominal"][m["name"]], held["control"][m["name"]]
            out = json.dumps(yld)
        return CompletedProcess(cmd, 0, out, "")

    monkeypatch.setattr(mm, "_run", klt)

    status = run_mismatch.main(["diff-receiver-mismatch", "--corner", "tt", "--from-work", str(source), "--no-write"])
    return status, graded, requested


@pytest.mark.parametrize("kind", [None, *KINDS], ids=["as-committed", "nominal-sample-removed", "control-sample-removed"])
def test_the_committed_diff_campaign_is_not_collected_with_a_sample_removed(tmp_path, monkeypatch, capsys, kind):
    """The replay of #2102 on committed evidence: a scratch copy of the recorded differential
    campaign's `tt` batch-set, collected with `--corner tt --from-work --no-write`. As committed
    it is collected and graded; with the last sample deleted from the nominal report (399 of 400)
    or from the control (49 of 50), the four fleet hosts and everything else intact, the run exits
    2 naming the count, where it used to grade the report as the whole campaign."""
    def remove_last_sample(k, report):
        if k == kind:
            del report["corners"][-1]

    status, graded, requested = replay_committed_diff_tt(tmp_path, monkeypatch, remove_last_sample)

    out = capsys.readouterr().out
    if kind is None:
        assert status == 0 and graded == ["diff-tt.samples.json"] and "status PASS; problems: 0" in out
        assert "BATCH ERROR" not in out
    else:
        assert status == 2 and graded == []
        assert (f"BATCH ERROR: {DIFF_TT[kind]}: report has {requested[kind] - 1} Monte Carlo samples, "
                f"request asked for {requested[kind]}\n") in out


@MISCOUNTS
@pytest.mark.parametrize(("kind", "leg"), [("nominal", "nominal"), ("control", "negative-control")],
                         ids=["nominal", "control"])
def test_the_committed_diff_campaign_is_not_a_pass_with_a_reading_removed_or_repeated(tmp_path, monkeypatch, capsys,
                                                                                      kind, leg, extra):
    """The replay of #2128 on the same committed evidence: one `vth_cm0p80_v` reading deleted from
    the last draw of the nominal report (399 readings in 400 draws) or of the control (49 in 50),
    or repeated in it, every draw, the four fleet hosts and the envelope's job ids intact. The
    batch checks find nothing and `klt yield` passes the measurement as sufficient. The run is
    graded and exits 1 naming the measurement, the leg and both counts, where it used to print
    `status PASS; problems: 0` and exit 0."""
    def edit(k, report):
        if k != kind:
            return
        last = report["corners"][-1]["measurements"]
        assert last[0]["name"] == "vth_cm0p80_v"
        if extra < 0:
            del last[0]
        else:
            last.append(dict(last[0]))

    status, graded, requested = replay_committed_diff_tt(tmp_path, monkeypatch, edit)

    finding = f"diff-tt: {miscount(leg, requested[kind] + extra, requested[kind], 'vth_cm0p80_v')}"
    out = capsys.readouterr().out
    assert status == 1 and graded == ["diff-tt.samples.json"] and "BATCH ERROR" not in out
    assert out.endswith(f"  {'diff-tt':<16} yield status pass; problems 1\nstatus FAIL; problems: 1\n  - {finding}\n")


@pytest.mark.parametrize("position", range(4))
def test_the_committed_diff_campaign_is_not_collected_with_a_host_removed(tmp_path, monkeypatch, capsys, position):
    """The replay of #2120 on the same committed evidence: one of the nominal report's four fleet
    hosts deleted whole, every sample and the four job ids in the batch envelope intact. The run
    exits 2 naming both id lists, where it used to go on to grade the report."""
    jobs = []

    def remove_host(k, report):
        if k == "nominal":
            fleet = report["environment"]["remote"]["fleet"]
            jobs.extend(host["job_id"] for host in fleet)
            del fleet[position]

    status, graded, _ = replay_committed_diff_tt(tmp_path, monkeypatch, remove_host)

    left = jobs[:position] + jobs[position + 1:]
    assert len(jobs) == 4 and status == 2 and graded == []
    assert (f"BATCH ERROR: {DIFF_TT['nominal']}: the report's hosts carry batch job ids {left!r}, the batch "
            f"envelope names {jobs!r}\n") in capsys.readouterr().out


# ---- every host of a sharded report is checked (#2093) ------------------------------------------

FLEET_JOBS = [f"klt-sim-nominal-{host}" for host in range(4)]


def on_four_hosts(raw, edit):
    """`raw`, a one-job campaign report, as klt reports the same run sharded over four hosts: the
    job's entry moves, once per host, under `environment.remote.fleet`, which `edit` then changes
    in place."""
    report = json.loads(raw)
    job = report["environment"]["remote"]
    fleet = [{**job, "job_id": job_id} for job_id in FLEET_JOBS]
    edit(fleet)
    report["environment"]["remote"] = {"fleet": fleet, "max_concurrent_jobs": 2}
    return json.dumps(report, indent=2).replace("\n", "\r\n").encode()


def intact(fleet):
    pass


def host_replaced_with_null(fleet):
    fleet[3] = None


def host_without_job_id(fleet):
    del fleet[3]["job_id"]


NO_JOB_ID = f"{STEM['nominal']}: the report does not carry a batch job id for every host"
NOT_STAGED = (f"{STEM['nominal']}: models_staged is False; the fleet image's PDK (['open_pdks old']) would "
              "have run, not the pinned one")


def sharded_nominal(tree, edit, collected, *, samples=None):
    """A finished batch-set whose nominal campaign ran on four hosts, `edit` applied to the fleet
    its report lists. The envelope klt printed is untouched: it names all four jobs. Returns
    `(directory, envelope, {kind: report bytes})`."""
    nominal = campaign_report("nominal", "klt-sim-nominal", samples=samples)
    reports = {"nominal": on_four_hosts(nominal, edit), "control": campaign_report("control", "klt-sim-control")}
    d, envelope = batch_set_dir("sharded" if collected else RUN_ID, tree, reports,
                                envelope_jobs={"nominal": FLEET_JOBS})
    return d, envelope, reports


@pytest.mark.parametrize("collected", [False, True], ids=["submitted", "collected"])
def test_a_sharded_report_with_every_host_intact_passes(tree, monkeypatch, collected):
    finished, envelope, reports = sharded_nominal(tree, intact, collected)
    consumed = {}
    klt_stubbed(monkeypatch, None if collected else envelope, consumed)
    assert mm.run("x-mismatch", "klt", None, 4, True, from_work=[finished] if collected else None) == 0
    assert evidence()["status"] == "PASS" and evidence()["problems"] == []
    nominal = next(c for c in evidence()["campaigns"] if c["kind"] == "nominal")
    assert nominal["job_ids"] == FLEET_JOBS == nominal["exec_pdk"]["job_ids"]
    assert nominal["exec_pdk"]["models_staged"] is True
    assert_graded_and_stored(consumed, reports)


@pytest.mark.parametrize(("edit", "findings"), [(host_replaced_with_null, [NOT_STAGED, NO_JOB_ID]),
                                                (host_without_job_id, [NO_JOB_ID])],
                         ids=["host-null", "host-without-job-id"])
@pytest.mark.parametrize("collected", [False, True], ids=["submitted", "collected"])
def test_a_sharded_report_missing_one_host_is_recorded_as_fail(tree, monkeypatch, collected, edit, findings):
    """One of a report's four hosts is `null`, or carries no `job_id`, while the batch envelope
    still names four jobs: the three hosts left do not make the report a PASS. The run FAILs on
    that report alone, keeps its bytes as the evidence and keeps the envelope's four ids beside
    the empty list the report supports."""
    finished, envelope, reports = sharded_nominal(tree, edit, collected)
    consumed = {}
    klt_stubbed(monkeypatch, None if collected else envelope, consumed)
    assert mm.run("x-mismatch", "klt", None, 4, True, from_work=[finished] if collected else None) == 1
    assert evidence()["status"] == "FAIL" and evidence()["problems"] == findings
    nominal, control = (next(c for c in evidence()["campaigns"] if c["kind"] == kind) for kind in KINDS)
    assert nominal["job_ids"] == FLEET_JOBS and nominal["exec_pdk"]["job_ids"] == []
    assert nominal["exec_pdk"]["models_staged"] is (edit is host_without_job_id)
    assert control["exec_pdk"]["job_ids"] == ["klt-sim-control"] and control["exec_pdk"]["models_staged"] is True
    assert_graded_and_stored(consumed, reports)
    assert "- **Status**: FAIL" in (tree / "records" / f"{RUN_ID}.md").read_text()


def test_a_sharded_report_missing_a_sample_and_a_job_id_records_both_findings(tree, monkeypatch):
    samples = REQUESTED["nominal"] - 1
    _, envelope, reports = sharded_nominal(tree, host_without_job_id, collected=False, samples=samples)
    consumed = {}
    klt_stubbed(monkeypatch, envelope, consumed)

    assert mm.run("x-mismatch", "klt", None, 4, True) == 1
    assert evidence()["problems"] == [miscounted("nominal", samples), NO_JOB_ID]
    assert_graded_and_stored(consumed, reports)


@pytest.mark.parametrize("edit", [host_replaced_with_null, host_without_job_id],
                         ids=["host-null", "host-without-job-id"])
@pytest.mark.parametrize("collected", [False, True], ids=["submitted", "collected"])
def test_a_sharded_report_missing_one_host_stops_an_unrecorded_run(tree, monkeypatch, capsys, collected, edit):
    """The same two reports under `--no-write`: the run stops at the batch check (exit 2), before
    anything is graded, and records nothing."""
    finished, envelope, _ = sharded_nominal(tree, edit, collected)
    committed = written(tree)
    consumed = {}
    klt_stubbed(monkeypatch, None if collected else envelope, consumed)
    assert mm.run("x-mismatch", "klt", None, 4, False, from_work=[finished] if collected else None) == 2
    out = capsys.readouterr().out
    assert "BATCH ERROR: " in out and NO_JOB_ID in out
    assert consumed == {} and written(tree) == committed


# ---- a report's hosts are the jobs the batch envelope names (#2120) ------------------------------

def host_removed(fleet):
    del fleet[3]


HOST_REMOVED = (f"{STEM['nominal']}: the report's hosts carry batch job ids {FLEET_JOBS[:3]!r}, the batch "
                f"envelope names {FLEET_JOBS!r}")


def staged_evidence():
    """`(directory, {member: bytes})` of the evidence the run staged for the store, less its
    manifest: what `campaigns/<id>/` holds for a record that commits its evidence."""
    stage = runner.WORK_DIR / ".stage" / "x-mismatch" / RUN_ID
    return stage, {p.name: p.read_bytes() for p in stage.iterdir() if p.name != "evidence.json"}


@pytest.mark.parametrize("collected", [False, True], ids=["submitted", "collected"])
def test_a_sharded_report_with_a_host_removed_is_recorded_as_fail(tree, monkeypatch, capsys, collected):
    """One of a report's four hosts is deleted whole while the batch envelope still names four
    jobs. Every host the report lists staged the models and carries an id, so `exec_pdk` finds
    nothing: the envelope's fourth job is the finding. The run FAILs on that report alone, keeps
    its bytes as the evidence and keeps the envelope's four ids beside the three the report
    supports. The stored record lints clean, and the lint's re-derivation (`derive`), handed the
    evidence the run staged, arrives at the run's own failing criterion: the two apply one rule."""
    finished, envelope, reports = sharded_nominal(tree, host_removed, collected)
    consumed = {}
    klt_stubbed(monkeypatch, None if collected else envelope, consumed)
    assert mm.run("x-mismatch", "klt", None, 4, True, from_work=[finished] if collected else None) == 1
    assert f"BATCH ERROR: {HOST_REMOVED}\n" in capsys.readouterr().out
    assert evidence()["status"] == "FAIL" and evidence()["problems"] == [HOST_REMOVED]
    nominal, control = (next(c for c in evidence()["campaigns"] if c["kind"] == kind) for kind in KINDS)
    assert nominal["job_ids"] == FLEET_JOBS and nominal["exec_pdk"]["job_ids"] == FLEET_JOBS[:3]
    assert nominal["exec_pdk"]["models_staged"] is True
    assert control["job_ids"] == ["klt-sim-control"] == control["exec_pdk"]["job_ids"]
    assert_graded_and_stored(consumed, reports)
    assert "- **Status**: FAIL" in (tree / "records" / f"{RUN_ID}.md").read_text()
    assert ml.lint_experiment(tree) == []
    # the criteria only: the stubbed klt output is not structurally a committed campaign's
    stage, members = staged_evidence()
    failing, _ = ml.derive(stage, RUN_ID, evidence(), members)
    assert failing == [HOST_REMOVED]


@pytest.mark.parametrize("collected", [False, True], ids=["submitted", "collected"])
def test_a_sharded_report_with_a_host_removed_stops_an_unrecorded_run(tree, monkeypatch, capsys, collected):
    """The same report under `--no-write`: the run stops at the batch check (exit 2), before
    anything is graded, and records nothing."""
    finished, envelope, _ = sharded_nominal(tree, host_removed, collected)
    committed = written(tree)
    consumed = {}
    klt_stubbed(monkeypatch, None if collected else envelope, consumed)
    assert mm.run("x-mismatch", "klt", None, 4, False, from_work=[finished] if collected else None) == 2
    assert f"BATCH ERROR: {HOST_REMOVED}\n" in capsys.readouterr().out
    assert consumed == {} and written(tree) == committed


# ---- the submitting host's library is the pinned one, or nothing is staged (#2113) ---------------

EDITED_LIBRARY = PINNED_LIBRARY + b"\n* scratch test comment\n"


@pytest.fixture
def installed(tree, tmp_path, monkeypatch):
    """`tree` preflighted by the real PDK check in place of the stub: a fake `~/.ciel/sky130A` at
    the pinned revision holds the synthetic library the tree's matrix pins (`install_pinned_pdk`).
    Returns the installed model library's path."""
    monkeypatch.setattr(runner, "check_env_with_sections", REAL_CHECK_ENV)
    return install_pinned_pdk(tmp_path / "home", tree.parent, monkeypatch)


def campaign_run(tree, monkeypatch, collected, record, reports_sha256):
    """`run_mismatch.py x-mismatch` as `RUN_ID`, recorded or `--no-write`: a submission, or the
    `--from-work` collection of a finished batch-set. Either way both campaign reports are complete
    and carry `reports_sha256` as their models library digest. Returns the exit code."""
    import run_mismatch

    args = ["x-mismatch"] if record else ["x-mismatch", "--no-write"]
    if collected:
        finished, _ = batch_set_dir(FINISHED, tree, {kind: campaign_report(kind, f"klt-sim-{STEM[kind]}",
                                                                           lib_sha256=reports_sha256)
                                                     for kind in KINDS})
        args += ["--from-work", str(finished)]
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RUN_ID)
    return run_mismatch.main(args)


@pytest.mark.parametrize("record", [False, True], ids=["no-write", "recorded"])
@pytest.mark.parametrize("collected", [False, True], ids=["submission", "from-work"])
def test_a_library_with_a_comment_added_is_refused_before_anything_is_staged(installed, tree, monkeypatch, capsys,
                                                                            collected, record):
    """The installed library gains one comment line: its revision stamp and every section are the
    pinned ones, its digest is not. A submission and a `--from-work` collection, recorded or
    `--no-write`, exit 3 naming the measured digest before a work directory exists: no klt verb
    runs, and no record, manifest or staged file is written. The batch-set offered for collection
    carries the edited library's digest in both reports -- the local file and the reports agreeing
    with each other and not with the pin, which was graded PASS and recorded under that digest."""
    installed.write_bytes(EDITED_LIBRARY)
    digest = sha(EDITED_LIBRARY)
    monkeypatch.setattr(mm, "_run", lambda *a, **k: pytest.fail("a klt verb ran for a library that is not pinned"))
    before = written(tree)
    assert campaign_run(tree, monkeypatch, collected, record, digest) == 3
    assert capsys.readouterr().err == ("error: installed PDK differs from the pin in sim/corners.json "
                                       f"(open_pdks {PINS['open_pdks_commit']}, lib sha {digest})\n")
    assert written(tree) == before
    assert not work_dir(RUN_ID).exists() and not (runner.WORK_DIR / ".stage").exists()


@pytest.mark.parametrize("record", [False, True], ids=["no-write", "recorded"])
@pytest.mark.parametrize("collected", [False, True], ids=["submission", "from-work"])
@pytest.mark.parametrize("reports", ["pinned", "edited"])
def test_a_pinned_host_holds_the_reports_to_the_identity_it_records(installed, tree, monkeypatch, capsys,
                                                                   reports, collected, record):
    """On the pinned library the preflight's identity -- the matrix's PDK name and library path,
    the pinned revision, the digest measured from the installed file -- is the one the reports are
    held to and the one a record carries. Reports of the pinned library pass. Reports of the edited
    one are still the execution-host finding, naming both digests: a BATCH ERROR exit 2 unrecorded,
    a FAIL record otherwise, and that record's own identity stays the pinned one."""
    pinned = sha(PINNED_LIBRARY)
    executed = pinned if reports == "pinned" else sha(EDITED_LIBRARY)
    stub_klt(monkeypatch, lib_sha256=executed)
    status = campaign_run(tree, monkeypatch, collected, record, executed)
    out = capsys.readouterr().out
    findings = [f"{STEM[kind]}: models library sha256 {executed} != pinned {pinned}" for kind in KINDS
                if reports == "edited"]
    if findings:
        assert status == (1 if record else 2) and f"BATCH ERROR: {'; '.join(findings)}\n" in out
    else:
        assert status == 0 and "BATCH ERROR" not in out and "status PASS; problems: 0\n" in out
    assert (tree / "records" / f"{RUN_ID}.md").exists() is record
    if record:
        recorded = evidence()
        assert recorded["status"] == ("FAIL" if findings else "PASS") and recorded["problems"] == findings
        assert recorded["pdk"] == {"name": "sky130A", "open_pdks_commit": PINS["open_pdks_commit"],
                                   "lib_sha256": pinned, "lib": "libs.tech/ngspice/sky130.lib.spice"}
        assert [c["exec_pdk"]["models_lib_sha256"] for c in recorded["campaigns"]] == [executed] * 2
        assert f"model library sha256 `{pinned}`" in (tree / "records" / f"{RUN_ID}.md").read_text()
