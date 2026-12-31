"""Check or rewrite the files rendered by the testbench generators (stdlib only)."""

import locale
import os
import sys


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
            # Match Path.write_text's encoding and newline translation byte for byte.
            data = text.replace("\n", os.linesep).encode(locale.getpreferredencoding(False))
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
