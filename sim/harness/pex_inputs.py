"""Path rules for PEX bench inputs, shared by staging and the deck generators.

Keep this module stdlib-only: the generators import it, and the PVT runner's
spec_limits imports one of them, so a harness import here can close a cycle.
"""

from __future__ import annotations

import os


def deck_includes(text: str) -> list[str]:
    """Direct SPICE include targets, in deck order and relative to the deck."""
    out = []
    for line in text.splitlines():
        parts = line.strip().split(maxsplit=1)
        if len(parts) == 2 and parts[0].lower() in (".include", ".inc"):
            target = parts[1]
            if target[0] in ('"', "'") and target[-1] == target[0]:
                target = target[1:-1]
            out.append(target)
    return out


def expand_input_path(name: str) -> str:
    """Apply KLT's path expansion before locating a testbench input."""
    return os.path.expanduser(os.path.expandvars(name))
