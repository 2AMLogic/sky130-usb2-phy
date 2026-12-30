#!/usr/bin/env python3
"""Run the physical checks for layout/analog/se_receiver_dp (issue #221).

    python3 layout/analog/se_receiver_dp/run_checks.py            # run, write reports
    python3 layout/analog/se_receiver_dp/run_checks.py --record   # also mint the record

The checks, reports and record are produced by the shared runner
layout/analog/run_checks_common.py; this file holds only what is specific to this leaf.
Reports and records stay in this leaf and flow/analog-layout-se_receiver_dp/.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from run_checks_common import main, se_receiver_config  # noqa: E402

CONFIG = se_receiver_config(HERE, __doc__)


if __name__ == "__main__":
    sys.exit(main(CONFIG))
