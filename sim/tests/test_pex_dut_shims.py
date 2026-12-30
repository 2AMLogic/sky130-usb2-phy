"""Exercise the schematic-leg refresh against scratch copies of the committed inputs."""

import shutil
from pathlib import Path

import pytest

from make_pex_dut_shims import refresh


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def shims(tmp_path):
    paths = sorted(ROOT.glob("sim/*-pex/testbench/*_pex_dut.spice"))
    assert len(paths) == 5
    for path in [*paths, *ROOT.glob("design/netlist/*.spice")]:
        dst = tmp_path / path.relative_to(ROOT)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dst)
    return [path.relative_to(ROOT) for path in paths]


def test_checks_and_refreshes_every_shim_verbatim(tmp_path, shims, capsys):
    device = b"Rprobe a b 20  \r\n"
    for shim in shims:
        cell = shim.stem.removesuffix("_pex_dut")
        export = tmp_path / "design/netlist" / f"{cell}.spice"
        source = export.read_bytes()
        export.write_bytes(source.replace(b"\n.ends", b"\n" + device + b".ends"))

    assert refresh(tmp_path, check=True) == 1
    report = capsys.readouterr().err
    for shim in shims:
        assert str(shim) in report
        assert (tmp_path / shim).read_bytes() == (ROOT / shim).read_bytes()

    assert refresh(tmp_path, check=False) == 0
    for shim in shims:
        original = (ROOT / shim).read_bytes()
        assert (tmp_path / shim).read_bytes() == original.replace(b"\n.ends", b"\n" + device + b".ends")
    assert refresh(tmp_path, check=True) == 0


@pytest.mark.parametrize(("edit", "error"), [
    (b" SENSE", "pins"),
    (b"\n+ SENSE", "single-line"),
    (b"\n* port annotation\n+ SENSE", "single-line"),
    (b"\n$ port annotation\n+ SENSE", "single-line"),
    (b"\n# port annotation\n+ SENSE", "single-line"),
    (b"\n  // port annotation\n\n+ SENSE", "single-line"),
    (b"\n.subckt another_cell SENSE", "one .subckt"),
])
def test_bad_interface_stops_all_writes(tmp_path, shims, edit, error):
    driver = tmp_path / "design/netlist/differential_driver.spice"
    driver.write_bytes(driver.read_bytes() + b"* changed driver body\n")
    receiver = tmp_path / "design/netlist/se_receiver_dp.spice"
    source = receiver.read_bytes()
    header = next(line for line in source.splitlines() if line.startswith(b".subckt "))
    receiver.write_bytes(source.replace(header, header + edit, 1))

    with pytest.raises(ValueError, match=error):
        refresh(tmp_path, check=False)
    for shim in shims:
        assert (tmp_path / shim).read_bytes() == (ROOT / shim).read_bytes()
