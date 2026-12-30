"""Toolchain-free tests for the single-ended receiver experiments (D+ and D-).

No klt, ngspice or PDK: reports are synthetic. These prove the checks reject bad
receivers (a threshold on or outside the 0.8 / 2.0 V endpoints, missing or
non-finite crossings, inverted or multi-crossing responses, weak output levels)
and that the ratified window is not relaxed. They say nothing about the circuit
itself; that is the recorded 45-corner run.
"""

import json
import re
import shutil
from pathlib import Path

import pytest

import make_se_receiver_tb as gen
from conftest import meas, render, render_manifest, synthetic_report
from harness import matrix as mx, results as rs

SIM = Path(__file__).resolve().parents[1]
REPO = SIM.parent
MATRIX = mx.load()
LINES = {"dp": ("DP", "RXDP"), "dm": ("DM", "RXDM")}


def tb_of(lbl):
    return json.loads((SIM / f"se-receiver-{lbl}-thresholds/testbench/tb.json").read_text())


def good_values(vdd):
    return {"vth_v": 1.38, "vth_last_v": 1.38, "rxd_low_max_v": 1e-9, "rxd_high_min_v": vdd,
            "rxd_at_vil_v": 1e-9, "rxd_at_vih_v": vdd, "vref_v": 0.425 * vdd, "isup_ua": 125e-6}


def report(tamper=None, matrix=MATRIX):
    return synthetic_report(matrix, lambda p, t, v: good_values(v), tamper=tamper)


def set_both(idx, value):
    def tamper(r):
        meas(r, idx, "vth_v").update(value=value)
        meas(r, idx, "vth_last_v").update(value=value)
    return tamper


@pytest.mark.parametrize("lbl", LINES)
def test_good_grid_passes(lbl):
    results, problems = rs.evaluate(report(), MATRIX.points(), tb_of(lbl))
    assert problems == [] and len(results) == 45


@pytest.mark.parametrize("lbl", LINES)
@pytest.mark.parametrize("tamper,needle", [
    # endpoints are not "strictly inside" (0.8, 2.0)
    (set_both(3, 0.8), "not strictly above 0.8"),
    (set_both(3, 2.0), "not strictly below 2.0"),
    (set_both(3, 0.75), "not strictly above 0.8"),
    (set_both(3, 2.3), "not strictly below 2.0"),
    # missing / non-finite crossing (also: an inverted receiver has no rising crossing)
    (lambda r: r["corners"][5]["measurements"].remove(meas(r, 5, "vth_v")), "vth_v"),
    (lambda r: meas(r, 5, "vth_v").update(value=float("nan")), "vth_v"),
    (lambda r: meas(r, 5, "vth_last_v").update(value=None), "vth_last_v"),
    # multi-crossing: last crossing differs from the first rising one
    (lambda r: meas(r, 6, "vth_last_v").update(value=1.6), "differs from vth_v"),
    # inverted / wrong polarity: output high with the input low, low with the input high
    (lambda r: meas(r, 7, "rxd_low_max_v").update(value=r["corners"][7]["supply_v"]["vsup"]), "rxd_low_max_v"),
    (lambda r: meas(r, 7, "rxd_high_min_v").update(value=0.0), "rxd_high_min_v"),
    # weak levels at the boundary probes
    (lambda r: meas(r, 8, "rxd_at_vih_v").update(value=0.8 * r["corners"][8]["supply_v"]["vsup"]), "rxd_at_vih_v"),
    (lambda r: meas(r, 8, "rxd_at_vil_v").update(value=0.2 * r["corners"][8]["supply_v"]["vsup"]), "rxd_at_vil_v"),
    (lambda r: r["corners"].pop(), "missing from report"),
    (lambda r: r["corners"][2].update(status="error"), "simulation status"),
])
def test_bad_receiver_never_passes(lbl, tamper, needle):
    probs = rs.evaluate(report(tamper), MATRIX.points(), tb_of(lbl))[1]
    assert any(needle in p for p in probs), probs


def test_values_just_inside_the_window_pass():
    tb = tb_of("dp")
    for v in (0.8005, 1.9995):
        assert rs.evaluate(report(set_both(3, v)), MATRIX.points(), tb)[1] == []


def test_failure_names_corner_and_value():
    probs = rs.evaluate(report(set_both(0, 2.0)), MATRIX.points(), tb_of("dm"))[1]
    assert any(p.startswith("tt_-40c_3.00v: vth_v=2 ") for p in probs), probs


@pytest.mark.parametrize("lbl", LINES)
def test_ratified_window_is_strict_and_unrelaxed(lbl):
    tb = tb_of(lbl)
    assert tb["checks"]["vth_v"] == {"gt": 0.8, "lt": 2.0}
    assert tb["checks"]["vth_last_v"]["gt"] == 0.8 and tb["checks"]["vth_last_v"]["lt"] == 2.0
    assert tb["checks"]["vth_last_v"]["same_as"] == {"measure": "vth_v", "tol": 0.001}
    assert tb["analysis"]["args"] == "vin 0 3.0 0.001"
    m = tb["measure"]
    assert "FROM=0 TO=0.8" in m["rxd_low_max_v"]["spice"] and "FROM=2.0 TO=3.0" in m["rxd_high_min_v"]["spice"]
    assert "AT=0.8" in m["rxd_at_vil_v"]["spice"] and "AT=2.0" in m["rxd_at_vih_v"]["spice"]
    assert "RISE=1" in m["vth_v"]["spice"] and "CROSS=LAST" in m["vth_last_v"]["spice"]
    assert set(m) == set(tb["checks"])


@pytest.mark.parametrize("lbl", LINES)
def test_design_netlist_uses_only_sky130_devices_and_documented_pins(lbl):
    pin, out = LINES[lbl]
    cell = f"se_receiver_{lbl}"
    net = (REPO / f"design/netlist/{cell}.spice").read_text()
    sch = (REPO / f"design/{cell}.sch").read_text()
    assert f".subckt {cell} VDD VSS {pin} {out}" in net
    assert re.search(rf"^XMN_INA LOADDIODE {pin} TAIL", net, re.M)
    assert re.search(r"^XMN_INB AMPOUT VREF TAIL", net, re.M)
    models = set(re.findall(r"\s(\w*(?:fet|res)\w*)\s+(?:L|W)=", net))
    assert models and all(m.startswith("sky130_fd_pr__") for m in models), models
    assert "gf180" not in net.lower() and "ppolyf" not in net and "03v3" not in net
    devs = [x for x in re.findall(r"^C \{(\S+)\.sym\}", sch, re.M) if not x.startswith("devices/")]
    assert devs and all(x.startswith("sky130_fd_pr/") for x in devs), devs
    deck = (SIM / f"se-receiver-{lbl}-thresholds/testbench/se_rx_{lbl}_tb.spice").read_text()
    assert f"xrx vddr 0 in {out.lower()} {cell}" in deck


def test_record_discloses_method_and_no_monte_carlo():
    tb = tb_of("dp")
    m = render_manifest("se-receiver-dp-thresholds", MATRIX, "PASS", {"vth_v": 1.38})
    rec = render(m, tb)
    assert "Monte Carlo was NOT run" in rec and "harness smoke deck" not in rec
    assert "strictly inside (0.8 V, 2.0 V)" in rec and "VIH > 2.0 V, VIL < 0.8 V" in rec
    assert "xschem export of design/se_receiver_dp.sch" in rec


# ---- resistor-sets variant (#136)

RES = mx.load_by_id(mx.RESISTOR_SETS_ID)


@pytest.mark.parametrize("lbl", LINES)
def test_variant_resolution_preserves_policy_and_selects_225(lbl):
    tb = tb_of(lbl)
    v = rs.resolve_tb(tb, "resistor-sets")
    assert rs.resolve_tb(tb)["matrix_id"] == mx.LEGACY_ID
    assert v["matrix_id"] == mx.RESISTOR_SETS_ID
    for k in ("checks", "measure", "analysis", "netlist", "include", "timeout_s"):
        assert v[k] == tb[k]
    assert v["checks"]["vth_v"] == {"gt": 0.8, "lt": 2.0}
    assert "225" in v["claim"] and "45-point" not in v["claim"]
    conv = v["record"]["statistical_convention"]
    assert "NOT run" in conv and "not resistor-only" in conv and "R1 and R2" in conv
    assert v["record"]["method"][:len(tb["record"]["method"])] == tb["record"]["method"]
    assert "layout parasitics" in v["record"]["footer"]
    bad = json.loads(json.dumps(tb))
    bad["variants"]["resistor-sets"]["checks"] = {}
    with pytest.raises(rs.VariantError, match="may not override"):
        rs.resolve_tb(bad, "resistor-sets")


@pytest.mark.parametrize("lbl", LINES)
def test_variant_good_225_grid_passes(lbl):
    results, probs = rs.evaluate(report(matrix=RES), RES.points(), rs.resolve_tb(tb_of(lbl), "resistor-sets"))
    assert probs == [] and len(results) == 225


@pytest.mark.parametrize("lbl", LINES)
@pytest.mark.parametrize("tamper,needle", [
    (set_both(200, 0.8), "not strictly above 0.8"),
    (set_both(200, 2.0), "not strictly below 2.0"),
    (lambda r: r["corners"][150]["measurements"].remove(meas(r, 150, "vth_v")), "vth_v"),
    (lambda r: meas(r, 150, "vth_last_v").update(value=float("nan")), "vth_last_v"),
    (lambda r: meas(r, 100, "vth_last_v").update(value=1.6), "differs from vth_v"),
    (lambda r: meas(r, 100, "rxd_low_max_v").update(value=r["corners"][100]["supply_v"]["vsup"]), "rxd_low_max_v"),
    (lambda r: meas(r, 224, "vref_v").update(value=0.2), "vref_v"),
    (lambda r: meas(r, 224, "isup_ua").update(value=0.0), "isup_ua"),
    (lambda r: r["corners"].pop(), "missing from report"),
    (lambda r: r["corners"].__setitem__(1, r["corners"][0]), "dup"),
])
def test_variant_grid_rejects_bad_receivers(lbl, tamper, needle):
    probs = rs.evaluate(report(tamper, matrix=RES), RES.points(), rs.resolve_tb(tb_of(lbl), "resistor-sets"))[1]
    assert any(needle in p for p in probs), probs


# ---- generated testbench inputs (#288)

@pytest.mark.parametrize("lbl", LINES)
def test_threshold_decks_cross_reference_the_sibling(lbl):
    deck = (SIM / f"se-receiver-{lbl}-thresholds/testbench/se_rx_{lbl}_tb.spice").read_text()
    other = "dm" if lbl == "dp" else "dp"
    assert f"sim/se-receiver-{other}-thresholds/" in deck
    assert f"sim/se-receiver-{lbl}-thresholds/" not in deck


PEX_BENCHES = ("se-receiver-dp-pex", "se-receiver-dm-pex", "diff-receiver-pex")


def copy_generator_tree(dst):
    """Copy every testbench directory the generator reads or writes."""
    for pattern in ("se-receiver-*/testbench", "diff-receiver-*/testbench"):
        for bench in SIM.glob(pattern):
            shutil.copytree(bench, dst / bench.relative_to(SIM))


DIFF_DECK = "diff-receiver-sensitivity/testbench/diff_receiver_tb.spice"
DIFF_PEX_DECK = "diff-receiver-pex/testbench/diff_receiver_pex_tb.spice"


def test_clean_rewrite_preserves_the_diff_pex_deck(tmp_path, monkeypatch):
    copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = tmp_path / DIFF_PEX_DECK
    before = deck.read_bytes()
    assert [rel for rel, _ in gen.targets()].count(DIFF_PEX_DECK) == 1
    assert gen.main([]) == 0
    assert deck.read_bytes() == before


@pytest.mark.parametrize("before,after", [
    ("v(vdd)/2", "v(vdd)/3"),
    ("vcm165 cm165 0 dc 1.65", "vcm165 cm165 0 dc 1.6"),
    ("x08 dm08 dp08", "x08 dp08 dm08"),
    ('.include "differential_receiver_pex_dut.spice"', '.include "other.spice"'),
])
def test_diff_pex_deck_drift_is_reported_and_repaired(tmp_path, monkeypatch, capsys, before, after):
    copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = tmp_path / DIFF_PEX_DECK
    original = deck.read_bytes()
    stale = original.replace(before.encode(), after.encode())
    assert stale != original
    deck.write_bytes(stale)

    assert gen.main(["--check"]) == 1
    assert DIFF_PEX_DECK in capsys.readouterr().err
    assert deck.read_bytes() == stale
    assert gen.main([]) == 0
    assert deck.read_bytes() == original


def test_diff_pex_deck_follows_the_sensitivity_deck(tmp_path, monkeypatch, capsys):
    copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    source = tmp_path / DIFF_DECK
    deck = tmp_path / DIFF_PEX_DECK
    original = deck.read_text()
    text = source.read_text()
    assert "dc 1.65\n" in text
    source.write_text(text.replace("dc 1.65\n", "dc 1.5\n"))

    assert gen.main(["--check"]) == 1
    assert DIFF_PEX_DECK in capsys.readouterr().err
    assert gen.main([]) == 0
    assert deck.read_text() == original.replace("dc 1.65\n", "dc 1.5\n")


@pytest.mark.parametrize("card", [
    "x9 vdd 0 dp dm rxd differential_receiver m=2",
    "x9 vdd 0 dp dm\n+ rxd differential_receiver",
    "x9 vdd 0 dp dm rxd other_cell",
])
def test_diff_pex_deck_rejects_a_card_it_cannot_reorder(card):
    with pytest.raises(ValueError, match="cannot reorder"):
        gen.diff_pex_deck(card + "\n")


@pytest.mark.parametrize("path,pins", [
    (SIM.parent / "design/netlist/differential_receiver.spice", gen.DIFF_SCHEMATIC_PINS),
    (SIM / "diff-receiver-pex/testbench/differential_receiver_pex_dut.spice", gen.DIFF_PEX_PINS),
])
def test_diff_receiver_pin_orders_match_the_netlists(path, pins):
    header = f".subckt {gen.DIFF_CELL} {' '.join(pins)}"
    assert header in path.read_text().splitlines()


def test_clean_rewrite_preserves_every_pex_request(tmp_path, monkeypatch):
    copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    requests = [tmp_path / bench / "testbench" / name
                for bench in PEX_BENCHES for name in ("tb.json", "tb-full.json")]
    before = [p.read_bytes() for p in requests]
    assert gen.main([]) == 0
    assert [p.read_bytes() for p in requests] == before


def test_diff_pex_explicit_default_voltage_scale_preserves_requests(tmp_path, monkeypatch):
    copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    source = tmp_path / "diff-receiver-sensitivity/testbench/tb.json"
    tb = json.loads(source.read_text())
    tb["measure"]["vth_cm0p80_v"]["scale"] = 1.0
    source.write_text(json.dumps(tb))
    requests = [tmp_path / f"diff-receiver-pex/testbench/{name}" for name in ("tb.json", "tb-full.json")]
    before = [p.read_bytes() for p in requests]

    assert gen.main(["--check"]) == 0
    assert gen.main([]) == 0
    assert [p.read_bytes() for p in requests] == before


@pytest.mark.parametrize("filename", ["tb.json", "tb-full.json"])
@pytest.mark.parametrize("before,after", [
    ("AT=0.2", "AT=0.19"),
    ("vd -0.4 0.4 0.001", "vd -0.4 0.4 0.01"),
    ("0.0005", "0.005"),
])
def test_diff_pex_drift_is_reported_and_repaired(tmp_path, monkeypatch, capsys, filename, before, after):
    copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    rel = f"diff-receiver-pex/testbench/{filename}"
    request = tmp_path / rel
    original = request.read_text()
    stale = original.replace(before, after, 1)
    assert stale != original
    request.write_text(stale)

    assert gen.main(["--check"]) == 1
    assert rel in capsys.readouterr().err
    assert request.read_text() == stale
    assert gen.main([]) == 0
    assert json.loads(request.read_text()) == json.loads(original)


def test_diff_pex_requests_follow_the_sensitivity_bench(tmp_path, monkeypatch):
    copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    source = tmp_path / "diff-receiver-sensitivity/testbench/tb.json"
    tb = json.loads(source.read_text())
    tb["analysis"]["args"] = "vd -0.4 0.4 0.002"
    tb["measure"]["rxd_p200_cm0p80_v"]["spice"] = ".meas dc rxd_p200_cm0p80_v FIND v(rxd08) AT=0.19"
    del tb["checks"]["isup_ua_cm0p80"]["min"]
    del tb["checks"]["isup_ua_cm1p65"]["max"]
    tb["checks"]["isup_ua_cm2p50"]["max"] = 400.0
    source.write_text(json.dumps(tb))
    requests = [tmp_path / f"diff-receiver-pex/testbench/{name}" for name in ("tb.json", "tb-full.json")]
    old = [json.loads(p.read_text()) for p in requests]

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    for path, was in zip(requests, old):
        now = json.loads(path.read_text())
        cards = {card["name"]: card for card in now["measurements"]}
        assert now["analysis"] == tb["analysis"]
        assert list(cards) == list(tb["measure"])
        assert cards["rxd_p200_cm0p80_v"]["spice"].endswith("AT=0.19")
        assert cards["isup_ua_cm0p80"]["limits"] == {"max": 0.0005}
        assert cards["isup_ua_cm1p65"]["limits"] == {"min": 1e-06}
        assert cards["isup_ua_cm2p50"]["limits"] == {"min": 1e-06, "max": 0.0004}
        for key in ("analysis", "measurements"):
            del now[key], was[key]
        assert now == was


def test_se_receiver_testbench_inputs_are_fresh():
    import subprocess
    import sys
    script = SIM / "make_se_receiver_tb.py"
    assert subprocess.run([sys.executable, str(script), "--check"]).returncode == 0


@pytest.mark.parametrize("lbl", LINES)
@pytest.mark.parametrize("filename", ["tb.json", "tb-full.json"])
@pytest.mark.parametrize("before,after", [
    (b"AT=0.8", b"AT=0.7"),
    (b"vin 0 3.0 0.001", b"vin 0 3.0 0.01"),
])
def test_pex_drift_is_reported_and_repaired(tmp_path, monkeypatch, capsys, lbl, filename, before, after):
    copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    rel = f"se-receiver-{lbl}-pex/testbench/{filename}"
    request = tmp_path / rel
    original = request.read_bytes()
    stale = original.replace(before, after)
    assert stale != original
    request.write_bytes(stale)

    assert gen.main(["--check"]) == 1
    assert rel in capsys.readouterr().err
    assert request.read_bytes() == stale
    assert gen.main([]) == 0
    assert request.read_bytes() == original


@pytest.mark.parametrize("lbl", LINES)
def test_legacy_45_report_is_not_a_225_variant_record(lbl):
    probs = rs.evaluate(report(), RES.points(), rs.resolve_tb(tb_of(lbl), "resistor-sets"))[1]
    assert any("missing from report" in p for p in probs)
