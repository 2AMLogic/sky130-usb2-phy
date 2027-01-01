"""Exact-pair schematic-leg equivalence gate for the klt pex leaf runners.

All leaf benches use this gate through sim/harness/pex_runner.py. Each
committed schematic reference covers more corners than its PEX request. A
delta with the expected row count can contain matching reference values for
unrequested corners. The expected (corner id, raw measurement name) pairs come
from the bench's requested units. The schematic leg is equivalent only
when the envelope's delta carries every expected pair exactly once, nothing extra,
finite values throughout, and each schematic_value equal to the committed record's
value at relative deviation <= 1e-6. Toolchain-free: pure functions over committed
JSON, nothing written, no klt.

The graded benches (the single-ended receivers, the D+ pull-up) read the
extracted leg of the same request through `extracted_corners`: each requested
corner's id, supply and raw extracted measurements, in request order. It is
consumed by the one report helper, `pex_runner.grade_corners`, on behalf of a
bench's `grade_corner` evaluator. That is a view, not a gate -- which rows
are valid, and the exit status, stay with `check_equivalence`.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

REL_TOL = 1e-6


def _unit_corner_id_and_voltage(unit: dict) -> tuple[str, float]:
    """Return the report's corner ID and the unit's unrounded supply voltage."""
    supply = unit.get("supply_v") or {}
    if len(supply) != 1:
        raise ValueError(f"expected exactly one supply in unit {unit!r}, got {sorted(supply)}")
    volt = float(next(iter(supply.values())))
    return f"{unit['process']}/{volt:.3f}V/{float(unit['temperature_c']):g}C", volt


def unit_corner_id(unit: dict) -> str:
    """The klt corner id of one request unit, e.g. ``ff_lh/3.000V/100C``.

    Same spelling the committed sim reports use: ``<process>/<supply:.3f>V/<temp:g>C``.
    """
    return _unit_corner_id_and_voltage(unit)[0]


def _requested_corners(tb: dict) -> Iterator[tuple[str, float, list[str]]]:
    """The request's ``(corner id, unrounded supply, measurement names)`` per
    unit, both in request order with repeats kept."""
    names = [m["name"] for m in tb["measurements"]]
    for unit in tb["corners"]["units"]:
        yield (*_unit_corner_id_and_voltage(unit), names)


def expected_pairs(tb: dict) -> list[tuple[str, str]]:
    """Every (corner id, measurement name) the requested bench must report:
    corners x measurements of the pex request's own tb.json, nothing broader."""
    if not (tb.get("corners") or {}).get("units") or not tb.get("measurements"):
        raise ValueError("tb.json declares no corner units or no measurements")
    return [(cid, name) for cid, _, names in _requested_corners(tb) for name in names]


def extracted_corners(envelope: dict, tb: dict) -> Iterator[tuple[str, float, dict]]:
    """The extracted leg per requested corner, in request order, as the shared
    report helper (``pex_runner.grade_corners``) reads it for a bench's
    ``grade_corner``: ``(corner id, supply voltage, raw measurements)``.

    ``raw`` maps every measurement name of the request to that (corner id,
    spec_row) delta row's ``extracted_value`` -- None where the envelope carries
    no such row and where the row carries no extracted value. Rows the request
    did not ask for are never read, and of duplicate rows the last one is. A
    value passes through as it came (a bool, a string, a non-finite float):
    failing it is the bench's own check. This is the grading view alone; which
    rows are valid, and the exit status, stay with ``check_equivalence``.
    """
    extracted = {(r.get("corner_id"), r.get("spec_row")): r.get("extracted_value")
                 for r in envelope.get("delta") or []}
    for cid, supply, names in _requested_corners(tb):
        yield cid, supply, {name: extracted.get((cid, name)) for name in names}


def committed_values(reference_report: dict) -> dict[tuple[str, str], float]:
    """(corner id, measurement name) -> value, from the committed schematic record's
    raw report (raw report units; no bench display scaling applied here or anywhere
    in this gate)."""
    out: dict[tuple[str, str], float] = {}
    for corner in reference_report.get("corners") or []:
        for m in corner.get("measurements") or []:
            out[(corner["corner_id"], m["name"])] = m.get("value")
    return out


def check_equivalence(envelope: dict, tb: dict, reference_report: dict,
                      rel_tol: float = REL_TOL,
                      require_pass_status: bool = True) -> tuple[bool, list[dict]]:
    """Grade a klt pex envelope's schematic leg against the committed record.

    Equivalent (True) only when: the envelope status is ``pass`` (unless
    `require_pass_status` is False, for a bench whose extracted leg is expected to
    fail: the envelope status then reflects that leg, not the schematic leg); the delta's
    (corner_id, spec_row) set is exactly the requested bench's expected pairs, each
    appearing exactly once (missing, duplicate and unexpected rows all fail), each delta
    row matching one expected pair only (a request naming a pair twice -- two units whose
    supplies round to one corner id, or a repeated measurement name -- is credited once
    and reports the second occurrence missing); every
    schematic_value is a finite number; and each is within rel_tol (relative) of the
    committed value for the same pair. Returns (ok, rows) where rows describe every
    failure and one row per expected pair otherwise (verdict ``ok`` with the
    relative deviation recorded).
    """
    expected = expected_pairs(tb)
    committed = committed_values(reference_report)
    rows: list[dict] = []

    def fail(cid, name, verdict, want=None, got=None):
        rows.append({"corner_id": cid, "measurement": name, "committed": want,
                     "schematic": got, "verdict": verdict})

    if require_pass_status and envelope.get("status") != "pass":
        fail("-", "(envelope)", f"envelope status {envelope.get('status')!r} != 'pass'")

    seen: dict[tuple[str, str], dict] = {}
    for row in envelope.get("delta") or []:
        key = (row.get("corner_id"), row.get("spec_row"))
        if key in seen:
            fail(key[0], key[1], "duplicate delta row", committed.get(key),
                 row.get("schematic_value"))
            continue
        seen[key] = row
    matched = [seen.pop(key, None) for key in expected]
    for key in sorted(seen, key=lambda k: (k[0] or "", k[1] or "")):
        fail(key[0], key[1], "delta row is not a requested (corner, measurement) pair of "
             "the testbench", committed.get(key), seen[key].get("schematic_value"))

    for key, row in zip(expected, matched, strict=True):
        want = committed.get(key)
        got = (row or {}).get("schematic_value")
        if want is None or not isinstance(want, (int, float)) or not math.isfinite(want):
            fail(key[0], key[1], "no finite committed value in the reference record", want, got)
            continue
        if row is None:
            fail(key[0], key[1], "missing delta row (requested pair absent from the envelope)",
                 want, None)
            continue
        if not isinstance(got, (int, float)) or not math.isfinite(got):
            fail(key[0], key[1], f"schematic value missing or non-finite ({got!r})", want, got)
            continue
        dev = abs(got - want) / max(abs(want), 1e-300)
        comparison = {"corner_id": key[0], "measurement": key[1], "committed": want,
                      "schematic": got}
        # equivalence.json preserves a different field order for each verdict.
        if dev <= rel_tol:
            comparison.update(rel_dev=dev, verdict="ok")
        else:
            comparison.update(verdict="MISMATCH", rel_dev=dev)
        rows.append(comparison)
    return all(row["verdict"] == "ok" for row in rows), rows
