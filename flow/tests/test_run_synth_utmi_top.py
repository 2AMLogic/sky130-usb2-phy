"""Mocked tests for the real top's synthesis request (`flow/run_synth_utmi_top.py`, #558).

`main` reads the committed `request-synth-usb_utmi_top.json` ONCE, resolves it
through the shared `run_flow.resolve_synth` (issue #558) -- each source
rewritten to an absolute path, the corner left exactly as committed -- and
serializes it once (issue #1049). `synth_once` writes those same bytes into
each fresh scratch directory and the archive keeps them too, so both runs of
the reproducibility experiment and their record describe one request. The
resolver itself is pinned in `test_run_flow_requests.py`; these pin what this
driver adds around it -- the fresh scratch directory, the `klt` argv, the
request filename, the returned netlist path, and a record that cites the
bytes it used.

No klt, no PDK, no network.
"""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
import check_records  # noqa: E402
from harness.integrity import prefixed_sha256_file  # noqa: E402
from record_projections import fv_counts  # noqa: E402
import run_flow  # noqa: E402
import run_synth_utmi_top as rs  # noqa: E402
from utmi_port_suite import PORT_SUITE_KLT, UTMI_PORT_TESTS  # noqa: E402

NOMINAL = json.loads((FLOW_DIR / "corners.json").read_text())["nominal"]
DEFAULT_SCRATCH = rs.SCRATCH  # captured before the fixture below redirects it
TEMPLATE = rs.SYNTH_REQUEST  # the committed template, before a test redirects the driver


def suite_report(names=UTMI_PORT_TESTS, skipped=()) -> dict:
    """A klt report of the port suite: `names` passed, `skipped` were not run."""
    tests = [{"name": n, "status": "passed"} for n in names]
    tests += [{"name": n, "status": "skipped"} for n in skipped]
    return {
        "status": "pass",
        "testbench": "test_usb_utmi_top",
        "test_count": len(tests),
        "passed_count": len(names),
        "failed_count": 0,
        "skipped_count": len(skipped),
        "tests": tests,
    }


def expected_request() -> dict:
    doc = run_flow.load_json(rs.SYNTH_REQUEST)
    return {**doc, "sources": [str((FLOW_DIR / s).resolve()) for s in doc["sources"]]}


def committed_request_bytes() -> bytes:
    """What `main` hands both runs: the committed template, resolved and serialized."""
    return run_flow.json_bytes(run_flow.resolve_synth(rs.SYNTH_REQUEST.read_text(encoding="utf-8")))


@pytest.fixture(autouse=True)
def scratch(tmp_path, monkeypatch) -> Path:
    """Redirect the driver's scratch root to tmp_path for every test in this module."""
    root = tmp_path / "utmi-top"
    monkeypatch.setattr(rs, "SCRATCH", root)
    return root


def test_committed_request_and_default_scratch():
    assert rs.SYNTH_REQUEST == FLOW_DIR / "request-synth-usb_utmi_top.json"
    assert DEFAULT_SCRATCH == run_flow.BUILD_DIR / "utmi-top"


def test_request_bytes_are_the_ordinary_serialization_of_the_resolved_request():
    """The request contract: the committed template, sources made absolute, `indent=2`, a newline."""
    assert committed_request_bytes() == (json.dumps(expected_request(), indent=2) + "\n").encode("utf-8")
    assert json.loads(committed_request_bytes()) == expected_request()


def test_request_bytes_keep_the_committed_corner_and_key_order():
    written = json.loads(committed_request_bytes())
    template = run_flow.load_json(rs.SYNTH_REQUEST)
    assert written["pdk"] == template["pdk"]  # no override: the template corner
    assert written["pdk"]["corner"] == NOMINAL
    assert list(written) == list(template) and list(written["pdk"]) == list(template["pdk"])


@pytest.mark.parametrize("tag", ["run-a", "run-b"])
def test_synth_once_writes_the_request_bytes_and_returns_the_paths(tmp_path, monkeypatch, tag):
    netlist_path = {
        "path": f"flow/build/utmi-top/{tag}/.klt/synthesize/usb_utmi_top.v",
        "scope": "repo",
    }
    calls = record_run_klt(monkeypatch, {"status": "ok", "netlist_path": netlist_path})
    envelope, netlist = rs.synth_once(tag, committed_request_bytes(), {})
    work = tmp_path / "utmi-top" / tag
    assert calls == [{"args": ["synthesize", "request-synth.json"], "cwd": work}]
    assert netlist == (run_flow.REPO_ROOT / netlist_path["path"]).resolve()
    assert envelope == {"status": "ok", "netlist_path": netlist_path}
    assert (work / "request-synth.json").read_bytes() == committed_request_bytes()
    assert sorted(p.name for p in work.iterdir()) == ["request-synth.json"]


def test_synth_once_accepts_a_plain_netlist_path(monkeypatch):
    record_run_klt(monkeypatch, {"status": "ok", "netlist_path": "/plain/a.v"})
    _, netlist = rs.synth_once("run-a", committed_request_bytes(), {})
    assert netlist == Path("/plain/a.v")  # the plain-string path shape


def test_synth_once_starts_from_a_fresh_scratch_dir(tmp_path, monkeypatch):
    work = tmp_path / "utmi-top" / "run-a"
    stale = work / ".klt" / "synthesize" / "stale.v"
    stale.parent.mkdir(parents=True)
    stale.write_text("stale")
    record_run_klt(monkeypatch, {"status": "ok", "netlist_path": "/plain/a.v"})
    rs.synth_once("run-a", committed_request_bytes(), {})
    assert not stale.exists()
    assert sorted(p.name for p in work.iterdir()) == ["request-synth.json"]


def test_two_runs_write_the_same_request_bytes_in_separate_scratch_dirs(tmp_path, monkeypatch):
    record_run_klt(monkeypatch, {"status": "ok", "netlist_path": "/plain/a.v"})
    rs.synth_once("run-a", committed_request_bytes(), {})
    rs.synth_once("run-b", committed_request_bytes(), {})
    a = tmp_path / "utmi-top" / "run-a" / "request-synth.json"
    b = tmp_path / "utmi-top" / "run-b" / "request-synth.json"
    assert a.read_bytes() == b.read_bytes() == committed_request_bytes()


EXTERNAL_RUN = "run-0f1e2d3c"
RUN_DIR = f".klt/synthesize/{EXTERNAL_RUN}"
ABSENT = object()


def external_envelope() -> dict:
    """What the installed klt answers for a request under git-ignored `flow/build/` (#957).

    No path to chain (`netlist_path` is `{"path": None, "scope": "external"}`),
    but the netlist is in the run directory the response's `run_id` names, next
    to the request file.
    """
    return {
        "status": "ok",
        "netlist_path": {"path": None, "scope": "external"},
        "run_id": EXTERNAL_RUN,
        "hdl_toplevel": rs.TOP,
    }


def record_run_klt(monkeypatch, envelope: dict, files: dict[str, str] | None = None) -> list[dict]:
    """Answer `run_klt` with a copy of `envelope`, leaving any `files` (relative to its cwd) on disk.

    Returns the list each call's `args` and `cwd` are recorded in.
    """
    calls: list[dict] = []

    def fake(args, cwd, env, klt_cmd=None):
        calls.append({"args": list(args), "cwd": cwd})
        for rel, text in (files or {}).items():
            (Path(cwd) / rel).parent.mkdir(parents=True, exist_ok=True)
            (Path(cwd) / rel).write_text(text)
        return dict(envelope)

    monkeypatch.setattr(run_flow, "run_klt", fake)
    return calls


def located(tmp_path, tag="run-a") -> Path:
    """The absolute netlist path in the mock synthesis run directory."""
    return (tmp_path / "utmi-top" / tag / RUN_DIR / f"{rs.TOP}_synth.v").resolve()


def test_synth_once_locates_an_external_netlist_from_the_run_id(tmp_path, monkeypatch):
    text = f"module {rs.TOP}; endmodule\n"
    calls = record_run_klt(monkeypatch, external_envelope(), {f"{RUN_DIR}/{rs.TOP}_synth.v": text})
    envelope, netlist = rs.synth_once("run-a", committed_request_bytes(), {})
    assert calls == [{"args": ["synthesize", "request-synth.json"], "cwd": tmp_path / "utmi-top" / "run-a"}]
    assert netlist == located(tmp_path)
    assert netlist.read_text() == text
    assert envelope == external_envelope()


def test_synth_once_refuses_an_external_netlist_that_is_not_there(tmp_path, monkeypatch):
    record_run_klt(monkeypatch, external_envelope())
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", committed_request_bytes(), {})
    assert str(located(tmp_path)) in str(raised.value)


def test_a_newer_run_directory_does_not_stand_in_for_the_netlist(tmp_path, monkeypatch):
    other = f".klt/synthesize/run-ffffff/{rs.TOP}_synth.v"
    record_run_klt(monkeypatch, external_envelope(), {other: "another run's netlist"})
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", committed_request_bytes(), {})
    message = str(raised.value)
    assert str(located(tmp_path)) in message and "run-ffffff" not in message


@pytest.mark.parametrize("run_id", [ABSENT, None, ""], ids=["absent", "null", "empty"])
def test_synth_once_refuses_an_external_netlist_without_a_run_id(monkeypatch, run_id):
    response = external_envelope()
    if run_id is ABSENT:
        del response["run_id"]
    else:
        response["run_id"] = run_id
    record_run_klt(monkeypatch, response)
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", committed_request_bytes(), {})
    assert "`synthesize.run_id`" in str(raised.value)


def test_synth_once_refuses_an_external_netlist_without_a_toplevel(monkeypatch):
    response = external_envelope()
    del response["hdl_toplevel"]
    record_run_klt(monkeypatch, response)
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", committed_request_bytes(), {})
    assert "`synthesize.hdl_toplevel`" in str(raised.value)


def test_an_external_object_that_still_carries_a_path_is_not_rebuilt(tmp_path, monkeypatch):
    """Only the pathless, redacted shape is located from `run_id`; klt documents no other.

    An `external` object that names a path is neither chained nor rebuilt from
    the run directory -- the netlist is there, in the run the `run_id` names,
    and is still not taken. Moved here from the stub driver's tests when that
    driver was retired (#1013): the redacted-path handling is this driver's.
    """
    response = external_envelope()
    response["netlist_path"] = {"path": "/elsewhere/x_synth.v", "scope": "external"}
    record_run_klt(monkeypatch, response, {f"{RUN_DIR}/{rs.TOP}_synth.v": "module x; endmodule\n"})
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", committed_request_bytes(), {})
    assert "cannot resolve" in str(raised.value)
    assert located(tmp_path).is_file()


def test_record_sources_are_the_request_sources_in_committed_order():
    """What `main` cites: the resolved request's sources, repository-relative, as committed."""
    request = run_flow.resolve_synth(rs.SYNTH_REQUEST.read_text(encoding="utf-8"))
    sources = rs.repo_sources(request)
    committed = run_flow.load_json(rs.SYNTH_REQUEST)["sources"]
    assert sources == [str((FLOW_DIR / s).resolve().relative_to(run_flow.REPO_ROOT)) for s in committed]
    assert len(sources) == 12 and all(s.startswith("rtl/usb_") for s in sources)


def test_dry_run_needs_no_pdk(capsys):
    assert rs.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "request-synth-usb_utmi_top.json" in out and "nothing executed" in out


def test_dry_run_startup_does_not_load_the_postlayout_driver():
    """The record selector comes from `run_flow`, so the driver's startup (`--dry-run`
    included) never imports the later post-layout stage (#884)."""
    probe = textwrap.dedent(
        f"""\
        import json, sys
        sys.path.insert(0, {str(FLOW_DIR)!r})
        import run_synth_utmi_top as rs
        rc = rs.main(["--dry-run"])
        print(json.dumps(dict(rc=rc, postlayout_loaded="postlayout_verify_utmi_top" in sys.modules)))
        """
    )
    proc = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.splitlines()[-1]) == {"rc": 0, "postlayout_loaded": False}


# --------------------------------------------------------------------------
# The record `main` writes: both runs, the archive and the citations agree
# --------------------------------------------------------------------------
NETLIST_TEXT = f"module {rs.TOP}(); endmodule\n"


def install_fake_synthesize(
    monkeypatch, submitted: list[bytes], after_request=None, netlist_text: str = NETLIST_TEXT
) -> None:
    """Stand in for `klt synthesize`: each run gets the redacted-path envelope klt
    gives a request under git-ignored `flow/build/` (#957), with the netlist and
    stats `main` chains left beside the request. The bytes each run was handed
    land in `submitted`; `after_request(nth run)` runs once the request is read
    -- where a real tool run sits relative to the driver."""

    def synthesize(args, cwd, env, klt_cmd=None):
        submitted.append((Path(cwd) / "request-synth.json").read_bytes())
        run_dir = Path(cwd) / RUN_DIR
        run_dir.mkdir(parents=True)
        (run_dir / f"{rs.TOP}_synth.v").write_text(netlist_text)
        (run_dir / f"{rs.TOP}_stats.json").write_text(json.dumps({"modules": {}}))
        if after_request is not None:
            after_request(len(submitted))
        return {
            **external_envelope(),
            "instance_counts_by_type": {},
            "instance_count": 0,
            "area_um2": 0,
            "sequential_area_um2": 0,
            "netlist_sha256": check_records.sha256_bytes(netlist_text.encode()).removeprefix("sha256:"),
            "provenance": {"deck": {"name": "mock"}, "klt_version": "mock"},
        }

    monkeypatch.setattr(run_flow, "run_klt", synthesize)


def record_file_reads(monkeypatch, *paths: Path) -> dict[Path, list[str]]:
    """Track reads through `Path.open`, used by `read_bytes`, `load_json` and `sha256_file`."""
    reads = {path: [] for path in paths}
    real_open = Path.open

    def spy(self, *args, **kwargs):
        mode = kwargs.get("mode", args[0] if args else "r")
        if self in reads and mode in ("r", "rb"):
            reads[self].append(mode)
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", spy)
    return reads


@pytest.fixture
def publication(tmp_path, monkeypatch) -> SimpleNamespace:
    """A repository-shaped tmp_path running the real `main`, `synth_once` and record writer.

    The committed template, the sources it names, `corners.json` and the
    verification inputs are copied under tmp_path, and every module-global the
    driver and the resolver resolve through is redirected there, so the request
    means tmp_path's RTL and a fake `klt` may edit the template mid-run without
    touching the committed one. `parsed` maps the four records already standing
    in the corner; `records` is where the new one lands.
    """
    flow = tmp_path / "flow"
    records = flow / rs.EXPERIMENT / "records"
    records.mkdir(parents=True)
    latest_synth = f"20260102-000000-abc0002-{NOMINAL}"
    parsed = {}
    for record_id, kind in [
        (latest_synth, "synthesis-only"),
        (f"20260101-000000-abc0001-{NOMINAL}", "synthesis-only"),
        (f"20260103-000000-abc0003-{NOMINAL}", "postlayout-verification"),
        ("20260104-000000-abc0004-ss_n40C_1v60", "synthesis-only"),
    ]:
        meta = {"record_id": record_id, "record_kind": kind}
        path = records / f"{record_id}.md"
        path.write_text(f"<!-- record-meta\n{json.dumps(meta)}\n-->\n")
        parsed[path] = meta

    template = flow / TEMPLATE.name
    sources = rs.repo_sources(run_flow.resolve_synth(TEMPLATE.read_text(encoding="utf-8")))
    for rel in [
        *sources,
        f"flow/{TEMPLATE.name}",
        "flow/corners.json",
        "verification/monitors.py",
        "verification/test_usb_utmi_top.py",
    ]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(rs.REPO_ROOT / rel, tmp_path / rel)
    monkeypatch.setattr(rs, "FLOW_DIR", flow)
    monkeypatch.setattr(rs, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(rs, "SYNTH_REQUEST", template)
    monkeypatch.setattr(run_flow, "FLOW_DIR", flow)  # what the resolver roots the sources at
    monkeypatch.setattr(run_flow, "resolve_pdk_root", lambda env: str(tmp_path))
    monkeypatch.setattr(rs, "liberty_cell_areas", lambda *args: {})
    monkeypatch.setattr(rs, "fv_run", lambda fv_klt, request, env: ({}, 0))
    monkeypatch.setattr(rs, "read_klt_version", lambda *args: "mock")
    return SimpleNamespace(records=records, parsed=parsed, latest_synth=latest_synth, template=template)


def written_record(pub: SimpleNamespace) -> tuple[dict, check_records.Findings]:
    """The one record `main` added under `pub.records`, parsed."""
    (written,) = set(pub.records.glob("*.md")) - pub.parsed.keys()
    findings = check_records.Findings()
    meta = check_records.extract_record_meta(written.read_text(), written, findings)
    pub.parsed[written] = meta
    return meta, findings


@pytest.fixture
def artifact_dir(publication, monkeypatch) -> Path:
    """Give the publication a known record ID so tests can watch or pre-create its archive."""

    class FixedDatetime(rs.dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 2, 1, tzinfo=tz)

    monkeypatch.setattr(rs.dt, "datetime", FixedDatetime)
    monkeypatch.setattr(run_flow, "git_revision", lambda: "a" * 40)
    return publication.records.parent / "artifacts" / f"20260201-000000-aaaaaaa-{NOMINAL}"


def test_archive_citations_match_files_in_order_without_readback(publication, artifact_dir, tmp_path, monkeypatch):
    paths = [
        artifact_dir / "functional-verification-gatelevel-report.json",
        artifact_dir / "functional-verification-rtl-report.json",
        artifact_dir / "request-gatelevel-fv.json",
        artifact_dir / "request-synth.json",
        artifact_dir / "synthesize-report.json",
    ]
    reads = record_file_reads(monkeypatch, *paths)
    install_fake_synthesize(monkeypatch, [])

    assert rs.main([]) == 0

    assert reads == {path: [] for path in paths}
    assert sorted(artifact_dir.iterdir()) == paths
    meta, _ = written_record(publication)
    assert meta["provenance"]["artifacts"] == [
        {"path": path.relative_to(tmp_path).as_posix(), "content_hash": prefixed_sha256_file(path)}
        for path in [*paths, tmp_path / rs.SYNTH_NETLIST_PATH]
    ]


def test_substituted_synthesis_report_is_flagged_by_lint(publication, artifact_dir, tmp_path, monkeypatch):
    report = artifact_dir / "synthesize-report.json"
    write_bytes = Path.write_bytes
    original: list[bytes] = []

    def substitute_after_write(path, data):
        size = write_bytes(path, data)
        if path == report:
            original.append(data)
            write_bytes(path, b'{"substituted": true}\n')
        return size

    monkeypatch.setattr(Path, "write_bytes", substitute_after_write)
    monkeypatch.setattr(check_records, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(rs, "fv_run", lambda *args: (suite_report(), 0))
    install_fake_synthesize(monkeypatch, [])
    assert rs.main([]) == 0

    meta, findings = written_record(publication)
    (payload,) = original
    rel = report.relative_to(tmp_path).as_posix()
    assert {"path": rel, "content_hash": check_records.sha256_bytes(payload)} in meta["provenance"]["artifacts"]
    record = publication.records / f"{meta['record_id']}.md"
    check_records.check_synthesis_only(meta, record, findings, reads=check_records.FileReads())
    ((tag, message),) = findings.items
    assert tag == "synthesis-only" and f"artifact {rel} has changed" in message


def test_publication_requires_a_fresh_artifact_directory(publication, artifact_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(check_records, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(rs, "fv_run", lambda *args: (suite_report(), 0))
    install_fake_synthesize(monkeypatch, [])
    assert rs.main([]) == 0
    meta, findings = written_record(publication)
    record = publication.records / f"{meta['record_id']}.md"

    def published() -> dict[Path, bytes]:
        paths = [*artifact_dir.iterdir(), *publication.records.iterdir(), tmp_path / rs.SYNTH_NETLIST_PATH]
        return {path: path.read_bytes() for path in paths}

    before = published()
    install_fake_synthesize(monkeypatch, [], netlist_text=NETLIST_TEXT + "// a different run\n")

    with pytest.raises(FileExistsError):
        rs.main([])

    assert published() == before
    check_records.check_synthesis_only(meta, record, findings, reads=check_records.FileReads())
    assert findings.items == []


def test_overlapping_run_is_refused_and_the_chain_stays_single(publication, monkeypatch, capsys):
    ticks = iter(range(1000))

    class TickingDatetime(rs.dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 2, 1, tzinfo=tz) + rs.dt.timedelta(seconds=next(ticks))

    monkeypatch.setattr(rs.dt, "datetime", TickingDatetime)
    overlapping: list[int] = []

    def fv_run(*args):
        if not overlapping:  # a second run starts while the first is verifying
            overlapping.append(-1)
            overlapping[0] = rs.main([])
        return {}, 0

    monkeypatch.setattr(rs, "fv_run", fv_run)
    install_fake_synthesize(monkeypatch, [])

    assert rs.main([]) == 0

    assert overlapping == [2]
    assert "another run holds the writer lock" in capsys.readouterr().err
    first, _ = written_record(publication)  # exactly one record was published
    assert first["supersedes"] == publication.latest_synth
    lookup = (publication.records, NOMINAL, "synthesis-only")
    assert run_flow.latest_record_of_kind(*lookup) == first["record_id"]

    assert rs.main([]) == 0  # the lock was released

    second, _ = written_record(publication)
    assert second["supersedes"] == first["record_id"]
    assert run_flow.latest_record_of_kind(*lookup) == second["record_id"]


def test_written_record_supersedes_latest_synthesis_in_its_corner(publication, monkeypatch):
    lookups: list[str] = []

    def moving_head() -> str:  # HEAD that moves between lookups
        lookups.append(f"{len(lookups) + 1:x}" * 40)
        return lookups[-1]

    monkeypatch.setattr(run_flow, "git_revision", moving_head)
    install_fake_synthesize(monkeypatch, [])
    assert rs.main([]) == 0
    meta, findings = written_record(publication)
    assert len(lookups) == 1
    assert meta["git_revision"] == lookups[0]
    assert meta["record_id"].split("-")[2] == lookups[0][:7]
    assert meta["record_kind"] == "synthesis-only"
    assert meta["supersedes"] == publication.latest_synth
    pairs = list(publication.parsed.items())
    by_id = check_records.record_metadata_by_id(pairs)
    check_records.check_supersession_kinds(pairs, by_id, findings)
    assert findings.items == []


def test_written_record_gives_the_reproduction_result_without_the_flow_explanations(publication, monkeypatch):
    """How the flow works is explained in flow/README.md, not in each record (#2130)."""
    install_fake_synthesize(monkeypatch, [])
    assert rs.main([]) == 0
    meta, _ = written_record(publication)
    synth = meta["stages"]["synthesize"]
    assert synth["reproduction"] == {"runs": 2, "byte_identical": True, "normalisation": "none"}
    assert "area_by_cell_note" not in synth
    assert "notes" not in meta["stages"]["gate_level_functional_verification"]
    page = (publication.records / f"{meta['record_id']}.md").read_text(encoding="utf-8")
    assert "- Reproduction: 2 runs, byte_identical `true`, normalisation `none`\n" in page


def test_a_template_edited_during_run_a_reaches_neither_run_b_nor_the_record(publication, monkeypatch):
    """The reproducibility experiment is two runs of ONE request (`flow/README.md`).

    The template is read once, before either run. A template edited while run A
    synthesizes therefore lands in neither run B's request nor the archived one,
    and the record's sources and template digest describe the bytes both runs
    used. The edited file on disk is the standing-record freshness rule's to
    report (`flow/check_records.py`), against that digest.
    """
    original = TEMPLATE.read_bytes()
    request = run_flow.resolve_synth(original.decode("utf-8"))
    expected = run_flow.json_bytes(request)
    submitted: list[bytes] = []

    def reverse_sources_after_run_a(runs: int):
        if runs == 1:
            edited = json.loads(original)
            edited["sources"].reverse()
            publication.template.write_text(json.dumps(edited, indent=2) + "\n", encoding="utf-8")

    reads = record_file_reads(monkeypatch, publication.template)
    install_fake_synthesize(monkeypatch, submitted, after_request=reverse_sources_after_run_a)
    assert rs.main([]) == 0

    assert reads[publication.template] == ["rb"]  # the one read, before run A
    assert submitted == [expected, expected]
    (archived,) = publication.records.parent.glob(f"artifacts/*/request-synth.json")
    assert archived.read_bytes() == expected
    assert publication.template.read_bytes() != original  # the edit happened, and reached nothing
    meta, findings = written_record(publication)
    assert findings.items == []
    assert meta["design"]["sources"] == rs.repo_sources(request)  # the committed order
    assert meta["design"]["sources"] == [s.removeprefix("../") for s in json.loads(original)["sources"]]
    (template_input,) = [i for i in meta["provenance"]["inputs"] if i["path"].endswith(TEMPLATE.name)]
    assert template_input["content_hash"] == check_records.sha256_bytes(original)
    assert template_input["content_hash"] != run_flow.sha256_file(publication.template)


def test_matrix_and_fv_templates_are_read_once_and_pinned_as_used(publication, tmp_path, monkeypatch):
    """The record cites the bytes `main` parsed, so a mid-run edit goes stale (#1161)."""
    corners = publication.records.parent.parent / "corners.json"
    rtl = tmp_path / "verification" / rs.RTL_FV_REQUEST.name
    gatelevel = publication.records.parent / rs.FV_TEMPLATE.name
    shutil.copyfile(rs.RTL_FV_REQUEST, rtl)
    shutil.copyfile(rs.FV_TEMPLATE, gatelevel)
    monkeypatch.setattr(rs, "RTL_FV_REQUEST", rtl)
    monkeypatch.setattr(rs, "FV_TEMPLATE", gatelevel)
    # Cite repository-relative paths, and resolve them in the same tree.
    monkeypatch.setattr(run_flow, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(check_records, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(run_flow, "git_revision", lambda: "a" * 40)
    originals = {path: path.read_bytes() for path in (gatelevel, rtl, corners)}
    edited = json.dumps({"edited": True}).encode()
    submitted: list[dict] = []

    def fv_run(fv_klt, request, env):
        submitted.append(request)
        # Each file is edited only after the driver has consumed it.
        for path in (gatelevel,) if len(submitted) == 2 else (corners, rtl):
            path.write_bytes(edited)
        return {}, 0

    monkeypatch.setattr(rs, "fv_run", fv_run)
    install_fake_synthesize(monkeypatch, [])
    reads = record_file_reads(monkeypatch, *originals)

    assert rs.main([]) == 0

    assert reads == {path: ["rb"] for path in originals}
    assert [r["hdl_toplevel"] for r in submitted] == [rs.TOP, rs.TOP]
    meta, findings = written_record(publication)
    assert meta["corner_matrix"]["committed"] == json.loads(originals[corners])["committed"]
    cited = [str(path.relative_to(tmp_path)) for path in originals]
    pins = {i["path"]: i["content_hash"] for i in meta["provenance"]["inputs"]}
    assert [p for p in pins if p in cited] == cited  # input order unchanged
    assert [pins[p] for p in cited] == [check_records.sha256_bytes(b) for b in originals.values()]
    check_records.check_freshness(meta, publication.records, findings, reads=check_records.FileReads())
    assert len(findings.items) == len(cited)
    for name in cited:
        assert any(f"input {name} " in str(item) for item in findings.items), name


def edit_after_capture(monkeypatch, path: Path, replacement: bytes):
    """Simulate a scratch file changing just after the driver captures its bytes."""
    read_bytes = Path.read_bytes

    def read(self):
        data = read_bytes(self)
        if self == path:
            self.write_bytes(replacement)
        return data

    monkeypatch.setattr(Path, "read_bytes", read)


def test_publishes_the_compared_bytes_after_run_a_changes(publication, tmp_path, monkeypatch):
    run_a, run_b = located(tmp_path), located(tmp_path, "run-b")
    dest = tmp_path / rs.SYNTH_NETLIST_PATH
    install_fake_synthesize(monkeypatch, [])
    reads = record_file_reads(monkeypatch, run_a, run_b, dest)
    edit_after_capture(monkeypatch, run_a, b"later scratch output")

    assert rs.main([]) == 0

    assert reads == {run_a: ["rb"], run_b: ["rb"], dest: ["rb"]}
    assert run_a.read_text() == "later scratch output"
    assert dest.read_bytes() == NETLIST_TEXT.encode()
    meta, _ = written_record(publication)
    digest = check_records.sha256_bytes(NETLIST_TEXT.encode())
    assert meta["stages"]["synthesize"]["netlist"]["sha256"] == digest.removeprefix("sha256:")
    assert {"path": rs.SYNTH_NETLIST_PATH, "content_hash": digest} in meta["provenance"]["artifacts"]


def test_unequal_runs_report_both_captured_digests(publication, tmp_path, monkeypatch, capsys):
    run_a, run_b = located(tmp_path), located(tmp_path, "run-b")
    different = b"a different synthesis result"

    def change_run_b(n):
        if n == 2:
            run_b.write_bytes(different)

    install_fake_synthesize(monkeypatch, [], after_request=change_run_b)
    reads = record_file_reads(monkeypatch, run_a, run_b)
    edit_after_capture(monkeypatch, run_a, b"later scratch output")

    assert rs.main([]) == 1

    assert reads == {run_a: ["rb"], run_b: ["rb"]}
    digest_a = check_records.sha256_bytes(NETLIST_TEXT.encode())
    digest_b = check_records.sha256_bytes(different)
    assert f"DIFFERENT netlists ({digest_a} vs {digest_b})" in capsys.readouterr().err
    assert not (tmp_path / rs.SYNTH_NETLIST_PATH).exists()


def test_envelope_mismatch_preserves_the_standing_netlist(publication, tmp_path, monkeypatch, capsys):
    run_a, run_b = located(tmp_path), located(tmp_path, "run-b")
    dest = tmp_path / rs.SYNTH_NETLIST_PATH
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"standing netlist")

    def change_both_runs(n):
        if n == 2:
            for path in (run_a, run_b):
                path.write_bytes(b"identical bytes outside the envelope")

    install_fake_synthesize(monkeypatch, [], after_request=change_both_runs)
    # Restoring run A on disk must not make the captured bytes pass the envelope check.
    edit_after_capture(monkeypatch, run_a, NETLIST_TEXT.encode())
    monkeypatch.setattr(rs, "fv_run", lambda *args: pytest.fail("verification ran after envelope mismatch"))

    assert rs.main([]) == 2

    assert "envelope netlist_sha256" in capsys.readouterr().err
    assert dest.read_bytes() == b"standing netlist"
    assert set(publication.records.iterdir()) == publication.parsed.keys()


def test_destination_changed_during_gate_level_verification_prevents_publication(publication, tmp_path, monkeypatch):
    dest = tmp_path / rs.SYNTH_NETLIST_PATH
    install_fake_synthesize(monkeypatch, [])

    def fv_run(fv_klt, request, env):
        if str(dest) in request["sources"]:
            assert dest.read_bytes() == NETLIST_TEXT.encode()
            dest.write_bytes(b"edited during gate-level verification")
        return {}, 0

    monkeypatch.setattr(rs, "fv_run", fv_run)
    assert rs.main([]) == 2
    assert dest.read_bytes() == b"edited during gate-level verification"
    assert set(publication.records.iterdir()) == publication.parsed.keys()
    assert list((publication.records.parent / "artifacts").glob("*")) == []


# --------------------------------------------------------------------------
# `fv_run`: the request reaches klt inline, from verification/ (#1057)
# --------------------------------------------------------------------------
FV_KLT = ["uvx", "--from", "klayout-tools==0.8.0", "--with", "cocotb==2.0.1", "klt"]
FV_REQUEST = {
    "schema": "klt.functional_verification.request/1",
    "engine": "icarus",
    "sources": ["/abs/pdk/sky130_fd_sc_hd/verilog/primitives.v", "/abs/design/netlist/usb_utmi_top.v"],
    "hdl_toplevel": "usb_utmi_top",
    "testbench": {"module": "test_usb_utmi_top", "testcase": None},
}
PASSING_VERDICT = {
    "status": "passed",
    "test_count": 1,
    "passed_count": 1,
    "failed_count": 0,
    "tests": [{"name": "passes", "status": "passed"}],
}
FAILING_VERDICT = {
    "status": "failed",
    "test_count": 2,
    "passed_count": 1,
    "failed_count": 1,
    "tests": [
        {"name": "passes", "status": "passed"},
        {"name": "fails", "status": "failed", "error_type": "AttributeError", "error_message": "nope"},
    ],
}


@pytest.mark.parametrize(("tests", "error", "expected_names"), [
    (None, TypeError, []),
    ([7, {"status": "skipped", "name": "later"}], AttributeError, ["later"]),
    ([{"status": "failed"}], KeyError, [None]),
])
def test_malformed_fv_tests_are_rejected_only_by_synthesis(tests, error, expected_names):
    report = {"tests": tests}
    with pytest.raises(error):
        rs.fv_summary(report, 3)
    assert [row["name"] for row in fv_counts(report)["failing_tests"]] == expected_names


def test_written_record_preserves_rtl_and_gate_level_fv_summaries(publication, monkeypatch):
    gate_report = {
        **FAILING_VERDICT,
        "test_count": 3,
        "skipped_count": 1,
        "tests": [{"status": "skipped", "name": "skips"}, *FAILING_VERDICT["tests"]],
        "engine": "icarus",
        "environment": {"engine_version": "12.0", "cocotb_version": "2.0.1"},
    }
    results = iter([(PASSING_VERDICT, 0), (gate_report, 3)])
    monkeypatch.setattr(rs, "fv_run", lambda *args: next(results))
    install_fake_synthesize(monkeypatch, [])
    assert rs.main([]) == 0

    meta, _ = written_record(publication)
    rtl = meta["stages"]["rtl_functional_verification"]
    gate = meta["stages"]["gate_level_functional_verification"]
    assert rtl["status"] == "passed" and rtl["exit_code"] == 0 and rtl["failing_tests"] == []
    expected_gate = {
        "status": "failed",
        "exit_code": 3,
        "test_count": 3,
        "passed_count": 1,
        "failed_count": 1,
        "skipped_count": 1,
        "failing_tests": [
            {"name": "skips", "error_type": None, "error_message": None},
            {"name": "fails", "error_type": "AttributeError", "error_message": "nope"},
        ],
        "engine": "icarus",
        "engine_version": "12.0",
        "cocotb_version": "2.0.1",
    }
    assert list(rtl) == list(expected_gate)
    # Gate-level provenance follows the summary in the serialized record.
    gate_summary = dict(list(gate.items())[: len(expected_gate)])
    assert json.dumps(gate_summary) == json.dumps(expected_gate)


@pytest.fixture
def verification_dir(tmp_path, monkeypatch) -> Path:
    """A tmp_path standing in for the repository, with a file already at the
    name the driver used to write its RTL request to."""
    verif = tmp_path / "verification"
    verif.mkdir()
    (verif / "_rtl.tmp.json").write_text("a file that was there before the run")
    monkeypatch.setattr(rs, "REPO_ROOT", tmp_path)
    return verif


def fake_klt(monkeypatch, stdout: str, returncode: int, stderr: str = "") -> list[dict]:
    """Stand in for the klt process `fv_run` spawns: each call records its argv,
    working directory and env, and which files sat in that directory as it ran."""
    calls: list[dict] = []

    def run(cmd, cwd, env, capture_output, text):
        calls.append(
            {
                "cmd": list(cmd),
                "cwd": cwd,
                "env": env,
                "present": sorted(p.name for p in Path(cwd).iterdir()),
            }
        )
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(rs.subprocess, "run", run)
    return calls


@pytest.mark.parametrize(
    ("returncode", "verdict"), [(0, PASSING_VERDICT), (3, FAILING_VERDICT)], ids=["passing", "failing-regression"]
)
def test_fv_run_submits_the_request_inline_from_the_verification_dir(
    verification_dir, monkeypatch, capsys, returncode, verdict
):
    """No request file: the request is the argument, klt runs in verification/,
    and the parsed report comes back with klt's own exit status (3 on a failing
    regression is a verdict, not an error)."""
    env = {"PDK": "sky130A"}
    calls = fake_klt(monkeypatch, json.dumps(verdict), returncode)
    sentinel = verification_dir / "_rtl.tmp.json"
    before = sentinel.read_bytes()

    report, rc = rs.fv_run(FV_KLT, FV_REQUEST, env)

    assert (report, rc) == (verdict, returncode)
    (call,) = calls
    assert call["cmd"] == [*FV_KLT, "functional-verification", json.dumps(FV_REQUEST), "--format", "json"]
    assert json.loads(call["cmd"][-3]) == FV_REQUEST  # the argument is the request object itself
    assert call["cwd"] == str(verification_dir) and call["env"] == env
    assert call["present"] == ["_rtl.tmp.json"]  # klt found no request file beside the suite
    assert sorted(p.name for p in verification_dir.iterdir()) == ["_rtl.tmp.json"]
    assert sentinel.read_bytes() == before
    echoed = capsys.readouterr().out
    assert f"    $ (cd verification && {' '.join(FV_KLT)} functional-verification <inline request> --format json)\n" in echoed
    assert json.dumps(FV_REQUEST) not in echoed


@pytest.mark.parametrize(
    ("stdout", "returncode", "stderr"),
    [("", 1, "klt: no such command"), ("not json", 2, "")],
    ids=["empty", "malformed"],
)
def test_fv_run_refuses_output_that_is_not_a_json_report(verification_dir, monkeypatch, stdout, returncode, stderr):
    fake_klt(monkeypatch, stdout, returncode, stderr)

    with pytest.raises(run_flow.StageError) as raised:
        rs.fv_run(["klt"], FV_REQUEST, {})

    message = str(raised.value)
    assert "functional-verification emitted no JSON" in message and f"(exit {returncode})" in message
    assert stderr in message


def test_fv_run_error_names_a_long_stderr_only_by_its_head(verification_dir, monkeypatch):
    fake_klt(monkeypatch, "", 1, "e" * 500)
    with pytest.raises(run_flow.StageError) as raised:
        rs.fv_run(["klt"], FV_REQUEST, {})
    assert "e" * 400 in str(raised.value) and "e" * 401 not in str(raised.value)


def test_main_hands_fv_run_the_command_prefix_and_the_resolved_requests(publication, monkeypatch):
    """Both functional-verification runs go through `fv_run` with the `--fv-klt`
    prefix, the shared env, and the request object each stage built -- sources
    absolute, no request filename."""
    install_fake_synthesize(monkeypatch, [])
    calls: list[tuple] = []

    def fv_run(fv_klt, request, env):
        calls.append((fv_klt, request, env))
        return {}, 0

    monkeypatch.setattr(rs, "fv_run", fv_run)

    assert rs.main(["--fv-klt", "fake-klt --flag"]) == 0

    root = Path(rs.REPO_ROOT)
    rtl = run_flow.load_json(rs.RTL_FV_REQUEST)
    rtl["sources"] = [str((rs.RTL_FV_REQUEST.parent / s).resolve()) for s in rtl["sources"]]
    verilog = root / "sky130A" / "libs.ref" / rs.CELL_LIBRARY / "verilog"
    gatelevel = run_flow.load_json(rs.FV_TEMPLATE)
    gatelevel["sources"] = [
        str(verilog / "primitives.v"),
        str(verilog / f"{rs.CELL_LIBRARY}.v"),
        str(root / rs.SYNTH_NETLIST_PATH),
    ]
    assert [(c[0], c[1]) for c in calls] == [(["fake-klt", "--flag"], rtl), (["fake-klt", "--flag"], gatelevel)]
    assert calls[0][2] is calls[1][2] and calls[0][2]["PDK"] == "sky130A"
    (archived,) = publication.records.parent.glob("artifacts/*/request-gatelevel-fv.json")
    assert run_flow.load_json(archived) == gatelevel
    # The record names the same cell models, in the same order, as were submitted.
    (record,) = set(publication.records.glob("*.md")) - set(publication.parsed)
    stage = run_flow.parse_record_meta(record.read_text(encoding="utf-8"))["stages"]["gate_level_functional_verification"]
    libs_ref = root / "sky130A" / "libs.ref"
    submitted = run_flow.load_json(archived)["sources"][:-1]  # all but the trailing DUT
    assert [Path(s).relative_to(libs_ref).as_posix() for s in submitted] == stage["cell_models"]


def test_main_runs_both_suites_under_the_shared_pin_by_default(publication, monkeypatch):
    """With no `--fv-klt`, the RTL and gate-level runs use the one pin the
    post-layout driver also defaults to, not a driver-local one (#2025)."""
    install_fake_synthesize(monkeypatch, [])
    prefixes: list[list[str]] = []

    def fv_run(fv_klt, request, env):
        prefixes.append(fv_klt)
        return {}, 0

    monkeypatch.setattr(rs, "fv_run", fv_run)

    assert rs.main([]) == 0
    assert prefixes == [shlex.split(PORT_SUITE_KLT)] * 2


def structural_verdict(comb_loops: int, multi_driven: int, has_critical: bool) -> dict:
    return {"comb_loops": comb_loops, "multi_driven": multi_driven, "has_critical": has_critical}


@pytest.mark.parametrize(
    "structural, category, text, lead",
    [
        (structural_verdict(0, 0, False), None, None, "No critical structural finding"),
        (
            structural_verdict(1, 0, True),
            "logic_loop",
            "found logic loop in module usb_tx_framer:",
            "Critical structural finding",
        ),
        (
            structural_verdict(0, 1, True),
            "multi_driven",
            "multiple conflicting drivers for usb_utmi_top.line_state",
            "Critical structural finding",
        ),
        (None, None, None, "No structural verdict"),
    ],
    ids=["clean", "tx-framer-loop", "critical-without-loops", "no-structural-data"],
)
def test_the_finding_describes_the_current_envelope(publication, monkeypatch, structural, category, text, lead):
    """The disclosure comes from this run's verdict; warnings stay in the archived report."""
    install_fake_synthesize(monkeypatch, [])
    synthesize = run_flow.run_klt
    warnings = {"representatives": [{"category": category, "count": 1, "text": text}] if text else []}

    def with_verdict(*args, **kwargs):
        envelope = {**synthesize(*args, **kwargs), "warnings": warnings}
        return envelope if structural is None else {**envelope, "structural": structural}

    monkeypatch.setattr(run_flow, "run_klt", with_verdict)
    assert rs.main([]) == 0

    meta, findings = written_record(publication)
    assert findings.items == []
    synth = meta["stages"]["synthesize"]
    finding = synth["comb_loop_finding"]
    assert finding.startswith(lead)
    assert "synthesize-report.json" in finding
    assert "usb_rx_cdc" not in finding
    if structural is not None:
        assert json.dumps(structural) in finding
    assert synth["structural"] == structural
    assert synth["warnings"] == warnings
    (archived,) = publication.records.parent.glob("artifacts/*/synthesize-report.json")
    assert json.loads(archived.read_text())["warnings"] == warnings


def test_fv_run_ignores_inherited_cocotb_selectors(verification_dir, monkeypatch):
    selectors = {"COCOTB_TEST_FILTER": "test_a$", "COCOTB_TESTCASE": "test_b", "TESTCASE": "test_c"}
    env = {"PDK": "sky130A", **selectors}
    calls = fake_klt(monkeypatch, json.dumps(suite_report()), 0)
    rs.fv_run(["klt"], FV_REQUEST, env)
    assert calls[0]["env"] == {"PDK": "sky130A"}
    assert env == {"PDK": "sky130A", **selectors}


@pytest.mark.parametrize(
    "partial",
    [
        suite_report(UTMI_PORT_TESTS[:1]),
        suite_report(UTMI_PORT_TESTS[:1], skipped=UTMI_PORT_TESTS[1:]),
    ],
    ids=["one-of-one", "one-pass-rest-skipped"],
)
@pytest.mark.parametrize("level", ["RTL", "gate-level"])
def test_a_partial_suite_pass_is_not_published(publication, monkeypatch, capsys, level, partial):
    results = iter([partial] if level == "RTL" else [suite_report(), partial])
    monkeypatch.setattr(rs, "fv_run", lambda *args: (next(results), 0))
    install_fake_synthesize(monkeypatch, [])
    standing = sorted(publication.records.iterdir())

    assert rs.main([]) == 2

    assert f"{level} functional verification reports a pass without covering" in capsys.readouterr().err
    assert sorted(publication.records.iterdir()) == standing
    assert not list(publication.records.parent.glob("artifacts/*"))
