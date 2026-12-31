#!/usr/bin/env python3
"""Refresh the schematic-leg PEX DUTs from design/netlist, or check with --check."""

import argparse
import json
import re
import sys
from pathlib import Path

if __spec__ and __spec__.parent:
    from .harness.pex_runner import deck_includes, expand_input_path
else:
    from harness.pex_runner import deck_includes, expand_input_path

ROOT = Path(__file__).resolve().parents[1]
BENCHES = {
    "differential_driver": "diff-driver-pex",
    "differential_receiver": "diff-receiver-pex",
    "dplus_pullup": "dplus-pullup-pex",
    "se_receiver_dm": "se-receiver-dm-pex",
    "se_receiver_dp": "se-receiver-dp-pex",
}
SUBCKT = re.compile(rb"^[ \t]*\.subckt(?=\s|$)[^\r\n]*", re.IGNORECASE | re.MULTILINE)


# Full-line comment markers that ngspice steps over to join a "+" continuation.
COMMENTS = (b"*", b"$", b"#", b"//")
# ngspice also splits a pin list on punctuation such as "(" and ",", which whitespace
# splitting would keep inside a name; accept only names that both read the same way.
PIN = re.compile(rb"[A-Za-z0-9_]+")


def first_card(data: bytes) -> bytes:
    for line in data.splitlines():
        line = line.strip()
        if line and not line.startswith(COMMENTS):
            return line
    return b""


def declaration(data: bytes, path: Path, cell: str) -> tuple[re.Match[bytes], list[bytes]]:
    matches = list(SUBCKT.finditer(data))
    if len(matches) != 1:
        raise ValueError(f"{path}: expected one .subckt declaration, found {len(matches)}")
    header, = matches
    fields = header.group().split()
    pins = fields[2:]
    unsupported = [pin for pin in pins if not PIN.fullmatch(pin)]
    if unsupported:
        raise ValueError(f"{path}: unsupported .subckt pin syntax: {b' '.join(unsupported).decode(errors='replace')}")
    unique_pins = {pin.lower() for pin in pins}
    if not pins or fields[1] != cell.encode() or len(unique_pins) != len(pins):
        raise ValueError(f"{path}: expected .subckt {cell} with unique pins")
    if first_card(data[:header.start()]):
        raise ValueError(f"{path}: expected only comments before .subckt")
    if first_card(data[header.end():]).startswith(b"+"):
        raise ValueError(f"{path}: expected a single-line .subckt declaration")
    return header, pins


def shim_targets(root: Path) -> dict[Path, str]:
    """Map each DUT shim included by a bench's request decks to the cell it wraps."""
    root = root.resolve()
    managed = [(root / "sim" / bench / "testbench").resolve() for bench in BENCHES.values()]
    targets = {}
    for (cell, bench), testbench in zip(BENCHES.items(), managed):
        requests = sorted(testbench.glob("tb*.json"))
        if not requests:
            raise ValueError(f"sim/{bench}/testbench: no tb*.json requests")
        # Keyed by the unresolved path: a symlinked deck resolves its include beside the link.
        decks = {}
        for request in requests:
            tb = json.loads(request.read_bytes())
            if not isinstance(tb, dict) or not isinstance(tb.get("netlist"), str):
                raise ValueError(f"{request}: expected a netlist deck path")
            decks[request.parent / expand_input_path(tb["netlist"])] = None
        for deck in decks:
            includes = deck_includes(deck.read_bytes().decode())
            if len(includes) != 1:
                raise ValueError(f"{deck}: expected one .include, found {len(includes)}")
            target = (deck.parent / expand_input_path(includes[0])).resolve()
            if not any(target.is_relative_to(directory) for directory in managed):
                raise ValueError(f"{deck}: include {target} is outside the managed testbench directories")
            shim = target.relative_to(root)
            if targets.setdefault(shim, cell) != cell:
                raise ValueError(f"{shim}: included as both {targets[shim]} and {cell}")
    return targets


def refresh(root: Path, *, check: bool) -> int:
    changes = {}
    for shim, cell in shim_targets(root).items():
        export = Path("design/netlist") / f"{cell}.spice"
        source = (root / export).read_bytes()
        current = (root / shim).read_bytes()
        src_header, pins = declaration(source, export, cell)
        shim_header, declared = declaration(current, shim, cell)
        if sorted(pins) != sorted(declared):
            raise ValueError(f"{export}: pins {b' '.join(pins).decode()} differ from "
                             f"{shim}: {b' '.join(declared).decode()}")
        header = b" ".join([b".subckt", cell.encode(), *sorted(pins)])
        rendered = current[:shim_header.start()] + header + source[src_header.end():]
        if rendered != current:
            changes[shim] = rendered

    # A changed interface on any leaf must stop the refresh before the first write.
    if check and changes:
        for shim in changes:
            print(f"stale: {shim}", file=sys.stderr)
        print("Run python3 sim/make_pex_dut_shims.py to refresh.", file=sys.stderr)
        return 1
    for shim, rendered in changes.items():
        (root / shim).write_bytes(rendered)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report stale shims without writing")
    args = parser.parse_args()
    try:
        return refresh(ROOT, check=args.check)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    sys.exit(main())
