"""Tests for `flow/record_projections.py`.

The analog record writer (`layout/analog/run_checks_common.py`) and the lint
(`flow/check_records.py`) take two parts of a record from the projections in
that module, each from its own input: the writer from the run's report, the
lint from the frozen report it digest-checked. The curated LVS supply-net
correspondence is `supply_net_correspondence` (issue #748), read with the
leaf's configured supply pair or the record's own ERC supply names. The eleven
`stages.erc` fields of an analog layout record are `analog_erc_fields`
(issue #1053), where a skipped row is a skipped tie by its rule id alone.
Fixed reports pin what each projection keeps, how it coerces a value and how
it orders the rows.

Pure standard library plus pytest. No `klt`, no PDK, no network.
"""

from __future__ import annotations

import copy
import subprocess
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
import run_physical_utmi_top  # noqa: E402
import run_synth_utmi_top  # noqa: E402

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

SKIPPED_TIE = {"id": "erc.missing_tie:[\"psub_vss\"]", "reason": "degenerate_tap_declaration", "count": 1}
SKIPPED_OTHER = {"id": "erc.floating_gate:[\"gate7\"]", "reason": "missing_tie_in_related_check", "count": 1}
PINNED_DECK = {
    "name": "sky130",
    "content_hash": "sha256:325e3e3961a67f0ea98be5aa5157fff686d63cad5943c2c18bcc8ac5d0f2f1fc",
}

FROZEN_ERC_REPORT = {
    "status": "clean_partial",
    "erc_status": "clean",
    "erc_finding_count": 0,
    "nets": [
        {"name": "VDD", "matched_islands": 1, "expected_islands": 1},
        {"name": "VSS", "matched_islands": 1, "expected_islands": 1},
    ],
    "erc_coverage": {
        "checked": [
            "erc.floating_gate:[\"gate0\"]",
            "erc.missing_tie:[\"nwell_vdd\"]",
            "erc.net_connectivity:[\"VDD\"]",
            "erc.supply_short",
            "erc.supply_short.substrate",
        ],
        "skipped": [SKIPPED_OTHER, SKIPPED_TIE],
        "inapplicable": [{"id": "erc.net_connectivity:[\"VBIAS\"]", "reason": "no_such_net"}],
        "checked_by_assertion": ["erc.supply_short.substrate"],
        "checked_by_well_assertion": [],
        "layers_in_stream_without_declaration": ["67/44"],
    },
    "provenance": {
        "deck": {**PINNED_DECK, "released": True},
        "spec": {"path": "erc-supply-spec.json", "content_hash": "sha256:" + "5e" * 32},
        "substrate_bodies": [{"kind": "substrate", "id": "vsubs", "ties": ["psub_vss"]}],
    },
}

ERC_FIELDS = [
    "erc_status",
    "erc_finding_count",
    "spec_sha256",
    "deck",
    "supply_islands",
    "ties_checked",
    "ties_skipped",
    "supply_short_checked",
    "supply_short_inapplicable",
    "checked_by_assertion",
    "substrate_bodies",
]

ERC_PROJECTED = {
    "erc_status": "clean",
    "erc_finding_count": 0,
    "spec_sha256": "sha256:" + "5e" * 32,
    "deck": PINNED_DECK,
    "supply_islands": {"VDD": 1, "VSS": 1},
    "ties_checked": ["erc.missing_tie:[\"nwell_vdd\"]"],
    "ties_skipped": [SKIPPED_TIE],
    "supply_short_checked": ["erc.supply_short", "erc.supply_short.substrate"],
    "supply_short_inapplicable": [],
    "checked_by_assertion": ["erc.supply_short.substrate"],
    "substrate_bodies": [{"kind": "substrate", "id": "vsubs", "ties": ["psub_vss"]}],
}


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


def test_erc_fields_are_projected_from_a_fixed_report():
    """The eleven fields, keyed in the order the lint compares them.

    A rule's work is selected by the prefix of its id, and a `skipped` row is
    a skipped tie when its `id` says so, whatever its `reason` says:
    `SKIPPED_OTHER`'s reason names a tie, and it is not one (issue #1053). The
    deck keeps its two identity fields only, each island its count, the
    `inapplicable` row of another rule is nobody's, and the report is left as
    it was.
    """
    report = copy.deepcopy(FROZEN_ERC_REPORT)

    fields = record_projections.analog_erc_fields(report)

    assert fields == ERC_PROJECTED
    assert list(fields) == ERC_FIELDS
    assert report == FROZEN_ERC_REPORT


@pytest.mark.parametrize(
    "deck",
    [None, "sky130", {"name": "sky130"}],
    ids=["none", "not-a-dict", "no-hash"],
)
def test_erc_fields_record_a_deck_by_its_identity_or_none(deck):
    report = copy.deepcopy(FROZEN_ERC_REPORT)
    report["provenance"]["deck"] = deck

    assert record_projections.analog_erc_fields(report)["deck"] == (
        {"name": "sky130", "content_hash": None} if deck == {"name": "sky130"} else None
    )


@pytest.mark.parametrize(
    "report",
    [
        {},
        {"erc_status": None, "erc_finding_count": None, "nets": None, "erc_coverage": None, "provenance": None},
    ],
    ids=["empty", "null-sections"],
)
def test_a_report_without_coverage_or_provenance_projects_empty_fields(report):
    """A missing or null section reads as empty, as the lint has always read
    a malformed frozen report: the gap is reported against the record, not
    raised."""
    fields = record_projections.analog_erc_fields(report)

    assert list(fields) == ERC_FIELDS
    assert fields == {
        "erc_status": None,
        "erc_finding_count": None,
        "spec_sha256": None,
        "deck": None,
        "supply_islands": {},
        "ties_checked": [],
        "ties_skipped": [],
        "supply_short_checked": [],
        "supply_short_inapplicable": [],
        "checked_by_assertion": [],
        "substrate_bodies": [],
    }


def test_runner_rejects_the_skipped_tie_and_passes_an_unrelated_skipped_row():
    """The runner's gate and the record's `ties_skipped` read a skipped row the
    same way. With both rows the run is refused, naming the tie alone; with
    only the unrelated row it passes and records no skipped tie."""
    findings = run_checks_common.erc_findings(FROZEN_ERC_REPORT, ("VDD", "VSS"))
    assert findings == [f"ERC skipped tie check(s): {[SKIPPED_TIE]}"]

    report = copy.deepcopy(FROZEN_ERC_REPORT)
    report["erc_coverage"]["skipped"] = [SKIPPED_OTHER]
    assert run_checks_common.erc_findings(report, ("VDD", "VSS")) == []
    assert record_projections.analog_erc_fields(report)["ties_skipped"] == []


def test_erc_fields_keep_a_supply_short_row_inapplicable_by_its_id():
    """An `erc.supply_short` row made inapplicable is the record's to carry.
    The runner refuses such a report, so the fixed report above has none."""
    report = copy.deepcopy(FROZEN_ERC_REPORT)
    row = {
        "id": "erc.supply_short.vdd",
        "reason": "substrate_isolation_undecidable",
        "missing": ["--deck naming the PDK family"],
    }
    report["erc_coverage"]["inapplicable"].append(row)
    report["erc_coverage"]["skipped"] = []

    fields = record_projections.analog_erc_fields(report)

    assert fields["supply_short_inapplicable"] == [row]
    assert run_checks_common.erc_findings(report, ("VDD", "VSS")) == [
        f"ERC supply_short inapplicable: {[row]}"
    ]


def test_writer_and_linter_bind_the_one_projection():
    assert run_checks_common.supply_net_correspondence is record_projections.supply_net_correspondence
    assert check_records.supply_net_correspondence is record_projections.supply_net_correspondence
    assert run_checks_common.analog_erc_fields is record_projections.analog_erc_fields
    assert check_records.analog_erc_fields is record_projections.analog_erc_fields


def test_physical_writer_and_linter_share_hold_slack_predicate():
    assert run_physical_utmi_top.hold_slack_ok is record_projections.hold_slack_ok
    assert check_records.hold_slack_ok is record_projections.hold_slack_ok


def test_the_committed_synth_netlist_path_is_one_definition_everywhere():
    """`SYNTH_NETLIST_PATH` (issue #1896) is the committed netlist's one spelling.

    The synthesis writer publishes to it, the physical driver stages it and the
    flow lint holds every physical record's `design.netlist.path` to it; the
    signoff gate re-hashes it for the `par` envelope under its `DIGITAL_*`
    family name. Each binds the same value, and it names a committed file.
    """
    assert record_projections.SYNTH_NETLIST_PATH == "design/netlist/usb_utmi_top.v"
    assert (REPO_ROOT / record_projections.SYNTH_NETLIST_PATH).is_file()
    assert run_synth_utmi_top.SYNTH_NETLIST_PATH == record_projections.SYNTH_NETLIST_PATH
    assert check_records.SYNTH_NETLIST_PATH == record_projections.SYNTH_NETLIST_PATH
    assert run_physical_utmi_top.NETLIST == REPO_ROOT / record_projections.SYNTH_NETLIST_PATH
    probe = (
        "import sys\n"
        "sys.path[:0] = ['flow', 'signoff']\n"
        "import check, record_projections\n"
        "assert check.DIGITAL_NETLIST == record_projections.SYNTH_NETLIST_PATH\n"
    )
    subprocess.run([sys.executable, "-c", probe], cwd=REPO_ROOT, check=True)


def test_flow_and_signoff_share_the_record_reader(tmp_path: Path):
    probe = """
import json, sys
from pathlib import Path
sys.path[:0] = ["flow", "signoff"]
import check, record_projections, run_flow

root = Path(sys.argv[1])
(root / "good.md").write_text('<!-- record-meta\\n{"a": "\\u00b5"}\\n-->\\n', encoding="utf-8")
(root / "bad.md").write_text("<!-- record-meta\\n{not json}\\n-->\\n", encoding="utf-8")
for read in (run_flow.read_record_meta, check._record_meta):
    assert read is record_projections.read_record_meta
    assert read(root / "good.md") == {"a": "\\u00b5"}
    for name, error in (("absent.md", FileNotFoundError), ("bad.md", json.JSONDecodeError)):
        try:
            read(root / name)
        except error:
            continue
        raise AssertionError(name)
"""
    subprocess.run([sys.executable, "-c", probe, str(tmp_path)], cwd=REPO_ROOT, check=True)


@pytest.mark.parametrize("writer", [
    "run_synth_utmi_top", "run_physical_utmi_top", "postlayout_verify_utmi_top",
])
def test_utmi_writer_imports_without_loading_record_lint(writer):
    probe = (
        f"import sys\nimport {writer}\n"
        "assert {'check_records', 'flow.check_records'}.isdisjoint(sys.modules)"
    )
    subprocess.run([sys.executable, "-c", probe], cwd=FLOW_DIR, check=True)


def test_fv_netlist_source_returns_first_matching_row_even_without_a_hash():
    first = {"path": "build/staged/dut.v"}
    later = {"path": "layout/dut.v", "sha256": "later-digest"}
    sources = [None, {"path": "build/other.v"}, first, later]
    assert record_projections.fv_netlist_source(sources, "layout/dut.v") is first


@pytest.mark.parametrize("sources", [
    None,
    [],
    ["dut.v", {"sha256": "cell-digest"}, {"path": None}, {"path": 17}, {"path": "build/other-dut.v"}],
])
def test_fv_netlist_source_returns_none_without_a_matching_path(sources):
    assert record_projections.fv_netlist_source(sources, "layout/dut.v") is None


def _dropped_envelope(dropped) -> dict:
    return {"environment": {"sdf": {"dropped": dropped}}}


def test_sdf_dropped_counts_sorts_classes_and_reads_a_missing_count_as_zero():
    counts = record_projections.sdf_dropped_counts(_dropped_envelope({
        "timingcheck": {"count": "7"},
        "interconnect_zero": {"count": 3},
        "no_count": {},
        "null_block": None,
    }))

    assert list(counts.items()) == [
        ("interconnect_zero", 3), ("no_count", 0), ("null_block", 0), ("timingcheck", 7),
    ]


@pytest.mark.parametrize("envelope", [
    {}, {"environment": None}, {"environment": {"sdf": None}}, _dropped_envelope(None), _dropped_envelope({}),
])
def test_sdf_dropped_counts_is_empty_without_dropped_classes(envelope):
    assert record_projections.sdf_dropped_counts(envelope) == {}


def test_sdf_dropped_counts_refuses_a_count_that_is_not_a_number():
    with pytest.raises(ValueError):
        record_projections.sdf_dropped_counts(_dropped_envelope({"timingcheck": {"count": "many"}}))


@pytest.mark.parametrize("envelope, expected", [
    ({"environment": {"sdf": {"annotated": True}}}, True),
    ({"environment": {"sdf": {"annotated": False}}}, False),
    ({"environment": {"sdf": {"annotated": None}}}, False),
    ({"environment": {"sdf": {"annotated": 1}}}, False),
    ({"environment": {"sdf": {"annotated": "true"}}}, False),
    ({"environment": {"sdf": {}}}, False),
    ({"environment": {"sdf": None}}, False),
    ({"environment": None}, False),
    ({}, False),
])
def test_sdf_is_annotated_accepts_only_a_literal_true(envelope, expected):
    assert record_projections.sdf_is_annotated(envelope) is expected


def test_format_record_meta_frames_indented_json():
    block = record_projections.format_record_meta({"a": 1, "b": [2]})
    assert block == '<!-- record-meta\n{\n  "a": 1,\n  "b": [\n    2\n  ]\n}\n-->'
    assert record_projections.parse_record_meta(f"{block}\n\n# title\n") == {"a": 1, "b": [2]}


def test_parse_record_meta_reads_the_first_block():
    text = '# title\n<!-- record-meta\n{"a": 1}\n-->\nbody -->\n<!-- record-meta\n{"a": 2}\n-->\n'
    assert record_projections.parse_record_meta(text) == {"a": 1}


def test_parse_record_meta_ignores_a_closing_marker_before_the_block():
    text = "a --> b\n<!-- record-meta\n[1]\n-->\n"
    assert record_projections.parse_record_meta(text) == [1]


@pytest.mark.parametrize("text", ["no header\n", "<!-- record-meta\n{}\n", "<!-- record-meta\n{\n-->\n"])
def test_parse_record_meta_raises_value_error(text):
    with pytest.raises(ValueError):
        record_projections.parse_record_meta(text)


@pytest.mark.parametrize("text, message", [
    ("no header\n", "no `<!-- record-meta ... -->` block"),
    ("<!-- record-meta\n{}\n", "unterminated `<!-- record-meta` block"),
])
def test_parse_record_meta_names_the_missing_marker(text, message):
    with pytest.raises(record_projections.RecordMetaMarkerError) as raised:
        record_projections.parse_record_meta(text)
    assert str(raised.value) == message


def test_utmi_erc_fields_keeps_record_order_and_the_serialized_tie_search():
    """#1236: `ties_skipped` searches the whole row, not the rule id."""
    by_reason = {"id": "erc.other", "reason": "needs missing_tie inputs"}
    report = {"erc_coverage": {"skipped": [by_reason, {"id": "erc.floating"}]}}
    fields = record_projections.utmi_erc_fields(report, strict_ids=True)
    assert list(fields) == [
        "erc_status",
        "erc_finding_count",
        "supply_islands",
        "ties_checked",
        "ties_skipped",
        "supply_short_checked",
        "connectivity_inapplicable",
    ]
    assert fields["ties_skipped"] == [by_reason]


def test_utmi_erc_fields_rejects_a_non_string_checked_id_only_when_strict():
    report = {"erc_coverage": {"checked": [7, "erc.missing_tie.nwell", "erc.supply_short"]}}
    with pytest.raises(AttributeError):
        record_projections.utmi_erc_fields(report, strict_ids=True)
    fields = record_projections.utmi_erc_fields(report, strict_ids=False)
    assert fields["ties_checked"] == ["erc.missing_tie.nwell"]
    assert fields["supply_short_checked"] == ["erc.supply_short"]


def test_sta_timing_fields_keep_record_and_diagnostic_order():
    assert record_projections.STA_SLACK_FIELDS == (
        "worst_slack_ns",
        "total_negative_slack_ns",
        "worst_hold_slack_ns",
        "total_negative_hold_slack_ns",
    )
    assert record_projections.STA_TIMING_FIELDS == (
        *record_projections.STA_SLACK_FIELDS,
        "setup_violation_count",
        "hold_violation_count",
    )


@pytest.mark.parametrize(
    ("completeness", "endpoints", "registers"),
    [
        ({}, None, None),
        ({"unconstrained_endpoints": None, "unclocked_registers": {}}, None, None),
        ({"unclocked_registers": {"count": None}}, None, None),
        ({"unclocked_registers": {"count": 7}}, None, 7),
        ({"unconstrained_endpoints": {"count": 0}}, 0, None),
    ],
)
def test_sta_constraint_counts(completeness, endpoints, registers):
    assert list(record_projections.sta_constraint_counts(completeness).items()) == [
        ("unconstrained_endpoints", endpoints),
        ("unclocked_registers", registers),
    ]


@pytest.mark.parametrize(
    ("envelope", "expected"),
    [
        ({}, (None, None, None, None, None)),
        ({"parasitics": None, "net_count": 3, "pin_count": None}, (3, None, None, None, None)),
        (
            {"net_count": 0, "pin_count": 0, "parasitics": {"r_count": 0, "c_count": 0, "cc_count": 0}},
            (0, 0, 0, 0, 0),
        ),
        (
            {"net_count": 1, "pin_count": 2, "parasitics": {"r_count": 3, "c_count": 4, "cc_count": 5}},
            (1, 2, 3, 4, 5),
        ),
    ],
)
def test_extraction_counts(envelope, expected):
    keys = ("net_count", "pin_count", "r_count", "c_count", "cc_count")
    assert list(record_projections.extraction_counts(envelope).items()) == list(zip(keys, expected))


def test_warnings_only_mismatches_keeps_order_and_three_fields_of_non_error_rows():
    rows = [
        {"category": "a", "severity": "warning", "description": "first", "extra": 1},
        {"category": "b", "severity": "error", "description": "dropped"},
        {"category": "c"},
    ]
    assert record_projections.warnings_only_mismatches(rows) == [
        {"category": "a", "severity": "warning", "description": "first"},
        {"category": "c", "severity": None, "description": None},
    ]
    assert record_projections.warnings_only_mismatches([]) == []


def test_supply_island_counts_keeps_order_and_the_last_repeated_name():
    report = {
        "nets": [
            {"name": "VPWR", "matched_islands": 2},
            {"name": "VGND", "matched_islands": 1},
            {"name": "VPWR", "matched_islands": 1},
            {"name": "VPB"},
        ]
    }
    counts = record_projections.supply_island_counts(report)
    assert list(counts.items()) == [("VPWR", 1), ("VGND", 1), ("VPB", None)]


@pytest.mark.parametrize("report", [{}, {"nets": None}, {"nets": []}])
def test_supply_island_counts_is_empty_without_nets(report):
    assert record_projections.supply_island_counts(report) == {}
