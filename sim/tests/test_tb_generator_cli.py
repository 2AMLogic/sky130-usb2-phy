"""The generators' command line: committed-file freshness from the repository root, and arguments."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import tb_targets

ROOT = Path(__file__).resolve().parents[2]
# One deck rendered by each generator that takes its arguments through tb_targets.
DECKS = {
    "make_se_receiver_tb": "se-receiver-dp-thresholds/testbench/se_rx_dp_tb.spice",
    "make_receiver_skew_tb": "receiver-edge-skew/testbench/receiver_skew_tb.spice",
    "make_driver_pex_tb": "diff-driver-pex/testbench/driver_sq_pex_tb.spice",
    "make_dplus_pullup_load_tb": "dplus-pullup-load-14k25/testbench/dplus_pullup_load_14k25_tb.spice",
}


@pytest.mark.parametrize("generator", [
    "make_se_receiver_tb",
    "make_receiver_skew_tb",
    "make_driver_pex_tb",
    "make_dplus_pullup_load_tb",
    "make_pex_dut_shims",
])
def test_module_check_from_repo_root(generator):
    # Ignore PYTHONPATH and site packages so only the repo root supplies sim.
    subprocess.run(
        [sys.executable, "-E", "-S", "-m", f"sim.{generator}", "--check"],
        cwd=ROOT,
        check=True,
    )


@pytest.mark.parametrize("generator", ["make_se_receiver_tb", "make_receiver_skew_tb"])
def test_script_check_from_repo_root(generator):
    subprocess.run(
        [sys.executable, str(ROOT / "sim" / f"{generator}.py"), "--check"],
        cwd=ROOT,
        check=True,
    )


@pytest.mark.parametrize("path_entry, package", [(".", "sim."), ("sim", "")])
def test_pullup_generator_import_loads_no_runner(path_entry, package):
    # spec_limits imports this generator while the PVT runner is initializing, so
    # a generator dependency on either runner is a cycle. A fresh process shows it.
    code = f"""
import sys
sys.path.insert(0, {path_entry!r})
import {package}make_dplus_pullup_load_tb
loaded = {{"{package}harness.runner", "{package}harness.pex_runner"}} & set(sys.modules)
assert not loaded, loaded
"""
    subprocess.run([sys.executable, "-E", "-S", "-c", code], cwd=ROOT, check=True)


@pytest.fixture
def scratch(tmp_path):
    """A copy of all the generators import, read and write, so that one run from it stays in it."""
    (tmp_path / "sim").mkdir()
    for script in (ROOT / "sim").glob("*.py"):
        shutil.copy(script, tmp_path / "sim")
    for source in (ROOT / "sim/harness", ROOT / "design/netlist", *(ROOT / "sim").glob("*/testbench")):
        shutil.copytree(source, tmp_path / source.relative_to(ROOT), ignore=shutil.ignore_patterns("__pycache__"))
    return tmp_path


def run(root, form, generator, *argv):
    target = [f"sim/{generator}.py"] if form == "script" else ["-m", f"sim.{generator}"]
    return subprocess.run([sys.executable, "-E", "-S", *target, *argv], cwd=root, capture_output=True, text=True)


@pytest.mark.parametrize("form", ["script", "module"])
@pytest.mark.parametrize("generator", DECKS)
def test_only_a_refresh_rewrites_a_stale_deck(scratch, generator, form):
    # #2038: `--help` and a misspelt `--check` refreshed, silently replacing a hand-edited deck.
    deck = scratch / "sim" / DECKS[generator]
    committed = deck.read_bytes()
    deck.write_bytes(committed + b"* hand edit\n")

    def benches():
        return {path: (path.read_bytes(), path.stat().st_mtime_ns)
                for path in (scratch / "sim").glob("*/testbench/*") if path.is_file()}

    stale = benches()
    shown = run(scratch, form, generator, "--help")
    assert shown.returncode == 0 and shown.stdout.startswith("usage: ") and "--check" in shown.stdout
    assert benches() == stale
    refused = run(scratch, form, generator, "--chek")
    assert refused.returncode == 2 and "usage: " in refused.stderr and "--chek" in refused.stderr
    assert benches() == stale
    checked = run(scratch, form, generator, "--check")
    assert checked.returncode == 1 and f"sim/{DECKS[generator]}" in checked.stderr
    assert benches() == stale

    assert run(scratch, form, generator).returncode == 0
    assert deck.read_bytes() == committed
    assert run(scratch, form, generator, "--check").returncode == 0


def test_pullup_mm_netlist_only_refreshes_without_arguments(scratch):
    # This standalone generator has its own parser, independent of tb_targets.
    generator = "dplus-pullup-mismatch/testbench/make_mm_netlist"
    bench = (scratch / "sim" / generator).parent
    deck = bench / "dplus_pullup_mm.spice"
    committed = deck.read_bytes()
    deck.write_bytes(committed + b"* hand edit\n")

    def files():
        return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in bench.iterdir() if p.is_file()}

    stale = files()
    shown = run(scratch, "script", generator, "--help")
    assert files() == stale
    assert shown.returncode == 0 and "usage: " in shown.stdout and "--check" in shown.stdout
    for args in [("--chek",), ("--che",), ("check",), ("--check", "extra")]:
        refused = run(scratch, "script", generator, *args)
        assert files() == stale
        assert refused.returncode == 2 and args[-1] in refused.stderr
    assert run(scratch, "script", generator, "--check").returncode == 1
    assert files() == stale

    assert run(scratch, "script", generator).returncode == 0
    assert deck.read_bytes() == committed
    fresh = files()
    assert run(scratch, "script", generator, "--check").returncode == 0
    assert files() == fresh


@pytest.mark.parametrize("preflight", [False, True], ids=["lazy", "preflight"])
@pytest.mark.parametrize(("argv", "code"), [
    (["--help"], 0),
    (["-h"], 0),
    (["--check", "--help"], 0),
    (["--chek"], 2),
    (["--che"], 2),  # not an abbreviation of --check
    (["--check=1"], 2),
    (["--check", "now"], 2),
    (["check"], 2),
    ([""], 2),
])
def test_arguments_are_settled_before_any_target_is_rendered(tmp_path, argv, code, preflight):
    def targets():
        raise AssertionError("rendered a target")
        yield

    with pytest.raises(SystemExit) as stop:
        tb_targets.check_or_write(tmp_path, targets(), argv, create_missing=True, preflight=preflight)
    assert stop.value.code == code
    assert not list(tmp_path.iterdir())
