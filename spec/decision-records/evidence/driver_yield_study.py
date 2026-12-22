"""Summarize the original klt worker report(s) for one row of DR-0015."""

import argparse
import json
import math
from pathlib import Path
from statistics import fmean, stdev
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from sim.harness import matrix

SPEC = json.loads((ROOT / "sim/driver-matching-mismatch/testbench/mc.json").read_text())
LIMITS = {name: bounds for rcv in SPEC["receivers"] for name, bounds in rcv["limits"].items()}
# sqrt(df / chi2.ppf(p, df)), p = 0.975 and 0.025, df = n - 1
SD_FACTORS = {100: (0.87800685, 1.16167526), 400: (0.93517227, 1.07455905)}


def read_corners(paths):
    for path in paths:
        for row in json.loads(path.read_text())["corners"]:
            if row["status"] not in ("pass", "fail"):
                raise ValueError(f"{path}: incomplete corner {row['corner_id']}")
            values = {}
            for m in row["measurements"]:
                name = m["name"]
                if name in LIMITS:
                    if (name in values or m["status"] not in ("pass", "fail")
                            or type(m["value"]) not in (int, float) or not math.isfinite(m["value"])):
                        raise ValueError(f"{path}: invalid {name} at {row['corner_id']}")
                    values[name] = m["value"]
            if values.keys() != LIMITS.keys():
                raise ValueError(f"{path}: missing measurements at {row['corner_id']}")
            point = (row["process"], row["temperature_c"], row["supply_v"]["vsup"])
            yield point, row.get("monte_carlo"), values


def grid(path):
    points = {}
    for point, mc, values in read_corners([path]):
        if mc is not None or point in points:
            raise ValueError(f"unexpected sample or duplicate point {point}")
        points[point] = values
    if set(points) != set(matrix.load().points()):
        raise ValueError("incomplete or unexpected 45-point grid")
    for receiver in SPEC["receivers"]:
        entries = [(values[name], name, matrix.corner_id(*point))
                   for point, values in points.items() for name in receiver["limits"]]
        for label, extreme in (("min", min), ("max", max)):
            value = extreme(v for v, _, _ in entries)
            ties = [f"{name} at {corner}" for v, name, corner in entries if v == value]
            print(f"{receiver['id']} {label}: {value:g} ({', '.join(ties)})")


def mismatch(corner, n, paths):
    expected = next(c for c in SPEC["corners"] if c["id"] == corner)
    point = (expected["process"], expected["temperature_c"], expected["supply_v"])
    samples = {}
    for observed, mc, values in read_corners(paths):
        if observed != point or not mc:
            raise ValueError(f"expected a mismatch sample at {point}, found {observed}")
        index = mc["sample_index"]
        if type(index) is not int or index in samples:
            raise ValueError(f"invalid or duplicate sample index {index}")
        samples[index] = values
    if set(samples) != set(range(n)):
        raise ValueError(f"expected sample indices 0 through {n - 1}")
    print(f"{corner}: {n} distinct samples (indices 0 through {n - 1})")
    low, high = SD_FACTORS[n]
    for name, bounds in LIMITS.items():
        values = [samples[i][name] for i in range(n)]
        outside = [(i, v) for i, v in enumerate(values) if not bounds["min"] <= v <= bounds["max"]]
        sd = stdev(values)
        print(f"{name}: mean={fmean(values):.6f} sd={sd:.6f} 95% CI=[{sd*low:.6f}, {sd*high:.6f}] "
              f"range=[{min(values):g}, {max(values):g}] inside={n-len(outside)}/{n}")
        if name.startswith("vcross"):
            for i, value in outside:
                print(f"  sample {i}: {value:g} V")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("grid").add_argument("report", type=Path)
    mc = modes.add_parser("mismatch")
    mc.add_argument("corner", choices=[c["id"] for c in SPEC["corners"]])
    mc.add_argument("n", type=int, choices=SD_FACTORS)
    mc.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    if args.mode == "grid":
        grid(args.report)
    else:
        mismatch(args.corner, args.n, args.reports)


if __name__ == "__main__":
    main()
