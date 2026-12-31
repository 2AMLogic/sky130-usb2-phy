"""Exercise the generators as modules from the repository root."""

import subprocess
import sys
from pathlib import Path

import pytest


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
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )
