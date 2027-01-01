#!/usr/bin/env python3
"""Render the FS driver's post-layout signal-quality request and deck from the schematic bench (stdlib only).

The request `sim/diff-driver-pex/testbench/tb-sq.json` selects its own probes, in its
own order, with their raw units and limits, and keeps its corners and every other
field. Only its analysis and the `spice` expression of each probe it selects are those
of `sim/driver-signal-quality/testbench/tb.json`. A request that already carries them
is not rewritten, so it keeps its bytes and modification time.

The deck the request names keeps its own preamble (the comment header and the single
DUT `.include`, the swap point). Its circuit cards are those of the deck the schematic
`tb.json` names, with each driver instance's nets moved, by pin name, from the
schematic export's order to the order the included DUT shim declares.

    python3 make_driver_pex_tb.py           # refresh the request and the deck
    python3 make_driver_pex_tb.py --check   # exit 1 if a committed file is stale
"""

import json
import sys
from pathlib import Path

if __spec__ and __spec__.parent:
    from .harness.pex_inputs import deck_includes, expand_input_path, leading_dut_include
    from .make_pex_dut_shims import (
        circuit_lines, declared_pins, read_pex_deck, reorder_instances, schematic_dut_include,
    )
    from .tb_targets import refresh_existing
else:
    from harness.pex_inputs import deck_includes, expand_input_path, leading_dut_include
    from make_pex_dut_shims import (
        circuit_lines, declared_pins, read_pex_deck, reorder_instances, schematic_dut_include,
    )
    from tb_targets import refresh_existing

SIM = Path(__file__).resolve().parent
CELL = "differential_driver"
BENCH = "diff-driver-pex"
REQUEST = f"{BENCH}/testbench/tb-sq.json"
TITLE = "* driver-sq-pex -- "  # marks the deck a refresh may replace


def schematic_probes(request, tb, definition):
    """Return `request` with the schematic analysis and each selected probe's schematic `spice`."""
    measurements = []
    for card in request["measurements"]:
        name = card.get("name")
        probe = tb["measure"].get(name)
        # The schematic runner uses expr whenever that key is present, even alongside spice.
        spice = probe.get("spice") if isinstance(probe, dict) and "expr" not in probe else None
        if not isinstance(spice, str) or not spice.strip():
            raise ValueError(f"{BENCH}: {SIM / REQUEST} selects measurement {name!r}, "
                             f"which requires a nonblank spice expression and no expr key in {definition}")
        measurements.append({**card, "spice": spice})
    return {**request, "analysis": tb["analysis"], "measurements": measurements}


def targets():
    source = SIM / "driver-signal-quality/testbench"
    tb = json.loads((source / "tb.json").read_text())
    schematic = (source / tb["netlist"]).read_text()
    if deck_includes(schematic):
        raise ValueError("the signal-quality deck must supply its DUT through tb.json's include field")

    request = json.loads((SIM / REQUEST).read_text())
    refreshed = schematic_probes(request, tb, source / "tb.json")
    if refreshed != request:  # Otherwise the request is current in whatever layout it has.
        yield REQUEST, json.dumps(refreshed, indent=2) + "\n"

    named, deck, text = read_pex_deck(SIM, BENCH, request["netlist"], TITLE)
    target, header, trailing = leading_dut_include(
        text, f"{BENCH}: {named} must have a single .include, before its circuit cards")

    export = schematic_dut_include(source, tb)
    shim = named.parent / expand_input_path(target)
    source_pins, target_pins = declared_pins(export, CELL), declared_pins(shim, CELL)
    if sorted(source_pins) != sorted(target_pins):
        raise ValueError(f"{BENCH}: {shim} pins {' '.join(target_pins)} differ from "
                         f"{export}: {' '.join(source_pins)}")
    body = reorder_instances(circuit_lines(schematic), CELL, source_pins, target_pins)
    yield deck.relative_to(SIM.resolve()).as_posix(), header + trailing + body


def main(argv):
    return refresh_existing(SIM, targets(), argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
