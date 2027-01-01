"""Exercise the schematic-leg refresh against scratch copies of the committed inputs."""

import shutil
from pathlib import Path

import pytest

from make_pex_dut_shims import refresh, reorder_instances


ROOT = Path(__file__).resolve().parents[2]


def test_reorder_instances_strips_only_leading_blanks_and_star_comments():
    header = "* schematic title\n \t\n  * schematic notes\n\n"
    body = "$ keep this comment\n  * body notes\n \t\n"
    deck = header + body + "x1 a b dut\n  R1 a 0 1k  "

    assert reorder_instances(deck, "dut", ["A", "B"], ["B", "A"]) == (
        body + "x1 b a dut\n  R1 a 0 1k  "
    )


@pytest.fixture
def shims(tmp_path):
    paths = sorted(ROOT.glob("sim/*-pex/testbench/*_pex_dut.spice"))
    assert len(paths) == 5
    inputs = [*ROOT.glob("sim/*-pex/testbench/*.spice"), *ROOT.glob("sim/*-pex/testbench/tb*.json"),
              *ROOT.glob("design/netlist/*.spice")]
    for path in inputs:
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


RECEIVER = Path("sim/diff-receiver-pex/testbench")
DECK = "diff_receiver_pex_tb.spice"
SHIM = "differential_receiver_pex_dut.spice"


def test_follows_the_shim_named_by_the_request_decks(tmp_path, shims, capsys):
    bench = tmp_path / RECEIVER
    for name in ("tb.json", "tb-full.json"):
        request = bench / name
        request.write_text(request.read_text().replace(DECK, "renamed_tb.spice"))
    deck = (bench / DECK).read_text().replace(f'.include "{SHIM}"', '.inc "renamed_dut.spice"')
    (bench / "renamed_tb.spice").write_text(deck)
    current = (bench / SHIM).read_bytes()
    (bench / "renamed_dut.spice").write_bytes(current.replace(b"\n.ends", b"\nRstale a b 1\n.ends"))
    (bench / SHIM).write_bytes(b"not a shim\n")

    assert refresh(tmp_path, check=True) == 1
    stale = [line for line in capsys.readouterr().err.splitlines() if line.startswith("stale: ")]
    assert stale == [f"stale: {RECEIVER / 'renamed_dut.spice'}"]

    assert refresh(tmp_path, check=False) == 0
    assert (bench / "renamed_dut.spice").read_bytes() == current
    assert (bench / SHIM).read_bytes() == b"not a shim\n"


def test_reads_a_shared_deck_once(tmp_path, shims, capsys, monkeypatch):
    bench = tmp_path / RECEIVER
    deck = bench / DECK
    first = deck.read_bytes()
    second = first.replace(f'.include "{SHIM}"'.encode(), b'.include "second_dut.spice"')
    assert second != first
    for name in (SHIM, "second_dut.spice"):
        (bench / name).write_bytes((ROOT / RECEIVER / SHIM).read_bytes() + b"* stale\n")

    results = iter([first, second])
    reads = []
    read_bytes = Path.read_bytes

    def successive(path):
        if path != deck:
            return read_bytes(path)
        reads.append(path)
        return next(results)

    monkeypatch.setattr(Path, "read_bytes", successive)

    assert refresh(tmp_path, check=True) == 1
    stale = [line for line in capsys.readouterr().err.splitlines() if line.startswith("stale: ")]
    assert stale == [f"stale: {RECEIVER / SHIM}"]
    assert reads == [deck]


def test_renders_every_shim_of_a_cell_from_one_export_read(tmp_path, shims, monkeypatch):
    bench = tmp_path / RECEIVER
    deck = (bench / DECK).read_text().replace(f'.include "{SHIM}"', '.include "second_dut.spice"')
    (bench / "second_tb.spice").write_text(deck)
    request = bench / "tb-full.json"
    request.write_text(request.read_text().replace(DECK, "second_tb.spice"))
    original = (bench / SHIM).read_bytes()
    (bench / "second_dut.spice").write_bytes(b"* second preamble\n" + original)

    export = tmp_path / "design/netlist/differential_receiver.spice"
    source = export.read_bytes()
    results = iter(source.replace(b"\n.ends", b"\nRprobe a b %d\n.ends" % ohms) for ohms in (20, 30))
    read_bytes = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes",
                        lambda path: next(results) if path == export else read_bytes(path))

    assert refresh(tmp_path, check=False) == 0
    expected = original.replace(b"\n.ends", b"\nRprobe a b 20\n.ends")
    assert (bench / SHIM).read_bytes() == expected
    assert (bench / "second_dut.spice").read_bytes() == b"* second preamble\n" + expected
    assert next(results).count(b"Rprobe a b 30") == 1  # the export was read only once


def test_symlinked_deck_selects_the_shim_beside_the_link(tmp_path, shims, capsys):
    bench = tmp_path / RECEIVER
    (bench / "alias").mkdir()
    (bench / "alias" / DECK).symlink_to(bench / DECK)
    (bench / "alias" / SHIM).write_bytes((bench / SHIM).read_bytes() + b"* stale\n")
    request = bench / "tb-full.json"
    request.write_text(request.read_text().replace(DECK, f"alias/{DECK}"))

    assert refresh(tmp_path, check=True) == 1
    stale = [line for line in capsys.readouterr().err.splitlines() if line.startswith("stale: ")]
    assert stale == [f"stale: {RECEIVER / 'alias' / SHIM}"]


@pytest.mark.parametrize("target", ["../../../outside.spice", "link.spice"])
def test_include_outside_managed_directories_stops_all_writes(tmp_path, shims, target):
    driver = tmp_path / "design/netlist/differential_driver.spice"
    driver.write_bytes(driver.read_bytes() + b"* changed driver body\n")
    bench = tmp_path / RECEIVER
    outside = tmp_path / "outside.spice"
    outside.write_bytes((bench / SHIM).read_bytes() + b"* stale\n")
    (bench / "link.spice").symlink_to(outside)
    deck = bench / DECK
    deck.write_text(deck.read_text().replace(f'.include "{SHIM}"', f'.include "{target}"'))
    before = outside.read_bytes()

    with pytest.raises(ValueError, match="outside the managed"):
        refresh(tmp_path, check=False)
    assert outside.read_bytes() == before
    for shim in shims:
        assert (tmp_path / shim).read_bytes() == (ROOT / shim).read_bytes()
