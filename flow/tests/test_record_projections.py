"""Tests for `flow/record_projections.py`.

The analog record writer (`layout/analog/run_checks_common.py`) and the lint
(`flow/check_records.py`) take a record's curated LVS supply-net
correspondence from the one projection in that module (issue #748): the writer
from the run's report and the leaf's configured supply pair, the lint from the
frozen report and the record's own ERC supply names. A fixed report pins what
the projection keeps, how it coerces `pin` and how it orders the rows.

Pure standard library plus pytest. No `klt`, no PDK, no network.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FLOW_DIR.parent
sys.path.insert(0, str(FLOW_DIR))
sys.path.insert(0, str(REPO_ROOT / "layout" / "analog"))

import check_records  # noqa: E402
import record_projections  # noqa: E402
import run_checks_common  # noqa: E402

SUPPLIES = ("VDD", "VSS")

FROZEN_REPORT = {
    "status": "match",
    "net_correspondence": [
        {"layout": "VSS", "layout_id": 9, "reference": "VSS", "reference_id": 1, "pin": True},
        {"layout": "N4", "layout_id": 2, "reference": "TAIL", "reference_id": 6, "pin": False},
        {"layout": "N3", "layout_id": 1, "reference": "VSS", "reference_id": 1, "pin": "yes"},
        {"layout": "VDD", "layout_id": 8, "reference": "N9", "reference_id": 4},
        {"layout": "DP", "layout_id": 3, "reference": "DP", "reference_id": 2, "pin": True},
        {"layout": "vdd", "layout_id": 5, "reference": "vdd", "reference_id": 3, "pin": True},
        {"layout": "VDD", "layout_id": 8, "reference": None, "reference_id": 0, "pin": 1},
        {"layout": "VDD", "layout_id": 8, "reference": "VDD", "reference_id": 0, "pin": ""},
        {"layout": "VDD", "layout_id": 8, "reference": "VDD", "reference_id": 0, "pin": True},
    ],
}

PROJECTED = [
    {"layout": "N3", "reference": "VSS", "pin": True},
    {"layout": "VDD", "reference": "N9", "pin": False},
    {"layout": "VDD", "reference": None, "pin": True},
    {"layout": "VDD", "reference": "VDD", "pin": False},
    {"layout": "VDD", "reference": "VDD", "pin": True},
    {"layout": "VSS", "reference": "VSS", "pin": True},
]


def test_supply_rows_are_projected_from_a_fixed_report():
    """A row is kept when either side names a supply exactly, as `layout`,
    `reference` and the truth value of `pin`, ordered by the two names as
    strings: a missing reference sorts as "None", and rows with the same names
    keep the report's order. The report itself is left as it was.

    `FROZEN_REPORT`'s rows, in order: both supplies; no supply; a supply on the
    reference side only, with a non-boolean `pin`; a supply on the layout side
    only, with no `pin`; no supply; a supply in another case; a missing
    reference; and two rows with the same names and different `pin` values.
    """
    report = copy.deepcopy(FROZEN_REPORT)

    rows = record_projections.supply_net_correspondence(report, SUPPLIES)

    assert rows == PROJECTED
    assert [list(row) for row in rows] == [["layout", "reference", "pin"]] * len(rows)
    assert report == FROZEN_REPORT


def test_configured_supply_pair_and_recorded_supply_set_project_alike():
    """The writer's configured tuple and the lint's set of ERC supply names agree."""
    from_set = record_projections.supply_net_correspondence(FROZEN_REPORT, {"VSS", "VDD"})

    assert from_set == PROJECTED


@pytest.mark.parametrize("report", [{}, {"net_correspondence": None}, {"net_correspondence": []}])
def test_a_report_without_correspondence_projects_to_no_rows(report):
    assert record_projections.supply_net_correspondence(report, SUPPLIES) == []


def test_a_supply_absent_from_the_report_projects_the_rows_there_are():
    """The row count is not the projection's to judge: that is the lint's own check."""
    report = {"net_correspondence": [{"layout": "VSS", "reference": "VSS", "pin": True}]}

    rows = record_projections.supply_net_correspondence(report, SUPPLIES)

    assert rows == [{"layout": "VSS", "reference": "VSS", "pin": True}]


def test_writer_and_linter_bind_the_one_projection():
    assert run_checks_common.supply_net_correspondence is record_projections.supply_net_correspondence
    assert check_records.supply_net_correspondence is record_projections.supply_net_correspondence
