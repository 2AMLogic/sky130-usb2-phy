#!/usr/bin/env python3
"""Refresh the schematic-leg PEX DUTs from design/netlist, or check with --check."""

import argparse
import json
import re
import sys
from itertools import dropwhile
from pathlib import Path

if __spec__ and __spec__.parent:
    from .harness.pex_inputs import deck_includes, expand_input_path
else:
    from harness.pex_inputs import deck_includes, expand_input_path

ROOT = Path(__file__).resolve().parents[1]
BENCHES = {
    "differential_driver": "diff-driver-pex",
    "differential_receiver": "diff-receiver-pex",
    "dplus_pullup": "dplus-pullup-pex",
    "se_receiver_dm": "se-receiver-dm-pex",
    "se_receiver_dp": "se-receiver-dp-pex",
}
EVIDENCE_DIRS = ("campaigns", "netlist-snapshots", "records")  # append-only, never written
SUBCKT = re.compile(rb"^[ \t]*\.subckt(?=\s|$)[^\r\n]*", re.IGNORECASE | re.MULTILINE)


# Full-line comment markers that ngspice steps over to join a "+" continuation.
COMMENTS = (b"*", b"$", b"#", b"//")
COMMENT_MARKS = tuple(mark.decode() for mark in COMMENTS)  # the same marks, for a deck read as text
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


def schematic_dut_include(testbench: Path, tb: dict, request: str = "tb.json") -> Path:
    """Locate the single DUT file using the schematic runner's literal include path.

    `tb` is the document, or the mismatch campaign receiver, that `request` in `testbench` holds;
    the mismatch runner opens a receiver's includes the same way.
    """
    includes = tb.get("include")
    if not isinstance(includes, list) or len(includes) != 1 or not isinstance(includes[0], str):
        raise ValueError(f"{testbench / request}: expected one DUT include, found {includes}")
    export = testbench / includes[0]
    if not export.is_file():
        raise ValueError(f"{testbench / request}: DUT include {includes[0]!r} names {export}, "
                         "which is not an existing file")
    return export


def declared_pins(path: Path, cell: str) -> list[str]:
    _, pins = declaration(path.read_bytes(), path, cell)
    return [pin.decode() for pin in pins]


def read_pex_deck(sim_root: Path, bench: str, netlist: str, title_prefix: str,
                  *, literal: bool = False) -> tuple[Path, Path, str]:
    """Return the request-named path, the resolved destination and the validated text.

    The deck is located as the PEX runner locates it, or with `literal` as the mismatch
    runner does: by the name as written, without KLT's path expansion. It must be a
    testbench deck of this bench, outside the evidence directories, so that a refresh
    cannot overwrite a request, a DUT input or a frozen record. Resolve includes beside
    the named path, even when the destination is reached through a symlink.
    """
    root = (sim_root / bench).resolve()
    named = sim_root / bench / "testbench" / (netlist if literal else expand_input_path(netlist))
    deck = named.resolve()
    if (named.is_file() and deck.is_relative_to(root)
            and deck.relative_to(root).parts[0] not in EVIDENCE_DIRS):
        text = deck.read_text()
        if text.startswith(title_prefix):
            return named, deck, text
    raise ValueError(f"{bench}: netlist {netlist!r} names {named}, "
                     "which is not an existing testbench deck of this bench")


def reorder_instances(deck, cell, source_pins, target_pins):
    """Render the schematic deck's circuit body with `cell` instances in target pin order.

    Skip only leading blank lines and `*` comments. Every instance card must be a
    one-line `cell` instance, so none is left in source order.
    """
    lines = dropwhile(lambda line: not line.strip() or line.lstrip().startswith("*"),
                      deck.splitlines(keepends=True))
    body = []
    instance = None
    for line in lines:
        card = line.split()
        # A full-line comment or blank line does not end a card: ngspice joins a later "+".
        if not card or line.lstrip().startswith(COMMENT_MARKS):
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


def swap_cards(deck, swaps, error):
    """Return `deck` with each card named in `swaps` replaced by the text given for it, and those cards.

    A card is named by its first token in any letter case, as ngspice names a device, so `cdm`
    and `CDM` are two cards of one name. Each name must belong to exactly one card of `deck`, or
    a ValueError opening with `error` lists the strays. A named card takes the `+` lines that
    continue it. Comments and blank lines stay. A card that ends the deck without a newline is
    returned with one, to fit any deck.
    """
    names = {name.lower(): name for name in swaps}
    found = {name: [] for name in swaps}
    kept = []
    taken = None
    for line in deck.splitlines(keepends=True):
        card = line.split()
        if not card or line.lstrip().startswith(COMMENT_MARKS):
            kept.append(line)
        elif taken is not None and card[0].startswith("+"):
            taken[-1] += line
        elif card[0].lower() in names:
            name = names[card[0].lower()]
            taken = found[name]
            taken.append(line)
            kept.append(swaps[name])
        else:
            taken = None
            kept.append(line)
    stray = [f"{name} ({len(cards)})" for name, cards in found.items() if len(cards) != 1]
    if stray:
        raise ValueError(f"{error}, found {', '.join(stray)}")
    cards = {name: card if card.endswith("\n") else card + "\n" for name, (card,) in found.items()}
    return "".join(kept), cards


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
    exports = {}  # cell -> (export pins, rendered declaration and body), from one read
    for shim, cell in shim_targets(root).items():
        export = Path("design/netlist") / f"{cell}.spice"
        if cell not in exports:
            source = (root / export).read_bytes()
            src_header, pins = declaration(source, export, cell)
            header = b" ".join([b".subckt", cell.encode(), *sorted(pins)])
            exports[cell] = pins, header + source[src_header.end():]
        pins, body = exports[cell]
        current = (root / shim).read_bytes()
        shim_header, declared = declaration(current, shim, cell)
        if sorted(pins) != sorted(declared):
            raise ValueError(f"{export}: pins {b' '.join(pins).decode()} differ from "
                             f"{shim}: {b' '.join(declared).decode()}")
        rendered = current[:shim_header.start()] + body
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
