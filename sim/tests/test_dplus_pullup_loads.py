"""Toolchain-free tests for the D+ pull-up host-load endpoint benches (#916).

No klt, ngspice or PDK: reports are synthetic. The effective resistance is
R_eff = R_load x (VPU - V(DP)) / V(DP), so a bench is only meaningful when the
resistor the deck applies and the resistance the grader multiplies by are the
same number, and when the voltage graded as one trim code was probed on the pad
of the instance holding that code. These tests pin both from the committed
files themselves (instances, resistors, probes, `trim.load_ohm`, the two `expr`
constants) for all four loads: the hand-written nominal 15 kohm bench and the
three rendered endpoints. They pin the three endpoints by their slug and
against the one renderer (sim/make_dplus_pullup_load_tb.py). They also pin that
the ratified window is the nominal bench's, that the three load grades are told
apart, and that the nominal 15 kohm bench is not one of the rendered files.
They say nothing about the circuit; that is the recorded runs.
"""

import copy
import itertools
import json
import re
import shutil
from pathlib import Path

import pytest

import make_dplus_pullup_load_tb as gen
from conftest import pullup_ladder, synthetic_report, v_of
from harness import matrix as mx, results as rs, spec_limits as sl, trim

SIM = Path(__file__).resolve().parents[1]
MATRIX = mx.load()
NOMINAL_TB = "dplus-pullup-tolerance/testbench/tb.json"
PEX_REQUEST = "dplus-pullup-pex/testbench/tb.json"
NOMINAL = json.loads((SIM / NOMINAL_TB).read_text())
NOMINAL_DECK = Path(NOMINAL_TB).parent / NOMINAL["netlist"]
PEX_DECK = "dplus-pullup-pex/testbench/dplus_pullup_pex_tb.spice"
LOADS = sorted(gen.LOADS)
NOMINAL_OHM = 15000
#: every load the 16-code sweep is committed at: the three rendered ones and the nominal bench
ALL_LOADS = sorted([NOMINAL_OHM, *LOADS])
SLUG_RE = re.compile(r"^dplus-pullup-load-(\d+)k(\d\d)$")


def request_of(ohm):
    """The committed request of the bench that applies `ohm`; only the nominal one is hand-written."""
    return SIM / (NOMINAL_TB if ohm == NOMINAL_OHM else f"{gen.bench(ohm)}/testbench/tb.json")


def tb_of(ohm):
    return json.loads(request_of(ohm).read_text())


def deck_of(ohm):
    return (request_of(ohm).parent / tb_of(ohm)["netlist"]).read_text()


def report(ohm, per_corner=None):
    """A synthetic 45-point report for the bench at `ohm`: pad voltages of a ladder whose
    resistance moves with temperature, as that load would produce them."""
    tb = tb_of(ohm)

    def values_for(p, t, v):
        rs_ = [r * (1.0 + (t - 27.0) * 0.0009) for r in pullup_ladder(1950.0)]
        vals = {f"vdp_c{k:02d}_v": v_of(r, v, ohm) for k, r in enumerate(rs_)}
        vals.update({"r_c00_ohm": rs_[0], "r_c15_ohm": rs_[-1], "voff_d1_v": 3e-6, "voff_d0_v": 3e-6,
                     "ioff_d1_na": 0.13, "ioff_d0_na": 0.13})
        vals.update((per_corner(p, t, v) if per_corner else None) or {})
        return {n: x / float(tb["measure"][n].get("scale", 1.0)) for n, x in vals.items()}
    return synthetic_report(MATRIX, values_for)


# ---- one source: the committed files agree with each other

def test_the_three_loads_are_the_assessments():
    assert LOADS == [14250, 15750, 24800]
    assert [gen.bench(o) for o in LOADS] == ["dplus-pullup-load-14k25", "dplus-pullup-load-15k75",
                                              "dplus-pullup-load-24k80"]


def check_wiring(ohm, tb, deck):
    """One bench's deck and request agree on each trim code's pad and on the one load.

    The grader reads the N-th name of `trim.voltage_names` as the pad voltage of code N and
    multiplies by `trim.load_ohm`. That is the resistance of code N only if the card of that
    name probes the pad of the instance whose trim inputs spell N, and that pad's resistor is
    that load. A probe on another code's pad still returns a plausible voltage, and a corner
    then passes on a code whose own resistance may be outside the window (#2066)."""
    cards = [line for line in deck.splitlines() if line and not line.startswith("*")]
    spelled = "15k" if ohm == NOMINAL_OHM else str(ohm)  # as the hand-written deck writes it
    names = trim.voltage_names(tb["trim"]["measure_prefix"], tb["trim"]["codes"])
    assert len(names) == 16
    for code, name in enumerate(names):
        pad = f"dp{code:02d}"
        bits = " ".join("vdd" if (code >> i) & 1 else "0" for i in range(4))
        # alone on the pad: the enabled instance (PU_EN = VPU) with the code on TRIM0..TRIM3,
        # and the load to ground
        assert [card for card in cards if pad in card.split()[1:]] == [
            f"xpu{code:02d} {pad} vdd 0 vdd {bits} dplus_pullup", f"rld{code:02d} {pad} 0 {spelled}"]
        assert re.fullmatch(rf"\.meas dc {name} FIND v\({pad}\) AT=\S+", tb["measure"][name]["spice"]), name
    # no other resistor loads D+: the two disabled pads through their ammeters, then the
    # dummy-sweep one
    assert [card for card in cards if card[0] == "r"] == [
        *(f"rld{code:02d} dp{code:02d} 0 {spelled}" for code in range(16)),
        f"rldd1 dpd1 dmd1 {spelled}", f"rldd0 dpd0 dmd0 {spelled}", "rdum dum 0 1k"]
    assert tb["trim"]["load_ohm"] == ohm
    for code in (0, 15):
        assert tb["measure"][f"r_c{code:02d}_ohm"] == {
            "expr": f"vecmin({ohm}*(v(vdd)-v(dp{code:02d}))/v(dp{code:02d}))"}
    for name, m in tb["measure"].items():
        assert ("spice" in m) != ("expr" in m), f"{name} must declare exactly one form"
        if "spice" in m:  # klt returns a .meas card under the card's own name
            assert m["spice"].startswith(f".meas dc {name} "), name


@pytest.mark.parametrize("ohm", ALL_LOADS)
def test_each_trim_code_is_loaded_and_probed_on_its_own_pad(ohm):
    # read from the committed files, not from the renderer: a hand edit of one place fails here
    # whether or not the renderer is re-run, and so does a wrong pad in the nominal request,
    # which the renderer would copy into the PEX request and every load without complaint
    check_wiring(ohm, tb_of(ohm), deck_of(ohm))


@pytest.mark.parametrize("ohm", ALL_LOADS)
@pytest.mark.parametrize("place", ["instance", "resistor", "probe"])
def test_one_place_moved_to_another_codes_pad_is_caught(ohm, place):
    # the negative control for the wiring check: each of the three places a code's pad appears,
    # moved alone to each of the other 15 pads
    tb, deck = tb_of(ohm), deck_of(ohm)
    for code, other in itertools.permutations(range(16), 2):
        own, wrong = f"dp{code:02d}", f"dp{other:02d}"
        moved_tb, moved_deck = copy.deepcopy(tb), deck
        if place == "probe":
            card = moved_tb["measure"][f"vdp_c{code:02d}_v"]
            card["spice"] = card["spice"].replace(f"v({own})", f"v({wrong})")
        else:
            card = f"{'xpu' if place == 'instance' else 'rld'}{code:02d} "
            moved_deck = deck.replace(card + own, card + wrong)
        assert (moved_tb, moved_deck) != (tb, deck)
        with pytest.raises(AssertionError):
            check_wiring(ohm, moved_tb, moved_deck)


@pytest.mark.parametrize("ohm", LOADS)
def test_bench_slug_names_the_applied_load(ohm):
    tb = tb_of(ohm)
    m = SLUG_RE.match(tb["name"])
    assert m and int(m.group(1)) * 1000 + int(m.group(2)) * 10 == ohm
    assert tb["name"] == gen.bench(ohm) and tb["netlist"].startswith(f"dplus_pullup_load_{gen.slug(ohm)}")


def _render_into(tmp_path):
    sim = tmp_path / "sim"
    for request in (NOMINAL_TB, PEX_REQUEST):
        testbench = Path(request).parent
        shutil.copytree(SIM / testbench, sim / testbench)
    export = Path("design/netlist/dplus_pullup.spice")
    (tmp_path / export).parent.mkdir(parents=True)
    shutil.copyfile(SIM.parent / export, tmp_path / export)
    assert gen.main([], sim=sim) == 0 and gen.main(["--check"], sim=sim) == 0
    return sim


@pytest.mark.parametrize("ohm", LOADS)
@pytest.mark.parametrize("edit", ["deck", "trim", "expr"])
def test_changing_one_place_without_the_others_is_caught(tmp_path, ohm, edit):
    # the negative control for the freshness check: each of the three places the load appears,
    # edited alone to the nominal 15 kohm, makes --check fail
    sim = _render_into(tmp_path)
    tb_path = sim / gen.bench(ohm) / "testbench/tb.json"
    tb = json.loads(tb_path.read_text())
    if edit == "deck":
        deck_path = tb_path.parent / tb["netlist"]
        deck_path.write_text(deck_path.read_text().replace(f"rld07 dp07 0 {ohm}", "rld07 dp07 0 15000"))
    elif edit == "trim":
        tb["trim"]["load_ohm"] = 15000
        tb_path.write_text(json.dumps(tb, indent=2) + "\n")
    else:
        tb["measure"]["r_c15_ohm"]["expr"] = tb["measure"]["r_c15_ohm"]["expr"].replace(str(ohm), "15000")
        tb_path.write_text(json.dumps(tb, indent=2) + "\n")
    assert gen.main(["--check"], sim=sim) == 1


def test_refresh_repairs_non_native_newlines_and_non_text_bytes(tmp_path):
    sim = _render_into(tmp_path)
    request = sim / gen.bench(LOADS[0]) / "testbench/tb.json"
    deck = request.parent / json.loads(request.read_text())["netlist"]
    expected_request, expected_deck = request.read_bytes(), deck.read_bytes()
    request.write_text(request.read_text(), newline="\r")
    deck.write_bytes(b"\xff")

    assert gen.main([], sim=sim) == 0
    assert request.read_bytes() == expected_request
    assert deck.read_bytes() == expected_deck


def test_wrong_node_in_pex_request_is_reported_and_restored(tmp_path, capsys):
    sim = _render_into(tmp_path)
    request = sim / PEX_REQUEST
    committed = (SIM / PEX_REQUEST).read_bytes()
    assert request.read_bytes() == committed
    stale = committed.replace(b"vdp_c07_v FIND v(dp07)", b"vdp_c07_v FIND v(dp06)")
    assert stale != committed
    request.write_bytes(stale)

    assert gen.main(["--check"], sim=sim) == 1
    assert PEX_REQUEST in capsys.readouterr().err
    assert request.read_bytes() == stale
    assert gen.main([], sim=sim) == 0
    assert request.read_bytes() == committed


def test_pex_only_load_edit_is_reported_and_restored(tmp_path, capsys):
    sim = _render_into(tmp_path)
    deck = sim / PEX_DECK
    committed = (SIM / PEX_DECK).read_bytes()
    assert deck.read_bytes() == committed
    stale = committed.replace(b"rld07 dp07 0 15k", b"rld07 dp07 0 14.25k")
    assert stale != committed
    deck.write_bytes(stale)

    assert gen.main(["--check"], sim=sim) == 1
    assert PEX_DECK in capsys.readouterr().err
    assert deck.read_bytes() == stale
    assert gen.main([], sim=sim) == 0
    assert deck.read_bytes() == committed


def test_refresh_leaves_one_blank_line_after_dut_include(tmp_path):
    sim = _render_into(tmp_path)
    deck = sim / PEX_DECK
    expected = (SIM / PEX_DECK).read_bytes()
    header, body = expected.split(b"\n\nvsup ", 1)
    deck.write_bytes(header + b"\n  * old stimulus comment\n \t\n\nvsup " + body)

    assert gen.main([], sim=sim) == 0
    assert deck.read_bytes() == expected


@pytest.mark.parametrize("cards", [
    "r1 a 0 1k\n.inc dut.spice\n",
    ".inc dut.spice\nr1 a 0 1k\n.include dut.spice\n",
])
def test_late_or_duplicate_pex_include_is_refused(tmp_path, cards):
    sim = _render_into(tmp_path)
    deck = sim / PEX_DECK
    text = deck.read_text().splitlines()[0] + "\n" + cards
    deck.write_text(text)

    with pytest.raises(ValueError) as exc:
        gen.main([], sim=sim)
    assert str(exc.value) == f"{deck}: expected a single DUT .include before the stimulus"
    assert deck.read_text() == text


def test_nominal_load_edit_reaches_only_the_matching_pex_card(tmp_path):
    sim = _render_into(tmp_path)
    nominal = sim / NOMINAL_DECK
    old, new = b"rld07 dp07 0 15k", b"rld07 dp07 0 14.25k"
    nominal.write_bytes(nominal.read_bytes().replace(old, new))

    assert gen.main(["--check"], sim=sim) == 1
    assert gen.main([], sim=sim) == 0
    assert (sim / PEX_DECK).read_bytes() == (SIM / PEX_DECK).read_bytes().replace(old, new)
    assert gen.main(["--check"], sim=sim) == 0


def test_non_string_nominal_include_is_refused_before_writing(tmp_path):
    sim = _render_into(tmp_path)
    nominal = sim / NOMINAL_TB
    tb = json.loads(nominal.read_text())
    tb["include"] = [42]
    nominal.write_text(json.dumps(tb))
    # a missing output shows that nothing was rendered before the refusal
    shutil.rmtree(sim / gen.bench(LOADS[0]))
    before = {p: p.read_bytes() for p in sim.rglob("*") if p.is_file()}

    with pytest.raises(ValueError, match=r"tb\.json: expected one DUT include, found \[42\]"):
        gen.main([], sim=sim)
    assert {p: p.read_bytes() for p in sim.rglob("*") if p.is_file()} == before


def test_pex_request_and_every_load_follow_the_nominal_sweep_and_probes(tmp_path, capsys):
    sim = _render_into(tmp_path)
    nominal = sim / NOMINAL_TB
    tb = json.loads(nominal.read_text())
    tb["analysis"]["args"] = "vdum 0 2 1"
    tb["measure"]["vdp_c07_v"]["spice"] = ".meas dc vdp_c07_v FIND v(dp07) AT=1"
    tb["measure"]["ioff_d0_na"]["spice"] = ".meas dc ioff_d0_na FIND i(vmd0) AT=1"
    tb["measure"]["isup_dz_na"]["spice"] = ".meas dc isup_dz_na FIND i(vidz) AT=1"  # nominal-only
    tb["checks"]["voff_d1_v"]["max"] = 0.75
    tb["checks"]["voff_d0_v"]["max"] = 0.70
    nominal.write_text(json.dumps(tb))
    load_requests = [f"{gen.bench(ohm)}/testbench/tb.json" for ohm in LOADS]

    assert gen.main(["--check"], sim=sim) == 1
    stale = {line.strip() for line in capsys.readouterr().err.splitlines()[1:]}
    assert stale == {f"sim/{rel}" for rel in (PEX_REQUEST, *load_requests)}
    assert gen.main([], sim=sim) == 0
    assert gen.main(["--check"], sim=sim) == 0
    request = json.loads((sim / PEX_REQUEST).read_text())
    assert request["analysis"] == tb["analysis"]
    cards = {m["name"]: m for m in request["measurements"]}
    assert cards["vdp_c07_v"]["spice"] == tb["measure"]["vdp_c07_v"]["spice"]
    assert cards["voff_d1_v"]["limits"] == {"max": 0.75}
    assert cards["voff_d0_v"]["limits"] == {"max": 0.70}
    # Each load repeats the sweep and the two edited probes it shares. Everything else in its
    # request is as committed: the load's own resistance expressions and the 0.8 V release
    # check its claim states, with no nominal-only probe.
    for ohm, rel in zip(LOADS, load_requests):
        want = tb_of(ohm)
        want["analysis"] = tb["analysis"]
        for name in ("vdp_c07_v", "ioff_d0_na"):
            want["measure"][name] = tb["measure"][name]
        rendered = json.loads((sim / rel).read_text())
        assert rendered == want
        assert list(rendered["measure"]) == list(want["measure"])


@pytest.mark.parametrize("name", ["vdp_c07_v", "voff_d0_v", "ioff_d1_na"])
@pytest.mark.parametrize("edit", ["expr beside spice", "blank spice", "no spice", "removed"])
def test_shared_probe_the_nominal_bench_cannot_supply_is_refused_before_writing(tmp_path, name, edit):
    sim = _render_into(tmp_path)
    nominal = sim / NOMINAL_TB
    tb = json.loads(nominal.read_text())
    if edit == "expr beside spice":
        # the schematic runner would evaluate the expression, not the probe the loads copy
        tb["measure"][name]["expr"] = "vecmin(v(dp00))"
    elif edit == "blank spice":
        tb["measure"][name]["spice"] = " "
    elif edit == "no spice":
        del tb["measure"][name]["spice"]
    else:
        del tb["measure"][name]
    nominal.write_text(json.dumps(tb))
    # The post-layout request is rendered first: left stale, it shows that neither mode
    # rendered a file before the refusal. So does the missing load bench.
    request = sim / PEX_REQUEST
    request.write_bytes(request.read_bytes().replace(b"vdp_c00_v FIND v(dp00)", b"vdp_c00_v FIND v(dp01)"))
    shutil.rmtree(sim / gen.bench(LOADS[-1]))
    before = {p: p.read_bytes() for p in sim.rglob("*") if p.is_file()}

    for argv in (["--check"], []):
        with pytest.raises(ValueError) as exc:
            gen.main(argv, sim=sim)
        assert str(exc.value) == (
            f"{gen.bench(LOADS[0])}: sim/make_dplus_pullup_load_tb.py selects measurement {name!r}, "
            f"which requires a nonblank spice expression and no expr key in {nominal}")
        assert {p: p.read_bytes() for p in sim.rglob("*") if p.is_file()} == before


def test_a_missing_rendered_file_is_stale_not_a_crash(tmp_path):
    sim = _render_into(tmp_path)
    shutil.rmtree(sim / gen.bench(LOADS[0]))
    assert gen.main(["--check"], sim=sim) == 1


def test_slug_refuses_a_load_it_cannot_name():
    assert gen.slug(14250) == "14k25" and gen.slug(24800) == "24k80"
    for bad in (0, -15000, 14255):
        with pytest.raises(ValueError):
            gen.slug(bad)


# ---- the grader uses the applied load

@pytest.mark.parametrize("ohm", LOADS)
def test_resistance_is_computed_from_the_applied_load(ohm):
    results, problems = rs.evaluate(report(ohm), MATRIX.points(), tb_of(ohm))
    assert problems == []
    for r, (p, t, v) in zip(results, MATRIX.points()):
        want = [x * (1.0 + (t - 27.0) * 0.0009) for x in pullup_ladder(1950.0)]
        got = [r["measurements"][f"r_c{k:02d}_ohm"] for k in range(16)]
        assert got == pytest.approx(want, rel=1e-9)
        assert r["measurements"]["n_in_window"] >= 1


@pytest.mark.parametrize("ohm", [o for o in LOADS if o != 15000])
def test_grading_with_the_nominal_15k_would_misstate_the_resistance(ohm):
    # why the load must be one number: the same pad voltages graded with the nominal bench's
    # 15000 ohm come out scaled by 15000/ohm, which is not the pull-up's resistance
    tb = tb_of(ohm)
    wrong = dict(tb, trim=dict(tb["trim"], load_ohm=NOMINAL["trim"]["load_ohm"]))
    right, _ = rs.evaluate(report(ohm), MATRIX.points(), tb)
    skewed, _ = rs.evaluate(report(ohm), MATRIX.points(), wrong)
    for a, b in zip(right, skewed):
        assert b["measurements"]["r_c00_ohm"] == pytest.approx(
            a["measurements"]["r_c00_ohm"] * 15000 / ohm, rel=1e-9)
    assert abs(15000 / ohm - 1.0) >= 0.047  # at least the fixture's 5 % (15000/15750 = 0.952)


# ---- the ratified window and the release bound are the nominal bench's; nothing is relaxed

@pytest.mark.parametrize("ohm", LOADS)
def test_window_and_checks_are_the_nominal_benchs(ohm):
    tb = tb_of(ohm)
    for k in ("codes", "measure_prefix", "target_ohm", "lo_ohm", "hi_ohm"):
        assert tb["trim"][k] == NOMINAL["trim"][k]
    assert (tb["trim"]["lo_ohm"], tb["trim"]["hi_ohm"], tb["trim"]["target_ohm"]) == (1425, 1575, 1500)
    assert tb["checks"] == {k: NOMINAL["checks"][k] for k in tb["checks"]}
    assert tb["checks"]["voff_d1_v"] == tb["checks"]["voff_d0_v"] == {"max": 0.8}
    deck = deck_of(ohm)
    # disabled: PU_EN = 0 at both trim extremes
    assert "xpud1 dpd1 vdd 0 0 vdd vdd vdd vdd dplus_pullup" in deck
    assert "xpud0 dpd0 vdd 0 0 0 0 0 0 dplus_pullup" in deck


@pytest.mark.parametrize("ohm", LOADS)
def test_request_limits_are_row_6_14_and_the_release_bound_is_harness_only(ohm):
    tb = tb_of(ohm)
    limits = sl.measurement_limits(gen.bench(ohm), tb)
    assert set(limits) == {"r_c00_ohm", "r_c15_ohm"}
    assert limits["r_c00_ohm"]["row"] == limits["r_c15_ohm"]["row"] == "6-14"
    assert limits["r_c00_ohm"]["limits"] == {"min": 1425.0}
    assert limits["r_c15_ohm"]["limits"] == {"max": 1575.0}
    for variant in (None, "resistor-sets"):
        resolved = rs.resolve_tb(tb, variant)
        matrix = mx.load_by_id(resolved["matrix_id"])
        request = rs.build_request(resolved, matrix, backend="batch")
        sl.apply(request, gen.bench(ohm), resolved)
        assert mx.check_request(request, matrix) == []
        assert len(request["measurements"]) == len(tb["measure"]) == 22
        limited = {m["name"] for m in request["measurements"] if "limits" in m}
        assert limited == {"r_c00_ohm", "r_c15_ohm"}  # 0.8 V carries no envelope limit


def test_spec_limit_mapping_lists_exactly_the_rendered_benches():
    mapped = {name for name in sl.BENCH_ROWS if name.startswith("dplus-pullup-load-")}
    assert mapped == {gen.bench(ohm) for ohm in LOADS}
    for name in mapped:
        assert sl.BENCH_ROWS[name] == sl.BENCH_ROWS["dplus-pullup-tolerance"]


def test_only_the_load_endpoints_and_pex_inputs_are_rendered():
    expected = {PEX_REQUEST, PEX_DECK}
    for ohm in LOADS:
        base = f"{gen.bench(ohm)}/testbench"
        expected.update((f"{base}/tb.json", f"{base}/{tb_of(ohm)['netlist']}"))
    assert {rel for rel, _ in gen.targets()} == expected
    assert NOMINAL["trim"]["load_ohm"] == 15000
    assert 15000 not in gen.LOADS


# ---- failing cases fail (a FAIL is reported, not absorbed)

@pytest.mark.parametrize("ohm", LOADS)
def test_no_code_in_the_window_fails_the_corner(ohm):
    high = [1600.0 + 20.0 * (15 - k) for k in range(16)]  # every code above the ceiling

    def off(p, t, v):
        if (p, t, v) != ("ss", 100, 3.0):
            return None
        return {f"vdp_c{k:02d}_v": v_of(r, v, ohm) for k, r in enumerate(high)} | {
            "r_c00_ohm": high[0], "r_c15_ohm": high[-1]}
    results, problems = rs.evaluate(report(ohm, off), MATRIX.points(), tb_of(ohm))
    assert any("ss_100c_3.00v: no trim code inside" in p for p in problems), problems
    assert any("ss_100c_3.00v: r_c15_ohm" in p and "above max 1575" in p for p in problems), problems
    assert [r["corner_id"] for r in results if r["status"] != "ok"] == ["ss_100c_3.00v"]


@pytest.mark.parametrize("ohm", LOADS)
@pytest.mark.parametrize("name", ["voff_d1_v", "voff_d0_v"])
def test_a_disabled_pull_up_above_the_release_bound_fails_the_corner(ohm, name):
    def stuck(p, t, v):
        return {name: 0.81} if (p, t, v) == ("ff", -40, 3.6) else None
    results, problems = rs.evaluate(report(ohm, stuck), MATRIX.points(), tb_of(ohm))
    assert problems == [f"ff_-40c_3.60v: {name}=0.81 above max 0.8"]
    assert [r["corner_id"] for r in results if r["status"] != "ok"] == ["ff_-40c_3.60v"]


@pytest.mark.parametrize("name", ["dplus-pullup-tolerance", *map(gen.bench, LOADS)])
def test_release_probes_read_the_disabled_instance_at_their_own_trim_extreme(name):
    # Read from the committed files, not the renderer. The loads take these probes from the
    # nominal bench, so a wrong node there is rendered into every load, and the reports above
    # supply a value by measurement name whichever node its probe reads.
    tb = json.loads((SIM / name / "testbench/tb.json").read_text())
    deck = (SIM / name / "testbench" / tb["netlist"]).read_text()
    for extreme, level in (("1", "vdd"), ("0", "0")):
        # the instance with PU_EN = 0 and all four trim inputs at this extreme, and its pad
        (pad,) = re.findall(rf"^xpud{extreme} (\S+) \S+ 0 0 {level} {level} {level} {level} dplus_pullup$",
                            deck, re.M)
        # the load on that pad returns to ground through the 0 V ammeter, entering at its + node
        (low,) = re.findall(rf"^rldd{extreme} {pad} (\S+) \S+$", deck, re.M)
        (meter,) = re.findall(rf"^(v\S+) {low} 0 dc 0$", deck, re.M)
        assert (pad, meter) == (f"dpd{extreme}", f"vmd{extreme}")
        voltage, current = tb["measure"][f"voff_d{extreme}_v"], tb["measure"][f"ioff_d{extreme}_na"]
        assert re.fullmatch(rf"\.meas dc voff_d{extreme}_v FIND v\({pad}\) AT=\S+", voltage.pop("spice"))
        assert re.fullmatch(rf"\.meas dc ioff_d{extreme}_na FIND i\({meter}\) AT=\S+", current.pop("spice"))
        # volts as measured and amperes reported in nA; no expression stands in for either probe
        assert voltage == {} and current == {"scale": 1e9}


# ---- the three grades are told apart in every record's own words

@pytest.mark.parametrize("ohm", LOADS)
def test_each_record_states_its_load_and_grade(ohm):
    tb, deck = tb_of(ohm), deck_of(ohm)
    grade = gen.LOADS[ohm][0]
    texts = [tb["claim"], tb["record"]["method"][0], tb["record"]["footer"],
             tb["variants"]["resistor-sets"]["claim"], tb["variants"]["resistor-sets"]["record"]["footer"]]
    for text in texts:
        assert f"{ohm / 1000:.2f} kohm ({ohm} ohm)" in text
    project = "of the project host-load fixture (15 kohm"
    interop = "an interoperability case, NOT a project target"
    for text in (tb["claim"], tb["record"]["method"][0], tb["variants"]["resistor-sets"]["claim"],
                 " ".join(ln.lstrip("* ") for ln in deck.splitlines() if ln.startswith("*"))):
        if grade == gen.PROJECT_ENDPOINT:
            assert project in text and interop not in text
        else:
            assert interop in text and project not in text
    # 0.8 V is labelled an engineering check from the row 6-11 VIL, never a ratified interface limit
    for text in (tb["claim"], tb["variants"]["resistor-sets"]["claim"]):
        assert "0.8 V bound is an engineering check taken from the ratified single-ended receiver VIL (row 6-11)" in text
        assert "not a ratified limit of the interface row" in text


def test_only_24k80_is_the_interoperability_case():
    assert {o: gen.LOADS[o][0] for o in LOADS} == {
        14250: gen.PROJECT_ENDPOINT, 15750: gen.PROJECT_ENDPOINT, 24800: gen.ECN_INTEROP}
