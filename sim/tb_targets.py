"""Shared by the testbench generators: the checked schematic probe lookup, and the argument
parser and loop that check or rewrite the files they render (stdlib only)."""

import argparse
import sys

if __spec__ and __spec__.parent:
    from .harness.integrity import write_text_bytes
else:
    from harness.integrity import write_text_bytes


def schematic_spice(tb, name, bench, selector, definition):
    """Return the schematic `spice` expression of probe `name`, which `bench`'s `selector` selects."""
    probe = tb["measure"].get(name)
    # The schematic runner uses expr whenever that key is present, even alongside spice.
    spice = probe.get("spice") if isinstance(probe, dict) and "expr" not in probe else None
    if not isinstance(spice, str) or not spice.strip():
        raise ValueError(f"{bench}: {selector} selects measurement {name!r}, "
                         f"which requires a nonblank spice expression and no expr key in {definition}")
    return spice


def check_or_write(root, targets, argv, *, create_missing, preflight=False):
    """Apply (relative path, text) `targets` under `root`, in order; return the exit code.

    `argv` is `--check` or nothing. `--help` exits 0 and any other argument exits 2,
    both before `targets` is consumed, so neither reads or writes a file.

    In check mode, list stale paths on stderr and return 1 if any are stale.
    In refresh mode, write only missing files or files whose bytes differ.
    With `create_missing`, refresh creates parent directories and check reports
    missing files as stale. Without it, the directories must exist and check
    raises FileNotFoundError for a missing file.
    With `preflight`, render all targets before checking or rewriting any: report
    a rendering `ValueError` on stderr and return 2.
    """
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        description="Refresh the files this generator renders, writing only those that are missing or differ.",
    )
    parser.add_argument("--check", action="store_true",
                        help="write nothing: list the stale files on stderr and exit 1 if there are any")
    check = parser.parse_args(argv).check
    if preflight:
        try:
            targets = list(targets)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    stale = []
    for rel, text in targets:
        dst = root / rel
        if check:
            if (create_missing and not dst.is_file()) or dst.read_text() != text:
                stale.append(rel)
        else:
            data = write_text_bytes(text)
            try:
                if dst.is_file() and dst.read_bytes() == data:
                    continue
            except OSError:
                pass  # A target that cannot be read may still be writable.
            if create_missing:
                dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
    if stale:
        print("stale testbench inputs (rerun without --check to rewrite):", file=sys.stderr)
        for rel in stale:
            print(f"  sim/{rel}", file=sys.stderr)
        return 1
    return 0
