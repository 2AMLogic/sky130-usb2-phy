"""Toolchain-free tests for the D+ pull-up tolerance experiment (#113).

No klt, ngspice or PDK: reports are synthetic. They prove the existential best-trim
selection (formula, inclusive 1425/1575 boundaries, deterministic ties, "one passing
code among failing codes"), the failure paths (no passing code, zero current,
non-finite or missing code data, failed/missing/duplicate corners), that the ratified
window and load are not relaxed in tb.json, and that the design netlist/schematic and the
deck are consistent. They say nothing about the circuit; that is the recorded 45-corner run.
"""

import json
import re
import shutil
from pathlib import Path

import pytest

from conftest import (RL, copy_committed_record, full_environment, full_provenance, meas, pullup_ladder,
                      render, render_manifest, synthetic_report, v_of)
from harness import evidence_lint as lint, matrix as mx, results as rs, runner, trim

SIM = Path(__file__).resolve().parents[1]
REPO = SIM.parent
EXP = SIM / "dplus-pullup-tolerance"
MATRIX = mx.load()
TB = json.loads((EXP / "testbench/tb.json").read_text())
CFG = TB["trim"]


def disabled_values():
    return {"voff_d1_v": 2e-6, "voff_d0_v": 2e-6, "ioff_d1_na": 0.13, "ioff_d0_na": 0.13,
            "ioff_dz_na": 0.13, "ioff_dh_na": -0.001, "isup_d1_na": 0.16, "isup_d0_na": 0.18,
            "isup_dz_na": 0.16, "isup_dh_na": 0.02}


def good_values(vpu, rs_=None, tc=1.0):
    rs_ = rs_ or pullup_ladder(1900.0)
    vals = {f"vdp_c{k:02d}_v": v_of(r, vpu) for k, r in enumerate(rs_)}
    vals.update(disabled_values())
    # the request's two derived `expr` measurements (the row 6-14 bounds the
    # envelope grades): the resistances at the extreme codes, as ngspice
    # would return them from the same raw node voltages
    vals["r_c00_ohm"] = rs_[0]
    vals["r_c15_ohm"] = rs_[-1]
    return vals


def report(tamper=None, per_corner=None, environment=None, provenance=None):
    def values_for(p, t, v):
        # shift the ladder with temperature so the harness-integrity spread check is met
        scale = 1.0 + (t - 27.0) * 0.0009
        vals = good_values(v, [r * scale for r in pullup_ladder(1950.0)])
        if per_corner:
            vals.update(per_corner(p, t, v) or {})
        return {n: x / float(TB["measure"][n].get("scale", 1.0)) for n, x in vals.items()}
    return synthetic_report(MATRIX, values_for, tamper=tamper, environment=environment,
                            provenance=provenance)


def evaluate(rep):
    return rs.evaluate(rep, MATRIX.points(), TB)


# ---- formula and selection (pure functions)

def test_r_eff_formula_units_and_direction():
    # V(DP) = 2.7 V from 3.0 V into 15 kohm: I_load = 0.18 mA out of the pull-up; R = 0.3/0.18 mA
    assert trim.r_eff(2.7, 3.0, RL) == pytest.approx(0.3 / (2.7 / RL))
    assert trim.r_eff(2.7, 3.0, RL) == pytest.approx(1666.6667, rel=1e-6)
    for r in (1425.0, 1500.0, 1575.0):
        assert trim.r_eff(v_of(r, 3.3), 3.3, RL) == pytest.approx(r, rel=1e-12)


@pytest.mark.parametrize("v,vpu", [(0.0, 3.3), (-0.1, 3.3), (3.3, 3.3), (3.4, 3.3), (float("nan"), 3.3),
                                   (float("inf"), 3.3), (None, 3.3), (1.0, float("nan")), (True, 3.3)])
def test_r_eff_guards_zero_current_singular_and_nonfinite(v, vpu):
    assert trim.r_eff(v, vpu, RL) is None


def analyse(rs_, vpu=3.3):
    return trim.analyse([v_of(r, vpu) for r in rs_], vpu, CFG)


def test_one_passing_code_among_failing_codes_passes():
    rs_ = [1700.0 + 10 * k for k in range(16)]  # all out of window...
    rs_[7] = 1500.0                              # ...except code 7
    d, probs = analyse(rs_)
    assert probs == [] and d["best_code"] == 7 and d["n_in_window"] == 1
    assert d["best_r_ohm"] == pytest.approx(1500.0)


@pytest.mark.parametrize("r,ok", [(1425.0, True), (1575.0, True), (1424.99, False), (1575.01, False),
                                  (1424.0, False), (1576.0, False)])
def test_window_bounds_are_inclusive_and_exact(r, ok):
    # a window edge value is formed through V(DP) so allow the last-ulp round trip: assert on the
    # recovered resistance, as the evaluator does
    rs_ = [3000.0] * 16
    rs_[3] = r
    d, probs = analyse(rs_)
    got = d["r_c03_ohm"]
    assert (probs == []) == (1425.0 <= got <= 1575.0)
    if abs(r - 1425.0) > 1e-3 and abs(r - 1575.0) > 1e-3:
        assert (probs == []) == ok


def test_exact_edges_via_the_window_predicate():
    # the evaluator's predicate is lo <= R <= hi (inclusive); exercise it on exact floats
    cfg = dict(CFG)
    for r in (1425.0, 1575.0):
        v = 3.3 * RL / (RL + r)
        d, probs = trim.analyse([v if k == 0 else 3.3 * RL / (RL + 3000.0) for k in range(16)], 3.3, cfg)
        rec = d["r_c00_ohm"]
        assert (d["n_in_window"] == 1.0) == (1425.0 <= rec <= 1575.0)


def test_no_passing_code_is_reported_with_best_code():
    d, probs = analyse([1700.0 + 10 * k for k in range(16)])
    assert d["n_in_window"] == 0 and d["best_code"] == 0
    assert len(probs) == 1 and "no trim code inside [1425, 1575] ohm (best code 0" in probs[0]


def test_ties_go_to_the_lowest_code():
    rs_ = [3000.0] * 16
    rs_[5] = 1480.0
    rs_[9] = 1480.0  # identical resistance, identical distance: the lower code wins
    d, _ = analyse(rs_)
    assert d["best_code"] == 5
    d2, _ = analyse(list(reversed(rs_)))  # tied codes are now 6 and 10
    assert d2["best_code"] == 6


def test_steps_range_and_monotonic_count():
    d, probs = analyse(pullup_ladder(1900.0, 52.0))
    assert probs == []
    assert d["step_min_ohm"] == pytest.approx(52.0) and d["step_max_ohm"] == pytest.approx(52.0)
    assert d["step_c01_ohm"] == pytest.approx(52.0) and d["step_c15_ohm"] == pytest.approx(52.0)
    assert d["range_ohm"] == pytest.approx(15 * 52.0) and d["n_nonmonotonic"] == 0
    rs_ = pullup_ladder(1900.0, 52.0)
    rs_[8] = rs_[7] + 5  # a code that does not lower the resistance
    d, _ = analyse(rs_)
    assert d["n_nonmonotonic"] == 1


def test_invalid_code_fails_without_hiding_other_codes():
    vs = [v_of(r, 3.3) for r in pullup_ladder(1900.0)]
    vs[4] = 0.0  # zero current
    d, probs = trim.analyse(vs, 3.3, CFG)
    assert any("code 4" in p for p in probs)
    assert "r_c04_ohm" not in d and "range_ohm" not in d and d["best_code"] in range(16)


# ---- grid-level evaluation

def test_good_grid_passes_and_reports_per_corner_data():
    results, problems = evaluate(report())
    assert problems == [] and len(results) == 45
    r = results[0]["measurements"]
    assert {"best_code", "best_r_ohm", "step_min_ohm", "step_max_ohm", "range_ohm", "r_c00_ohm", "r_c15_ohm"} <= set(r)
    assert all(f"vdp_c{k:02d}_v" in r for k in range(16))  # raw measurements preserved


def _eval_with_trim(**over):
    import copy
    tb = copy.deepcopy(TB)
    tb["trim"].update(over)
    return rs.evaluate(report(), MATRIX.points(), tb)


@pytest.mark.parametrize("over,needle", [
    ({"measure_prefix": "vdp_x"}, "vdp_x00_v"),
    ({"codes": 17}, "vdp_c16_v"),
    ({"codes": 20}, "vdp_c19_v"),
])
def test_misconfigured_trim_fails_closed_with_one_problem(over, needle):
    results, problems = _eval_with_trim(**over)
    assert problems, "malformed trim config must never yield an empty problem list"
    assert len(problems) == 1 and needle in problems[0]
    assert all("best_code" not in r["measurements"] for r in results)
    assert all(r["status"] == "failed" for r in results)


def test_valid_trim_still_derives_best_code_and_declared_missing_still_reported():
    results, problems = _eval_with_trim()
    assert problems == [] and "best_code" in results[0]["measurements"]
    rep = report()
    c = rep["corners"][0]
    c["measurements"] = [m for m in c["measurements"] if m["name"] != "vdp_c03_v"]
    _, probs = evaluate(rep)
    assert any("missing or non-finite measurement(s)" in x and "vdp_c03_v" in x for x in probs)


def test_best_code_may_differ_per_corner():
    results, problems = evaluate(report())
    assert problems == []
    assert len({round(x["measurements"]["best_code"]) for x in results}) > 1


def test_codes_failing_the_window_do_not_fail_a_corner_that_has_one_passing_code():
    # the window is existential: a monotone ladder with exactly one code inside
    # [1425, 1575] passes every check, reachability bounds included
    def one_code(p, t, v):
        rs_ = [4000.0] * 11 + [1574.999] + [1300.0 - 50.0 * k for k in range(4)]
        return {f"vdp_c{k:02d}_v": v_of(r, v) for k, r in enumerate(rs_)} | {
            "r_c00_ohm": rs_[0], "r_c15_ohm": rs_[-1]}
    results, problems = rs.evaluate(report(per_corner=lambda p, t, v: one_code(p, t, v) if (p, t, v) == ("fs", 27, 3.3) else None),
                                    MATRIX.points(), TB)
    assert problems == []


@pytest.mark.parametrize("name,tamper,needle", [
    ("no passing code", lambda r: [meas(r, 4, f"vdp_c{k:02d}_v").update(value=v_of(2500.0 - 3 * k, r["corners"][4]["supply_v"]["vsup"])) for k in range(16)],
     "no trim code inside"),
    ("zero current", lambda r: meas(r, 4, "vdp_c07_v").update(value=0.0), "code 7: no finite positive R_eff"),
    ("VDP at VPU", lambda r: meas(r, 4, "vdp_c07_v").update(value=r["corners"][4]["supply_v"]["vsup"]), "code 7: no finite positive R_eff"),
    ("nonfinite", lambda r: meas(r, 4, "vdp_c07_v").update(value=float("nan")), "vdp_c07_v"),
    ("missing code", lambda r: r["corners"][4]["measurements"].remove(meas(r, 4, "vdp_c15_v")), "vdp_c15_v"),
    ("missing corner", lambda r: r["corners"].pop(), "missing from report"),
    ("failed simulation", lambda r: r["corners"][2].update(status="error"), "simulation status"),
    ("duplicate corner", lambda r: r["corners"].append(json.loads(json.dumps(r["corners"][0]))), "duplicate corner"),
    ("unexpected corner", lambda r: r["corners"].append({**json.loads(json.dumps(r["corners"][0])), "temperature_c": 125.0}), "unexpected corner"),
    ("disabled pulled up", lambda r: meas(r, 6, "voff_d1_v").update(value=1.2), "voff_d1_v"),
    ("missing disabled data", lambda r: r["corners"][6]["measurements"].remove(meas(r, 6, "isup_dz_na")), "isup_dz_na"),
])
def test_bad_grid_never_passes(name, tamper, needle):
    results, probs = evaluate(report(tamper))
    assert any(needle in p for p in probs), probs
    if name not in ("duplicate corner", "unexpected corner"):  # extra entries do not change the 45 results
        assert any(x["status"] != "ok" for x in results)


def test_failure_names_corner_id_and_value():
    def tamper(r):
        for k in range(16):
            meas(r, 0, f"vdp_c{k:02d}_v").update(value=v_of(2500.0 - 3 * k, 3.0))
    _, probs = evaluate(report(tamper))
    assert any(p.startswith("tt_-40c_3.00v: no trim code inside [1425, 1575] ohm (best code 15: ") for p in probs), probs


# ---- row 6-16, analog side: the claim, and a disabled pull-up that pulls D+ up (issue #864)

ROW = "Control interface from UTMI layer"


@pytest.mark.parametrize("variant", [None, "resistor-sets"])
def test_claim_states_the_analog_side_of_the_control_interface_row_with_its_boundary(variant):
    # the enable and disable states are a stated claim of the bench, in the
    # shape the driver bench gives its own interface row: an engineering
    # criterion (0.8 V, the ratified single-ended VIL) graded by the harness
    # and never an envelope limit, and never read as covering what the bench
    # cannot see (sequencing, the 1.8 V to VPU level shift)
    vtb = rs.resolve_tb(TB, variant)
    claim = vtb["claim"]
    assert f"analog side of the section 6 row '{ROW}'" in claim
    assert "enabled (PU_EN = VPU) the ladder reaches that window" in claim
    assert "disabled (PU_EN = 0) D+ is released against the 15 kohm host load, at or below 0.8 V" in claim
    assert "engineering criterion, not a ratified limit of the interface row" in claim
    assert "no envelope limit, as the driver's enable truth-table bounds are" in claim
    assert "Disabled-state leakage as engineering data" in claim
    method = vtb["record"]["method"]
    interface_method, = [m for m in method if m.startswith("Row 6-16, analog side")]
    footer = vtb["record"]["footer"]
    for statement in (claim, interface_method, footer):
        assert "sequencing belongs to the digital row 'pullup-control-interface'" in statement
        assert "Integration owns the 1.8 V to VPU level shift" in statement
    disabled = [m for m in method if m.startswith("Disabled state (PU_EN = 0)")]
    assert len(disabled) == 1
    assert "the disable half of the analog side of row 6-16" in disabled[0]
    assert "engineering criterion" in disabled[0] and "carries no envelope limit" in disabled[0]
    assert "No leakage limit is ratified" in disabled[0] and "sanity criterion" not in disabled[0]
    assert "analog side of the ratified pull-up control-interface row" in footer
    # the claim rests on the checks that were already there: nothing was measured,
    # bounded or limited anew for the row
    assert vtb["checks"]["voff_d1_v"] == {"max": 0.8} and vtb["checks"]["voff_d0_v"] == {"max": 0.8}


def _sandbox(monkeypatch, root):
    """A scratch sim tree holding only this experiment, for the mocked runner."""
    sim = root / "sim"
    (sim / "dplus-pullup-tolerance").mkdir(parents=True)
    shutil.copytree(EXP / "testbench", sim / "dplus-pullup-tolerance/testbench")
    shutil.copy(SIM / "corners.json", sim / "corners.json")
    (root / "design/netlist").mkdir(parents=True)
    shutil.copy(REPO / "design/netlist/dplus_pullup.spice", root / "design/netlist/dplus_pullup.spice")
    monkeypatch.setattr(mx, "SIM_DIR", sim)
    monkeypatch.setattr(mx, "CORNERS_JSON", sim / "corners.json")
    monkeypatch.setattr(runner, "WORK_DIR", root / "work")
    monkeypatch.setattr(runner, "check_env", lambda m: {
        "open_pdks_commit": m.pdk["open_pdks_commit"], "lib_sha256": m.pdk["lib_sha256"]})
    monkeypatch.setattr(runner, "tool_version", lambda cmd: "klt test")
    monkeypatch.setattr(runner, "_git", lambda *a: "abcdef0" if "--short=7" in a
                        else ("abcdef0" * 5 + "abcde" if "rev-parse" in a else ""))
    return sim


def _stub_klt(monkeypatch, root, rep):
    def fake(workdir, backend, pdk_root=None):
        assert backend == "batch"
        for c in rep["corners"]:
            log = root / f"{c['process']}{c['temperature_c']}{c['supply_v']['vsup']}.log"
            log.write_text("ngspice log\n")
            c["artifacts"] = {"log": str(log)}
        request = json.loads((workdir / "request.json").read_bytes())
        body = (workdir / request["netlist"]).read_bytes()
        rep["environment"]["netlist_sha256"] = runner.sha256_bytes(body)
        return rep, "", 0
    monkeypatch.setattr(runner, "invoke_klt", fake)


def _minted(sim, root):
    """The one record the mocked runner wrote: its path, its text and the evidence.json it staged."""
    rec = next((sim / "dplus-pullup-tolerance/records").glob("*.md"))
    staged = root / "work/.stage/dplus-pullup-tolerance" / rec.stem
    return rec, rec.read_text(), json.loads((staged / "evidence.json").read_text())


@pytest.mark.parametrize("name", ["voff_d1_v", "voff_d0_v"])
def test_a_disabled_pull_up_that_pulls_dplus_up_mints_a_fail_record(monkeypatch, tmp_path, name):
    # the negative control for the analog side of row 6-16: one corner whose
    # disabled pull-up leaves D+ above 0.8 V fails the corner and the record,
    # whatever the enabled ladder measured there
    sim = _sandbox(monkeypatch, tmp_path)
    rep = report(tamper=lambda r: meas(r, 30, name).update(value=0.9),
                 environment=full_environment(MATRIX), provenance=full_provenance(MATRIX))
    _stub_klt(monkeypatch, tmp_path, rep)
    assert runner.run("dplus-pullup-tolerance", "batch", True, {}) == 1
    rec, text, evidence = _minted(sim, tmp_path)
    c = rep["corners"][30]
    cid = mx.corner_id(c["process"], c["temperature_c"], c["supply_v"]["vsup"])
    assert "- **Status**: FAIL" in text and evidence["status"] == "FAIL"
    assert f"- {cid}: {name}=0.9 above max 0.8" in text, text
    assert [r["corner_id"] for r in evidence["results"] if r["status"] != "ok"] == [cid]
    assert len(evidence["results"]) == 45  # the other 44 corners are untouched
    assert lint.lint_all(sim) == []  # a FAIL record is kept as valid evidence


def test_an_untouched_grid_mints_a_pass_record_claiming_the_analog_side_of_row_6_16(monkeypatch, tmp_path):
    sim = _sandbox(monkeypatch, tmp_path)
    rep = report(environment=full_environment(MATRIX), provenance=full_provenance(MATRIX))
    _stub_klt(monkeypatch, tmp_path, rep)
    assert runner.run("dplus-pullup-tolerance", "batch", True, {}) == 0
    rec, text, evidence = _minted(sim, tmp_path)
    assert "- **Status**: PASS" in text and evidence["status"] == "PASS"
    assert f"- **Claim**: {TB['claim']}" in text
    assert "- none" in text  # the Failures section
    assert lint.lint_all(sim) == []


# ---- tb.json and design consistency (the ratified window and load are not relaxed)

def test_ratified_row_and_load_are_unrelaxed():
    assert (CFG["lo_ohm"], CFG["hi_ohm"], CFG["target_ohm"], CFG["load_ohm"], CFG["codes"]) == (1425, 1575, 1500, 15000, 16)
    # the window itself stays existential (tb.json "trim", never a per-code
    # check); the only numeric r_c* bounds are the row's two one-sided
    # reachability endpoints on the extreme codes, and the harness-integrity
    # spread rides the ladder's trim span
    assert TB["checks"]["r_c00_ohm"] == {"min": 1425.0}
    assert TB["checks"]["r_c15_ohm"] == {"max": 1575.0}
    assert TB["checks"]["range_ohm"] == {"min_spread_pct": 5.0}
    assert not any(k.startswith(("r_c", "best_")) and k not in ("r_c00_ohm", "r_c15_ohm")
                   and ("min" in v or "max" in v) for k, v in TB["checks"].items())
    deck = (EXP / "testbench/dplus_pullup_tb.spice").read_text()
    assert len(re.findall(r"^rld\d\d dp\d\d 0 15k$", deck, re.M)) == 16
    assert re.search(r"^vsup vdd 0 dc 3\.3$", deck, re.M)
    for k in range(16):
        bits = [("vdd" if (k >> i) & 1 else "0") for i in range(4)]
        assert f"xpu{k:02d} dp{k:02d} vdd 0 vdd {' '.join(bits)} dplus_pullup" in deck
    assert TB["analysis"]["kind"] == "dc"


def test_every_measure_name_is_declared_and_prefix_matches():
    names = set(TB["measure"])
    assert all(f"vdp_c{k:02d}_v" in names for k in range(16))
    assert {"voff_d1_v", "voff_d0_v", "ioff_dz_na", "ioff_dh_na", "isup_dz_na"} <= names
    for n, m in TB["measure"].items():
        # exactly one measurement form: a verbatim .meas card or a derived
        # ngspice expression klt evaluates after the analysis
        assert ("spice" in m) != ("expr" in m), f"{n} must declare exactly one form"
        if "spice" in m:
            assert f".meas dc {n} " in m["spice"]
    assert TB["measure"]["r_c00_ohm"]["expr"] == "vecmin(15000*(v(vdd)-v(dp00))/v(dp00))"
    assert TB["measure"]["r_c15_ohm"]["expr"] == "vecmin(15000*(v(vdd)-v(dp15))/v(dp15))"


def test_straddling_ladder_with_no_code_inside_fails_via_the_existential():
    # the two reachability bounds alone say the ladder SPANS the window: codes
    # 0..14 above its ceiling, code 15 below its floor, nothing inside. Both
    # envelope-graded checks pass; the corner still fails through the harness
    # trim analysis ("no trim code inside"), which is what distinguishes an
    # actual in-window code from two codes on opposite sides of the window
    ladder = [1580.0 + 200.0 * (14 - k) for k in range(15)] + [1420.0]
    assert all(r > 1575.0 for r in ladder[:15]) and ladder[15] < 1425.0
    assert ladder[0] >= 1425.0 and ladder[15] <= 1575.0  # spanning: both bounds pass
    def straddle(p, t, v):
        return {f"vdp_c{k:02d}_v": v_of(r, v) for k, r in enumerate(ladder)} | {
            "r_c00_ohm": ladder[0], "r_c15_ohm": ladder[-1]}
    results, probs = rs.evaluate(report(per_corner=straddle), MATRIX.points(), TB)
    assert any("no trim code inside" in p for p in probs), probs
    assert not any("r_c00_ohm" in p or "r_c15_ohm" in p for p in probs), probs
    assert all(r["status"] == "failed" for r in results)


def test_design_netlist_uses_only_sky130_devices_and_documented_pins():
    net = (REPO / "design/netlist/dplus_pullup.spice").read_text()
    sch = (REPO / "design/dplus_pullup.sch").read_text()
    assert ".subckt dplus_pullup DP VPU VSS PU_EN TRIM0 TRIM1 TRIM2 TRIM3" in net
    models = set(re.findall(r"\s(sky130_fd_pr__\w+)\s+(?:L|W)=", net))
    assert models == {"sky130_fd_pr__pfet_g5v0d10v5", "sky130_fd_pr__nfet_g5v0d10v5", "sky130_fd_pr__res_generic_po"}
    assert not re.search(r"gf180|ppolyf|03v3|\bnf=([2-9]|\d\d)", net.lower())
    devs = [x for x in re.findall(r"^C \{(\S+)\.sym\}", sch, re.M) if not x.startswith("devices/")]
    assert devs and all(x.startswith("sky130_fd_pr/") for x in devs), devs
    # TRIM<i>=1 turns segment i's bypass switch on (active-low gate from the inverter) and
    # PU_EN=1 turns the enable switch on
    for i in range(4):
        assert re.search(rf"^XMP_B{i} N{i + 1}\w* TRIM{i}B N", net, re.M) or f"TRIM{i}B" in net
        assert f"XMP_T{i} TRIM{i}B TRIM{i} VPU VPU" in net and f"XMN_T{i} TRIM{i}B TRIM{i} VSS VSS" in net
    assert "XMP_ENSW N0 PU_ENB VPU VPU" in net and "XMP_EN PU_ENB PU_EN VPU VPU" in net
    # the all-zero code leaves every segment in the path: maximum resistance, fail-safe default
    assert "XRBASE N1 N0" in net and "XR3 DP N4" in net


def test_record_discloses_selection_limits_and_resistor_corner_mapping():
    m = render_manifest("dplus-pullup-tolerance", MATRIX, "PASS",
                        {"best_code": 8.0, "best_r_ohm": 1480.0, "n_in_window": 3.0})
    rec = render(m, TB)
    assert "Monte Carlo was NOT run" in rec and "res_typical__cap_typical" in rec
    assert "does not prove that a single calibration code" in rec
    assert "No leakage limit is ratified" in rec and "inclusive" in rec
    assert "## Per-corner selection" in rec and rec.count("| `") >= 45


def test_record_zero_measurement_run_keeps_detail_headings_with_note_and_no_tables():
    m = render_manifest("dplus-pullup-tolerance", MATRIX, "FAIL", {},
                        ["batch refused the job before any corner simulated"], job_id="",
                        result_status="error")
    rec = render(m, TB)
    assert "## Measurement ranges over the grid" in rec and "## Per-corner selection" in rec
    assert rec.count("No corner produced a measurement") == 2
    body = rec[rec.index("## Measurement ranges over the grid"):]  # past the Stored evidence table
    assert "|---|" not in body and body.count("| `") == 0


def test_record_ranges_over_sparse_values_with_tied_extrema():
    m = render_manifest("dplus-pullup-tolerance", MATRIX, "FAIL", {})
    # corner ids deliberately out of lexicographic order: ties break on the id, not result order
    m["results"] = [{"corner_id": c, "status": "ok", "measurements": v} for c, v in (
        ("c", {"zz": 2.0, "aa": 1.0}), ("a", {"zz": 2.0}), ("d", {}), ("b", {"zz": 2.0, "aa": 1.0}))]
    rec = render(m, TB)
    section = rec.split("## Measurement ranges over the grid\n\n")[1].split("\n\n")[0]
    assert section.splitlines()[2:] == [
        "| `aa` | 2 | 1 (`b`) | 1 (`c`) |",
        "| `zz` | 3 | 2 (`a`) | 2 (`c`) |"]
    assert "No corner produced a measurement" not in rec


# ---- committed evidence and the record lint

RECORDS = sorted((EXP / "records").glob("*.md"))
PASS_RID = next((p.stem for p in RECORDS if "- **Status**: PASS" in p.read_text()), None)


def _sealed_copy(tmp_path):
    """The committed experiment copied to a scratch sim tree: the testbench plus
    only the PASS record both callers mutate and check."""
    sim = tmp_path / "sim"
    sim.mkdir(parents=True)
    shutil.copy(SIM / "corners.json", sim / "corners.json")
    shutil.copytree(EXP / "testbench", sim / "dplus-pullup-tolerance/testbench")
    copy_committed_record(EXP, sim / "dplus-pullup-tolerance", PASS_RID)
    return sim


def _rewrite(sim, rid, mutate_report):
    """Alter report.json and re-seal every hash, leaving the record claiming PASS."""
    cdir = sim / "dplus-pullup-tolerance/corners" / rid
    rep = json.loads((cdir / "report.json").read_text())
    mutate_report(rep)
    (cdir / "report.json").write_text(json.dumps(rep, indent=2) + "\n")
    m = json.loads((cdir / "evidence.json").read_text())
    m["files"]["report.json"] = lint.sha256_file(cdir / "report.json")
    (cdir / "evidence.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    recp = sim / "dplus-pullup-tolerance/records" / f"{rid}.md"
    recp.write_text(re.sub(r"evidence\.json sha256 `[0-9a-f]{64}`",
                           f"evidence.json sha256 `{lint.sha256_file(cdir / 'evidence.json')}`", recp.read_text()))


@pytest.mark.skipif(PASS_RID is None, reason="no PASS record committed yet")
def test_committed_pass_record_rederives_and_is_complete():
    cdir = EXP / "corners" / PASS_RID
    rep = json.loads((cdir / "report.json").read_text())
    # the record's own frozen tb.json, as the lint re-derives it: a later
    # testbench revision (the issue #401 expr measurements) must not change
    # what an append-only record already claimed
    ftb = json.loads((cdir / "tb.json").read_text())
    results, problems = rs.evaluate(rep, MATRIX.points(), ftb)
    assert problems == [] and len(results) == 45
    assert all(r["measurements"]["n_in_window"] >= 1 for r in results)
    assert rs.job_id(rep) and lint.lint_experiment(EXP) == []
    # the record's per-corner selection equals the recomputation from the raw envelope
    m = json.loads((cdir / "evidence.json").read_text())
    for want, got in zip(m["results"], results):
        assert want["measurements"]["best_code"] == got["measurements"]["best_code"]


@pytest.mark.skipif(PASS_RID is None, reason="no PASS record committed yet")
def test_lint_rejects_a_falsely_marked_pass(tmp_path):
    sim = _sealed_copy(tmp_path)
    assert lint.lint_all(sim) == []

    def break_corner(rep):  # every code at one corner is pushed far outside the window
        c = rep["corners"][10]
        vpu = next(iter(c["supply_v"].values()))
        for k in range(16):
            next(m for m in c["measurements"] if m["name"] == f"vdp_c{k:02d}_v")["value"] = v_of(2500.0 - 3 * k, vpu)

    _rewrite(sim, PASS_RID, break_corner)
    probs = lint.lint_all(sim)
    assert any("no trim code inside [1425, 1575] ohm" in p for p in probs), probs


@pytest.mark.skipif(PASS_RID is None, reason="no PASS record committed yet")
@pytest.mark.parametrize("name", ["voff_d1_v", "voff_d0_v"])
def test_lint_rejects_a_pass_whose_disabled_pull_up_pulls_dplus_up(tmp_path, name):
    # the analog side of row 6-16 is graded from the record's own raw envelope:
    # with D+ just above 0.8 V at one corner the record no longer re-derives
    # as a PASS, whatever its Status line says
    sim = _sealed_copy(tmp_path)
    assert lint.lint_all(sim) == []
    _rewrite(sim, PASS_RID, lambda rep: meas(rep, 20, name).update(value=0.8001))
    probs = lint.lint_all(sim)
    assert any(name in p and "above max 0.8" in p for p in probs), probs


@pytest.mark.skipif(PASS_RID is None, reason="no PASS record committed yet")
def test_lint_rejects_a_pass_with_a_dropped_or_duplicated_corner(tmp_path):
    for mutate, needle in ((lambda r: r["corners"].pop(), "missing from report"),
                           (lambda r: r["corners"].append(json.loads(json.dumps(r["corners"][0]))), "duplicate corner")):
        sim = _sealed_copy(tmp_path / needle.split()[0])
        _rewrite(sim, PASS_RID, mutate)
        assert any(needle in p for p in lint.lint_all(sim)), needle


def _assert_stored_failure(text, record_id, repo):
    result = re.search(r"^- \*\*Result\*\*: FAIL -- (\d+)/(\d+) corners simulated .*; (\d+) problem\(s\)$",
                       text, re.M)
    assert result, text
    ok, total, problems = map(int, result.groups())
    # A grid-wide check can fail even when every corner passes.
    assert ok <= total and problems >= 1, result.group()
    section = text.split("## Failures", 1)[1].split("\n## ", 1)[0]
    bullets = [line for line in section.splitlines() if line.startswith("- ")]
    assert bullets and bullets != ["- none"], text
    assert lint.check_stored_summary(text, record_id, repo) == []


@pytest.mark.parametrize("record", [p for p in RECORDS if "- **Status**: FAIL" in p.read_text()],
                         ids=lambda p: p.stem)
def test_failed_attempts_are_kept_and_never_count_as_coverage(record):
    cdir = EXP / "corners" / record.stem
    if cdir.is_dir():
        evidence = json.loads((cdir / "evidence.json").read_text())
        assert evidence["status"] == "FAIL" and evidence["problems"]
    else:
        _assert_stored_failure(record.read_text(), record.stem, REPO)


def test_flat_resistance_across_the_grid_mints_a_stored_failure(monkeypatch, tmp_path):
    sim = _sandbox(monkeypatch, tmp_path)
    rep = report(per_corner=lambda p, t, v: good_values(v),
                 environment=full_environment(MATRIX), provenance=full_provenance(MATRIX))
    _stub_klt(monkeypatch, tmp_path, rep)
    assert runner.run("dplus-pullup-tolerance", "batch", True, {}) == 1
    record, text, evidence = _minted(sim, tmp_path)
    assert evidence["status"] == "FAIL" and "- **Status**: FAIL" in text
    assert "FAIL -- 45/45" in text
    problem, = evidence["problems"]
    assert problem.startswith("range_ohm spread 0.00% < 5.0%") and f"- {problem}" in text
    _assert_stored_failure(text, record.stem, tmp_path)
    assert lint.lint_all(sim) == []
