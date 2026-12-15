"""The exact-pair schematic-leg equivalence gate shared by every leaf pex runner.

Why exact pairs (the regression these tests pin): the committed schematic reference
covers far more corners than a leaf pex bench requests (225 for the receivers and
the pull-up, 45 for the differential receiver) but a bench requests only two, so a
delta carrying the right *number* of rows with the reference value in each is not
evidence the requested bench ran -- rows lifted from unrequested corners would pass
a count-only check. The hermit probe behind these tests built exactly such an
envelope at `4bdccc4` (36 rows, passing status, reference value in every row, the
requested binding corner absent) and the count-only gate returned True. These tests
build the same shape from the committed DP reference against the shared gate and
require False. Issue #425 retired the last count-only gate -- the inline
`check_equivalence` sim/diff-receiver-pex had kept, which exited 0 on that very
shape -- so the same controls now run against the committed differential-receiver
reference too. The receiver envelopes use 7 measurements (the 8th, the
internal-node vref_v probe, is deliberately absent from the pex benches -- not
extraction-portable, klayout-tools#6990). Toolchain-free: committed JSON only, no
klt, no ngspice, nothing written.
"""

import json
import math
import sys
from pathlib import Path

import pytest

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))

from harness import pex_equivalence  # noqa: E402

DP_PEX = SIM / "se-receiver-dp-pex"
PU_PEX = SIM / "dplus-pullup-pex"
DIFF_PEX = SIM / "diff-receiver-pex"
DP_REFERENCE = json.loads((SIM / "se-receiver-dp-thresholds/corners/"
                           "20261020-205102-ea63f5c/report.json").read_text())
PU_REFERENCE = json.loads((SIM / "dplus-pullup-tolerance/corners/"
                           "20261020-174658-ca4a45a/report.json").read_text())
DIFF_REFERENCE = json.loads((SIM / "diff-receiver-sensitivity/corners/"
                             "20261020-172719-ca4a45a/report.json").read_text())

# per bench: its committed reference, the binding corner it requests beside
# tt/3.300V/27C, its measurement count, and a corner of that reference it does
# NOT request -- lifting that corner's rows is what a count-only gate passed
BENCHES = {
    "se-receiver-dp-pex": (DP_REFERENCE, "ff_lh/3.000V/100C", 7, "ff_ll/3.000V/100C"),
    "dplus-pullup-pex": (PU_REFERENCE, "fs_hl/3.000V/100C", 26, "sf/3.000V/100C"),
    "diff-receiver-pex": (DIFF_REFERENCE, "sf/3.000V/100C", 18, "ff/3.000V/-40C"),
}


def envelope_from(reference, corners, measurements, status="pass"):
    """A synthetic klt pex envelope whose schematic leg lifts (corner, measurement)
    values verbatim from the committed reference -- the hermit probe's shape."""
    values = {(c["corner_id"], m["name"]): m["value"]
              for c in reference["corners"] for m in c["measurements"]}
    delta = [{"corner_id": cid, "spec_row": name,
              "schematic_value": values[(cid, name)],
              "extracted_value": values[(cid, name)], "status": "pass"}
             for cid in corners for name in measurements]
    return {"status": status, "corner_count": len(corners), "delta": delta,
            "passed": len(delta), "failed": 0, "errored": 0}


def test_unit_corner_id_matches_the_report_spelling():
    assert pex_equivalence.unit_corner_id(
        {"process": "tt", "temperature_c": 27, "supply_v": {"vsup": 3.3}}) == "tt/3.300V/27C"
    assert pex_equivalence.unit_corner_id(
        {"process": "ff_lh", "temperature_c": 100, "supply_v": {"vsup": 3.0}}) == "ff_lh/3.000V/100C"
    assert pex_equivalence.unit_corner_id(
        {"process": "fs_hl", "temperature_c": 100, "supply_v": {"vsup": 3.0}}) == "fs_hl/3.000V/100C"


@pytest.mark.parametrize("bench", list(BENCHES))
def test_expected_pairs_are_the_requested_bench_not_the_reference_matrix(bench):
    # the receiver benches carry 7 of the committed bench's 8 measurements: the 8th
    # (vref_v) probes a DUT-internal node by name and is not extraction-portable
    # (klayout-tools#6990), so it is absent from the pex request by design
    reference, binding, n_meas, unrequested = BENCHES[bench]
    tb = json.loads((SIM / bench / "testbench/tb.json").read_text())
    pairs = pex_equivalence.expected_pairs(tb)
    assert len(pairs) == 2 * n_meas
    assert ("tt/3.300V/27C", tb["measurements"][0]["name"]) in pairs
    assert (binding, tb["measurements"][-1]["name"]) in pairs
    # the other corners of the committed reference are NOT requested -- and they do
    # exist there, so lifting their rows into a delta is possible
    assert (unrequested, tb["measurements"][0]["name"]) not in pairs
    assert unrequested in {c["corner_id"] for c in reference["corners"]}


@pytest.mark.parametrize("bench", list(BENCHES))
def test_extracted_corners_follow_the_request_in_order(bench):
    """The grading view per bench: one (corner id, supply, raw measurements) per
    requested unit, in the request's own order -- not the delta's, not the
    reference matrix's -- each raw map keyed by the request's measurements (the
    pairs `expected_pairs` names) and carrying the rows' extracted leg verbatim."""
    reference, binding, n_meas, _ = BENCHES[bench]
    tb = json.loads((SIM / bench / "testbench/tb.json").read_text())
    names = [m["name"] for m in tb["measurements"]]
    committed = pex_equivalence.committed_values(reference)
    env = envelope_from(reference, [binding, "tt/3.300V/27C"], names)  # delta: binding first
    for r in env["delta"]:
        r["extracted_value"] = r["schematic_value"] + 0.5
    corners = list(pex_equivalence.extracted_corners(env, tb))
    assert [cid for cid, _, _ in corners] == ["tt/3.300V/27C", binding]
    assert [supply for _, supply, _ in corners] == [3.3, 3.0]
    assert [list(raw) for _, _, raw in corners] == [names, names]
    pairs = [(cid, name) for cid, _, raw in corners for name in raw]
    assert pairs == pex_equivalence.expected_pairs(tb) and len(pairs) == 2 * n_meas
    assert all(raw[name] == committed[(cid, name)] + 0.5 for cid, _, raw in corners for name in raw)
    # the request's order is the traversal's order
    reordered = {**tb, "corners": {**tb["corners"], "units": tb["corners"]["units"][::-1]}}
    assert [cid for cid, _, _ in pex_equivalence.extracted_corners(env, reordered)] == [
        binding, "tt/3.300V/27C"]


def test_extracted_corners_grade_view_of_missing_duplicate_and_unrequested_rows():
    """What the grading view reads, pinned: a requested row the envelope lacks,
    or that carries no extracted value, is None; of duplicate rows the last one
    is read; rows the request never asked for -- another corner's, or a
    measurement it never named -- are never read; a value passes through as it
    came. The same envelope fails the gate: the view does not judge rows."""
    tb = json.loads((DP_PEX / "testbench/tb.json").read_text())
    names = [m["name"] for m in tb["measurements"]]
    tt, binding, unrequested = "tt/3.300V/27C", "ff_lh/3.000V/100C", "ff_ll/3.000V/100C"
    env = envelope_from(DP_REFERENCE, [tt, binding], names)
    committed = pex_equivalence.committed_values(DP_REFERENCE)

    def row(cid, name):
        return next(r for r in env["delta"] if (r["corner_id"], r["spec_row"]) == (cid, name))

    env["delta"].remove(row(tt, names[0]))            # absent -> None
    del row(tt, names[1])["extracted_value"]          # no extracted value -> None
    row(tt, names[2])["extracted_value"] = "invalid"  # passes through as it came
    row(tt, names[3])["extracted_value"] = False
    row(tt, names[4])["extracted_value"] = float("inf")
    row(tt, names[6])["extracted_value"] = float("nan")
    env["delta"].append(dict(row(tt, names[5]), extracted_value=0.125))  # duplicate: last read
    env["delta"].insert(0, dict(row(binding, names[0]), extracted_value=9.0))  # earlier: not
    env["delta"] += [{"corner_id": unrequested, "spec_row": n, "schematic_value": 0.0,
                      "extracted_value": 0.0, "status": "pass"} for n in names]
    env["delta"].append({"corner_id": tt, "spec_row": "vref_v", "schematic_value": 0.0,
                         "extracted_value": 0.0, "status": "pass"})
    assert not pex_equivalence.check_equivalence(env, tb, DP_REFERENCE)[0]

    corners = {cid: raw for cid, _, raw in pex_equivalence.extracted_corners(env, tb)}
    assert list(corners) == [tt, binding]
    assert {k: v for k, v in corners[tt].items() if k != names[6]} == {
        names[0]: None, names[1]: None, names[2]: "invalid", names[3]: False,
        names[4]: float("inf"), names[5]: 0.125}
    assert math.isnan(corners[tt][names[6]])
    assert corners[binding] == {name: committed[(binding, name)] for name in names}


@pytest.mark.parametrize("envelope", [{}, {"delta": None}, {"delta": []}],
                         ids=["no-delta", "null-delta", "empty-delta"])
def test_extracted_corners_read_an_absent_leg_as_all_missing(envelope):
    tb = json.loads((DP_PEX / "testbench/tb.json").read_text())
    names = [m["name"] for m in tb["measurements"]]
    corners = list(pex_equivalence.extracted_corners(envelope, tb))
    assert [cid for cid, _, _ in corners] == ["tt/3.300V/27C", "ff_lh/3.000V/100C"]
    assert all(raw == dict.fromkeys(names) for _, _, raw in corners)


@pytest.mark.parametrize("bench", list(BENCHES))
def test_reference_values_reproduce_equivalence(bench):
    """The positive control per bench: its own two requested corners lifted verbatim
    from the committed record pass -- 14, 52 and (on this gate since issue #425)
    36 rows."""
    reference, binding, n_meas, _ = BENCHES[bench]
    tb = json.loads((SIM / bench / "testbench/tb.json").read_text())
    names = [m["name"] for m in tb["measurements"]]
    env = envelope_from(reference, ["tt/3.300V/27C", binding], names)
    ok, rows = pex_equivalence.check_equivalence(env, tb, reference)
    assert ok, [r for r in rows if r["verdict"] != "ok"]
    assert len(rows) == 2 * n_meas and all(r["verdict"] == "ok" and r["rel_dev"] == 0 for r in rows)


@pytest.mark.parametrize("bench", list(BENCHES))
def test_a_row_set_with_the_binding_corner_missing_fails(bench):
    """The hermit probe's envelope, per bench: 2 corners x measurements rows, passing
    status, the reference value in every row -- but the requested binding corner
    replaced by an unrequested corner that also exists in the committed reference.
    A count-only gate passes this (sim/diff-receiver-pex's did, exiting 0, until
    issue #425); the exact-pair gate rejects it."""
    reference, _, n_meas, unrequested = BENCHES[bench]
    tb = json.loads((SIM / bench / "testbench/tb.json").read_text())
    names = [m["name"] for m in tb["measurements"]]
    env = envelope_from(reference, ["tt/3.300V/27C", unrequested], names)
    assert len(env["delta"]) == 2 * n_meas  # the only thing a count-only gate checks
    committed = pex_equivalence.committed_values(reference)
    assert all(r["schematic_value"] == committed[(r["corner_id"], r["spec_row"])]
               for r in env["delta"])
    ok, rows = pex_equivalence.check_equivalence(env, tb, reference)
    assert not ok
    verdicts = [r["verdict"] for r in rows if r["verdict"] != "ok"]
    assert sum("missing delta row" in v for v in verdicts) == n_meas
    assert sum("not a requested" in v for v in verdicts) == n_meas


def test_duplicate_row_fails():
    tb = json.loads((DP_PEX / "testbench/tb.json").read_text())
    names = [m["name"] for m in tb["measurements"]]
    env = envelope_from(DP_REFERENCE, ["tt/3.300V/27C", "ff_lh/3.000V/100C"], names)
    env["delta"].append(dict(env["delta"][0]))
    ok, rows = pex_equivalence.check_equivalence(env, tb, DP_REFERENCE)
    assert not ok and any(r["verdict"] == "duplicate delta row" for r in rows)


def test_non_finite_value_fails():
    tb = json.loads((DP_PEX / "testbench/tb.json").read_text())
    names = [m["name"] for m in tb["measurements"]]
    env = envelope_from(DP_REFERENCE, ["tt/3.300V/27C", "ff_lh/3.000V/100C"], names)
    env["delta"][3]["schematic_value"] = float("inf")
    env["delta"][4]["schematic_value"] = None
    ok, rows = pex_equivalence.check_equivalence(env, tb, DP_REFERENCE)
    assert not ok and sum(1 for r in rows if "non-finite" in r["verdict"]) == 2


def test_drifted_value_fails_within_tolerance_rules():
    tb = json.loads((DP_PEX / "testbench/tb.json").read_text())
    names = [m["name"] for m in tb["measurements"]]
    env = envelope_from(DP_REFERENCE, ["tt/3.300V/27C", "ff_lh/3.000V/100C"], names)
    env["delta"][0]["schematic_value"] *= 1 + 5e-4  # far above the 1e-6 gate
    ok, rows = pex_equivalence.check_equivalence(env, tb, DP_REFERENCE)
    assert not ok and any(r["verdict"] == "MISMATCH" for r in rows)


def test_envelope_status_must_be_pass():
    tb = json.loads((DP_PEX / "testbench/tb.json").read_text())
    names = [m["name"] for m in tb["measurements"]]
    env = envelope_from(DP_REFERENCE, ["tt/3.300V/27C", "ff_lh/3.000V/100C"], names, status="error")
    ok, rows = pex_equivalence.check_equivalence(env, tb, DP_REFERENCE)
    assert not ok and any("envelope status" in r["verdict"] for r in rows)
