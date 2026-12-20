"""Bit stuffing / destuffing, USB 2.0 Spec Rev 2.0 section 7.1.9:

    "... a zero is inserted after every six consecutive ones in the data
    stream before the data is NRZI encoded. This guarantees at least one
    transition every seven bit times, thus guaranteeing that the receiver
    maintains bit and data synchronization."

Stuffing covers every bit **after** SYNC through the end of CRC. SYNC
itself is a fixed pattern that is never stuffed, but its **last bit is a
`1`** (`0000 0001`, LSB-first) and the count starts there: the run of
consecutive ones that the first post-SYNC bit continues is already at one
(`spec/decision-records/0010`). That is what `run` says -- the number of
consecutive `1`s already received when the given bit list begins, 0 to 5.
`packets.py` is the layer that decides which fields to stuff, and it
passes `run=1` for a packet's post-SYNC field (`packets.SYNC_RUN`). The
default `run=0` is the same rule on a stream that opens on a fresh count,
which is what `verification/golden/vectors.json`'s `bit_stuffing_six_ones`
states by hand; `bit_stuffing_sync_one_carried` is the same input rule
with the SYNC one carried.

**Stuff bit immediately before EOP:** if the *last* six bits of the
protected field happen to be `1`, `stuff()` inserts the stuff bit as the
very last bit of its output, with nothing (in-protocol) following it but
EOP. This is the edge case `spec/architecture.md` calls out by name, and
this module handles it with no special-casing at all: the algorithm below
doesn't know where the field ends relative to EOP, it just keeps counting.
See `usbfs.scenarios.stuff_before_eop_payload` for a constructed example
and `verification/golden/vectors.json`'s `stuff_before_eop_data_packet`
entry for its provenance.
"""


class StuffingError(ValueError):
    """Raised by `destuff()` on a bit-stuff violation: a 7th consecutive
    `1` appeared where a stuffed `0` was mandatory."""


def _check_run(run):
    # Six would mean the very next bit is already a mandatory stuff bit,
    # which no field opens on; anything beyond, or below zero, is a
    # caller error rather than a stream to encode.
    if not isinstance(run, int) or not 0 <= run <= 5:
        raise ValueError(f"run must be an integer 0..5, got {run!r}")


def stuff(bits, run=0):
    """Insert a `0` after every six consecutive `1`s. `run` is the count
    of consecutive `1`s the stream opens on (see the module docstring)."""
    _check_run(run)
    out = []
    for bit in bits:
        out.append(bit)
        if bit == 1:
            run += 1
            if run == 6:
                out.append(0)
                run = 0
        else:
            run = 0
    return out


def destuff(bits, run=0):
    """The inverse of `stuff()`: drops the `0` that follows every six
    consecutive `1`s. Raises `StuffingError` if a run of six `1`s is
    followed by another `1` instead of the mandatory stuffed `0`. `run`
    is the opening count, the same value `stuff()` was given."""
    _check_run(run)
    out = []
    for bit in bits:
        if run == 6:
            if bit != 0:
                raise StuffingError(
                    "bit-stuff violation: expected a stuffed 0 after six consecutive 1s"
                )
            run = 0
            continue
        out.append(bit)
        run = run + 1 if bit == 1 else 0
    return out
