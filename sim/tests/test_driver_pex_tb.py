"""The FS driver's post-layout signal-quality request and deck follow the schematic bench."""

import copy
import json
import os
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


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    for bench in ("driver-signal-quality", "diff-driver-pex"):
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
    outputs = (request, scratch / DECK)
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
    (DECK.with_name("differential_driver_pex_dut.spice"), b" TXDP VDD VSS\n*.iopin", b" TXDP VDD GND\n*.iopin"),
])
def test_unmappable_input_is_not_written(scratch, path, old, new):
    edit(scratch / path, old, new)
    before = (scratch / DECK).read_bytes()

    assert gen.main([]) == 2
    assert (scratch / DECK).read_bytes() == before


def test_pex_header_and_include_must_come_from_one_read(scratch, monkeypatch, capsys):
    deck = scratch / DECK
    header, rest = deck.read_bytes().split(b"\n", 1)
    deck.write_bytes(header + b"\n")
    opened = track_opens(monkeypatch, {deck}, rest)

    assert gen.main([]) == 2
    assert "must have a single .include" in capsys.readouterr().err
    assert opened == [deck]
