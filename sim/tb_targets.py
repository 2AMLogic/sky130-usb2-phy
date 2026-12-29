"""Check or rewrite the files rendered by the testbench generators (stdlib only)."""

import sys


def check_or_write(root, targets, check, *, create_missing):
    """Apply (relative path, text) `targets` under `root`, in order; return the exit code.

    With `check`, nothing is written: paths whose content differs are listed on stderr
    and the result is 1. `create_missing` makes a rewrite create parent directories and
    a check report a missing file as stale; without it a missing path raises.
    """
    stale = []
    for rel, text in targets:
        dst = root / rel
        if check:
            if (create_missing and not dst.is_file()) or dst.read_text() != text:
                stale.append(rel)
        else:
            if create_missing:
                dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(text)
    if stale:
        print("stale testbench inputs (rerun without --check to rewrite):", file=sys.stderr)
        for rel in stale:
            print(f"  sim/{rel}", file=sys.stderr)
        return 1
    return 0
