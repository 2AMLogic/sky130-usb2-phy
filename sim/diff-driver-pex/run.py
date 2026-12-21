#!/usr/bin/env python3
"""Post-layout (klt pex) runner for the differential_driver leaf. See sim/README.md.

Submits the two committed driver benches restructured for `klt pex` -- the static
bench (testbench/tb-static.json: rows 6-04 VOH, 6-05 VOL, 6-08 output resistance)
and the signal-quality bench (testbench/tb-sq.json: rows 6-06 rise/fall + matching,
6-07 crossover, the decision-record 0008 crossover load) -- each at tt_27c_3.30v
plus its binding corners, against the committed leaf GDS. Each run checks the
schematic leg of its report against that bench's committed 45-point record
(20261020-194710-ca4a45a static, 20261020-181618-ca4a45a signal quality) and
stages an evidence directory for `python3 sim/run_store_evidence.py
diff-driver-pex <stage-dir>`.

    python3 sim/diff-driver-pex/run.py --dry-run    # pre-flight, no extraction
    python3 sim/diff-driver-pex/run.py              # batch runs, equivalence gates, staging
    python3 sim/diff-driver-pex/run.py --bench static    # one bench only

The corner sets are deliberate subsets, not the frozen 45-point matrix (each
bench's binding corner set is derived from its committed record: the corner whose
ratified-row value sits closest to a bound): static = tt + fs_-40c_3.60v (VOH
6-04 binding: voh 3.5929 V vs the 3.6 V bound) + sf_-40c_3.60v (VOL 6-05 and
output-resistance 6-08 binding: vol 0.0690 V, rout_low 29.418 ohm vs the 28 ohm
bound); signal quality = tt + fs_100c_3.60v (crossover 6-07 binding: vcross
1.9933 V vs the 2.0 V bound) + sf_-40c_3.60v (matching 6-06 binding: trf ratio
1.0772 vs the 1.1 bound) + fs_100c_3.00v (matching 6-06 binding: trf ratio
0.9278 vs the 0.9 bound). The full 45-point post-layout runs are named as
follow-up.

The shared runner checks each requested (corner, measurement) pair against the
committed reference. A combined run finishes both benches and returns the first
nonzero exit code. Each bench keeps its own run id suffix for staged evidence
and append-only netlist snapshots.

Both benches extract with `--resistance-graph --resistance-network` (`Bench.resistance_graph`
and `Bench.resistance_network`; klt 0.10.9, which carries klayout-tools#7028, #7029 and
the #9966 fix): each pad lead (DP, DM: one device face and one promoted top-level pin)
then takes the graph-solved resistance between its terminals as its lumped R, where the
legacy per-fragment series sum charged the wide, short contacted device heads along
their long axis (~2 k ohm on klt 0.9.3, ~790 ohm on the legacy kernel of 0.10.0,
against ~27 ohm solved), and every solved multi-terminal net whose faces and landings
map onto the emitted card terminals is written as its Kron-reduced terminal network
in place of the legacy star that record 20261216-232644-c6efd11-static showed still
setting the pad-referred rows on klt 0.10.0. The per-net outcome is read from each
envelope's `extraction.resistance_graph`, never assumed from the flags.
"""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))

from harness.pex_runner import Bench, main  # noqa: E402

BENCHES = (
    Bench(
        leaf="differential_driver", bench="diff-driver-pex", variant="static",
        reference_report=REPO / "sim/driver-static/corners/20261020-194710-ca4a45a/report.json",
        check_nonzero_envelope=True, resistance_graph=True, resistance_network=True,
    ),
    Bench(
        leaf="differential_driver", bench="diff-driver-pex", variant="sq",
        reference_report=REPO / "sim/driver-signal-quality/corners/20261020-181618-ca4a45a/report.json",
        check_nonzero_envelope=True, resistance_graph=True, resistance_network=True,
    ),
)

if __name__ == "__main__":
    raise SystemExit(main(BENCHES))
