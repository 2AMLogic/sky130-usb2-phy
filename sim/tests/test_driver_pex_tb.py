"""The FS driver's post-layout request and decks follow the schematic benches."""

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
OUTPUTS = (REQUEST, DECK, STATIC_REQUEST, STATIC_DECK)


def card_names(deck):
    """The names of a deck's circuit cards, in deck order."""
    return [line.split()[0] for line in deck.splitlines()
            if line.strip() and not line.lstrip().startswith(("*", "."))]


STATIC_CARDS = card_names((ROOT / STATIC_DECK).read_text())


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    for bench in ("driver-signal-quality", "driver-static", "diff-driver-pex"):
        shutil.copytree(ROOT / "sim" / bench / "testbench", tmp_path / "sim" / bench / "testbench")
    (tmp_path / EXPORT).parent.mkdir(parents=True)
    shutil.copyfile(ROOT / EXPORT, tmp_path / EXPORT)
    monkeypatch.setattr(gen, "SIM", tmp_path / "sim")
    return tmp_path


def edit(path, old, new):
    data = path.read_bytes()
    assert data.count(old) == 1
    path.write_bytes(data.replace(old, new))


def output_state(outputs):
    return [(path.read_bytes(), path.stat().st_mtime_ns) for path in outputs]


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
    request = scratch / REQUEST
    if layout == "compact":
        request.write_text(json.dumps(json.loads(request.read_text())))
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
def test_invalid_schematic_probe_is_reported_before_writing(scratch, probe, capsys):
    definition = scratch / DEFINITION
    tb = json.loads(definition.read_text())
    if probe is None:
        del tb["measure"]["over_dp_mv"]
    else:
        tb["measure"]["over_dp_mv"] = probe
    definition.write_text(json.dumps(tb))

    # Both outputs are stale, so a refresh that got this far would write them.
    edit(scratch / REQUEST, b"CROSS=LAST", b"CROSS=9")
    edit(scratch / DECK, b"cdp dp 0 50p", b"cdp dp 0 51p")
    outputs = (scratch / REQUEST, scratch / DECK)
    before = output_state(outputs)

    for argv in (["--check"], []):
        assert gen.main(argv) == 2
        err = capsys.readouterr().err
        assert "selects measurement 'over_dp_mv'" in err and "spice" in err
        assert str(scratch / REQUEST) in err and str(definition) in err
        assert output_state(outputs) == before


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


@pytest.mark.parametrize("name", STATIC_CARDS)
def test_each_static_card_follows_the_schematic_in_both_directions(scratch, name):
    schematic, deck = scratch / STATIC_SOURCE, scratch / STATIC_DECK
    committed = (ROOT / STATIC_DECK).read_bytes()
    pex_card, shared = card(committed, name), renamed(card(committed, name))
    schematic_card = card((ROOT / STATIC_SOURCE).read_bytes(), name)
    edit(schematic, schematic_card, renamed(schematic_card))

    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert deck.read_bytes() == committed.replace(pex_card, shared)

    shutil.copyfile(ROOT / STATIC_SOURCE, schematic)
    shutil.copyfile(ROOT / STATIC_DECK, deck)
    edit(deck, pex_card, shared)
    assert gen.main(["--check"]) == 1
    assert gen.main([]) == 0
    assert deck.read_bytes() == committed
    assert gen.main(["--check"]) == 0


@pytest.mark.parametrize(("old", "new", "name"), [
    pytest.param(b"xvoh14k25 ", b"xvoh14k25a ", "xvoh14k25", id="renamed-instance"),
    pytest.param(b"rvol1k425m vol1k425_dm pu 1.425k\n",
                 b"rvol1k425m vol1k425_dm pu 1.425k\nrvol1k425m vol1k425_dm pu 1.4k\n",
                 "rvol1k425m", id="duplicated-load"),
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
