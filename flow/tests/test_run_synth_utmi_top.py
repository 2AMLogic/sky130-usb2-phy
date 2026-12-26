"""Mocked tests for the real top's synthesis request (`flow/run_synth_utmi_top.py`, #558).

`synth_once` resolves its request through the shared `run_flow.resolve_synth`
(issue #558): the committed `request-synth-usb_utmi_top.json` with its sources
rewritten to absolute paths and its corner left exactly as committed. The
resolver itself is pinned in `test_run_flow_requests.py`; these pin what this
driver adds around it -- the fresh scratch directory, the `klt` argv, the
request filename and the returned netlist / request paths.

No klt, no PDK, no network.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
import check_records  # noqa: E402
import run_flow  # noqa: E402
import run_synth_utmi_top as rs  # noqa: E402

NOMINAL = json.loads((FLOW_DIR / "corners.json").read_text())["nominal"]
DEFAULT_SCRATCH = rs.SCRATCH  # captured before the fixture below redirects it


def expected_request() -> dict:
    doc = run_flow.load_json(rs.SYNTH_REQUEST)
    return {**doc, "sources": [str((FLOW_DIR / s).resolve()) for s in doc["sources"]]}


def record_run_klt(monkeypatch, netlist_path) -> list[dict]:
    calls: list[dict] = []

    def fake(args, cwd, env, klt_cmd=None):
        calls.append({"args": list(args), "cwd": cwd})
        return {"status": "ok", "netlist_path": netlist_path}

    monkeypatch.setattr(run_flow, "run_klt", fake)
    return calls


@pytest.fixture(autouse=True)
def scratch(tmp_path, monkeypatch) -> Path:
    """Redirect the driver's scratch root to tmp_path for every test in this module."""
    root = tmp_path / "utmi-top"
    monkeypatch.setattr(rs, "SCRATCH", root)
    return root


def test_committed_request_and_default_scratch():
    assert rs.SYNTH_REQUEST == FLOW_DIR / "request-synth-usb_utmi_top.json"
    assert DEFAULT_SCRATCH == run_flow.BUILD_DIR / "utmi-top"


@pytest.mark.parametrize("tag", ["run-a", "run-b"])
def test_synth_once_writes_the_resolved_request_and_returns_the_paths(tmp_path, monkeypatch, tag):
    netlist_path = {
        "path": f"flow/build/utmi-top/{tag}/.klt/synthesize/usb_utmi_top.v",
        "scope": "repo",
    }
    calls = record_run_klt(monkeypatch, netlist_path)
    envelope, netlist, req_path = rs.synth_once(tag, {})
    work = tmp_path / "utmi-top" / tag
    assert calls == [{"args": ["synthesize", "request-synth.json"], "cwd": work}]
    assert req_path == work / "request-synth.json"
    assert netlist == (run_flow.REPO_ROOT / netlist_path["path"]).resolve()
    assert envelope == {"status": "ok", "netlist_path": netlist_path}
    written = json.loads(req_path.read_text())
    assert written == expected_request() == run_flow.resolve_synth(rs.SYNTH_REQUEST)
    assert req_path.read_text() == json.dumps(expected_request(), indent=2) + "\n"
    assert sorted(p.name for p in work.iterdir()) == ["request-synth.json"]


def test_synth_once_keeps_the_committed_corner(monkeypatch):
    record_run_klt(monkeypatch, "/plain/a.v")
    _, netlist, req_path = rs.synth_once("run-a", {})
    written = json.loads(req_path.read_text())
    template = run_flow.load_json(rs.SYNTH_REQUEST)
    assert written["pdk"] == template["pdk"]  # no override: the template corner
    assert written["pdk"]["corner"] == NOMINAL
    assert list(written) == list(template) and list(written["pdk"]) == list(template["pdk"])
    assert netlist == Path("/plain/a.v")  # the plain-string path shape


def test_synth_once_starts_from_a_fresh_scratch_dir(tmp_path, monkeypatch):
    work = tmp_path / "utmi-top" / "run-a"
    stale = work / ".klt" / "synthesize" / "stale.v"
    stale.parent.mkdir(parents=True)
    stale.write_text("stale")
    record_run_klt(monkeypatch, "/plain/a.v")
    rs.synth_once("run-a", {})
    assert not stale.exists()
    assert sorted(p.name for p in work.iterdir()) == ["request-synth.json"]


def test_two_runs_write_byte_identical_requests_in_separate_scratch_dirs(tmp_path, monkeypatch):
    record_run_klt(monkeypatch, "/plain/a.v")
    _, _, a = rs.synth_once("run-a", {})
    _, _, b = rs.synth_once("run-b", {})
    assert a.read_bytes() == b.read_bytes()
    assert a.parent == tmp_path / "utmi-top" / "run-a"
    assert b.parent == tmp_path / "utmi-top" / "run-b"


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


def record_run_klt_writing(monkeypatch, envelope: dict, files: dict[str, str]) -> list[dict]:
    """Like `record_run_klt`, but the fake also leaves `files` (relative to its cwd) on disk."""
    calls: list[dict] = []

    def fake(args, cwd, env, klt_cmd=None):
        calls.append({"args": list(args), "cwd": cwd})
        for rel, text in files.items():
            (Path(cwd) / rel).parent.mkdir(parents=True, exist_ok=True)
            (Path(cwd) / rel).write_text(text)
        return dict(envelope)

    monkeypatch.setattr(run_flow, "run_klt", fake)
    return calls


def located(tmp_path) -> Path:
    """`<request dir>/.klt/synthesize/<run_id>/<hdl_toplevel>_synth.v` for run-a, absolute."""
    return (tmp_path / "utmi-top" / "run-a" / RUN_DIR / f"{rs.TOP}_synth.v").resolve()


def test_synth_once_locates_an_external_netlist_from_the_run_id(tmp_path, monkeypatch):
    text = f"module {rs.TOP}; endmodule\n"
    calls = record_run_klt_writing(monkeypatch, external_envelope(), {f"{RUN_DIR}/{rs.TOP}_synth.v": text})
    envelope, netlist, _ = rs.synth_once("run-a", {})
    assert calls == [{"args": ["synthesize", "request-synth.json"], "cwd": tmp_path / "utmi-top" / "run-a"}]
    assert netlist == located(tmp_path)
    assert netlist.read_text() == text
    assert envelope == external_envelope()


def test_synth_once_refuses_an_external_netlist_that_is_not_there(tmp_path, monkeypatch):
    record_run_klt_writing(monkeypatch, external_envelope(), {})
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", {})
    assert str(located(tmp_path)) in str(raised.value)


def test_a_newer_run_directory_does_not_stand_in_for_the_netlist(tmp_path, monkeypatch):
    other = f".klt/synthesize/run-ffffff/{rs.TOP}_synth.v"
    record_run_klt_writing(monkeypatch, external_envelope(), {other: "another run's netlist"})
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", {})
    message = str(raised.value)
    assert str(located(tmp_path)) in message and "run-ffffff" not in message


@pytest.mark.parametrize("run_id", [ABSENT, None, ""], ids=["absent", "null", "empty"])
def test_synth_once_refuses_an_external_netlist_without_a_run_id(tmp_path, monkeypatch, run_id):
    response = external_envelope()
    if run_id is ABSENT:
        del response["run_id"]
    else:
        response["run_id"] = run_id
    record_run_klt_writing(monkeypatch, response, {})
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", {})
    assert "`synthesize.run_id`" in str(raised.value)


def test_synth_once_refuses_an_external_netlist_without_a_toplevel(tmp_path, monkeypatch):
    response = external_envelope()
    del response["hdl_toplevel"]
    record_run_klt_writing(monkeypatch, response, {})
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", {})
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
    record_run_klt_writing(monkeypatch, response, {f"{RUN_DIR}/{rs.TOP}_synth.v": "module x; endmodule\n"})
    with pytest.raises(run_flow.StageError) as raised:
        rs.synth_once("run-a", {})
    assert "cannot resolve" in str(raised.value)
    assert located(tmp_path).is_file()


def test_record_sources_and_request_sources_name_the_same_files():
    request = run_flow.resolve_synth(rs.SYNTH_REQUEST)
    repo_sources = [
        str(Path(s).resolve().relative_to(run_flow.REPO_ROOT)) for s in request["sources"]
    ]
    assert repo_sources == rs.sources_in_request()
    assert len(repo_sources) == 12 and all(s.startswith("rtl/usb_") for s in repo_sources)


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


def test_written_record_supersedes_latest_synthesis_in_its_corner(tmp_path, monkeypatch):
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

    # Keep the real request, record writer and manifest, with all outputs in tmp_path.
    for rel in [
        *rs.sources_in_request(),
        "flow/corners.json",
        "verification/monitors.py",
        "verification/test_usb_utmi_top.py",
    ]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(rs.REPO_ROOT / rel, tmp_path / rel)
    monkeypatch.setattr(rs, "FLOW_DIR", flow)
    monkeypatch.setattr(rs, "REPO_ROOT", tmp_path)
    netlist = tmp_path / "mock.v"
    netlist.write_text("module usb_utmi_top(); endmodule\n")
    run_flow.write_json(tmp_path / f"{rs.TOP}_stats.json", {"modules": {}})
    envelope = {
        "instance_counts_by_type": {},
        "instance_count": 0,
        "area_um2": 0,
        "sequential_area_um2": 0,
        "netlist_sha256": run_flow.sha256_file(netlist).removeprefix("sha256:"),
        "provenance": {"deck": {"name": "mock"}, "klt_version": "mock"},
    }
    monkeypatch.setattr(run_flow, "resolve_pdk_root", lambda env: str(tmp_path))
    monkeypatch.setattr(rs, "synth_once", lambda tag, env: (envelope, netlist, rs.SYNTH_REQUEST))
    monkeypatch.setattr(rs, "liberty_cell_areas", lambda *args: {})
    monkeypatch.setattr(rs, "fv_run", lambda *args: ({}, 0))
    monkeypatch.setattr(rs, "read_klt_version", lambda *args: "mock")

    assert rs.main([]) == 0
    (written,) = set(records.glob("*.md")) - parsed.keys()
    findings = check_records.Findings()
    parsed[written] = check_records.extract_record_meta(written.read_text(), written, findings)
    assert parsed[written]["record_kind"] == "synthesis-only"
    assert parsed[written]["supersedes"] == latest_synth
    pairs = list(parsed.items())
    by_id = check_records.record_metadata_by_id(pairs)
    check_records.check_supersession_kinds(pairs, by_id, findings)
    assert findings.items == []
