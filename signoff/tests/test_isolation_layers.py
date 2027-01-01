"""The analog record writer's isolation-layer measurement, run on each committed leaf GDS.

Needs ``klayout.db``: the signoff CI job installs it with the pinned grader, the lint job does not.
"""

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("klayout.db")

REPO_ROOT = Path(__file__).resolve().parents[2]
ANALOG = REPO_ROOT / "layout" / "analog"
sys.path[:0] = [str(REPO_ROOT / "flow"), str(ANALOG)]
import record_projections  # noqa: E402
import run_checks_common  # noqa: E402


@pytest.mark.parametrize("leaf", sorted(path.parent.name for path in ANALOG.glob("*/gen.py")))
def test_isolation_layers_match_the_newest_record(leaf):
    newest = max((REPO_ROOT / "flow" / f"analog-layout-{leaf}" / "records").glob("2*.md"))
    spec = json.loads((ANALOG / leaf / "erc-supply-spec.json").read_text(encoding="utf-8"))
    measured = run_checks_common.measure_isolation_layers(ANALOG / leaf / f"{leaf}.gds", leaf, spec)
    assert measured == record_projections.read_record_meta(newest)["stages"]["erc"]["isolation_layers"]
