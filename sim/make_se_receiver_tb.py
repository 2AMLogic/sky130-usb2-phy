#!/usr/bin/env python3
"""Render the receiver testbench inputs from their shared sources (stdlib only).

The D+ and D- threshold experiments (`sim/se-receiver-dp-thresholds`,
`sim/se-receiver-dm-thresholds`) and the D+ / D- Monte Carlo decks of
`sim/se-receiver-mismatch` carry specs that differ only by the leaf identity.
This renders those files from one per-leaf parameterisation, the testbench-side
counterpart of `layout/analog/gen_se_receiver.py` on the layout side of the same
pair. The sibling cross-reference in the threshold decks is its own parameter:
each deck points at the *other* experiment, so the pair is not producible by any
uniform dp->dm substitution of one file.

The short and full PEX requests take their analysis and seven externally visible
measurements from the same threshold spec. Each request supplies its own corners
and execution settings. The deck those requests name shares its stimulus cards with
the threshold and Monte Carlo decks; only the DUT instance line differs. Every
deck wires that line from one pin-to-node map per leaf, keyed in the schematic
export's pin order: the threshold and Monte Carlo decks follow it (the latter moves
only the output node), and the PEX deck takes the keys in the extracted header's
alphabetical order. A PEX deck keeps its own DUT `.include` declaration, which must
resolve to a shim declaring the leaf's pins in that order.

The `se-receiver-mismatch` campaign file likewise takes its sweep and the `spice`
of the probes the threshold bench defines, on the Monte Carlo deck's output node.
Each receiver keeps its own limits, control, corners and execution settings.

The short and full differential receiver PEX requests likewise take their
analysis and all 18 measurements from `sim/diff-receiver-sensitivity`. A
differential request whose derived fields already match keeps its own layout.
The `diff-receiver-mismatch` campaign file takes its sweep and the `spice` of
the nine probes it selects from that same bench, on the sensitivity deck's own
output nodes, and keeps its own limits, control, corners and execution settings.
Its receiver entry names the Monte Carlo deck, which keeps its own header, supply
wiring and skew and takes the six stimulus sources it shares with the sensitivity
deck (`vsup`, `vd`, `ehalf`, `vcm08`, `vcm165`, `vcm25`) from it, in place.
The requests and the campaign read one table of that bench's probes, each looked up
once: a probe needs a nonblank `spice` string and no `expr` key, which the schematic
runner would measure instead, or nothing is written.

The deck those requests select is rendered too: a fixed post-layout preamble (with
the single DUT `.include`) followed by the circuit cards of the sensitivity deck,
its receiver instances reordered to the pin order of the PEX DUT shim.

    python3 make_se_receiver_tb.py           # refresh the testbench inputs
    python3 make_se_receiver_tb.py --check   # exit 1 if a committed file is stale
"""

import json
import sys
from functools import partial
from pathlib import Path

if __spec__ and __spec__.parent:
    from .harness.pex_inputs import deck_includes, expand_input_path
    from .make_pex_dut_shims import (
        COMMENTS, declared_pins, read_pex_deck, reorder_instances, schematic_dut_include,
    )
    from .tb_targets import check_or_write, schematic_spice
else:
    from harness.pex_inputs import deck_includes, expand_input_path
    from make_pex_dut_shims import (
        COMMENTS, declared_pins, read_pex_deck, reorder_instances, schematic_dut_include,
    )
    from tb_targets import check_or_write, schematic_spice

SIM = Path(__file__).resolve().parent
DERIVED_BY = "* Derived by sim/make_se_receiver_tb.py; do not edit by hand."
MC_BENCH = "se-receiver-mismatch"
MC_SPEC = f"{MC_BENCH}/testbench/mc.json"
DIFF_MC_BENCH = "diff-receiver-mismatch"
DIFF_MC_SPEC = f"{DIFF_MC_BENCH}/testbench/mc.json"
DIFF_MC_RECEIVER = "diff"
# The stimulus cards the differential Monte Carlo deck declares exactly as the sensitivity
# deck does; everything else in that deck (header, direct VDD wiring, split skew) is its own.
DIFF_MC_SOURCES = ("vsup", "vd", "ehalf", "vcm08", "vcm165", "vcm25")
# Full-line comment marks ngspice steps over to join a later "+" continuation.
COMMENT_MARKS = tuple(mark.decode() for mark in COMMENTS)
ANALYSIS = {"kind": "dc", "args": "vin 0 3.0 0.001"}
CIRCUIT_BODY = """vsup vdd 0 dc 3.3
vi vdd vddr dc 0
vin in 0 dc 0
ehalf half 0 vol='v(vdd)/2'
xrx {dut_nets} {cell}
"""

# leaf -> (line node, output node, polarity, sibling leaf). The sibling identity is
# data, not a substitution: it is what the threshold decks cross-reference.
LEAVES = {
    "dp": ("DP", "RXDP", "D+", "dm"),
    "dm": ("DM", "RXDM", "D-", "dp"),
}


DIFF_CELL = "differential_receiver"
DIFF_PEX_PREAMBLE = """* diff-receiver-pex -- sky130 differential receiver sensitivity, post-layout (klt pex)
*
* Post-layout counterpart of sim/diff-receiver-sensitivity: identical circuit body,
* measurements and checks. The single .include below names the schematic-leg DUT shim
* (differential_receiver_pex_dut.spice: design/netlist/differential_receiver.spice with
* its .subckt declaration line reordered to the extracted header's pin order) -- the
* swap point klt pex re-points at the extracted netlist for the extracted-side leg.
* The request supplies the .lib corner section, .temp and the supply sweep (vsup).
*
* One receiver instance per common-mode point (0.8 / 1.65 / 2.5 V), all driven by the
* same differential sweep. Definition:   DP = VCM + VDIFF/2      DM = VCM - VDIFF/2
* VDIFF is swept -400 mV ... +400 mV in 1 mV steps (both polarities, 801 points).
* Common-mode sources are ideal (zero source impedance); the supply is the swept I/O rail.

.include "{include}"

"""


def params(leaf):
    """The leaf's derived identity, including `nets`: the DUT's pin-to-node map.

    `nets` is keyed by the schematic export's pin order (VDD VSS in out). Every
    deck wires its DUT instance from it; `sorted(nets)` is the extracted header's
    pin order, which the PEX deck and its shim must agree on.
    """
    din, rxout, pol, sib = LEAVES[leaf]
    nets = {"VDD": "vddr", "VSS": "0", din: "in", rxout: "rx" + leaf}
    return {
        "leaf": leaf,
        "din": din,                      # DP / DM, the swept line node
        "rxout": rxout,                  # RXDP / RXDM, the logic output
        "rxl": nets[rxout],              # rxdp / rxdm, the .meas node
        "rxdd": "rxdd" + leaf[-1],      # rxddp / rxddm, the MC deck instance node
        "pol": pol,                      # D+ / D-
        "cell": f"se_receiver_{leaf}",
        "exp": f"se-receiver-{leaf}-thresholds",
        "pex_bench": f"se-receiver-{leaf}-pex",
        "sib_pol": LEAVES[sib][2],
        "sib_exp": f"se-receiver-{sib}-thresholds",
        "nets": nets,
    }


def probe_cards(rx):
    """The bench's probes on output node `rx`: `rxl` in the threshold and PEX decks, `rxdd`
    in the Monte Carlo deck, so the strings are not interchangeable between the two."""
    return {
        "vth_v": f".meas dc vth_v WHEN v({rx})=v(half) RISE=1",
        "vth_last_v": f".meas dc vth_last_v WHEN v({rx})=v(half) CROSS=LAST",
        "rxd_low_max_v": f".meas dc rxd_low_max_v MAX v({rx}) FROM=0 TO=0.8",
        "rxd_high_min_v": f".meas dc rxd_high_min_v MIN v({rx}) FROM=2.0 TO=3.0",
        "rxd_at_vil_v": f".meas dc rxd_at_vil_v FIND v({rx}) AT=0.8",
        "rxd_at_vih_v": f".meas dc rxd_at_vih_v FIND v({rx}) AT=2.0",
        "vref_v": ".meas dc vref_v FIND v(xrx.vref) AT=0",
        "isup_ua": ".meas dc isup_ua FIND i(vi) AT=1.4",
    }


def tb_spec(p):
    method = [
        f"Stimulus: the line input {p['din']} swept 0 V to 3.0 V, 1 mV step (3001 points), ideal source; supply = swept I/O rail vsup (3.0 / 3.3 / 3.6 V). 3.0 V is the lowest matrix supply, so the input never exceeds the rail.",
        f"Output polarity: non-inverting, {p['rxout']}=1 (high) when {p['din']} is above the internal VREF threshold. Output decision level: {p['rxout']} crosses VDD/2 of the corner supply (node `half`).",
        f"Switching threshold `vth_v`: the first rising crossing of {p['rxout']} through VDD/2 (`.meas dc ... WHEN v({p['rxl']})=v(half) RISE=1`), resolved by interpolation between 1 mV points. Ratified row VIH > 2.0 V, VIL < 0.8 V: read as 'an input at or above 2.0 V reads high and an input at or below 0.8 V reads low', so the crossing must lie strictly inside (0.8 V, 2.0 V); checked with exclusive bounds (`gt` 0.8 / `lt` 2.0), so an endpoint value fails. A missing or non-finite crossing fails the corner; an inverted receiver has no rising crossing and fails.",
        "Single crossing / monotonic: `vth_last_v` is the last crossing in either direction (`CROSS=LAST`); it must equal `vth_v` within one sweep step (1 mV, check `same_as`). A response that crosses more than once (non-monotonic, or rising then falling) fails.",
        f"Valid levels beyond the window (correct polarity throughout, not a single crossing): `rxd_low_max_v` = maximum of {p['rxout']} over {p['din']} in [0, 0.8] V must be <= 0.1 x VDD; `rxd_high_min_v` = minimum of {p['rxout']} over {p['din']} in [2.0, 3.0] V must be >= 0.9 x VDD. `rxd_at_vil_v` / `rxd_at_vih_v` are the boundary probes at exactly 0.8 V and 2.0 V, checked with the same bounds.",
        f"Output bounds (engineering criteria for the 3.3 V-domain {p['rxout']}, not USB driver VOH/VOL limits): high >= 0.9 x VDD and low <= 0.1 x VDD of the corner supply.",
        "`vref_v`: the internal divider reference (node `xrx.vref`) at input 0 V, checked as a fraction of the corner supply against a 0.35-0.50 sanity bound (design value about 0.425); not a spec row.",
        "`isup_ua`: receiver supply current (bias + divider) at input 1.4 V; sanity bound 1-500 uA, not a spec row.",
    ]
    variant_extra = [
        "Resistor coverage: each point's process section is one of 25 pinned-library sections = 5 MOS corners x {typical, ll, hh, hl, lh}; the section -> (MOS file, resistor set, capacitor set) mapping and the resolved library includes are recorded in evidence.json (`sections`) and checked by the lint against the approved map. The bare sections `ll`, `hh`, `hl`, `lh` carry the tt MOS corner.",
        "Compatibility: this record is a supplement to, not a replacement for, the 45-point records (res_typical only); those records are unchanged and keep their own frozen matrix.",
        "Coverage: all 225 unique PVT/section points are judged with the unchanged exclusive (0.8 V, 2.0 V) crossing bounds, single-crossing, output-level, reference and current checks above.",
    ]
    m = probe_cards(p["rxl"])
    return {
        "name": p["exp"],
        "description": f"sky130 single-ended {p['pol']} receiver (design/{p['cell']}.sch) with the line input {p['din']} swept 0...3.0 V, across the 45-point PVT matrix.",
        "claim": f"Switching threshold and output logic levels of the sky130 single-ended {p['pol']} receiver over the 45-point PVT matrix (spec/usb2-phy.md section 6 row 'Single-ended receiver thresholds': VIH > 2.0 V, VIL < 0.8 V). Schematic-level, deterministic, no mismatch (no Monte Carlo), no layout parasitics; not a signoff or catalog-tier claim.",
        "netlist": f"se_rx_{p['leaf']}_tb.spice",
        "include": [f"../../../design/netlist/{p['cell']}.spice"],
        "analysis": dict(ANALYSIS),
        "timeout_s": 900,
        "measure": {
            "vth_v": {"spice": m["vth_v"]},
            "vth_last_v": {"spice": m["vth_last_v"]},
            "rxd_low_max_v": {"spice": m["rxd_low_max_v"]},
            "rxd_high_min_v": {"spice": m["rxd_high_min_v"]},
            "rxd_at_vil_v": {"spice": m["rxd_at_vil_v"]},
            "rxd_at_vih_v": {"spice": m["rxd_at_vih_v"]},
            "vref_v": {"spice": m["vref_v"]},
            "isup_ua": {"spice": m["isup_ua"], "scale": 1000000.0},
        },
        "checks": {
            "vth_v": {"gt": 0.8, "lt": 2.0},
            "vth_last_v": {"gt": 0.8, "lt": 2.0, "same_as": {"measure": "vth_v", "tol": 0.001}},
            "rxd_low_max_v": {"max": 0.1, "per_supply": True},
            "rxd_high_min_v": {"min": 0.9, "per_supply": True},
            "rxd_at_vil_v": {"max": 0.1, "per_supply": True},
            "rxd_at_vih_v": {"min": 0.9, "per_supply": True},
            "vref_v": {"min": 0.35, "max": 0.5, "per_supply": True},
            "isup_ua": {"min": 1.0, "max": 500.0},
        },
        "record": {
            "netlist_provenance": f"schematic-derived netlist: xschem export of design/{p['cell']}.sch (design/netlist/{p['cell']}.spice, byte-identical to the deck frozen in the snapshot below) plus the testbench deck; no layout, no parasitic extraction",
            "statistical_convention": "deterministic PVT corners only (5 process x 3 temperature x 3 supply); mismatch / Monte Carlo was NOT run, so comparator offset and VREF divider mismatch are not covered by this record",
            "bounds": "the ratified limits and engineering criteria in the Method section (tb.json checks)",
            "footer": "Scope: schematic-level electrical evidence for one block against the ratified single-ended receiver threshold row. It does not claim layout, DRC/LVS, mismatch, level shifting or signoff, and does not relax any target. A FAIL record is evidence of failure, not compliance.",
            "detailed": True,
            "method": method,
        },
        "variants": {
            "resistor-sets": {
                "matrix_id": "pvt225-mos-rc",
                "claim": f"Switching threshold and output logic levels of the sky130 single-ended {p['pol']} receiver over the 225-point resistor-set matrix (the 45 temperature/supply/MOS points of the base experiment repeated for each of the five pinned-library resistor/capacitor parameter sets typical, ll, hh, hl, lh; sim/corners-resistor-sets.json, spec/decision-records/0005-resistor-sheet-resistance-corner-coverage.md) (spec/usb2-phy.md section 6 row 'Single-ended receiver thresholds': VIH > 2.0 V, VIL < 0.8 V). Schematic-level, deterministic, no mismatch (no Monte Carlo), no layout parasitics; not a signoff or catalog-tier claim.",
                "record": {
                    "statistical_convention": "deterministic corners only (5 MOS corners x 5 resistor/capacitor parameter sets x 3 temperature x 3 supply); mismatch / Monte Carlo was NOT run, so comparator offset and VREF divider mismatch is not covered. The suffixed sections (ll, hh, hl, lh) select the pinned library's res_low/res_high and cap_low/cap_high sets together with the matching drawn-width tolerances (tol_*); the VREF divider (R1/R2, whose ratio sets the threshold) and the bias resistor respond through the PDK's global resistor parameters, so these are the PDK's own sheet-resistance corners but they are not resistor-only sections, and the PDK ships them as global corners (all resistors and capacitors move together), not as per-device spread. Independent mismatch between the divider resistors R1 and R2 is therefore NOT covered",
                    "method": method + variant_extra,
                    "footer": "Scope: schematic-level electrical evidence for one block against the ratified single-ended receiver threshold row. It covers the PDK's global resistor/capacitor corner sets only (deterministic schematic evidence). It does not claim per-device resistor or MOS mismatch, Monte Carlo, layout parasitics, layout, DRC/LVS, level shifting or signoff, and does not relax any target. A FAIL record is evidence of failure, not compliance."
                }
            }
        }
    }


def thresholds_deck(p):
    """The schematic bench: the DUT instance wired in the schematic export's pin order."""
    return f"""{DERIVED_BY}
* {p['exp']} -- sky130 single-ended {p['pol']} receiver switching threshold and output levels
*
* Circuit body for `klt sim`. The design netlist (design/netlist/{p['cell']}.spice)
* is appended by the runner (tb.json "include") and frozen into the immutable snapshot.
* The request supplies the .lib corner section, .temp and the supply sweep (vsup).
*
* Row (spec/usb2-phy.md section 6, "Single-ended receiver thresholds"): VIH > 2.0 V,
* VIL < 0.8 V. Read as: an input at or above 2.0 V must read high and an input at or
* below 0.8 V must read low, so the switching threshold must sit strictly inside
* (0.8 V, 2.0 V) and the output must be a valid logic level (not merely past mid-rail)
* everywhere in [0, 0.8] V and [2.0, 3.0] V. Both halves are measured (tb.json).
*
* Stimulus: one DC sweep of the line input {p['din']} from 0 V to 3.0 V in 1 mV steps
* (3001 points). 3.0 V is the lowest supply of the matrix, so the input never exceeds
* the receiver's own rail. The line source is ideal (zero source impedance).
* The {p['sib_pol']} receiver is a separate cell with its own experiment
* (sim/{p['sib_exp']}/).

""" + CIRCUIT_BODY.format(dut_nets=" ".join(p["nets"].values()), cell=p["cell"])


def mc_deck(p):
    """The Monte Carlo deck: the threshold deck's wiring with only the output node moved."""
    nets = {**p["nets"], p["rxout"]: p["rxdd"]}
    return f"""{DERIVED_BY}
* se-receiver-mismatch ({p['pol']}) -- sky130 single-ended {p['pol']} receiver switching threshold under local device mismatch
*
* Circuit body for `klt sim` Monte Carlo (sim/run_mismatch.py). The design netlist
* (design/netlist/{p['cell']}.spice) is appended by the runner (mc.json "include") and
* frozen into the immutable per-campaign snapshot. The request supplies the `*_mm` .lib
* section (mc_mm_switch=1), .temp, the supply (vsup) and the per-sample seed.
*
* Same stimulus and measurements as sim/{p['exp']}: the line input is swept
* 0 - 3.0 V in 1 mV steps. The threshold depends on the R1/R2 divider ratio (both
* res_xhigh_po_1p41, independent mismatch per instance) and on the comparator offset (MOS
* mismatch). The deterministic negative control replaces exactly the XR2 length 14 in the
* appended design netlist with 60 (a fixed divider-ratio skew that moves VREF past 2.0 V).

""" + CIRCUIT_BODY.format(dut_nets=" ".join(nets.values()), cell=p["cell"])


def pex_title(bench):
    """How a PEX deck's first line starts; it marks the files a refresh may replace."""
    return f"* {bench} -- "


def pex_deck(p, include):
    """The post-layout deck: DUT nets in the extracted header's pin order.

    `include` is the DUT shim's path as the deck declares it.
    """
    nets = p["nets"]
    return f"""{pex_title(p['pex_bench'])}sky130 single-ended {p['pol']} receiver thresholds, post-layout (klt pex)
*
* Post-layout counterpart of sim/{p['exp']}: identical circuit body, measurements and
* checks. The single .include below names the schematic-leg DUT shim ({p['cell']}_pex_dut.spice:
* design/netlist/{p['cell']}.spice with its .subckt declaration line reordered to the
* extracted header's pin order) -- the swap point klt pex re-points at the extracted
* netlist for the extracted-side leg. Every DUT instance line's nets are written in
* that same order, so one positional instance line serves both legs with the same
* net-to-pin mapping. The request supplies the .lib corner section, .temp and the
* supply sweep (vsup).
*
* Stimulus (unchanged from the committed bench): one DC sweep of the line input {p['din']}
* from 0 V to 3.0 V in 1 mV steps (3001 points), ideal source. 3.0 V is the lowest
* matrix supply, so the input never exceeds the receiver's own rail.


.include "{include}"

""" + CIRCUIT_BODY.format(dut_nets=" ".join(nets[pin] for pin in sorted(nets)), cell=p["cell"])


def pex_measurements(tb):
    """Select the probes available after extraction, which renames the internal xrx.vref node."""
    def probe(name, unit, **fields):
        return {"name": name, "spice": tb["measure"][name]["spice"], "unit": unit, **fields}

    # KLT takes absolute, inclusive limits. The extracted grader also checks
    # the strict endpoints, crossing agreement and supply-relative levels.
    for name in ("vth_v", "vth_last_v"):
        window = tb["checks"][name]
        yield probe(name, "V", limits={"min": window["gt"], "max": window["lt"]})

    for name in ("rxd_low_max_v", "rxd_high_min_v", "rxd_at_vil_v", "rxd_at_vih_v"):
        yield probe(name, "V")

    # KLT grades the raw current in amperes before the bench scales it to microamperes.
    current = tb["checks"]["isup_ua"]
    scale = tb["measure"]["isup_ua"]["scale"]
    yield probe("isup_ua", "A", limits={side: current[side] / scale for side in ("min", "max")})


def diff_pex_measurements(tb, spice):
    """Project every sensitivity measurement, with its absolute limits, in bench order.

    `spice` is the checked expression of each of `tb`'s probes, by name.
    """
    for name, measure in tb["measure"].items():
        # The sensitivity bench names its supply-current probes isup_ua_*.
        unit = "A" if name.startswith("isup_ua_") else "V"
        card = {"name": name, "spice": spice[name], "unit": unit}
        rule = tb["checks"][name]
        # KLT limits are absolute and in raw units. Supply-relative bounds are left to
        # extracted grading, which knows each corner's supply.
        if not rule.get("per_supply"):
            scale = float(measure.get("scale", 1.0))
            limits = {side: rule[side] / scale for side in ("min", "max") if side in rule}
            if limits:
                card["limits"] = limits
        yield card


def diff_pex_deck(schematic_deck, include, schematic_pins, pex_pins):
    """Render the PEX deck from the text of the schematic sensitivity deck.

    The sensitivity deck's leading comment header is replaced by the PEX preamble.
    """
    if deck_includes(schematic_deck):
        raise ValueError("the sensitivity deck must supply its DUT through tb.json's include field")
    body = reorder_instances(schematic_deck, DIFF_CELL, schematic_pins, pex_pins)
    return DIFF_PEX_PREAMBLE.format(include=include) + body


def is_dut_shim(path, cell, pins, basename=None):
    """Whether `path` is an existing file, named `basename` when given, whose single
    `.subckt` declares `cell` with exactly `pins`, in that order."""
    return (path.is_file() and (basename is None or path.name == basename)
            and declared_pins(path, cell) == pins)


def pex_targets(bench, analysis, measurements, render_deck, *, cell, pins, basename=None,
                preserve_formatting=False):
    """Yield both PEX requests, then each resolved deck in request order.

    Each request's deck must carry one `.include` that resolves, beside the deck, to
    a DUT shim declaring `cell` with exactly `pins` -- the order `render_deck` wires
    its instance lines in, so both legs of a klt pex run connect one net to one pin.
    `basename` additionally fixes the shim's file name.
    """
    expected = f"a {cell} DUT shim with pins {' '.join(pins)}"
    if basename:
        expected = f"{basename}, {expected}"
    validated_netlists = set()
    decks = {}
    for filename in ("tb.json", "tb-full.json"):
        rel = f"{bench}/testbench/{filename}"
        text = (SIM / rel).read_text()
        original = json.loads(text)
        refreshed = {**original, "analysis": analysis, "measurements": measurements}
        if not preserve_formatting or refreshed != original:
            text = json.dumps(refreshed, indent=2) + "\n"
        # Relative DUT includes start at the request-named path, even for symlinks.
        netlist = original["netlist"]
        if netlist not in validated_netlists:
            named, deck, deck_text = read_pex_deck(SIM, bench, netlist, pex_title(bench))
            includes = deck_includes(deck_text)
            shim = named.parent / expand_input_path(includes[0]) if len(includes) == 1 else None
            if shim is None or not is_dut_shim(shim, cell, pins, basename):
                raise ValueError(f"{bench}: {named} must have a single .include that resolves "
                                 f"to {expected}, found {includes}")
            validated_netlists.add(netlist)
            decks[deck] = includes[0]
        yield rel, text

    for deck, include in decks.items():
        yield deck.relative_to(SIM.resolve()).as_posix(), render_deck(include)


def source_lines(deck, names, where):
    """The line index of each named source's single one-line card in `deck`, keyed by name.

    A card is found by the first token of its first line, as ngspice reads it: case-
    insensitive, and a blank or comment line is no card. A source that is missing or
    declared twice, or whose card a later `+` line continues (ngspice joins one across
    the comments and blank lines between), cannot be copied line for line and is refused.
    """
    found = {}
    continued = set()
    card = None
    for index, line in enumerate(deck.splitlines(keepends=True)):
        tokens = line.split()
        if not tokens or tokens[0].startswith(COMMENT_MARKS):
            continue
        if tokens[0].startswith("+"):
            if card is not None:
                continued.add(card)
        else:
            card = index
            found.setdefault(tokens[0].lower(), []).append(index)
    for name in names:
        cards = found.get(name.lower(), [])
        if len(cards) != 1:
            raise ValueError(f"{where}: expected one {name} source card, found {len(cards)}")
        if cards[0] in continued:
            raise ValueError(f"{where}: the {name} source card is continued by a + line; "
                             "a shared source must be a one-line card")
    return {name: found[name.lower()][0] for name in names}


def shared_sources_deck(deck, stimulus, names, deck_rel, stimulus_rel):
    """`deck` with the card of each named source replaced by the stimulus deck's card.

    Both decks must declare each source exactly once as a one-line card. Every other
    line of `deck`, its header included, stays as written.
    """
    sources = source_lines(stimulus, names, stimulus_rel)
    targets = source_lines(deck, names, deck_rel)
    lines = deck.splitlines(keepends=True)
    stimulus_lines = stimulus.splitlines(keepends=True)
    for name in names:
        lines[targets[name]] = stimulus_lines[sources[name]]
    return "".join(lines)


def receiver_deck(rel, rcv):
    """The existing deck the runner stages for receiver `rcv` of the campaign at `rel`.

    The runner reads `testbench/<netlist>` beside the campaign, literally
    (harness/mismatch.py build_body), so that is the file refreshed. It must be an
    existing deck under that directory and not the campaign itself: a deck that shares
    sources is refreshed in place, never generated.
    """
    netlist = rcv.get("netlist")
    testbench = (SIM / rel).parent
    deck = testbench / netlist if isinstance(netlist, str) and netlist else None
    resolved = deck.resolve() if deck is not None else None
    if (resolved is None or not deck.is_file()
            or not resolved.is_relative_to(testbench.resolve())
            or resolved == (SIM / rel).resolve()):
        raise ValueError(f"{rel}: receiver {rcv.get('id')!r} must stage an existing deck under "
                         f"{testbench.relative_to(SIM).as_posix()}/ other than the campaign; "
                         f"netlist is {netlist!r}")
    return deck


def mc_campaign(rel, sweeps, probes, *, sources=None):
    """Yield the refreshed mismatch campaign `rel`, then each receiver's deck sharing `sources`.

    The campaign is refreshed from the bench definitions, never generated. `sweeps` and
    `probes` are keyed by receiver id. Only the analysis and the `spice` of the probes the
    receiver's bench defines are replaced, in place; the receiver's probe selection and
    order, limits, control and the campaign's corners, seeds and execution settings stay
    as written.

    `sources` is `(stimulus rel, stimulus text, names)`: beside the campaign, each receiver
    in `sweeps` yields the deck it stages (`receiver_deck`) with the card of each named
    source replaced by the stimulus deck's (`shared_sources_deck`).
    """
    try:
        text = (SIM / rel).read_text()
    except FileNotFoundError as exc:
        raise ValueError(f"{rel} is missing; it is refreshed from the bench definitions, "
                         "never generated") from exc
    campaign = json.loads(text)
    receivers = {rcv["id"]: rcv for rcv in campaign["receivers"]}
    for rid, sweep in sweeps.items():
        if rid not in receivers:
            raise ValueError(f"{rel}: no receiver with id {rid!r}; declared {sorted(receivers)}")
        rcv = receivers[rid]
        rcv["analysis"] = dict(sweep)
        for name, measure in rcv["measure"].items():
            if name in probes[rid]:
                measure["spice"] = probes[rid][name]
    yield rel, json.dumps(campaign, indent=2) + "\n"
    if sources is not None:
        stimulus_rel, stimulus, names = sources
        for rid in sweeps:
            deck = receiver_deck(rel, receivers[rid])
            deck_rel = deck.relative_to(SIM).as_posix()
            yield deck_rel, shared_sources_deck(deck.read_text(), stimulus, names,
                                                deck_rel, stimulus_rel)


def targets():
    for leaf in LEAVES:
        p = params(leaf)
        tb = tb_spec(p)
        yield f"{p['exp']}/testbench/tb.json", json.dumps(tb, indent=2) + "\n"
        yield f"{p['exp']}/testbench/{tb['netlist']}", thresholds_deck(p)
        yield f"{MC_BENCH}/testbench/se_rx_{leaf}_mc_tb.spice", mc_deck(p)

        probes = list(pex_measurements(tb))
        yield from pex_targets(
            p["pex_bench"], tb["analysis"], probes, partial(pex_deck, p),
            cell=p["cell"], pins=sorted(p["nets"]), basename=f"{p['cell']}_pex_dut.spice",
        )

    source = SIM / "diff-receiver-sensitivity/testbench"
    definition = source / "tb.json"
    tb = json.loads(definition.read_text())
    schematic = (source / tb["netlist"]).read_text()
    schematic_pins = declared_pins(schematic_dut_include(source, tb), DIFF_CELL)
    # klt extract writes the extracted header's pins alphabetically, as the shim generator does.
    pex_pins = sorted(schematic_pins)
    bench = "diff-receiver-pex"
    # Both requests take every sensitivity probe, so each is looked up once, for them and the
    # campaign below: one name cannot then mean two expressions.
    spice = {name: schematic_spice(tb, name, bench, "each post-layout request", definition)
             for name in tb["measure"]}
    measurements = list(diff_pex_measurements(tb, spice))
    # The differential requests are hand-laid-out and hash-pinned.
    yield from pex_targets(
        bench, tb["analysis"], measurements,
        partial(diff_pex_deck, schematic, schematic_pins=schematic_pins, pex_pins=pex_pins),
        cell=DIFF_CELL, pins=pex_pins,
        preserve_formatting=True,
    )

    yield from mc_campaign(MC_SPEC, {leaf: ANALYSIS for leaf in LEAVES},
                           {leaf: probe_cards(params(leaf)["rxdd"]) for leaf in LEAVES})
    # The differential campaign selects nine of the sensitivity bench's 18 probes on the
    # sensitivity deck's own nodes, so its tables are the bench's own, unsubstituted. Its
    # deck keeps its own header, supply wiring and skew, and takes the six stimulus sources
    # it shares with the sensitivity deck from it.
    yield from mc_campaign(
        DIFF_MC_SPEC, {DIFF_MC_RECEIVER: tb["analysis"]},
        {DIFF_MC_RECEIVER: spice},
        sources=(f"diff-receiver-sensitivity/testbench/{tb['netlist']}", schematic, DIFF_MC_SOURCES),
    )


def main(argv):
    return check_or_write(SIM, targets(), argv, create_missing=False, preflight=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
