#!/usr/bin/env python3
"""Render the FS driver's post-layout request and decks from the schematic benches (stdlib only).

The signal-quality request `sim/diff-driver-pex/testbench/tb-sq.json` selects its own probes, in
its own order, with their raw units and limits, and keeps its corners and every other field. Only
its analysis and the `spice` expression of each probe it selects are those of
`sim/driver-signal-quality/testbench/tb.json`. A request that already carries them is not
rewritten, so it keeps its bytes and modification time. The static request is read for the deck
it names and is never rewritten.

Each deck a request names keeps its own preamble (the comment header and the single DUT
`.include`, the swap point). Its circuit cards are those of the deck the schematic `tb.json`
names, with each driver instance's nets moved, by pin name, from the schematic export's order to
the order the included DUT shim declares. The static deck leaves out the two endpoint load
fixtures of #916, which only the schematic bench measures: each of their six cards must be in
the schematic deck exactly once, or nothing is written.

    python3 make_driver_pex_tb.py           # refresh the request and the decks
    python3 make_driver_pex_tb.py --check   # exit 1 if a committed file is stale
"""

import json
import sys
from functools import cache, partial
from pathlib import Path

if __spec__ and __spec__.parent:
    from .harness.pex_inputs import deck_includes, expand_input_path, leading_dut_include
    from .make_pex_dut_shims import (
        COMMENTS, declared_pins, read_pex_deck, reorder_instances, schematic_dut_include,
    )
    from .tb_targets import refresh_existing
else:
    from harness.pex_inputs import deck_includes, expand_input_path, leading_dut_include
    from make_pex_dut_shims import (
        COMMENTS, declared_pins, read_pex_deck, reorder_instances, schematic_dut_include,
    )
    from tb_targets import refresh_existing

SIM = Path(__file__).resolve().parent
CELL = "differential_driver"
BENCH = "diff-driver-pex"
REQUEST = f"{BENCH}/testbench/tb-sq.json"
TITLE = "* driver-sq-pex -- "  # marks the deck a refresh may replace
STATIC_REQUEST = f"{BENCH}/testbench/tb-static.json"
STATIC_TITLE = "* driver-static-pex -- "
ENDPOINTS = ("xvoh14k25", "rvoh14k25p", "rvoh14k25m", "xvol1k425", "rvol1k425p", "rvol1k425m")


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


def without_cards(deck, names, where):
    """Return `deck` without the cards named in `names`; each name must belong to exactly one card.

    A dropped card takes the `+` lines that continue it. Comments and blank lines stay.
    """
    comments = tuple(mark.decode() for mark in COMMENTS)
    counts = dict.fromkeys(names, 0)
    kept = []
    dropped = False
    for line in deck.splitlines(keepends=True):
        card = line.split()
        if not card or line.lstrip().startswith(comments):
            kept.append(line)
            continue
        if dropped and card[0].startswith("+"):
            continue
        dropped = card[0] in counts
        if dropped:
            counts[card[0]] += 1
        else:
            kept.append(line)
    stray = [f"{name} ({count})" for name, count in counts.items() if count != 1]
    if stray:
        raise ValueError(f"{BENCH}: {where}: expected one schematic card each for the endpoint "
                         f"loads left out of the post-layout deck, found {', '.join(stray)}")
    return "".join(kept)


def render_pex_deck(source, tb, request, title, leave_out=(), *, pins_for):
    """Return the path and text of the deck `request` names, rendered from `source`'s deck.

    The deck keeps its own preamble and DUT include. Its circuit is the schematic deck's,
    without the `leave_out` cards and with each driver instance's nets in the shim's pin order.
    """
    schematic_deck = source / tb["netlist"]
    schematic = schematic_deck.read_text()
    if deck_includes(schematic):
        raise ValueError(f"{BENCH}: {schematic_deck} must supply its DUT through tb.json's include field")
    netlist = json.loads((SIM / request).read_text())["netlist"]
    named, deck, text = read_pex_deck(SIM, BENCH, netlist, title)
    target, header, trailing = leading_dut_include(
        text, f"{BENCH}: {named} must have a single .include, before its circuit cards")

    export = schematic_dut_include(source, tb)
    shim = named.parent / expand_input_path(target)
    source_pins = pins_for(export.resolve(strict=True), CELL)
    target_pins = pins_for(shim.resolve(strict=True), CELL)
    if sorted(source_pins) != sorted(target_pins):
        raise ValueError(f"{BENCH}: {shim} pins {' '.join(target_pins)} differ from "
                         f"{export}: {' '.join(source_pins)}")
    body = reorder_instances(
        without_cards(schematic, leave_out, schematic_deck), CELL, source_pins, target_pins)
    return deck.relative_to(SIM.resolve()).as_posix(), header + trailing + body


def targets():
    # Both decks must see the same pin order for each shared file during this run.
    pex_deck = partial(render_pex_deck, pins_for=cache(declared_pins))

    source = SIM / "driver-signal-quality/testbench"
    tb = json.loads((source / "tb.json").read_text())
    request = json.loads((SIM / REQUEST).read_text())
    refreshed = schematic_probes(request, tb, source / "tb.json")
    if refreshed != request:  # Otherwise the request is current in whatever layout it has.
        yield REQUEST, json.dumps(refreshed, indent=2) + "\n"
    yield pex_deck(source, tb, REQUEST, TITLE)

    source = SIM / "driver-static/testbench"
    yield pex_deck(source, json.loads((source / "tb.json").read_text()),
                   STATIC_REQUEST, STATIC_TITLE, ENDPOINTS)


def main(argv):
    return refresh_existing(SIM, targets(), argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
