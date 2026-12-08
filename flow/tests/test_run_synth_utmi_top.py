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
import sys
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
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
