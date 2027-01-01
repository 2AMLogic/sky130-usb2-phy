"""Include and path rules for PEX bench inputs, shared by staging and the deck generators.

Keep this module stdlib-only: the generators import it, and the PVT runner's
spec_limits imports one of them, so a harness import here can close a cycle.
"""

from __future__ import annotations

import os
from itertools import takewhile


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


def leading_dut_include(text: str, error: str) -> tuple[str, str, str]:
    """Return the sole DUT include target, header through it, and trailing preamble.

    Only blank lines and star comments may precede the include. Both preamble
    fragments retain their line endings so the generator can format the join.
    """

    def comment_or_blank(line: str) -> bool:
        return not line.strip() or line.lstrip().startswith("*")

    lines = iter(text.splitlines(keepends=True))
    header_lines = []
    for line in lines:
        header_lines.append(line)
        if not comment_or_blank(line):
            break

    header = "".join(header_lines)
    includes = deck_includes(header)
    if len(includes) != 1 or includes != deck_includes(text):
        raise ValueError(error)
    return includes[0], header, "".join(takewhile(comment_or_blank, lines))


def expand_input_path(name: str) -> str:
    """Apply KLT's path expansion before locating a testbench input."""
    return os.path.expanduser(os.path.expandvars(name))
