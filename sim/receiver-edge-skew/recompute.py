#!/usr/bin/env python3
"""Cross-check receiver-edge-skew's `.meas` timing against the waveform itself (issue #871).

The bench's record reports crossing times, offsets and both-low / both-high intervals that
ngspice's `.meas` cards derive. This re-derives the same quantities from the waveform: one
corner of the committed netlist runs locally (a single `ngspice -b`, a debug probe that is
never recorded), every simulator time point of the measured nodes is dumped, and each crossing
is re-found by linear interpolation between its bracketing points -- the arithmetic the `.meas`
cards do, written a second time, so a mis-specified card shows as a disagreement. With
`--report`, the recorded values of a fetched `report.json` are compared at the corner too.

    python3 sim/receiver-edge-skew/recompute.py --corner tt --temp 27 --supply 3.3
    python3 sim/receiver-edge-skew/recompute.py --corner tt --temp 27 --supply 3.3 \
        --report sim/.work/receiver-edge-skew/report.json

Exit 0 when every quantity agrees within TOL_S (crossing times) and TOL_V (crossover voltage)
and every output crosses VDD/2 exactly once per window. Disagreements return 1.
An incomplete pair of pad-crossover timing cards returns 2 before simulation. `crossings`, `derive`,
`parse_wrdata`, `parse_meas`, `windows` and `build_deck` are pure and tested in sim/tests.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
sys.path.insert(0, str(SIM))

from harness import matrix as mx, runner  # noqa: E402
from harness import results as rs  # noqa: E402

EXP = "receiver-edge-skew"
TOL_S = 1e-12      # 1 ps between the waveform and a `.meas` crossing time
TOL_V = 1e-3       # 1 mV on the crossover voltage
DIRECTIONS = {"jk": {"rxd": "fall", "rxdp": "fall", "rxdm": "rise"},
              "kj": {"rxd": "rise", "rxdp": "rise", "rxdm": "fall"}}
PAD_RE = re.compile(r"FROM=([\d.]+)([num]) TO=([\d.]+)([num])")
MEAS_RE = re.compile(r"^(?P<name>\w+)\s*=\s*(?P<value>-?\d+(?:\.\d+)?e[+-]?\d+|failed)\s*$", re.M)
SUPPLY_RE = re.compile(r"^vsup vdd 0 dc \S+", re.M)
UNIT = {"n": 1e-9, "u": 1e-6, "m": 1e-3}


def crossings(t: Iterable[float], y: Iterable[float], lo: float, hi: float) -> list[tuple[float, str]]:
    """The zero crossings of `y` in [lo, hi] in sample order, as (time, 'rise' or 'fall'), each
    time linearly interpolated between its bracketing points."""
    out = []
    for (t0, a), (t1, b) in pairwise(zip(t, y)):
        rising, falling = a <= 0 < b, a >= 0 > b
        if not (rising or falling):
            continue
        tc = t0 + (t1 - t0) * -a / (b - a)
        if lo <= tc <= hi:
            out.append((tc, "rise" if rising else "fall"))
    return out


def interp(t: list[float], y: list[float], x: float) -> float:
    """`y` linearly interpolated at time `x` (the FIND-at-WHEN arithmetic)."""
    for i in range(len(t) - 1):
        if t[i] <= x <= t[i + 1]:
            return y[i] if t[i + 1] == t[i] else y[i] + (y[i + 1] - y[i]) * (x - t[i]) / (t[i + 1] - t[i])
    return float("nan")


def derive(t: list[float], v: dict[str, list[float]], s: str,
           wins: dict[str, tuple[float, float]]) -> dict[str, dict]:
    """The bench's quantities for set `s` in each transition window of `wins`, from waveform
    columns in volts and seconds: transition -> measurement name -> value in the bench's display
    units (ns, V), None where the bench's card would find no crossing. `n_<output>` counts the
    VDD/2 crossings in the window. Each signal is scanned once, over the span of all windows."""
    lo, hi = min(w[0] for w in wins.values()), max(w[1] for w in wins.values())
    scans = {"pad": crossings(t, (a - b for a, b in zip(v[f"dp_{s}"], v[f"dm_{s}"])), lo, hi)}
    for o in ("rxd", "rxdp", "rxdm"):
        scans[o] = crossings(t, (a - h for a, h in zip(v[f"{o}_{s}"], v["half"])), lo, hi)
    return {d: _quantities(t, v, s, d, {n: [e for e in ev if w[0] <= e[0] <= w[1]] for n, ev in scans.items()})
            for d, w in wins.items()}


def _quantities(t: list[float], v: dict[str, list[float]], s: str, d: str,
                events_in: dict[str, list[tuple[float, str]]]) -> dict:
    """`derive`'s quantities for one transition from the crossings inside its window."""
    out: dict = {}
    pad = events_in["pad"]
    tag = f"{s}_{d}"
    out[f"t_pad_{tag}_ns"] = pad[0][0] * 1e9 if pad else None
    out[f"v_pad_{tag}_v"] = interp(t, v[f"dp_{s}"], pad[0][0]) if pad else None
    for o in ("rxd", "rxdp", "rxdm"):
        events = events_in[o]
        directed = next((tc for tc, way in events if way == DIRECTIONS[d][o]), None)
        out[f"n_{o}_{tag}"] = len(events)
        out[f"t_{o}_{tag}_ns"] = None if directed is None else directed * 1e9
        out[f"t_{o}_first_{tag}_ns"] = events[0][0] * 1e9 if events else None
        out[f"t_{o}_last_{tag}_ns"] = events[-1][0] * 1e9 if events else None
    rxd, dp, dm = (out[f"t_{o}_{tag}_ns"] for o in ("rxd", "rxdp", "rxdm"))
    if None not in (rxd, dp, dm):
        out[f"off_dp_{tag}_ns"], out[f"off_dm_{tag}_ns"] = dp - rxd, dm - rxd
        late, early = (dm, dp) if d == "jk" else (dp, dm)
        out[f"both_low_{tag}_ns"], out[f"both_high_{tag}_ns"] = max(0.0, late - early), max(0.0, early - late)
    return out


def parse_wrdata(path: Path, names: list[str]) -> tuple[list[float], dict[str, list[float]]]:
    """ngspice `wrdata` output: one (scale, value) pair per vector per row, every scale column
    the same time axis."""
    t: list[float] = []
    cols: dict[str, list[float]] = {n: [] for n in names}
    with path.open() as f:
        for ln, line in enumerate(f, 1):
            p = line.split()
            if not p:
                continue
            if len(p) != 2 * len(names):
                raise ValueError(f"{path}:{ln}: {len(p)} numbers, expected {2 * len(names)}")
            row = [float(x) for x in p]
            if any(x != row[0] for x in row[0::2]):
                raise ValueError(f"{path}:{ln}: wrdata scale columns differ")
            t.append(row[0])
            for i, n in enumerate(names):
                cols[n].append(row[2 * i + 1])
    return t, cols


def parse_meas(text: str) -> dict[str, float | None]:
    """`.meas` results from an ngspice log: name -> raw value, None for `failed`."""
    return {m["name"]: (None if m["value"] == "failed" else float(m["value"])) for m in MEAS_RE.finditer(text)}


def sets_of(tb: dict) -> list[str]:
    """Require paired pad-crossover cards and return sets in J -> K card order."""
    measures = tb["measure"]
    sets = []
    for name in measures:
        card = re.fullmatch(r"t_pad_(.+)_(jk|kj)_ns", name)
        if card is None:
            continue
        stimulus, direction = card.groups()
        other = "kj" if direction == "jk" else "jk"
        partner = f"t_pad_{stimulus}_{other}_ns"
        if partner not in measures:
            raise ValueError(f"missing pad-crossover card {partner}")
        if direction == "jk":
            sets.append(stimulus)
    if not sets:
        raise ValueError("no pad-crossover timing cards in testbench")
    return sets


def windows(tb: dict, first_set: str) -> dict[str, tuple[float, float]]:
    """The two transition windows in seconds, read from the bench's pad-crossover cards."""
    out = {}
    for d in ("jk", "kj"):
        m = PAD_RE.search(tb["measure"][f"t_pad_{first_set}_{d}_ns"]["spice"])
        if m[2] != m[4]:
            raise ValueError("FROM and TO in different units")
        out[d] = (float(m[1]) * UNIT[m[2]], float(m[3]) * UNIT[m[4]])
    return out


def build_deck(body: str, lib: str, section: str, temp: float, supply: float, cards: list[str],
               tran: str, wrdata: str, vectors: list[str]) -> str:
    """The corner deck `klt sim` generates (library, body, temperature, `.meas` cards, the
    `alter` + `tran` control block) with a `wrdata` of `vectors` added, for one corner."""
    return "\n".join([
        "* receiver-edge-skew recompute -- local single-corner probe, never recorded",
        f".lib {lib} {section}",
        body.rstrip("\n"),
        f".temp {temp:g}",
        *cards,
        ".control",
        f"alter vsup={supply:g}",
        f"tran {tran}",
        f"wrdata {wrdata} " + " ".join(f"v({n})" for n in vectors),
        "quit",
        ".endc",
        ".end",
        "",
    ])


def _compare(name: str, wave, other, scale: dict) -> tuple[bool, str]:
    """`(agrees, cell)`: `wave` is the recomputed display value; `other` the raw value another
    source reported (None: it reported nothing). `!` marks a disagreement."""
    if other is None:
        return wave is None, f"{'-' if wave is None else 'missing':>12}"
    shown = other * scale[name]
    tol = TOL_V if name.endswith("_v") else TOL_S * scale[name]
    ok = wave is not None and abs(shown - wave) <= tol
    return ok, f"{shown:12.6g}" + ("" if ok else "!")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corner", required=True, help="process section, e.g. tt")
    ap.add_argument("--temp", type=float, required=True)
    ap.add_argument("--supply", type=float, required=True)
    ap.add_argument("--snapshot", type=Path, default=None,
                    help="frozen netlist to run (default: composed from the live testbench and its includes)")
    ap.add_argument("--report", type=Path, default=None, help="a fetched report.json to compare at the corner")
    ap.add_argument("--work", type=Path, default=mx.SIM_DIR / ".work" / EXP / "recompute")
    args = ap.parse_args(argv)

    exp_dir = SIM / EXP
    tb = json.loads((exp_dir / "testbench" / "tb.json").read_text())
    try:
        sets = sets_of(tb)
        win = windows(tb, sets[0])
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    body = args.snapshot.read_text() if args.snapshot else runner.snapshot_body(
        exp_dir / "testbench", tb["netlist"], tb.get("include", [])).decode()
    matrix = mx.load()
    env = runner.check_env(matrix)
    if env["lib_sha256"] != matrix.pdk["lib_sha256"]:
        print("error: installed PDK differs from sim/corners.json", file=sys.stderr)
        return 2
    if not SUPPLY_RE.search(body):
        print("error: netlist has no `vsup vdd 0 dc` card to alter", file=sys.stderr)
        return 2
    tag = mx.corner_id(args.corner, args.temp, args.supply)
    work = args.work / tag
    work.mkdir(parents=True, exist_ok=True)
    names = ["half"] + [f"{n}_{s}" for s in sets for n in ("dp", "dm", "rxd", "rxdp", "rxdm")]
    wr = work / "wave.dat"
    deck = build_deck(body, env["lib"], args.corner, args.temp, args.supply,
                      [m["spice"] for m in tb["measure"].values()], tb["analysis"]["args"], str(wr),
                      names)
    (work / "deck.cir").write_text(deck)
    # one ngspice thread: the fleet pins `num_threads=1` per corner, and on this host the
    # threaded matrix solve is several times slower than the single-threaded one
    proc = subprocess.run(["ngspice", "-b", str(work / "deck.cir")], capture_output=True, text=True,
                          env={**os.environ, "OMP_NUM_THREADS": "1"})
    log = proc.stdout + proc.stderr
    (work / "ngspice.log").write_text(log)
    if not wr.is_file():
        print(f"error: ngspice wrote no waveform (exit {proc.returncode}); log tail:\n{log[-1500:]}", file=sys.stderr)
        return 2
    meas = parse_meas(log)
    t, v = parse_wrdata(wr, names)
    scale = {n: m.get("scale", 1.0) for n, m in tb["measure"].items()}
    recorded: dict = {}
    if args.report:
        rep = json.loads(args.report.read_text())
        c = next((c for c in rep.get("corners") or []
                  if rs.corner_key(c) == mx.key(args.corner, args.temp, args.supply)), None)
        if c is None:
            print(f"error: {args.report} has no corner {tag}", file=sys.stderr)
            return 2
        recorded = {m["name"]: m["value"] for m in c.get("measurements") or []}

    bad = 0
    worst = {"s": 0.0, "v": 0.0}
    print(f"corner {tag}: {len(t)} waveform points; {len(meas)} .meas results; "
          f"recorded values {len(recorded) or 'none'}")
    print(f"{'quantity':<28}{'waveform':>13}{'meas':>13}{'recorded':>13}   (! = disagrees)")
    for s in sets:
        for w in derive(t, v, s, win).values():
            for name, val in w.items():
                if name.startswith("n_"):
                    if val != 1:
                        print(f"{name:<28}{val} crossings of VDD/2: the bench fails this as 'differs from'")
                        bad += 1
                    continue
                ok_m, cell_m = _compare(name, val, meas.get(name), scale)
                if args.report:
                    ok_r, cell_r = _compare(name, val, recorded.get(name), scale)
                    bad += not ok_r
                else:
                    cell_r = ""
                bad += not ok_m
                if meas.get(name) is not None and val is not None:
                    kind = "v" if name.endswith("_v") else "s"
                    worst[kind] = max(worst[kind], abs(meas[name] * scale[name] - val))
                print(f"{name:<28}" + (f"{val:13.6g}" if val is not None else f"{'no crossing':>13}")
                      + cell_m + cell_r)
    print(f"worst |waveform - meas|: {worst['s'] * 1e3:.3g} ps on times, {worst['v'] * 1e3:.3g} mV on the "
          f"crossover voltage (tolerance {TOL_S * 1e12:g} ps, {TOL_V * 1e3:g} mV); disagreements: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
