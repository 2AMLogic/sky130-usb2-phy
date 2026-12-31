"""Committed-file freshness: run the generators' `--check` from the repository root."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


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
