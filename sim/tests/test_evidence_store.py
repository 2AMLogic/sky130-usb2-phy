"""Artifact-store evidence path: fail-closed preflight, store failures, manifest records, manifest lint.

`klt artifact put` and the broker are always stubbed (conftest.py); nothing here reaches a store.
"""

import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from conftest import track_opens
from harness import artifact_manifest as am, evidence_lint as lint, evidence_store as es, matrix as mx, runner
from test_harness import sandbox, stub_klt  # noqa: F401  (fixtures)

REPO = Path(__file__).resolve().parents[2]
REAL_PREFLIGHT = es.preflight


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


def test_preflight_put_verb_missing(monkeypatch):
    monkeypatch.setenv(es.BROKER_ENV, "http://127.0.0.1:9")
    monkeypatch.setattr(es.shutil, "which", lambda n: "/bin/klt")
    monkeypatch.setattr(es.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 2, "", "invalid choice"))
    with pytest.raises(es.StoreUnavailable, match="no `artifact put` verb"):
        REAL_PREFLIGHT()


def test_preflight_broker_unreachable_and_url_never_echoed(monkeypatch):
    url = "http://127.0.0.1:9/secret-path"
    monkeypatch.setenv(es.BROKER_ENV, url)
    monkeypatch.setattr(es.shutil, "which", lambda n: "/bin/klt")
    monkeypatch.setattr(es.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""))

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
    n = {"k": 0}
    real = es.put_file

    def flaky(path, name, manifest):
        n["k"] += 1
        if n["k"] == 3:
            raise es.StoreUnavailable("klt artifact put failed (exit 1)")
        real(path, name, manifest)

    monkeypatch.setattr(es, "put_file", flaky)
    before = written(sandbox)
    with pytest.raises(es.StoreUnavailable):
        runner.run("smoke-inverter", "batch", True, {})
    assert written(sandbox) == before
    assert not (sandbox.parent / "manifests").exists()
    staged = list((sandbox.parent / "work/.stage/smoke-inverter").glob("*/*.log"))
    assert len(staged) == 45  # kept for a retry


def test_run_corners_exits_4_when_store_unavailable(monkeypatch, capsys):
    sys.path.insert(0, str(REPO / "sim"))
    import run_corners

    def boom(*a, **k):
        raise es.StoreUnavailable("no broker")

    monkeypatch.setattr(runner, "run", boom)
    assert run_corners.main(["smoke-inverter"]) == 4
    assert "nothing was recorded" in capsys.readouterr().err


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


def test_zero_byte_file_is_listed_not_stored(sandbox, monkeypatch, tmp_path):
    stage = tmp_path / "st"
    stage.mkdir()
    (stage / "a.txt").write_bytes(b"abc")
    (stage / "empty.txt").write_bytes(b"")
    rows = es.store_files("smoke-inverter", "20261023-000000-abcdef0",
                          {"b/r/a.txt": stage / "a.txt", "b/r/empty.txt": stage / "empty.txt"}, tmp_path / "m.json")
    assert {r["name"]: r["size"] for r in rows} == {"b/r/a.txt": 3, "b/r/empty.txt": 0}
    assert len(json.loads(es.manifest_path("smoke-inverter", "20261023-000000-abcdef0").read_text())["entries"]) == 1


def test_store_run_seals_stages_uploads_and_cites_the_published_manifest(sandbox, monkeypatch):
    """The one packaging sequence both runners call, pinned: the `files` digests, the evidence.json
    bytes, the staging paths and artifact names, the upload order and the returned digests."""
    uploads = []
    real = es.put_file

    def put(path, name, manifest):
        uploads.append(name)
        real(path, name, manifest)

    monkeypatch.setattr(es, "put_file", put)
    rid = "20261023-000000-abcdef0"
    stage = runner.WORK_DIR / ".stage" / "x-bench" / rid
    manifest = {"schema": "x/1", "record_id": rid, "experiment": "x-bench", "status": "PASS", "snapshot_sha256": "s"}
    payload = {"b.json": b"{}", "a.txt": b"abc", "empty.txt": b""}
    esha, msha, rows = es.store_run("x-bench", rid, stage, payload, manifest)
    sealed = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    assert manifest["files"] == {"a.txt": runner.sha256_bytes(b"abc"), "b.json": runner.sha256_bytes(b"{}"),
                                 "empty.txt": runner.sha256_bytes(b"")}
    assert sorted(p.name for p in stage.iterdir()) == ["a.txt", "b.json", "empty.txt", "evidence.json"]
    assert (stage / "evidence.json").read_text() == sealed and (stage / "a.txt").read_bytes() == b"abc"
    assert uploads == [f"x-bench/{rid}/a.txt", f"x-bench/{rid}/b.json", f"x-bench/{rid}/evidence.json"]  # by name; the empty member is listed, not put
    names = [f"x-bench/{rid}/{n}" for n in ("a.txt", "b.json", "empty.txt", "evidence.json")]
    assert [r["name"] for r in rows] == names
    assert {r["name"]: (r["size"], r["sha256"]) for r in rows}[f"x-bench/{rid}/a.txt"] == (3, runner.sha256_bytes(b"abc"))
    assert esha == runner.sha256_bytes(sealed.encode())
    published = es.manifest_path("x-bench", rid)
    assert msha == runner.sha256_file(published)
    assert published.read_bytes() == (stage.parent / f"{rid}.manifest.json").read_bytes()


def test_rerun_of_a_stored_manifest_is_refused(sandbox, monkeypatch, tmp_path):
    stub_klt(monkeypatch, tmp_path)
    runner.run("smoke-inverter", "batch", True, {})
    rid = new_record(sandbox).stem
    with pytest.raises(es.StoreUnavailable, match="append-only"):
        es.store_files("smoke-inverter", rid, {}, tmp_path / "other.json")


# ---- lint of manifest-based records -----------------------------------------------------------

@pytest.fixture
def stored(sandbox, monkeypatch, tmp_path):
    stub_klt(monkeypatch, tmp_path)
    runner.run("smoke-inverter", "batch", True, {})
    rec = new_record(sandbox)
    return sandbox, rec, es.manifest_path("smoke-inverter", rec.stem)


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


def test_historical_records_are_unchanged_by_the_new_rules():
    assert lint.lint_all(REPO / "sim") == []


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
    g = ["git", "-C", str(r), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run([*g, "init", "-q", "-b", "main"], check=True)
    subprocess.run([*g, "add", "-A"], check=True)
    subprocess.run([*g, "commit", "-qm", "b"], check=True)
    return r


def test_check_accepts_a_clean_manifest(tmp_path):
    r = make_repo(tmp_path, [entry("b/run/x.log", b"stored bytes")], {"sim/b/testbench/tb.json": b"{}"})
    assert am.check_repo(r) == []


@pytest.mark.parametrize("mutate,needle", [
    (lambda e: e.update(uri="s3://bucket/" + e["sha256"]), "not artifact:<key>"),
    (lambda e: e.update(uri="https://x.example/" + e["sha256"]), "not artifact:<key>"),
    (lambda e: e.pop("kind"), "missing kind"),
    (lambda e: e.update(size=0), "positive integer"),
    (lambda e: e.update(extra=1), "unknown field"),
    (lambda e: e.update(uri="artifact:evidence/o__r/" + "0" * 64), "does not end in"),
])
def test_check_rejects_bad_entries(tmp_path, mutate, needle):
    e = entry("b/run/x.log", b"stored bytes")
    mutate(e)
    r = make_repo(tmp_path, [e])
    assert any(needle in p for p in am.check_repo(r))


def test_check_rejects_committed_bytes_by_sha_and_by_name(tmp_path):
    data = b"ngspice log contents"
    by_sha = make_repo(tmp_path / "a", [entry("b/run/x.log", data)], {"sim/b/corners/run/other.log": data})
    assert any("has its bytes committed" in p for p in am.check_repo(by_sha))
    by_name = make_repo(tmp_path / "b", [entry("b/run/x.log", data)], {"sim/b/corners/run/x.log": b"different"})
    assert any("also committed" in p for p in am.check_repo(by_name))


def test_frozen_copy_of_a_committed_source_is_not_a_duplicate(tmp_path):
    tb = b'{"tb": 1}'
    r = make_repo(tmp_path, [entry("b/run/tb.json", tb)], {"sim/b/testbench/tb.json": tb})
    assert am.check_repo(r) == []


def test_out_of_scope_identical_bytes_are_never_hashed(tmp_path, monkeypatch):
    """The perf contract behind #428: a byte-identical committed source outside the entry's
    run scope is skipped before any stat or sha256 read, not hashed and discarded."""
    tb = b'{"tb": 1}'
    r = make_repo(tmp_path, [entry("b/run/tb.json", tb)], {"sim/b/testbench/tb.json": tb})
    monkeypatch.setattr(am, "sha256_file", lambda *a, **k: pytest.fail("hashed an out-of-scope file"))
    assert am.check_repo(r) == []


@pytest.mark.parametrize("name", [None, "tb.json"], ids=["unnamed", "short-name"])
def test_unscoped_entry_flags_duplicate_bytes_anywhere(tmp_path, name):
    """An entry with no run directory (`name` missing or with fewer than three segments)
    still flags its bytes committed anywhere outside manifests/."""
    data = b"loose bytes"
    e = entry("b/run/tb.json", data)
    if name is None:
        e.pop("name")
    else:
        e["name"] = name
    r = make_repo(tmp_path, [e], {"docs/notes/tb.json": data})
    assert any("has its bytes committed" in p for p in am.check_repo(r))


def test_cli_exit_codes(tmp_path):
    ok = make_repo(tmp_path / "a", [entry("b/run/x.log", b"abc")])
    bad = make_repo(tmp_path / "b", [entry("b/run/x.log", b"abc", uri="s3://b/k")])
    script = str(REPO / "scripts/check_artifact_manifests.py")
    assert subprocess.run([sys.executable, script, str(ok)], capture_output=True).returncode == 0
    assert subprocess.run([sys.executable, script, str(bad)], capture_output=True).returncode == 1


# ---- one split of the tracked paths per repository check (#743) --------------------------------

def test_tracked_paths_are_split_once_across_manifests(tmp_path, monkeypatch):
    """Two manifests, each with a committed duplicate of its own: `check_repo` splits the tracked
    paths once for every manifest's scan, not once per manifest, keeping Git's order and the
    `manifests/` exclusion, and each still reports exactly the duplicate it reports on its own."""
    r = make_repo(tmp_path, [entry("bench-a/rid-a/x.log", b"stored bytes")],
                  {"sim/bench-a/corners/rid-a/x.log": b"different",
                   "sim/bench-b/corners/rid-b/other.log": b"loose bytes"},
                  manifests={"c-run.manifest.json": [entry("bench-b/rid-b/c.log", b"loose bytes")]})
    prepared = []
    real = am.tracked_parts

    def recording(tracked):
        prepared.append(real(tracked))
        return prepared[-1]

    monkeypatch.setattr(am, "tracked_parts", recording)
    problems = am.check_repo(r)
    assert len(prepared) == 1
    assert [rel for rel, _, _, _ in prepared[0]] == [p for p in am.tracked_files(r)[0]
                                                     if not p.startswith("manifests/")]
    sha = hashlib.sha256(b"loose bytes").hexdigest()[:12]
    assert problems == [f"b-run.manifest.json: stored object bench-a/rid-a/x.log "
                        f"is also committed at sim/bench-a/corners/rid-a/x.log",
                        f"c-run.manifest.json: stored object bench-b/rid-b/c.log (sha256 {sha}...) "
                        f"has its bytes committed at sim/bench-b/corners/rid-b/other.log"]


# ---- one read per cited manifest (#630) ---------------------------------------------------------

def cited_manifest(tmp_path, raw=None, entries=None, name="b-run.manifest.json"):
    """`(repo, cite, path, raw)`: one manifest committed under `repo/manifests/artifacts/<name>`
    and the `manifest_cite` citation of exactly its bytes."""
    repo = tmp_path / "repo"
    path = repo / "manifests/artifacts" / name
    path.parent.mkdir(parents=True)
    if raw is None:
        entries = [entry("b/run/x.log", b"stored bytes")] if entries is None else entries
        raw = (json.dumps({"schema_version": 1, "entries": entries}, indent=2) + "\n").encode()
    path.write_bytes(raw)
    return repo, (path.relative_to(repo).as_posix(), hashlib.sha256(raw).hexdigest()), path, raw


def test_each_cited_manifest_is_read_once_per_citation(monkeypatch):
    """`lint_all` resolves every manifest citation in the committed records through one open of
    the cited file, where hashing it and then parsing it through the path-based loader took two."""
    resolved = []
    real = lint.load_cited_manifest

    def counting(cite, ident, repo):
        resolved.append(repo / cite[0])
        return real(cite, ident, repo)

    monkeypatch.setattr(lint, "load_cited_manifest", counting)
    opened = track_opens(monkeypatch, (REPO / "manifests/artifacts").glob("*.manifest.json"))
    assert lint.lint_all(REPO / "sim") == []
    assert resolved and Counter(opened) == Counter(resolved)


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


@pytest.mark.parametrize("raw", [
    b"{",
    b"[]",
    b'{"schema_version": 2, "entries": []}',
    b'{"schema_version": 1, "entries": []}\xff',
], ids=["truncated", "not-an-object", "wrong-schema-version", "not-text"])
def test_an_unusable_cited_manifest_keeps_the_path_loaders_diagnostic(tmp_path, monkeypatch, raw):
    """Unusable bytes are reported exactly as the path-based loader reports them, from the one read."""
    repo, cite, path, _ = cited_manifest(tmp_path, raw=raw)
    expected = am.load_manifest(path)
    opened = track_opens(monkeypatch, {path})
    data, problems = lint.load_cited_manifest(cite, "x", repo)
    assert data is None and problems == [f"x: {p}" for p in expected[1]]
    assert opened == [path]


def test_invalid_entries_are_reported_and_the_manifest_is_still_usable(tmp_path, monkeypatch):
    repo, cite, path, _ = cited_manifest(tmp_path, entries=[{"sha256": "x"}])
    expected = am.load_manifest(path)
    opened = track_opens(monkeypatch, {path})
    data, problems = lint.load_cited_manifest(cite, "x", repo)
    assert data["entries"] == [{"sha256": "x"}] and problems == [f"x: {p}" for p in expected[1]]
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
    b'{"schema_version": 1, "entries": []}\r\n\r\n',
    '{"schema_version": 1, "entries": [{"name": "b/run/café.log"}]}\n'.encode(),
    b'{"schema_version": 1, "entries": []}\xff',
], ids=["crlf", "non-ascii", "not-text"])
def test_the_bytes_validator_decodes_as_read_text_does(tmp_path, raw):
    """`load_manifest_bytes` is `load_manifest` without the file read: the same text decoding
    (locale encoding, universal newlines) and the same diagnostics for the same bytes."""
    _, _, path, _ = cited_manifest(tmp_path, raw=raw)
    assert am.load_manifest_bytes(raw, path.name) == am.load_manifest(path)


def test_load_manifest_keeps_its_diagnostic_for_an_unreadable_file(tmp_path):
    data, problems = am.load_manifest(tmp_path / "b-run.manifest.json")
    assert data is None and len(problems) == 1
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


def test_store_cli_refuses_a_tracked_staging_dir(tmp_path, monkeypatch, capsys):
    sys.path.insert(0, str(REPO / "sim"))
    import run_store_evidence

    monkeypatch.setattr(es, "preflight", lambda: (_ for _ in ()).throw(AssertionError("must refuse first")))
    assert run_store_evidence.main(["smoke-inverter", str(REPO / "sim/smoke-inverter/testbench")]) == 3
    assert "tracked tree" in capsys.readouterr().err
