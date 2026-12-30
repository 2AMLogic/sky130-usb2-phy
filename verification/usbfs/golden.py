"""Golden fixtures shared by the cocotb benches, decoded from
`verification/golden/vectors.json`.

SYNC and the body are the literal levels checked into that file, never
encoder output, so the encoder under test cannot supply its own expected
result.
"""

import json
from pathlib import Path

from .linestate import LineState
from .packets import EOP_STATES

_VECTORS = json.loads(
    (Path(__file__).parent.parent / "golden" / "vectors.json").read_text()
)


def first_byte_ff_wire():
    """(byte stream, SYNC..EOP line states) of the golden
    `wire_first_byte_ff_after_sync` vector: a first byte of 0xFF, then 0x00.
    Each call returns fresh objects."""
    vec = _VECTORS["wire_first_byte_ff_after_sync"]
    sync = [LineState(s) for s in _VECTORS["nrzi_sync"]["expected_levels"]]
    body = [LineState(s) for s in vec["line_states_after_sync"]]
    return bytes(vec["byte_stream"]), sync + body + list(EOP_STATES)
