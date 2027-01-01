"""Record field helpers shared by evidence writers and the flow lint.

Writers pass the outputs of a run. The lint reads the evidence cited by a
record and uses these same calculations to check the recorded values.

For analog layout records, `supply_net_correspondence` (#748) selects a curated
LVS report's supply rows. `analog_erc_fields` (#1053) derives the eleven
`stages.erc` fields from the ERC envelope. UTMI post-layout records project
test results and SDF dropped-class counts from functional-verification
envelopes, and clock-domain coverage from the as-built netlist and SDF.
`warnings_only_mismatches` and `supply_to_signal_pairings` derive two
`stages.lvs` fields of a UTMI physical record from its LVS envelope. `utmi_erc_fields`
(#1236) derives the seven `stages.erc` supply-read fields of a UTMI physical record.
`STA_SLACK_FIELDS` and `STA_TIMING_FIELDS` (#1277) name the STA envelope's
timing results that the UTMI physical and post-layout records quote.
`extraction_counts` (#1842) names the five parasitic-extraction counts of a UTMI
post-layout record, shared by the post-layout writer and the flow lint.
`is_sentinel` and `pass_problem` are the timing gate's predicates, shared by the
timing writer (`run_flow.evaluate_timing`) and the lint. The physical writer
and lint share `hold_slack_ok` for the hold verdict and `sta_coverage_problem`
for corner eligibility.

`SYNTH_REPORT_FILENAME` (#1566) names the UTMI synthesis envelope, shared by the
synthesis driver and the flow lint. `SYNTH_NETLIST_PATH` (#1896) is the
repo-relative path of the committed synthesis netlist the synthesis driver
publishes, shared by the synthesis and physical drivers, the flow lint and
`signoff/check.py`.

`POSTLAYOUT_REPORT_FILENAMES` and `POSTLAYOUT_REQUEST_FILENAMES` (#1499) name
the UTMI post-layout reports and as-run requests by stage, shared by the
post-layout driver, the flow lint and `signoff/check.py`.

`PHYSICAL_REPORT_FILENAMES` and `PHYSICAL_REQUEST_FILENAMES` (#1518) do the same
for the UTMI physical run, shared by the physical driver and the flow lint.

`SKY130_ERC_DECK` and `is_pinned_erc_deck` are the one pin of the SKY130 analog
ERC deck, shared by the analog runner, the flow lint and `signoff/check.py`.
`ANALOG_PDK_PINS_REL` (#1898) is the repo-relative path of the PDK pin document
every analog layout record cites, shared by the analog runner and the flow lint.

`parse_record_meta` (#1218) decodes a flow record's `<!-- record-meta ... -->`
header for the flow drivers, the signoff gate and the flow lint, and raises
`RecordMetaMarkerError` when a header marker is missing. `read_record_meta` is
its UTF-8 file reader for the flow drivers and the signoff gate. `format_record_meta`
(#1630) writes that header for the four record renderers.

`LAYOUT_OF_RECORD_CORNER` and `LAYOUT_OF_RECORD_DECISION` (#1271) name the UTMI
build committed under `layout/` (decision record 0017), shared by the physical
and post-layout drivers, the flow lint and the signoff gate.
`LAYOUT_OF_RECORD_PATHS` names that build's four routed outputs by role, for
the same readers. `POSTLAYOUT_OUTPUT_PATHS` names the committed SPEF and SDF
derived from that build.

`UTMI_NOMINAL_CORNER` (#1660) is the corner of decision record 0017's nominal
roles, synthesis and the SDF delay, shared by the physical and post-layout
drivers and the signoff gate.

This module uses only the standard library. `read_record_meta` reads a record
file and `rtl_source_paths` lists the UTMI RTL in a caller's checkout.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

UTMI_NOMINAL_CORNER = "tt_025C_1v80"
LAYOUT_OF_RECORD_CORNER = "ss_n40C_1v60"
LAYOUT_OF_RECORD_DECISION = "spec/decision-records/0017-utmi-top-layout-of-record.md"
# Repo-relative paths of the layout-of-record outputs, by role.
LAYOUT_OF_RECORD_PATHS = {
    "gds": "layout/usb_utmi_top.gds",
    "def": "layout/usb_utmi_top.def",
    "verilog": "layout/usb_utmi_top.asbuilt.v",
    "extracted": "layout/usb_utmi_top.extracted.spice",
}
# Committed supply spec and report for the layout-of-record ERC read.
PHYSICAL_ERC_SPEC = "layout/erc-supply-spec-usb_utmi_top.json"
PHYSICAL_ERC_REPORT = "layout/erc-supply-report-usb_utmi_top.json"
# Repo-relative destinations in the order the post-layout writer copies them.
POSTLAYOUT_OUTPUT_PATHS = {
    "spef": "layout/usb_utmi_top.spef",
    "sdf": "layout/usb_utmi_top.sdf",
}

# Analog layout report basenames in the order the writer freezes them.
ANALOG_REPORT_FILENAMES = {
    "drc_curated": "drc-report.json",
    "drc_native": "drc-native-report.json",
    "lvs": "lvs-report.json",
    "lvs_curated": "lvs-curated-report.json",
    "erc": "erc-supply-report.json",
}
ANALOG_CURATED_LVS_REQUEST_FILENAME = "request-lvs-curated.json"
# Repo-relative path of the PDK pin document every analog layout record cites.
ANALOG_PDK_PINS_REL = "sim/pdk-pins.json"

# UTMI synthesis envelope basename and downstream stages declared not run, in record order.
SYNTH_REPORT_FILENAME = "synthesize-report.json"
SYNTH_ONLY_NOT_RUN_STAGES = ("place_and_route", "sta", "extract", "lvs", "drc")
# Repo-relative path of the committed synthesis netlist the synthesis driver publishes.
SYNTH_NETLIST_PATH = "design/netlist/usb_utmi_top.v"

# UTMI post-layout basenames by stage, in stage order: each stage's report and
# its as-run request.
POSTLAYOUT_REPORT_FILENAMES = {
    "parasitics_extract": "extract-parasitics-report.json",
    "sta_sdf": "sta-sdf-report.json",
    "functional_verification": "functional-verification-report.json",
}
POSTLAYOUT_REQUEST_FILENAMES = {
    "parasitics_extract": "invocation-extract-parasitics.json",
    "sta_sdf": "request-sta-sdf.json",
    "functional_verification": "request-postlayout-fv.json",
}

# UTMI physical basenames by stage, in stage order: each stage's report and its
# request. `erc` is a report only.
PHYSICAL_REPORT_FILENAMES = {
    "place_and_route": "place-and-route-report.json",
    "sta": "sta-report.json",
    "sta_clk_144": "sta-clk_144-report.json",
    "sta_clk_utmi": "sta-clk_utmi-report.json",
    "sta_cdc": "sta-cdc-report.json",
    "extract": "extract-report.json",
    "lvs": "lvs-report.json",
    "drc": "drc-report.json",
    "erc": "erc-report.json",
}
PHYSICAL_REQUEST_FILENAMES = {
    "place_and_route": "request-par.json",
    "sta": "request-sta.json",
    "sta_clk_144": "request-sta-clk_144.json",
    "sta_clk_utmi": "request-sta-clk_utmi.json",
    "sta_cdc": "request-sta-cdc.json",
    "extract": "invocation-extract.json",
    "lvs": "request-lvs.json",
    "drc": "invocation-drc.json",
}

SKY130_ERC_DECK = {
    "name": "sky130",
    "content_hash": "sha256:325e3e3961a67f0ea98be5aa5157fff686d63cad5943c2c18bcc8ac5d0f2f1fc",
}
ERC_SUBSTRATE_WORK_ID = "erc.supply_short.substrate"
# In the order the analog runner measures and records the layers.
SKY130_ISOLATION_LAYERS = {
    "dnwell": {"layer": "64/18", "role": "substrate_isolation"},
    "nwell": {"layer": "64/20", "role": "nwell_ring_and_well_body"},
}


def is_pinned_erc_deck(deck: dict) -> bool:
    """Whether a deck identity's `name` and `content_hash` are the pinned ones.

    Other keys, such as `released`, are not compared. A missing or unverifiable
    identity is for each caller to diagnose before or instead of this.
    """
    return {key: deck.get(key) for key in SKY130_ERC_DECK} == SKY130_ERC_DECK


def rtl_source_paths(repo_root: Path) -> Iterable[Path]:
    """Yield the matching UTMI RTL paths with their checkout spelling."""
    return (repo_root / "rtl").glob("usb_*.v")


# OpenSTA reports 1e+39 when a design has no constrained timing path at all.
# It is a positive number, so a naive `wns >= 0` gate reads it as an enormous
# margin. Anything at or beyond this magnitude is the sentinel, not a slack.
UNCONSTRAINED_SENTINEL_FLOOR = 1e30


def is_sentinel(value) -> bool:
    return isinstance(value, (int, float)) and abs(value) >= UNCONSTRAINED_SENTINEL_FLOOR


def pass_problem(wns, tns) -> str | None:
    """Why a `pass` does not hold for these numbers, or None when it does.

    The one constrained-pass rule, shared by the drivers (run_flow.evaluate_timing,
    which produces the verdict) and the lint (check_timing_gate, which audits a
    recorded one): WNS >= 0 AND TNS >= 0, from a real measurement. A slack that
    is not a number is no measurement either: the rule says so for every
    caller, since one of them (`physical_eligibility_problem`) asks without
    having checked the record's types first (issue #710).
    """
    if not isinstance(wns, (int, float)) or not isinstance(tns, (int, float)):
        return "WNS and TNS must both be numbers"
    if is_sentinel(wns):
        return "the unconstrained sentinel is not a measurement, so a 'pass' on it is a false claim"
    if wns < 0:
        return f"WNS is negative ({wns})"
    if tns < 0:
        return f"TNS is negative ({tns})"
    return None


def hold_slack_ok(wns, tns) -> bool:
    """True when hold WNS/TNS are real, non-negative measurements.

    The one hold-slack rule, shared by the physical record lint's corner
    eligibility (physical_eligibility_problem) and hold-verdict audit
    (check_physical) and by the physical runner's recorded hold verdict
    (run_physical_utmi_top.gate_findings): both numbers numeric, WNS not the
    unconstrained sentinel, and both margins >= 0 (zero slack passes).
    """
    return (
        isinstance(wns, (int, float))
        and isinstance(tns, (int, float))
        and not is_sentinel(wns)
        and wns >= 0
        and tns >= 0
    )


# STA envelope keys, in record and diagnostic order.
STA_SLACK_FIELDS: tuple[str, ...] = (
    "worst_slack_ns",
    "total_negative_slack_ns",
    "worst_hold_slack_ns",
    "total_negative_hold_slack_ns",
)
STA_TIMING_FIELDS: tuple[str, ...] = (
    *STA_SLACK_FIELDS,
    "setup_violation_count",
    "hold_violation_count",
)


def sta_constraint_counts(completeness: dict) -> dict:
    """Flatten the STA constraint_completeness counts, with None for a missing count."""
    return {
        key: (completeness.get(key) or {}).get("count")
        for key in ("unconstrained_endpoints", "unclocked_registers")
    }


def extraction_counts(envelope: dict) -> dict:
    """Flatten the parasitic extraction counts, with None for a missing count."""
    parasitics = envelope.get("parasitics") or {}
    return {
        "net_count": envelope.get("net_count"),
        "pin_count": envelope.get("pin_count"),
        **{key: parasitics.get(key) for key in ("r_count", "c_count", "cc_count")},
    }


def sta_coverage_problem(coverage: dict, missing_domains: list[str]) -> str | None:
    """The first STA coverage gap for corner eligibility, using the caller's clock audit."""
    if coverage.get("timing_status") != "constrained":
        return f"timing_status is {coverage.get('timing_status')!r}, not 'constrained'"
    if missing_domains:
        return f"STA did not constrain clock domain(s) {missing_domains}"
    cc = coverage.get("constraint_completeness") or {}
    if cc.get("unclocked_registers") != 0 or cc.get("unconstrained_endpoints") != 0:
        return (
            f"{cc.get('unclocked_registers')} unclocked register(s) and "
            f"{cc.get('unconstrained_endpoints')} unconstrained endpoint(s) remain"
        )
    if cc.get("status") != "complete":
        return f"constraint_completeness is {cc.get('status')!r}"
    return None


RECORD_META_OPEN = "<!-- record-meta"
RECORD_META_CLOSE = "-->"
RECORD_SCHEMA = "usb2phy.flow.record/1"
RECORD_KIND_SYNTH_ONLY = "synthesis-only"
RECORD_KIND_ANALOG_LAYOUT = "analog-layout"
RECORD_KIND_PHYSICAL = "physical"
RECORD_KIND_POSTLAYOUT = "postlayout-verification"


class RecordMetaMarkerError(ValueError):
    """A record's `record-meta` header lacks its opening or closing marker."""


def format_record_meta(meta) -> str:
    """A record's `<!-- record-meta ... -->` header block, as `parse_record_meta` reads it.

    `meta` is indented JSON on its own lines between the two markers. There is
    no newline after the closing marker; the caller places its Markdown there.
    """
    return f"{RECORD_META_OPEN}\n{json.dumps(meta, indent=2)}\n{RECORD_META_CLOSE}"


def parse_record_meta(text: str):
    """The decoded JSON of a record's `<!-- record-meta ... -->` header.

    The block runs from the first opening marker to the first closing marker
    after it. Raises `RecordMetaMarkerError` when either marker is missing and
    `json.JSONDecodeError` when the block is not JSON; both are `ValueError`s.
    The JSON root is returned as decoded; its shape is not checked.
    """
    start = text.find(RECORD_META_OPEN)
    if start == -1:
        raise RecordMetaMarkerError(f"no `{RECORD_META_OPEN} ... {RECORD_META_CLOSE}` block")
    start += len(RECORD_META_OPEN)
    end = text.find(RECORD_META_CLOSE, start)
    if end == -1:
        raise RecordMetaMarkerError(f"unterminated `{RECORD_META_OPEN}` block")
    return json.loads(text[start:end])


def read_record_meta(path: Path):
    """`parse_record_meta` of the record file at `path`, read as UTF-8.

    File, decoding and parse errors all reach the caller unchanged.
    """
    return parse_record_meta(path.read_text(encoding="utf-8"))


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


def rows_of_rule(rows: Iterable | None, rule: str) -> list[dict]:
    """The rows (dicts with an `id`) whose `id` starts with `rule`, in the report's order."""
    return [
        row for row in (rows or [])
        if isinstance(row, dict) and str(row.get("id", "")).startswith(rule)
    ]


def warnings_only_mismatches(mismatches: Iterable[dict]) -> list[dict]:
    """The LVS mismatch rows whose severity is not `error`, as a UTMI physical record stores them.

    Each kept row becomes `category`, `severity` and `description`, in the
    envelope's order. A row without a severity is kept. The caller takes the
    rows from the envelope and decides how an absent or null list reads.
    """
    return [
        {
            "category": m.get("category"),
            "severity": m.get("severity"),
            "description": m.get("description"),
        }
        for m in mismatches
        if m.get("severity") != "error"
    ]


def supply_to_signal_pairings(lvs: dict) -> list[dict]:
    """`net_correspondence` rows pairing a layout supply net with a reference signal net.

    The stub's LVS reports carry `{"layout": "VGND", "reference": "TXREADY"}`
    under an overall `match` (issues #59/#66/#69, klayout-tools#2136): its
    gate-level-Verilog reference has no supply pins, so nothing rejects the
    pairing. One implementation for the driver (which records the list) and
    the lint (which re-derives it from the committed envelope).
    """
    supplies = set((lvs.get("power_connectivity") or {}).get("power_pins") or []) | {
        "VPWR",
        "VGND",
        "VPB",
        "VNB",
    }
    return [
        {"layout": r.get("layout"), "reference": r.get("reference"), "pin": r.get("pin")}
        for r in (lvs.get("net_correspondence") or [])
        if isinstance(r, dict) and r.get("layout") in supplies and r.get("reference") is not None
    ]


def analog_erc_connectivity_clean(erc_report: dict) -> bool:
    """Whether analog supply connectivity is clean. The overall `status` may be `clean_partial`."""
    return (
        erc_report.get("erc_status") == "clean"
        and erc_report.get("erc_finding_count") == 0
        and not erc_report.get("erc_findings")
    )


def supply_island_counts(erc_report: dict) -> dict:
    """Each declared net's `matched_islands`, by name, in the envelope's order.

    A repeated name keeps its last count; absent or null `nets` reads as empty;
    a row without `name` or `matched_islands` reads that value as None.
    """
    return {n.get("name"): n.get("matched_islands") for n in (erc_report.get("nets") or [])}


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
        "supply_islands": supply_island_counts(erc_report),
        "ties_checked": [c for c in checked if str(c).startswith(TIE_RULE)],
        "ties_skipped": rows_of_rule(cov.get("skipped"), TIE_RULE),
        "supply_short_checked": [c for c in checked if str(c).startswith(SUPPLY_SHORT_RULE)],
        "supply_short_inapplicable": rows_of_rule(cov.get("inapplicable"), SUPPLY_SHORT_RULE),
        "checked_by_assertion": cov.get("checked_by_assertion") or [],
        "substrate_bodies": prov.get("substrate_bodies") or [],
    }


def utmi_erc_fields(erc_report: dict, *, strict_ids: bool) -> dict:
    """The seven `stages.erc` supply-read fields a UTMI physical record takes from an ERC envelope.

    Keyed in record order. Unlike `analog_erc_fields`, a `skipped` row counts
    toward `ties_skipped` when "missing_tie" appears anywhere in its serialized
    form, and `connectivity_inapplicable` keeps every `inapplicable` row.

    With `strict_ids` (the writer) a `checked` id that is not a string raises,
    so none is minted into a record; without it (the lint) the id is read as
    text, so a frozen report yields fields to compare rather than an exception.
    """
    cov = erc_report.get("erc_coverage") or {}
    checked = cov.get("checked") or []
    as_id = (lambda x: x) if strict_ids else str
    return {
        "erc_status": erc_report.get("erc_status"),
        "erc_finding_count": erc_report.get("erc_finding_count"),
        "supply_islands": supply_island_counts(erc_report),
        "ties_checked": [x for x in checked if as_id(x).startswith(TIE_RULE)],
        "ties_skipped": [x for x in (cov.get("skipped") or []) if "missing_tie" in json.dumps(x)],
        "supply_short_checked": [x for x in checked if as_id(x).startswith(SUPPLY_SHORT_RULE)],
        "connectivity_inapplicable": cov.get("inapplicable") or [],
    }


class ClockCoverageError(ValueError):
    """A register cannot be attributed to a clock domain in the as-built netlist."""


_INSTANCE_RE = re.compile(
    r"^\s*(sky130_fd_sc_hd__\w+)\s+(\\[^\s(]+|[^\s(\\]+)\s*\((.*?)\);", re.M | re.S
)
_PIN_RE = re.compile(r"\.(\w+)\(([^()]*)\)")
_SDF_INSTANCE_RE = re.compile(r"\(INSTANCE\s+\\?([^\s)]+)")
_CLOCK_TREE_CELL_RE = re.compile(r"sky130_fd_sc_hd__(clk)?(buf|inv)_")
CLOCK_PERIODS_NS = {"clk_144": 6.944, "clk_utmi": 33.333}
CLOCK_PORTS = tuple(CLOCK_PERIODS_NS)


def parse_netlist_instances(text: str) -> list[tuple[str, str, dict]]:
    """`(instance, cell, {pin: net})` for every standard-cell instance."""
    out = []
    for match in _INSTANCE_RE.finditer(text):
        name = match.group(2)
        if name.startswith("\\"):
            name = name[1:]
        out.append((name, match.group(1), dict(_PIN_RE.findall(match.group(3)))))
    return out


def sdf_instances(text: str) -> set[str]:
    """The instance names an SDF carries a CELL for, in netlist spelling."""
    return {m.replace("\\/", "/") for m in _SDF_INSTANCE_RE.findall(text)}


def clock_domain_coverage(netlist_text: str, sdf_text: str) -> dict:
    """Per-clock-domain register coverage of the SDF over the as-built netlist.

    Walks every flop's CLK net back through the clock tree's buffers and
    inverters to a top-level clock port and counts how many registers of each
    domain the SDF names; also lists every netlist instance the SDF does not
    name, with its cell, so the coverage figure is a measurement rather than a
    claim: a cell with no timing arc (the constant-bind `conb_1`) has no CELL
    by construction and is listed, not hidden. Raises `ClockCoverageError` for a flop
    whose clock net has no single clock-tree driver, rather than guessing.
    """
    instances = parse_netlist_instances(netlist_text)
    drivers: dict[str, list[str]] = {}
    by_name: dict[str, tuple[str, dict]] = {}
    for name, cell, pins in instances:
        by_name[name] = (cell, pins)
        for pin in ("X", "Y"):
            if pin in pins:
                drivers.setdefault(pins[pin], []).append(name)
    annotated = sdf_instances(sdf_text)
    domains = {port: {"registers": 0, "annotated_registers": 0} for port in CLOCK_PORTS}
    flops = 0
    for name, _cell, pins in instances:
        if "CLK" not in pins:
            continue
        flops += 1
        net = pins["CLK"]
        hops = 0
        while net not in CLOCK_PORTS:
            chain = drivers.get(net) or []
            if len(chain) != 1 or hops > 64:
                raise ClockCoverageError(
                    f"clock net {net!r} of flop {name!r} has {len(chain)} clock-tree "
                    "driver(s); cannot attribute the register to a clock domain"
                )
            driver_cell, driver_pins = by_name[chain[0]]
            if not _CLOCK_TREE_CELL_RE.search(driver_cell):
                raise ClockCoverageError(
                    f"clock net {net!r} is driven by {driver_cell} {chain[0]!r}, "
                    "not a clock-tree buffer"
                )
            net = driver_pins["A"]
            hops += 1
        domains[net]["registers"] += 1
        domains[net]["annotated_registers"] += name in annotated
    unannotated = sorted((name, cell) for name, cell, _pins in instances if name not in annotated)
    return {
        "clock_domains": domains,
        "registers": flops,
        "instances": len(instances),
        "annotated_instances": len(instances) - len(unannotated),
        "unannotated_instances": [{"instance": n, "cell": c} for n, c in unannotated],
        "sdf_cells": len(annotated),
        "note": (
            "Counted from the as-built netlist and the SDF text: every flop's CLK net "
            "walked back through clock-tree buffers/inverters to its port, and every "
            "instance checked for a CELL block in the SDF. A register is 'annotated' "
            "when the SDF names it; `conb_1` constant-bind cells carry no timing arc "
            "and therefore no CELL."
        ),
    }


def sdf_is_annotated(report: dict) -> bool:
    """Whether a functional-verification envelope reports SDF annotation.

    Only a literal JSON `true` counts.
    """
    return ((report.get("environment") or {}).get("sdf") or {}).get("annotated") is True


def sdf_dropped_counts(report: dict) -> dict:
    """Each SDF class a functional-verification envelope dropped, and its count.

    Keyed by class name in sorted order. A null class block, or one without a
    count, reads as zero; a count that is not a number raises `ValueError`.
    """
    dropped = ((report.get("environment") or {}).get("sdf") or {}).get("dropped") or {}
    return {name: int((block or {}).get("count") or 0) for name, block in sorted(dropped.items())}


def fv_netlist_source(sources: Iterable[object] | None, netlist_path: str) -> dict | None:
    """Return the first source row whose staged basename matches, even if it lacks a digest."""
    netlist_name = Path(netlist_path).name
    for row in sources or []:
        if not isinstance(row, dict):
            continue
        path = row.get("path")
        if isinstance(path, str) and Path(path).name == netlist_name:
            return row
    return None


def fv_all_passed(report: dict) -> bool:
    """Whether every test in a nonempty functional-verification run passed."""
    return (
        report.get("status") == "pass"
        and report.get("failed_count") == 0
        and report.get("skipped_count") == 0
        and bool(report.get("passed_count"))
        and report["passed_count"] == report.get("test_count")
    )


def fv_counts(report: dict, *, strict_tests: bool = False) -> dict:
    """Project the reported counts and keep non-passing tests in report order.

    Synthesis uses strict_tests to surface null test lists, malformed rows
    and missing names on non-passing tests. Post-layout callers treat null
    as empty, skip non-object rows and keep missing names as None.
    """
    tests = report.get("tests", [])
    if not strict_tests:
        tests = [t for t in (tests or []) if isinstance(t, dict)]
    return {
        "status": report.get("status"),
        "test_count": report.get("test_count"),
        "passed_count": report.get("passed_count"),
        "failed_count": report.get("failed_count"),
        "skipped_count": report.get("skipped_count"),
        "failing_tests": [
            {
                "name": t["name"] if strict_tests else t.get("name"),
                "error_type": t.get("error_type"),
                "error_message": t.get("error_message"),
            }
            for t in tests
            if t.get("status") != "passed"
        ],
    }
