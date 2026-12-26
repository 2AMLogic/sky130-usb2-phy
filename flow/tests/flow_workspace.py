"""The temporary repo the stub driver's tests run `run_flow.main` on (#1028).

`flow_workspace` is the setup that `test_run_flow_drc_deck.py` and
`test_run_flow_synth_netlist.py` had in common: the committed JSON requests
copied into a temporary `flow/`, and `run_flow` pointed at it, at a resolved
PDK, a known OpenROAD version and a `which` that finds every tool. Each test
module still builds its own stub and patches `run_klt` with it.

It is a fixture in a module the test modules import, not one in a
`conftest.py` here. `sim/tests` imports its own `conftest` by name, and
pytest registers every `conftest.py` under that same basename, so one here
would stand in for theirs whenever `flow/tests` is named after `sim/tests`
on the command line, and their collection fails.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
import run_flow  # noqa: E402


@pytest.fixture
def flow_workspace(tmp_path, monkeypatch) -> Path:
    """The temporary repo root: the committed requests under `flow/`, `run_flow` set to run in it."""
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
    return tmp_path
