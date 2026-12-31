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
the threshold and Monte Carlo decks; only the DUT instance line differs. A PEX deck
keeps its own DUT `.include` declaration, which must resolve to the leaf's shim.

The short and full differential receiver PEX requests likewise take their
analysis and all 18 measurements from `sim/diff-receiver-sensitivity`. A
differential request whose derived fields already match keeps its own layout.

The deck those requests select is rendered too: a fixed post-layout preamble (with
the single DUT `.include`) followed by the circuit cards of the sensitivity deck,
its receiver instances reordered to the pin order of the PEX DUT shim.

    python3 make_se_receiver_tb.py           # refresh the testbench inputs
    python3 make_se_receiver_tb.py --check   # exit 1 if a committed file is stale
"""

import json
import sys
from functools import partial
from itertools import dropwhile
from pathlib import Path

if __spec__ and __spec__.parent:
    from .harness.pex_runner import deck_includes, expand_input_path
    from .make_pex_dut_shims import COMMENTS, declaration
    from .tb_targets import refresh_existing
else:
    from harness.pex_runner import deck_includes, expand_input_path
    from make_pex_dut_shims import COMMENTS, declaration
    from tb_targets import refresh_existing

SIM = Path(__file__).resolve().parent
EVIDENCE_DIRS = ("campaigns", "netlist-snapshots", "records")  # append-only, never written
DERIVED_BY = "* Derived by sim/make_se_receiver_tb.py; do not edit by hand."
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
    din, rxout, pol, sib = LEAVES[leaf]
    return {
        "leaf": leaf,
        "din": din,                      # DP / DM, the swept line node
        "rxout": rxout,                  # RXDP / RXDM, the logic output
        "rxl": "rx" + leaf,             # rxdp / rxdm, the .meas node
        "rxdd": "rxdd" + leaf[-1],      # rxddp / rxddm, the MC deck instance node
        "pol": pol,                      # D+ / D-
        "cell": f"se_receiver_{leaf}",
        "exp": f"se-receiver-{leaf}-thresholds",
        "sib": sib,
        "sib_pol": LEAVES[sib][2],
        "sib_exp": f"se-receiver-{sib}-thresholds",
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
    return {
        "name": p["exp"],
        "description": f"sky130 single-ended {p['pol']} receiver (design/{p['cell']}.sch) with the line input {p['din']} swept 0...3.0 V, across the 45-point PVT matrix.",
        "claim": f"Switching threshold and output logic levels of the sky130 single-ended {p['pol']} receiver over the 45-point PVT matrix (spec/usb2-phy.md section 6 row 'Single-ended receiver thresholds': VIH > 2.0 V, VIL < 0.8 V). Schematic-level, deterministic, no mismatch (no Monte Carlo), no layout parasitics; not a signoff or catalog-tier claim.",
        "netlist": f"se_rx_{p['leaf']}_tb.spice",
        "include": [f"../../../design/netlist/{p['cell']}.spice"],
        "analysis": {"kind": "dc", "args": "vin 0 3.0 0.001"},
        "timeout_s": 900,
        "measure": {
            "vth_v": {"spice": f".meas dc vth_v WHEN v({p['rxl']})=v(half) RISE=1"},
            "vth_last_v": {"spice": f".meas dc vth_last_v WHEN v({p['rxl']})=v(half) CROSS=LAST"},
            "rxd_low_max_v": {"spice": f".meas dc rxd_low_max_v MAX v({p['rxl']}) FROM=0 TO=0.8"},
            "rxd_high_min_v": {"spice": f".meas dc rxd_high_min_v MIN v({p['rxl']}) FROM=2.0 TO=3.0"},
            "rxd_at_vil_v": {"spice": f".meas dc rxd_at_vil_v FIND v({p['rxl']}) AT=0.8"},
            "rxd_at_vih_v": {"spice": f".meas dc rxd_at_vih_v FIND v({p['rxl']}) AT=2.0"},
            "vref_v": {"spice": ".meas dc vref_v FIND v(xrx.vref) AT=0"},
            "isup_ua": {"spice": ".meas dc isup_ua FIND i(vi) AT=1.4", "scale": 1000000.0},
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

""" + CIRCUIT_BODY.format(dut_nets=f"vddr 0 in {p['rxl']}", cell=p["cell"])


def mc_deck(p):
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

""" + CIRCUIT_BODY.format(dut_nets=f"vddr 0 in {p['rxdd']}", cell=p["cell"])


def pex_title(bench):
    """How a PEX deck's first line starts; it marks the files a refresh may replace."""
    return f"* {bench} -- "


def read_pex_deck(bench, netlist, title=None):
    """Return the request-named path, the resolved destination and the validated text.

    The deck is located as the PEX runner locates it. It must be a testbench deck of
    this bench, outside the evidence directories, so that a refresh cannot overwrite
    a request, a DUT input or a frozen record.
    """
    root = (SIM / bench).resolve()
    named = SIM / bench / "testbench" / expand_input_path(netlist)
    deck = named.resolve()
    if (named.is_file() and deck.is_relative_to(root)
            and deck.relative_to(root).parts[0] not in EVIDENCE_DIRS):
        text = deck.read_text()
        if text.startswith(title or pex_title(bench)):
            return named, deck, text
    raise ValueError(f"{bench}: netlist {netlist!r} names {named}, "
                     "which is not an existing testbench deck of this bench")


def pex_deck_target(p, netlist):
    """Return the single-ended deck and its existing, validated DUT include."""
    bench = f"se-receiver-{p['leaf']}-pex"
    named, deck, text = read_pex_deck(bench, netlist)
    shim = f"{p['cell']}_pex_dut.spice"
    includes = deck_includes(text)
    if len(includes) == 1:
        target = named.parent / expand_input_path(includes[0])
        if target.name == shim and target.is_file():
            return deck, includes[0]
    raise ValueError(f"{bench}: {named} must have a single .include that resolves "
                     f"to {shim}, found {includes}")


def pex_deck(p, include):
    """The post-layout deck: DUT nets in the extracted header's pin order.

    `include` is the DUT shim's path as the deck declares it.
    """
    bench = f"se-receiver-{p['leaf']}-pex"
    return f"""{pex_title(bench)}sky130 single-ended {p['pol']} receiver thresholds, post-layout (klt pex)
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

""" + CIRCUIT_BODY.format(dut_nets=f"in {p['rxl']} vddr 0", cell=p["cell"])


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


def diff_pex_measurements(tb):
    """Project every sensitivity measurement, with its absolute limits, in bench order."""
    for name, measure in tb["measure"].items():
        # The sensitivity bench names its supply-current probes isup_ua_*.
        unit = "A" if name.startswith("isup_ua_") else "V"
        card = {"name": name, "spice": measure["spice"], "unit": unit}
        rule = tb["checks"][name]
        # KLT limits are absolute and in raw units. Supply-relative bounds are left to
        # extracted grading, which knows each corner's supply.
        if not rule.get("per_supply"):
            scale = float(measure.get("scale", 1.0))
            limits = {side: rule[side] / scale for side in ("min", "max") if side in rule}
            if limits:
                card["limits"] = limits
        yield card


def diff_schematic_pins(testbench, tb):
    """Read the DUT pins from the literal include path used by the schematic runner."""
    includes = tb.get("include")
    if not isinstance(includes, list) or len(includes) != 1:
        raise ValueError(f"{testbench / 'tb.json'}: expected one DUT include, found {includes}")
    export = testbench / includes[0]
    _, pins = declaration(export.read_bytes(), export, DIFF_CELL)
    return [pin.decode() for pin in pins]


def diff_pex_deck_target(netlist, pex_pins):
    """Return the differential deck and its existing, validated DUT include.

    The DUT shim may be renamed or moved, so it is identified by its interface. It is
    located from the path the runner opens, which may pass through symlinks.
    """
    bench = "diff-receiver-pex"
    named, deck, text = read_pex_deck(bench, netlist)
    includes = deck_includes(text)
    if len(includes) == 1:
        target = named.parent / expand_input_path(includes[0])
        if target.is_file():
            _, pins = declaration(target.read_bytes(), target, DIFF_CELL)
            if [pin.decode() for pin in pins] == pex_pins:
                return deck, includes[0]
    raise ValueError(f"{bench}: {named} must have a single .include that resolves to a "
                     f"{DIFF_CELL} DUT shim with pins {' '.join(pex_pins)}, found {includes}")


def circuit_lines(deck):
    """The lines of a deck from its first card on, without the leading comment header."""
    return dropwhile(lambda line: not line.strip() or line.lstrip().startswith("*"),
                     deck.splitlines(keepends=True))


def reorder_instances(lines, cell, source_pins, target_pins):
    """Join circuit `lines`, moving each `cell` instance's nets from source to target pin order.

    Every instance card must be a one-line `cell` instance, so none is left in source order.
    """
    body = []
    instance = None
    for line in lines:
        card = line.split()
        # A full-line comment or blank line does not end a card: ngspice joins a later "+".
        if not card or line.lstrip().startswith(tuple(mark.decode() for mark in COMMENTS)):
            body.append(line)
            continue
        name = card[0]
        if name.startswith("+") and instance:
            raise ValueError(f"cannot reorder continued instance card for the PEX DUT shim: {instance!r}")
        instance = name if name.lower().startswith("x") else None
        if instance:
            nodes = card[1:-1]
            if card[-1].lower() != cell or len(nodes) != len(source_pins):
                raise ValueError(f"cannot reorder instance card for the PEX DUT shim: {line.strip()!r}")
            node = dict(zip(source_pins, nodes))
            line = " ".join([name, *(node[pin] for pin in target_pins), card[-1]]) + "\n"
        body.append(line)
    return "".join(body)


def diff_pex_deck(schematic_deck, include, schematic_pins, pex_pins):
    """Render the PEX deck from the text of the schematic sensitivity deck.

    The sensitivity deck's leading comment header is replaced by the PEX preamble.
    """
    if deck_includes(schematic_deck):
        raise ValueError("the sensitivity deck must supply its DUT through tb.json's include field")
    body = reorder_instances(circuit_lines(schematic_deck), DIFF_CELL,
                             schematic_pins, pex_pins)
    return DIFF_PEX_PREAMBLE.format(include=include) + body


def pex_targets(bench, analysis, measurements, deck_target, render_deck, *, preserve_formatting=False):
    """Yield both PEX requests, then each resolved deck in request order."""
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
            deck, include = deck_target(netlist)
            validated_netlists.add(netlist)
            decks[deck] = include
        yield rel, text

    for deck, include in decks.items():
        yield deck.relative_to(SIM.resolve()).as_posix(), render_deck(include)


def targets():
    for leaf in LEAVES:
        p = params(leaf)
        tb = tb_spec(p)
        yield f"se-receiver-{leaf}-thresholds/testbench/tb.json", json.dumps(tb, indent=2) + "\n"
        yield f"se-receiver-{leaf}-thresholds/testbench/{tb['netlist']}", thresholds_deck(p)
        yield f"se-receiver-mismatch/testbench/se_rx_{leaf}_mc_tb.spice", mc_deck(p)

        measurements = list(pex_measurements(tb))
        bench = f"se-receiver-{leaf}-pex"
        yield from pex_targets(bench, tb["analysis"], measurements,
                               partial(pex_deck_target, p), partial(pex_deck, p))

    source = SIM / "diff-receiver-sensitivity/testbench"
    tb = json.loads((source / "tb.json").read_text())
    schematic = (source / tb["netlist"]).read_text()
    schematic_pins = diff_schematic_pins(source, tb)
    # klt extract writes the extracted header's pins alphabetically, as the shim generator does.
    pex_pins = sorted(schematic_pins)
    bench = "diff-receiver-pex"
    measurements = list(diff_pex_measurements(tb))
    # The differential requests are hand-laid-out and hash-pinned.
    yield from pex_targets(bench, tb["analysis"], measurements,
                           partial(diff_pex_deck_target, pex_pins=pex_pins),
                           partial(diff_pex_deck, schematic, schematic_pins=schematic_pins,
                                   pex_pins=pex_pins),
                           preserve_formatting=True)


def main(argv):
    return refresh_existing(SIM, targets(), argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
