#!/usr/bin/env python3
"""Render the FS driver's post-layout signal-quality deck from the schematic deck (stdlib only).

The deck `sim/diff-driver-pex/testbench/tb-sq.json` requests keeps its own preamble
(the comment header and the single DUT `.include`, the swap point). Its circuit cards
are those of the deck `sim/driver-signal-quality/testbench/tb.json` names, with each
driver instance's nets moved, by pin name, from the schematic export's order to the
order the included DUT shim declares.

    python3 make_driver_pex_tb.py           # refresh the deck
    python3 make_driver_pex_tb.py --check   # exit 1 if the committed deck is stale
"""

import json
import sys
from itertools import takewhile
from pathlib import Path

if __spec__ and __spec__.parent:
    from .harness.pex_runner import deck_includes, expand_input_path
    from .make_pex_dut_shims import declaration
    from .make_se_receiver_tb import circuit_lines, pex_deck_path, reorder_instances
    from .tb_targets import check_or_write
else:
    from harness.pex_runner import deck_includes, expand_input_path
    from make_pex_dut_shims import declaration
    from make_se_receiver_tb import circuit_lines, pex_deck_path, reorder_instances
    from tb_targets import check_or_write

SIM = Path(__file__).resolve().parent
CELL = "differential_driver"
BENCH = "diff-driver-pex"
TITLE = "* driver-sq-pex -- "  # marks the deck a refresh may replace


def pins(path):
    return [pin.decode() for pin in declaration(path.read_bytes(), path, CELL)[1]]


def preamble(deck):
    """The deck's leading comments, blank lines and `.include`."""
    return "".join(takewhile(
        lambda line: not line.strip() or line.lstrip().startswith("*") or deck_includes(line),
        deck.splitlines(keepends=True)))


def targets():
    source = SIM / "driver-signal-quality/testbench"
    schematic = (source / json.loads((source / "tb.json").read_text())["netlist"]).read_text()
    if deck_includes(schematic):
        raise ValueError("the signal-quality deck must supply its DUT through tb.json's include field")

    request = json.loads((SIM / BENCH / "testbench/tb-sq.json").read_text())
    named, deck = pex_deck_path(BENCH, request["netlist"], TITLE)
    head = preamble(deck.read_text())
    includes = deck_includes(deck.read_text())
    if len(includes) != 1 or deck_includes(head) != includes:
        raise ValueError(f"{BENCH}: {named} must have a single .include, before its circuit cards")

    export = SIM.parent / f"design/netlist/{CELL}.spice"
    shim = named.parent / expand_input_path(includes[0])
    source_pins, target_pins = pins(export), pins(shim)
    if sorted(source_pins) != sorted(target_pins):
        raise ValueError(f"{BENCH}: {shim} pins {' '.join(target_pins)} differ from "
                         f"{export}: {' '.join(source_pins)}")
    body = reorder_instances(circuit_lines(schematic), CELL, source_pins, target_pins)
    yield deck.relative_to(SIM.resolve()).as_posix(), head + body


def main(argv):
    try:
        rendered = list(targets())
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return check_or_write(SIM, rendered, "--check" in argv, create_missing=False)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
