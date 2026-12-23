#!/usr/bin/env python3
"""Drive stages 2-6 (PAR, STA, extract, LVS, DRC) for the real UTMI top, per corner.

Sibling of `flow/run_synth_utmi_top.py` (stage 1) and `run_flow.py` (the
`smoke-utmi_stub` driver, left untouched). This script substitutes the corner
into committed requests, chains one stage's resolved output path into the next
stage's input, keeps every resolved request and raw `klt` envelope, applies
gates, and -- unless `--no-record` is passed -- mints one append-only
`record_kind: "physical"` record per corner under `flow/utmi-top/records/`
(issue #117). A record is written whatever the gates said: a failed corner is
evidence too, and the lint holds the record to its own envelopes rather than
to a pass. What this script never writes is a signoff citation or a
timing-closure statement; `timing.coverage.item_5_eligible` is computed from
the measurements and is `false` whenever any of them is missing or negative.

Input netlist: `design/netlist/usb_utmi_top.v` (committed by issue #104); this
driver never re-runs synthesis. The netlist is staged byte for byte into each
corner's work directory because `openroad` on this fleet is a container
wrapper that bind-mounts only `$PWD` (see `stage_netlist`). The digest verified
at staging is the one every summary and record names: a source regenerated
while the stages run is refused before anything is published (exit 2).

Requests: the seven request templates (place-and-route, the four STA sessions,
extraction, LVS) are read once per corner, before any stage. The static gate
checks those documents (it has no rule for the extraction one) and the stages
are handed the same ones, with the staged netlist, the routed DEF and GDS and
the LVS netlists chained in as they appear, so a template edited while a stage
runs cannot reach a later stage unchecked (issue #914).
A record quotes its gating STA constraints from the request archived with it,
so the same edit cannot reach the record either (issue #932).

Timing. Four `klt sta` sessions run per corner, all against this corner's own
routed DEF:

  sta          request-sta-usb_utmi_top.json           BOTH clocks declared
               (the gate)                              (clk_144 @ 6.944 ns,
                                                       clk_utmi @ 33.333 ns) in
                                                       asynchronous clock groups
  sta_clk_144  request-sta-clk_144-usb_utmi_top.json   the 144 MHz domain alone
  sta_clk_utmi request-sta-clk_utmi-usb_utmi_top.json  the 30 MHz domain alone
  sta_cdc      request-sta-cdc-usb_utmi_top.json       both clocks, no groups:
               (the CDC probe)                         the crossing timed as if
                                                       the clocks were synchronous

Only `sta` gates. The two per-domain runs are readouts; the CDC probe is a
pessimistic measurement of the crossing under an assumption decision record
0001 (Decision 3) says is false, recorded so the crossing is never described
as "not looked at". An OpenSTA sentinel (`wns >= 1e+30`, "unconstrained") is
NOT closure, a negative WNS or TNS fails the corner, and so does a negative
hold WNS/TNS.

`klt place-and-route` is given the same two clocks and asynchronous groups as
the gate (issue #557), so each domain gets a synthesized clock tree. Its
envelope's `clock_roots` is read back: a declared domain it lists no root for,
or a root that clocks no register, is a gate finding of the corner.

DRC runs through the klt release `flow/drc-deck-coverage.json` pins
(`--drc-klt-from` overrides), because `flow/check_records.py` refuses a record
whose deck hash is not the one that file enumerates gaps for.

Usage:

    PDK=sky130A python3 flow/run_physical_utmi_top.py --corners tt_025C_1v80 --no-record
    PDK=sky130A python3 flow/run_physical_utmi_top.py             # all six corners, records
    PDK=sky130A python3 flow/run_physical_utmi_top.py --records-from-build   # re-mint from flow/build
    python3 flow/run_physical_utmi_top.py --dry-run               # the plan, nothing executed

Exit codes: 0 every stage ran and every gate passed, 1 a gate failed (records
are still written), 2 a stage or the environment failed outright (no record is
written; the per-corner `summary.json` files keep what did run).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Callable, NamedTuple

FLOW_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(FLOW_DIR))
import run_flow  # noqa: E402  (path set above on purpose)
from run_flow import latest_record_of_kind, read_record_meta  # noqa: E402  (path set above on purpose)
from check_records import (  # noqa: E402  (path set above on purpose)
    RECORD_KIND_PHYSICAL,
    RECORD_KIND_SYNTH_ONLY,
    is_sentinel,
    supply_to_signal_pairings,
)

REPO_ROOT = run_flow.REPO_ROOT
EXPERIMENT = "utmi-top"
TOP = "usb_utmi_top"
NETLIST = REPO_ROOT / "design" / "netlist" / "usb_utmi_top.v"
BUILD_ROOT = run_flow.BUILD_DIR / "utmi-top-physical"
RECORDS_DIR = FLOW_DIR / EXPERIMENT / "records"
ARTIFACTS_DIR = FLOW_DIR / EXPERIMENT / "artifacts"
LAYOUT_DIR = REPO_ROOT / "layout"
SUMMARY_SCHEMA = "usb2phy.flow.physical-run-summary/1"

STUB_PAR = FLOW_DIR / "request-par-utmi_stub.json"
STUB_LVS = FLOW_DIR / "request-lvs-utmi_stub.json"

REQUESTS = {
    "place_and_route": FLOW_DIR / f"request-par-{TOP}.json",
    "sta": FLOW_DIR / f"request-sta-{TOP}.json",
    "sta_clk_144": FLOW_DIR / f"request-sta-clk_144-{TOP}.json",
    "sta_clk_utmi": FLOW_DIR / f"request-sta-clk_utmi-{TOP}.json",
    "sta_cdc": FLOW_DIR / f"request-sta-cdc-{TOP}.json",
    "extract": FLOW_DIR / f"request-extract-{TOP}.json",
    "lvs": FLOW_DIR / f"request-lvs-{TOP}.json",
    "drc": FLOW_DIR / f"request-drc-{TOP}.json",
}
STA_STAGES = ("sta", "sta_clk_144", "sta_clk_utmi", "sta_cdc")
STAGE_ORDER = ["place_and_route", *STA_STAGES, "extract", "lvs", "drc"]
# What a request names for a chained path until the stage producing it has run.
PLAN_DEF = "<PAR def_path under .klt/place-and-route>"
PLAN_GDS = "<PAR gds_path>"
PLAN_VERILOG = "<PAR verilog_path>"
# Work-directory / artifact file names, per stage.
REPORT_NAMES = {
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
REQUEST_NAMES = {
    "place_and_route": "request-par.json",
    "sta": "request-sta.json",
    "sta_clk_144": "request-sta-clk_144.json",
    "sta_clk_utmi": "request-sta-clk_utmi.json",
    "sta_cdc": "request-sta-cdc.json",
    "extract": "invocation-extract.json",
    "lvs": "request-lvs.json",
    "drc": "invocation-drc.json",
}

CLOCK_PORT = "clk_144"
CLOCK_PERIOD_NS = 6.944
UTMI_CLOCK_PORT = "clk_utmi"
UTMI_CLOCK_PERIOD_NS = 33.333
CLOCK_DOMAINS = [
    {"port": CLOCK_PORT, "period_ns": CLOCK_PERIOD_NS},
    {"port": UTMI_CLOCK_PORT, "period_ns": UTMI_CLOCK_PERIOD_NS},
]
CLOCK_GROUPS = [[CLOCK_PORT], [UTMI_CLOCK_PORT]]

NOMINAL_CORNER = "tt_025C_1v80"
ERC_SPEC = LAYOUT_DIR / f"erc-supply-spec-{TOP}.json"
ERC_REPORT = LAYOUT_DIR / f"erc-supply-report-{TOP}.json"
ERC_ARGV = ["erc", f"layout/{TOP}.gds", run_flow.rel_to_repo(ERC_SPEC),
            "--top", TOP, "--deck", "sky130", "--pdk", "sky130"]
LAYOUT_COPIES = {
    "gds": (f"{TOP}.gds", "routed GDS (DEF merged with the standard-cell GDS views)"),
    "def": (f"{TOP}.def", "routed DEF"),
    "verilog": (f"{TOP}.asbuilt.v", "as-built gate-level netlist (the LVS reference)"),
    "extracted": (f"{TOP}.extracted.spice", "layout-derived netlist (the LVS layout side)"),
}

TIMING_COVERAGE_NOTE = (
    "Both clock domains are declared to klt sta and placed in asynchronous clock "
    "groups, so every register is clocked and the clk_144 <-> clk_utmi crossing is "
    "excluded from timing as decision record 0001 (Decision 3) defines it -- a "
    "synchronizer crossing, not a timed path. The per-domain readouts "
    "(sta_clk_144, sta_clk_utmi) time each domain alone; the CDC probe (sta_cdc) "
    "times the crossing as if the clocks were synchronous, which is pessimistic "
    "and is recorded, never gated. No I/O delays are applied: the ratified spec "
    "levies no I/O timing budget, so input-first-stage and output-port endpoints "
    "stay unconstrained and constraint_completeness is 'incomplete'. klt "
    "place-and-route is given the same two clocks and groups "
    "(request-par-usb_utmi_top.json), so each domain has a synthesized clock tree; "
    "its PAR envelope's clock_roots lists the roots it built and the registers each "
    "clocks, and a declared domain missing from that list is a gate finding. "
    "Nothing here is a closure claim for either domain."
)

NO_CLAIMS = {
    "timing_closure": False,
    "signoff": False,
    "note": (
        "Evidence only. Read the record's per-stage verdicts and "
        "timing.coverage; this summary claims nothing on their behalf."
    ),
}


# ---------------------------------------------------------------------------
# Request resolution (pure; unit tested)
# ---------------------------------------------------------------------------
def resolve_par(corner: str, netlist: str) -> dict:
    """PAR request from the real-top template (shared resolver: `run_flow.resolve_par`)."""
    return run_flow.resolve_par(REQUESTS["place_and_route"], corner, netlist)


def resolve_sta(corner: str, def_path: str, stage: str = "sta") -> dict:
    """STA request from one of the real-top STA templates (shared `run_flow.resolve_sta`)."""
    return run_flow.resolve_sta(REQUESTS[stage], corner, def_path)


def resolve_extract(gds_path: str, output: str) -> dict:
    """Extraction request from the real-top template (shared `run_flow.resolve_extract`)."""
    return run_flow.resolve_extract(REQUESTS["extract"], gds_path, output)


def resolve_lvs(layout_netlist: str, reference_netlist: str) -> dict:
    """LVS request from the real-top template (shared resolver: `run_flow.resolve_lvs`)."""
    return run_flow.resolve_lvs(REQUESTS["lvs"], layout_netlist, reference_netlist)


def extract_output(work: Path) -> Path:
    """Where `klt extract` writes this corner's layout netlist (the request's `output`)."""
    return work / ".klt" / "extract" / f"{TOP}.gate.spice"


def resolve_requests(corner: str, work: Path) -> dict[str, dict]:
    """This corner's seven request documents, each template read exactly once.

    The static gate checks these documents, and the preview prints and the
    runner saves the same ones, so a template edited after the gate cannot
    reach a stage (issue #914). The chained paths are the preview's here: the
    planned staged netlist and extract output, and placeholders for what
    place-and-route has yet to write. `run_corner` chains the real paths in
    (`run_flow.chain_*`) as the stages producing them return.
    """
    return {
        "place_and_route": resolve_par(corner, str(work / NETLIST.name)),
        **{stage: resolve_sta(corner, PLAN_DEF, stage) for stage in STA_STAGES},
        "extract": resolve_extract(PLAN_GDS, str(extract_output(work))),
        "lvs": resolve_lvs(str(extract_output(work)), PLAN_VERILOG),
    }


def drc_argv(gds_path: str) -> list[str]:
    """`klt drc` argv from the real-top template (shared builder: `run_flow.drc_argv`)."""
    return run_flow.drc_argv(run_flow.load_json(REQUESTS["drc"]), gds_path)


def pinned_drc_release(coverage: dict | None = None) -> str:
    """The klt release `flow/drc-deck-coverage.json` enumerates the deck's gaps for."""
    coverage = coverage if coverage is not None else run_flow.load_json(FLOW_DIR / "drc-deck-coverage.json")
    return f"klayout-tools=={coverage['klt_release']['package_version']}"


def klt_from_of(klt_cmd: list[str] | None) -> str | None:
    """The `--from` requirement of a `uvx --from REQ klt` command prefix, if it names one.

    Both uvx spellings are read (`--from REQ` and `--from=REQ`). A blank
    requirement counts as none.
    """
    for i, tok in enumerate(klt_cmd or []):
        if tok == "--from" and i + 1 < len(klt_cmd):
            req = klt_cmd[i + 1]
        elif tok.startswith("--from="):
            req = tok[len("--from="):]
        else:
            continue
        return req.strip() or None
    return None


class SavedStaRequest(NamedTuple):
    contents: bytes
    document: dict


def read_saved_sta_request(work: Path) -> SavedStaRequest | None:
    """Keep the bytes for the archive and their decoded object for the record."""
    path = work / REQUEST_NAMES["sta"]
    try:
        contents = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise run_flow.StageError(f"cannot read {path}: {exc}; re-run the corner") from exc
    try:
        document = json.loads(contents.decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise run_flow.StageError(f"invalid JSON in {path}: {exc}; re-run the corner") from exc
    if not isinstance(document, dict):
        raise run_flow.StageError(f"{path} must contain a JSON object; re-run the corner")
    return SavedStaRequest(contents, document)


class DrcInvocation(NamedTuple):
    contents: bytes
    runner: str


def read_drc_invocation(work: Path) -> DrcInvocation:
    """Read the exact bytes to archive and the runner they identify.

    Never recomputed from the coverage default: a `--drc-klt-from` override
    must reach the record. A missing or runner-less invocation means the
    corner has to be re-run.
    """
    path = work / REQUEST_NAMES["drc"]
    if not path.is_file():
        raise run_flow.StageError(f"{path.name} is missing from {work}; re-run the corner")
    try:
        contents = path.read_bytes()
    except OSError as exc:
        raise run_flow.StageError(f"cannot read {path}: {exc}; re-run the corner") from exc
    try:
        runner = json.loads(contents.decode("utf-8")).get("klt_from")
    except (ValueError, AttributeError):
        runner = None
    if not isinstance(runner, str) or not runner.strip():
        raise run_flow.StageError(f"{path.name} in {work} names no DRC runner; re-run the corner")
    return DrcInvocation(contents, runner)


def pinned_deck_hash(coverage: dict | None = None) -> str:
    coverage = coverage if coverage is not None else run_flow.load_json(FLOW_DIR / "drc-deck-coverage.json")
    return coverage["content_hash"]


def static_gate_problems(corner: str, requests: dict[str, dict] | None = None) -> list[str]:
    """Check this corner's requests still honour the issue's invariants.

    `requests` is the `resolve_requests` set the caller goes on to preview or
    run. Without one, a set is resolved from the templates only to be checked.
    """
    if requests is None:
        requests = resolve_requests(corner, BUILD_ROOT / corner)
    problems: list[str] = []
    par = requests["place_and_route"]
    stub_par = run_flow.load_json(STUB_PAR)
    if par.get("hdl_toplevel") != TOP:
        problems.append(f"PAR hdl_toplevel is {par.get('hdl_toplevel')!r}, expected {TOP!r}")
    if par.get("power") != stub_par.get("power"):
        problems.append("PAR `power` (PDN) block differs from request-par-utmi_stub.json")
    for key in ("floorplan", "io"):
        if par.get(key) != stub_par.get(key):
            problems.append(f"PAR `{key}` block differs from request-par-utmi_stub.json")
    if par.get("constraints") != {"clocks": CLOCK_DOMAINS, "clock_groups": CLOCK_GROUPS}:
        problems.append(
            "PAR constraints do not declare both committed clock domains in asynchronous "
            "groups, and nothing else (a domain place-and-route is not told about gets no "
            "clock tree)"
        )
    sta_cons = requests["sta"].get("constraints") or {}
    if sta_cons.get("clocks") != CLOCK_DOMAINS:
        problems.append("STA constraints do not declare both committed clock domains")
    if sta_cons.get("clock_groups") != CLOCK_GROUPS:
        problems.append("STA constraints do not place the two clocks in asynchronous groups")
    cdc_cons = requests["sta_cdc"].get("constraints") or {}
    if cdc_cons != {"clocks": CLOCK_DOMAINS}:
        problems.append("the CDC probe must declare both clocks and no clock groups")
    for stage, port, period in (
        ("sta_clk_144", CLOCK_PORT, CLOCK_PERIOD_NS),
        ("sta_clk_utmi", UTMI_CLOCK_PORT, UTMI_CLOCK_PERIOD_NS),
    ):
        if requests[stage].get("constraints") != {
            "clock_port": port, "clock_period_ns": period
        }:
            problems.append(f"{stage} constraints are not {port} @ {period} ns")
    lvs = requests["lvs"]
    if (lvs.get("options") or {}).get("power_connectivity") != (
        run_flow.load_json(STUB_LVS).get("options") or {}
    ).get("power_connectivity"):
        problems.append("LVS power_connectivity gate differs from request-lvs-utmi_stub.json")
    if lvs["layout"]["top"] != TOP or lvs["reference"]["top"] != TOP:
        problems.append("LVS tops are not the real top")
    return problems


def sta_steps(requests: dict[str, dict]) -> list[dict]:
    """The STA sessions in run order, as plan steps: `klt sta` on each session's own request file.

    Every session times the routed DEF its request names: a placeholder under
    the preview, the PAR envelope's path once the runner has chained it in.
    """
    return [
        {"stage": stage, "cmd": ["sta", REQUEST_NAMES[stage]], "request": requests[stage]}
        for stage in STA_STAGES
    ]


def plan(corner: str, work: Path, requests: dict[str, dict] | None = None) -> list[dict]:
    """The stage plan with placeholder chained paths (what --dry-run prints).

    Built from `requests` when the caller has already resolved (and checked)
    this corner's set, so the plan shows the documents the gate read.
    """
    if requests is None:
        requests = resolve_requests(corner, work)
    return [
        {"stage": "place_and_route", "cmd": ["place-and-route", REQUEST_NAMES["place_and_route"]],
         "request": requests["place_and_route"]},
        *sta_steps(requests),
        {"stage": "extract", "cmd": ["extract", REQUEST_NAMES["extract"]], "request": requests["extract"]},
        {"stage": "lvs", "cmd": ["lvs", REQUEST_NAMES["lvs"]], "request": requests["lvs"]},
        {"stage": "drc", "cmd": drc_argv(PLAN_GDS), "request": None},
    ]


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------
Runner = Callable[[list, Path, dict], dict]


def _save(work: Path, name: str, data) -> str:
    path = work / name
    run_flow.write_json(path, data)
    return name


def stage_netlist(work: Path) -> tuple[Path, str]:
    """Copy the committed netlist into the per-corner work directory, byte for byte.

    `openroad` on this fleet is a container wrapper that bind-mounts only
    `$PWD`, `$PDK_ROOT` and `$TMPDIR`, and `klt place-and-route` runs it with
    the request's own directory as `$PWD` -- so a netlist outside that
    directory (`design/netlist/`) is unreadable from inside the container even
    though this process can read it. The staged copy is what the PAR request
    names; its sha256 is checked against the committed file so the record can
    cite `design/netlist/usb_utmi_top.v` as the one true input. Returns the
    staged copy and that verified digest -- the only digest the run's evidence
    may name, because the committed file can be regenerated while the stages
    run.
    """
    staged = work / NETLIST.name
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy2(NETLIST, staged)
    committed_hash = run_flow.sha256_file(NETLIST)
    staged_hash = run_flow.sha256_file(staged)
    if staged_hash != committed_hash:
        raise run_flow.StageError(f"staged netlist {staged} differs from {run_flow.rel_to_repo(NETLIST)}")
    return staged, staged_hash


def hold_verdict(wns, tns) -> str:
    if not isinstance(wns, (int, float)) or not isinstance(tns, (int, float)) or is_sentinel(wns):
        return "fail"
    return "pass" if wns >= 0 and tns >= 0 else "fail"


def timing_coverage(sta: dict) -> dict:
    """What the gating STA session did and did not constrain, read from its own envelope."""
    targets = sta.get("clock_targets") or {}
    cc = sta.get("constraint_completeness") or {}
    clocks = [
        {"port": c.get("port"), "period_ns": c.get("period_ns")}
        for c in (targets.get("clocks") or [])
        if isinstance(c, dict)
    ]
    return {
        "clock_domains": CLOCK_DOMAINS,
        "clocks_applied": clocks,
        "clock_groups": targets.get("clock_groups") or [],
        "timing_status": sta.get("timing_status"),
        "constraint_completeness": {
            "status": cc.get("status"),
            "unconstrained_endpoints": (cc.get("unconstrained_endpoints") or {}).get("count"),
            "unclocked_registers": (cc.get("unclocked_registers") or {}).get("count"),
            "unconstrained_endpoint_sample": (cc.get("unconstrained_endpoints") or {}).get("sample") or [],
            "unclocked_register_sample": (cc.get("unclocked_registers") or {}).get("sample") or [],
        },
        "worst_setup_path": sta.get("worst_setup_path"),
        "worst_hold_path": sta.get("worst_hold_path"),
        "worst_paths_by_group": sta.get("worst_paths_by_group"),
        "cdc": {
            "mode": "asynchronous",
            "timed": False,
            "note": (
                "clk_144 and clk_utmi are in separate clock_groups, so OpenSTA does not "
                "time the crossing between them. That is the ratified clocking model "
                "(decision record 0001, Decision 3: a genuine asynchronous CDC with "
                "2-flop synchronizers and a Gray-coded FIFO), not a check that the "
                "synchronizers exist -- no CDC-structure lint ran. The sta_cdc probe "
                "below times the same paths as if the clocks were synchronous."
            ),
        },
        "note": TIMING_COVERAGE_NOTE,
    }


def corner_eligible(timing: dict) -> bool:
    """Whether THIS corner's evidence could contribute to a T1 item 5 citation.

    Strict on purpose: a constrained measurement on both declared domains, no
    unclocked register, no unconstrained endpoint, and non-negative setup and
    hold WNS/TNS. Any sentinel, gap or negative margin leaves it false. Reads
    only `timing.coverage`, which `timing_coverage` fills from the gating STA
    envelope, and the two verdicts.
    """
    cov = timing.get("coverage") or {}
    cc = cov.get("constraint_completeness") or {}
    applied = {c.get("port") for c in (cov.get("clocks_applied") or [])}
    return bool(
        timing.get("verdict") == "pass"
        and timing.get("hold_verdict") == "pass"
        and cov.get("timing_status") == "constrained"
        and applied == {d["port"] for d in CLOCK_DOMAINS}
        and cc.get("status") == "complete"
        and cc.get("unclocked_registers") == 0
        and cc.get("unconstrained_endpoints") == 0
        and not is_sentinel(timing.get("worst_slack_ns"))
        and not is_sentinel(timing.get("worst_hold_slack_ns"))
    )


def clock_root_findings(corner: str, par: dict) -> list[str]:
    """Place-and-route built one clock tree per declared domain, read from its own envelope.

    The request declaring both clocks is not evidence that both were built:
    `klt place-and-route` has reached CTS having dropped a second declared
    clock (klayout-tools#7945). So `clock_roots` must name exactly the
    declared domains, each at its declared period and each clocking at least
    one register. Order is not compared.
    """
    roots = par.get("clock_roots")
    declared = [[d["port"], d["period_ns"]] for d in CLOCK_DOMAINS]
    built = None
    if isinstance(roots, list) and all(
        isinstance(r, dict)
        and type(r.get("clocked_registers")) is int
        and r["clocked_registers"] > 0
        for r in roots
    ):
        built = [[r.get("port"), r.get("period_ns")] for r in roots]
    # Compared as multisets, keyed by JSON text so a null or malformed period
    # is a mismatch and never an ordering error.
    if built is not None and sorted(map(json.dumps, built)) == sorted(map(json.dumps, declared)):
        return []
    return [
        f"{corner}: place-and-route clock roots {json.dumps(roots)} are not one root per "
        f"declared domain ({', '.join(f'{port} @ {period} ns' for port, period in declared)}), "
        "each clocking at least one register -- a domain without a root has no clock tree"
    ]


def gate_findings(corner: str, results: dict) -> tuple[list[str], dict]:
    """Apply gates to whatever envelopes exist. Returns (findings, timing)."""
    findings: list[str] = []
    timing: dict = {"verdict": "not_run"}
    par = results.get("place_and_route")
    if par is not None:
        findings += clock_root_findings(corner, par)
    sta = results.get("sta")
    if sta is not None:
        verdict, note = run_flow.evaluate_timing(
            sta.get("worst_slack_ns"), sta.get("total_negative_slack_ns"), None
        )
        hold = hold_verdict(sta.get("worst_hold_slack_ns"), sta.get("total_negative_hold_slack_ns"))
        timing = {
            "verdict": verdict,
            "hold_verdict": hold,
            "note": note,
            "worst_slack_ns": sta.get("worst_slack_ns"),
            "total_negative_slack_ns": sta.get("total_negative_slack_ns"),
            "worst_hold_slack_ns": sta.get("worst_hold_slack_ns"),
            "total_negative_hold_slack_ns": sta.get("total_negative_hold_slack_ns"),
            "coverage": timing_coverage(sta),
        }
        if verdict != "pass":
            findings.append(f"{corner}: timing verdict {verdict!r} is not a constrained pass")
        if hold != "pass":
            findings.append(f"{corner}: hold verdict {hold!r} (WNS {sta.get('worst_hold_slack_ns')}, "
                            f"TNS {sta.get('total_negative_hold_slack_ns')})")
    lvs = results.get("lvs")
    if lvs is not None:
        if lvs.get("status") != "match" or lvs.get("error_count"):
            findings.append(
                f"{corner}: LVS is {lvs.get('status')!r} with {lvs.get('error_count')} error(s)"
            )
        power = run_flow.power_connectivity_meta(lvs)
        if power["status"] != "match":
            findings.append(f"{corner}: LVS power connectivity is {power['status']!r}, not 'match'")
        if power.get("unchecked_expected_pins"):
            findings.append(
                f"{corner}: LVS power connectivity left pin(s) "
                f"{', '.join(power['unchecked_expected_pins'])} unchecked"
            )
    drc = results.get("drc")
    if drc is not None and drc.get("status") != "clean":
        findings.append(
            f"{corner}: DRC is {drc.get('status')!r} with {drc.get('violation_count')} violation(s)"
        )
    erc = results.get("erc")
    if erc is not None:
        findings += erc_findings(corner, erc)
    return findings, timing


def erc_findings(corner: str, erc: dict) -> list[str]:
    """The T1 item 11 supply read: one island per supply, no short, ties checked."""
    findings: list[str] = []
    if erc.get("erc_status") != "clean" or erc.get("erc_finding_count"):
        findings.append(
            f"{corner}: ERC connectivity is {erc.get('erc_status')!r} with "
            f"{erc.get('erc_finding_count')} finding(s)"
        )
    islands = {n.get("name"): n.get("matched_islands") for n in (erc.get("nets") or [])}
    if not islands or any(v != 1 for v in islands.values()):
        findings.append(f"{corner}: ERC supplies are not one island each: {islands}")
    cov = erc.get("erc_coverage") or {}
    checked = cov.get("checked") or []
    if not any(x.startswith("erc.supply_short") for x in checked):
        findings.append(f"{corner}: ERC did not check erc.supply_short ({cov.get('inapplicable')})")
    if not any(x.startswith("erc.missing_tie") for x in checked):
        findings.append(f"{corner}: ERC checked no tie ({cov.get('skipped')})")
    if cov.get("skipped"):
        findings.append(f"{corner}: ERC skipped tie work {cov.get('skipped')}")
    return findings


def erc_meta(erc: dict) -> dict:
    cov = erc.get("erc_coverage") or {}
    checked = cov.get("checked") or []
    gates = erc.get("gates") or []
    violating = [g for g in gates if g.get("antenna_verdict") == "violate"]
    tally: dict[str, int] = {}
    for g in gates:
        tally[g.get("antenna_verdict")] = tally.get(g.get("antenna_verdict"), 0) + 1
    return {
        "status": erc.get("status"),
        "erc_status": erc.get("erc_status"),
        "erc_finding_count": erc.get("erc_finding_count"),
        "erc_findings": erc.get("erc_findings") or [],
        "supply_islands": {n.get("name"): n.get("matched_islands") for n in (erc.get("nets") or [])},
        "ties_checked": [x for x in checked if x.startswith("erc.missing_tie")],
        "ties_skipped": [x for x in (cov.get("skipped") or []) if "missing_tie" in json.dumps(x)],
        "supply_short_checked": [x for x in checked if x.startswith("erc.supply_short")],
        "connectivity_inapplicable": cov.get("inapplicable") or [],
        "antenna": {
            "status": erc.get("status"),
            "verdicts": tally,
            "violating_gates": [
                {"gate_id": g.get("gate_id"), "net": g.get("net"), "gate_area_um2": g.get("gate_area_um2"),
                 "levels": g.get("levels")}
                for g in violating
            ],
            "note": (
                "The envelope's overall `status` is the antenna scope's verdict, a different "
                "item's subject from the supply read. It is quoted verbatim here and is not "
                "graded by this record. `pass_partial` is the sky130 antenna table's missing "
                "poly/met3/met4/met5 limits (antenna:[\"levels\"], missing_antenna_limit)."
            ),
        },
        "spec": run_flow.rel_to_repo(ERC_SPEC),
        "report": run_flow.rel_to_repo(ERC_REPORT),
        "input_content_hash": (erc.get("provenance") or {}).get("input", {}).get("content_hash"),
        "spec_content_hash": (erc.get("provenance") or {}).get("spec", {}).get("content_hash"),
    }


def run_corner(
    corner: str,
    work: Path,
    env: dict,
    runner: Runner = run_flow.run_klt,
    klt_cmd: list[str] | None = None,
    coverage: dict | None = None,
) -> dict:
    """Run stages 2-6 for one corner; always writes summary.json, even on failure."""
    coverage = coverage if coverage is not None else run_flow.load_json(FLOW_DIR / "drc-deck-coverage.json")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    results: dict[str, dict] = {}
    files: dict[str, dict] = {}
    stage_status = {s: "not_run" for s in STAGE_ORDER}
    error: str | None = None
    failed_stage: str | None = None
    current = None
    paths: dict[str, str] = {}
    input_digest: str | None = None

    def need(envelope: dict, key: str, stage: str) -> str:
        return run_flow.envelope_path(envelope.get(key), f"{stage}.{key}")

    def record(stage, envelope, request_name=None):
        results[stage] = envelope
        files[stage] = {"envelope": _save(work, REPORT_NAMES[stage], envelope)}
        if request_name:
            files[stage]["request"] = request_name
        stage_status[stage] = "ran"

    try:
        requests = resolve_requests(corner, work)
        problems = static_gate_problems(corner, requests)
        if problems:
            raise run_flow.StageError("template invariants violated: " + "; ".join(problems))
        if not NETLIST.is_file():
            raise run_flow.StageError(f"input netlist missing: {run_flow.rel_to_repo(NETLIST)}")

        current = "place_and_route"
        request_name = REQUEST_NAMES[current]
        staged_netlist, input_digest = stage_netlist(work)
        _save(work, request_name, run_flow.chain_par(requests[current], str(staged_netlist)))
        par = runner(["place-and-route", request_name], work, env)
        record(current, par, request_name)
        paths = {
            "def": need(par, "def_path", current),
            "gds": need(par, "gds_path", current),
            "verilog": need(par, "verilog_path", current),
        }

        for step in sta_steps(requests):
            current = step["stage"]
            request_name = REQUEST_NAMES[current]
            _save(work, request_name, run_flow.chain_sta(step["request"], paths["def"]))
            record(current, runner(step["cmd"], work, env), request_name)

        current = "extract"
        out = extract_output(work).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        request_name = REQUEST_NAMES[current]
        _save(work, request_name, run_flow.chain_extract(requests[current], paths["gds"], str(out)))
        record(current, runner(["extract", request_name], work, env), request_name)
        if not out.is_file():
            # Fall back to the envelope's own path; a missing field raises here
            # rather than handing LVS a netlist that does not exist.
            out = Path(need(results[current], "netlist_path", current))
            if not out.is_file():
                raise run_flow.StageError(
                    f"extract reported netlist {out} but no such file exists"
                )
        paths["extracted"] = str(out)

        current = "lvs"
        request_name = REQUEST_NAMES[current]
        _save(work, request_name,
              run_flow.chain_lvs(requests[current], paths["extracted"], paths["verilog"]))
        record(current, runner(["lvs", request_name], work, env), request_name)

        current = "drc"
        # One effective requirement drives both the command and the saved invocation.
        if klt_cmd:
            klt_from = klt_from_of(klt_cmd)
            if klt_from is None:
                raise run_flow.StageError(
                    f"DRC command prefix {klt_cmd!r} names no `--from` requirement; "
                    "refusing to record the coverage default as the runner"
                )
        else:
            klt_from = pinned_drc_release(coverage)
        argv = drc_argv(paths["gds"])
        request_name = REQUEST_NAMES[current]
        _save(work, request_name, {"argv": ["klt", *argv], "klt_from": klt_from})
        record(current, runner(argv, work, env, klt_cmd or ["uvx", "--from", klt_from, "klt"]),
               request_name)
        deck_hash = (results[current].get("provenance") or {}).get("deck", {}).get("content_hash")
        if deck_hash != pinned_deck_hash(coverage):
            raise run_flow.StageError(
                f"DRC ran deck {deck_hash} but flow/drc-deck-coverage.json pins "
                f"{pinned_deck_hash(coverage)} -- the record could not be linted"
            )
        current = None
    except run_flow.StageError as exc:
        error = str(exc)
        failed_stage = current
        if current in stage_status and stage_status[current] == "not_run":
            stage_status[current] = "failed"

    findings, timing = gate_findings(corner, results)
    if error:
        findings.append(f"{corner}: stage failure at {failed_stage or 'setup'}: {error}")
    summary = {
        "schema": SUMMARY_SCHEMA,
        "experiment": EXPERIMENT,
        "top": TOP,
        "corner": corner,
        "created_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_revision": run_flow.git_revision(),
        "input_netlist": run_flow.rel_to_repo(NETLIST),
        "input_netlist_sha256": input_digest,
        "stage_status": stage_status,
        "files": files,
        "paths": paths,
        "timing": timing,
        "gate_findings": findings,
        "stage_error": error,
        "failed_stage": failed_stage,
        "claims": NO_CLAIMS,
    }
    run_flow.write_json(work / "summary.json", summary)
    return summary


# ---------------------------------------------------------------------------
# ERC (nominal corner only, once its GDS is committed under layout/)
# ---------------------------------------------------------------------------
def run_erc(env: dict, runner: Runner = run_flow.run_klt) -> dict:
    """Run the committed ERC supply spec against the committed nominal GDS.

    `klt erc` exits 3 on `status: violations`, which for this design is the
    antenna scope's verdict; `run_klt` accepts exit 3 as a verdict envelope.
    """
    if not ERC_SPEC.is_file():
        raise run_flow.StageError(f"ERC supply spec missing: {run_flow.rel_to_repo(ERC_SPEC)}")
    if not (LAYOUT_DIR / f"{TOP}.gds").is_file():
        raise run_flow.StageError(f"layout/{TOP}.gds is not committed yet")
    return runner(ERC_ARGV, REPO_ROOT, env)


# ---------------------------------------------------------------------------
# Record writing
# ---------------------------------------------------------------------------
def rtl_sources() -> list[str]:
    return sorted(
        run_flow.rel_to_repo(p) for p in (REPO_ROOT / "rtl").glob("usb_*.v")
    )


def input_paths() -> list[Path]:
    paths = [FLOW_DIR / "corners.json", FLOW_DIR / "drc-deck-coverage.json"]
    paths += [REPO_ROOT / s for s in rtl_sources()]
    paths += [REQUESTS[s] for s in STAGE_ORDER]
    return paths


def build_record_meta(
    *,
    record_id: str,
    corner: str,
    corners_run: list[str],
    corners_cfg: dict,
    subset_justification: str | None,
    summary: dict,
    results: dict,
    sta_request: dict | None,
    item_5_eligible: bool,
    supersedes: str | None,
    erc: dict | None,
    synthesis_record: str | None,
    synthesis_netlist_sha256: str | None,
    artifacts: list[dict],
    or_version: str | None,
    coverage: dict,
    drc_runner: str,
) -> dict:
    par, sta, extract, lvs, drc = (
        results.get(k) or {} for k in ("place_and_route", "sta", "extract", "lvs", "drc")
    )
    power = run_flow.power_connectivity_meta(lvs)
    timing = dict(summary["timing"])
    eligible = corner_eligible(timing)
    timing["corner"] = corner
    timing["waiver"] = None
    timing["setup_violation_count"] = sta.get("setup_violation_count")
    timing["hold_violation_count"] = sta.get("hold_violation_count")
    timing["measured_by"] = (
        "klt sta against this corner's own routed DEF, both clocks declared in "
        "asynchronous clock groups (request-sta-usb_utmi_top.json)"
    )
    timing["coverage"] = dict(timing.get("coverage") or {})
    timing["coverage"]["corner_eligible"] = eligible
    timing["coverage"]["item_5_eligible"] = bool(item_5_eligible and eligible)
    timing["coverage"]["item_5_note"] = (
        "T1 item 5 eligibility needs every committed corner's evidence to be a "
        "constrained measurement of both clock domains with no unclocked register, "
        "no unconstrained endpoint and non-negative setup and hold WNS/TNS. "
        f"This corner {'is' if eligible else 'is not'} eligible; the run "
        f"{'does' if set(corners_run) == set(corners_cfg.get('committed', [])) else 'does not'} "
        "cover the whole committed matrix, and item_5_eligible is true only when "
        "every corner of the run is eligible."
    )

    def readout(stage: str) -> dict:
        env = results.get(stage) or {}
        return {
            "status": env.get("status"),
            "timing_status": env.get("timing_status"),
            "clock_targets": env.get("clock_targets"),
            "worst_slack_ns": env.get("worst_slack_ns"),
            "total_negative_slack_ns": env.get("total_negative_slack_ns"),
            "worst_hold_slack_ns": env.get("worst_hold_slack_ns"),
            "total_negative_hold_slack_ns": env.get("total_negative_hold_slack_ns"),
            "setup_violation_count": env.get("setup_violation_count"),
            "hold_violation_count": env.get("hold_violation_count"),
            "unclocked_registers": ((env.get("constraint_completeness") or {}).get("unclocked_registers") or {}).get("count"),
            "unconstrained_endpoints": ((env.get("constraint_completeness") or {}).get("unconstrained_endpoints") or {}).get("count"),
            "worst_setup_path": env.get("worst_setup_path"),
            "worst_paths_by_group": env.get("worst_paths_by_group"),
        }

    erc_block: dict
    if erc is not None:
        erc_block = {"ran": True, **erc_meta(erc)}
    else:
        erc_block = {
            "ran": False,
            "status": "not_run",
            "reason": (
                "The ERC supply read is taken once, on the nominal corner's committed "
                "GDS (layout/erc-supply-spec-usb_utmi_top.json -> "
                "layout/erc-supply-report-usb_utmi_top.json); the PDN straps are the "
                "same request block at every corner. See the "
                f"{NOMINAL_CORNER} record of this run."
            ),
        }

    netlist_path = run_flow.rel_to_repo(NETLIST)
    netlist_hash = summary["input_netlist_sha256"]
    inputs = [{"path": netlist_path, "content_hash": netlist_hash}]
    inputs.extend(
        {"path": run_flow.rel_to_repo(p), "content_hash": run_flow.sha256_file(p)}
        for p in input_paths()
        if p.exists()
    )
    if erc is not None:
        inputs.append({"path": run_flow.rel_to_repo(ERC_SPEC), "content_hash": run_flow.sha256_file(ERC_SPEC)})
    klt_by_stage = {
        name: (env.get("provenance") or {}).get("klt_version")
        for name, env in results.items()
    }
    if erc is not None:
        klt_by_stage["erc"] = (erc.get("provenance") or {}).get("klt_version")
    return {
        "schema": run_flow.RECORD_SCHEMA,
        "record_kind": RECORD_KIND_PHYSICAL,
        "record_id": record_id,
        "experiment": EXPERIMENT,
        "corner": corner,
        "created_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_revision": summary["git_revision"],
        "supersedes": supersedes,
        "design": {
            "hdl_toplevel": TOP,
            "sources": rtl_sources(),
            "anchors_design_claim": True,
            "what_this_is": (
                "The real UTMI digital top (usb_utmi_top), place-and-routed, timed, "
                "extracted, compared and checked at this corner. This record anchors "
                "claims about that physical implementation -- whatever its verdicts say."
            ),
            "netlist": {
                "path": netlist_path,
                "sha256": netlist_hash,
                "synthesis_record": synthesis_record,
                "synthesis_record_netlist_sha256": synthesis_netlist_sha256,
                "note": (
                    "design/netlist/usb_utmi_top.v is the committed stage-1 output "
                    "flow/run_synth_utmi_top.py pins; this driver never re-synthesizes. "
                    "It is staged byte for byte into the corner's work directory "
                    "because openroad's container wrapper mounts only $PWD."
                ),
            },
        },
        "corner_matrix": {
            "committed": list(corners_cfg.get("committed", [])),
            "run": list(corners_run),
            "subset_justification": subset_justification,
            "source": corners_cfg.get("source"),
        },
        "timing": timing,
        "stages": {
            "place_and_route": {
                "status": par.get("status"),
                "stage_reached": par.get("stage_reached"),
                "engine": par.get("engine"),
                "engine_version": par.get("engine_version"),
                "seed": par.get("seed"),
                "die_area_um2": par.get("die_area_um2"),
                "core_area_um2": par.get("core_area_um2"),
                "utilization_pct": par.get("utilization_pct"),
                "wirelength_um": par.get("wirelength_um"),
                "route_drc_violation_count": par.get("route_drc_violation_count"),
                "antenna_violation_count": par.get("antenna_violation_count"),
                "max_transition_violation_count": par.get("max_transition_violation_count"),
                "max_capacitance_violation_count": par.get("max_capacitance_violation_count"),
                "clock_skew_ns": par.get("clock_skew_ns"),
                "clock_roots": par.get("clock_roots"),
                "clock_roots_note": (
                    "The clock roots klt place-and-route built a tree for, with the "
                    "registers each clocks. request-par-usb_utmi_top.json declares "
                    "clk_144 and clk_utmi in asynchronous groups, as the gating STA "
                    "request does, so one root per domain is expected here; a declared "
                    "domain without one is listed under gate_findings."
                ),
                "worst_slack_ns": par.get("worst_slack_ns"),
                "native_corner_sweep": par.get("corners"),
                "native_corner_sweep_note": (
                    "klt place-and-route's own pdk.sweep_corners breakdown: THIS corner's "
                    "routed DEF re-timed against every committed liberty corner, worst "
                    "setup/hold slack per corner, no per-corner TNS "
                    "(klayout-tools#1866). A cross-check for the per-corner klt sta "
                    "runs, which time each corner's own rebuild."
                ),
                "def_path": run_flow.rel_to_repo((summary.get("paths") or {}).get("def") or ""),
                "gds_path": run_flow.rel_to_repo((summary.get("paths") or {}).get("gds") or ""),
                "as_built_netlist_path": run_flow.rel_to_repo((summary.get("paths") or {}).get("verilog") or ""),
                "power": par.get("power"),
                "power_note": run_flow.POWER_CONNECTIVITY_NOTE,
            },
            "sta": {
                "status": sta.get("status"),
                "engine": sta.get("engine"),
                "engine_version": sta.get("engine_version"),
                "geometry_source": sta.get("geometry_source"),
                "liberty_deck": (sta.get("provenance") or {}).get("deck"),
                "constraints": (sta_request or {}).get("constraints"),
                **readout("sta"),
            },
            "sta_clk_144": {
                "role": "readout: the 144 MHz domain timed alone (not a gate)",
                **readout("sta_clk_144"),
            },
            "sta_clk_utmi": {
                "role": "readout: the 30 MHz domain timed alone (not a gate)",
                **readout("sta_clk_utmi"),
            },
            "sta_cdc": {
                "role": (
                    "CDC probe: both clocks declared with NO clock groups, so OpenSTA "
                    "times the clk_144 <-> clk_utmi crossing as if the clocks were "
                    "synchronous. Pessimistic by construction for an asynchronous "
                    "crossing (decision record 0001, Decision 3); recorded, never gated."
                ),
                **readout("sta_cdc"),
            },
            "extract": {
                "status": extract.get("status"),
                "deck": (extract.get("provenance") or {}).get("deck"),
                "net_count": extract.get("net_count"),
                "pin_count": extract.get("pin_count"),
                "device_count": extract.get("device_count"),
                "netlist_sha256": extract.get("netlist_sha256"),
            },
            "lvs": {
                "status": lvs.get("status"),
                "engine": lvs.get("engine"),
                "engine_version": (lvs.get("environment") or {}).get("engine_version"),
                "error_count": lvs.get("error_count"),
                "mismatch_count": lvs.get("mismatch_count"),
                "category_counts": lvs.get("category_counts"),
                "counts": lvs.get("counts"),
                "warnings_only_mismatches": run_flow.warnings_only_mismatches(lvs),
                "power_connectivity": power,
                "supply_to_signal_pairings": supply_to_signal_pairings(lvs),
                "supply_to_signal_note": (
                    "net_correspondence rows that pair a layout supply net with a "
                    "reference SIGNAL net. The stub's reports carry VGND -> TXREADY "
                    "under an overall match (issues #59/#66/#69, klayout-tools#2136); "
                    "this list is read mechanically from this corner's lvs-report.json, "
                    "so an empty list is a measured absence, not an oversight."
                ),
                "reference": (
                    "klt place-and-route's own as-built write_verilog netlist for this "
                    "corner (post-CTS, post-resize, post-antenna-repair), converted by "
                    "klt lvs's gate-level-verilog reference form -- NOT the pre-CTS "
                    "synthesis netlist"
                ),
            },
            "drc": {
                "status": drc.get("status"),
                "violation_count": drc.get("violation_count"),
                "rule_counts": drc.get("rule_counts"),
                "deck": {
                    "name": drc.get("deck"),
                    "engine": "curated",
                    "content_hash": (drc.get("provenance") or {}).get("deck", {}).get("content_hash"),
                    "klt_release": coverage.get("klt_release"),
                    "known_coverage_gaps": run_flow.gap_digest(coverage),
                    "full_enumeration": "flow/drc-deck-coverage.json",
                    "runner": drc_runner,
                },
                "coverage": drc.get("coverage", {}),
            },
            "erc": erc_block,
        },
        "provenance": {
            "klt_version": (drc.get("provenance") or {}).get("klt_version"),
            "klt_version_note": (
                "klt_version is the DRC runner's (the pinned release the deck "
                "enumeration describes); klt_version_by_stage is authoritative for "
                "every stage."
            ),
            "klt_version_by_stage": klt_by_stage,
            "klayout_version": (drc.get("provenance") or {}).get("klayout_version"),
            "openroad_version": or_version,
            "pdk": (par.get("provenance") or {}).get("pdk"),
            "inputs": inputs,
            "artifacts": artifacts,
        },
        "tool_gaps": TOOL_GAPS,
        "gate_findings": list(summary["gate_findings"]),
        "claims": NO_CLAIMS,
    }


TOOL_GAPS = [
    "https://github.com/2AMLogic/klayout-tools/issues/1865",
    "https://github.com/2AMLogic/klayout-tools/issues/1866",
    "https://github.com/2AMLogic/klayout-tools/issues/1867",
    "https://github.com/2AMLogic/klayout-tools/issues/1868",
    "https://github.com/2AMLogic/klayout-tools/issues/2073",
    "https://github.com/2AMLogic/klayout-tools/issues/2136",
    "https://github.com/2AMLogic/klayout-tools/issues/9453",
]


def render_record(meta: dict) -> str:
    t = meta["timing"]
    s = meta["stages"]
    cov = t["coverage"]
    cc = cov.get("constraint_completeness") or {}
    par, lvs, drc, erc = s["place_and_route"], s["lvs"], s["drc"], s["erc"]
    gaps = "\n".join(
        f"  - `{g['id']}` ({g['kind']}) — {g['summary']}" for g in drc["deck"]["known_coverage_gaps"]
    )
    skipped = (drc["coverage"] or {}).get("rules_skipped") or []
    unruled = (drc["coverage"] or {}).get("layers_in_stream_without_rules") or []
    warns = "\n".join(
        f"  - `{m['category']}` ({m['severity']}) — {m['description']}"
        for m in lvs["warnings_only_mismatches"]
    ) or "  - none"
    power = lvs["power_connectivity"]
    pairings = lvs["supply_to_signal_pairings"]
    pairing_text = (
        "\n".join(f"  - layout `{p['layout']}` -> reference `{p['reference']}` (pin={p['pin']})" for p in pairings)
        or "  - none — no layout supply net is paired with a reference signal net in this corner's `lvs-report.json`"
    )
    sweep = "\n".join(
        f"  - `{c.get('name')}`: setup {c.get('setup_slack_ns')} ns, hold {c.get('hold_slack_ns')} ns, "
        f"TNS {c.get('total_negative_setup_slack_ns')} ns"
        for c in (par.get("native_corner_sweep") or [])
    )

    def readout_rows(stage: str) -> str:
        b = s.get(stage) or {}
        if b.get("status") in (None, "not_run"):
            return f"- {stage}: not run"
        return (
            f"- `{stage}` — {b.get('role', 'the gate')}: WNS {b.get('worst_slack_ns')} ns, "
            f"TNS {b.get('total_negative_slack_ns')} ns, hold WNS {b.get('worst_hold_slack_ns')} ns, "
            f"{b.get('setup_violation_count')} setup / {b.get('hold_violation_count')} hold violators, "
            f"unclocked registers {b.get('unclocked_registers')}, unconstrained endpoints "
            f"{b.get('unconstrained_endpoints')}, timing_status {b.get('timing_status')}"
        )

    if erc.get("ran"):
        ant = erc["antenna"]
        erc_text = f"""
## ERC supply read — connectivity **{str(erc['erc_status']).upper()}** ({erc['erc_finding_count']} finding(s))

- Supplies / islands: {erc['supply_islands']} (each must be exactly 1)
- Ties checked: {erc['ties_checked']}; ties skipped: {erc['ties_skipped']}
- Supply short checked: {erc['supply_short_checked']}; inapplicable: {erc['connectivity_inapplicable']}
- Antenna scope (not graded here): status `{ant['status']}`, verdicts {ant['verdicts']},
  {len(ant['violating_gates'])} violating gate net(s): {[g['net'] for g in ant['violating_gates']]}
- Spec `{erc['spec']}` (`{erc['spec_content_hash']}`), report `{erc['report']}`,
  input GDS hash `{erc['input_content_hash']}`
"""
    else:
        erc_text = f"""
## ERC supply read — not run on this corner

{erc['reason']}
"""
    return f"""<!-- record-meta
{json.dumps(meta, indent=2)}
-->

# Record {meta['record_id']}

- **Record ID**: `{meta['record_id']}` (record kind: `{meta['record_kind']}`)
- **Corner**: `{meta['corner']}` (one of {len(meta['corner_matrix']['committed'])} committed corners)
- **Created**: {meta['created_utc']} at git revision `{meta['git_revision'][:12]}`
- **Supersedes**: {meta['supersedes'] or '—'}

## What this record is

The real UTMI digital top `{meta['design']['hdl_toplevel']}`, implemented physically at
this corner: place and route, four STA sessions, extraction, LVS and DRC, from the
committed synthesis netlist `{meta['design']['netlist']['path']}`
(`{meta['design']['netlist']['sha256']}`). It anchors design claims about that
implementation — meaning its verdicts are evidence, not that they passed.

## Gate findings

{chr(10).join(f'- {f}' for f in meta['gate_findings']) or '- none: every gate passed at this corner'}

## Timing — setup verdict: **{t['verdict'].upper()}**, hold verdict: **{t['hold_verdict'].upper()}**

| Field | Value |
| --- | --- |
| `worst_slack_ns` (setup WNS) | `{t['worst_slack_ns']}` |
| `total_negative_slack_ns` (setup TNS) | `{t['total_negative_slack_ns']}` |
| `worst_hold_slack_ns` | `{t['worst_hold_slack_ns']}` |
| `total_negative_hold_slack_ns` | `{t['total_negative_hold_slack_ns']}` |
| setup / hold violation count | {t['setup_violation_count']} / {t['hold_violation_count']} |
| timing_status | `{cov['timing_status']}` |
| clocks applied | {cov['clocks_applied']} |
| clock groups | {cov['clock_groups']} |
| constraint_completeness | `{cc.get('status')}`: {cc.get('unconstrained_endpoints')} unconstrained endpoint(s), {cc.get('unclocked_registers')} unclocked register(s) |
| this corner item-5 eligible | **{cov['corner_eligible']}** |
| run item-5 eligible | **{cov['item_5_eligible']}** |

{readout_rows('sta')}
{readout_rows('sta_clk_144')}
{readout_rows('sta_clk_utmi')}
{readout_rows('sta_cdc')}

Worst setup path: `{json.dumps(cov.get('worst_setup_path'))}`

Unconstrained endpoint sample: `{cc.get('unconstrained_endpoint_sample')}`

{cov['cdc']['note']}

{cov['item_5_note']}

{cov['note']}

Measured by: {t['measured_by']}.

## Physical implementation

- `klt place-and-route` status `{par['status']}`, `stage_reached: {par['stage_reached']}`, seed `{par['seed']}`
- Die {par['die_area_um2']} µm², core {par['core_area_um2']} µm², utilization {par['utilization_pct']}%, wirelength {par['wirelength_um']} µm
- Routing DRC violations (TritonRoute): {par['route_drc_violation_count']}; post-repair antenna violations: {par['antenna_violation_count']}
- max_transition / max_capacitance violations reported by P&R: {par['max_transition_violation_count']} / {par['max_capacitance_violation_count']}
- Clock roots: `{json.dumps(par['clock_roots'])}` — {par['clock_roots_note']}
- PDN: `{json.dumps({k: (par['power'] or {}).get(k) for k in ('pdn', 'power_net', 'ground_net', 'tapcell_master')})}`
- DEF: `{par['def_path']}`
- GDS: `{par['gds_path']}`
- As-built netlist: `{par['as_built_netlist_path']}`

### This corner's routed DEF re-timed across the committed matrix (P&R's own sweep)

{sweep}

## DRC — verdict: **{str(drc['status']).upper()}** ({drc['violation_count']} violations)

- Deck: `{drc['deck']['name']}` (`{drc['deck']['engine']}` engine), content hash
  `{drc['deck']['content_hash']}`, run through `{drc['deck']['runner']}`
  (klt `{(drc['deck']['klt_release'] or {}).get('package_version')}`).
- **Known coverage gaps of this deck revision** (full text, with sources, in
  `flow/drc-deck-coverage.json`):

{gaps}

- Per-run coverage, from this run's own envelope: {len(skipped)} rule(s) never
  executed because their layers are absent from this stream; {len(unruled)}
  layer(s) present in the stream that no rule in the deck references:
  `{unruled}`. Read the verdict together with both, never alone.

## LVS — verdict: **{str(lvs['status']).upper()}**

- Engine: **`{lvs['engine']}`** (KLayout `{lvs['engine_version']}`); errors: {lvs['error_count']}; mismatch entries: {lvs['mismatch_count']}.
- Reference: {lvs['reference']}
- Counts: `{json.dumps(lvs['counts'])}`
- Warnings-only mismatches, listed in full:

{warns}

### Power/ground connectivity — verdict: **{str(power['status']).upper()}**

Pins `{power['power_pins']}`, {power['instance_count']} instances, {power['finding_count']} finding(s),
`unchecked_expected_pins` `{power['unchecked_expected_pins']}`. This, not the signal
`status` above, is the power verdict (issue #59; klayout-tools#1964).

### Supply-to-signal correspondence artifact (#66, #69)

{pairing_text}

## Extraction

- `klt extract` status `{s['extract']['status']}`: {s['extract']['net_count']} nets, {s['extract']['pin_count']} pins,
  {s['extract']['device_count']} devices (zero by construction — abstract cells), netlist sha `{s['extract']['netlist_sha256']}`.
{erc_text}
## Corner matrix

- Committed: {', '.join(f'`{c}`' for c in meta['corner_matrix']['committed'])}
- Run: {', '.join(f'`{c}`' for c in meta['corner_matrix']['run'])}
- Subset justification: {meta['corner_matrix']['subset_justification'] or '— (full matrix run)'}

## Toolchain provenance

- klt by stage: `{json.dumps(meta['provenance']['klt_version_by_stage'])}`
- KLayout {meta['provenance']['klayout_version']}, OpenROAD {meta['provenance']['openroad_version']}
- PDK: {json.dumps(meta['provenance']['pdk'])}

## Tool gaps filed upstream while producing this record

{chr(10).join(f'- {url}' for url in meta['tool_gaps'])}

## Raw evidence

Every resolved request and raw `klt` envelope behind the numbers above is committed
verbatim under `flow/{meta['experiment']}/artifacts/{meta['record_id']}/`.
"""


def commit_corner(
    summary: dict,
    work: Path,
    *,
    record_id: str,
    corners_run: list[str],
    corners_cfg: dict,
    subset_justification: str | None,
    item_5_eligible: bool,
    erc: dict | None,
    coverage: dict,
    or_version: str | None,
    synthesis_record: str | None,
    synthesis_sha: str | None,
    drc_invocation: DrcInvocation,
    sta_request: SavedStaRequest | None,
) -> Path:
    """Copy this corner's requests and envelopes into the experiment, write its record.

    On the nominal corner, `layout/<TOP>.gds` is not copied: `write_records`
    staged it there before the ERC read, and the record hashes that file where
    it lies, so the GDS digest it cites is the one the read ran against.
    The record's gating STA constraints are those of the request archived
    here, the one `klt sta` was handed; the template is not read again, so an
    edit to it since cannot reach the record (issue #932). A corner with no
    such request to archive records none.
    """
    results = {}
    for stage in STAGE_ORDER:
        p = work / REPORT_NAMES[stage]
        if p.is_file():
            results[stage] = run_flow.load_json(p)
    artifacts_dir = ARTIFACTS_DIR / record_id
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    for stage in STAGE_ORDER:
        for name in filter(None, (REPORT_NAMES[stage], REQUEST_NAMES.get(stage))):
            src = work / name
            if name == REQUEST_NAMES["drc"]:
                (artifacts_dir / name).write_bytes(drc_invocation.contents)
            elif name == REQUEST_NAMES["sta"]:
                if sta_request is not None:
                    (artifacts_dir / name).write_bytes(sta_request.contents)
            elif src.is_file():
                shutil.copy2(src, artifacts_dir / name)
    artifacts = [
        {"path": run_flow.rel_to_repo(p), "content_hash": run_flow.sha256_file(p)}
        for p in sorted(artifacts_dir.iterdir())
        if p.is_file()
    ]
    # Only the nominal corner carries the ERC read; the other corners' records
    # say so under stages.erc rather than borrowing the nominal report.
    erc_report = erc if summary["corner"] == NOMINAL_CORNER else None
    if erc_report is not None:
        shutil.copy2(work / REPORT_NAMES["erc"], ERC_REPORT)
        artifacts.append({"path": run_flow.rel_to_repo(ERC_REPORT), "content_hash": run_flow.sha256_file(ERC_REPORT)})
    paths = summary.get("paths") or {}
    if summary["corner"] == NOMINAL_CORNER:
        name, _ = LAYOUT_COPIES["gds"]
        artifacts.append({"path": f"layout/{name}", "content_hash": run_flow.sha256_file(LAYOUT_DIR / name)})
        for key in ("def", "verilog", "extracted"):
            name, _ = LAYOUT_COPIES[key]
            shutil.copy2(paths.get(key), LAYOUT_DIR / name)
            artifacts.append({"path": f"layout/{name}", "content_hash": run_flow.sha256_file(LAYOUT_DIR / name)})
    meta = build_record_meta(
        record_id=record_id,
        corner=summary["corner"],
        corners_run=corners_run,
        corners_cfg=corners_cfg,
        subset_justification=subset_justification,
        summary=summary,
        results=results,
        sta_request=sta_request.document if sta_request is not None else None,
        item_5_eligible=item_5_eligible,
        supersedes=latest_record_of_kind(RECORDS_DIR, summary["corner"], RECORD_KIND_PHYSICAL),
        erc=erc_report,
        synthesis_record=synthesis_record,
        synthesis_netlist_sha256=synthesis_sha,
        artifacts=artifacts,
        or_version=or_version,
        coverage=coverage,
        drc_runner=drc_invocation.runner,
    )
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    record_path = RECORDS_DIR / f"{record_id}.md"
    record_path.write_text(render_record(meta), encoding="utf-8")
    run_flow.rebuild_manifest(RECORDS_DIR)
    return record_path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--corners", help="comma-separated subset (default: all committed corners)")
    ap.add_argument("--subset-justification", default=None,
                    help="required when --corners names fewer than the full committed matrix")
    ap.add_argument("--dry-run", action="store_true", help="print the resolved plan and exit")
    ap.add_argument("--no-record", action="store_true",
                    help="run the stages and write only the per-corner summary.json; mint no record")
    ap.add_argument("--drc-klt-from", metavar="REQUIREMENT", default=None,
                    help="run DRC through `uvx --from REQUIREMENT klt` (default: the release "
                         "flow/drc-deck-coverage.json pins)")
    ap.add_argument("--records-from-build", action="store_true",
                    help="mint records from the per-corner work directories a previous run left "
                         "under flow/build/ instead of running the stages (refuses a summary from "
                         "another HEAD, netlist or failed run)")
    args = ap.parse_args(argv)

    corners_cfg = run_flow.load_json(FLOW_DIR / "corners.json")
    coverage = run_flow.load_json(FLOW_DIR / "drc-deck-coverage.json")
    committed = list(corners_cfg["committed"])
    corners = [c.strip() for c in args.corners.split(",")] if args.corners else committed
    unknown = [c for c in corners if c not in committed]
    if unknown:
        print(f"run_physical_utmi_top: corner(s) not in the committed matrix: {unknown}", file=sys.stderr)
        return 2
    subset_justification = args.subset_justification
    if len(corners) < len(committed) and not (args.no_record or args.dry_run or subset_justification):
        print("run_physical_utmi_top: --corners names a subset; pass --subset-justification or --no-record",
              file=sys.stderr)
        return 2
    klt_from = args.drc_klt_from or pinned_drc_release(coverage)

    print("flow/run_physical_utmi_top.py")
    print(f"  top      : {TOP}")
    print(f"  netlist  : {run_flow.rel_to_repo(NETLIST)}")
    print(f"  corners  : {', '.join(corners)}")
    print(f"  drc klt  : {klt_from} (deck {pinned_deck_hash(coverage)[:22]}...)")
    print(f"  timing   : {TIMING_COVERAGE_NOTE}")
    if args.dry_run:
        for corner in corners:
            work = BUILD_ROOT / corner
            requests = resolve_requests(corner, work)
            bad = static_gate_problems(corner, requests)
            print(f"\n== corner {corner} ==" + (f"  TEMPLATE PROBLEMS: {bad}" if bad else ""))
            steps = {s["stage"]: s for s in plan(corner, work, requests)}
            for step in steps.values():
                print(f"  {step['stage']:<16} klt {' '.join(step['cmd'])}")
            par, sta, lvs = (steps[k]["request"] for k in ("place_and_route", "sta", "lvs"))
            print(f"    par.pdk.corner={par['pdk']['corner']}  sta.pdk.corner={sta['pdk']['corner']}"
                  f"  par.netlist={run_flow.rel_to_repo(par['netlist'])}")
            print(f"    chain: sta.def <- {sta['def']}; extract.file and drc gds <- {PLAN_GDS};"
                  f" lvs.layout <- extract.output; lvs.reference <- {lvs['reference']['netlist']}")
            gates = "MISMATCH (see TEMPLATE PROBLEMS)" if bad else "identical to utmi_stub"
            print(f"    gates: PDN `power` block and LVS `power_connectivity` {gates}")
        print(f"\n  erc      : (nominal {NOMINAL_CORNER} only, after its GDS is committed) klt {' '.join(ERC_ARGV)}")
        print("\n  dry run -- nothing executed")
        return 0

    if shutil.which("klt") is None:
        print("run_physical_utmi_top: `klt` is not on PATH", file=sys.stderr)
        return 2
    env = dict(os.environ)
    env.setdefault("PDK", "sky130A")
    try:
        if run_flow.resolve_pdk_root(env) is None:
            print("run_physical_utmi_top: could not resolve a PDK root", file=sys.stderr)
            return 2
    except run_flow.StageError as exc:
        print(f"run_physical_utmi_top: {exc}", file=sys.stderr)
        return 2
    or_version = run_flow.openroad_version()
    klt_cmd = ["uvx", "--from", klt_from, "klt"]

    if args.records_from_build:
        summaries = summaries_from_build(corners)
        if summaries is None:
            return 2
        return write_records(summaries, corners, corners_cfg, subset_justification, env, coverage, or_version)

    summaries: list[dict] = []
    for corner in corners:
        print(f"\n== corner {corner} ==")
        summary = run_corner(corner, BUILD_ROOT / corner, env, klt_cmd=klt_cmd, coverage=coverage)
        summaries.append(summary)
        print(f"  timing={summary['timing'].get('verdict')}/{summary['timing'].get('hold_verdict')}"
              f"  stages={summary['stage_status']}")
        for f in summary["gate_findings"]:
            print(f"  - {f}", file=sys.stderr)
    if args.no_record:
        if any(s["stage_error"] for s in summaries):
            print("\nrun_physical_utmi_top: a stage failed (see summary.json)", file=sys.stderr)
            return 2
        return 1 if any(s["gate_findings"] for s in summaries) else 0

    return write_records(summaries, corners, corners_cfg, subset_justification, env, coverage, or_version)


def names_live_netlist(summary: dict, live_digest: str) -> bool:
    """Whether `summary` names `live_digest`, the digest of the netlist now at `NETLIST`.

    A summary's digest is the one `stage_netlist` verified, so it identifies
    the netlist place-and-route actually read; the committed file can be
    regenerated while the stages run.
    """
    return summary.get("input_netlist_sha256") == live_digest


def write_records(
    summaries: list[dict],
    corners: list[str],
    corners_cfg: dict,
    subset_justification: str | None,
    env: dict,
    coverage: dict,
    or_version: str | None,
) -> int:
    """Mint one physical record per summary; ERC runs here, on the nominal corner.

    The nominal corner goes first: its routed GDS is staged under `layout/`
    once, the ERC read runs against that staged copy, and `commit_corner`
    hashes the same file for the record, so the GDS digest the record cites is
    the one the read ran against. The nominal summary must name that GDS
    source; when it does not, nothing is staged, read or written, and an older
    `layout/` file is never read in its place.
    Before any of that, every summary must name the netlist now in the tree,
    and that netlist the one the standing synthesis record pinned, so nothing
    is copied or read from a netlist place-and-route did not read.
    Returns the exit code: 1 when any gate failed, else 0 (the records stand
    either way); a stage error or an ERC failure returns 2 after writing
    nothing more.
    """
    committed = list(corners_cfg.get("committed", []))
    if any(s["stage_error"] for s in summaries):
        print("\nrun_physical_utmi_top: a stage failed; no record written (see summary.json)",
              file=sys.stderr)
        return 2
    live_digest = run_flow.sha256_file(NETLIST)
    stale = [s["corner"] for s in summaries if not names_live_netlist(s, live_digest)]
    if stale:
        print(f"\nrun_physical_utmi_top: design/netlist/{NETLIST.name} is not the netlist "
              f"place-and-route read for {', '.join(stale)} (tree {live_digest[:19]}) -- it was "
              "regenerated during the run; re-run the corner(s). No record written", file=sys.stderr)
        return 2
    try:
        drc_invocations = {
            s["corner"]: read_drc_invocation(BUILD_ROOT / s["corner"]) for s in summaries
        }
        sta_requests = {
            s["corner"]: read_saved_sta_request(BUILD_ROOT / s["corner"]) for s in summaries
        }
    except run_flow.StageError as exc:
        print(f"run_physical_utmi_top: {exc}", file=sys.stderr)
        return 2
    synthesis_record = latest_record_of_kind(RECORDS_DIR, NOMINAL_CORNER, RECORD_KIND_SYNTH_ONLY)
    if synthesis_record is None:
        print("run_physical_utmi_top: no standing synthesis record -- run "
              "flow/run_synth_utmi_top.py first. No record written", file=sys.stderr)
        return 2
    synth_meta = read_record_meta(RECORDS_DIR / f"{synthesis_record}.md")
    synth_stage = (synth_meta.get("stages") or {}).get("synthesize") or {}
    synthesis_sha = (synth_stage.get("netlist") or {}).get("sha256")
    if not isinstance(synthesis_sha, str) or not synthesis_sha:
        print(f"run_physical_utmi_top: standing synthesis record {synthesis_record} "
              "does not pin a netlist digest -- re-run flow/run_synth_utmi_top.py first. "
              "No record written", file=sys.stderr)
        return 2
    if synthesis_sha.removeprefix("sha256:") != live_digest.removeprefix("sha256:"):
        print(f"run_physical_utmi_top: design/netlist/{NETLIST.name} is not the netlist the standing "
              f"synthesis record {synthesis_record} pinned ({synthesis_sha}) -- re-run "
              "flow/run_synth_utmi_top.py first", file=sys.stderr)
        return 2
    nominal = next((s for s in summaries if s["corner"] == NOMINAL_CORNER), None)
    staged_gds = (nominal.get("paths") or {}).get("gds") if nominal is not None else None
    if nominal is not None and not staged_gds:
        print(f"\nrun_physical_utmi_top: the {NOMINAL_CORNER} summary names no routed GDS to stage as "
              f"layout/{LAYOUT_COPIES['gds'][0]} -- re-run the corner. No record written", file=sys.stderr)
        return 2

    eligible = all(corner_eligible(s["timing"]) for s in summaries) and set(corners) == set(committed)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    short_sha = run_flow.git_revision()[:7]
    erc: dict | None = None
    written: list[Path] = []
    for summary in sorted(summaries, key=lambda s: s["corner"] != NOMINAL_CORNER):
        corner = summary["corner"]
        work = BUILD_ROOT / corner
        if corner == NOMINAL_CORNER:
            shutil.copy2(staged_gds, LAYOUT_DIR / LAYOUT_COPIES["gds"][0])
            try:
                erc = run_erc(env)
            except run_flow.StageError as exc:
                print(f"\nrun_physical_utmi_top: ERC failed on the nominal corner:\n  {exc}", file=sys.stderr)
                return 2
            run_flow.write_json(work / REPORT_NAMES["erc"], erc)
            findings = erc_findings(corner, erc)
            summary["gate_findings"] += findings
            summary["stage_status"]["erc"] = "ran"
            for f in findings:
                print(f"  - {f}", file=sys.stderr)
        record_id = f"{stamp}-{short_sha}-{corner}"
        record = commit_corner(
            summary, work, record_id=record_id, corners_run=corners, corners_cfg=corners_cfg,
            subset_justification=subset_justification, item_5_eligible=eligible, erc=erc,
            coverage=coverage, or_version=or_version, synthesis_record=synthesis_record,
            synthesis_sha=synthesis_sha, drc_invocation=drc_invocations[corner],
            sta_request=sta_requests[corner],
        )
        written.append(record)
        print(f"  record -> {run_flow.rel_to_repo(record)}  (item_5_eligible={eligible})")

    print(f"\nwrote {len(written)} record(s); refreshed {run_flow.rel_to_repo(RECORDS_DIR)}/MANIFEST.sha256")
    if any(s["gate_findings"] for s in summaries):
        print("\nrun_physical_utmi_top: GATE FAILURES (the records stand as evidence)", file=sys.stderr)
        for s in summaries:
            for f in s["gate_findings"]:
                print(f"  - {f}", file=sys.stderr)
        return 1
    return 0


def summaries_from_build(corners: list[str]) -> list[dict] | None:
    """Reload per-corner `summary.json` files a previous run left under flow/build.

    Refuses anything that would mint a record the envelopes cannot back: a
    corner without a summary, a summary with a stage error, one written at a
    different HEAD, or one whose verified digest is not the committed netlist's.
    """
    head = run_flow.git_revision()
    netlist_hash = run_flow.sha256_file(NETLIST)
    summaries = []
    for corner in corners:
        path = BUILD_ROOT / corner / "summary.json"
        if not path.is_file():
            print(f"run_physical_utmi_top: no summary.json for {corner} under {run_flow.rel_to_repo(BUILD_ROOT)}",
                  file=sys.stderr)
            return None
        summary = run_flow.load_json(path)
        if summary.get("stage_error"):
            print(f"run_physical_utmi_top: {corner}'s last run ended in a stage error; re-run the corner",
                  file=sys.stderr)
            return None
        if summary.get("git_revision") != head or not names_live_netlist(summary, netlist_hash):
            print(f"run_physical_utmi_top: {corner}'s last run was at {str(summary.get('git_revision'))[:12]} "
                  f"with netlist {str(summary.get('input_netlist_sha256'))[:19]}, not this tree "
                  f"({head[:12]}, {netlist_hash[:19]}); re-run the corner", file=sys.stderr)
            return None
        for name in REPORT_NAMES.values():
            if name != "erc-report.json" and not (BUILD_ROOT / corner / name).is_file():
                print(f"run_physical_utmi_top: {corner}'s work directory lacks {name}; re-run the corner",
                      file=sys.stderr)
                return None
        try:
            read_drc_invocation(BUILD_ROOT / corner)
        except run_flow.StageError as exc:
            print(f"run_physical_utmi_top: {corner}: {exc}", file=sys.stderr)
            return None
        summaries.append(summary)
    return summaries


if __name__ == "__main__":
    sys.exit(main())
