"""The FS driver's post-layout signal-quality deck follows the schematic deck."""

import shutil
from pathlib import Path

import pytest

import make_driver_pex_tb as gen
import make_se_receiver_tb
from conftest import track_opens

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("sim/driver-signal-quality/testbench/driver_tb.spice")
DECK = Path("sim/diff-driver-pex/testbench/driver_sq_pex_tb.spice")


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    for bench in ("driver-signal-quality", "diff-driver-pex"):
        shutil.copytree(ROOT / "sim" / bench / "testbench", tmp_path / "sim" / bench / "testbench")
    export = Path("design/netlist/differential_driver.spice")
    (tmp_path / export).parent.mkdir(parents=True)
    shutil.copyfile(ROOT / export, tmp_path / export)
    for module in (gen, make_se_receiver_tb):  # the latter locates the deck
        monkeypatch.setattr(module, "SIM", tmp_path / "sim")
    return tmp_path


def edit(path, old, new):
    data = path.read_bytes()
    assert data.count(old) == 1
    path.write_bytes(data.replace(old, new))


def test_committed_deck_is_fresh():
    assert gen.main(["--check"]) == 0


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
