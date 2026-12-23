"""The stub driver's synthesis netlist path (#957).

`klt synthesize` reports `netlist_path` as `{"path": null, "scope": "external"}`
-- no path to chain -- when it cannot express the netlist's location relative to
the invoking repo. The installed klt does this for a request under a
git-ignored directory, and `flow/build/<corner>/`, where `run_flow.py` writes
its requests, is git-ignored: `run_flow.main` stopped after synthesis with a
`StageError` although the netlist had been written.

It is still in the run directory the response's `run_id` names, next to the
request file: `<request dir>/.klt/synthesize/<run_id>/<hdl_toplevel>_synth.v`
(klt `docs/cli/synthesize.md`, "Artifacts written to `.klt/synthesize/<run_id>/`").
`run_flow.synthesize_netlist_path` rebuilds the path from the response and
requires the file. It never takes a newest directory: `.klt/synthesize/` keeps
every run, so that may be another run's.

These drive `run_flow.main` itself, one non-nominal corner, on a temporary
copy of the committed requests. The stage responses are a committed run's own
envelopes, the synthesize one with its `netlist_path` swapped for the redacted
shape. No `klt`, no PDK, no network.
"""

from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
import run_flow  # noqa: E402

CORNER = "ss_100C_1v60"
ENVELOPES = FLOW_DIR / "smoke-utmi_stub" / "artifacts" / f"20261223-014129-bf0d553-{CORNER}"
ARGV = ["--corners", CORNER, "--subset-justification", "test"]
STAGES = ["synthesize", "place-and-route", "sta", "extract", "lvs", "drc"]
EXTERNAL = {"path": None, "scope": "external"}
NETLIST = "utmi_stub_synth.v"
OTHER_RUN = "run-ffffff"
ABSENT = object()


class Flow:
    """`run_flow.main` on a temporary repo; synthesize answers with a redacted path.

    `netlist` is what the fake `klt` writes into this run's directory, or None
    to answer `external` without writing a netlist. `reported` is the committed
    envelope's own, repo-scoped `netlist_path`.
    """

    def __init__(self, root: Path):
        self.root = root
        self.work = root / "flow" / "build" / CORNER
        self.netlist: str | None = "module utmi_stub; endmodule\n"
        self.calls: list[str] = []
        self.synth = json.loads((ENVELOPES / "synthesize-report.json").read_text())
        self.reported = self.synth["netlist_path"]
        self.synth["netlist_path"] = dict(EXTERNAL)
        self.responses = {
            **{s: json.loads((ENVELOPES / f"{s}-report.json").read_text()) for s in STAGES[1:]},
            "synthesize": self.synth,
        }

    def run_dir(self) -> Path:
        """The directory this response's `run_id` names, next to the request file."""
        return self.work / ".klt" / "synthesize" / self.synth["run_id"]

    def run_klt(self, args, cwd, env, klt_cmd=None):
        self.calls.append(args[0])
        if args[0] == "synthesize" and self.netlist is not None:
            path = self.run_dir() / NETLIST
            path.parent.mkdir(parents=True)
            path.write_text(self.netlist)
        return copy.deepcopy(self.responses[args[0]])

    def run(self) -> int:
        return run_flow.main(ARGV)

    def chained(self) -> str:
        """The netlist path the run handed `klt place-and-route`."""
        return json.loads((self.work / "request-par.json").read_text())["netlist"]

    def records(self) -> list[Path]:
        return sorted((self.root / "flow" / run_flow.EXPERIMENT / "records").glob("*.md"))

    def written(self) -> list[Path]:
        """Every file the run left under the experiment directory."""
        return [p for p in (self.root / "flow" / run_flow.EXPERIMENT).rglob("*") if p.is_file()]


@pytest.fixture
def flow(tmp_path, monkeypatch) -> Flow:
    (tmp_path / "flow").mkdir()
    for path in FLOW_DIR.glob("*.json"):
        shutil.copy2(path, tmp_path / "flow" / path.name)
    monkeypatch.setattr(run_flow, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(run_flow, "FLOW_DIR", tmp_path / "flow")
    monkeypatch.setattr(run_flow, "BUILD_DIR", tmp_path / "flow" / "build")
    monkeypatch.setattr(run_flow, "LAYOUT_DIR", tmp_path / "layout")
    monkeypatch.setattr(run_flow, "resolve_pdk_root", lambda env: "/pdk")
    monkeypatch.setattr(run_flow, "openroad_version", lambda: "test")
    monkeypatch.setattr(run_flow.shutil, "which", lambda tool: f"/bin/{tool}")
    stub = Flow(tmp_path)
    monkeypatch.setattr(run_flow, "run_klt", stub.run_klt)
    return stub


def located(flow) -> str:
    """`<request dir>/.klt/synthesize/<run_id>/<hdl_toplevel>_synth.v`, absolute."""
    return str((flow.run_dir() / NETLIST).resolve())


def test_an_external_netlist_path_is_located_from_the_run_id(flow):
    """The installed klt's answer: no path, but the netlist is in the run directory."""
    assert flow.synth["netlist_path"] == EXTERNAL
    assert flow.run() == 0
    assert flow.calls == STAGES
    assert flow.chained() == located(flow)
    assert len(flow.records()) == 1


def test_the_run_ids_directory_is_taken_over_a_newer_one(flow):
    other = flow.run_dir().parent / OTHER_RUN
    other.mkdir(parents=True)
    (other / NETLIST).write_text("another run's netlist")
    assert flow.run() == 0
    assert flow.chained() == located(flow)


def test_the_committed_repo_path_resolves_as_before(flow):
    assert flow.reported["scope"] == "repo"
    flow.synth["netlist_path"] = flow.reported
    assert flow.run() == 0
    assert flow.chained() == str((flow.root / flow.reported["path"]).resolve())


def test_a_plain_string_path_resolves_as_before(flow):
    flow.synth["netlist_path"] = "/plain/x_synth.v"
    assert flow.run() == 0
    assert flow.chained() == str(Path("/plain/x_synth.v").resolve())


def test_an_external_object_that_still_carries_a_path_is_not_rebuilt(flow, capsys):
    """Only the pathless, redacted shape is located from `run_id`; klt documents no other."""
    flow.synth["netlist_path"] = {"path": "/elsewhere/x_synth.v", "scope": "external"}
    assert flow.run() == 2
    assert "cannot resolve" in capsys.readouterr().err
    assert flow.calls == ["synthesize"] and flow.written() == []


def test_an_external_netlist_that_is_not_there_stops_and_names_the_path(flow, capsys):
    """The run's own directory exists; its netlist does not."""
    flow.netlist = None
    flow.run_dir().mkdir(parents=True)
    assert flow.run() == 2
    assert located(flow) in capsys.readouterr().err
    assert flow.calls == ["synthesize"] and flow.written() == []


def test_a_newer_run_directory_does_not_stand_in_for_the_netlist(flow, capsys):
    flow.netlist = None
    other = flow.run_dir().parent / OTHER_RUN
    other.mkdir(parents=True)
    (other / NETLIST).write_text("another run's netlist")
    assert flow.run() == 2
    err = capsys.readouterr().err
    assert located(flow) in err and OTHER_RUN not in err
    assert flow.calls == ["synthesize"] and flow.written() == []


@pytest.mark.parametrize("run_id", [ABSENT, None, ""], ids=["absent", "null", "empty"])
def test_an_external_netlist_without_a_run_id_stops_and_names_the_field(flow, capsys, run_id):
    flow.netlist = None
    if run_id is ABSENT:
        del flow.synth["run_id"]
    else:
        flow.synth["run_id"] = run_id
    assert flow.run() == 2
    assert "`synthesize.run_id`" in capsys.readouterr().err
    assert flow.calls == ["synthesize"] and flow.written() == []


def test_an_external_netlist_without_a_toplevel_stops_and_names_the_field(flow, capsys):
    flow.netlist = None
    del flow.synth["hdl_toplevel"]
    assert flow.run() == 2
    assert "`synthesize.hdl_toplevel`" in capsys.readouterr().err
    assert flow.calls == ["synthesize"] and flow.written() == []
