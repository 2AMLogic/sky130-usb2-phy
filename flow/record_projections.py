"""Pure projections of `klt` envelopes into the record fields a writer and the lint share.

A record writer derives a field from the envelope a run just produced; the
lint re-derives the same field from the frozen envelope the record cites and
fails the record when the two differ. Written twice, a change to what a
projection keeps or to how it normalises a row lands in one copy only, and the
writer mints append-only records the lint rejects. So each such projection
lives here once, and both callers pass their own inputs: the analog record
writer (`layout/analog/run_checks_common.py`) the run's report and the leaf's
configured supply nets, the lint (`flow/check_records.py`) the frozen report it
read and validated itself and the supply names the record's ERC stage carries.

Every function here is pure: it opens no file and reads no path. Pure standard
library, like the lint.
"""

from __future__ import annotations

from collections.abc import Iterable


def supply_net_correspondence(lvs_report: dict, supply_nets: Iterable[str]) -> list[dict]:
    """The curated LVS `net_correspondence` rows that name a supply net, as a record stores them.

    A row is kept when its `layout` or its `reference` name is one of
    `supply_nets`, compared exactly, so a reference-only match is kept too.
    Each kept row becomes `layout`, `reference` and `pin`, in that order, with
    `pin` the truth value of the row's `pin`; the envelope's other columns are
    dropped. The rows are ordered by the two names as strings, so a missing
    name sorts like the text "None" and one report's rows come out in the same
    order for every caller. How many rows there should be is not asked here.
    """
    wanted = set(supply_nets)
    rows = []
    for row in lvs_report.get("net_correspondence") or []:
        if row.get("layout") in wanted or row.get("reference") in wanted:
            rows.append({
                "layout": row.get("layout"),
                "reference": row.get("reference"),
                "pin": bool(row.get("pin")),
            })
    return sorted(rows, key=lambda r: (str(r["layout"]), str(r["reference"])))
