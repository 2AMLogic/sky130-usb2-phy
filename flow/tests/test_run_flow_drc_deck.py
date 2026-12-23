"""The stub driver's DRC release and deck check (#953).

`flow/check_records.py` refuses a record whose DRC deck hash is not the one
`flow/drc-deck-coverage.json` pins, so `run_flow.py` runs DRC through that
release unless `--drc-klt-from` names another one, and stops before it writes
a record if the deck that ran is still not the pinned one.

These drive `run_flow.main` itself, one non-nominal corner, on a temporary
copy of the committed requests. The stage responses are a committed run's own
envelopes. No `klt`, no PDK, no network.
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
import check_records  # noqa: E402
import run_flow  # noqa: E402

COVERAGE = json.loads((FLOW_DIR / "drc-deck-coverage.json").read_text())
PINNED_KLT = f"klayout-tools=={COVERAGE['klt_release']['package_version']}"
OVERRIDE = "klayout-tools==9.9.9"
CORNER = "ss_100C_1v60"
ENVELOPES = FLOW_DIR / "smoke-utmi_stub" / "artifacts" / f"20261223-014129-bf0d553-{CORNER}"
ARGV = ["--corners", CORNER, "--subset-justification", "test"]
STAGES = ["synthesize", "place-and-route", "sta", "extract", "lvs", "drc"]


class Flow:
    """`run_flow.main` on a temporary repo; `drc` is the DRC stage's response."""

    def __init__(self, root: Path):
        self.root = root
        self.calls: list[tuple[str, list[str] | None]] = []
        self.envelopes = {
            s: json.loads((ENVELOPES / f"{s}-report.json").read_text()) for s in STAGES
        }
        self.drc = self.envelopes["drc"]

    def run_klt(self, args, cwd, env, klt_cmd=None):
        self.calls.append((args[0], klt_cmd))
        return copy.deepcopy(self.envelopes[args[0]])

    def run(self, *extra: str) -> int:
        return run_flow.main([*ARGV, *extra])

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


def test_the_documented_command_runs_drc_on_the_pinned_release(flow):
    """No `--drc-klt-from`: DRC alone leaves the installed klt, and the lint takes the deck."""
    assert flow.run() == 0
    assert flow.calls == [
        *[(stage, None) for stage in STAGES[:-1]],
        ("drc", ["uvx", "--from", PINNED_KLT, "klt"]),
    ]
    (record,) = (flow.root / "flow" / run_flow.EXPERIMENT / "records").glob("*.md")
    findings = check_records.Findings()
    meta = check_records.extract_record_meta(record.read_text(), record, findings)
    check_records.check_drc_deck(meta, record, COVERAGE, findings)
    assert meta["stages"]["drc"]["deck"]["content_hash"] == COVERAGE["content_hash"]
    assert findings.items == []


def test_the_default_follows_the_coverage_file(flow):
    path = flow.root / "flow" / "drc-deck-coverage.json"
    moved = {**COVERAGE, "klt_release": {**COVERAGE["klt_release"], "package_version": "1.2.3"}}
    path.write_text(json.dumps(moved))
    assert flow.run() == 0
    assert flow.calls[-1] == ("drc", ["uvx", "--from", "klayout-tools==1.2.3", "klt"])


def test_an_override_on_the_pinned_deck_is_recorded(flow):
    assert flow.run("--drc-klt-from", OVERRIDE) == 0
    assert flow.calls[-1] == ("drc", ["uvx", "--from", OVERRIDE, "klt"])
    assert flow.written()


@pytest.mark.parametrize("extra", [[], ["--drc-klt-from", OVERRIDE]], ids=["default", "override"])
@pytest.mark.parametrize(
    "provenance",
    [{"deck": {"content_hash": "sha256:other"}}, {"deck": {}}, {"deck": None}, {}, None],
    ids=["other", "no-hash", "null-deck", "no-deck", "null-provenance"],
)
def test_a_clean_report_from_another_deck_stops_before_a_record(flow, capsys, provenance, extra):
    flow.drc["provenance"] = provenance
    assert flow.drc["status"] == "clean"
    assert flow.run(*extra) == 2
    err = capsys.readouterr().err
    assert CORNER in err
    assert COVERAGE["content_hash"] in err and "flow/drc-deck-coverage.json" in err
    assert (OVERRIDE if extra else PINNED_KLT) in err
    assert flow.written() == []


def test_a_missing_uvx_stops_before_any_stage(flow, capsys, monkeypatch):
    monkeypatch.setattr(run_flow.shutil, "which", lambda t: None if t == "uvx" else f"/bin/{t}")
    assert flow.run() == 2
    assert "`uvx` is not on PATH" in capsys.readouterr().err
    assert flow.calls == [] and flow.written() == []


def test_the_dry_run_names_the_drc_release(flow, capsys):
    assert flow.run("--dry-run") == 0
    assert PINNED_KLT in capsys.readouterr().out
    assert flow.calls == []
