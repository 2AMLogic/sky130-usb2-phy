"""The FS driver's post-layout signal-quality deck follows the schematic deck."""

import json
import shutil
from pathlib import Path

import pytest

import make_driver_pex_tb as gen
from conftest import track_opens

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("sim/driver-signal-quality/testbench/driver_tb.spice")
DECK = Path("sim/diff-driver-pex/testbench/driver_sq_pex_tb.spice")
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
