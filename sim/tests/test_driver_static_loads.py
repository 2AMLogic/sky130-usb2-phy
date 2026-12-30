"""Toolchain-free tests for the driver-static load fixtures and endpoints (#916).

No klt, ngspice or PDK. Row 6-04 is measured at three kinds of load: the nominal
fixtures (VOH into 15 kohm to ground, VOL into 1.5 kohm to 3.6 V), the literal
reading of the row's parenthetical for VOH (1.5 kohm to 3.6 V) and the
heavier-load endpoints (VOH into 14.25 kohm to ground, VOL into 1.425 kohm to
3.6 V). These tests pin that the endpoints were added beside the nominal and
literal fixtures -- which keep their names, loads and checks -- that each
endpoint drives the pad the way its nominal fixture does, that every one of
them is graded against the ratified row, and that the record's Method names
the load behind each measurement. They say nothing about the circuit; that is
the recorded run.
"""

import json
import re
from pathlib import Path

import pytest

from harness import matrix as mx, results as rs, spec_limits as sl

SIM = Path(__file__).resolve().parents[1]
EXP = SIM / "driver-static"
TB = json.loads((EXP / "testbench/tb.json").read_text())
DECK = (EXP / "testbench/driver_static_tb.spice").read_text()
VOH, VOL = {"min": 2.8, "max": 3.6}, {"min": 0.0, "max": 0.3}

#: measurement stem -> (driver instance, pad node stem, load ohm text, far node, bound)
FIXTURES = {
    "voh": ("xvoh", "voh", "15k", "0", VOH),
    "voh15": ("xvoh15", "voh15", "1.5k", "pu", VOH),
    "vol": ("xvol", "vol", "1.5k", "pu", VOL),
}
ENDPOINTS = {
    "voh_14k25": ("xvoh14k25", "voh14k25", "14.25k", "0", VOH),
    "vol_1k425": ("xvol1k425", "vol1k425", "1.425k", "pu", VOL),
}


def instance(name):
    """`(control pins, pad nodes)` of one driver instance in the deck."""
    m = re.search(rf"^{name} vdd 0 (\S+) (\S+) (\S+) (\S+) (\S+) (\S+) differential_driver$", DECK, re.M)
    assert m, f"{name}: no such driver instance"
    return m.groups()[:4], m.groups()[4:]


def loads_on(node):
    """Every resistor on `node`, as (name, far node, value)."""
    return [(n, b, v) for n, a, b, v in re.findall(r"^(r\S+) (\S+) (\S+) (\S+)$", DECK, re.M) if a == node]


@pytest.mark.parametrize("stem", [*FIXTURES, *ENDPOINTS])
def test_each_measurement_reads_a_pad_with_exactly_its_own_load(stem):
    inst, node, value, far, bound = {**FIXTURES, **ENDPOINTS}[stem]
    _, pads = instance(inst)
    assert pads == (f"{node}_dp", f"{node}_dm")
    for line in ("dp", "dm"):
        (_, got_far, got_value), = loads_on(f"{node}_{line}")
        assert (got_far, got_value) == (far, value)
        name = f"{stem}_{line}_v"
        assert TB["measure"][name] == {"spice": f".meas dc {name} FIND v({node}_{line}) AT=0"}
        assert TB["checks"][name] == bound


def test_the_pull_up_rail_of_the_low_side_loads_is_3v6():
    assert re.search(r"^vpu pu 0 dc 3\.6$", DECK, re.M)


def test_nominal_and_literal_fixtures_keep_their_names_loads_and_checks():
    # the values main carried before the endpoints were added, spelled out
    assert "rvohp voh_dp 0 15k\nrvohm voh_dm 0 15k\n" in DECK
    assert "rvoh15p voh15_dp pu 1.5k\nrvoh15m voh15_dm pu 1.5k\n" in DECK
    assert "rvolp vol_dp pu 1.5k\nrvolm vol_dm pu 1.5k\n" in DECK
    for name, bound in (("voh_dp_v", VOH), ("voh_dm_v", VOH), ("voh15_dp_v", VOH), ("voh15_dm_v", VOH),
                        ("vol_dp_v", VOL), ("vol_dm_v", VOL)):
        assert TB["checks"][name] == bound and name in TB["measure"]


@pytest.mark.parametrize("endpoint,nominal", [("voh_14k25", "voh"), ("vol_1k425", "vol")])
def test_an_endpoint_differs_from_its_nominal_fixture_only_in_the_load(endpoint, nominal):
    e_inst, _, e_value, e_far, e_bound = ENDPOINTS[endpoint]
    n_inst, _, n_value, n_far, n_bound = FIXTURES[nominal]
    assert instance(e_inst)[0] == instance(n_inst)[0]  # TXDP, TXDM, DRVEN, OE
    assert e_inst != n_inst                             # its own driver copy
    assert (e_far, e_bound) == (n_far, n_bound) and e_value != n_value


def test_endpoint_loads_are_the_fixtures_minus_five_percent():
    def ohms(text):
        return float(text[:-1]) * 1000.0
    assert ohms(ENDPOINTS["voh_14k25"][2]) == pytest.approx(0.95 * ohms(FIXTURES["voh"][2]))
    assert ohms(ENDPOINTS["vol_1k425"][2]) == pytest.approx(0.95 * ohms(FIXTURES["vol"][2]))


def test_every_voh_vol_measurement_is_graded_against_the_ratified_row():
    limits = sl.measurement_limits("driver-static", TB)
    for stem, (*_, bound) in {**FIXTURES, **ENDPOINTS}.items():
        for line in ("dp", "dm"):
            entry = limits[f"{stem}_{line}_v"]
            assert entry["row"] == "6-04" and entry["limits"] == bound
            assert entry["role"] == ("voh" if bound is VOH else "vol")
    assert sl.ROW_BOUNDS["6-04"] == {"voh": {**VOH, "unit": "V"}, "vol": {**VOL, "unit": "V"}}
    for variant in (None, "resistor-sets"):
        tb = rs.resolve_tb(TB, variant)
        matrix = mx.load_by_id(tb["matrix_id"])
        request = rs.build_request(tb, matrix, backend="batch")
        sl.apply(request, "driver-static", tb)
        assert mx.check_request(request, matrix) == []
        graded = {m["name"]: m["limits"] for m in request["measurements"] if "limits" in m}
        for stem, (*_, bound) in ENDPOINTS.items():
            assert graded[f"{stem}_dp_v"] == graded[f"{stem}_dm_v"] == bound


@pytest.mark.parametrize("name,value,problem", [
    ("voh_14k25_dp_v", 2.79, "voh_14k25_dp_v=2.79 below min 2.8"),
    ("voh_14k25_dm_v", 3.61, "voh_14k25_dm_v=3.61 above max 3.6"),
    ("vol_1k425_dp_v", 0.31, "vol_1k425_dp_v=0.31 above max 0.3"),
    ("vol_1k425_dm_v", -0.01, "vol_1k425_dm_v=-0.01 below min 0.0"),
])
def test_an_endpoint_outside_the_row_fails(name, value, problem):
    assert rs.rule_problems(name, TB["checks"][name], {name: value}, 3.3) == [problem]


@pytest.mark.parametrize("name,value", [("voh_14k25_dp_v", 2.8), ("voh_14k25_dp_v", 3.6),
                                        ("vol_1k425_dm_v", 0.0), ("vol_1k425_dm_v", 0.3)])
def test_the_row_bounds_are_inclusive_at_the_endpoints_too(name, value):
    assert rs.rule_problems(name, TB["checks"][name], {name: value}, 3.3) == []


@pytest.mark.parametrize("variant", [None, "resistor-sets"])
def test_method_names_the_load_and_kind_of_every_voh_vol_measurement(variant):
    tb = rs.resolve_tb(TB, variant)
    bullet, = [b for b in tb["record"]["method"] if b.startswith("Load behind each VOH/VOL measurement")]
    for part in ("Nominal fixtures: `voh_dp_v` / `voh_dm_v`, 15 kohm to ground; "
                 "`vol_dp_v` / `vol_dm_v`, 1.5 kohm to 3.6 V.",
                 "Literal reading of the section 6-04 parenthetical for VOH: "
                 "`voh15_dp_v` / `voh15_dm_v`, 1.5 kohm to 3.6 V.",
                 "`voh_14k25_dp_v` / `voh_14k25_dm_v`, driven high into 14.25 kohm to ground",
                 "`vol_1k425_dp_v` / `vol_1k425_dm_v`, driven low into 1.425 kohm to 3.6 V",
                 "The endpoints add measurements and replace none"):
        assert part in bullet
    assert bullet.index("Nominal fixtures:") < bullet.index("Literal reading") < bullet.index("Endpoints (")
    assert "14.25 kohm to ground and VOL into 1.425 kohm to 3.6 V" in tb["claim"]
