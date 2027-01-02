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
from itertools import permutations
from pathlib import Path

import pytest

import make_se_receiver_tb as gen
from conftest import meas, render, render_manifest, synthetic_report, track_opens
from harness import matrix as mx, mismatch as mm, pex_runner, results as rs, runner

SIM = Path(__file__).resolve().parents[1]
REPO = SIM.parent
MATRIX = mx.load()
LINES = {"dp": ("DP", "RXDP"), "dm": ("DM", "RXDM")}


def tb_of(lbl):
    return json.loads((SIM / f"se-receiver-{lbl}-thresholds/testbench/tb.json").read_text())


def xrx_lines(text):
    """The DUT instance cards of a single-ended deck."""
    return [line for line in text.splitlines() if line.startswith("xrx ")]


def subckt_headers(text):
    """The tokens of each subcircuit declaration in a deck assembled with its includes."""
    return [line.split() for line in text.splitlines() if line.startswith(".subckt ")]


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
    # the pin map every deck is wired from is keyed in the export's pin order
    assert list(gen.params(lbl)["nets"]) == gen.declared_pins(REPO / f"design/netlist/{cell}.spice", cell)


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
def test_threshold_run_wires_its_own_receiver_and_names_the_sibling(lbl):
    """What `run_corners.py` simulates and freezes: the deck and include `tb.json` names,
    assembled as the runner does. It carries one DUT instance, in the documented node order,
    on the one subcircuit it declares, and its header points at the other line's experiment."""
    pin, out = LINES[lbl]
    cell = f"se_receiver_{lbl}"
    tb = tb_of(lbl)
    body = runner.snapshot_body(SIM / f"se-receiver-{lbl}-thresholds/testbench",
                                tb["netlist"], tb.get("include", [])).decode()
    assert xrx_lines(body) == [f"xrx vddr 0 in {out.lower()} {cell}"]
    assert subckt_headers(body) == [[".subckt", cell, "VDD", "VSS", pin, out]]
    other = "dm" if lbl == "dp" else "dp"
    assert f"sim/se-receiver-{other}-thresholds/" in body
    assert f"sim/se-receiver-{lbl}-thresholds/" not in body


PEX_BENCHES = ("se-receiver-dp-pex", "se-receiver-dm-pex", "diff-receiver-pex")


DIFF_EXPORT = "design/netlist/differential_receiver.spice"


def copy_generator_tree(repo):
    """Copy every file the generator reads or writes; return the copied `sim` directory."""
    root = repo / "sim"
    for pattern in ("se-receiver-*/testbench", "diff-receiver-*/testbench"):
        for bench in SIM.glob(pattern):
            shutil.copytree(bench, root / bench.relative_to(SIM))
    (repo / DIFF_EXPORT).parent.mkdir(parents=True)
    shutil.copy(SIM.parent / DIFF_EXPORT, repo / DIFF_EXPORT)
    return root


DIFF_DECK = "diff-receiver-sensitivity/testbench/diff_receiver_tb.spice"
DIFF_PEX_DECK = "diff-receiver-pex/testbench/diff_receiver_pex_tb.spice"
DIFF_MC_DECK = "diff-receiver-mismatch/testbench/diff_receiver_mc_tb.spice"
DIFF_PEX_SHIM = "differential_receiver_pex_dut.spice"
SCHEMATIC_PINS = ["VDD", "VSS", "DP", "DM", "RXD"]
PEX_PINS = ["DM", "DP", "RXD", "VDD", "VSS"]
SE_DP_PEX_DECK = "se-receiver-dp-pex/testbench/se_rx_dp_pex_tb.spice"

# The six stimulus cards the sensitivity deck, the PEX deck and the Monte Carlo deck share.
SHARED_SOURCES = [
    ("vsup vdd 0 dc 3.3", "vsup vdd 0 dc 3.0"),
    ("vd vd 0 dc 0", "vd vd 0 dc 0.1"),
    ("v(vdd)/2", "v(vdd)/3"),
    ("vcm08 cm08 0 dc 0.8", "vcm08 cm08 0 dc 0.85"),
    ("vcm165 cm165 0 dc 1.65", "vcm165 cm165 0 dc 1.6"),
    # the 2.5 V point set to 1.65 V: the edit that moved the binding corner's threshold (#2041)
    ("vcm25 cm25 0 dc 2.5", "vcm25 cm25 0 dc 1.65"),
]
SOURCE_IDS = ["vsup", "vd", "ehalf", "vcm08", "vcm165", "vcm25"]


def pex_deck_path(root, lbl):
    return root / f"se-receiver-{lbl}-pex/testbench/se_rx_{lbl}_pex_tb.spice"


def assert_drift_is_reported_and_repaired(root, target, before, after, capsys):
    """Check mode names the stale `target` without rewriting it; refresh restores its bytes."""
    original = target.read_bytes()
    stale = original.replace(before, after)
    assert stale != original
    target.write_bytes(stale)

    assert gen.main(["--check"]) == 1
    assert target.relative_to(root).as_posix() in capsys.readouterr().err
    assert target.read_bytes() == stale
    assert gen.main([]) == 0
    assert target.read_bytes() == original


def assert_refused_before_any_write(root, argv, message, capsys):
    """Both modes exit 2 naming `message` and leave every file under `root` as it was."""
    files = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert gen.main(argv) == 2
    assert message in capsys.readouterr().err
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == files


@pytest.mark.parametrize("before,after", [
    ("v(vdd)/2", "v(vdd)/3"),
    ("vcm165 cm165 0 dc 1.65", "vcm165 cm165 0 dc 1.6"),
    ("x08 dm08 dp08", "x08 dp08 dm08"),
    ("sensitivity, post-layout", "thresholds, post-layout"),
])
def test_diff_pex_deck_drift_is_reported_and_repaired(tmp_path, monkeypatch, capsys, before, after):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = tmp_path / DIFF_PEX_DECK
    assert_drift_is_reported_and_repaired(tmp_path, deck, before.encode(), after.encode(), capsys)


@pytest.mark.parametrize("before,after", SHARED_SOURCES, ids=SOURCE_IDS)
def test_diff_decks_follow_the_sensitivity_deck(tmp_path, monkeypatch, capsys, before, after):
    """A shared-source edit in the sensitivity deck reaches the PEX deck and the Monte Carlo
    deck, and nothing else is stale: the campaign file keeps its own probes and limits."""
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    source = tmp_path / DIFF_DECK
    text = source.read_text()
    assert text.count(before) == 1
    source.write_text(text.replace(before, after))
    decks = [tmp_path / DIFF_PEX_DECK, tmp_path / DIFF_MC_DECK]
    original = [deck.read_text() for deck in decks]
    assert all(text.count(before) == 1 for text in original)

    assert gen.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert {line.strip().removeprefix("sim/") for line in err.splitlines()
            if line.strip().startswith("sim/")} == {DIFF_PEX_DECK, DIFF_MC_DECK}
    assert [deck.read_text() for deck in decks] == original
    assert gen.main([]) == 0
    assert [deck.read_text() for deck in decks] == [text.replace(before, after) for text in original]
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize("before,after", SHARED_SOURCES, ids=SOURCE_IDS)
def test_diff_mismatch_deck_drift_is_reported_and_repaired(tmp_path, monkeypatch, capsys, before, after):
    """A shared source edited in the Monte Carlo deck alone is stale: reported without a
    write, then repaired from the sensitivity deck."""
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    assert_drift_is_reported_and_repaired(tmp_path, tmp_path / DIFF_MC_DECK, before.encode(), after.encode(), capsys)


DAMAGED_CARDS = {
    "missing": ("", "expected one card for each shared source, found vcm25 (0)"),
    "repeated": ("vcm25 cm25 0 dc 2.5\n" * 2, "expected one card for each shared source, found vcm25 (2)"),
    # ngspice reads both spellings as one device
    "repeated-in-another-case": ("vcm25 cm25 0 dc 2.5\nVCM25 cm25 0 dc 1.65\n",
                                 "expected one card for each shared source, found vcm25 (2)"),
    # ngspice joins a "+" continuation to the card before it, across a comment line too
    "continued": ("vcm25 cm25 0\n+ dc 2.5\n", "the vcm25 source card is continued"),
    "continued-after-comment": ("vcm25 cm25 0\n* split\n+ dc 2.5\n", "the vcm25 source card is continued"),
    "continued-after-blank-line": ("vcm25 cm25 0\n\n+ dc 2.5\n", "the vcm25 source card is continued"),
}


def source_card(text, fragment):
    """The one line of `text` that holds `fragment`, without its line ending."""
    card, = (line for line in text.splitlines() if fragment in line)
    return card


@pytest.mark.parametrize("edited", [False, True], ids=["unchanged", "edited"])
@pytest.mark.parametrize("before,after", SHARED_SOURCES, ids=SOURCE_IDS)
def test_last_sensitivity_source_without_a_newline_lands_on_its_own_line(
        tmp_path, monkeypatch, before, after, edited):
    """#2061: copied with the line ending it had, a shared source that ended the sensitivity deck
    unterminated took the next line of the Monte Carlo deck onto its own. Each refresh then
    replaced the joined line, so four of them removed the 2.5 V skew sources and receiver."""
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    source, deck = root / DIFF_DECK, root / DIFF_MC_DECK
    committed = deck.read_text()
    text = source.read_text()
    card = source_card(text, before)
    assert text.count(card + "\n") == 1
    source.write_text(text.replace(card + "\n", "") + (card.replace(before, after) if edited else card))
    own = [line for line in committed.splitlines() if line.split()[:1] and line.split()[0] not in SOURCE_IDS]
    assert len(own) == 29 and {"edp25", "edm25", "x25", ".param"} < {line.split()[0] for line in own}

    assert gen.main([]) == 0
    assert deck.read_text() == (committed.replace(before, after) if edited else committed)
    # What is the deck's own is still there line for line: its header, the skew and the instances.
    assert [line for line in deck.read_text().splitlines() if line in own] == own
    assert gen.main(["--check"]) == 0
    refreshed = tree_state(root)
    for _ in range(3):
        assert gen.main([]) == 0
    assert tree_state(root) == refreshed


def test_last_mismatch_deck_source_without_a_newline_is_refreshed_whole(tmp_path, monkeypatch):
    """The Monte Carlo deck's own copy may end it unterminated: it takes the whole shared line."""
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    deck = root / DIFF_MC_DECK
    committed = deck.read_text()
    card = "vcm25 cm25 0 dc 2.5"
    moved = committed.replace(card + "\n", "") + card
    deck.write_text(moved.replace(card, "vcm25 cm25 0 dc 1.65"))

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert deck.read_text() == moved + "\n"
    assert gen.main(["--check"]) == 0
    refreshed = tree_state(root)
    assert gen.main([]) == 0
    assert tree_state(root) == refreshed


@pytest.mark.parametrize("deck_rel", [DIFF_DECK, DIFF_MC_DECK])
def test_shared_source_is_found_in_any_letter_case(tmp_path, monkeypatch, deck_rel):
    """ngspice names a device without regard to case, so a respelled source is still the one card
    of its name: the sensitivity deck's spelling is the one both decks end up with."""
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    edited = root / deck_rel
    text = edited.read_text()
    assert text.count("vcm25 cm25 0 dc 2.5\n") == 1
    edited.write_text(text.replace("vcm25 cm25 0 dc 2.5\n", "VCM25 cm25 0 dc 2.5\n"))
    committed = (SIM / DIFF_MC_DECK).read_text()

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    spelled = "VCM25" if deck_rel == DIFF_DECK else "vcm25"
    assert (root / DIFF_MC_DECK).read_text() == committed.replace("vcm25 cm25 0 dc 2.5\n",
                                                                  f"{spelled} cm25 0 dc 2.5\n")
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
@pytest.mark.parametrize("deck_rel", [DIFF_DECK, DIFF_MC_DECK])
@pytest.mark.parametrize("how", sorted(DAMAGED_CARDS))
def test_shared_source_that_cannot_be_copied_stops_all_writes(
        tmp_path, monkeypatch, capsys, argv, deck_rel, how):
    """A shared source missing, declared twice or continued in either deck refuses the run."""
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    replacement, needle = DAMAGED_CARDS[how]
    deck = tmp_path / deck_rel
    text = deck.read_text()
    assert text.count("vcm25 cm25 0 dc 2.5\n") == 1
    deck.write_text(text.replace("vcm25 cm25 0 dc 2.5\n", replacement))
    # A target rendered before the campaign: it must not be rewritten either.
    (tmp_path / "se-receiver-dp-thresholds/testbench/tb.json").write_bytes(b"{}\n")

    assert_refused_before_any_write(tmp_path, argv, f"{deck_rel}: {needle}", capsys)
    assert (tmp_path / "se-receiver-dp-thresholds/testbench/tb.json").read_bytes() == b"{}\n"


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
@pytest.mark.parametrize("netlist", [
    "mc.json",
    f"../../{DIFF_DECK}",
    "../records/diff-tt-nominal.spice",
    "absent.spice",
    "",
    ["diff_receiver_mc_tb.spice"],
], ids=["the-campaign", "the-sensitivity-deck", "an-archived-deck", "absent", "empty", "not-a-string"])
def test_diff_mismatch_receiver_without_a_local_deck_is_refused(
        tmp_path, monkeypatch, capsys, argv, netlist):
    """The campaign's receiver must name the existing deck under its own testbench/ directory."""
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    spec = tmp_path / DIFF_MC_SPEC
    data = json.loads(spec.read_text())
    data["receivers"][0]["netlist"] = netlist
    spec.write_text(json.dumps(data))
    (tmp_path / "se-receiver-dp-thresholds/testbench/tb.json").write_bytes(b"{}\n")

    assert_refused_before_any_write(tmp_path, argv,
                                    f"{DIFF_MC_SPEC}: receiver 'diff' must stage an existing deck", capsys)
    assert (tmp_path / DIFF_DECK).read_text() == (SIM / DIFF_DECK).read_text()


@pytest.mark.parametrize("card", [
    "x9 vdd 0 dp dm rxd differential_receiver m=2",
    "x9 vdd 0 dp dm\n+ rxd differential_receiver",
    "x9 vdd 0 dp dm rxd differential_receiver\n* instance parameter\n+ m=2",
    "x9 vdd 0 dp dm rxd differential_receiver\n$ annotation\n+ alternate",
    "x9 vdd 0 dp dm rxd differential_receiver\n# annotation\n+ alternate",
    "x9 vdd 0 dp dm rxd differential_receiver\n  // annotation\n\n+ alternate",
    "x9 vdd 0 dp dm rxd other_cell",
])
def test_diff_pex_deck_rejects_a_card_it_cannot_reorder(card):
    with pytest.raises(ValueError, match="cannot reorder"):
        gen.diff_pex_deck(card + "\n", DIFF_PEX_SHIM, SCHEMATIC_PINS, PEX_PINS)


def test_diff_pex_deck_rejects_a_second_dut_include():
    with pytest.raises(ValueError, match="sensitivity deck must supply its DUT"):
        gen.diff_pex_deck('.inc "other.spice"\n', DIFF_PEX_SHIM, SCHEMATIC_PINS, PEX_PINS)


@pytest.mark.parametrize("path,pins", [
    (SIM.parent / DIFF_EXPORT, SCHEMATIC_PINS),
    (SIM / "diff-receiver-pex/testbench" / DIFF_PEX_SHIM, PEX_PINS),
])
def test_diff_receiver_pin_orders_match_the_netlists(path, pins):
    header = f".subckt {gen.DIFF_CELL} {' '.join(pins)}"
    assert header in path.read_text().splitlines()


def test_diff_pex_deck_follows_a_reordered_export_at_a_literal_include_path(tmp_path, monkeypatch):
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    source = root / DIFF_DECK
    request = source.with_name("tb.json")
    tb = json.loads(request.read_text())
    # Expansion would select the original export. The schematic runner opens the literal name.
    monkeypatch.setenv("RX_EXPORT", tb["include"][0])
    literal_export = source.with_name("${RX_EXPORT}")
    tb["include"] = [literal_export.name]
    request.write_text(json.dumps(tb))

    text = (tmp_path / DIFF_EXPORT).read_text()
    header = ".subckt differential_receiver VDD VSS DP DM RXD"
    assert header in text
    literal_export.write_text(text.replace(header, ".subckt differential_receiver VDD VSS DM DP RXD"))
    text = source.read_text()
    reordered, count = re.subn(r"^(x\S+ \S+ \S+) (\S+) (\S+)(?= \S+ differential_receiver$)",
                               r"\1 \3 \2", text, flags=re.MULTILINE)
    assert count == 3
    source.write_text(reordered)
    deck = root / DIFF_PEX_DECK
    original = deck.read_bytes()

    assert gen.main(["--check"]) == 0
    assert gen.main([]) == 0
    assert deck.read_bytes() == original


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
@pytest.mark.parametrize("before,after,message", [
    pytest.param(".subckt differential_receiver", ".subckt other_cell",
                 f"{DIFF_EXPORT}: expected .subckt differential_receiver with unique pins",
                 id="wrong-cell"),
    pytest.param("DP DM RXD", "DP DP RXD",
                 f"{DIFF_EXPORT}: expected .subckt differential_receiver with unique pins",
                 id="duplicate-pin"),
    pytest.param("DP DM RXD", "DP DN RXD", "DUT shim with pins", id="different-pin-set"),
    # Sorting whitespace-split tokens would put "(VDD" first and swap VDD onto DM.
    pytest.param("VDD VSS DP DM RXD", "(VDD DP DM RXD VSS)",
                 f"{DIFF_EXPORT}: unsupported .subckt pin syntax: (VDD VSS)",
                 id="punctuation"),
    pytest.param("VDD VSS DP DM RXD", "VDD VSS dm DM RXD",
                 f"{DIFF_EXPORT}: expected .subckt differential_receiver with unique pins",
                 id="case-collision"),
])
def test_diff_pex_bad_export_is_refused_before_any_write(
        tmp_path, monkeypatch, capsys, before, after, message, argv):
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    export = tmp_path / DIFF_EXPORT
    text = export.read_text()
    assert before in text
    export.write_text(text.replace(before, after))
    (root / "se-receiver-dp-thresholds/testbench/tb.json").write_bytes(b"{}\n")
    files = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    assert gen.main(argv) == 2
    assert message in capsys.readouterr().err
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == files


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
def test_diff_pex_missing_export_is_refused_before_any_write(tmp_path, monkeypatch, capsys, argv):
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    (tmp_path / DIFF_EXPORT).unlink()
    earlier = root / "se-receiver-dp-thresholds/testbench/tb.json"
    earlier.write_bytes(b"{}\n")
    assert gen.main(argv) == 2
    assert "which is not an existing file" in capsys.readouterr().err
    assert earlier.read_bytes() == b"{}\n"


def test_clean_rewrite_preserves_every_pex_request_and_deck(tmp_path, monkeypatch):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    requests = [tmp_path / bench / "testbench" / name
                for bench in PEX_BENCHES for name in ("tb.json", "tb-full.json")]
    files = requests + [pex_deck_path(tmp_path, lbl) for lbl in LINES]
    files += [tmp_path / DIFF_PEX_DECK, tmp_path / DIFF_MC_DECK]
    before = [(p.read_bytes(), p.stat().st_mtime_ns) for p in files]
    assert gen.main([]) == 0
    assert [(p.read_bytes(), p.stat().st_mtime_ns) for p in files] == before


def test_diff_pex_explicit_default_voltage_scale_preserves_requests(tmp_path, monkeypatch):
    tmp_path = copy_generator_tree(tmp_path)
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
    tmp_path = copy_generator_tree(tmp_path)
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
    tmp_path = copy_generator_tree(tmp_path)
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


def test_missing_threshold_request_is_recreated_on_rewrite(tmp_path, monkeypatch):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    request = tmp_path / "se-receiver-dp-thresholds/testbench/tb.json"
    original = request.read_bytes()
    request.unlink()

    with pytest.raises(FileNotFoundError) as exc:
        gen.main(["--check"])
    assert Path(exc.value.filename) == request
    assert gen.main([]) == 0
    assert request.read_bytes() == original


@pytest.mark.parametrize("lbl", LINES)
@pytest.mark.parametrize("filename", ["tb.json", "tb-full.json"])
@pytest.mark.parametrize("before,after", [
    (b"AT=0.8", b"AT=0.7"),
    (b"vin 0 3.0 0.001", b"vin 0 3.0 0.01"),
])
def test_pex_drift_is_reported_and_repaired(tmp_path, monkeypatch, capsys, lbl, filename, before, after):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    request = tmp_path / f"se-receiver-{lbl}-pex/testbench/{filename}"
    assert_drift_is_reported_and_repaired(tmp_path, request, before, after, capsys)


@pytest.mark.parametrize("lbl", LINES)
@pytest.mark.parametrize("before,after", [
    (b"vsup vdd 0 dc 3.3", b"vsup vdd 0 dc 3.0"),
    (b"vi vdd vddr dc 0", b"vi vdd vddr dc 0.1"),
    (b"vin in 0 dc 0", b"vin in 0 dc 1"),
    (b"v(vdd)/2", b"v(vdd)/3"),
])
def test_pex_deck_stimulus_drift_is_reported_and_repaired(tmp_path, monkeypatch, capsys, lbl, before, after):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = pex_deck_path(tmp_path, lbl)
    assert_drift_is_reported_and_repaired(tmp_path, deck, before, after, capsys)


MC_SPEC = "se-receiver-mismatch/testbench/mc.json"


@pytest.mark.parametrize("before,after", [
    (b"v(rxddp) FROM=0 TO=0.8", b"v(rxddp) FROM=0 TO=0.7"),
    (b"v(rxddm)=v(half) RISE=1", b"v(rxddm)=v(half) RISE=2"),
    (b"vin 0 3.0 0.001", b"vin 0 3.0 0.01"),
], ids=["dp-interval", "dm-crossing", "sweep-step"])
def test_mismatch_campaign_drift_is_reported_and_repaired(tmp_path, monkeypatch, capsys, before, after):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    spec = tmp_path / MC_SPEC
    assert_drift_is_reported_and_repaired(tmp_path, spec, before, after, capsys)


def test_clean_rewrite_leaves_the_mismatch_campaign_untouched(tmp_path, monkeypatch):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    spec = tmp_path / MC_SPEC
    before = spec.stat().st_mtime_ns
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    assert spec.stat().st_mtime_ns == before


def test_mismatch_campaign_follows_the_bench_and_keeps_its_own_settings(tmp_path, monkeypatch):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    spec = tmp_path / MC_SPEC
    old = json.loads(spec.read_text())
    cards = gen.probe_cards
    monkeypatch.setattr(gen, "ANALYSIS", {"kind": "dc", "args": "vin 0 3.0 0.002"})
    monkeypatch.setattr(gen, "probe_cards",
                        lambda rx: {**cards(rx), "vth_v": cards(rx)["vth_v"].replace("RISE=1", "RISE=2")})

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    now = json.loads(spec.read_text())
    assert [r["id"] for r in now["receivers"]] == [r["id"] for r in old["receivers"]]
    for was, is_ in zip(old["receivers"], now["receivers"]):
        assert is_["analysis"] == {"kind": "dc", "args": "vin 0 3.0 0.002"}
        assert list(is_["measure"]) == list(was["measure"])
        assert is_["measure"]["vth_v"]["spice"] == was["measure"]["vth_v"]["spice"].replace("RISE=1", "RISE=2")
        is_["analysis"], is_["measure"]["vth_v"] = was["analysis"], was["measure"]["vth_v"]
    assert now == old


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
def test_mismatch_campaign_without_a_leaf_receiver_is_refused(tmp_path, monkeypatch, capsys, argv):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    spec = tmp_path / MC_SPEC
    data = json.loads(spec.read_text())
    data["receivers"][1]["id"] = "other"
    spec.write_text(json.dumps(data))
    (tmp_path / "se-receiver-dp-thresholds/testbench/tb.json").write_text("{}\n")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    assert gen.main(argv) == 2
    assert "no receiver with id 'dm'" in capsys.readouterr().err
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
def test_missing_mismatch_campaign_is_refused_before_any_write(tmp_path, monkeypatch, capsys, argv):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    (tmp_path / MC_SPEC).unlink()
    earlier = tmp_path / "se-receiver-dp-thresholds/testbench/tb.json"
    earlier.write_bytes(b"{}\n")
    assert gen.main(argv) == 2
    assert f"{MC_SPEC} is missing" in capsys.readouterr().err
    assert earlier.read_bytes() == b"{}\n"


# ---- the differential mismatch campaign follows the sensitivity bench (#1949)

DIFF_MC_SPEC = "diff-receiver-mismatch/testbench/mc.json"


def test_diff_mismatch_campaign_shares_the_sensitivity_bench():
    """The committed differential campaign takes the bench's sweep and nine of its 18 probes."""
    tb = json.loads((SIM / "diff-receiver-sensitivity/testbench/tb.json").read_text())
    rcv, = json.loads((SIM / DIFF_MC_SPEC).read_text())["receivers"]
    assert rcv["id"] == "diff" and rcv["analysis"] == tb["analysis"]
    assert len(tb["measure"]) == 18 and len(rcv["measure"]) == 9
    assert set(rcv["measure"]) < set(tb["measure"])
    assert [m["spice"] for m in rcv["measure"].values()] == [tb["measure"][n]["spice"] for n in rcv["measure"]]


@pytest.mark.parametrize("before,after", [
    (b"vth_cm0p80_v WHEN v(rxd08)=v(half) CROSS=1", b"vth_cm0p80_v WHEN v(rxd08)=v(half) CROSS=2"),
    (b"rxd_p200_cm0p80_v FIND v(rxd08) AT=0.2", b"rxd_p200_cm0p80_v FIND v(rxd08) AT=0.19"),
    (b"rxd_m200_cm0p80_v FIND v(rxd08) AT=-0.2", b"rxd_m200_cm0p80_v FIND v(rxd08) AT=-0.21"),
    (b"vth_cm1p65_v WHEN v(rxd165)=v(half) CROSS=1", b"vth_cm1p65_v WHEN v(rxd165)=v(half) CROSS=2"),
    (b"rxd_p200_cm1p65_v FIND v(rxd165) AT=0.2", b"rxd_p200_cm1p65_v FIND v(rxd165) AT=0.19"),
    (b"rxd_m200_cm1p65_v FIND v(rxd165) AT=-0.2", b"rxd_m200_cm1p65_v FIND v(rxd165) AT=-0.21"),
    # the 2.5 V threshold read on the 1.65 V node: the binding corner's own measurement
    (b"vth_cm2p50_v WHEN v(rxd25)=v(half) CROSS=1", b"vth_cm2p50_v WHEN v(rxd165)=v(half) CROSS=1"),
    (b"rxd_p200_cm2p50_v FIND v(rxd25) AT=0.2", b"rxd_p200_cm2p50_v FIND v(rxd25) AT=0.19"),
    (b"rxd_m200_cm2p50_v FIND v(rxd25) AT=-0.2", b"rxd_m200_cm2p50_v FIND v(rxd25) AT=-0.21"),
    (b"vd -0.4 0.4 0.001", b"vd -0.4 0.4 0.002"),
], ids=["vth-cm0p80", "p200-cm0p80", "m200-cm0p80", "vth-cm1p65", "p200-cm1p65", "m200-cm1p65",
        "vth-cm2p50", "p200-cm2p50", "m200-cm2p50", "sweep-step"])
def test_diff_mismatch_campaign_drift_is_reported_and_repaired(tmp_path, monkeypatch, capsys, before, after):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    spec = tmp_path / DIFF_MC_SPEC
    assert_drift_is_reported_and_repaired(tmp_path, spec, before, after, capsys)


def test_clean_rewrite_leaves_the_diff_mismatch_campaign_untouched(tmp_path, monkeypatch):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    spec = tmp_path / DIFF_MC_SPEC
    before = spec.stat().st_mtime_ns
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    assert spec.stat().st_mtime_ns == before


def test_diff_mismatch_campaign_follows_the_bench_and_keeps_its_own_settings(tmp_path, monkeypatch):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    source = tmp_path / "diff-receiver-sensitivity/testbench/tb.json"
    tb = json.loads(source.read_text())
    tb["analysis"]["args"] = "vd -0.4 0.4 0.002"
    tb["measure"]["vth_cm2p50_v"]["spice"] = ".meas dc vth_cm2p50_v WHEN v(rxd25)=v(half) CROSS=2"
    # Probes the campaign does not select, changed or new, never reach it.
    tb["measure"]["isup_ua_cm0p80"]["spice"] = ".meas dc isup_ua_cm0p80 FIND i(vi08) AT=0.1"
    tb["measure"]["extra_v"] = {"spice": ".meas dc extra_v FIND v(rxd25) AT=0"}
    tb["checks"]["extra_v"] = {"min": 0.0}
    source.write_text(json.dumps(tb))
    spec = tmp_path / DIFF_MC_SPEC
    old = json.loads(spec.read_text())

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    now = json.loads(spec.read_text())
    (was,), (is_,) = old["receivers"], now["receivers"]
    assert is_["analysis"] == tb["analysis"]
    assert list(is_["measure"]) == list(was["measure"])
    assert not {"isup_ua_cm0p80", "extra_v"} & set(is_["measure"])
    assert is_["measure"]["vth_cm2p50_v"]["spice"] == tb["measure"]["vth_cm2p50_v"]["spice"]
    is_["analysis"], is_["measure"]["vth_cm2p50_v"] = was["analysis"], was["measure"]["vth_cm2p50_v"]
    assert now == old


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
def test_diff_mismatch_campaign_without_the_receiver_is_refused(tmp_path, monkeypatch, capsys, argv):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    spec = tmp_path / DIFF_MC_SPEC
    data = json.loads(spec.read_text())
    data["receivers"][0]["id"] = "other"
    spec.write_text(json.dumps(data))
    (tmp_path / "se-receiver-dp-thresholds/testbench/tb.json").write_text("{}\n")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    assert gen.main(argv) == 2
    assert f"{DIFF_MC_SPEC}: no receiver with id 'diff'" in capsys.readouterr().err
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
def test_missing_diff_mismatch_campaign_is_refused_before_any_write(tmp_path, monkeypatch, capsys, argv):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    (tmp_path / DIFF_MC_SPEC).unlink()
    earlier = tmp_path / "se-receiver-dp-thresholds/testbench/tb.json"
    earlier.write_bytes(b"{}\n")
    assert gen.main(argv) == 2
    assert f"{DIFF_MC_SPEC} is missing" in capsys.readouterr().err
    assert earlier.read_bytes() == b"{}\n"


# ---- one checked probe lookup feeds both differential PEX requests and the campaign (#2019)

DIFF_TB = "diff-receiver-sensitivity/testbench/tb.json"
DIFF_PROBES = list(json.loads((SIM / DIFF_TB).read_text())["measure"])
DIFF_PEX_REQUESTS = [f"diff-receiver-pex/testbench/{name}" for name in ("tb.json", "tb-full.json")]


def tree_state(root):
    """Every file under `root`, with its bytes and modification time."""
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
@pytest.mark.parametrize("malformed", [
    pytest.param(lambda probe: "invalid", id="not-an-object"),
    pytest.param(lambda probe: {"expr": "vecmax(v(rxd165))"}, id="expr-only"),
    pytest.param(lambda probe: {**probe, "spice": 42}, id="non-string-spice"),
    pytest.param(lambda probe: {**probe, "spice": ""}, id="empty-spice"),
    pytest.param(lambda probe: {**probe, "spice": " \t\n"}, id="whitespace-spice"),
    # The schematic runner measures `expr` whenever the key is present, so with both forms one
    # name would mean the `expr` on the schematic bench and the `spice` everywhere else.
    pytest.param(lambda probe: {**probe, "expr": "vecmax(v(rxd165))"}, id="expr-overrides-spice"),
    pytest.param(lambda probe: {**probe, "expr": ""}, id="empty-expr-overrides-spice"),
])
def test_malformed_sensitivity_probe_is_refused_before_any_write(tmp_path, monkeypatch, capsys, malformed, argv):
    """Each of the 18 probes, whether or not the campaign selects it, must be a `spice`-only one."""
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    definition = root / DIFF_TB
    tb = json.loads(definition.read_text())
    assert list(tb["measure"]) == DIFF_PROBES and len(DIFF_PROBES) == 18
    # Another output is stale, so a refresh that got as far as writing would rewrite it.
    (root / "se-receiver-dp-thresholds/testbench/tb.json").write_bytes(b"{}\n")

    for name, probe in tb["measure"].items():
        definition.write_text(json.dumps({**tb, "measure": {**tb["measure"], name: malformed(probe)}}))
        before = tree_state(tmp_path)
        assert gen.main(argv) == 2, name
        err = capsys.readouterr().err
        assert f"selects measurement {name!r}" in err and "spice" in err and "expr" in err
        assert str(definition) in err
        assert tree_state(tmp_path) == before, name


@pytest.mark.parametrize("name", DIFF_PROBES)
def test_sensitivity_probe_edit_reaches_both_pex_requests_and_only_a_campaign_that_selects_it(
        tmp_path, monkeypatch, capsys, name):
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    definition = root / DIFF_TB
    tb = json.loads(definition.read_text())
    edited = tb["measure"][name]["spice"] + " $ edited"
    tb["measure"][name]["spice"] = edited
    definition.write_text(json.dumps(tb))
    requests = [root / rel for rel in DIFF_PEX_REQUESTS]
    campaign = root / DIFF_MC_SPEC
    expected = [json.loads(request.read_text()) for request in requests]
    for request in expected:  # The edited card keeps its place, unit and limits.
        card, = (card for card in request["measurements"] if card["name"] == name)
        card["spice"] = edited
    spec = json.loads(campaign.read_text())
    rcv, = spec["receivers"]
    selected = name in rcv["measure"]
    if selected:
        rcv["measure"][name]["spice"] = edited
    untouched = (campaign.read_bytes(), campaign.stat().st_mtime_ns)

    assert gen.main(["--check"]) == 1
    stale = DIFF_PEX_REQUESTS + ([DIFF_MC_SPEC] if selected else [])
    assert capsys.readouterr().err.splitlines()[1:] == [f"  sim/{rel}" for rel in stale]
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    assert [json.loads(request.read_text()) for request in requests] == expected
    assert json.loads(campaign.read_text()) == spec
    if not selected:
        assert (campaign.read_bytes(), campaign.stat().st_mtime_ns) == untouched


def repoint(request, netlist):
    data = json.loads(request.read_text())
    data["netlist"] = netlist
    request.write_text(json.dumps(data, indent=2) + "\n")


@pytest.mark.parametrize("rel", [SE_DP_PEX_DECK, DIFF_PEX_DECK])
def test_pex_header_and_include_must_come_from_one_read(tmp_path, monkeypatch, capsys, rel):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = tmp_path / rel
    full = deck.with_name("full.spice")
    repoint(deck.with_name("tb-full.json"), full.name)

    # The first version has only the ownership header. A second read would see
    # the rest of the original deck, including the DUT include but no header.
    header, rest = deck.read_bytes().split(b"\n", 1)
    full.write_bytes(header + b"\n")
    opened = track_opens(monkeypatch, {full}, rest)

    assert gen.main([]) == 2
    assert "must have a single .include" in capsys.readouterr().err
    assert opened == [full]


@pytest.mark.parametrize("rel", [SE_DP_PEX_DECK, DIFF_PEX_DECK])
@pytest.mark.parametrize("spelling", ["${DECK}", "./{name}", "{absolute}"])
def test_pex_deck_is_the_file_the_runner_opens(tmp_path, monkeypatch, rel, spelling):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = tmp_path / rel
    original = deck.read_bytes()
    monkeypatch.setenv("DECK", deck.name)
    # Only the full request is respelled: both name the one deck.
    netlist = spelling.replace("{name}", deck.name).replace("{absolute}", str(deck))
    repoint(deck.parent / "tb-full.json", netlist)
    deck.write_bytes(original.replace(b"v(vdd)/2", b"v(vdd)/3"))
    before = sorted(deck.parent.iterdir())

    bench = deck.parent.parent.name
    assert [path for path, _ in gen.targets()
            if path.startswith(f"{bench}/") and path.endswith(".spice")] == [rel]
    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert deck.read_bytes() == original
    assert sorted(deck.parent.iterdir()) == before


@pytest.mark.parametrize("rel,shim", [
    (SE_DP_PEX_DECK, "se_receiver_dp_pex_dut.spice"),
    (DIFF_PEX_DECK, DIFF_PEX_SHIM),
])
@pytest.mark.parametrize("netlist", [
    "${UNSET_DECK}",
    "missing.spice",
    "../../se-receiver-dm-pex/testbench/se_rx_dm_pex_tb.spice",
    "../netlist-snapshots/frozen.spice",
    "{shim}",
    "tb.json",
])
def test_pex_deck_bad_destination_is_refused_before_any_write(tmp_path, monkeypatch, capsys, rel, shim, netlist):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    monkeypatch.delenv("UNSET_DECK", raising=False)
    deck = tmp_path / rel
    snapshots = deck.parent.parent / "netlist-snapshots"
    snapshots.mkdir(exist_ok=True)
    # A snapshot carries the deck's own title line, so location must rule it out.
    shutil.copy(deck, snapshots / "frozen.spice")
    netlist = netlist.replace("{shim}", shim)
    repoint(deck.parent / "tb-full.json", netlist)
    # A stale earlier target shows that nothing at all is rewritten.
    (tmp_path / "se-receiver-dp-thresholds/testbench/tb.json").write_text("{}\n")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    for argv in ([], ["--check"]):
        assert gen.main(argv) == 2
        assert repr(netlist) in capsys.readouterr().err
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


def assert_both_requests_stage_the_shim(deck, shim, tmp_path):
    """Both requests stage the validated deck and `shim`, every DUT instance wired to its pins."""
    header = next(line for line in shim.read_text().splitlines() if line.startswith(".subckt"))
    cell, *pins = header.split()[1:]
    for name in ("tb.json", "tb-full.json"):
        _, staged_deck, includes, _ = pex_runner.stage_inputs(
            deck.parent / name, tmp_path / "stage" / name, tmp_path)
        assert [p.read_bytes() for p in includes] == [shim.read_bytes()]
        instances = [line.split() for line in staged_deck.read_text().splitlines()
                     if line.split()[-1:] == [cell]]
        assert instances and all(len(card[1:-1]) == len(pins) for card in instances)


PEX_DECKS = {
    "dp": (SE_DP_PEX_DECK, "se_receiver_dp_pex_dut.spice"),
    "dm": ("se-receiver-dm-pex/testbench/se_rx_dm_pex_tb.spice", "se_receiver_dm_pex_dut.spice"),
    "diff": (DIFF_PEX_DECK, DIFF_PEX_SHIM),
}


def test_shared_pex_decks_are_validated_once_per_invocation(monkeypatch):
    """Each deck and the shim it includes are read exactly once per invocation."""
    watched = set()
    for rel, shim in PEX_DECKS.values():
        watched |= {SIM / rel, (SIM / rel).with_name(shim)}
    opened = track_opens(monkeypatch, watched)

    for _ in range(2):
        opened.clear()
        list(gen.targets())
        assert sorted(opened) == sorted(watched)


@pytest.mark.parametrize("rel", [SE_DP_PEX_DECK, DIFF_PEX_DECK])
def test_pex_deck_alias_requires_its_own_relative_include(tmp_path, monkeypatch, capsys, rel):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = tmp_path / rel
    alias = deck.parent / "nested" / deck.name
    alias.parent.mkdir()
    alias.symlink_to(deck)
    repoint(deck.with_name("tb-full.json"), alias.relative_to(deck.parent).as_posix())

    assert gen.main([]) == 2
    assert f"{alias} must have a single .include" in capsys.readouterr().err


@pytest.mark.parametrize("lbl", PEX_DECKS)
@pytest.mark.parametrize("arrangement", [
    "full-deck-nested", "short-deck-nested", "shim-nested", "deck-symlinked",
    "directory-symlinked"])
def test_pex_refresh_keeps_a_working_dut_include(tmp_path, monkeypatch, lbl, arrangement):
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    rel, shim_name = PEX_DECKS[lbl]
    deck = root / rel
    shim = deck.parent / shim_name
    declared = f'.include "{shim.name}"'
    edited = deck
    if arrangement.endswith("deck-nested"):
        edited = deck.parent / "full" / deck.name
        edited.parent.mkdir()
        edited.write_text(deck.read_text().replace(declared, f'.include "../{shim.name}"'))
        repoint(deck.parent / ("tb-full.json" if arrangement.startswith("full") else "tb.json"),
                f"full/{deck.name}")
    elif arrangement == "shim-nested":
        moved = deck.parent / "dut" / shim.name
        moved.parent.mkdir()
        shim = shim.rename(moved)
        deck.write_text(deck.read_text().replace(declared, f'.include "dut/{shim.name}"'))
    elif arrangement == "directory-symlinked":
        # The working include climbs from the link's target, not from the link's name.
        edited = deck.parent / "decks/full" / deck.name
        edited.parent.mkdir(parents=True)
        edited.write_text(deck.read_text().replace(declared, f'.include "../../{shim.name}"'))
        (deck.parent / "full").symlink_to(edited.parent, target_is_directory=True)
        repoint(deck.parent / "tb-full.json", f"full/{deck.name}")
    else:
        target = deck.parent.parent / "sources" / deck.name
        target.parent.mkdir()
        deck.rename(target)
        deck.symlink_to(target)
    original = edited.read_bytes()
    stale = original.replace(b"v(vdd)/2", b"v(vdd)/3")
    assert stale != original
    edited.write_bytes(stale)

    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    assert edited.read_bytes() == original
    assert_both_requests_stage_the_shim(deck, shim, tmp_path)


@pytest.mark.parametrize("renamed_deck", [False, True])
def test_diff_pex_stimulus_refresh_keeps_the_staged_dut(tmp_path, monkeypatch, renamed_deck):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = tmp_path / DIFF_PEX_DECK
    old_shim = deck.parent / DIFF_PEX_SHIM
    shim = old_shim.rename(deck.parent / "renamed_dut.spice")
    old_shim.write_bytes(b"placeholder\n")
    if renamed_deck:
        deck = deck.rename(deck.parent / "renamed_tb.spice")
        for name in ("tb.json", "tb-full.json"):
            repoint(deck.parent / name, deck.name)
    deck.write_text(deck.read_text().replace(DIFF_PEX_SHIM + '"', shim.name + '"')
                    .replace("v(vdd)/2", "v(vdd)/3"))
    assert_both_requests_stage_the_shim(deck, shim, tmp_path)

    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    assert "v(vdd)/3" not in deck.read_text()
    shutil.rmtree(tmp_path / "stage")
    assert_both_requests_stage_the_shim(deck, shim, tmp_path)


@pytest.mark.parametrize("include", [
    "",
    '.include "missing/differential_receiver_pex_dut.spice"',
    '.include "diff_receiver_pex_tb.spice"',
    '.include "../../../design/netlist/differential_receiver.spice"',
    '.include "differential_receiver_pex_dut.spice"\n.include "differential_receiver_pex_dut.spice"',
])
def test_diff_pex_deck_without_a_working_dut_include_is_refused(tmp_path, monkeypatch, capsys, include):
    root = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", root)
    deck = root / DIFF_PEX_DECK
    deck.write_text(deck.read_text().replace(f'.include "{DIFF_PEX_SHIM}"', include))
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    for argv in ([], ["--check"]):
        assert gen.main(argv) == 2
        assert "diff" in capsys.readouterr().err
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("include", [
    "",
    '.include "missing/se_receiver_dp_pex_dut.spice"',
    '.include "se_rx_dp_pex_tb.spice"',
    '.include "se_receiver_dp_pex_dut.spice"\n.include "se_receiver_dp_pex_dut.spice"',
])
def test_pex_deck_without_a_working_dut_include_is_refused(tmp_path, monkeypatch, capsys, include):
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = pex_deck_path(tmp_path, "dp")
    deck.write_text(deck.read_text().replace('.include "se_receiver_dp_pex_dut.spice"', include))
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    for argv in ([], ["--check"]):
        assert gen.main(argv) == 2
        assert ".include" in capsys.readouterr().err
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("lbl", LINES)
def test_legacy_45_report_is_not_a_225_variant_record(lbl):
    probs = rs.evaluate(report(), RES.points(), rs.resolve_tb(tb_of(lbl), "resistor-sets"))[1]
    assert any("missing from report" in p for p in probs)


# ---- one pin map wires every single-ended deck (#1956), checked on the circuit each runner
# assembles from its own request (#2081): the threshold run above, Monte Carlo and PEX below


@pytest.mark.parametrize("lbl", LINES)
def test_monte_carlo_campaigns_wire_their_own_receiver_from_the_pin_map(lbl):
    """What `run_mismatch.py` submits for a receiver: the deck and include its `mc.json` entry
    names, assembled as the runner does, the control from the nominal deck's one read. Each
    body carries one DUT instance, the pin map with only the output node moved, on the one
    subcircuit it declares, whose pins are the map's keys in order."""
    p = gen.params(lbl)
    nets = {**p["nets"], p["rxout"]: p["rxdd"]}
    exp = SIM / gen.MC_BENCH
    spec, _ = mm.load_spec_with_bytes(exp)
    (rcv,) = (r for r in spec["receivers"] if r["id"] == lbl)
    nominals: dict[tuple[str, ...], str] = {}
    for control in (False, True):
        body = mm.build_body(exp, rcv, control, nominals).decode()
        assert xrx_lines(body) == [f"xrx {' '.join(nets.values())} {p['cell']}"]
        assert subckt_headers(body) == [[".subckt", p["cell"], *nets]]


def test_a_renamed_supply_node_in_the_pin_map_reaches_all_six_decks(tmp_path, monkeypatch):
    """No deck keeps a positional copy of the wiring: a node renamed in the map is renamed
    on the instance line of every deck, and nothing else in a deck moves."""
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    # every deck the generator renders for the two receivers: threshold, Monte Carlo and PEX
    decks = [tmp_path / rel for rel, _ in gen.targets()
             if rel.startswith("se-receiver-") and rel.endswith(".spice")]
    assert len(set(decks)) == len(decks) == 6
    original = gen.params
    monkeypatch.setattr(gen, "params", lambda leaf: {**original(leaf), "nets": {**original(leaf)["nets"], "VDD": "vdda"}})
    before = [deck.read_bytes() for deck in decks]

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    for deck, was in zip(decks, before):
        now = deck.read_bytes()
        (old,), (new,) = xrx_lines(was.decode()), xrx_lines(now.decode())
        assert " vddr " in old and " vdda " in new and "vddr" not in new
        assert now.replace(new.encode(), old.encode()) == was


WRONG_ORDERS = [order for order in permutations(range(4)) if order != (0, 1, 2, 3)]


@pytest.mark.parametrize("lbl", LINES)
def test_pex_shim_in_a_wrong_pin_order_is_refused_before_any_write(tmp_path, monkeypatch, capsys, lbl):
    """Every other permutation of the shim's pins puts some net on the wrong pin for both
    legs, so refresh and `--check` each stop before writing; the deck's own order is one of
    them. One scratch tree serves all 23 orders, its files compared after every run."""
    assert len(WRONG_ORDERS) == 23
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    cell = f"se_receiver_{lbl}"
    pins = sorted(gen.params(lbl)["nets"])
    shim = pex_deck_path(tmp_path, lbl).with_name(f"{cell}_pex_dut.spice")
    declaration = f".subckt {cell} "
    original = shim.read_text()
    assert declaration + " ".join(pins) in original
    (tmp_path / "se-receiver-dp-thresholds/testbench/tb.json").write_text("{}\n")
    unwritten = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    for order in WRONG_ORDERS:
        shim.write_text(original.replace(declaration + " ".join(pins),
                                         declaration + " ".join(pins[i] for i in order)))
        expected = {**unwritten, shim: shim.read_bytes()}
        for mode, argv in (("refresh", []), ("--check", ["--check"])):
            case = f"{cell} shim in pin order {''.join(map(str, order))}, {mode}"
            assert gen.main(argv) == 2, case
            assert f"{shim.name}, a {cell} DUT shim with pins {' '.join(pins)}" in capsys.readouterr().err, case
            assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == expected, case


@pytest.mark.parametrize("lbl", LINES)
def test_bad_shim_reachable_only_through_the_full_request_is_refused(tmp_path, monkeypatch, capsys, lbl):
    """A swapped shim beside a deck only the full request names is refused, although the
    short request's deck and shim are fine."""
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    deck = pex_deck_path(tmp_path, lbl)
    cell = f"se_receiver_{lbl}"
    pins = sorted(gen.params(lbl)["nets"])
    nested = deck.parent / "full"
    nested.mkdir()
    shutil.copy(deck, nested / deck.name)
    shim = nested / f"{cell}_pex_dut.spice"
    shutil.copy(deck.with_name(shim.name), shim)
    declaration = f".subckt {cell} "
    shim.write_text(shim.read_text().replace(declaration + " ".join(pins),
                                             declaration + f"{pins[1]} {pins[0]} {pins[2]} {pins[3]}"))
    assert gen.main(["--check"]) == 0
    repoint(deck.with_name("tb-full.json"), f"full/{deck.name}")
    (tmp_path / "se-receiver-dp-thresholds/testbench/tb.json").write_text("{}\n")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    for argv in ([], ["--check"]):
        assert gen.main(argv) == 2
        assert (f"{nested / deck.name} must have a single .include that resolves to {shim.name}, "
                f"a {cell} DUT shim with pins {' '.join(pins)}") in capsys.readouterr().err
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("lbl", LINES)
def test_both_pex_requests_stage_the_deck_wired_in_the_shims_pin_order(lbl, tmp_path):
    """What `klt pex` opens: one deck whose instance line is the pin map in the staged
    shim's declared order, so the schematic and extracted legs connect the same nets."""
    p = gen.params(lbl)
    nets = p["nets"]
    deck = pex_deck_path(SIM, lbl)
    for name in ("tb.json", "tb-full.json"):
        _, staged_deck, includes, _ = pex_runner.stage_inputs(
            deck.with_name(name), tmp_path / "stage" / name, REPO)
        (staged_shim,) = includes
        pins = gen.declared_pins(staged_shim, p["cell"])
        assert pins == sorted(nets)
        assert xrx_lines(staged_deck.read_text()) == [f"xrx {' '.join(nets[pin] for pin in pins)} {p['cell']}"]


# ---- the differential mismatch deck follows the sensitivity deck (#2041)


def test_diff_mismatch_deck_shares_exactly_the_sensitivity_stimulus():
    """The committed decks agree on the six shared sources and on nothing else, so a seventh
    identical card cannot be added to both by hand without joining `DIFF_MC_SOURCES`."""
    stimulus = (SIM / DIFF_DECK).read_text()
    deck = (SIM / DIFF_MC_DECK).read_text()
    assert set(gen.DIFF_MC_SOURCES) == {"vsup", "vd", "ehalf", "vcm08", "vcm165", "vcm25"}
    shared = {line.split()[0].lower() for line in stimulus.splitlines()
              if line.strip() and not line.lstrip().startswith("*") and line in deck.splitlines()}
    assert shared == set(gen.DIFF_MC_SOURCES)
    s_lines, d_lines = stimulus.splitlines(), deck.splitlines()
    # neither deck continues a card, so each source below is a one-line card
    assert not any(line.lstrip().startswith("+") for line in s_lines + d_lines)
    for name in gen.DIFF_MC_SOURCES:
        # each deck declares the source once, as the same card
        s_card, = (line for line in s_lines if line.split()[:1] == [name])
        d_card, = (line for line in d_lines if line.split()[:1] == [name])
        assert s_card == d_card
    assert "vcm25 cm25 0 dc 2.5" in d_lines
    # what stays the Monte Carlo deck's own: header, direct VDD wiring, split skew, the control
    assert deck.startswith("* diff-receiver-mismatch -- ") and ".param skew_v=0\n" in deck
    assert "vi25" not in deck and "x25 vdd 0 dp25 dm25 rxd25 differential_receiver\n" in deck
    assert "edp25 dp25 0 vol='v(cm25)+v(vd)/2+skew_v/2'" in deck
    assert "edm25 dm25 0 vol='v(cm25)-v(vd)/2-skew_v/2'" in deck


def test_diff_mismatch_runner_stages_the_refreshed_deck(tmp_path, monkeypatch):
    """What `run_mismatch.py` reads: the deck beside the campaign, as the refresh left it, for
    the nominal campaign and, with the 0.25 V skew still applied exactly once, the control."""
    tmp_path = copy_generator_tree(tmp_path)
    monkeypatch.setattr(gen, "SIM", tmp_path)
    source = tmp_path / DIFF_DECK
    source.write_text(source.read_text().replace("vcm25 cm25 0 dc 2.5", "vcm25 cm25 0 dc 1.65"))
    assert gen.main([]) == 0
    exp = tmp_path / "diff-receiver-mismatch"
    rcv, = mm.load_spec(exp)["receivers"]
    assert rcv["netlist"] == Path(DIFF_MC_DECK).name
    for control in (False, True):
        body = mm.build_body(exp, rcv, control, {}).decode()
        assert "vcm25 cm25 0 dc 1.65\n" in body and "vcm25 cm25 0 dc 2.5\n" not in body
        assert f".param skew_v={0.25 if control else 0}\n" in body
        assert body.count("+skew_v/2") == body.count("-skew_v/2") == 3
        assert "x25 vdd 0 dp25 dm25 rxd25 differential_receiver\n" in body
