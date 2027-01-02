"""Artifact-store evidence path: fail-closed preflight, store failures, manifest records, manifest lint.

`klt artifact put` and the broker are always stubbed (conftest.py); nothing here reaches a store.
"""

import argparse
import errno
import hashlib
import json
import re
import subprocess
import sys
from functools import partial
from pathlib import Path

import pytest

import run_corners
from conftest import fake_put_files, publish_during_upload, render_manifest, track_calls, track_opens
from harness import artifact_manifest as am, evidence_lint as lint, evidence_store as es, matrix as mx, runner
from harness.integrity import sha256_file
from test_harness import MATRIX, TB, sandbox, stub_klt  # noqa: F401  (fixtures)

REPO = Path(__file__).resolve().parents[2]
REAL_PREFLIGHT = es.preflight
REAL_PUT_FILES = es.put_files


# ---- preflight: every failure mode fails closed, before simulating ----------------------------

def test_preflight_broker_unset(monkeypatch):
    monkeypatch.delenv(es.BROKER_ENV, raising=False)
    with pytest.raises(es.StoreUnavailable, match="KLT_ARTIFACT_BROKER"):
        REAL_PREFLIGHT()


def test_preflight_klt_missing(monkeypatch):
    monkeypatch.setenv(es.BROKER_ENV, "http://127.0.0.1:9")
    monkeypatch.setattr(es.shutil, "which", lambda n: None)
    with pytest.raises(es.StoreUnavailable, match="klt not found"):
        REAL_PREFLIGHT()


#: The usage of `klt artifact put --help`, abridged: klayout-tools 0.10.0, and 0.10.1, which added `--name-prefix`.
PUT_USAGE_0_10_0 = "usage: klt artifact put [-h] [--manifest PATH] [--kind {evidence}] [--name NAME] FILE [FILE ...]\n"
PUT_USAGE_0_10_1 = ("usage: klt artifact put [-h] [--manifest PATH] [--kind {evidence}] [--name NAME]\n"
                    "                        [--name-prefix PREFIX] [--name-root DIR] FILE [FILE ...]\n")


@pytest.mark.parametrize("returncode,stdout,stderr", [(2, "", "invalid choice"), (0, PUT_USAGE_0_10_0, "")],
                         ids=["no-put-verb", "put-without-name-prefix"])
def test_preflight_refuses_a_klt_that_cannot_name_the_files_of_one_put(monkeypatch, returncode, stdout, stderr):
    """A klt older than 0.10.1 is refused before anything is simulated: it has no `artifact put`
    at all, or one that takes `--name` for a single file only."""
    monkeypatch.setenv(es.BROKER_ENV, "http://127.0.0.1:9")
    monkeypatch.setattr(es.shutil, "which", lambda n: "/bin/klt")
    monkeypatch.setattr(es.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, returncode, stdout, stderr))
    with pytest.raises(es.StoreUnavailable, match="no `artifact put --name-prefix`.*0.10.1 or later"):
        REAL_PREFLIGHT()


def test_preflight_broker_unreachable_and_url_never_echoed(monkeypatch):
    url = "http://127.0.0.1:9/secret-path"
    monkeypatch.setenv(es.BROKER_ENV, url)
    monkeypatch.setattr(es.shutil, "which", lambda n: "/bin/klt")
    monkeypatch.setattr(es.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, PUT_USAGE_0_10_1, ""))

    def refuse(*a, **k):
        raise ConnectionRefusedError("nope")

    monkeypatch.setattr(es.socket, "create_connection", refuse)
    with pytest.raises(es.StoreUnavailable, match="unreachable") as ei:
        REAL_PREFLIGHT()
    assert "secret-path" not in str(ei.value)


def written(sim):
    return sorted(str(p.relative_to(sim.parent)) for d in (sim, sim.parent / "manifests") if d.exists()
                  for p in d.rglob("*") if p.is_file())


def test_unusable_store_fails_before_any_simulation(sandbox, monkeypatch, tmp_path):
    calls = stub_klt(monkeypatch, tmp_path)
    before = written(sandbox)

    def down():
        raise es.StoreUnavailable("broker unreachable")

    monkeypatch.setattr(es, "preflight", down)
    with pytest.raises(es.StoreUnavailable):
        runner.run("smoke-inverter", "batch", True, {})
    assert calls == []  # klt sim never invoked
    assert written(sandbox) == before and not (sandbox.parent / "manifests").exists()


def test_put_failing_after_the_grid_commits_nothing_and_keeps_staged_bytes(sandbox, monkeypatch, tmp_path):
    stub_klt(monkeypatch, tmp_path)

    def refused(paths, prefix, root, manifest):
        raise es.StoreUnavailable("klt artifact put failed (exit 1)")

    monkeypatch.setattr(es, "put_files", refused)
    before = written(sandbox)
    with pytest.raises(es.StoreUnavailable):
        runner.run("smoke-inverter", "batch", True, {})
    assert written(sandbox) == before
    assert not (sandbox.parent / "manifests").exists()
    staged = list((sandbox.parent / "work/.stage/smoke-inverter").glob("*/*.log"))
    assert len(staged) == 45  # kept for a retry


def test_run_corners_exits_4_when_store_unavailable(monkeypatch, capsys):
    def boom(*a, **k):
        raise es.StoreUnavailable("no broker")

    monkeypatch.setattr(runner, "run", boom)
    assert run_corners.main(["smoke-inverter"]) == 4
    assert "nothing was recorded" in capsys.readouterr().err


def test_run_corners_exits_4_on_a_manifest_entry_the_run_did_not_upload(sandbox, monkeypatch, tmp_path, capsys):
    """klt's manifest has a two-byte entry under the name of the run's empty `klt-stderr.txt`, which
    is listed, never uploaded. The record would give that file two rows: nothing is recorded, and
    the staged files are kept."""
    stub_klt(monkeypatch, tmp_path)
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RID)
    monkeypatch.setattr(es, "put_files", partial(fake_put_files, extra=[("klt-stderr.txt", b"xx")]))
    before = written(sandbox)
    assert run_corners.main(["smoke-inverter"]) == 4
    err = capsys.readouterr().err
    assert "nothing was recorded: manifest entry" in err
    assert f"is named 'smoke-inverter/{RID}/klt-stderr.txt', which this run did not upload" in err
    assert written(sandbox) == before and not (sandbox.parent / "manifests").exists()
    stage = sandbox.parent / "work/.stage/smoke-inverter" / RID
    assert len(list(stage.glob("*.log"))) == 45 and (stage / "klt-stderr.txt").read_bytes() == b""


# ---- every published file is created exclusively (#2118) ---------------------------------------

PRIOR = b"published by another run with the same id\n"


@pytest.mark.parametrize("data,overwrite,later", [
    (b"bytes \xff\r\n", Path.write_bytes, b"a later run"),
    ("text \u00b5V\nsecond line\n", Path.write_text, "a later run"),
], ids=["bytes", "text"])
def test_write_new_creates_the_file_once_and_keeps_what_is_there(tmp_path, data, overwrite, later):
    """The shared writer: it makes the directory, returns the path and leaves the bytes the
    overwriting call it replaced (`write_bytes`, `write_text`) gives for the same data. A second
    write to that path is refused by name and changes nothing."""
    path = tmp_path / "bench" / "records" / "rid.md"
    assert es.write_new(path, data) == path
    overwrite(tmp_path / "reference", data)
    written_once = path.read_bytes()
    assert written_once == (tmp_path / "reference").read_bytes()
    with pytest.raises(FileExistsError, match=re.escape(f"{path} exists; evidence is append-only")):
        es.write_new(path, later)
    assert path.read_bytes() == written_once


def test_write_new_refuses_a_path_that_a_check_for_an_existing_file_passes(tmp_path):
    """A dangling symlink occupies the path, yet `exists()` says it is free: only the exclusive
    create refuses it, and nothing is written through the link."""
    target, path = tmp_path / "elsewhere.md", tmp_path / "records" / "rid.md"
    path.parent.mkdir()
    path.symlink_to(target)
    assert not path.exists()
    with pytest.raises(FileExistsError, match="append-only"):
        es.write_new(path, "record\n")
    assert path.is_symlink() and not target.exists()


CORNER_ORDER = ("manifest", "snapshot", "record")  # the order a corner run publishes its files in


@pytest.mark.parametrize("backend_error", [None, "batch job failed"], ids=["graded", "backend-error"])
@pytest.mark.parametrize("taken,code", [("manifest", 4), ("snapshot", 3), ("record", 3)])
def test_run_corners_keeps_a_file_published_during_its_upload(sandbox, monkeypatch, tmp_path, capsys,
                                                              backend_error, taken, code):
    """Another run with this record id publishes one of the three files while this run uploads,
    after its checks for existing evidence. That file keeps the other run's bytes, whether this
    run graded the grid or records a failed attempt. The run names the occupied path and stops:
    exit 4 for the manifest, 3 for the snapshot or the record. What it had already published
    stays, nothing after the occupied file is written, and the staged files are kept."""
    bench = "smoke-inverter"
    stub_klt(monkeypatch, tmp_path, error=backend_error)
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RID)
    published = {"manifest": es.manifest_path(bench, RID),
                 "snapshot": sandbox / bench / "netlist-snapshots" / f"{RID}.spice",
                 "record": sandbox / bench / "records" / f"{RID}.md"}
    publish_during_upload(monkeypatch, published[taken], PRIOR)
    assert run_corners.main([bench]) == code
    assert f"{published[taken]} exists; evidence is append-only" in capsys.readouterr().err
    assert published[taken].read_bytes() == PRIOR
    position = CORNER_ORDER.index(taken)
    stage = runner.WORK_DIR / ".stage" / bench
    own = {"manifest": (stage / f"{RID}.manifest.json").read_bytes(),
           "snapshot": (sandbox / bench / "testbench" / TB["netlist"]).read_bytes()}
    assert {name: published[name].read_bytes() for name in CORNER_ORDER[:position]} == {
        name: own[name] for name in CORNER_ORDER[:position]}
    assert not any(published[name].exists() for name in CORNER_ORDER[position + 1:])
    assert (stage / RID / "evidence.json").is_file()


@pytest.mark.parametrize("taken,code", [("manifest", 4), ("summary", 3)])
def test_store_cli_keeps_a_file_published_during_its_upload(sandbox, monkeypatch, capsys, taken, code):
    """The manual store command under the same race: exit 4 and no summary when the manifest was
    taken, exit 3 with its own manifest left published when the summary was. The staged files stay."""
    import run_store_evidence

    staged = (sandbox.parent / "work" / "camp" / RID).resolve()
    staged.mkdir(parents=True)
    (staged / "a.log").write_bytes(b"abc")
    published = {"manifest": es.manifest_path("smoke-inverter", RID),
                 "summary": sandbox / "smoke-inverter" / "campaigns" / f"{RID}.md"}
    publish_during_upload(monkeypatch, published[taken], PRIOR)
    assert run_store_evidence.main(["smoke-inverter", str(staged)]) == code
    captured = capsys.readouterr()
    assert f"{published[taken]} exists; evidence is append-only" in captured.err and "stored" not in captured.out
    assert published[taken].read_bytes() == PRIOR
    scratch = staged.parent / f"{RID}.manifest.json"
    if taken == "manifest":
        assert not published["summary"].exists()
    else:
        assert published["manifest"].read_bytes() == scratch.read_bytes()
    assert (staged / "a.log").read_bytes() == b"abc" and scratch.is_file()


def test_two_store_commands_for_one_run_id_leave_the_first_publication_intact(sandbox, monkeypatch, capsys):
    """Two store commands for one bench and run id, staged apart so each has a scratch manifest of
    its own, with different files and notes. B starts and finishes while A is uploading. B exits 0
    and its manifest and summary are still there, byte for byte, when A has exited 4. Before
    #2118 both exited 0 and A replaced both files, leaving a pair the lint accepted."""
    import run_store_evidence

    bench = "smoke-inverter"
    stages = {run: (sandbox.parent / "work" / run / "staged").resolve() for run in "ab"}
    for run, stage in stages.items():
        stage.mkdir(parents=True)
        (stage / f"{run}.log").write_bytes(f"measured by {run}".encode())
    manifest, summary = es.manifest_path(bench, RID), sandbox / bench / "campaigns" / f"{RID}.md"
    b_run = {}

    def put_a(paths, prefix, root, scratch):
        monkeypatch.setattr(es, "put_files", fake_put_files)
        b_run["code"] = run_store_evidence.main([bench, str(stages["b"]), "--run-id", RID, "--note", "campaign B"])
        b_run["published"] = (manifest.read_bytes(), summary.read_bytes())
        fake_put_files(paths, prefix, root, scratch)

    monkeypatch.setattr(es, "put_files", put_a)
    a_code = run_store_evidence.main([bench, str(stages["a"]), "--run-id", RID, "--note", "campaign A"])
    assert (b_run["code"], a_code) == (0, 4)
    assert f"{manifest} exists; evidence is append-only" in capsys.readouterr().err
    assert (manifest.read_bytes(), summary.read_bytes()) == b_run["published"]
    assert [e["name"] for e in json.loads(manifest.read_bytes())["entries"]] == [f"{bench}/{RID}/b.log"]
    assert "campaign B" in summary.read_text() and "campaign A" not in summary.read_text()
    assert lint.check_stored_summary(summary.read_text(), f"campaigns/{RID}.md", sandbox.parent) == []
    # A lost nothing it needs to store its campaign again under a new run id
    assert (stages["a"] / "a.log").read_bytes() == b"measured by a"
    assert (stages["a"].parent / f"{RID}.manifest.json").is_file()


# ---- the stored-evidence record ----------------------------------------------------------------

def new_record(sandbox):
    recs = sorted((sandbox / "smoke-inverter/records").glob("*.md"))
    return recs[-1]


def test_recorded_run_writes_manifest_summary_and_no_raw_bytes(sandbox, monkeypatch, tmp_path):
    stub_klt(monkeypatch, tmp_path)
    assert runner.run("smoke-inverter", "batch", True, {}) == 0
    rec = new_record(sandbox)
    rid = rec.stem
    assert not (sandbox / "smoke-inverter/corners" / rid).exists()
    assert (sandbox / "smoke-inverter/netlist-snapshots" / f"{rid}.spice").is_file()
    man = json.loads(es.manifest_path("smoke-inverter", rid).read_text())
    assert man["entries"] and all(e["uri"].startswith("artifact:") for e in man["entries"])
    names = {e["name"] for e in man["entries"]}
    assert f"smoke-inverter/{rid}/evidence.json" in names and len(names) >= 45  # the empty klt-stderr.txt is listed in the table, not stored
    text = rec.read_text()
    assert "## Stored evidence" in text and "manifest sha256" in text and "corners/" not in text.split("**Links**")[1].split("\n")[0]
    assert lint.lint_all(sandbox) == []


RID = "20261023-000000-abcdef0"


def test_zero_byte_file_is_listed_not_stored(sandbox, tmp_path):
    stage = tmp_path / "st"
    (stage / "nested").mkdir(parents=True)
    (stage / "a.txt").write_bytes(b"abc")
    (stage / "nested" / "empty.txt").write_bytes(b"")
    rows, msha = es.store_files("smoke-inverter", RID, stage, ["a.txt", "nested/empty.txt"])
    prefix = f"smoke-inverter/{RID}"
    assert rows == [{"name": f"{prefix}/a.txt", "size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()},
                    {"name": f"{prefix}/nested/empty.txt", "size": 0, "sha256": hashlib.sha256(b"").hexdigest()}]
    published = es.manifest_path("smoke-inverter", RID)
    assert [e["name"] for e in json.loads(published.read_bytes())["entries"]] == [f"{prefix}/a.txt"]
    assert msha == hashlib.sha256(published.read_bytes()).hexdigest()


def test_store_run_seals_stages_uploads_and_cites_the_published_manifest(sandbox, monkeypatch):
    """The one packaging sequence both runners call, pinned: the `files` digests, the evidence.json
    bytes, the staging paths and artifact names, the one upload call and the returned digests. The
    published manifest is klt's CRLF bytes as written, not a re-serialisation of them."""
    crlf_put(monkeypatch)
    uploads = track_calls(monkeypatch, es, "put_files")
    rid = "20261023-000000-abcdef0"
    stage = runner.WORK_DIR / ".stage" / "x-bench" / rid
    stage.mkdir(parents=True)
    (stage / "unrelated.log").write_bytes(b"left in stage")
    manifest = {"schema": "x/1", "record_id": rid, "experiment": "x-bench", "status": "PASS", "snapshot_sha256": "s"}
    payload = {"b.json": b"{}", "a.txt": b"abc", "empty.txt": b""}
    msha, rows = es.store_run("x-bench", rid, stage, payload, manifest)
    sealed = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    assert manifest["files"] == {"a.txt": runner.sha256_bytes(b"abc"), "b.json": runner.sha256_bytes(b"{}"),
                                 "empty.txt": runner.sha256_bytes(b"")}
    assert sorted(p.name for p in stage.iterdir()) == ["a.txt", "b.json", "empty.txt", "evidence.json", "unrelated.log"]
    assert (stage / "evidence.json").read_text() == sealed and (stage / "a.txt").read_bytes() == b"abc"
    assert uploads == [([stage / "a.txt", stage / "b.json", stage / "evidence.json"], f"x-bench/{rid}", stage,
                        stage.parent / f"{rid}.manifest.json")]  # one call, by name; the empty member is listed, not put
    names = [f"x-bench/{rid}/{n}" for n in ("a.txt", "b.json", "empty.txt", "evidence.json")]
    assert [r["name"] for r in rows] == names
    assert {r["name"]: (r["size"], r["sha256"]) for r in rows}[f"x-bench/{rid}/a.txt"] == (3, runner.sha256_bytes(b"abc"))
    published = es.manifest_path("x-bench", rid)
    assert msha == sha256_file(published)
    assert published.read_bytes() == (stage.parent / f"{rid}.manifest.json").read_bytes()


def test_rerun_of_a_stored_manifest_is_refused(sandbox, monkeypatch, tmp_path):
    stub_klt(monkeypatch, tmp_path)
    runner.run("smoke-inverter", "batch", True, {})
    rid = new_record(sandbox).stem
    with pytest.raises(es.StoreUnavailable, match="append-only"):
        es.store_files("smoke-inverter", rid, tmp_path / "other", [])


# ---- the published manifest is the bytes that were validated (#799) -----------------------------

def crlf_put(monkeypatch):
    """`klt artifact put` on a host whose manifest has CRLF line endings: bytes a re-serialisation
    of the entries would not give."""
    monkeypatch.setattr(es, "put_files", partial(fake_put_files, newline="\r\n"))


def edit_scratch_after_validation(monkeypatch, scratch, drop):
    """From the moment the harness has validated the scratch manifest, the file on disk lacks the
    entry named `drop`: a harness edited it just after validation. Returns the byte buffers the
    harness validated."""
    real = am.load_manifest_bytes
    validated = []

    def editing(raw, label):
        out = real(raw, label)
        validated.append(raw)
        m = json.loads(raw)
        m["entries"] = [e for e in m["entries"] if e.get("name") != drop]
        scratch.write_bytes(json.dumps(m, indent=2).encode())
        monkeypatch.setattr(am, "load_manifest_bytes", real)
        return out

    monkeypatch.setattr(am, "load_manifest_bytes", editing)
    return validated


def cited_digest(text):
    return lint.manifest_cite(text)[1]


def test_recorded_run_publishes_the_manifest_bytes_it_validated(sandbox, monkeypatch, tmp_path):
    """The scratch manifest loses an entry the moment it has been validated. The published file,
    the citation digest and the table are still those of the validated CRLF bytes, and the
    published path is opened once, to write it, never to hash it."""
    stub_klt(monkeypatch, tmp_path)
    crlf_put(monkeypatch)
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RID)
    scratch = runner.WORK_DIR / ".stage" / "smoke-inverter" / f"{RID}.manifest.json"
    validated = edit_scratch_after_validation(monkeypatch, scratch, f"smoke-inverter/{RID}/evidence.json")
    published = es.manifest_path("smoke-inverter", RID)
    opened = track_opens(monkeypatch, {published})
    assert runner.run("smoke-inverter", "batch", True, {}) == 0
    opens = list(opened)
    assert len(validated) == 1 and published.read_bytes() == validated[0]
    assert b"\r\n" in validated[0] and scratch.read_bytes() != validated[0]
    rec = (sandbox / "smoke-inverter/records" / f"{RID}.md").read_text()
    assert cited_digest(rec) == hashlib.sha256(validated[0]).hexdigest()
    assert lint.check_stored_table(rec, RID, json.loads(validated[0])) == []
    assert lint.lint_all(sandbox) == []
    assert opens == [published]


def test_manual_campaign_publishes_the_manifest_bytes_it_validated(sandbox, monkeypatch):
    """Two nested members share a basename and digest. The scratch manifest loses one entry
    after validation, and the summary cites and tabulates the validated CRLF bytes without
    reopening the published path for the digest."""
    crlf_put(monkeypatch)
    staged = (sandbox.parent / "work" / "camp" / RID).resolve()
    (staged / "sub" / "dir").mkdir(parents=True)
    (staged / "sub" / "dir" / "deep.log").write_bytes(b"nested bytes")
    (staged / "sub" / "deep.log").write_bytes(b"nested bytes")
    (staged / "empty.txt").write_bytes(b"")
    validated = edit_scratch_after_validation(monkeypatch, staged.parent / f"{RID}.manifest.json",
                                              f"smoke-inverter/{RID}/sub/dir/deep.log")
    published = es.manifest_path("smoke-inverter", RID)
    opened = track_opens(monkeypatch, {published})
    sys.path.insert(0, str(REPO / "sim"))
    import run_store_evidence

    assert run_store_evidence.main(["smoke-inverter", str(staged)]) == 0
    opens = list(opened)
    assert len(validated) == 1 and published.read_bytes() == validated[0]
    assert b"\r\n" in validated[0]
    assert (staged.parent / f"{RID}.manifest.json").read_bytes() != validated[0]
    summary = (sandbox / "smoke-inverter/campaigns" / f"{RID}.md").read_text()
    assert cited_digest(summary) == hashlib.sha256(validated[0]).hexdigest()
    assert {n for n, _, _ in lint.STORED_ROW_RE.findall(summary)} == {
        f"smoke-inverter/{RID}/sub/dir/deep.log", f"smoke-inverter/{RID}/sub/deep.log",
        f"smoke-inverter/{RID}/empty.txt"}
    assert lint.check_stored_summary(summary, f"campaigns/{RID}.md", sandbox.parent) == []
    assert opens == [published]


def test_store_cli_names_and_scratch_manifest_follow_an_explicit_run_id(sandbox, monkeypatch):
    """`--run-id` differing from the staged directory's basename names both the objects and the
    scratch manifest beside that directory."""
    monkeypatch.setattr(es, "put_files", fake_put_files)
    staged = (sandbox.parent / "work" / "camp" / "staging").resolve()
    (staged / "sub").mkdir(parents=True)
    (staged / "sub" / "a.log").write_bytes(b"abc")
    sys.path.insert(0, str(REPO / "sim"))
    import run_store_evidence

    assert run_store_evidence.main(["smoke-inverter", str(staged), "--run-id", RID]) == 0
    man = json.loads(es.manifest_path("smoke-inverter", RID).read_text())
    assert [e["name"] for e in man["entries"]] == [f"smoke-inverter/{RID}/sub/a.log"]
    assert (staged.parent / f"{RID}.manifest.json").is_file()
    assert not (staged.parent / "staging.manifest.json").exists()


def test_all_empty_inputs_are_listed_without_a_manifest_or_a_digest(sandbox, monkeypatch, tmp_path):
    """Every input empty: klt is not called, so there is no manifest. The rows are the size-0 ones,
    nothing is published and there is no digest to cite."""
    calls = track_calls(monkeypatch, es, "put_files")
    stage = tmp_path / "st"
    (stage / "nested").mkdir(parents=True)
    (stage / "a.txt").write_bytes(b"")
    (stage / "nested" / "b.txt").write_bytes(b"")
    scratch = tmp_path / f"{RID}.manifest.json"
    rows, msha = es.store_files("smoke-inverter", RID, stage, ["a.txt", "nested/b.txt"])
    assert rows == [{"name": f"smoke-inverter/{RID}/a.txt", "size": 0, "sha256": hashlib.sha256(b"").hexdigest()},
                    {"name": f"smoke-inverter/{RID}/nested/b.txt", "size": 0, "sha256": hashlib.sha256(b"").hexdigest()}]
    assert calls == [] and msha is None and not scratch.exists()
    assert not es.manifest_path("smoke-inverter", RID).exists()


def test_store_cli_writes_no_summary_without_a_published_manifest(sandbox, capsys):
    """Every input empty: klt wrote no manifest, so the summary would have nothing to cite. It is
    not written and nothing was recorded."""
    staged = (sandbox.parent / "work" / "camp" / RID).resolve()
    staged.mkdir(parents=True)
    (staged / "empty.txt").write_bytes(b"")
    sys.path.insert(0, str(REPO / "sim"))
    import run_store_evidence

    assert run_store_evidence.main(["smoke-inverter", str(staged)]) == 3
    assert "no manifest" in capsys.readouterr().err
    assert not (sandbox / "smoke-inverter/campaigns").exists()
    assert not (sandbox.parent / "manifests").exists()


def test_store_run_without_a_published_manifest_fails_closed(sandbox, monkeypatch):
    """A klt that puts the objects but writes no manifest: nothing is published and the run fails
    closed rather than cite a digest no published file has."""
    monkeypatch.setattr(es, "put_files", lambda paths, prefix, root, manifest: None)
    with pytest.raises(es.StoreUnavailable, match="no manifest"):
        es.store_run("x-bench", RID, runner.WORK_DIR / ".stage" / "x-bench" / RID, {"a.txt": b"abc"},
                     {"record_id": RID})
    assert not es.manifest_path("x-bench", RID).exists()


@pytest.mark.parametrize("raw,needle", [
    (b'{"schema_version": 2, "entries": []}', ".manifest.json: not {schema_version: 1, entries: [...]}"),
    (b'{"schema_version": 1, "entries": [{"name": "b/r/a.txt"}]}',
     ".manifest.json: entry 0: missing sha256, size, kind, producer, uri"),
], ids=["wrong-schema", "bad-entry"])
def test_an_invalid_scratch_manifest_keeps_its_diagnostic_and_publishes_nothing(
        sandbox, monkeypatch, tmp_path, raw, needle):
    stage = tmp_path / "st"
    stage.mkdir()
    (stage / "a.txt").write_bytes(b"abc")
    monkeypatch.setattr(es, "put_files", lambda paths, prefix, root, manifest: manifest.write_bytes(raw))
    with pytest.raises(es.StoreUnavailable, match="klt wrote an unusable manifest") as ei:
        es.store_files("smoke-inverter", RID, stage, ["a.txt"])
    assert needle in str(ei.value)
    assert not es.manifest_path("smoke-inverter", RID).exists()


@pytest.mark.parametrize("other", [b"abc", b"different"], ids=["same-digest", "different-digest"])
@pytest.mark.parametrize("duplicate_first", [True, False], ids=["duplicate-first", "duplicate-last"])
def test_store_cli_rejects_a_duplicate_artifact_name(sandbox, monkeypatch, capsys, other, duplicate_first):
    import run_store_evidence

    staged = sandbox.parent / "work" / RID
    staged.mkdir(parents=True)
    (staged / "a.txt").write_bytes(b"abc")
    name = f"smoke-inverter/{RID}/a.txt"

    def put(paths, prefix, root, manifest):
        fake_put_files(paths, prefix, root, manifest)
        data = json.loads(manifest.read_bytes())
        data["entries"].append(entry(name, other))
        if duplicate_first:
            data["entries"].reverse()
        manifest.write_text(json.dumps(data))

    monkeypatch.setattr(es, "put_files", put)
    assert run_store_evidence.main(["smoke-inverter", str(staged)]) == 4
    assert f"entry 1: duplicate name {name!r}" in capsys.readouterr().err
    assert not es.manifest_path("smoke-inverter", RID).exists()
    assert not (sandbox / "smoke-inverter/campaigns" / f"{RID}.md").exists()


def entries_reversed(put):
    """`put`, whose manifest then lists its entries in the opposite order."""
    def reversing(paths, prefix, root, manifest):
        put(paths, prefix, root, manifest)
        data = json.loads(manifest.read_bytes())
        data["entries"].reverse()
        manifest.write_text(json.dumps(data))

    return reversing


@pytest.mark.parametrize("member", ["ghost.log", "nested/empty.txt", None],
                         ids=["unstaged-file", "staged-empty-file", "no-name"])
@pytest.mark.parametrize("extra_first", [True, False], ids=["extra-first", "extra-last"])
def test_store_cli_rejects_a_manifest_entry_for_a_file_it_did_not_upload(
        sandbox, monkeypatch, capsys, member, extra_first):
    """The manifest has one entry more than the upload list: for a file that was never staged, for
    a staged empty file (listed with size 0, never uploaded) or with no name. Every name occurs
    once in the manifest, so it is a valid one, but the summary would have a row nothing was
    uploaded for: a second row, with another size, in the empty file's case (#2117)."""
    import run_store_evidence

    staged = sandbox.parent / "work" / RID
    (staged / "nested").mkdir(parents=True)
    members = {"a.txt": b"abc", "b.txt": b"abcd", "nested/empty.txt": b""}
    for name, data in members.items():
        (staged / name).write_bytes(data)
    put = partial(fake_put_files, extra=[(member, b"xx")])
    monkeypatch.setattr(es, "put_files", entries_reversed(put) if extra_first else put)
    assert run_store_evidence.main(["smoke-inverter", str(staged)]) == 4
    name = member and f"smoke-inverter/{RID}/{member}"
    assert (f"nothing was recorded: manifest entry {0 if extra_first else 2} is named {name!r}, "
            "which this run did not upload") in capsys.readouterr().err
    assert not (sandbox.parent / "manifests").exists()
    assert not (sandbox / "smoke-inverter/campaigns").exists()
    assert {p.relative_to(staged).as_posix(): p.read_bytes() for p in staged.rglob("*") if p.is_file()} == members
    # The manifest klt wrote stays beside the staged directory: the same run ID is refused until it is removed.
    assert run_store_evidence.main(["smoke-inverter", str(staged)]) == 4
    assert "already exists; manifests are append-only" in capsys.readouterr().err


def test_a_manifest_without_an_uploaded_file_keeps_the_missing_entries_diagnostic(sandbox, monkeypatch, tmp_path):
    """klt lists one of five uploaded files. The first three it left out are named, in the order
    the members were given; the empty member was never uploaded, so it is not one of them."""
    stage = tmp_path / "st"
    stage.mkdir()
    members = ["e.txt", "d.txt", "empty.txt", "c.txt", "b.txt", "a.txt"]
    for member in members:
        (stage / member).write_bytes(b"" if member == "empty.txt" else member.encode())
    monkeypatch.setattr(es, "put_files", lambda paths, prefix, root, manifest:
                        fake_put_files([stage / "a.txt"], prefix, root, manifest))
    with pytest.raises(es.StoreUnavailable) as ei:
        es.store_files("smoke-inverter", RID, stage, members)
    lacking = [f"smoke-inverter/{RID}/{member}" for member in ("e.txt", "d.txt", "c.txt")]
    assert str(ei.value) == f"manifest lacks entries for {lacking}"
    assert not es.manifest_path("smoke-inverter", RID).exists()


def test_rows_are_in_name_order_whatever_order_the_manifest_lists_its_entries(sandbox, monkeypatch, tmp_path):
    """klt lists the uploaded files last name first. The rows are the same name-ordered ones, the
    empty file's among them, and the published manifest is still klt's bytes as written."""
    stage = tmp_path / "st"
    (stage / "nested").mkdir(parents=True)
    staged = {"b.json": b"{}", "nested/deep.log": b"nested", "empty.txt": b"", "a.txt": b"abc"}
    for member, data in staged.items():
        (stage / member).write_bytes(data)
    uploads = track_calls(monkeypatch, es, "put_files")
    monkeypatch.setattr(es, "put_files", entries_reversed(es.put_files))
    rows, msha = es.store_files("smoke-inverter", RID, stage, staged)
    prefix = f"smoke-inverter/{RID}"
    assert rows == [{"name": f"{prefix}/{member}", "size": len(staged[member]),
                     "sha256": hashlib.sha256(staged[member]).hexdigest()}
                    for member in ("a.txt", "b.json", "empty.txt", "nested/deep.log")]
    assert [call[0] for call in uploads] == [[stage / "a.txt", stage / "b.json", stage / "nested" / "deep.log"]]
    published = es.manifest_path("smoke-inverter", RID)
    assert published.read_bytes() == (tmp_path / f"{RID}.manifest.json").read_bytes()
    assert [e["name"] for e in json.loads(published.read_bytes())["entries"]] == [
        f"{prefix}/nested/deep.log", f"{prefix}/b.json", f"{prefix}/a.txt"]
    assert msha == sha256_file(published)


def test_an_unreadable_scratch_manifest_keeps_the_path_loaders_diagnostic(sandbox, monkeypatch, tmp_path):
    """A scratch manifest that cannot be read is reported as the path-based loader reports it."""
    stage = tmp_path / "st"
    stage.mkdir()
    (stage / "a.txt").write_bytes(b"abc")
    scratch = tmp_path / f"{RID}.manifest.json"

    def put(paths, prefix, root, manifest):
        manifest.write_bytes(b"{}")
        real_open = Path.open

        def refused(self, *a, **k):
            if self == scratch:
                raise PermissionError(13, "Permission denied", str(self))
            return real_open(self, *a, **k)

        monkeypatch.setattr(Path, "open", refused)

    monkeypatch.setattr(es, "put_files", put)
    with pytest.raises(es.StoreUnavailable, match="klt wrote an unusable manifest") as ei:
        es.store_files("smoke-inverter", RID, stage, ["a.txt"])
    assert str(ei.value) == "klt wrote an unusable manifest: " + "; ".join(am.read_manifest(scratch)[2])
    assert not es.manifest_path("smoke-inverter", RID).exists()


# ---- the one `klt artifact put` process of a run (#2075) ----------------------------------------

def klt_put_process(monkeypatch, refused=()):
    """Put a stand-in `klt artifact put` process behind the real `put_files`. Like klt, it takes the
    files in order and writes the manifest once, after the last of them; when the store refuses a
    file it exits 1 and has written no manifest. `refused` holds the refused files' names: empty
    it to clear the fault. Returns the argv and keyword arguments of every call."""
    calls = []
    other = es.subprocess.run
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--name-prefix", required=True)
    ap.add_argument("--name-root", type=Path, required=True)
    ap.add_argument("files", type=Path, nargs="+")

    def run(cmd, **kwargs):
        if cmd[:3] != [es.KLT, "artifact", "put"]:
            return other(cmd, **kwargs)
        calls.append((cmd, kwargs))
        args = ap.parse_args(cmd[3:])
        if any(p.name in refused for p in args.files):
            return subprocess.CompletedProcess(cmd, 1, "", "klt artifact put: artifact broker refused put (HTTP 403)\n")
        fake_put_files(args.files, args.name_prefix, args.name_root, args.manifest)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(es, "put_files", REAL_PUT_FILES)
    monkeypatch.setattr(es.subprocess, "run", run)
    return calls


def test_a_run_is_stored_by_one_klt_call_that_names_the_files_by_prefix(sandbox, monkeypatch, tmp_path):
    """The exact `klt artifact put` argv: one call for the run, its non-empty files in name order
    (a nested one among them), named by `--name-prefix` relative to `--name-root`. It runs from the
    repo root, where klt reads the repo and commit it stamps. The empty file is not in the call."""
    stage = tmp_path / "st"
    (stage / "nested" / "dir").mkdir(parents=True)
    staged = {"b.json": b"{}", "nested/dir/deep.log": b"nested", "empty.txt": b"", "a.txt": b"abc"}
    for member, data in staged.items():
        (stage / member).write_bytes(data)
    calls = klt_put_process(monkeypatch)
    rows, msha = es.store_files("smoke-inverter", RID, stage, staged)
    prefix = f"smoke-inverter/{RID}"
    assert calls == [([
        "klt", "artifact", "put", "--manifest", str(tmp_path / f"{RID}.manifest.json"),
        "--name-prefix", prefix, "--name-root", str(stage),
        str(stage / "a.txt"), str(stage / "b.json"), str(stage / "nested" / "dir" / "deep.log"),
    ], {"capture_output": True, "text": True, "cwd": str(mx.REPO_ROOT)})]
    assert [(r["name"], r["size"]) for r in rows] == [
        (f"{prefix}/a.txt", 3), (f"{prefix}/b.json", 2), (f"{prefix}/empty.txt", 0), (f"{prefix}/nested/dir/deep.log", 6)]
    published = es.manifest_path("smoke-inverter", RID)
    assert [e["name"] for e in json.loads(published.read_bytes())["entries"]] == [
        f"{prefix}/a.txt", f"{prefix}/b.json", f"{prefix}/nested/dir/deep.log"]
    assert msha == sha256_file(published)


def test_a_refused_upload_leaves_no_manifest_and_the_same_command_then_succeeds(sandbox, monkeypatch, capsys):
    """Five staged files, the fourth refused. The failed attempt leaves no scratch manifest,
    publishes nothing and keeps the staged files, so with the fault cleared the same command
    stores all five. One klt process per file left a three-entry scratch manifest here, and every
    retry then failed as "already exists" until someone deleted it by hand (#2075)."""
    staged = (sandbox.parent / "work" / "camp" / RID).resolve()
    (staged / "sub").mkdir(parents=True)
    members = ["a.log", "b.log", "c.log", "d.log", "sub/e.log"]
    for member in members:
        (staged / member).write_bytes(member.encode())
    refused = {"d.log"}
    calls = klt_put_process(monkeypatch, refused)
    sys.path.insert(0, str(REPO / "sim"))
    import run_store_evidence

    assert run_store_evidence.main(["smoke-inverter", str(staged)]) == 4
    err = capsys.readouterr().err
    assert "nothing was recorded: klt artifact put failed (exit 1)" in err and "refused put (HTTP 403)" in err
    assert not (staged.parent / f"{RID}.manifest.json").exists()
    assert not (sandbox.parent / "manifests").exists() and not (sandbox / "smoke-inverter/campaigns").exists()
    assert sorted(p.relative_to(staged).as_posix() for p in staged.rglob("*") if p.is_file()) == members

    refused.clear()
    assert run_store_evidence.main(["smoke-inverter", str(staged)]) == 0
    assert len(calls) == 2 and calls[0] == calls[1]  # one klt process per attempt, the same argv both times
    man = json.loads(es.manifest_path("smoke-inverter", RID).read_text())
    assert [e["name"] for e in man["entries"]] == [f"smoke-inverter/{RID}/{m}" for m in members]
    summary = (sandbox / "smoke-inverter/campaigns" / f"{RID}.md").read_text()
    assert lint.check_stored_summary(summary, f"campaigns/{RID}.md", sandbox.parent) == []


def test_a_klt_call_too_long_to_start_fails_closed(sandbox, monkeypatch, tmp_path):
    """Every file of a run is an argument of one process. If the kernel refuses an argv that long,
    the run fails closed like any other store failure: nothing is published and no manifest is left."""
    stage = tmp_path / "st"
    stage.mkdir()
    (stage / "a.txt").write_bytes(b"abc")

    def too_long(cmd, **kwargs):
        raise OSError(errno.E2BIG, "Argument list too long", cmd[0])

    monkeypatch.setattr(es, "put_files", REAL_PUT_FILES)
    monkeypatch.setattr(es.subprocess, "run", too_long)
    with pytest.raises(es.StoreUnavailable, match="klt artifact put failed to start: .*Argument list too long"):
        es.store_files("smoke-inverter", RID, stage, ["a.txt"])
    assert not (tmp_path / f"{RID}.manifest.json").exists()
    assert not es.manifest_path("smoke-inverter", RID).exists()


# ---- lint of manifest-based records -----------------------------------------------------------

@pytest.fixture
def stored(sandbox):
    """A stored PASS record straight from the record writer, with no mock sweep behind it: the lint
    of a stored record judges its header, snapshot, manifest citation and table, not a measurement.
    The empty `klt-stderr.txt` is listed in the table and not stored, so every clean lint of this
    record also goes through the table check's zero-size exception."""
    exp = sandbox / "smoke-inverter"
    rec = runner.write_evidence(exp, RID, {
        "body": (exp / "testbench" / TB["netlist"]).read_bytes(), "claim": TB["claim"],
        "request_bytes": b"{}\n", "tb_bytes": (exp / "testbench/tb.json").read_bytes(),
        "matrix_bytes": (sandbox / "corners.json").read_bytes(), "logs": {}, "stderr": "",
        "manifest": render_manifest("smoke-inverter", MATRIX, "PASS", {})})
    return sandbox, rec, es.manifest_path("smoke-inverter", RID)


def reseal(rec, mp):
    sha = hashlib.sha256(mp.read_bytes()).hexdigest()
    rec.write_text(re.sub(r"manifest sha256 `[0-9a-f]{64}`", f"manifest sha256 `{sha}`", rec.read_text()))


def test_lint_flags_missing_or_altered_manifest(stored):
    sim, rec, mp = stored
    mp.write_text(mp.read_text() + "\n")
    assert any("sha256 does not match" in p for p in lint.lint_all(sim))
    mp.unlink()
    assert any("is missing" in p for p in lint.lint_all(sim))


def test_lint_flags_table_manifest_disagreement(stored):
    sim, rec, mp = stored
    rec.write_text("\n".join(l for l in rec.read_text().splitlines() if "evidence.json`" not in l or "|" not in l) + "\n")
    assert any("lacks manifest object" in p for p in lint.lint_all(sim))


def test_stored_table_uses_the_links_manifest_with_an_earlier_citation(stored, monkeypatch):
    sim, rec, links_path = stored
    other = json.loads(links_path.read_text())
    name = other["entries"][0]["name"]
    other_name = f"{name}.other"
    other["entries"][0]["name"] = other_name
    other_path = links_path.with_name("other.manifest.json")
    other_path.write_text(json.dumps(other))
    other_rel = other_path.relative_to(sim.parent).as_posix()
    citation = f"{other_rel} (manifest sha256 `{sha256_file(other_path)}`)"
    text = rec.read_text().replace("- **Claim**: ", f"- **Claim**: {citation}; ", 1)
    assert text.index(citation) < text.index("- **Links**:")
    rec.write_text(text)

    opened = track_opens(monkeypatch, {links_path, other_path})
    assert lint.lint_experiment(sim / "smoke-inverter") == []
    assert opened == [links_path]

    opened.clear()
    rec.write_text(text.replace(f"| `{name}` |", f"| `{other_name}` |", 1))
    assert lint.lint_experiment(sim / "smoke-inverter") == [
        f"{rec.stem}: Stored evidence table lacks manifest object(s) {[name]}",
        f"{rec.stem}: Stored evidence table lists object(s) not in the manifest {[other_name]}",
    ]
    assert opened == [links_path]


def test_lint_rejects_committed_corners_next_to_a_stored_record(stored):
    sim, rec, mp = stored
    (sim / "smoke-inverter/corners" / rec.stem).mkdir(parents=True)
    assert any("corners/" in p and "stored evidence" in p for p in lint.lint_all(sim))


def test_lint_rejects_non_artifact_uri_and_storage_locations(stored):
    sim, rec, mp = stored
    m = json.loads(mp.read_text())
    m["entries"][0]["uri"] = "s3://bucket/key"
    mp.write_text(json.dumps(m))
    reseal(rec, mp)
    probs = lint.lint_all(sim)
    assert any("not artifact:<key>" in p for p in probs) and any("storage location" in p for p in probs)


def test_manifest_append_only_is_enforced(tmp_path):
    r = tmp_path / "r"
    (r / "manifests/artifacts").mkdir(parents=True)
    (r / "sim").mkdir()
    (r / "manifests/artifacts/x.manifest.json").write_text("{}")
    g = ["git", "-C", str(r), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run([*g, "init", "-q", "-b", "main"], check=True)
    subprocess.run([*g, "add", "-A"], check=True)
    subprocess.run([*g, "commit", "-qm", "b"], check=True)
    subprocess.run([*g, "branch", "base"], check=True)
    (r / "manifests/artifacts/x.manifest.json").write_text("{ }")
    assert any("append-only" in p and "x.manifest.json" in p for p in lint.check_append_only(r, "base"))


# ---- scripts/check_artifact_manifests.py ------------------------------------------------------

def entry(name, data, uri=None):
    sha = hashlib.sha256(data).hexdigest()
    return {"sha256": sha, "size": len(data), "kind": "evidence",
            "producer": {"tool": "klt", "version": "x", "loom.repo": "o/r", "commit": None},
            "uri": uri or f"artifact:evidence/o__r/{sha}", "name": name}


def make_repo(tmp_path, entries, files=None, manifests=None):
    r = tmp_path / "repo"
    (r / "manifests/artifacts").mkdir(parents=True)
    (r / "manifests/artifacts/b-run.manifest.json").write_text(
        json.dumps({"schema_version": 1, "entries": entries}))
    for name, ents in (manifests or {}).items():
        (r / "manifests/artifacts" / name).write_text(json.dumps({"schema_version": 1, "entries": ents}))
    for rel, data in (files or {}).items():
        (r / rel).parent.mkdir(parents=True, exist_ok=True)
        (r / rel).write_bytes(data)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=r, check=True)
    subprocess.run(["git", "add", "-A"], cwd=r, check=True)
    return r


def _check_repo(repo: Path) -> list[str]:
    return am.check_manifests(repo, am.manifest_paths(repo))


def test_check_accepts_a_clean_manifest(tmp_path):
    r = make_repo(tmp_path, [entry("b/run/x.log", b"stored bytes"), entry("b/run/X.log", b"stored bytes")],
                  {"sim/b/testbench/tb.json": b"{}"})
    assert _check_repo(r) == []


def test_both_lints_reject_a_duplicate_name_even_when_the_citation_and_table_match(tmp_path):
    entries = [entry("b/run/x.log", b"first"), entry("b/run/y.log", b"second"), entry("b/run/x.log", b"second")]
    repo = make_repo(tmp_path, entries)
    path = repo / es.manifest_rel("b", "run")
    summary = "\n".join([es.manifest_citation("b", "run", sha256_file(path)), "", *es.stored_table(entries)])
    problem = f"{path.name}: entry 2: duplicate name 'b/run/x.log'"
    assert _check_repo(repo) == [problem]
    assert lint.check_stored_summary(summary, "run", repo) == [f"run: {problem}"]


@pytest.mark.parametrize("mutate,needle", [
    (lambda e: e.update(uri="s3://bucket/" + e["sha256"]), "not artifact:<key>"),
    (lambda e: e.update(uri="https://x.example/" + e["sha256"]), "not artifact:<key>"),
    (lambda e: e.pop("kind"), "missing kind"),
    (lambda e: e.update(size=0), "positive integer"),
    (lambda e: e.update(extra=1), "unknown field"),
    (lambda e: e.update(uri="artifact:evidence/o__r/" + "0" * 64), "does not end in"),
    (lambda e: e.pop("name"), "name None is not <bench>/<run-id>/<path>"),
    (lambda e: e.update(name="x.log"), "name 'x.log' is not <bench>/<run-id>/<path>"),
    (lambda e: e.update(name="b/run"), "name 'b/run' is not <bench>/<run-id>/<path>"),
    (lambda e: e.update(name="b/other/x.log"), "name 'b/other/x.log' is not <bench>/<run-id>/<path>"),
])
def test_check_rejects_bad_entries(tmp_path, monkeypatch, mutate, needle):
    """Only a valid manifest reaches the duplicate check, so a rejected one is reported without
    listing tracked files and needs no Git repository. The last four are names that give the
    check no run to search under: every entry of `b-run.manifest.json` is `b/run/<path>` (#2057)."""
    e = entry("b/run/x.log", b"stored bytes")
    mutate(e)
    repo, *_ = cited_manifest(tmp_path, entries=[e])
    monkeypatch.setattr(am, "tracked_files", lambda *a, **k: pytest.fail("listed tracked files"))
    assert any(needle in p for p in _check_repo(repo))


def test_check_rejects_committed_bytes_by_sha_and_by_name(tmp_path):
    data = b"ngspice log contents"
    by_sha = make_repo(tmp_path / "a", [entry("b/run/x.log", data)], {"sim/b/corners/run/other.log": data})
    assert any("has its bytes committed" in p for p in _check_repo(by_sha))
    by_name = make_repo(tmp_path / "b", [entry("b/run/x.log", data)], {"sim/b/corners/run/x.log": b"different"})
    assert any("also committed" in p for p in _check_repo(by_name))


def test_frozen_copy_of_a_committed_source_is_not_a_duplicate(tmp_path):
    tb = b'{"tb": 1}'
    r = make_repo(tmp_path, [entry("b/run/tb.json", tb)], {"sim/b/testbench/tb.json": tb})
    assert _check_repo(r) == []


def test_out_of_scope_identical_bytes_are_never_hashed(tmp_path, monkeypatch):
    """The perf contract behind #428: a byte-identical committed source outside the entry's
    run scope is skipped before any stat or sha256 read, not hashed and discarded."""
    tb = b'{"tb": 1}'
    r = make_repo(tmp_path, [entry("b/run/tb.json", tb)], {"sim/b/testbench/tb.json": tb})
    monkeypatch.setattr(am, "sha256_file", lambda *a, **k: pytest.fail("hashed an out-of-scope file"))
    assert _check_repo(r) == []


@pytest.mark.parametrize("label,name", [
    ("b-.manifest.json", "b//x.log"),
    ("-run.manifest.json", "/run/x.log"),
    ("b-run.manifest.json", "b/run/"),
], ids=["no-run-id", "no-bench", "no-path"])
def test_an_empty_part_of_a_name_is_rejected(label, name):
    """A name that matches its manifest's file name with an empty part still names no run to
    search under, or no object."""
    _, problems = am.manifest_run([entry(name, b"stored bytes")], label)
    assert problems == [f"{label}: entry 0: name {name!r} is not <bench>/<run-id>/<path> "
                        "for the run this manifest is named after"]


@pytest.mark.parametrize("names", [("a/b-c/x.log", "a-b/c/y.log"), ("a-b/c/y.log", "a/b-c/x.log")],
                         ids=["a/b-c-first", "a-b/c-first"])
def test_entries_named_for_two_runs_are_rejected(tmp_path, names):
    """`a-b-c.manifest.json` reads as bench `a`, run `b-c` and as bench `a-b`, run `c`, so each
    name alone fits the file name. Only one run is searched, so the manifest is rejected, and the
    copy committed under the other run cannot pass unseen."""
    stored = {"a/b-c/x.log": b"x bytes", "a-b/c/y.log": b"y bytes"}
    r = make_repo(tmp_path, [entry("b/run/x.log", b"stored bytes")],
                  {"sim/b-c/x.log": b"x bytes", "sim/c/y.log": b"y bytes"},
                  manifests={"a-b-c.manifest.json": [entry(n, stored[n]) for n in names]})
    earlier, later = (n.split("/")[1] for n in names)
    assert _check_repo(r) == [f"a-b-c.manifest.json: entry 1: name {names[1]!r} is for run {later!r}, "
                              f"but an earlier entry is for run {earlier!r}"]


def test_cli_exit_codes(tmp_path):
    repo = make_repo(tmp_path, [entry("b/run/x.log", b"abc")])
    cmd = [sys.executable, REPO / "scripts/check_artifact_manifests.py"]
    clean = subprocess.run([*cmd, repo], capture_output=True, text=True, check=True)
    assert clean.stdout.splitlines() == ["artifact manifests (1): OK"]

    (repo / "manifests/artifacts/bad.manifest.json").write_text("{")
    mixed = subprocess.run([*cmd, repo], capture_output=True, text=True, check=False)
    assert mixed.returncode == 1
    diagnostic, summary = mixed.stdout.splitlines()
    assert diagnostic.startswith("FAIL bad.manifest.json: unreadable manifest JSON")
    assert summary == "artifact manifests (2): FAILED"

    bad_uri, *_ = cited_manifest(tmp_path / "bad-uri", entries=[entry("b/run/x.log", b"abc", uri="s3://b/k")])
    rejected = subprocess.run([*cmd, bad_uri], capture_output=True, text=True, check=False)
    assert rejected.returncode == 1 and "not artifact:<key>" in rejected.stdout


def test_cli_counts_a_manifest_removed_after_discovery(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    import check_artifact_manifests

    repo, *_ = cited_manifest(tmp_path, entries=[entry("b/run/x.log", b"abc")])
    read_manifest = am.read_manifest

    def remove_before_read(path):
        path.unlink()
        return read_manifest(path)

    monkeypatch.setattr(am, "read_manifest", remove_before_read)
    assert check_artifact_manifests.main([str(repo)]) == 1
    diagnostic, summary = capsys.readouterr().out.splitlines()
    assert diagnostic.startswith("FAIL b-run.manifest.json: unreadable manifest JSON")
    assert summary == "artifact manifests (1): FAILED"


# ---- one index of the tracked paths per repository check, looked up by run ID (#743, #1174) ----

def test_copies_of_nested_objects_are_found_under_the_manifests_run(tmp_path, monkeypatch):
    """The run ID is the second part of an object's name however deep the object sits (#2057): a
    copy of a post-layout run's nested file is found under a `<run-id>/` directory or as
    `<run-id>.<ext>`, and the directory the object's own parent is named for is not searched.
    The tracked paths are indexed once for both manifests, each manifest reads only its run's
    paths, once each, and findings come in Git's order, one per way a committed file matches."""
    corner = "klt-pex/00-tb/extracted/ff_3p000V_100C"
    r = make_repo(tmp_path,
                  [entry(f"b/run/{corner}/ngspice.log", b"ff log"),
                   entry("b/run/klt-pex/00-tb/extracted/tt_3p300V_27C/ngspice.log", b"tt log"),
                   entry(f"b/run/{corner}/corner.cir", b"deck"),
                   entry("b/run/klt-pex/00-tb/extracted/tt_3p300V_27C/corner.cir", b"deck"),
                   entry("b/run/run.md", b"stored summary"),
                   entry("b/run/evidence.json", b"sealed")],
                  {"signoff/evidence/run/ngspice.log": b"different",       # a nested object's file name
                   "sim/b/corners/ff_3p000V_100C/ngspice.log": b"ff log",  # its parent is not its run
                   "sim/b/corners/run/evidence.json": b"sealed",           # file name and bytes
                   "sim/b/corners/run/run.txt": b"tt log",                 # bytes; in the run both ways
                   "sim/b/netlist-snapshots/run.spice": b"deck",           # bytes, as <run-id>.<ext>
                   "sim/b/records/run.md": b"the record",                  # <run-id>.<ext> is not a file name match
                   "sim/b/testbench/corner.cir": b"deck",                  # a source, outside the run
                   "sim/c/corners/run2/x.log": b"different"},
                  manifests={"c-run2.manifest.json": [entry("c/run2/x.log", b"stored x")]})
    indexed, hashed = [], []
    real_index, real_sha = am.paths_by_run, am.sha256_file
    monkeypatch.setattr(am, "paths_by_run", lambda tracked: indexed.append(tracked) or real_index(tracked))
    monkeypatch.setattr(am, "sha256_file", lambda p: hashed.append(p.relative_to(r).as_posix()) or real_sha(p))

    def sha(data):
        return hashlib.sha256(data).hexdigest()[:12]

    assert _check_repo(r) == [
        f"b-run.manifest.json: stored object b/run/{corner}/ngspice.log "
        "is also committed at signoff/evidence/run/ngspice.log",
        "b-run.manifest.json: stored object b/run/evidence.json "
        "is also committed at sim/b/corners/run/evidence.json",
        f"b-run.manifest.json: stored object b/run/evidence.json (sha256 {sha(b'sealed')}...) "
        "has its bytes committed at sim/b/corners/run/evidence.json",
        "b-run.manifest.json: stored object b/run/klt-pex/00-tb/extracted/tt_3p300V_27C/ngspice.log "
        f"(sha256 {sha(b'tt log')}...) has its bytes committed at sim/b/corners/run/run.txt",
        f"b-run.manifest.json: stored object b/run/{corner}/corner.cir (sha256 {sha(b'deck')}...) "
        "has its bytes committed at sim/b/netlist-snapshots/run.spice",
        "c-run2.manifest.json: stored object c/run2/x.log is also committed at sim/c/corners/run2/x.log",
    ]
    assert indexed == [am.tracked_files(r)[0]]
    assert hashed == ["signoff/evidence/run/ngspice.log", "sim/b/corners/run/evidence.json",
                      "sim/b/corners/run/run.txt", "sim/b/netlist-snapshots/run.spice",
                      "sim/b/records/run.md", "sim/c/corners/run2/x.log"]


def test_a_tracked_file_absent_from_the_worktree_is_matched_by_name_only(tmp_path):
    """Git still lists a file deleted from the worktree (or left out by a sparse checkout). Its
    bytes cannot be read, so it is not hashed; its name under the run directory still counts."""
    r = make_repo(tmp_path, [entry("b/run/x.log", b"stored bytes")],
                  {"sim/b/corners/run/x.log": b"different", "sim/b/corners/run/other.bin": b"stored bytes"})
    (r / "sim/b/corners/run/x.log").unlink()
    (r / "sim/b/corners/run/other.bin").unlink()
    assert _check_repo(r) == ["b-run.manifest.json: stored object b/run/x.log "
                              "is also committed at sim/b/corners/run/x.log"]


# ---- one read per cited manifest (#630) ---------------------------------------------------------

def cited_manifest(tmp_path, raw=None, entries=None):
    """`(repo, cite, path, raw)`: one manifest committed under `repo/manifests/artifacts/`
    and the `manifest_cite` citation of exactly its bytes."""
    repo = tmp_path / "repo"
    path = repo / "manifests/artifacts/b-run.manifest.json"
    path.parent.mkdir(parents=True)
    if raw is None:
        entries = [entry("b/run/x.log", b"stored bytes")] if entries is None else entries
        raw = (json.dumps({"schema_version": 1, "entries": entries}, indent=2) + "\n").encode()
    path.write_bytes(raw)
    return repo, (path.relative_to(repo).as_posix(), hashlib.sha256(raw).hexdigest()), path, raw


def test_citations_of_one_path_share_the_first_read(tmp_path, monkeypatch):
    """A record and a campaign summary citing one path are both judged against the bytes of the
    first read, each on its own digest and table; the next invocation reads the replacement."""
    repo, cite, path, raw = cited_manifest(tmp_path)
    replaced = json.dumps({"schema_version": 1, "entries": [entry("b/run/other.log", b"replaced")]}).encode()
    rows = [{k: e[k] for k in ("name", "size", "sha256")} for e in json.loads(raw)["entries"]]
    table = "\n".join(es.stored_table(rows)).replace("`b/run/x.log`", "`b/run/y.log`")
    exp = repo / "sim/x-pex"
    for sub_dir, digest in (("records", cite[1]), ("campaigns", hashlib.sha256(replaced).hexdigest())):
        (exp / sub_dir).mkdir(parents=True)
        (exp / sub_dir / f"{RID}.md").write_text(f"{cite[0]} (manifest sha256 `{digest}`)\n\n{table}\n")
    opened = track_opens(monkeypatch, {path}, replaced)
    read = lint.manifest_reader()
    record = (exp / "records" / f"{RID}.md").read_text()
    lacks = "Stored evidence table lacks manifest object(s) ['b/run/x.log']"
    extra = "Stored evidence table lists object(s) not in the manifest ['b/run/y.log']"
    assert lint.check_stored_summary(record, RID, repo, read) == [f"{RID}: {lacks}", f"{RID}: {extra}"]
    ident = f"campaigns/{RID}.md"
    assert lint.check_campaign_summaries(sorted((repo / "sim").iterdir()), read) == [
        f"x-pex: {ident}: manifest sha256 does not match the one cited",
        f"x-pex: {ident}: {lacks}", f"x-pex: {ident}: {extra}"]
    assert opened == [path]
    later = lint.check_stored_summary(record, RID, repo, lint.manifest_reader())
    assert later[0] == f"{RID}: manifest sha256 does not match the one cited"
    assert any("'b/run/other.log'" in p for p in later)
    assert opened == [path] * 2


def test_a_valid_citation_is_read_once(tmp_path, monkeypatch):
    repo, cite, path, _ = cited_manifest(tmp_path)
    opened = track_opens(monkeypatch, {path})
    data, problems = lint.load_cited_manifest(cite, "x", repo)
    assert problems == [] and [e["name"] for e in data["entries"]] == ["b/run/x.log"]
    assert opened == [path]


def test_a_manifest_replaced_after_the_first_read_cannot_supply_the_entries(tmp_path, monkeypatch):
    """The digest and the entries come from the same read. Hashed from one read and parsed from
    another, a manifest replaced in between was accepted under the cited digest and its record
    checked against the replacement's entries."""
    repo, cite, path, _ = cited_manifest(tmp_path)
    replaced = json.dumps({"schema_version": 1, "entries": [entry("b/run/other.log", b"replaced")]}).encode()
    opened = track_opens(monkeypatch, {path}, replaced)
    data, problems = lint.load_cited_manifest(cite, "x", repo)
    assert problems == [] and [e["name"] for e in data["entries"]] == ["b/run/x.log"]
    assert opened == [path]


def test_a_digest_mismatch_is_reported_and_the_manifest_is_still_checked(tmp_path, monkeypatch):
    """A wrong citation digest does not hide the manifest: the record's Stored evidence table is
    still checked against the entries read with that digest."""
    repo, cite, path, raw = cited_manifest(tmp_path)
    rows = [{"name": e["name"], "size": e["size"], "sha256": e["sha256"]} for e in json.loads(raw)["entries"]]
    summary = (f"manifests/artifacts/{cite[0]} (manifest sha256 `{'0' * 64}`)\n\n"
               + "\n".join(es.stored_table(rows)) + "\n")
    opened = track_opens(monkeypatch, {path})
    assert lint.check_stored_summary(summary, "x", repo) == ["x: manifest sha256 does not match the one cited"]
    problems = lint.check_stored_summary(summary.replace("`b/run/x.log`", "`b/run/y.log`"), "x", repo)
    assert problems[0] == "x: manifest sha256 does not match the one cited"
    assert any("Stored evidence table lacks manifest object(s)" in p for p in problems)
    data, problems = lint.load_cited_manifest((cite[0], "0" * 64), "x", repo)
    assert problems == ["x: manifest sha256 does not match the one cited"]
    assert [e["name"] for e in data["entries"]] == ["b/run/x.log"]
    assert opened == [path] * 3


def test_a_missing_cited_manifest_is_reported_without_a_read(tmp_path, monkeypatch):
    repo, cite, path, _ = cited_manifest(tmp_path)
    path.unlink()
    opened = track_opens(monkeypatch, {path})
    assert lint.load_cited_manifest(cite, "x", repo) == (None, [f"x: cited manifest {cite[0]} is missing"])
    assert opened == []


def test_unreadable_manifest_is_reported_for_each_citation_and_retried_next_run(stored, monkeypatch):
    sim, record, manifest = stored
    campaigns = sim / "smoke-inverter/campaigns"
    campaigns.mkdir()
    (campaigns / "summary.md").write_text(record.read_text())
    read_bytes = Path.read_bytes
    attempts = 0

    def fail_first_read(path):
        nonlocal attempts
        if path == manifest:
            attempts += 1
            if attempts == 1:
                raise PermissionError("permission denied")
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", fail_first_read)
    finding = f"{manifest.name}: unreadable manifest JSON (permission denied)"
    assert lint.lint_all(sim) == [
        f"smoke-inverter: {record.stem}: {finding}",
        f"smoke-inverter: campaigns/summary.md: {finding}",
    ]
    assert attempts == 1
    assert lint.lint_all(sim) == []
    assert attempts == 2


@pytest.mark.parametrize("raw", [
    b"{",
    b"[]",
    b'{"schema_version": 2, "entries": []}',
    b'{"schema_version": 1, "entries": []}\xff',
], ids=["truncated", "not-an-object", "wrong-schema-version", "not-text"])
def test_an_unusable_cited_manifest_keeps_the_path_loaders_diagnostic(tmp_path, monkeypatch, raw):
    """Unusable bytes are reported exactly as the path-based loader reports them, from the one read."""
    repo, cite, path, _ = cited_manifest(tmp_path, raw=raw)
    captured, _, expected = am.read_manifest(path)
    assert captured == raw
    opened = track_opens(monkeypatch, {path})
    data, problems = lint.load_cited_manifest(cite, "x", repo)
    assert data is None and problems == [f"x: {p}" for p in expected]
    assert opened == [path]


def test_invalid_entries_are_reported_and_the_manifest_is_still_usable(tmp_path, monkeypatch):
    repo, cite, path, raw = cited_manifest(tmp_path, entries=[{"sha256": "x"}])
    captured, _, expected = am.read_manifest(path)
    assert captured == raw
    opened = track_opens(monkeypatch, {path})
    data, problems = lint.load_cited_manifest(cite, "x", repo)
    assert data["entries"] == [{"sha256": "x"}] and problems == [f"x: {p}" for p in expected]
    assert any("entry 0" in p for p in problems)
    assert opened == [path]


def test_the_cited_digest_is_over_the_bytes_on_disk_not_the_decoded_text(tmp_path, monkeypatch):
    """A manifest committed with CRLF line endings: the digest is of the raw bytes, while the
    validator parses the text `read_text()` gives, with LF only."""
    entries = [entry("b/run/x.log", b"stored bytes")]
    lf = (json.dumps({"schema_version": 1, "entries": entries}, indent=2) + "\n").encode()
    repo, cite, path, raw = cited_manifest(tmp_path, raw=lf.replace(b"\n", b"\r\n"))
    assert raw != lf and path.read_text() == lf.decode()
    opened = track_opens(monkeypatch, {path})
    data, problems = lint.load_cited_manifest(cite, "x", repo)
    assert problems == [] and data["entries"] == entries
    assert opened == [path]
    opened.clear()
    data, problems = lint.load_cited_manifest((cite[0], hashlib.sha256(lf).hexdigest()), "x", repo)
    assert problems == ["x: manifest sha256 does not match the one cited"] and data["entries"] == entries
    assert opened == [path]


@pytest.mark.parametrize("raw", [
    b'{\r\n"schema_version": 1,\r\n"entries": [\r\n',
    json.dumps({"schema_version": 1, "entries": [entry("b/run/café.log", b"x")]}, ensure_ascii=False).encode(),
    b'{"schema_version": 1, "entries": []}\xff',
], ids=["crlf", "non-ascii", "not-text"])
def test_the_manifest_reader_decodes_as_read_text_does(tmp_path, raw):
    """`read_manifest` returns the file's bytes as they are on disk and parses the text
    `Path.read_text()` gives for them (locale encoding, universal newlines). The reference is
    `read_text()` itself; the CRLF case is truncated so that its diagnostic's character offset
    depends on the newline translation."""
    _, _, path, _ = cited_manifest(tmp_path, raw=raw)
    try:
        expected = json.loads(path.read_text()), []
    except ValueError as exc:
        expected = None, [f"{path.name}: unreadable manifest JSON ({exc})"]
    assert am.read_manifest(path) == (raw, *expected)


def test_read_manifest_keeps_its_diagnostic_for_a_missing_file(tmp_path):
    raw, data, problems = am.read_manifest(tmp_path / "b-run.manifest.json")
    assert raw is None and data is None and len(problems) == 1
    assert problems[0].startswith("b-run.manifest.json: unreadable manifest JSON (")


# ---- one read per record (#723) ------------------------------------------------------------------

def test_a_stored_record_is_read_once(stored, monkeypatch):
    """`lint_all` opens a stored record once: the header check and the Stored evidence table
    check read the same text, where the table check reopened the file the header had just parsed."""
    sim, rec, _ = stored
    opened = track_opens(monkeypatch, {rec})
    assert lint.lint_all(sim) == []
    assert opened == [rec]


def test_a_record_replaced_after_its_first_read_cannot_supply_the_table(stored, monkeypatch):
    """The header fields and the table come from the same read. Parsed from one read and taken
    from another, a record replaced in between had its Links citation resolved against one
    version and its table checked against the replacement's."""
    sim, rec, _ = stored
    replaced = "\n".join(l for l in rec.read_text().splitlines() if "evidence.json`" not in l or "|" not in l) + "\n"
    opened = track_opens(monkeypatch, {rec}, replaced.encode())
    assert lint.lint_all(sim) == []
    assert opened == [rec]


# ---- one read of the PDK pin file per lint, on demand (#759) -------------------------------------


def test_a_lint_of_stored_citations_only_never_opens_the_pdk_pin_file(stored, monkeypatch):
    """The pin file is read on demand, and only a committed frozen matrix is judged against a
    pin: a record citing stored evidence is checked by its manifest and table alone, so a tree
    of nothing but stored citations opens `sim/pdk-pins.json` not once."""
    sim, _, _ = stored
    assert not list(sim.glob("*/corners/*"))
    opened = track_opens(monkeypatch, {mx.PDK_PINS_JSON})
    assert lint.lint_all(sim) == []
    assert opened == []


# ---- gitignore and repo hygiene ----------------------------------------------------------------

def test_new_corner_logs_and_stage_are_git_ignored():
    for rel in ("sim/smoke-inverter/corners/20990101-000000-abcdef0/tt_27c_3.30v.log",
                "sim/.work/.stage/smoke-inverter/x/report.json"):
        r = subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", rel])
        assert r.returncode == 0, rel


def test_no_storage_locations_in_committed_manifests():
    r = subprocess.run(["git", "-C", str(REPO), "grep", "-nE", "s3://|arn:aws:", "--", "manifests/"],
                       capture_output=True, text=True)
    assert r.returncode == 1 and r.stdout == ""


def test_store_cli_refuses_a_tracked_staging_dir(monkeypatch, capsys):
    sys.path.insert(0, str(REPO / "sim"))
    import run_store_evidence

    monkeypatch.setattr(es, "preflight", lambda: (_ for _ in ()).throw(AssertionError("must refuse first")))
    assert run_store_evidence.main(["smoke-inverter", str(REPO / "sim/smoke-inverter/testbench")]) == 3
    assert "tracked tree" in capsys.readouterr().err
