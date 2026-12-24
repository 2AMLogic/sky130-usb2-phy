#!/usr/bin/env python3
"""Render the receiver edge-skew testbench inputs from one shared source (stdlib only).

`sim/receiver-edge-skew` drives the three full-speed receiver leaves (the differential
receiver and the D+ / D- single-ended receivers) from one D+/D- stimulus at two line edge
rates and three pad crossover voltages, and times each output's crossing of VDD/2 against
the others. That is 6 (edge rate, crossover) sets x 2 transition directions x 15
measurements, every one named by the same three tags, so the deck and the tb.json are
rendered from one parameterisation rather than hand-copied 180 times.

    python3 make_receiver_skew_tb.py           # rewrite the two files
    python3 make_receiver_skew_tb.py --check   # exit 1 if a committed file is stale
"""

import json
import sys
from pathlib import Path

SIM = Path(__file__).resolve().parent
DERIVED_BY = "* Derived by sim/make_receiver_skew_tb.py; do not edit by hand."
EXP = "receiver-edge-skew"

#: 10 %-90 % line edge time (ns): the two bounds of the ratified rise/fall row.
EDGES = {"e4": 4.0, "e20": 20.0}
#: Pad crossover voltage (V): the two bounds and the midpoint of the ratified crossover row.
CROSSOVERS = {"c1p3": 1.3, "c1p65": 1.65, "c2p0": 2.0}
#: Transition starts (ns): J -> K at T_JK, K -> J at T_KJ; the window ends at T_END.
T_JK, T_KJ, T_END = 100.0, 200.0, 300.0
#: Measurement windows (ns) per transition: wide enough for the earliest skewed ramp start
#: (T_JK - T/3 at 20 ns and 2.0 V on 3.0 V) and the latest settled output.
WINDOWS = {"jk": (90.0, 180.0), "kj": (190.0, 290.0)}
LOAD_F = 50.0
MAX_STEP = "10p"
#: output node -> the design cell that drives it
OUTPUTS = {"rxd": "differential_receiver", "rxdp": "se_receiver_dp", "rxdm": "se_receiver_dm"}
#: the crossing direction of each output in each transition (J: RXD=1 RXDP=1 RXDM=0, K: the complement)
DIRECTION = {"jk": {"rxd": "FALL", "rxdp": "FALL", "rxdm": "RISE"},
             "kj": {"rxd": "RISE", "rxdp": "RISE", "rxdm": "FALL"}}
#: for each transition, the single-ended output that ends the both-low interval (it rises in J -> K,
#: falls in K -> J) and the one that starts it (the other way round); both-high is the mirror
SE_ORDER = {"jk": ("t_rxdm", "t_rxdp"), "kj": ("t_rxdp", "t_rxdm")}
CROSS_TOL_V = 0.01
SAME_TOL_NS = 0.001
#: Row 6-17's window (DR-0017, ratified 2026-12-23 for that row alone): each single-ended output
#: switches within 3 `clk_144` cycles of RXD's edge, on either side. 3 / 144 MHz = 20.8333 ns,
#: rounded down. spec_limits.ROW_BOUNDS["6-17"] carries the same number and the runner fails
#: closed if the two drift apart.
SKEW_WINDOW_NS = 20.833


def ramp_ns(edge_key):
    """Full 0 -> VDD ramp time: 10 %-90 % of a linear ramp is 0.8 of it."""
    return EDGES[edge_key] / 0.8


def sets():
    for e in EDGES:
        for c in CROSSOVERS:
            yield f"{e}_{c}", e, c


def skew_expr(e, c):
    """The D- ramp displacement as a ngspice expression: T x (1 - 2 Vx / VDD), in seconds."""
    return f"{ramp_ns(e):g}n*(1-2*v(vx_{e}_{c})/v(vdd))"


def window(d):
    lo, hi = WINDOWS[d]
    return f"FROM={lo:g}n TO={hi:g}n"


def deck():
    lines = [
        DERIVED_BY,
        f"* {EXP} -- edge timing skew between the three full-speed receiver outputs",
        "*",
        "* Circuit body for `klt sim`. The design netlists (design/netlist/differential_receiver.spice,",
        "* design/netlist/se_receiver_dp.spice, design/netlist/se_receiver_dm.spice) are appended by the",
        '* runner (tb.json "include") and frozen into the immutable snapshot. The request supplies the',
        "* .lib corner section, .temp and the supply value of `vsup` (3.0 / 3.3 / 3.6 V).",
        "*",
        "* One D+/D- pair per (edge rate, crossover) set, ideal sources, feeding all three receivers so",
        "* the three outputs of a set see the same stimulus. Line levels are 0 V and the corner supply.",
        "* J state (D+ high, D- low) until 100 ns, J -> K at 100 ns, K state until 200 ns, K -> J at 200 ns.",
        "*",
        "* Both lines are linear ramps of the same slope (10 %-90 % in 4 ns or 20 ns, so a 5 ns or 25 ns",
        "* full ramp T). The D- ramp is displaced by delta = T x (1 - 2 Vx / VDD) relative to the D+ ramp",
        "* (leading for Vx above mid-rail, lagging below), so D+ and D- cross at the absolute voltage Vx",
        "* (1.3 / 1.65 / 2.0 V, the node vx_<set>) in both transitions at every corner supply. Node j_<edge>",
        "* is the D+ unit waveform (1 = J, 0 = K).",
        "*",
        "* The measurement ends at the 3.3 V receiver outputs: 50 fF to ground on each (an on-chip logic",
        "* fanout assumption, stated so the result can be reproduced), logic threshold VDD/2 (node half).",
        "* Pad, package, cable, termination, level shifter and interconnect are not modelled.",
        "",
        "vsup vdd 0 dc 3.3",
        "ehalf half 0 vol='v(vdd)/2'",
        "",
    ]
    for e in EDGES:
        t = ramp_ns(e)
        lines += [f"* ---- D+ unit waveform, {EDGES[e]:g} ns edges (T = {t:g} ns) ----",
                  f"bj_{e} j_{e} 0 v='max(1-min(max((time-{T_JK:g}n)/{t:g}n,0),1), "
                  f"min(max((time-{T_KJ:g}n)/{t:g}n,0),1))'",
                  ""]
    for s, e, c in sets():
        sk = skew_expr(e, c)
        t = ramp_ns(e)
        lines += [f"* ---- {EDGES[e]:g} ns edges, crossover {CROSSOVERS[c]:g} V ----",
                  f"vx_{s} vx_{s} 0 dc {CROSSOVERS[c]:g}",
                  f"edp_{s} dp_{s} 0 vol='v(vdd)*v(j_{e})'",
                  f"bdm_{s} dm_{s} 0 v='v(vdd)*min(min(max((time-{T_JK:g}n-{sk})/{t:g}n,0),1), "
                  f"1-min(max((time-{T_KJ:g}n+{sk})/{t:g}n,0),1))'",
                  f"xd_{s} vdd 0 dp_{s} dm_{s} rxd_{s} differential_receiver",
                  f"xp_{s} vdd 0 dp_{s} rxdp_{s} se_receiver_dp",
                  f"xm_{s} vdd 0 dm_{s} rxdm_{s} se_receiver_dm",
                  f"crxd_{s} rxd_{s} 0 {LOAD_F:g}f",
                  f"crxdp_{s} rxdp_{s} 0 {LOAD_F:g}f",
                  f"crxdm_{s} rxdm_{s} 0 {LOAD_F:g}f",
                  ""]
    return "\n".join(lines).rstrip("\n") + "\n"


def tb_spec():
    measure, checks = {}, {}

    def add(name, spice, scale=None):
        measure[name] = {"spice": spice}
        if scale is not None:
            measure[name]["scale"] = scale

    for s, e, c in sets():
        for d in WINDOWS:
            w = window(d)
            tag = f"{s}_{d}"
            add(f"t_pad_{tag}_ns", f".meas tran t_pad_{tag}_ns WHEN v(dp_{s})=v(dm_{s}) CROSS=1 {w}", 1e9)
            add(f"v_pad_{tag}_v", f".meas tran v_pad_{tag}_v FIND v(dp_{s}) WHEN v(dp_{s})=v(dm_{s}) CROSS=1 {w}")
            checks[f"v_pad_{tag}_v"] = {"min": CROSSOVERS[c] - CROSS_TOL_V, "max": CROSSOVERS[c] + CROSS_TOL_V}
            for o in OUTPUTS:
                add(f"t_{o}_{tag}_ns", f".meas tran t_{o}_{tag}_ns WHEN v({o}_{s})=v(half) {DIRECTION[d][o]}=1 {w}", 1e9)
                add(f"t_{o}_first_{tag}_ns", f".meas tran t_{o}_first_{tag}_ns WHEN v({o}_{s})=v(half) CROSS=1 {w}", 1e9)
                add(f"t_{o}_last_{tag}_ns", f".meas tran t_{o}_last_{tag}_ns WHEN v({o}_{s})=v(half) CROSS=LAST {w}", 1e9)
                for k in ("first", "last"):
                    checks[f"t_{o}_{k}_{tag}_ns"] = {"same_as": {"measure": f"t_{o}_{tag}_ns", "tol": SAME_TOL_NS}}
            for o in ("rxdp", "rxdm"):
                add(f"off_{o[-2:]}_{tag}_ns",
                    f".meas tran off_{o[-2:]}_{tag}_ns PARAM='t_{o}_{tag}_ns - t_rxd_{tag}_ns'", 1e9)
                checks[f"off_{o[-2:]}_{tag}_ns"] = {"min": -SKEW_WINDOW_NS, "max": SKEW_WINDOW_NS}
            late, early = SE_ORDER[d]
            add(f"both_low_{tag}_ns",
                f".meas tran both_low_{tag}_ns PARAM='max(0, {late}_{tag}_ns - {early}_{tag}_ns)'", 1e9)
            add(f"both_high_{tag}_ns",
                f".meas tran both_high_{tag}_ns PARAM='max(0, {early}_{tag}_ns - {late}_{tag}_ns)'", 1e9)
    return measure, checks


def method():
    return [
        f"Stimulus: one ideal D+/D- pair per (edge rate, crossover) set, line levels 0 V and the corner supply (so the input never exceeds the receiver's own rail); J state (D+ high, D- low) until {T_JK:g} ns, J -> K transition starting at {T_JK:g} ns, K state until {T_KJ:g} ns, K -> J starting at {T_KJ:g} ns, J to the end of the {T_END:g} ns window. Each line is a linear ramp whose 10 %-90 % time is {EDGES['e4']:g} ns (`e4`) or {EDGES['e20']:g} ns (`e20`), the two bounds of the ratified rise/fall row; both lines of a set have the same slope.",
        f"Crossover voltage: the D- ramp is displaced in time by delta = T x (1 - 2 Vx / VDD) against the D+ ramp (T the full ramp time), leading for Vx above mid-rail and lagging below, so D+ and D- cross at the absolute voltage Vx in both transitions at every corner supply: Vx in {{1.3, 1.65, 2.0}} V (`c1p3`, `c1p65`, `c2p0`), the two bounds and the midpoint of the ratified crossover row. The crossover actually obtained is measured (`v_pad_*_v`: D+ at v(dp) = v(dm)) and must lie within +/-{CROSS_TOL_V * 1000:g} mV of the nominal Vx.",
        f"Loads and thresholds: {LOAD_F:g} fF from each receiver output to ground, an on-chip logic fanout assumption stated for reproduction (no load is ratified); each output's crossing is its crossing of VDD/2 of the corner supply (node `half`), the decision level the other receiver benches use. Transient window 0-{T_END:g} ns, max step {MAX_STEP}. The measurement ends at the receiver outputs: pad, package, cable, termination, level shifter and interconnect are not modelled.",
        f"Times (`*_ns`, from the start of the window, linearly interpolated between time points, each within its transition window, J -> K {WINDOWS['jk'][0]:g}-{WINDOWS['jk'][1]:g} ns and K -> J {WINDOWS['kj'][0]:g}-{WINDOWS['kj'][1]:g} ns): `t_pad_*` the D+/D- crossover; `t_rxd_*` RXD through VDD/2, falling in J -> K and rising in K -> J; `t_rxdp_*` RXDP the same way; `t_rxdm_*` RXDM rising in J -> K and falling in K -> J.",
        f"Flags. A crossing the simulator cannot find (an output that never reaches VDD/2 in its window) is a missing measurement and fails the corner (harness rule). `t_*_first_*` (CROSS=1, either direction) and `t_*_last_*` (CROSS=LAST, either direction) must each equal the directed crossing within {SAME_TOL_NS * 1000:g} ps (`same_as`), so an output that crosses VDD/2 more than once (chatter) or whose first crossing runs the wrong way (a wrong initial state, a glitch) fails the corner and is named under Failures.",
        "Offsets: `off_dp_*` = t_rxdp - t_rxd and `off_dm_*` = t_rxdm - t_rxd, signed, positive when the single-ended output reaches VDD/2 after RXD.",
        "Both-low interval: `both_low_*` = the time within the transition for which RXDP and RXDM are both below VDD/2: max(0, t_rxdm - t_rxdp) for J -> K (RXDP falls, then RXDM rises) and max(0, t_rxdp - t_rxdm) for K -> J (RXDM falls, then RXDP rises); zero when the two do not overlap. `both_high_*` is the mirror image, the time for which both read high (an SE1 indication): max(0, t_rxdp - t_rxdm) for J -> K and max(0, t_rxdm - t_rxdp) for K -> J. The two never overlap, and both_low - both_high = off_dm - off_dp (J -> K) or off_dp - off_dm (K -> J). Which side the overlap falls on is an outcome of the measurement, not an assumption of the bench, so both are reported.",
        f"Row 6-17 window (DR-0017, ratified 2026-12-23 for that row alone): each single-ended output switches within 3 `clk_144` cycles of RXD's edge, on either side, so every `off_dp_*` and `off_dm_*` must lie within +/-{SKEW_WINDOW_NS:g} ns (3 / 144 MHz = 20.8333 ns, rounded down), late or early. The window was ratified after the measurements it grades (record 20261221-193725-dbac1c8) and grades each offset against RXD, which the row's text does not name. `both_low_*`, `both_high_*`, the crossing times `t_*` and the stimulus times `t_pad_*` carry no bound and are reported, not graded: the ruling gives no limit for the two overlap intervals or for RXD's own delay.",
        f"Cross-check (issue #871): `sim/{EXP}/recompute.py` re-derives the offsets and the two intervals of one corner from the waveform itself -- every simulator time point of a local single-corner run of the same netlist, each crossing linearly interpolated between the bracketing points -- and compares them with that run's `.meas` values and with the recorded values of this record at the corner; the case and its result are stated in sim/README.md under `{EXP}`.",
    ]


def tb_spec_full():
    measure, checks = tb_spec()
    return {
        "name": EXP,
        "description": "sky130 full-speed receivers (design/differential_receiver.sch, design/se_receiver_dp.sch, design/se_receiver_dm.sch) driven by one D+/D- J <-> K stimulus at 4 ns and 20 ns line edge rates and 1.3 / 1.65 / 2.0 V pad crossover voltages, across the 45-point PVT matrix: the time of each output's VDD/2 crossing against the others, each single-ended-to-differential offset graded against row 6-17's window (DR-0017).",
        "claim": "Edge timing skew between the three full-speed receiver outputs (RXD from the differential receiver, RXDP and RXDM from the single-ended receivers) responding to the same D+/D- J-to-K and K-to-J transitions at 4 ns and 20 ns line edge rates and 1.3 / 1.65 / 2.0 V pad crossover voltages over the 45-point PVT matrix, with 50 fF on each output: signed offsets of RXDP and RXDM from RXD at VDD/2, and the intervals within each transition during which both single-ended outputs read low, or both read high. The analog side of spec row 6-17, the single-ended receiver output interface to the UTMI layer (DR-0017): each single-ended output switches within 3 clk_144 cycles (20.833 ns at 144 MHz) of RXD's edge, on either side, graded on the 24 offsets at every corner; the two overlap intervals are reported, not graded. Schematic measurement at the stated loading. Schematic-level, deterministic, no mismatch (no Monte Carlo), no passive-process spread, no pad, package, cable, level-shifter or interconnect model, no layout parasitics; not a signoff claim.",
        "netlist": "receiver_skew_tb.spice",
        "include": [
            "../../../design/netlist/differential_receiver.spice",
            "../../../design/netlist/se_receiver_dp.spice",
            "../../../design/netlist/se_receiver_dm.spice",
        ],
        "analysis": {"kind": "tran", "args": f"{MAX_STEP} {T_END:g}n"},
        "timeout_s": 900,
        "measure": measure,
        "checks": checks,
        "record": {
            "netlist_provenance": "schematic-derived netlists: xschem exports of design/differential_receiver.sch, design/se_receiver_dp.sch and design/se_receiver_dm.sch (design/netlist/differential_receiver.spice, se_receiver_dp.spice, se_receiver_dm.spice, byte-identical to the decks frozen in the snapshot below) plus the testbench deck; no layout, no parasitic extraction",
            "statistical_convention": "deterministic PVT corners only (5 process x 3 temperature x 3 supply); mismatch / Monte Carlo was NOT run, so receiver offset from device mismatch is not covered by this record. The five sky130 process sections all load the typical resistor and capacitor parameters, so the VREF divider's sheet-resistance spread is not covered either; resistor temperature coefficients are.",
            "bounds": "the engineering criteria in the Method section (tb.json checks: crossing flags and the stimulus crossover voltage) and the ratified row 6-17 window (DR-0017: each of the 24 single-ended-to-differential offsets within +/-20.833 ns); the overlap intervals and the crossing times carry no bound",
            "footer": "Scope: schematic-level timing evidence for the three receiver leaves at the stated stimulus and loading, graded for row 6-17's window alone (each single-ended output against RXD, DR-0017). It claims no absolute receiver delay and no bound on the both-low or both-high interval, and does not claim layout, DRC/LVS, mismatch, passive-process spread, pad, package, cable, level shifting, interconnect or signoff, and does not relax any target. A FAIL record is evidence of failure, not compliance.",
            "detailed": True,
            "method": method(),
        },
    }


def targets():
    out = tb_spec_full()
    yield f"{EXP}/testbench/tb.json", json.dumps(out, indent=2) + "\n"
    yield f"{EXP}/testbench/receiver_skew_tb.spice", deck()


def main(argv):
    check = "--check" in argv
    stale = []
    for rel, text in targets():
        dst = SIM / rel
        if check:
            if dst.is_file() and dst.read_text() == text:
                continue
            stale.append(rel)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(text)
    if stale:
        print("stale testbench inputs (rerun without --check to rewrite):", file=sys.stderr)
        for rel in stale:
            print(f"  sim/{rel}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
