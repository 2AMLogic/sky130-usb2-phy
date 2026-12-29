#!/usr/bin/env python3
"""Post-layout (klt pex) runner for the differential_receiver leaf. See sim/README.md.

The shared runner handles the flow (klt pex submission, the schematic-leg
equivalence gate against this leaf's committed record, netlist-snapshot freeze,
evidence staging) for every leaf in sim/harness/pex_runner.py. The gate is in
sim/harness/pex_equivalence.py. The extracted leg is graded against the
sensitivity bench's checks at each requested supply in grading.json.

- leaf/layout: differential_receiver
  (layout/analog/differential_receiver/differential_receiver.gds)
- request: testbench/tb.json, the sensitivity bench re-run at tt_27c_3.30v and
  at sf_100c_3.00v, the binding corner of the committed 45-point schematic
  record (18 measurements per corner, 36 equivalence rows)
- full request: testbench/tb-full.json, all 45 corners (810 rows)
- committed schematic reference: sim/diff-receiver-sensitivity/corners/
  20261020-172719-ca4a45a/report.json

    python3 sim/diff-receiver-pex/run.py --dry-run    # pre-flight, no extraction
    python3 sim/diff-receiver-pex/run.py              # batch run, equivalence gate, staging

Evidence is staged for `python3 sim/run_store_evidence.py diff-receiver-pex
<stage-dir>`.
"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))

from harness import results  # noqa: E402
from harness.pex_runner import Bench, grade_corners, main  # noqa: E402
from harness.se_receiver_pex import summarize  # noqa: E402


def grade_extracted(cfg: Bench, envelope: dict, tb: dict) -> dict:
    """Apply the sensitivity bench's checks, including its supply-relative RXD limits."""
    sensitivity = json.loads((cfg.reference_report.parents[2] / "testbench/tb.json").read_text())

    def corner(cid, supply, raw):
        measured = results.scaled_measurements(raw.items(), sensitivity["measure"])
        checks = []
        for name, rule in sensitivity["checks"].items():
            passed = name in measured and not results.rule_problems(name, rule, measured, supply)
            # Report limits in the same units as the scaled value, resolving VDD per corner.
            factor = supply if rule.get("per_supply") else 1.0
            checks.append({
                "corner_id": cid,
                "check": name,
                "value": measured.get(name),
                "bound": {key: rule[key] * factor for key in ("min", "max") if key in rule},
                "verdict": "pass" if passed else "FAIL",
            })
        return {"checks": checks}

    return grade_corners(cfg, envelope, tb, corner)


BENCH = Bench(
    leaf="differential_receiver",
    bench="diff-receiver-pex",
    grade_extracted=grade_extracted,
    summarize=summarize,
    reference_report=REPO / "sim/diff-receiver-sensitivity/corners/20261020-172719-ca4a45a/report.json",
)

if __name__ == "__main__":
    raise SystemExit(main(BENCH))
