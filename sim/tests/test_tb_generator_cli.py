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
