#!/usr/bin/env python3
"""Render the D+ pull-up host-load endpoint benches and the nominal PEX bench (stdlib only).

`sim/dplus-pullup-tolerance` measures the trimmed pull-up into the nominal 15 kohm host
pull-down and is left as it is. These benches repeat the enabled trim sweep and the disabled
release check with a different resistor from D+ to ground, one bench per applied load
(docs/characterization.md, "External load coverage"; issue #916):

    dplus-pullup-load-14k25   14250 ohm   project host-load fixture, lower endpoint (15 kohm -5 %)
    dplus-pullup-load-15k75   15750 ohm   project host-load fixture, upper endpoint (15 kohm +5 %)
    dplus-pullup-load-24k80   24800 ohm   USB-IF resistor ECN upper bound: interoperability case,
                                          not a project target

The effective resistance is R_eff = R_load x (VPU - V(DP)) / V(DP), so a deck resistor and a
grader resistance that differ would reuse a pad voltage measured at another load. Each bench's
one `ohm` value below is therefore the only source of all three places the load appears: the
deck's resistors, `trim.load_ohm` (sim/harness/trim.py) and the constant in the two `expr`
measurements. The bench slug is derived from the same number. sim/tests/test_dplus_pullup_loads.py
checks the committed files against this renderer and against each other.

What the three benches measure is the nominal bench's own: each takes its DC sweep and the 20
probes it shares with that bench (the pad voltage of every trim code, and the release voltage
and load current at both trim extremes) from the nominal tb.json, so a change there reaches
every load or is reported stale by `--check`. The nominal bench's six other probes read sources
the load decks do not have: the two that force D+ and the four disabled-supply ammeters.

The nominal tolerance bench also supplies the circuit, sweep, raw probes and disabled-voltage
bounds for the two-corner dplus-pullup-pex bench. The PEX deck keeps its header and DUT include,
and its instances use the pin order declared by the included shim.

    python3 make_dplus_pullup_load_tb.py           # refresh the endpoints, PEX request and PEX deck
    python3 make_dplus_pullup_load_tb.py --check   # exit 1 if a committed file is stale
"""

import json
import sys
import textwrap
from pathlib import Path

if __spec__ and __spec__.parent:
    from . import make_pex_dut_shims as shims
    from .harness.pex_inputs import deck_includes, expand_input_path, leading_dut_include
    from .harness.trim import voltage_names
    from .tb_targets import check_or_write, schematic_spice
else:
    import make_pex_dut_shims as shims
    from harness.pex_inputs import deck_includes, expand_input_path, leading_dut_include
    from harness.trim import voltage_names
    from tb_targets import check_or_write, schematic_spice

SIM = Path(__file__).resolve().parent
DERIVED_BY = "* Derived by sim/make_dplus_pullup_load_tb.py; do not edit by hand."
PEX_BENCH = "dplus-pullup-pex"
CODES = 16
#: The ratified row 6-14 window and target (spec/usb2-phy.md section 6), as the nominal bench has them.
LO_OHM, HI_OHM, TARGET_OHM = 1425, 1575, 1500
#: Engineering check for a released D+: the ratified single-ended receiver VIL (row 6-11).
RELEASE_MAX_V = 0.8
#: The disabled-state probes each load repeats: the release voltage and the load current at the
#: all-bypass (d1) and all-zero (d0) trim extremes.
RELEASE_PROBES = ("voff_d1_v", "voff_d0_v", "ioff_d1_na", "ioff_d0_na")

PROJECT_ENDPOINT = "project-fixture-endpoint"
ECN_INTEROP = "ecn-interoperability"

#: Applied load in ohm -> (grade, the words every claim and Method use for it).
LOADS = {
    14250: (PROJECT_ENDPOINT,
            "the lower endpoint of the project host-load fixture (15 kohm -5 %); it is also the lower "
            "bound of the range the USB-IF resistor ECN allows for the host pull-down"),
    15750: (PROJECT_ENDPOINT,
            "the upper endpoint of the project host-load fixture (15 kohm +5 %)"),
    24800: (ECN_INTEROP,
            "the upper bound the USB-IF resistor ECN allows for the host pull-down (Table 7-7 as "
            "amended, 14.25-24.80 kohm): an interoperability case, NOT a project target. The project "
            "fixture stays 15 kohm +/-5 % and adopting 24.80 kohm would need its own decision"),
}


def slug(ohm):
    """`14k25` for 14250 ohm: the kilohm value to two decimals, `k` as the decimal point."""
    if ohm <= 0 or ohm % 10:
        raise ValueError(f"load {ohm} ohm is not a positive multiple of 10 ohm")
    return f"{ohm // 1000}k{ohm % 1000 // 10:02d}"


def bench(ohm):
    return f"dplus-pullup-load-{slug(ohm)}"


def kohm(ohm):
    return f"{ohm / 1000:.2f} kohm"


def r_expr(ohm, code):
    return f"vecmin({ohm}*(v(vdd)-v(dp{code:02d}))/v(dp{code:02d}))"


def nominal_probes(nominal, names, ohm, definition):
    """The nominal bench's probes `names`, in that order, for the bench at `ohm`.

    Each must be a schematic `spice` probe in `definition`, the file `nominal` was read from.
    """
    probes = {}
    for name in names:
        spice = schematic_spice(nominal, name, bench(ohm), "sim/make_dplus_pullup_load_tb.py", definition)
        probes[name] = {**nominal["measure"][name], "spice": spice}
    return probes


def tb_spec(ohm, nominal, definition):
    grade, words = LOADS[ohm]
    load = f"{kohm(ohm)} ({ohm} ohm)"
    row = ("spec/usb2-phy.md section 6 row 'FS device D+ pull-up': 1.5 kohm +/-5 %, i.e. "
           "1.425-1.575 kohm, to 3.0-3.6 V")
    what = (f"with {load} from D+ to ground in place of the nominal 15 kohm host load. Load grade: "
            f"{words}. ({row}.) PASS when at least one trim code at each {{unit}} is inside the "
            f"inclusive window, with the effective resistance computed from the applied {ohm} ohm "
            f"(trim selected at test; a different code may be chosen per {{unit}}), and when the "
            f"disabled pull-up (PU_EN = 0) leaves D+ at or below {RELEASE_MAX_V:g} V into the same "
            f"load at both trim extremes -- the two static states of the analog side of the section "
            f"6 row 'Control interface from UTMI layer' at this load. The {RELEASE_MAX_V:g} V bound "
            "is an engineering check taken from the ratified single-ended receiver VIL (row 6-11), "
            "not a ratified limit of the interface row: a harness check with no envelope limit. The "
            "ratified window and the nominal 15 kohm bench (sim/dplus-pullup-tolerance) are "
            "unchanged. The bench holds PU_EN at 0 or VPU. Schematic-level, deterministic, no "
            "mismatch (no Monte Carlo), no layout parasitics, no regulator, no trim storage; not a "
            "signoff or catalog-tier claim.")
    scope = ("the project host-load fixture's endpoint" if grade == PROJECT_ENDPOINT else
             "an interoperability load outside the project fixture, which this record does not make a "
             "project target")
    method = [
        f"Host load: {load} from D+ to ground on every instance. Load grade: {words}. The nominal 15 "
        "kohm measurement is the separate bench sim/dplus-pullup-tolerance; nothing here replaces it.",
        f"One source for the load: sim/make_dplus_pullup_load_tb.py renders the deck's resistors, "
        f"`trim.load_ohm` and the constant in the two `expr` measurements from the single value "
        f"{ohm} ohm, and sim/tests/test_dplus_pullup_loads.py fails if a committed file disagrees "
        "with the renderer or with another.",
        "Stimulus: 16 pull-up instances (PU_EN = VPU), one per trim code 0..15, TRIM<i> = bit i of "
        "the code (TRIM<i> = 1 shorts ladder segment i, code 0 = maximum resistance). Control inputs "
        "sit at 0 or VPU (the documented control domain). VPU = the swept supply `vsup` (3.0 / 3.3 / "
        "3.6 V).",
        f"Raw measurement: V(DP) per code (`vdp_cNN_v`, DC operating point). Derived by "
        f"sim/harness/trim.py: I_load = V(DP)/{ohm} ohm [A, from D+ into the load]; R_eff = (VPU - "
        "V(DP))/I_load [ohm]. R_eff includes the enable switch, the ladder and the bypass switches. "
        "A code with V(DP) not finite, not > 0 or not < VPU yields no resistance and fails the corner.",
        f"Acceptance (existential over codes, within each corner): at least one code with {LO_OHM} <= "
        f"R_eff <= {HI_OHM} ohm, inclusive bounds, at each unique corner of the selected matrix (45 "
        "for the base experiment, 225 for the resistor-sets variant). The bound is NOT applied to "
        f"every code. All 16 codes must be present and finite at every corner. Best code = smallest "
        f"|R_eff - {TARGET_OHM}|, ties to the lowest code. Missing, duplicate or unexpected corners, "
        "a failed simulation, missing/non-finite code data or a corner with no passing code make the "
        "record FAIL.",
        f"Row 6-14 in the request: the code-0 and code-15 effective resistances are also derived on "
        f"the execution host as `expr` measurements (`r_c00_ohm`, `r_c15_ohm`; ngspice evaluates "
        f"{ohm}*(V(VDD)-V(DP))/V(DP) after the analysis; `vecmin` reduces over the dummy two-point "
        f"sweep, whose points are identical) and carry the row's window as two one-sided limits the "
        f"envelope grades per corner: `r_c00_ohm` >= {LO_OHM} ohm and `r_c15_ohm` <= {HI_OHM} ohm. "
        "The two bounds say the ladder SPANS the window; only the harness trim analysis above "
        "(`n_in_window` >= 1) turns spanning into a code inside it. The record states both verdicts.",
        "Per-corner derived data: `r_cNN_ohm` (all codes), `best_code`, `best_r_ohm`, "
        "`best_err_ohm`, `n_in_window`, `step_cNN_ohm` (R(code-1) - R(code)), `step_min_ohm`, "
        "`step_max_ohm`, `range_ohm` (R(code 0) - R(code 15)), `n_nonmonotonic`.",
        "Limit of the selection: the best code is chosen independently per corner. That shows the "
        "trim range and step cover every corner at this load; it does not show that one calibration "
        "code is valid across voltage, temperature and host load after trim at one condition.",
        f"Disabled state (PU_EN = 0): `voff_d1_v` / `voff_d0_v` = V(DP) with TRIM=1111 / 0000 (both "
        f"trim extremes) and the same {ohm} ohm load. Harness check: D+ at or below "
        f"{RELEASE_MAX_V:g} V at both extremes, i.e. released, not pulled up. {RELEASE_MAX_V:g} V is "
        "an engineering check taken from the ratified single-ended receiver VIL (the "
        "'Single-ended receiver thresholds' row, 6-11), below which a host reads D+ low. The "
        "interface row has no number of its own, so the bound carries no envelope limit. "
        "`ioff_d1_na` / `ioff_d0_na` = current the disabled pull-up delivers into D+ through the "
        "load (positive out of the pull-up); data only, no leakage limit is ratified and none is "
        "applied. The forced-D+ leakage conditions (D+ at 0 V or VPU) do not depend on the load and "
        "stay in sim/dplus-pullup-tolerance.",
        "`range_ohm` (the ladder's trim span) spreading >= 5 % across the grid is a "
        "harness-integrity bound (temperature and MOS corner sections took effect), not a spec row.",
    ]
    variant_extra = [
        "Resistor coverage: each point's process section is one of 25 pinned-library sections = 5 "
        "MOS corners x {typical, ll, hh, hl, lh}; the section -> (MOS file, resistor set, capacitor "
        "set) mapping and the resolved library includes are recorded in evidence.json (`sections`) "
        "and checked by the lint against the approved map. The bare sections `ll`, `hh`, `hl`, `lh` "
        "carry the tt MOS corner. The host load is an ideal resistor and does not move with the "
        "section.",
        "Compatibility: this record is a supplement to, not a replacement for, the 45-point record "
        "at the same load (res_typical only).",
    ]
    trim = {"codes": CODES, "measure_prefix": "vdp_c", "load_ohm": ohm,
            "target_ohm": TARGET_OHM, "lo_ohm": LO_OHM, "hi_ohm": HI_OHM}
    names = voltage_names(trim["measure_prefix"], trim["codes"])
    measure = {
        **nominal_probes(nominal, names, ohm, definition),
        "r_c00_ohm": {"expr": r_expr(ohm, 0)},
        f"r_c{CODES - 1:02d}_ohm": {"expr": r_expr(ohm, CODES - 1)},
        **nominal_probes(nominal, RELEASE_PROBES, ohm, definition),
    }
    footer = (f"Scope: schematic-level electrical evidence for one block at one host load, {load}: "
              f"{scope}. PASS means some trim code per {{unit}} is inside 1.425-1.575 kohm with R_eff "
              f"computed from the applied load, and a disabled pull-up leaves D+ at or below "
              f"{RELEASE_MAX_V:g} V (an engineering check from the row 6-11 VIL). It does not show "
              "that one calibration code survives voltage, temperature and host load, and does not "
              "cover {gap}mismatch, the pull-up supply (VPU is an input), trim storage, layout, "
              "DRC/LVS, extracted parasitics or integrated-PHY behaviour. It does not relax any "
              "target. A FAIL record is evidence of failure, not compliance.")
    return {
        "name": bench(ohm),
        "description": f"sky130 trimmed D+ pull-up (design/dplus_pullup.sch): effective pull-up "
                       f"resistance at every one of the 16 trim codes and the disabled release level, "
                       f"with {load} from D+ to ground, across the 45-point PVT matrix.",
        "claim": "Effective D+ pull-up resistance of the sky130 trimmed pull-up over the 45-point "
                 "PVT matrix " + what.format(unit="corner"),
        "netlist": f"dplus_pullup_load_{slug(ohm)}_tb.spice",
        "include": ["../../../design/netlist/dplus_pullup.spice"],
        "analysis": nominal["analysis"],
        "timeout_s": 900,
        "measure": measure,
        "trim": trim,
        "checks": {
            "voff_d1_v": {"max": RELEASE_MAX_V},
            "voff_d0_v": {"max": RELEASE_MAX_V},
            "r_c00_ohm": {"min": float(LO_OHM)},
            f"r_c{CODES - 1:02d}_ohm": {"max": float(HI_OHM)},
            "range_ohm": {"min_spread_pct": 5.0},
        },
        "record": {
            "netlist_provenance": "schematic-derived netlist: xschem export of design/dplus_pullup.sch "
                                  "(design/netlist/dplus_pullup.spice, inlined in the snapshot below) "
                                  "plus the rendered testbench deck; no layout, no parasitic extraction",
            "statistical_convention": "deterministic PVT corners only (5 process x 3 temperature x 3 "
                                      "supply); mismatch / Monte Carlo was NOT run. The process "
                                      "sections of the pinned PDK select the typical resistor "
                                      "parameter set at every process corner "
                                      "(res_typical__cap_typical), so this grid exercises the MOS "
                                      "corners and temperature on the ladder, not the resistor "
                                      "sheet-resistance spread",
            "bounds": "the ratified limits and engineering criteria in the Method section (tb.json "
                      "trim and checks)",
            "footer": footer.format(unit="corner", gap="resistor sheet-resistance spread, "),
            "detailed": True,
            "corner_table": ["best_code", "best_r_ohm", "n_in_window", "r_c00_ohm",
                             f"r_c{CODES - 1:02d}_ohm", "voff_d1_v", "voff_d0_v"],
            "method": method,
        },
        "variants": {
            "resistor-sets": {
                "matrix_id": "pvt225-mos-rc",
                "claim": "Effective D+ pull-up resistance of the sky130 trimmed pull-up over the "
                         "225-point resistor-set matrix (the 45 temperature/supply/MOS points of the "
                         "base experiment repeated for each of the five pinned-library "
                         "resistor/capacitor parameter sets typical, ll, hh, hl, lh; "
                         "sim/corners-resistor-sets.json, "
                         "spec/decision-records/0005-resistor-sheet-resistance-corner-coverage.md) "
                         + what.format(unit="point"),
                "record": {
                    "statistical_convention": "deterministic corners only (5 MOS corners x 5 "
                                              "resistor/capacitor parameter sets x 3 temperature x 3 "
                                              "supply); mismatch / Monte Carlo was NOT run. The "
                                              "suffixed sections (ll, hh, hl, lh) select the pinned "
                                              "library's res_low/res_high and cap_low/cap_high sets "
                                              "together with the matching drawn-width tolerances "
                                              "(tol_*); the ladder resistor (res_generic_po) responds "
                                              "through rp1 and tol_poly, so these are the PDK's own "
                                              "sheet-resistance corners but they are not "
                                              "resistor-only sections, and the PDK ships them as "
                                              "global corners (all resistors move together), not as "
                                              "per-device spread",
                    "method": method + variant_extra,
                    "footer": footer.format(unit="point", gap="per-device resistor spread, "),
                },
            },
        },
    }


def deck(ohm):
    _, words = LOADS[ohm]
    grade_lines = textwrap.wrap(
        " ".join(words.split()), width=92, break_long_words=False, break_on_hyphens=False
    )
    lines = [
        DERIVED_BY,
        f"* {bench(ohm)} -- sky130 trimmed D+ pull-up with {kohm(ohm)} from D+ to ground",
        "*",
        "* Circuit body for `klt sim`. The design netlist (design/netlist/dplus_pullup.spice) is appended",
        "* by the runner (tb.json \"include\") and frozen into the immutable snapshot. The request supplies",
        "* the .lib corner section, .temp and the supply sweep (vsup, which is the pull-up supply VPU).",
        "*",
        f"* Host load: {ohm} ohm from D+ to ground on every instance, in place of the nominal 15 kohm of",
        "* sim/dplus-pullup-tolerance. Load grade:",
        *(f"*   {line}" for line in grade_lines),
        f"* tb.json computes R_eff from this same {ohm} ohm (trim.load_ohm and the two expr measurements).",
        "*",
        "* Enabled (PU_EN = VPU): one instance per trim code (TRIM3..TRIM0 = bits of the code); V(DP) is",
        "* measured raw for every code. Disabled (PU_EN = 0): the all-bypass (d1, TRIM=1111) and all-zero",
        "* (d0, TRIM=0000) trim extremes into the same load, with a 0 V ammeter in series with the load.",
        "",
        "vsup vdd 0 dc 3.3",
        "",
        "* ---- enabled: 16 instances, one per trim code",
    ]
    for k in range(CODES):
        bits = " ".join("vdd" if (k >> i) & 1 else "0" for i in range(4))
        lines += [f"xpu{k:02d} dp{k:02d} vdd 0 vdd {bits} dplus_pullup", f"rld{k:02d} dp{k:02d} 0 {ohm}"]
    lines += [
        "",
        "* ---- disabled (PU_EN = 0), both trim extremes, same load",
        "xpud1 dpd1 vdd 0 0 vdd vdd vdd vdd dplus_pullup",
        f"rldd1 dpd1 dmd1 {ohm}",
        "vmd1 dmd1 0 dc 0",
        "xpud0 dpd0 vdd 0 0 0 0 0 0 dplus_pullup",
        f"rldd0 dpd0 dmd0 {ohm}",
        "vmd0 dmd0 0 dc 0",
        "",
        "* Dummy source the two-point DC sweep (`dc vdum 0 1 1`) runs over: it gives `.meas ... AT=0` an",
        "* interval (see sim/README.md).",
        "vdum dum 0 dc 0",
        "rdum dum 0 1k",
    ]
    return "\n".join(lines) + "\n"


def pex_measurements(nominal):
    # The nominal bench names currents in display units (nA). PEX returns the raw amperes.
    raw_units = {"v": "V", "na": "A"}
    for name, measure in nominal["measure"].items():
        if "expr" in measure:
            continue  # The extracted grader derives resistance from the pad voltages.
        unit = raw_units[name.rsplit("_", 1)[-1]]
        card = {"name": name, "spice": measure["spice"], "unit": unit}
        if name in ("voff_d1_v", "voff_d0_v"):
            card["limits"] = {"max": nominal["checks"][name]["max"]}
        yield card


def pex_deck_target(sim, source, nominal, netlist):
    cell = "dplus_pullup"
    schematic = (source / nominal["netlist"]).read_text()
    if deck_includes(schematic):
        raise ValueError(f"{source}: expected one DUT include supplied through tb.json")
    export = shims.schematic_dut_include(source, nominal)

    named, deck, text = shims.read_pex_deck(sim, PEX_BENCH, netlist, f"* {PEX_BENCH} -- ")
    target, header, _ = leading_dut_include(
        text, f"{named}: expected a single DUT .include before the stimulus")
    shim = named.parent / expand_input_path(target)
    source_pins, target_pins = shims.declared_pins(export, cell), shims.declared_pins(shim, cell)
    if sorted(source_pins) != sorted(target_pins):
        raise ValueError(f"{export} and {shim} declare different pins for {cell}")
    body = shims.reorder_instances(schematic, cell, source_pins, target_pins)
    return deck.relative_to(sim.resolve()).as_posix(), "\n".join(header.splitlines()) + "\n\n" + body


def targets(sim=SIM):
    source = sim / "dplus-pullup-tolerance/testbench"
    definition = source / "tb.json"
    nominal = json.loads(definition.read_text())
    # Every load's probes are looked up here, so one the nominal bench cannot supply is refused
    # before the first target is yielded, and a refresh has then written nothing.
    loads = [(ohm, tb_spec(ohm, nominal, definition)) for ohm in LOADS]
    rel = f"{PEX_BENCH}/testbench/tb.json"
    request = json.loads((sim / rel).read_text())
    request["analysis"] = nominal["analysis"]
    request["measurements"] = list(pex_measurements(nominal))
    yield pex_deck_target(sim, source, nominal, request["netlist"])
    yield rel, json.dumps(request, indent=2) + "\n"

    for ohm, tb in loads:
        yield f"{bench(ohm)}/testbench/tb.json", json.dumps(tb, indent=2) + "\n"
        yield f"{bench(ohm)}/testbench/{tb['netlist']}", deck(ohm)


def main(argv, sim=SIM):
    return check_or_write(sim, targets(sim), argv, create_missing=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
