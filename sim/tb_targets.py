"""Shared by the testbench generators: the checked schematic probe lookup, and the loop that
checks or rewrites the files they render (stdlib only)."""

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


def check_or_write(root, targets, check, *, create_missing):
    """Apply (relative path, text) `targets` under `root`, in order; return the exit code.

    In check mode, list stale paths on stderr and return 1 if any are stale.
    In refresh mode, write only missing files or files whose bytes differ.
    With `create_missing`, refresh creates parent directories and check reports
    missing files as stale.
    """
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


def refresh_existing(root, targets, argv):
    """Render all targets before checking or rewriting them in existing directories.

    Report a rendering `ValueError` on stderr and return 2. For a missing output
    file, `--check` raises FileNotFoundError and rewrite creates the file.
    """
    try:
        rendered = list(targets)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return check_or_write(root, rendered, "--check" in argv, create_missing=False)
