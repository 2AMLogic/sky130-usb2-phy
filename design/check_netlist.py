#!/usr/bin/env python3
"""Freshness check for design/netlist/<cell>.spice (exit 0 current, 3 stale).

    python3 design/check_netlist.py differential_receiver

klt re-exports the schematic as a subcircuit using the pinned sky130A
xschemrc and compares it with the committed netlist. The check ignores
continuation-line wrapping and comments, including pin-direction annotations.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Appended, never inserted at the front: `sim/check_records.py` would shadow
# the flow lint for anything that imports it by name.
sys.path.append(str(HERE.parent / "sim"))
from harness import pdk_pin  # noqa: E402  (path set above; the shared pinned-PDK search, #304)


def main() -> int:
    cell = sys.argv[1]
    try:
        rcfile = pdk_pin.resolve_pinned_tree("sky130A", pdk_pin.xschem_rcfile)[0]
    except pdk_pin.PdkPinError as exc:
        sys.exit(f"check_netlist: {exc}")

    return subprocess.run([
        "klt", "netlist", str(HERE / f"{cell}.sch"),
        "-o", str(HERE / "netlist" / f"{cell}.spice"),
        "--check", "--block", "--ignore-comments",
        "--rcfile", str(rcfile), "--pdk", "sky130A",
    ]).returncode


if __name__ == "__main__":
    sys.exit(main())
