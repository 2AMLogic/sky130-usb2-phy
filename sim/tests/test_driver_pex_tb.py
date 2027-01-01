"""The FS driver's post-layout request and decks, and its mismatch campaign, follow the schematic benches."""

import copy
import json
import os
import re
import shutil
from pathlib import Path

import pytest

import make_driver_pex_tb as gen
from conftest import track_opens

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("sim/driver-signal-quality/testbench/driver_tb.spice")
DEFINITION = SOURCE.with_name("tb.json")
DECK = Path("sim/diff-driver-pex/testbench/driver_sq_pex_tb.spice")
REQUEST = DECK.with_name("tb-sq.json")
EXPORT = Path("design/netlist/differential_driver.spice")
SHIM = DECK.with_name("differential_driver_pex_dut.spice")
STATIC_SOURCE = Path("sim/driver-static/testbench/driver_static_tb.spice")
STATIC_DECK = Path("sim/diff-driver-pex/testbench/driver_static_pex_tb.spice")
STATIC_REQUEST = STATIC_DECK.with_name("tb-static.json")
CAMPAIGN = Path("sim/driver-matching-mismatch/testbench/mc.json")
CAMPAIGN_DECK = CAMPAIGN.with_name("driver_mc_tb.spice")
OUTPUTS = (CAMPAIGN, CAMPAIGN_DECK, REQUEST, DECK, STATIC_REQUEST, STATIC_DECK)
# One edit to each field the campaign shares with the signal-quality bench: a receiver, its
# probe (None for its analysis), and the text replaced in that field.
CAMPAIGN_DRIFT = [
    ("match", None, "20p", "10p"),
    ("match", "trise_dp_ns", "VAL=0.9", "VAL=0.8"),
    ("match", "tfall_dp_ns", "VAL=0.1", "VAL=0.2"),
    ("match", "trise_dm_ns", "TRIG v(dmn)", "TRIG v(dpn)"),
    ("match", "tfall_dm_ns", "TARG v(dmn)", "TARG v(dpn)"),
    ("match", "trf_dp_ratio", "tfall_dp_ns", "tfall_dm_ns"),
    ("match", "trf_dm_ratio", "trise_dm_ns", "trise_dp_ns"),
    ("match", "trf_x1_ratio", "trise_dp_ns/tfall_dm_ns", "tfall_dm_ns/trise_dp_ns"),
    ("match", "trf_x2_ratio", "tfall_dp_ns", "tfall_dm_ns"),
    ("xover", None, "300n", "200n"),
    ("xover", "vcross_rise_v", "FIND v(dp)", "FIND v(dm)"),
    # #1957: with this edit alone, all eight crossover requests measured the rising edge twice.
    ("xover", "vcross_fall_v", "FALL=1", "RISE=1"),
]
# One edit to each stimulus card the campaign's deck shares with the signal-quality deck.
STIMULUS_EDITS = [
    (b"vsup vdd 0 dc 3.3", b"vsup vdd 0 dc 3.4"),
    (b"vctl ctl 0 pulse(0 1 100n 0.5n 0.5n 100n 400n)", b"vctl ctl 0 pulse(0 1 100n 1n 1n 100n 400n)"),
    (b"btxdp txdp 0 v='v(vdd)*v(ctl)'", b"btxdp txdp 0 v='v(vdd)*(1-v(ctl))'"),
    (b"btxdm txdm 0 v='v(vdd)*(1-v(ctl))'", b"btxdm txdm 0 v='v(vdd)*v(ctl)'"),
    (b"xa vdd 0 txdp txdm vdd vdd dp dm differential_driver",
     b"xa vdd 0 txdm txdp vdd vdd dp dm differential_driver"),
    (b"cdp dp 0 50p", b"cdp dp 0 55p"),
    # #2029: with this edit alone, the post-layout deck took 55 pF and all 16 mismatch decks kept 50 pF.
    (b"cdm dm 0 50p", b"cdm dm 0 55p"),
    (b"bdpn dpn 0 v='v(dp)/v(vdd)'", b"bdpn dpn 0 v='v(dp)/3.3'"),
    (b"bdmn dmn 0 v='v(dm)/v(vdd)'", b"bdmn dmn 0 v='v(dm)/3.3'"),
]
STIMULUS_IDS = [old.split()[0].decode() for old, _ in STIMULUS_EDITS]


def card_names(deck):
    """The names of a deck's circuit cards, in deck order."""
    return [line.split()[0] for line in deck.splitlines()
            if line.strip() and not line.lstrip().startswith(("*", "."))]


STATIC_CARDS = card_names((ROOT / STATIC_DECK).read_text())


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    for bench in ("driver-signal-quality", "driver-static", "diff-driver-pex"):
        shutil.copytree(ROOT / "sim" / bench / "testbench", tmp_path / "sim" / bench / "testbench")
    # The campaign file and the deck it names are all the generator reads of its bench.
    for path in (EXPORT, CAMPAIGN, CAMPAIGN_DECK):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, tmp_path / path)
    monkeypatch.setattr(gen, "SIM", tmp_path / "sim")
    return tmp_path


def edit(path, old, new):
    data = path.read_bytes()
    assert data.count(old) == 1
    path.write_bytes(data.replace(old, new))


def output_state(outputs):
    return [(path.read_bytes(), path.stat().st_mtime_ns) for path in outputs]


def drift(campaign, receiver, name, old, new):
    """Replace `old` in one receiver's analysis (`name` None) or probe expression, keeping the layout."""
    spec = json.loads(campaign.read_text())
    rcv, = (rcv for rcv in spec["receivers"] if rcv["id"] == receiver)
    field, key = (rcv["analysis"], "args") if name is None else (rcv["measure"][name], "spice")
    assert field[key].count(old) == 1
    field[key] = field[key].replace(old, new)
    campaign.write_text(json.dumps(spec, indent=2) + "\n")


def retarget(campaign, receivers, **inputs):
    """Point the named receivers' `netlist` or `include` elsewhere (None drops the key), keeping the layout."""
    spec = json.loads(campaign.read_text())
    for rcv in spec["receivers"]:
        if rcv["id"] in receivers:
            for key, value in inputs.items():
                del rcv[key]
                if value is not None:
                    rcv[key] = value
    campaign.write_text(json.dumps(spec, indent=2) + "\n")


def make_every_output_stale(scratch):
    """Leave every file a refresh writes stale, so that a refresh that got as far as writing shows."""
    drift(scratch / CAMPAIGN, "xover", "vcross_fall_v", "FALL=1", "RISE=1")
    edit(scratch / CAMPAIGN_DECK, b"cdp dp 0 50p", b"cdp dp 0 51p")
    edit(scratch / REQUEST, b"CROSS=LAST", b"CROSS=9")
    edit(scratch / DECK, b"cdp dp 0 50p", b"cdp dp 0 51p")
    edit(scratch / STATIC_DECK, b"vlf lf 0 dc 0.3", b"vlf lf 0 dc 0.31")


def deselect(request, names):
    """Drop the probes `names` from the post-layout request's selection; return what it now holds."""
    own = json.loads(request.read_text())
    own["measurements"] = [card for card in own["measurements"] if card["name"] not in names]
    request.write_text(json.dumps(own, indent=2) + "\n")
    return own


def card(data, name):
    """The one line of `data` whose first token is the card name `name`."""
    lines = [line for line in data.splitlines(keepends=True) if line.split()[:1] == [name.encode()]]
    assert len(lines) == 1, name
    return lines[0]


def renamed(line):
    """The card line with its name extended, keeping its nodes and value."""
    name = line.split()[0]
    return line.replace(name, name + b"-renamed", 1)


def test_check_catches_a_pex_only_edit_and_refresh_restores_it(scratch, capsys):
    edit(scratch / DECK, b"cdp dp 0 50p", b"cdp dp 0 51p")

    assert gen.main(["--check"]) == 1
    assert str(DECK) in capsys.readouterr().err
    assert gen.main([]) == 0
    assert (scratch / DECK).read_bytes() == (ROOT / DECK).read_bytes()


def test_schematic_edit_reaches_exactly_one_load_card(scratch):
    edit(scratch / SOURCE, b"cdp dp 0 50p", b"cdp dp 0 51p")

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert (scratch / DECK).read_bytes() == (ROOT / DECK).read_bytes().replace(
        b"cdp dp 0 50p", b"cdp dp 0 51p")
    assert gen.main(["--check"]) == 0


def test_check_preserves_comments_and_whitespace_after_dut_include(scratch):
    edit(scratch / DECK, b'.include "differential_driver_pex_dut.spice"',
         b"  .InC 'differential_driver_pex_dut.spice'\n \t* keep this comment\n \t")

    assert gen.main(["--check"]) == 0


def test_reordered_schematic_include_preserves_pex_wiring(scratch, monkeypatch):
    source = scratch / SOURCE
    request = source.with_name("tb.json")
    tb = json.loads(request.read_text())
    # The schematic runner opens this filename literally, even when the variable is set.
    monkeypatch.setenv("DRIVER_EXPORT", tb["include"][0])
    export = source.with_name("${DRIVER_EXPORT}")
    shutil.copyfile(scratch / EXPORT, export)
    edit(export, b" OE DP DM\n", b" OE DM DP\n")
    tb["include"] = [export.name]
    request.write_text(json.dumps(tb))
    edit(source, b" dp dm differential_driver", b" dm dp differential_driver")
    edit(source, b" xb_dp xb_dm ", b" xb_dm xb_dp ")
    edit(source, b" xc_dp xc_dm ", b" xc_dm xc_dp ")

    opened = track_opens(monkeypatch, {request})
    assert gen.main(["--check"]) == 0
    assert opened == [request]
    assert gen.main([]) == 0
    assert (scratch / DECK).read_bytes() == (ROOT / DECK).read_bytes()


def swapped_static_deck():
    """Swap the first two nets (DM and DP) on every static driver instance."""
    swapped, count = re.subn(rb"^(x\S+) (\S+) (\S+) ", rb"\1 \3 \2 ",
                             (ROOT / STATIC_DECK).read_bytes(), flags=re.MULTILINE)
    assert count == 24
    return swapped


@pytest.mark.parametrize(("path", "old", "new"), [
    pytest.param(EXPORT, b" OE DP DM\n", b" OE DM DP\n", id="export"),
    pytest.param(SHIM, b"differential_driver DM DP ", b"differential_driver DP DM ", id="shim"),
])
@pytest.mark.parametrize("mode", ["check", "refresh"])
def test_shared_pin_order_is_read_once_per_run(scratch, monkeypatch, capsys, path, old, new, mode):
    # Only the static deck agrees with the replacement declaration.
    static = scratch / STATIC_DECK
    swapped = swapped_static_deck()
    static.write_bytes(swapped)
    original = (scratch / path).read_bytes()
    assert original.count(old) == 1
    watched = {scratch / path}
    if path == EXPORT:
        # Both literal schematic includes reach the same export.
        watched.update(scratch / src.parent / "../../.." / EXPORT for src in (SOURCE, STATIC_SOURCE))
    opened = track_opens(monkeypatch, watched, original.replace(old, new))

    if mode == "check":
        assert gen.main(["--check"]) == 1
        err = capsys.readouterr().err
        assert str(STATIC_DECK) in err and str(DECK) not in err
        assert static.read_bytes() == swapped
    else:
        assert gen.main([]) == 0
        assert static.read_bytes() == (ROOT / STATIC_DECK).read_bytes()
    assert (scratch / DECK).read_bytes() == (ROOT / DECK).read_bytes()
    assert len(opened) == 1

    # The next invocation sees the replacement, so signal quality is now stale.
    assert gen.main(["--check"]) == 1
    assert str(DECK) in capsys.readouterr().err
    assert len(opened) == 2


def test_static_deck_uses_the_shim_beside_its_symlink(scratch, capsys):
    deck = scratch / STATIC_DECK
    alias = deck.parent / "static" / deck.name
    alias.parent.mkdir()
    alias.symlink_to(deck)
    edit(scratch / STATIC_REQUEST, deck.name.encode(), f"static/{deck.name}".encode())
    shim = alias.with_name(SHIM.name)
    shutil.copyfile(scratch / SHIM, shim)
    edit(shim, b"differential_driver DM DP ", b"differential_driver DP DM ")

    assert gen.main([]) == 0
    assert deck.read_bytes() == swapped_static_deck()
    assert (scratch / DECK).read_bytes() == (ROOT / DECK).read_bytes()
    assert gen.main(["--check"]) == 0

    # A mismatch on the second pair must stop even a pending signal-quality write.
    edit(shim, b"differential_driver DP DM ", b"differential_driver DP GND ")
    edit(scratch / DECK, b"cdp dp 0 50p", b"cdp dp 0 51p")
    outputs = tuple(scratch / output for output in OUTPUTS)
    before = output_state(outputs)
    assert gen.main([]) == 2
    assert str(shim) in capsys.readouterr().err
    assert output_state(outputs) == before


def test_check_catches_a_pex_only_probe_edit_and_refresh_restores_it(scratch, capsys):
    edit(scratch / REQUEST, b"CROSS=2", b"CROSS=3")

    assert gen.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert str(REQUEST) in err and str(DECK) not in err
    assert gen.main([]) == 0
    assert (scratch / REQUEST).read_bytes() == (ROOT / REQUEST).read_bytes()
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize(("old", "new"), [
    pytest.param(b"CROSS=2", b"CROSS=3", id="probe-expression"),
    pytest.param(b"CROSS=2", b"CROSS=2  ", id="preserve-expression-whitespace"),
    pytest.param(b'"20p 300n"', b'"10p 300n"', id="analysis-time-step"),
])
def test_schematic_edit_reaches_exactly_one_request_field(scratch, old, new):
    edit(scratch / DEFINITION, old, new)
    committed = (ROOT / REQUEST).read_bytes()
    assert committed.count(old) == 1

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert (scratch / REQUEST).read_bytes() == committed.replace(old, new)
    assert (scratch / DECK).read_bytes() == (ROOT / DECK).read_bytes()
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize("layout", ["committed", "compact"])
def test_refresh_leaves_current_outputs_untouched(scratch, layout):
    if layout == "compact":
        for path in (scratch / REQUEST, scratch / CAMPAIGN):
            path.write_text(json.dumps(json.loads(path.read_text())))
    outputs = tuple(scratch / path for path in OUTPUTS)
    for path in outputs:
        os.utime(path, ns=(10**18, 10**18))  # any later write moves the modification time

    before = output_state(outputs)
    assert gen.main(["--check"]) == 0
    assert gen.main([]) == 0
    assert output_state(outputs) == before


def test_refresh_keeps_the_request_in_charge_of_its_own_fields(scratch):
    request = scratch / REQUEST
    own = json.loads(request.read_text())
    own["backend"] = "local"
    own["corners"]["units"] = own["corners"]["units"][:1]
    own["options"]["timeout_s"] = 60
    # Every committed probe but the first, in reverse order.
    own["measurements"] = list(reversed(own["measurements"][1:]))
    own["measurements"][0].update(unit="mA", limits={"max": 1.0})
    expected = copy.deepcopy(own)
    own["measurements"][1]["spice"] += " TD=1n"
    own["analysis"] = {"kind": "tran", "args": "1n 2n"}
    request.write_text(json.dumps(own))

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert json.loads(request.read_text()) == expected
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize("probe", [
    pytest.param(None, id="missing-probe"),
    pytest.param("invalid", id="not-an-object"),
    pytest.param({"expr": "vecmax(v(dp))"}, id="expr-only"),
    pytest.param({"spice": 42}, id="non-string-spice"),
    pytest.param({"spice": ""}, id="empty-spice"),
    pytest.param({"spice": " \t\n"}, id="whitespace-spice"),
    pytest.param({"spice": ".meas tran over_dp_mv MAX v(ovp)", "expr": "vecmax(v(dp))"},
                 id="expr-overrides-spice"),
    pytest.param({"spice": ".meas tran over_dp_mv MAX v(ovp)", "expr": ""},
                 id="empty-expr-overrides-spice"),
])
@pytest.mark.parametrize(("selector", "name"), [
    pytest.param(REQUEST, "over_dp_mv", id="pex-request"),
    pytest.param(CAMPAIGN, "trf_x2_ratio", id="campaign"),
])
def test_invalid_schematic_probe_is_reported_before_writing(scratch, selector, name, probe, capsys):
    definition = scratch / DEFINITION
    tb = json.loads(definition.read_text())
    if probe is None:
        del tb["measure"][name]
    else:
        tb["measure"][name] = probe
    definition.write_text(json.dumps(tb))
    if selector == CAMPAIGN:  # The request selects every schematic probe; leave this one to the campaign.
        deselect(scratch / REQUEST, {name})

    # All four outputs are stale, so a refresh that got this far would write them.
    drift(scratch / CAMPAIGN, "xover", "vcross_fall_v", "FALL=1", "RISE=1")
    edit(scratch / CAMPAIGN_DECK, b"cdm dm 0 50p", b"cdm dm 0 51p")
    edit(scratch / REQUEST, b"CROSS=LAST", b"CROSS=9")
    edit(scratch / DECK, b"cdp dp 0 50p", b"cdp dp 0 51p")
    outputs = (scratch / CAMPAIGN, scratch / CAMPAIGN_DECK, scratch / REQUEST, scratch / DECK)
    before = output_state(outputs)

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        err = capsys.readouterr().err
        assert f"selects measurement {name!r}" in err and "spice" in err
        assert str(scratch / selector) in err and str(definition) in err
        assert output_state(outputs) == before


def test_campaign_drift_table_covers_both_analyses_and_all_ten_probes():
    receivers = json.loads((ROOT / CAMPAIGN).read_text())["receivers"]
    assert [rcv["id"] for rcv in receivers] == list(gen.MC_RECEIVERS)
    assert [(rcv["id"], name) for rcv in receivers for name in (None, *rcv["measure"])] == [
        row[:2] for row in CAMPAIGN_DRIFT]
    assert len({name for _, name, _, _ in CAMPAIGN_DRIFT if name}) == 10


@pytest.mark.parametrize(("receiver", "name", "old", "new"), CAMPAIGN_DRIFT,
                         ids=[f"{receiver}-{name or 'analysis'}" for receiver, name, _, _ in CAMPAIGN_DRIFT])
def test_campaign_only_edit_is_caught_without_writing_and_repaired_once(
        scratch, capsys, receiver, name, old, new):
    campaign = scratch / CAMPAIGN
    drift(campaign, receiver, name, old, new)
    outputs = tuple(scratch / path for path in OUTPUTS)
    stale = output_state(outputs)
    assert campaign.read_bytes() != (ROOT / CAMPAIGN).read_bytes()

    assert gen.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert str(CAMPAIGN) in err and not any(str(path) in err for path in OUTPUTS[1:])
    assert output_state(outputs) == stale
    assert gen.main([]) == 0
    assert campaign.read_bytes() == (ROOT / CAMPAIGN).read_bytes()

    for path in outputs:
        os.utime(path, ns=(10**18, 10**18))  # any later write moves the modification time
    repaired = output_state(outputs)
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    assert output_state(outputs) == repaired


@pytest.mark.parametrize(("old", "new", "fields"), [
    pytest.param(b"vcross_fall_v FIND v(dp) WHEN v(dp)=v(dm) FALL=1",
                 b"vcross_fall_v FIND v(dp) WHEN v(dp)=v(dm) RISE=1", 1, id="crossover-edge"),
    pytest.param(b"PARAM='trise_dm_ns/tfall_dp_ns'", b"PARAM='tfall_dp_ns/trise_dm_ns'", 1, id="ratio"),
    pytest.param(b'"20p 300n"', b'"10p 300n"', 2, id="analysis-of-both-receivers"),
    pytest.param(b"CROSS=2", b"CROSS=3", 0, id="probe-the-campaign-does-not-select"),
])
def test_schematic_edit_reaches_exactly_the_campaign_fields_that_share_it(scratch, old, new, fields):
    edit(scratch / DEFINITION, old, new)
    committed = (ROOT / CAMPAIGN).read_bytes()
    assert committed.count(old) == fields

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert (scratch / CAMPAIGN).read_bytes() == committed.replace(old, new)
    assert gen.main(["--check"]) == 0


def test_refresh_keeps_the_campaign_in_charge_of_its_own_fields(scratch):
    campaign = scratch / CAMPAIGN
    own = json.loads(campaign.read_text())
    match, xover = own["receivers"]
    own["corners"] = own["corners"][:1]
    own["monte_carlo"].update(n=100, seed=7)
    # Its own probe order, scale, limit and selection, and a receiver the bench does not define.
    match["measure"] = dict(reversed(match["measure"].items()))
    match["measure"]["trise_dp_ns"]["scale"] = 1e12
    match["limits"]["trf_dp_ratio"] = {"min": 0.95, "max": 1.05}
    del xover["measure"]["vcross_rise_v"]
    own["receivers"].append({"id": "other", "analysis": {"kind": "dc", "args": "vsup 3 3.6 0.1"},
                             "measure": {"not_in_the_bench": {"spice": ".meas dc not_in_the_bench MAX v(dp)"}}})
    expected = copy.deepcopy(own)
    match["measure"]["trf_x1_ratio"]["spice"] += " TD=1n"
    xover["analysis"] = {"kind": "tran", "args": "1n 2n"}
    campaign.write_text(json.dumps(own))
    # The post-layout request selects none of the campaign's probes, and is current without them.
    request = deselect(scratch / REQUEST, {name for _, name, _, _ in CAMPAIGN_DRIFT})
    assert len(request["measurements"]) == 41

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    refreshed = campaign.read_text()
    assert refreshed == json.dumps(expected, indent=2) + "\n"
    assert [rcv["control"]["replace"][0]["with"] for rcv in json.loads(refreshed)["receivers"][:2]] == [
        ".param rload_ohm=330\n", ".param rload_ohm=180\n"]
    assert json.loads((scratch / REQUEST).read_text()) == request
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize(("damage", "message"), [
    pytest.param(Path.unlink, "is missing", id="missing-campaign"),
    pytest.param(lambda path: edit(path, b'"id": "match"', b'"id": "other"'),
                 "no receiver with id 'match'", id="missing-match"),
    pytest.param(lambda path: edit(path, b'"id": "xover"', b'"id": "other"'),
                 "no receiver with id 'xover'", id="missing-xover"),
])
def test_unusable_campaign_is_refused_before_writing(scratch, capsys, damage, message):
    campaign = scratch / CAMPAIGN
    # Each receiver, their deck, the request and its deck are stale, so a refresh that got this far
    # would write them.
    drift(campaign, "match", "trf_x2_ratio", "tfall_dp_ns", "tfall_dm_ns")
    drift(campaign, "xover", "vcross_fall_v", "FALL=1", "RISE=1")
    edit(scratch / CAMPAIGN_DECK, b"cdm dm 0 50p", b"cdm dm 0 51p")
    edit(scratch / REQUEST, b"CROSS=LAST", b"CROSS=9")
    edit(scratch / DECK, b"cdp dp 0 50p", b"cdp dp 0 51p")
    damage(campaign)
    outputs = tuple(path for path in (scratch / output for output in OUTPUTS) if path.exists())
    before = output_state(outputs)

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        err = capsys.readouterr().err
        assert message in err and str(campaign) in err
        assert output_state(outputs) == before
        assert campaign.exists() == (campaign in outputs)


@pytest.mark.parametrize(("includes", "message"), [
    ([], "expected one DUT include"),
    (["one.spice", "two.spice"], "expected one DUT include"),
    ("dut.spice", "expected one DUT include"),
    ([None], "expected one DUT include"),
    (["missing.spice"], "not an existing file"),
    ([SOURCE.name], "expected one .subckt declaration"),
])
def test_invalid_schematic_include_is_refused_before_writing(scratch, includes, message, capsys):
    request = (scratch / SOURCE).with_name("tb.json")
    tb = json.loads(request.read_text())
    tb["include"] = includes
    request.write_text(json.dumps(tb))
    deck = scratch / DECK
    edit(deck, b"cdp dp 0 50p", b"cdp dp 0 51p")
    before = deck.read_bytes()

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        assert message in capsys.readouterr().err
        assert deck.read_bytes() == before


@pytest.mark.parametrize(("path", "old", "new"), [
    (SOURCE, b"xa vdd 0 ", b"xa 0 "),
    (DECK, b'.include "differential_driver_pex_dut.spice"', b""),
    (SHIM, b" TXDP VDD VSS\n*.iopin", b" TXDP VDD GND\n*.iopin"),
    (STATIC_SOURCE, b"xq vddq 0 ", b"xq 0 "),
    (STATIC_SOURCE, b"vsup vdd 0 dc 3.3", b'.include "dut.spice"\nvsup vdd 0 dc 3.3'),
    (STATIC_DECK, b'.include "differential_driver_pex_dut.spice"', b""),
    (STATIC_REQUEST, b'"netlist": "driver_static_pex_tb.spice"', b'"netlist": "missing.spice"'),
])
def test_unmappable_input_is_not_written(scratch, path, old, new):
    edit(scratch / path, old, new)
    outputs = tuple(scratch / output for output in OUTPUTS)
    before = output_state(outputs)

    assert gen.main([]) == 2
    assert output_state(outputs) == before


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
def test_pex_probes_and_deck_must_come_from_one_request(scratch, monkeypatch, capsys, argv):
    request = scratch / REQUEST
    # Only the first version has current probes. Only the second names a valid deck.
    replacement = request.read_bytes().replace(b"CROSS=2", b"CROSS=3")
    edit(request, DECK.name.encode(), b"missing.spice")
    outputs = tuple(scratch / path for path in OUTPUTS)
    before = output_state(outputs)

    with monkeypatch.context() as patch:
        opened = track_opens(patch, {request}, replacement)
        assert gen.main(argv) == 2
        assert opened == [request]
    assert "missing.spice" in capsys.readouterr().err
    assert output_state(outputs) == before


def test_pex_header_and_include_must_come_from_one_read(scratch, monkeypatch, capsys):
    deck = scratch / DECK
    header, rest = deck.read_bytes().split(b"\n", 1)
    deck.write_bytes(header + b"\n")
    opened = track_opens(monkeypatch, {deck}, rest)

    assert gen.main([]) == 2
    assert "must have a single .include" in capsys.readouterr().err
    assert opened == [deck]


@pytest.mark.parametrize(("deck", "title", "other", "old", "new"), [
    (DECK, b"* driver-sq-pex -- ", STATIC_DECK, b"vlf lf 0 dc 0.3", b"vlf lf 0 dc 0.31"),
    (STATIC_DECK, b"* driver-static-pex -- ", DECK, b"cdp dp 0 50p", b"cdp dp 0 51p"),
])
def test_deck_title_must_mark_its_own_variant(scratch, capsys, deck, title, other, old, new):
    edit(scratch / other, old, new)
    edit(scratch / deck, title, b"* maintained elsewhere -- ")
    before = output_state(tuple(scratch / output for output in OUTPUTS))

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        assert str(scratch / deck) in capsys.readouterr().err
        assert output_state(tuple(scratch / output for output in OUTPUTS)) == before


def test_static_deck_is_the_schematic_circuit_less_the_two_endpoint_fixtures():
    schematic = card_names((ROOT / STATIC_SOURCE).read_text())
    assert len(STATIC_CARDS) == 81 and len(schematic) == 87
    assert [name for name in schematic if name not in gen.ENDPOINTS] == STATIC_CARDS
    assert all(schematic.count(name) == 1 for name in gen.ENDPOINTS)


def test_static_check_catches_a_pex_only_edit_and_refresh_restores_it(scratch, capsys):
    edit(scratch / STATIC_DECK, b"vlf lf 0 dc 0.3", b"vlf lf 0 dc 0.31")

    assert gen.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert str(STATIC_DECK) in err and str(DECK) not in err and str(REQUEST) not in err
    assert gen.main([]) == 0
    assert (scratch / STATIC_DECK).read_bytes() == (ROOT / STATIC_DECK).read_bytes()


@pytest.mark.parametrize("new", [b"vlf lf 0 dc 0.31", b"vlf lf 0 dc 0.29"])
def test_static_schematic_edit_reaches_exactly_one_card(scratch, capsys, new):
    old = b"vlf lf 0 dc 0.3"
    committed = (ROOT / STATIC_DECK).read_bytes()
    assert committed.count(old) == 1
    edit(scratch / STATIC_SOURCE, old, new)

    assert gen.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert str(STATIC_DECK) in err and str(DECK) not in err and str(REQUEST) not in err
    assert gen.main([]) == 0
    assert (scratch / STATIC_DECK).read_bytes() == committed.replace(old, new)
    assert (scratch / STATIC_SOURCE).read_bytes() == (ROOT / STATIC_SOURCE).read_bytes().replace(old, new)
    assert (scratch / STATIC_REQUEST).read_bytes() == (ROOT / STATIC_REQUEST).read_bytes()
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize(("old", "new"), [
    pytest.param(b"rvoh14k25p voh14k25_dp 0 14.25k", b"rvoh14k25p voh14k25_dp 0 14k", id="load"),
    pytest.param(b"xvol1k425 vdd 0 0 0 vdd vdd ", b"xvol1k425 vdd 0 vdd vdd vdd vdd ", id="instance"),
])
def test_static_endpoint_edit_stays_on_the_schematic_bench(scratch, old, new):
    edit(scratch / STATIC_SOURCE, old, new)
    outputs = tuple(scratch / output for output in OUTPUTS)
    before = output_state(outputs)

    assert gen.main(["--check"]) == 0
    assert gen.main([]) == 0
    assert output_state(outputs) == before


def test_each_static_card_follows_the_schematic_in_both_directions(scratch):
    schematic, deck = scratch / STATIC_SOURCE, scratch / STATIC_DECK
    committed = (ROOT / STATIC_DECK).read_bytes()
    committed_schematic = (ROOT / STATIC_SOURCE).read_bytes()
    for name in STATIC_CARDS:
        pex_card, shared = card(committed, name), renamed(card(committed, name))
        schematic_card = card(committed_schematic, name)
        edit(schematic, schematic_card, renamed(schematic_card))

        assert gen.main(["--check"]) == 1, name
        assert gen.main([]) == 0, name
        assert deck.read_bytes() == committed.replace(pex_card, shared), name

        schematic.write_bytes(committed_schematic)
        assert gen.main(["--check"]) == 1, name
        assert gen.main([]) == 0, name
        assert deck.read_bytes() == committed, name
        assert gen.main(["--check"]) == 0, name


@pytest.mark.parametrize(("old", "new", "name"), [
    pytest.param(b"xvoh14k25 ", b"xvoh14k25a ", "xvoh14k25", id="renamed-instance"),
    pytest.param(b"rvol1k425m vol1k425_dm pu 1.425k\n",
                 b"rvol1k425m vol1k425_dm pu 1.425k\nrvol1k425m vol1k425_dm pu 1.4k\n",
                 "rvol1k425m", id="duplicated-load"),
    # #2061: ngspice reads both spellings as one device, and the second card went unseen.
    pytest.param(b"rvol1k425m vol1k425_dm pu 1.425k\n",
                 b"rvol1k425m vol1k425_dm pu 1.425k\nRVOL1K425M vol1k425_dm pu 1.4k\n",
                 "rvol1k425m", id="duplicated-load-in-another-case"),
    pytest.param(b"xvoh14k25 ", b"XVOH14K25 ", "xvoh14k25", id="respelled-instance"),
])
def test_endpoint_cards_must_each_exist_once_before_any_write(scratch, capsys, old, new, name):
    edit(scratch / STATIC_SOURCE, old, new)
    edit(scratch / REQUEST, b"CROSS=LAST", b"CROSS=9")
    edit(scratch / DECK, b"cdp dp 0 50p", b"cdp dp 0 51p")
    edit(scratch / STATIC_DECK, b"vlf lf 0 dc 0.3", b"vlf lf 0 dc 0.31")
    outputs = tuple(scratch / output for output in OUTPUTS)
    before = output_state(outputs)

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        err = capsys.readouterr().err
        assert f"{name} (" in err and str(scratch / STATIC_SOURCE) in err
        assert output_state(outputs) == before


def test_campaign_deck_is_the_nine_stimulus_cards_and_its_own_control_load():
    schematic, deck = (ROOT / SOURCE).read_bytes(), (ROOT / CAMPAIGN_DECK).read_bytes()
    assert STIMULUS_IDS == list(gen.STIMULUS) and len(set(STIMULUS_IDS)) == 9
    for name, (old, _) in zip(STIMULUS_IDS, STIMULUS_EDITS):
        assert card(schematic, name) == card(deck, name) == old + b"\n"
    # The enable/disable instances and every probe source the campaign does not measure stay out.
    assert card_names(deck.decode()) == [*STIMULUS_IDS[:7], "rldp", "rldm", *STIMULUS_IDS[7:]]
    assert {"xb", "xc"} < set(card_names(schematic.decode())) and len(card_names(schematic.decode())) == 37


@pytest.mark.parametrize(("old", "new"), STIMULUS_EDITS, ids=STIMULUS_IDS)
def test_schematic_stimulus_edit_reaches_exactly_one_campaign_deck_card(scratch, capsys, old, new):
    schematic, deck = scratch / SOURCE, scratch / CAMPAIGN_DECK
    committed = (ROOT / CAMPAIGN_DECK).read_bytes()
    assert committed.count(old) == 1
    edit(schematic, old, new)

    assert gen.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert str(CAMPAIGN_DECK) in err and str(DECK) in err
    assert not any(str(path) in err for path in (CAMPAIGN, REQUEST, STATIC_REQUEST, STATIC_DECK))
    assert deck.read_bytes() == committed
    assert gen.main([]) == 0
    assert deck.read_bytes() == committed.replace(old, new)
    assert (scratch / CAMPAIGN).read_bytes() == (ROOT / CAMPAIGN).read_bytes()
    assert gen.main(["--check"]) == 0

    schematic.write_bytes((ROOT / SOURCE).read_bytes())
    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert deck.read_bytes() == committed
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize(("old", "new"), STIMULUS_EDITS, ids=STIMULUS_IDS)
def test_campaign_deck_only_edit_is_caught_without_writing_and_repaired_once(scratch, capsys, old, new):
    deck = scratch / CAMPAIGN_DECK
    edit(deck, old, new)
    outputs = tuple(scratch / path for path in OUTPUTS)
    stale = output_state(outputs)

    assert gen.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert str(CAMPAIGN_DECK) in err and not any(str(path) in err for path in OUTPUTS if path != CAMPAIGN_DECK)
    assert output_state(outputs) == stale
    assert gen.main([]) == 0
    assert deck.read_bytes() == (ROOT / CAMPAIGN_DECK).read_bytes()

    for path in outputs:
        os.utime(path, ns=(10**18, 10**18))  # any later write moves the modification time
    repaired = output_state(outputs)
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    assert output_state(outputs) == repaired


@pytest.mark.parametrize(("old", "new"), [
    pytest.param(b"* Negative-control knob, neutral", b"* Negative-control knob; neutral", id="header"),
    pytest.param(b".param rload_ohm=1e12\n", b".param rload_ohm=330\n", id="the-330-ohm-control"),
    pytest.param(b".param rload_ohm=1e12\n", b".param rload_ohm=180\n", id="the-180-ohm-control"),
    pytest.param(b"rldp dp 0 'rload_ohm'", b"rldp dp 0 '2*rload_ohm'", id="load-resistor"),
    pytest.param(b"rldm dm 0 'rload_ohm'\n", b"rldm dm 0\n* in two lines\n+ 'rload_ohm'\n\nrown dm 0 1e12\n",
                 id="continued-and-added-cards"),
])
def test_campaign_deck_keeps_every_line_of_its_own(scratch, old, new):
    deck = scratch / CAMPAIGN_DECK
    edit(deck, old, new)
    own = deck.read_bytes()
    outputs = tuple(scratch / path for path in OUTPUTS)
    for path in outputs:
        os.utime(path, ns=(10**18, 10**18))  # any later write moves the modification time
    before = output_state(outputs)

    assert gen.main(["--check"]) == 0
    assert gen.main([]) == 0
    assert output_state(outputs) == before

    # A stimulus refresh rewrites the deck around those lines.
    edit(scratch / SOURCE, b"cdm dm 0 50p", b"cdm dm 0 55p")
    assert gen.main([]) == 0
    assert deck.read_bytes() == own.replace(b"cdm dm 0 50p", b"cdm dm 0 55p")


def test_continued_stimulus_card_is_replaced_whole_and_carried_whole(scratch):
    schematic, deck = scratch / SOURCE, scratch / CAMPAIGN_DECK
    committed = (ROOT / CAMPAIGN_DECK).read_bytes()
    # The deck's copy is split over two lines around a comment of its own, and has drifted.
    edit(deck, b"cdm dm 0 50p\n", b"cdm dm 0\n* the deck's comment\n+ 51p\n")

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert deck.read_bytes() == committed.replace(b"cdm dm 0 50p\n", b"cdm dm 0 50p\n* the deck's comment\n")

    deck.write_bytes(committed)
    edit(schematic, b"cdm dm 0 50p\n", b"cdm dm 0\n* the bench's comment\n+ 55p\n")
    assert gen.main([]) == 0
    assert deck.read_bytes() == committed.replace(b"cdm dm 0 50p\n", b"cdm dm 0\n+ 55p\n")
    assert gen.main(["--check"]) == 0


def test_last_schematic_card_without_a_newline_still_lands_on_its_own_line(scratch):
    schematic = scratch / SOURCE
    # The bench cut down to instance xa, ending in the card the campaign's deck holds mid-file.
    stimulus = b"".join(card((ROOT / SOURCE).read_bytes(), name) for name in STIMULUS_IDS if name != "cdm")
    schematic.write_bytes(b"* cut down to xa\n" + stimulus + b"cdm dm 0 55p")

    assert gen.main([]) == 0
    assert (scratch / CAMPAIGN_DECK).read_bytes() == (ROOT / CAMPAIGN_DECK).read_bytes().replace(
        b"cdm dm 0 50p\n", b"cdm dm 0 55p\n")
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize(("path", "old", "new", "stray"), [
    pytest.param(SOURCE, b"cdm dm 0 50p", b"cdmx dm 0 50p", "cdm (0)", id="missing-source-card"),
    pytest.param(SOURCE, b"cdm dm 0 50p\n", b"cdm dm 0 50p\ncdm dm 0 5p\n", "cdm (2)",
                 id="duplicate-source-card"),
    pytest.param(CAMPAIGN_DECK, b"bdpn dpn 0 ", b"bdpx dpn 0 ", "bdpn (0)", id="missing-deck-card"),
    pytest.param(CAMPAIGN_DECK, b"vsup vdd 0 dc 3.3\n", b"vsup vdd 0 dc 3.3\nvsup vdd 0 dc 3.6\n", "vsup (2)",
                 id="duplicate-deck-card"),
    # #2061: ngspice reads both spellings as one device. With the second card unseen, a refresh
    # passed and all 16 mismatch decks carried both loads.
    pytest.param(SOURCE, b"cdm dm 0 50p\n", b"cdm dm 0 50p\nCDM dm 0 5p\n", "cdm (2)",
                 id="duplicate-source-card-in-another-case"),
    pytest.param(CAMPAIGN_DECK, b"cdm dm 0 50p\n", b"cdm dm 0 50p\nCDM dm 0 5p\n", "cdm (2)",
                 id="duplicate-deck-card-in-another-case"),
    # One card of the name, but not in the spelling the two decks share.
    pytest.param(SOURCE, b"cdm dm 0 50p", b"CDM dm 0 50p", "cdm (spelled CDM)", id="respelled-source-card"),
    pytest.param(CAMPAIGN_DECK, b"bdpn dpn 0 ", b"Bdpn dpn 0 ", "bdpn (spelled Bdpn)", id="respelled-deck-card"),
])
def test_stimulus_cards_must_each_exist_once_before_any_write(scratch, capsys, path, old, new, stray):
    make_every_output_stale(scratch)
    edit(scratch / path, old, new)
    outputs = tuple(scratch / output for output in OUTPUTS)
    before = output_state(outputs)

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        err = capsys.readouterr().err
        assert f"found {stray}" in err and str(scratch / path) in err and "driver-matching-mismatch" in err
        assert output_state(outputs) == before


@pytest.mark.parametrize(("path", "names", "where"), [
    pytest.param(SOURCE, gen.STIMULUS, "driver-matching-mismatch", id="schematic-stimulus"),
    pytest.param(CAMPAIGN_DECK, gen.STIMULUS, "driver-matching-mismatch", id="campaign-stimulus"),
    pytest.param(STATIC_SOURCE, gen.ENDPOINTS, "diff-driver-pex", id="static-endpoints"),
])
def test_a_second_card_in_another_case_is_counted_wherever_it_stands(scratch, capsys, path, names, where):
    """Each shared card of each input, doubled under its upper-case name before it and after it."""
    make_every_output_stale(scratch)
    deck = scratch / path
    single = deck.read_bytes()
    outputs = tuple(scratch / output for output in OUTPUTS)

    for name in names:
        own = card(single, name)
        double = own.replace(name.encode(), name.upper().encode(), 1)
        assert double != own and double.split()[0] == name.upper().encode()
        for doubled in (double + own, own + double):
            deck.write_bytes(single.replace(own, doubled))
            before = output_state(outputs)  # the campaign's deck is an output too
            for argv in (["--check"], []):
                assert gen.main(argv) == 2, (name, argv)
                err = capsys.readouterr().err
                assert f"found {name} (2)" in err and str(deck) in err and f"error: {where}: " in err
                assert output_state(outputs) == before, (name, argv)


def other_deck(scratch, name):
    """A second deck of the campaign's bench, carrying the same stale card as the first."""
    other = scratch / CAMPAIGN_DECK.parent / name
    other.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(scratch / CAMPAIGN_DECK, other)
    return other


def test_receivers_must_name_one_deck_before_any_write(scratch, capsys):
    make_every_output_stale(scratch)
    other = other_deck(scratch, "other_mc_tb.spice")
    retarget(scratch / CAMPAIGN, {"xover"}, netlist=other.name)
    watched = (*(scratch / output for output in OUTPUTS), other)
    before = output_state(watched)

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        err = capsys.readouterr().err
        assert "must name the same netlist and include" in err and str(scratch / CAMPAIGN) in err
        assert CAMPAIGN_DECK.name in err and other.name in err
        assert output_state(watched) == before


@pytest.mark.parametrize("include", [
    pytest.param(["dut.spice"], id="another-dut"),
    pytest.param(["./../../../design/netlist/differential_driver.spice"], id="another-spelling"),
])
def test_receivers_must_name_one_dut_before_any_write(scratch, capsys, include):
    make_every_output_stale(scratch)
    shutil.copyfile(scratch / EXPORT, scratch / CAMPAIGN.with_name("dut.spice"))
    retarget(scratch / CAMPAIGN, {"match"}, include=include)
    outputs = tuple(scratch / output for output in OUTPUTS)
    before = output_state(outputs)

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        err = capsys.readouterr().err
        assert "must name the same netlist and include" in err and include[0] in err
        assert output_state(outputs) == before


@pytest.mark.parametrize(("netlist", "message"), [
    pytest.param("missing_mc_tb.spice", "not an existing testbench deck", id="missing"),
    pytest.param("../../driver-signal-quality/testbench/driver_tb.spice", "not an existing testbench deck",
                 id="the-schematic-deck"),
    pytest.param("../../diff-driver-pex/testbench/driver_sq_pex_tb.spice", "not an existing testbench deck",
                 id="the-post-layout-deck"),
    pytest.param("../records/driver_mc_tb.spice", "not an existing testbench deck", id="evidence"),
    pytest.param("untitled_mc_tb.spice", "not an existing testbench deck", id="another-title"),
    pytest.param("mc.json", "not an existing testbench deck", id="the-campaign-itself"),
    pytest.param(["driver_mc_tb.spice"], "must name the same netlist and include", id="not-a-name"),
    pytest.param(None, "must name the same netlist and include", id="unnamed"),
])
def test_campaign_deck_must_be_an_existing_deck_of_its_own_bench(scratch, capsys, netlist, message):
    make_every_output_stale(scratch)
    other_deck(scratch, "../records/driver_mc_tb.spice")
    edit(other_deck(scratch, "untitled_mc_tb.spice"),
         b"* driver-matching-mismatch -- ", b"* maintained elsewhere -- ")
    retarget(scratch / CAMPAIGN, gen.MC_RECEIVERS, netlist=netlist)
    tree = sorted(path for path in scratch.rglob("*") if path.is_file())
    before = output_state(tree)

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        assert message in capsys.readouterr().err
        assert sorted(path for path in scratch.rglob("*") if path.is_file()) == tree
        assert output_state(tree) == before


def test_campaign_deck_is_opened_by_its_literal_name(scratch, monkeypatch):
    # The mismatch runner opens this filename as written, even when the variable is set.
    monkeypatch.setenv("DRIVER_MC_DECK", CAMPAIGN_DECK.name)
    literal = other_deck(scratch, "${DRIVER_MC_DECK}")
    edit(literal, b"cdm dm 0 50p", b"cdm dm 0 51p")
    edit(scratch / CAMPAIGN_DECK, b"cdp dp 0 50p", b"cdp dp 0 51p")
    stale = (scratch / CAMPAIGN_DECK).read_bytes()
    retarget(scratch / CAMPAIGN, gen.MC_RECEIVERS, netlist=literal.name)

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert literal.read_bytes() == (ROOT / CAMPAIGN_DECK).read_bytes()
    assert (scratch / CAMPAIGN_DECK).read_bytes() == stale
    assert gen.main(["--check"]) == 0


def test_campaign_instance_nets_follow_the_pin_order_of_the_dut_its_receivers_include(scratch, capsys):
    dut = scratch / CAMPAIGN.with_name("dut.spice")
    shutil.copyfile(scratch / EXPORT, dut)
    edit(dut, b" VDD VSS TXDP TXDM DRVEN OE DP DM\n", b" DM DP OE DRVEN TXDM TXDP VSS VDD\n")
    retarget(scratch / CAMPAIGN, gen.MC_RECEIVERS, include=[dut.name])
    deck = scratch / CAMPAIGN_DECK
    pex = (scratch / DECK).read_bytes()

    assert gen.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert str(CAMPAIGN_DECK) in err and str(DECK) not in err
    assert gen.main([]) == 0
    assert deck.read_bytes() == (ROOT / CAMPAIGN_DECK).read_bytes().replace(
        b"xa vdd 0 txdp txdm vdd vdd dp dm ", b"xa dm dp vdd vdd txdm txdp 0 vdd ")
    assert (scratch / DECK).read_bytes() == pex
    assert gen.main(["--check"]) == 0

    # A DUT with another pin set cannot take the schematic wiring: nothing is written.
    edit(dut, b" TXDP VSS VDD\n", b" TXDP GND VDD\n")
    make_every_output_stale(scratch)
    outputs = tuple(scratch / output for output in OUTPUTS)
    before = output_state(outputs)
    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        err = capsys.readouterr().err
        assert str(dut) in err and "GND" in err
        assert output_state(outputs) == before


@pytest.mark.parametrize(("include", "message"), [
    ([], "expected one DUT include"),
    (["one.spice", "two.spice"], "expected one DUT include"),
    (None, "expected one DUT include"),
    (["missing.spice"], "not an existing file"),
    ([CAMPAIGN_DECK.name], "expected one .subckt declaration"),
])
def test_invalid_campaign_include_is_refused_before_writing(scratch, capsys, include, message):
    make_every_output_stale(scratch)
    retarget(scratch / CAMPAIGN, gen.MC_RECEIVERS, include=include)
    outputs = tuple(scratch / output for output in OUTPUTS)
    before = output_state(outputs)

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        err = capsys.readouterr().err
        assert message in err and "tb.json" not in err
        assert output_state(outputs) == before


@pytest.mark.parametrize("argv", [["--check"], []], ids=["check", "refresh"])
def test_campaign_probes_and_deck_must_come_from_one_campaign(scratch, monkeypatch, capsys, argv):
    campaign = scratch / CAMPAIGN
    # Only the first version has current probes. Only the second names a valid deck.
    replacement = campaign.read_bytes().replace(b"FALL=1 TARG v(dmn)", b"RISE=1 TARG v(dmn)")
    assert replacement != campaign.read_bytes()
    retarget(campaign, gen.MC_RECEIVERS, netlist="missing_mc_tb.spice")
    outputs = tuple(scratch / path for path in OUTPUTS)
    before = output_state(outputs)

    with monkeypatch.context() as patch:
        opened = track_opens(patch, {campaign}, replacement)
        assert gen.main(argv) == 2
        assert opened == [campaign]
    assert "missing_mc_tb.spice" in capsys.readouterr().err
    assert output_state(outputs) == before


def test_both_decks_of_the_signal_quality_bench_come_from_one_read_of_it(scratch, monkeypatch):
    schematic = scratch / SOURCE
    edit(schematic, b"cdm dm 0 50p", b"cdm dm 0 55p")
    # A second read would see the load restored, and leave one deck behind the other.
    opened = track_opens(monkeypatch, {schematic}, (ROOT / SOURCE).read_bytes())

    assert gen.main([]) == 0
    assert opened == [schematic]
    for deck in (CAMPAIGN_DECK, DECK):
        assert (scratch / deck).read_bytes() == (ROOT / deck).read_bytes().replace(
            b"cdm dm 0 50p", b"cdm dm 0 55p")
