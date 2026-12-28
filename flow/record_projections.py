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

Two projections live here. `supply_net_correspondence` (#748) is a curated LVS
report's supply rows; `analog_erc_fields` (#1053) is the eleven `stages.erc`
fields an analog layout record takes from its ERC envelope. Those had been
mapped once in the writer and once in the lint, and the two copies already
disagreed on what a skipped row is: the writer read a skipped tie by its rule
id, the lint by the word "missing_tie" anywhere in the row.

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


TIE_RULE = "erc.missing_tie"
SUPPLY_SHORT_RULE = "erc.supply_short"


def _rows_of_rule(rows: Iterable, rule: str) -> list:
    """The rows (dicts with an `id`) whose `id` starts with `rule`, in the report's order."""
    return [
        row for row in (rows or [])
        if isinstance(row, dict) and str(row.get("id", "")).startswith(rule)
    ]


def analog_erc_fields(erc_report: dict) -> dict:
    """The eleven `stages.erc` fields an analog layout record takes from an ERC envelope.

    Keyed and ordered as the lint compares them: `erc_status` and
    `erc_finding_count`; the supply spec's `spec_sha256`; the verifiable `deck`
    identity, `name` and `content_hash` only or `None` without a deck;
    `supply_islands`, each declared net's `matched_islands`; the `erc.missing_tie`
    and `erc.supply_short` work among the rule ids `checked`; the rows
    `skipped` and `inapplicable` for those two rules; and the envelope's own
    `checked_by_assertion` and `substrate_bodies` lists.

    A `skipped` or `inapplicable` row is a dict with an `id`, and it belongs to
    a rule when that `id` starts with the rule's prefix. What a row's `reason`
    says is not asked: an unrelated skipped rule whose reason mentions a tie is
    not a skipped tie, where a search for the word would have counted it
    (#1053). How many islands or ties there should be is not asked here either;
    that is the runner's and the lint's own gate.

    A section the envelope lacks or sets to null reads as empty, as the lint
    has always read a frozen report, so a malformed one yields fields to report
    against the record rather than an exception.
    """
    cov = erc_report.get("erc_coverage") or {}
    prov = erc_report.get("provenance") or {}
    deck = prov.get("deck")
    checked = cov.get("checked") or []
    return {
        "erc_status": erc_report.get("erc_status"),
        "erc_finding_count": erc_report.get("erc_finding_count"),
        "spec_sha256": (prov.get("spec") or {}).get("content_hash"),
        "deck": (
            {"name": deck.get("name"), "content_hash": deck.get("content_hash")}
            if isinstance(deck, dict)
            else None
        ),
        "supply_islands": {
            n.get("name"): n.get("matched_islands") for n in (erc_report.get("nets") or [])
        },
        "ties_checked": [c for c in checked if str(c).startswith(TIE_RULE)],
        "ties_skipped": _rows_of_rule(cov.get("skipped"), TIE_RULE),
        "supply_short_checked": [c for c in checked if str(c).startswith(SUPPLY_SHORT_RULE)],
        "supply_short_inapplicable": _rows_of_rule(cov.get("inapplicable"), SUPPLY_SHORT_RULE),
        "checked_by_assertion": cov.get("checked_by_assertion") or [],
        "substrate_bodies": prov.get("substrate_bodies") or [],
    }
