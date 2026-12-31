"""Toolchain-free tests for the receiver edge-skew experiment (issue #871, #900).

No klt, ngspice or PDK: reports are synthetic. These prove the harness accepts a consistent
grid, that a missing, non-finite or chattering crossing, a wrong-way first crossing, a wrong
stimulus crossover voltage, an offset outside row 6-17's window and an incomplete grid never
pass, and that only the 24 single-ended-to-differential offsets carry a limit (the ratified
row 6-17 window, DR-0018): the crossing times and the both-low / both-high intervals are
reported, not graded. `recompute.py`'s waveform arithmetic is checked against
piecewise-linear waveforms with known crossings. They say nothing about the circuit itself;
that is the recorded 45-corner run.
"""

import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import corner_envelope, meas, render, render_manifest, synthetic_report
from harness import matrix as mx, results as rs, spec_limits

SIM = Path(__file__).resolve().parents[1]
REPO = SIM.parent
EXP = "receiver-edge-skew"
MATRIX = mx.load()
TB = json.loads((SIM / EXP / "testbench/tb.json").read_text())
CROSSOVERS = {"c1p3": 1.3, "c1p65": 1.65, "c2p0": 2.0}
WINDOW_NS = 20.833   # 3 clk_144 cycles, row 6-17's window (DR-0018)
OFFSETS = {n for n in TB["measure"] if n.startswith(("off_dp_", "off_dm_"))}


def load_recompute():
    spec = importlib.util.spec_from_file_location("receiver_skew_recompute", SIM / EXP / "recompute.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def case_names(tag):
    """The quantities of one (set, direction) case and a consistent set of values for it."""
    pad, rxd, rxdp, rxdm = 103.0, 106.9, 109.1, 106.3
    if tag.endswith("_kj"):
        pad, rxd, rxdp, rxdm = 202.0, 205.0, 205.1, 208.1
    return {
        f"t_pad_{tag}_ns": pad, f"v_pad_{tag}_v": CROSSOVERS[tag.split("_")[1]],
        f"t_rxd_{tag}_ns": rxd, f"t_rxd_first_{tag}_ns": rxd, f"t_rxd_last_{tag}_ns": rxd,
        f"t_rxdp_{tag}_ns": rxdp, f"t_rxdp_first_{tag}_ns": rxdp, f"t_rxdp_last_{tag}_ns": rxdp,
        f"t_rxdm_{tag}_ns": rxdm, f"t_rxdm_first_{tag}_ns": rxdm, f"t_rxdm_last_{tag}_ns": rxdm,
        f"off_dp_{tag}_ns": rxdp - rxd, f"off_dm_{tag}_ns": rxdm - rxd,
        f"both_low_{tag}_ns": max(0.0, rxdm - rxdp), f"both_high_{tag}_ns": max(0.0, rxdp - rxdm),
    }


def corner_values():
    """One corner's 180 values in display units (ns, V), consistent with every check (all
    corners alike)."""
    out = {}
    for n in TB["measure"]:
        if n.startswith("t_rxd_") and "_first_" not in n and "_last_" not in n:
            out.update(case_names(n[len("t_rxd_"):-len("_ns")]))
    assert len(out) == len(TB["measure"])
    return out


def raw_values():
    """The same corner as a `klt sim` report carries it: every `_ns` value in raw seconds,
    the tb.json `scale` (1e9) below the harness's display units."""
    return {n: (x / 1e9 if n.endswith("_ns") else x) for n, x in corner_values().items()}


def report(tamper=None):
    values = raw_values()
    return synthetic_report(MATRIX, lambda _p, _t, _v: values, tamper=tamper)


def test_good_grid_passes():
    results, problems = rs.evaluate(report(), MATRIX.points(), TB)
    assert problems == [] and len(results) == 45
    assert all(len(r["measurements"]) == 180 for r in results)


@pytest.mark.parametrize("tamper,needle", [
    # a crossing the simulator cannot find (an output that never reaches VDD/2)
    (lambda r: r["corners"][5]["measurements"].remove(meas(r, 5, "t_rxd_e4_c1p3_jk_ns")), "t_rxd_e4_c1p3_jk_ns"),
    (lambda r: meas(r, 5, "t_rxdm_e20_c2p0_kj_ns").update(value=float("nan")), "t_rxdm_e20_c2p0_kj_ns"),
    (lambda r: meas(r, 5, "off_dp_e4_c1p3_jk_ns").update(value=None), "off_dp_e4_c1p3_jk_ns"),
    # chatter: the last crossing is not the directed one
    (lambda r: meas(r, 6, "t_rxd_last_e4_c1p3_jk_ns").update(value=1.074e-07), "differs from t_rxd_e4_c1p3_jk_ns"),
    (lambda r: meas(r, 6, "t_rxdp_last_e20_c1p65_kj_ns").update(value=2.1515e-07), "differs from t_rxdp_e20_c1p65_kj_ns"),
    # wrong-way first crossing (wrong initial state, a glitch)
    (lambda r: meas(r, 7, "t_rxdm_first_e4_c2p0_jk_ns").update(value=1.060e-07), "differs from t_rxdm_e4_c2p0_jk_ns"),
    (lambda r: meas(r, 7, "t_rxd_first_e20_c2p0_kj_ns").update(value=2.1805e-07), "differs from t_rxd_e20_c2p0_kj_ns"),
    # the stimulus did not cross where it was told to
    (lambda r: meas(r, 8, "v_pad_e20_c2p0_kj_v").update(value=2.5), "above max 2.01"),
    (lambda r: meas(r, 8, "v_pad_e4_c1p3_jk_v").update(value=1.0), "below min 1.29"),
    # a single-ended output outside row 6-17's window: late and early
    (lambda r: meas(r, 9, "off_dp_e20_c2p0_kj_ns").update(value=2.1e-08), "above max 20.833"),
    (lambda r: meas(r, 9, "off_dm_e20_c2p0_jk_ns").update(value=-2.1e-08), "below min -20.833"),
    # incomplete grid
    (lambda r: r["corners"].pop(), "missing from report"),
    (lambda r: r["corners"][2].update(status="error"), "simulation status"),
    (lambda r: r["corners"].__setitem__(1, r["corners"][0]), "dup"),
])
def test_bad_case_never_passes(tamper, needle):
    probs = rs.evaluate(report(tamper), MATRIX.points(), TB)[1]
    assert any(needle in p for p in probs), probs


def test_failure_names_corner_and_value():
    probs = rs.evaluate(report(lambda r: meas(r, 0, "v_pad_e4_c1p3_jk_v").update(value=1.0)), MATRIX.points(), TB)[1]
    assert any(p.startswith("tt_-40c_3.00v: v_pad_e4_c1p3_jk_v=1 ") for p in probs), probs


def test_offset_outside_the_window_names_the_corner_and_the_offset():
    probs = rs.evaluate(report(lambda r: meas(r, 0, "off_dm_e20_c2p0_kj_ns").update(value=2.09e-08)),
                        MATRIX.points(), TB)[1]
    assert any(p.startswith("tt_-40c_3.00v: off_dm_e20_c2p0_kj_ns=20.9 above max 20.833") for p in probs), probs


def test_bound_edges_pass():
    values = raw_values()
    values["v_pad_e4_c1p3_jk_v"], values["v_pad_e20_c2p0_kj_v"] = 1.29, 2.01
    # an offset exactly on either end of row 6-17's window is inside it
    values["off_dp_e4_c1p3_jk_ns"], values["off_dm_e20_c2p0_kj_ns"] = WINDOW_NS / 1e9, -WINDOW_NS / 1e9
    rep = synthetic_report(MATRIX, lambda _p, _t, _v: values)
    assert rs.evaluate(rep, MATRIX.points(), TB)[1] == []


def test_only_the_offsets_are_graded_against_row_6_17():
    """Row 6-17's window (DR-0018) is the one ratified bound: the 24 `off_dp_*` / `off_dm_*`
    measurements map to it at +/-20.833 ns, and nothing else does. The crossing flags and the
    crossover-voltage check on the stimulus stay engineering criteria; the crossing times and
    the both-low / both-high intervals are reported, not graded."""
    limits = spec_limits.measurement_limits(EXP, TB)
    assert set(limits) == OFFSETS and len(OFFSETS) == 24
    for name, entry in limits.items():
        assert entry["row"] == "6-17" and entry["role"] == "skew"
        assert entry["display_limits"] == {"min": -WINDOW_NS, "max": WINDOW_NS} and entry["unit"] == "ns"
        assert entry["limits"] == {"min": -WINDOW_NS / 1e9, "max": WINDOW_NS / 1e9} and entry["scale"] == 1e9
        assert TB["checks"][name] == {"min": -WINDOW_NS, "max": WINDOW_NS}
    assert {n for n, (row, _) in spec_limits.BENCH_ROWS[EXP].items() if row == "6-17"} == OFFSETS
    for name, rule in TB["checks"].items():
        if name.startswith("v_pad_"):
            assert set(rule) == {"min", "max"}
            nominal = CROSSOVERS[name.split("_")[3]]
            assert rule == {"min": nominal - 0.01, "max": nominal + 0.01}
        elif name in OFFSETS:
            assert set(rule) == {"min", "max"}
        else:
            assert set(rule) == {"same_as"} and rule["same_as"]["tol"] == 0.001
            directed = name.replace("_first_", "_").replace("_last_", "_")
            assert rule["same_as"]["measure"] == directed
    assert set(TB["checks"]) == {n for n in TB["measure"]
                                 if "_first_" in n or "_last_" in n or n.startswith("v_pad_")} | OFFSETS
    for n in ("t_pad_e4_c1p3_jk_ns", "t_rxd_e20_c2p0_kj_ns", "t_rxdp_e4_c1p3_jk_ns", "t_rxdm_e4_c1p3_jk_ns",
              "both_low_e4_c1p3_jk_ns", "both_high_e20_c2p0_kj_ns"):
        assert n in TB["measure"] and n not in TB["checks"]


def test_bench_shape():
    assert TB["analysis"] == {"kind": "tran", "args": "10p 300n"}
    assert TB["include"] == ["../../../design/netlist/differential_receiver.spice",
                             "../../../design/netlist/se_receiver_dp.spice",
                             "../../../design/netlist/se_receiver_dm.spice"]
    m = TB["measure"]
    assert len(m) == 180
    assert m["both_low_e4_c1p3_jk_ns"]["spice"].endswith("PARAM='max(0, t_rxdm_e4_c1p3_jk_ns - t_rxdp_e4_c1p3_jk_ns)'")
    assert m["both_low_e4_c1p3_kj_ns"]["spice"].endswith("PARAM='max(0, t_rxdp_e4_c1p3_kj_ns - t_rxdm_e4_c1p3_kj_ns)'")
    assert m["both_high_e4_c1p3_jk_ns"]["spice"].endswith("PARAM='max(0, t_rxdp_e4_c1p3_jk_ns - t_rxdm_e4_c1p3_jk_ns)'")
    assert m["t_rxd_e4_c1p3_jk_ns"]["spice"] == ".meas tran t_rxd_e4_c1p3_jk_ns WHEN v(rxd_e4_c1p3)=v(half) FALL=1 FROM=90n TO=180n"
    assert m["t_rxd_e4_c1p3_kj_ns"]["spice"] == ".meas tran t_rxd_e4_c1p3_kj_ns WHEN v(rxd_e4_c1p3)=v(half) RISE=1 FROM=190n TO=290n"
    assert m["t_rxdm_e4_c1p3_jk_ns"]["spice"].endswith("WHEN v(rxdm_e4_c1p3)=v(half) RISE=1 FROM=90n TO=180n")
    assert "CROSS=1 FROM=90n TO=180n" in m["t_rxd_first_e4_c1p3_jk_ns"]["spice"]
    assert "CROSS=LAST FROM=90n TO=180n" in m["t_rxd_last_e4_c1p3_jk_ns"]["spice"]
    assert m["t_pad_e20_c2p0_jk_ns"]["spice"] == ".meas tran t_pad_e20_c2p0_jk_ns WHEN v(dp_e20_c2p0)=v(dm_e20_c2p0) CROSS=1 FROM=90n TO=180n"
    assert m["v_pad_e20_c2p0_kj_v"]["spice"] == ".meas tran v_pad_e20_c2p0_kj_v FIND v(dp_e20_c2p0) WHEN v(dp_e20_c2p0)=v(dm_e20_c2p0) CROSS=1 FROM=190n TO=290n"
    assert all(m[n]["scale"] == 1e9 for n in m if n.endswith("_ns")) and "scale" not in m["v_pad_e4_c1p3_jk_v"]


def test_deck_drives_all_three_receivers_from_one_pair_per_set():
    deck = (SIM / EXP / "testbench/receiver_skew_tb.spice").read_text()
    assert deck.startswith("* Derived by sim/make_receiver_skew_tb.py; do not edit by hand.")
    for e, T in (("e4", "5n"), ("e20", "25n")):
        for c, vx in CROSSOVERS.items():
            s = f"{e}_{c}"
            assert f"vx_{s} vx_{s} 0 dc {vx:g}" in deck
            assert f"edp_{s} dp_{s} 0 vol='v(vdd)*v(j_{e})'" in deck
            assert f"xd_{s} vdd 0 dp_{s} dm_{s} rxd_{s} differential_receiver" in deck
            assert f"xp_{s} vdd 0 dp_{s} rxdp_{s} se_receiver_dp" in deck
            assert f"xm_{s} vdd 0 dm_{s} rxdm_{s} se_receiver_dm" in deck
            for o in ("rxd", "rxdp", "rxdm"):
                assert f"c{o}_{s} {o}_{s} 0 50f" in deck
            skew = f"{T}*(1-2*v(vx_{s})/v(vdd))"
            assert f"(time-100n-{skew})/{T}" in deck and f"(time-200n+{skew})/{T}" in deck
        assert f"bj_{e} j_{e} 0 v='max(1-min(max((time-100n)/{T},0),1), min(max((time-200n)/{T},0),1))'" in deck
    assert "ehalf half 0 vol='v(vdd)/2'" in deck and "vsup vdd 0 dc 3.3" in deck
    for cell in ("differential_receiver", "se_receiver_dp", "se_receiver_dm"):
        net = (REPO / f"design/netlist/{cell}.spice").read_text()
        assert f".subckt {cell} " in net and "sky130_fd_pr__" in net and "gf180" not in net.lower()


def test_record_discloses_method_and_the_row_6_17_window():
    m = render_manifest(EXP, MATRIX, "PASS", corner_values())
    rec = render(m, TB)
    assert "Monte Carlo was NOT run" in rec and "harness smoke deck" not in rec
    assert "row 6-17" in rec and "spec row 6-17" in rec
    assert "Row 6-17 window (DR-0018" in rec and "+/-20.833 ns" in rec
    assert "reported, not graded" in rec and "gives no limit for the two overlap intervals" in rec
    assert "no receiver-delay or skew limit is ratified" not in rec and "none is ratified" not in rec
    assert "does not name" in rec and "20261221-193725-dbac1c8" in rec
    assert "50 fF" in rec and "VDD/2" in rec and "1.3, 1.65, 2.0" in rec
    assert "xschem exports of design/differential_receiver.sch" in rec
    assert rec.count("\n| `") >= 180  # the ranges table lists every measurement
    row = next(l for l in rec.splitlines() if l.startswith("| `off_dp_e20_c2p0_jk_ns`"))
    assert row == "| `off_dp_e20_c2p0_jk_ns` | 45 | 2.2 (`ff_-40c_3.00v`) | 2.2 (`tt_27c_3.60v`) |"
    assert "graded for row 6-17's window alone" in rec
    # the limits section names the row for every offset and no other measurement
    mapping = spec_limits.measurement_limits(EXP, TB)
    summary = {n: {"envelope": {"pass": 45, "fail": 0}, "harness": {"pass": 45, "fail": 0}, "disagree": 0}
               for n in mapping}
    with_limits = render(m, TB, spec_limits={"mapping": mapping, "summary": summary})
    assert "## Spec limits (envelope) and harness cross-check" in with_limits
    cross = with_limits.split("## Spec limits (envelope) and harness cross-check")[1].split("\nScope:")[0]
    rows = [l for l in cross.splitlines() if l.startswith("| `")]
    assert len(rows) == 24 and all("| 6-17 | >= -20.833 and <= 20.833 ns | 45/0 | 45/0 | 0 |" in l for l in rows)
    assert not any(l.startswith(("| `t_", "| `both_", "| `v_pad_")) for l in rows)
    assert "inside the engineering criteria in the Method section" in with_limits
    assert "ratified row 6-17 window (DR-0018" in with_limits


def test_generated_testbench_inputs_are_fresh():
    script = SIM / "make_receiver_skew_tb.py"
    assert subprocess.run([sys.executable, str(script), "--check"]).returncode == 0


# ---- recompute.py: the waveform arithmetic ----

def test_crossings_interpolate_and_filter():
    rc = load_recompute()
    t = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    y = [1.0, 1.0, -1.0, -1.0, 1.0, 1.0]
    assert rc.crossings(t, y, 0.0, 5.0) == [(1.5, "fall"), (3.5, "rise")]
    assert rc.crossings(t, iter(y), 0.0, 5.0) == [(1.5, "fall"), (3.5, "rise")]   # one pass over y is enough
    assert rc.crossings(t, y, 1.5, 3.5) == [(1.5, "fall"), (3.5, "rise")]     # the window is inclusive
    assert rc.crossings(t, y, 2.0, 3.0) == [] and rc.crossings(t, y, 1.6, 5.0) == [(3.5, "rise")]
    assert rc.crossings([0.0, 1.0, 2.0], [0.0, 0.0, 1.0], 0.0, 2.0) == [(1.0, "rise")]   # flat zero, then up: leaves zero at t = 1
    assert math.isclose(rc.interp(t, y, 1.75), -0.5) and math.isnan(rc.interp(t, y, 9.0))


def _pwl(points_ns):
    """A piecewise-linear waveform from (ns, V) points, evaluated at times in seconds."""
    xs = [x * 1e-9 for x, _ in points_ns]
    ys = [y for _, y in points_ns]

    def f(tt):
        for i in range(len(xs) - 1):
            if xs[i] <= tt <= xs[i + 1]:
                return ys[i] if xs[i + 1] == xs[i] else ys[i] + (ys[i + 1] - ys[i]) * (tt - xs[i]) / (xs[i + 1] - xs[i])
        return ys[-1]
    return f


GRID_NS = (0, 90, 98.94, 100, 100.5, 101, 101.06, 101.5, 102, 102.5, 103, 103.5, 104, 104.5, 105, 105.5, 106,
           106.06, 106.5, 107, 107.5, 108, 108.5, 109, 109.5, 110, 110.5, 111, 111.5, 180, 190, 198, 198.94,
           199.5, 200, 200.5, 201, 201.5, 202, 202.5, 203, 203.5, 203.94, 204.5, 205, 205.5, 206, 206.5, 207,
           207.5, 208, 208.5, 209, 209.5, 210, 210.5, 211, 211.5, 290, 300)
VDD = 3.3
# J -> K of set e4_c1p3: D+ falls 100 -> 105 ns, D- rises 101.06 -> 106.06 ns (they cross at 1.3 V,
# 103.03 ns); K -> J mirrors it (cross at 201.97 ns). Each output is a ramp whose VDD/2 crossing
# falls between grid points, so every expected time below exercises the interpolation.
WAVEFORMS = {
    "dp": [(0, VDD), (100, VDD), (105, 0), (200, 0), (205, VDD), (300, VDD)],
    "dm": [(0, 0), (101.06, 0), (106.06, VDD), (198.94, VDD), (203.94, 0), (300, 0)],
    "rxd": [(0, VDD), (103.9, VDD), (107.9, 0), (206.1, 0), (209.1, VDD), (300, VDD)],
    "rxdp": [(0, VDD), (106.1, VDD), (110.1, 0), (205.1, 0), (208.1, VDD), (300, VDD)],
    "rxdm": [(0, 0), (103.3, 0), (106.3, VDD), (207.1, VDD), (211.1, 0), (300, 0)],
}


def columns(rxd=None):
    t = [x * 1e-9 for x in GRID_NS]
    v = {f"{k}_e4_c1p3": [_pwl(rxd if k == "rxd" and rxd else pts)(x) for x in t] for k, pts in WAVEFORMS.items()}
    v["half"] = [VDD / 2] * len(t)
    return t, v


def test_derive_recovers_known_crossings_from_a_piecewise_linear_waveform():
    rc = load_recompute()
    t, v = columns()
    tag = "e4_c1p3_jk"
    w = rc.derive(t, v, "e4_c1p3", {"jk": (90e-9, 180e-9)})["jk"]
    assert math.isclose(w[f"t_pad_{tag}_ns"], 103.03, abs_tol=1e-9)
    assert math.isclose(w[f"v_pad_{tag}_v"], 1.3002, abs_tol=1e-9)   # 3.3 V x (1 - 3.03 / 5)
    for o, expect in (("rxd", 105.9), ("rxdp", 108.1), ("rxdm", 104.8)):
        assert math.isclose(w[f"t_{o}_{tag}_ns"], expect, abs_tol=1e-9), o
        assert w[f"t_{o}_first_{tag}_ns"] == w[f"t_{o}_last_{tag}_ns"] == w[f"t_{o}_{tag}_ns"]
        assert w[f"n_{o}_{tag}"] == 1
    assert math.isclose(w[f"off_dp_{tag}_ns"], 2.2, abs_tol=1e-9) and math.isclose(w[f"off_dm_{tag}_ns"], -1.1, abs_tol=1e-9)
    assert w[f"both_low_{tag}_ns"] == 0 and math.isclose(w[f"both_high_{tag}_ns"], 3.3, abs_tol=1e-9)
    assert w[f"both_low_{tag}_ns"] - w[f"both_high_{tag}_ns"] == pytest.approx(w[f"off_dm_{tag}_ns"] - w[f"off_dp_{tag}_ns"])
    tag = "e4_c1p3_kj"
    w = rc.derive(t, v, "e4_c1p3", {"kj": (190e-9, 290e-9)})["kj"]
    assert math.isclose(w[f"t_pad_{tag}_ns"], 201.97, abs_tol=1e-9)
    assert math.isclose(w[f"v_pad_{tag}_v"], 1.3002, abs_tol=1e-9)
    for o, expect in (("rxd", 207.6), ("rxdp", 206.6), ("rxdm", 209.1)):
        assert math.isclose(w[f"t_{o}_{tag}_ns"], expect, abs_tol=1e-9), o
    assert w[f"both_low_{tag}_ns"] == 0 and math.isclose(w[f"both_high_{tag}_ns"], 2.5, abs_tol=1e-9)


def test_derive_flags_a_missing_or_a_repeated_crossing():
    rc = load_recompute()
    t, v = columns(rxd=[(0, VDD), (300, VDD)])                      # RXD never reaches VDD/2
    w = rc.derive(t, v, "e4_c1p3", {"jk": (90e-9, 180e-9)})["jk"]
    assert w["t_rxd_e4_c1p3_jk_ns"] is None and w["n_rxd_e4_c1p3_jk"] == 0
    assert "off_dp_e4_c1p3_jk_ns" not in w and "both_low_e4_c1p3_jk_ns" not in w
    t, v = columns(rxd=[(0, VDD), (103.5, VDD), (105.3, 0), (105.7, 0), (106.9, VDD), (107.1, VDD), (108.3, 0),
                        (206.1, 0), (209.1, VDD), (300, VDD)])   # falls, bounces high, falls again
    w = rc.derive(t, v, "e4_c1p3", {"jk": (90e-9, 180e-9)})["jk"]
    assert w["n_rxd_e4_c1p3_jk"] == 3
    assert math.isclose(w["t_rxd_e4_c1p3_jk_ns"], 104.4, abs_tol=1e-9)
    assert math.isclose(w["t_rxd_last_e4_c1p3_jk_ns"], 107.7, abs_tol=1e-9)
    assert w["t_rxd_last_e4_c1p3_jk_ns"] > w["t_rxd_e4_c1p3_jk_ns"]      # what the bench's same_as flag sees
    t, v = columns(rxd=[(0, 0), (103.9, 0), (107.9, VDD), (300, VDD)])  # wrong initial state: rises, never falls
    w = rc.derive(t, v, "e4_c1p3", {"jk": (90e-9, 180e-9)})["jk"]
    assert w["t_rxd_e4_c1p3_jk_ns"] is None and w["t_rxd_first_e4_c1p3_jk_ns"] is not None
    t, v = columns(rxd=[(0, 0), (103.5, 0), (105.3, VDD), (105.7, VDD), (106.9, 0), (300, 0)])  # rises, then falls
    w = rc.derive(t, v, "e4_c1p3", {"jk": (90e-9, 180e-9)})["jk"]
    assert w["n_rxd_e4_c1p3_jk"] == 2
    assert math.isclose(w["t_rxd_first_e4_c1p3_jk_ns"], 104.4, abs_tol=1e-9)   # first overall: the rise
    assert math.isclose(w["t_rxd_e4_c1p3_jk_ns"], 106.3, abs_tol=1e-9)         # first fall
    assert w["t_rxd_last_e4_c1p3_jk_ns"] == w["t_rxd_e4_c1p3_jk_ns"]


def test_derive_shares_one_scan_per_signal_across_both_windows(monkeypatch):
    rc = load_recompute()
    t, v = columns()
    wins = {"jk": (90e-9, 180e-9), "kj": (190e-9, 290e-9)}
    separate = {d: rc.derive(t, v, "e4_c1p3", {d: w})[d] for d, w in wins.items()}
    spans = []
    scan = rc.crossings

    def counted(times, y, lo, hi):
        spans.append((lo, hi))
        return scan(times, y, lo, hi)

    monkeypatch.setattr(rc, "crossings", counted)
    both = rc.derive(t, v, "e4_c1p3", wins)
    assert spans == [(90e-9, 290e-9)] * 4
    assert list(both) == ["jk", "kj"]
    for d in wins:
        assert list(both[d].items()) == list(separate[d].items())


def test_parse_wrdata_and_meas():
    rc = load_recompute()
    p = SIM / ".work" / "test-receiver-skew-wrdata.dat"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("0 1.5 0 3.3\n1e-9 1.6 1e-9 3.3\n\n2e-9 1.7 2e-9 3.2\n")
    t, cols = rc.parse_wrdata(p, ["half", "vdd"])
    assert t == [0.0, 1e-9, 2e-9] and cols == {"half": [1.5, 1.6, 1.7], "vdd": [3.3, 3.3, 3.2]}
    p.write_text("0 1.5 0 3.3 0 1\n")
    with pytest.raises(ValueError, match="expected 4"):
        rc.parse_wrdata(p, ["half", "vdd"])
    p.write_text("0 1.5 1e-9 3.3\n")
    with pytest.raises(ValueError, match="scale columns differ"):
        rc.parse_wrdata(p, ["half", "vdd"])
    p.unlink()
    log = "t_pad_x_ns =   1.03030e-07\nv_pad_x_v  =   1.30000e+00\nt_rxd_x_ns=   1.06858e-07\nbad_x = failed\n"
    assert rc.parse_meas(log) == {"t_pad_x_ns": 1.0303e-07, "v_pad_x_v": 1.3, "t_rxd_x_ns": 1.06858e-07, "bad_x": None}


def test_build_deck_and_windows():
    rc = load_recompute()
    deck = rc.build_deck("* body\nvsup vdd 0 dc 3.3\n", "/p/lib.spice", "ss", -40, 3.6, [".meas tran a WHEN v(x)=1"],
                         "10p 300n", "/w/wave.dat", ["half", "dp_s"])
    lines = deck.splitlines()
    assert lines[:4] == ["* receiver-edge-skew recompute -- local single-corner probe, never recorded",
                        ".lib /p/lib.spice ss", "* body", "vsup vdd 0 dc 3.3"]
    assert lines[4:6] == [".temp -40", ".meas tran a WHEN v(x)=1"]
    assert lines[6:] == [".control", "alter vsup=3.6", "tran 10p 300n", "wrdata /w/wave.dat v(half) v(dp_s)", "quit", ".endc", ".end"]
    assert deck.endswith(".end\n")
    sets = rc.sets_of(TB)
    assert sets == ["e4_c1p3", "e4_c1p65", "e4_c2p0", "e20_c1p3", "e20_c1p65", "e20_c2p0"]
    assert {d: tuple(round(x, 12) for x in w) for d, w in rc.windows(TB, sets[0]).items()} == {
        "jk": (90e-9, 180e-9), "kj": (190e-9, 290e-9)}


def test_probe_discovers_sets_and_windows_from_remaining_pad_cards():
    rc = load_recompute()
    tb = {"measure": {name: card for name, card in TB["measure"].items()
                      if name.startswith("t_pad_") and not name.startswith("t_pad_e4_c1p3_")}}
    sets = rc.sets_of(tb)
    assert sets == ["e4_c1p65", "e4_c2p0", "e20_c1p3", "e20_c1p65", "e20_c2p0"]
    windows = rc.windows(tb, sets[0])
    assert windows["jk"] == pytest.approx((90e-9, 180e-9))
    assert windows["kj"] == pytest.approx((190e-9, 290e-9))


def test_probe_uses_jk_card_order_when_kj_cards_are_reordered():
    measure = dict.fromkeys(("t_pad_b_kj_ns", "t_pad_a_jk_ns", "t_pad_b_jk_ns", "t_pad_a_kj_ns"))
    assert load_recompute().sets_of({"measure": measure}) == ["a", "b"]


@pytest.mark.parametrize("direction", ["jk", "kj"])
def test_probe_rejects_incomplete_pad_pair(direction, tmp_path, monkeypatch, capsys):
    rc = load_recompute()
    missing = f"t_pad_e4_c1p65_{direction}_ns"
    measure = TB["measure"].copy()
    del measure[missing]
    bench = tmp_path / EXP / "testbench"
    bench.mkdir(parents=True)
    (bench / "tb.json").write_text(json.dumps({**TB, "measure": measure}))
    monkeypatch.setattr(rc, "SIM", tmp_path)

    assert rc.main(["--corner", "tt", "--temp", "27", "--supply", str(VDD)]) == 2
    assert missing in capsys.readouterr().err


def test_probe_requires_at_least_one_pad_pair():
    rc = load_recompute()
    with pytest.raises(ValueError, match="no pad-crossover"):
        rc.sets_of({"measure": {}})


@pytest.mark.parametrize("meas_disagrees, report_mode, disagreements", [
    (False, None, 0),
    (True, None, 1),
    (False, "matching", 0),
    (False, "mismatch", 1),
    (True, "mismatch", 2),
    (False, "empty", 30),
])
def test_recompute_main(monkeypatch, tmp_path, capsys, meas_disagrees, report_mode, disagreements):
    rc = load_recompute()
    stimulus = "e4_c1p3"
    point = ("tt", 27, VDD)
    times, waveform = columns()
    names = ["half", *(f"{node}_{stimulus}" for node in ("dp", "dm", "rxd", "rxdp", "rxdm"))]
    reference = {}
    for derived in rc.derive(times, waveform, stimulus, rc.windows(TB, stimulus)).values():
        reference.update({
            name: derived[name] / TB["measure"][name].get("scale", 1.0)
            for name in derived if name in TB["measure"]
        })
    measurement = f"v_pad_{stimulus}_jk_v"
    measured = reference.copy()
    if meas_disagrees:
        measured[measurement] += 0.1

    def simulate(argv, **_kwargs):
        wave_path = Path(argv[-1]).with_name("wave.dat")
        with wave_path.open("w") as wave_file:
            for index, time in enumerate(times):
                row = " ".join(f"{time:.16e} {waveform[name][index]:.16e}" for name in names)
                wave_file.write(row + "\n")
        log = "".join(f"{name} = {value:.16e}\n" for name, value in measured.items())
        return subprocess.CompletedProcess(argv, 0, stdout=log, stderr="")

    monkeypatch.setattr(rc, "sets_of", lambda _tb: [stimulus])
    monkeypatch.setattr(rc.runner, "check_env", lambda matrix: dict(matrix.pdk))
    monkeypatch.setattr(rc, "subprocess", SimpleNamespace(run=simulate))
    argv = ["--corner", "tt", "--temp", "27", "--supply", str(VDD), "--work", str(tmp_path)]
    if report_mode is not None:
        recorded = reference.copy()
        if report_mode == "mismatch":
            recorded[measurement] += 0.1
        elif report_mode == "empty":
            recorded.clear()
        report_file = tmp_path / "report.json"
        report_file.write_text(json.dumps({"corners": [corner_envelope(point, recorded)]}))
        argv.extend(["--report", str(report_file)])

    assert rc.main(argv) == int(disagreements > 0)
    assert capsys.readouterr().out.rstrip().endswith(f"disagreements: {disagreements}")
