#!/usr/bin/env python3
"""Drive stages 2-6 (PAR, STA, extract, LVS, DRC) for the real UTMI top, per corner.

Sibling of `flow/run_synth_utmi_top.py` (stage 1); shared helpers come from
the `flow/run_flow.py` library. This script substitutes the corner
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

Reports. Each stage's envelope is serialized once, when the stage returns: the
work directory's scratch `*-report.json` is those bytes, and a record-producing
run keeps the envelope and the bytes (`StageReport`) until it publishes that
corner, so the record's stage blocks come from the envelopes the gates read and
the archived reports are the same bytes as the scratch copies. Nothing is read
back from a scratch report for a record (issue #1045). An inspection run
(`--no-record`) keeps only the scratch copies.

Timing. Four `klt sta` sessions run per corner, and all four read ONE DEF:
the layout of record's (decision record 0017): the routed DEF of the
`ss_n40C_1v60` build, the build whose stream is committed under `layout/`.
It is staged byte for byte into this corner's work directory and hashed, so
every corner's record carries the same `timing.timed_def.sha256` and
`layout/usb_utmi_top.def` hashes to it. The layout-of-record corner times
its own build; every other corner times a copy of that build's DEF when the
layout-of-record corner is in the run, and of the committed
`layout/usb_utmi_top.def` when it is not.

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

Each corner still rebuilds place-and-route at its own liberty corner, as the
tool-load exercise it is documented to be. That rebuild's sweep, extraction,
LVS and DRC are recorded under `stages.place_and_route` / `extract` / `lvs`
/ `drc` and are NOT a verdict on the layout of record: only the
`ss_n40C_1v60` record's are, which is why items 2, 3, 4 and 11 (digital)
cite that corner.

`klt place-and-route` is given the same two clocks and asynchronous groups as
the gate (issue #557), so each domain gets a synthesized clock tree. Its
envelope's `clock_roots` is read back: a declared domain it lists no root for,
or a root that clocks no register, is a gate finding of the corner.

DRC runs through the klt release `flow/drc-deck-coverage.json` pins
(`--drc-klt-from` overrides), because `flow/check_records.py` refuses a record
whose deck hash is not the one that file enumerates gaps for.

The ERC supply read defaults to `uvx --from klayout-tools==0.10.12 klt`
(`--erc-klt-from` overrides). It asks for `--omit-antenna-tables` with `--pdk`,
which requires klt 0.10.11 or later (klayout-tools#10216). The compact report
keeps the non-passing gate rows and counts every gate under `antenna_summary`
(issue #954). P&R, STA, extraction and LVS use the `klt` on PATH (0.10.0 for
the standing record).

Usage:

    PDK=sky130A python3 flow/run_physical_utmi_top.py --corners ss_n40C_1v60 --no-record
    PDK=sky130A python3 flow/run_physical_utmi_top.py --erc-klt-from klayout-tools==0.10.12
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
import shlex
import shutil
import sys
import tempfile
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
# Where a corner that is not the layout-of-record corner stages its copy of
# the layout-of-record DEF (the STA sessions read it from inside the work
# directory, as the netlist is staged for the openroad wrapper).
TIMED_DEF_DIR = "layout-of-record"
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

# Two corners, two jobs (decision record 0017). The nominal corner is the
# synthesis corner: the standing synthesis-only record, which this driver
# pins, is resolved there. The layout-of-record corner is the build whose
# stream is committed under layout/ and whose DEF every corner times; it
# also takes the one ERC supply read. Before 0017 one name did both jobs.
NOMINAL_CORNER = "tt_025C_1v80"
LAYOUT_OF_RECORD_CORNER = "ss_n40C_1v60"
LAYOUT_OF_RECORD_DECISION = "spec/decision-records/0017-utmi-top-layout-of-record.md"
COMMITTED_DEF = LAYOUT_DIR / f"{TOP}.def"
ERC_SPEC = LAYOUT_DIR / f"erc-supply-spec-{TOP}.json"
ERC_REPORT = LAYOUT_DIR / f"erc-supply-report-{TOP}.json"
DEFAULT_ERC_KLT_FROM = "klayout-tools==0.10.12"
# `--omit-antenna-tables` (klt >= 0.10.11 with --pdk, klayout-tools#10216)
# keeps the passing gates' rows out of the committed report: `gates[]` keeps
# only the rows that did not pass, and `antenna_summary.gates` carries klt's
# own count per verdict. The full table is 9 MB and every layout change
# rewrote it (issue #954); the verdicts, findings, coverage and exit code are
# the same run's.
ERC_ARGV = ["erc", f"layout/{TOP}.gds", run_flow.rel_to_repo(ERC_SPEC),
            "--top", TOP, "--deck", "sky130", "--pdk", "sky130", "--omit-antenna-tables"]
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
    "stay unconstrained and constraint_completeness is 'incomplete'. Every figure "
    "under `timing` is klt sta on the layout-of-record DEF (decision record 0017), "
    "the same DEF at all six corners; this corner's own place-and-route rebuild is "
    "recorded under stages.place_and_route and is not what is timed here. klt "
    "place-and-route is given the same two clocks and groups "
    "(request-par-usb_utmi_top.json), so each domain has a synthesized clock tree; "
    "its PAR envelope's clock_roots lists the roots it built and the registers each "
    "clocks, and a declared domain missing from that list is a gate finding. "
    "Nothing here is a closure claim for either domain."
)

LAYOUT_OF_RECORD_SUBJECT = (
    "the layout-of-record stream, the committed layout/usb_utmi_top.gds; a verdict of record"
)
REBUILD_SUBJECT = (
    "this corner's own rebuild, a tool-load exercise whose stream is not committed; "
    f"not a verdict of record -- read the {LAYOUT_OF_RECORD_CORNER} record for the "
    "layout of record's"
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


def resolve_requests(corner: str, work: Path, timed_def: str | None = None) -> dict[str, dict]:
    """This corner's seven request documents, each template read exactly once.

    The static gate checks these documents, and the preview prints and the
    runner saves the same ones, so a template edited after the gate cannot
    reach a stage (issue #914). The chained paths are the preview's here: the
    planned staged netlist and extract output, and placeholders for what
    place-and-route has yet to write. `run_corner` chains the real paths in
    (`run_flow.chain_*`) as the stages producing them return.

    `timed_def` is the DEF all four STA sessions read, for a corner that is
    not the layout-of-record corner: its staged copy of the layout-of-record
    DEF (decision record 0017). `None` for the layout-of-record corner
    itself, whose sessions read its own build's DEF once place-and-route has
    written it -- the placeholder until then.
    """
    sta_def = timed_def if timed_def is not None else PLAN_DEF
    return {
        "place_and_route": resolve_par(corner, str(work / NETLIST.name)),
        **{stage: resolve_sta(corner, sta_def, stage) for stage in STA_STAGES},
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

    Every session times the DEF its request names: a placeholder under the
    preview, the layout-of-record DEF once the runner has chained it in
    (this corner's own build for the layout-of-record corner, its staged
    copy for every other corner).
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


class StageReport(NamedTuple):
    """One stage's envelope and the exact bytes of its report file."""
    envelope: dict
    contents: bytes


def report_bytes(envelope: dict) -> bytes:
    """A stage report as `run_flow.write_json` writes it, serialized once.

    The same bytes are the work directory's scratch report and, for a
    record-producing run, the archived copy, so the two cannot differ.
    """
    return (json.dumps(envelope, indent=2) + "\n").encode("utf-8")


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


def stage_timed_def(work: Path, source: Path) -> tuple[Path, str]:
    """Copy the layout-of-record DEF into this corner's work directory, byte for byte.

    For a corner that is not the layout-of-record corner. As for the netlist,
    `klt sta` must read the DEF from inside the work directory (the openroad
    wrapper mounts only `$PWD`), so the DEF every corner times -- the
    `ss_n40C_1v60` build's, decision record 0017 -- is staged here. The copy is
    hashed against its source and that digest, the layout-of-record DEF's, is
    the one the summary, the record and the lint name.
    """
    if not source.is_file():
        raise run_flow.StageError(
            f"the layout-of-record DEF {source} does not exist; run the "
            f"{LAYOUT_OF_RECORD_CORNER} corner first"
        )
    target = work / TIMED_DEF_DIR / source.name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    source_hash = run_flow.sha256_file(source)
    if run_flow.sha256_file(target) != source_hash:
        raise run_flow.StageError(f"staged {target} differs from {source}")
    return target, source_hash


def layout_of_record_def() -> Path:
    """The routed DEF of the layout-of-record corner's latest run under flow/build.

    Read from that corner's `summary.json`: the path `klt place-and-route`
    reported, which `write_records` commits as `layout/usb_utmi_top.def`. The
    corner runs first in a multi-corner run, so its summary is there when the
    next corner needs the DEF; a missing or unreadable one means it has not
    run.
    """
    summary_path = BUILD_ROOT / LAYOUT_OF_RECORD_CORNER / "summary.json"
    try:
        return Path(run_flow.load_json(summary_path)["paths"]["def"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise run_flow.StageError(
            f"no routed DEF from the {LAYOUT_OF_RECORD_CORNER} corner under "
            f"{run_flow.rel_to_repo(BUILD_ROOT)} ({summary_path.name}: {exc}); it runs "
            "first -- re-run the corners"
        ) from exc


def run_order(corners: list[str]) -> list[str]:
    """The corners in run order: the layout-of-record corner first, the rest as given.

    Every other corner's STA sessions read the layout-of-record DEF, so that
    corner's build has to exist before they run.
    """
    return sorted(corners, key=lambda c: c != LAYOUT_OF_RECORD_CORNER)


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
            sta.get("worst_slack_ns"), sta.get("total_negative_slack_ns")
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
            "verdicts": (erc.get("antenna_summary") or {}).get("gates"),
            "violating_gates": [
                {"gate_id": g.get("gate_id"), "net": g.get("net"), "gate_area_um2": g.get("gate_area_um2"),
                 "levels": g.get("levels")}
                for g in violating
            ],
            "note": (
                "The envelope's overall `status` is the antenna scope's verdict, a different "
                "item's subject from the supply read. It is quoted verbatim here and is not "
                "graded by this record. `pass_partial` is the sky130 antenna table's missing "
                "poly/met3/met4/met5 limits (antenna:[\"levels\"], missing_antenna_limit). "
                "`verdicts` is the report's own `antenna_summary.gates`, klt's count per verdict "
                "over every gate: the report is written with `--omit-antenna-tables`, so its "
                "`gates[]` keeps only the rows that did not pass and cannot be tallied here. "
                "`exempt` counts the gates klt excused from the ratio check (a tie cell's gate "
                "on a supply net); their rows stay in `gates[]`."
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
    timed_def: Path | None = None,
    reports: dict[str, StageReport] | None = None,
) -> dict:
    """Run stages 2-6 for one corner; always writes summary.json, even on failure.

    `timed_def` is the layout-of-record DEF this corner's four STA sessions
    read, for a corner that is not the layout-of-record corner: staged into
    the work directory before any stage runs, so a missing one costs no
    place-and-route time. `None` for the layout-of-record corner, which times
    its own build (decision record 0017).

    `reports` receives each stage's envelope beside the bytes of the scratch
    report it was written to (`StageReport`, by stage) for the publisher,
    which builds the record from the envelopes the gates read and archives
    those same bytes rather than reading the scratch files back. `None` for
    an inspection run, which retains no copy (issue #1045).
    """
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
    timed: Path | None = None
    timed_hash: str | None = None
    timed_source: str | None = None

    def need(envelope: dict, key: str, stage: str) -> str:
        return run_flow.envelope_path(envelope.get(key), f"{stage}.{key}")

    def record(stage, envelope, request_name=None):
        results[stage] = envelope
        contents = report_bytes(envelope)
        (work / REPORT_NAMES[stage]).write_bytes(contents)
        files[stage] = {"envelope": REPORT_NAMES[stage]}
        if request_name:
            files[stage]["request"] = request_name
        if reports is not None:
            reports[stage] = StageReport(envelope, contents)
        stage_status[stage] = "ran"

    try:
        if timed_def is not None:
            current = "timed_def"
            timed, timed_hash = stage_timed_def(work, timed_def)
            if timed_def == COMMITTED_DEF:
                timed_source = f"{run_flow.rel_to_repo(COMMITTED_DEF)} as committed"
            else:
                timed_source = f"the {LAYOUT_OF_RECORD_CORNER} corner's build of this run"
        requests = resolve_requests(corner, work, str(timed) if timed is not None else None)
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
        if timed is None:
            timed = Path(paths["def"])
            timed_hash = run_flow.sha256_file(timed)
            timed_source = "this corner's own build, which is the layout of record"

        for step in sta_steps(requests):
            current = step["stage"]
            request_name = REQUEST_NAMES[current]
            _save(work, request_name, run_flow.chain_sta(step["request"], str(timed)))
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
        if timed_hash is not None and run_flow.sha256_file(timed) != timed_hash:
            raise run_flow.StageError(
                f"the DEF the STA sessions read ({timed}) changed while the stages ran"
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
        "timed_def": {
            "path": run_flow.rel_to_repo(timed) if timed is not None else None,
            "sha256": timed_hash,
            "source": timed_source,
            "layout_of_record": corner == LAYOUT_OF_RECORD_CORNER,
        },
        "timing": timing,
        "gate_findings": findings,
        "stage_error": error,
        "failed_stage": failed_stage,
        "claims": NO_CLAIMS,
    }
    run_flow.write_json(work / "summary.json", summary)
    return summary


# ---------------------------------------------------------------------------
# ERC (layout-of-record corner only, once its GDS is committed under layout/)
# ---------------------------------------------------------------------------
def run_erc(
    env: dict, runner: Runner = run_flow.run_klt, klt_cmd: list[str] | None = None
) -> dict:
    """Run the committed ERC supply spec against the committed layout-of-record GDS.

    `ERC_ARGV` asks for `--omit-antenna-tables`, so the report klt writes is
    the one committed verbatim: small enough for the tree, with every gate
    still counted under `antenna_summary.gates` and every non-passing row
    still in `gates[]`. klt accepts the flag with `--pdk` from 0.10.11
    (klayout-tools#10216). `klt erc` exits 3 on `status: violations`,
    the antenna scope's verdict; `run_klt` accepts exit 3 as a verdict envelope.
    """
    if not ERC_SPEC.is_file():
        raise run_flow.StageError(f"ERC supply spec missing: {run_flow.rel_to_repo(ERC_SPEC)}")
    if not (LAYOUT_DIR / f"{TOP}.gds").is_file():
        raise run_flow.StageError(f"layout/{TOP}.gds is not committed yet")
    command = klt_cmd or ["uvx", "--from", DEFAULT_ERC_KLT_FROM, "klt"]
    return runner(ERC_ARGV, REPO_ROOT, env, command)


def stage_and_run_erc(source: str, env: dict, klt_cmd: list[str]) -> dict:
    """Read the new GDS at its replayable layout path and restore the previous one on failure."""
    gds = LAYOUT_DIR / LAYOUT_COPIES["gds"][0]
    with tempfile.TemporaryDirectory(dir=LAYOUT_DIR) as staging:
        previous = Path(staging) / "previous.gds"
        if gds.exists():
            shutil.copy2(gds, previous)
        candidate = Path(staging) / gds.name
        shutil.copy2(source, candidate)
        candidate.replace(gds)
        try:
            return run_erc(env, klt_cmd=klt_cmd)
        except BaseException:
            if previous.exists():
                previous.replace(gds)
            else:
                gds.unlink(missing_ok=True)
            raise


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
    timed = summary.get("timed_def") or {}
    timing["measured_by"] = (
        f"klt sta against the layout-of-record DEF (the {LAYOUT_OF_RECORD_CORNER} build, "
        "decision record 0017) at this corner's liberty deck, both clocks declared in "
        "asynchronous clock groups (request-sta-usb_utmi_top.json)"
    )
    timing["timed_def"] = {
        "path": f"layout/{TOP}.def",
        "sha256": timed.get("sha256"),
        "read_from": timed.get("path"),
        "source": timed.get("source"),
        "layout_of_record": timed.get("layout_of_record"),
        "corner": LAYOUT_OF_RECORD_CORNER,
        "decision_record": LAYOUT_OF_RECORD_DECISION,
        "note": (
            "The ONE DEF every committed corner's record times, staged byte for byte "
            "into this corner's work directory and hashed there. `sha256` is that "
            "digest, the gating STA envelope's own provenance.input.content_hash, and "
            "it equals the sha256 of the committed layout/usb_utmi_top.def: the flow "
            "lint refuses a standing record whose gating STA read any other DEF."
        ),
    }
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
                "The ERC supply read is taken once, on the layout-of-record corner's "
                f"committed GDS (layout/erc-supply-spec-usb_utmi_top.json -> "
                "layout/erc-supply-report-usb_utmi_top.json); the PDN straps are the "
                "same request block at every corner. See the "
                f"{LAYOUT_OF_RECORD_CORNER} record of this run."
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
                "The layout of record of the real UTMI digital top (usb_utmi_top), "
                f"timed at this corner. This record anchors claims about that "
                "implementation -- whatever its verdicts say."
            ),
            "layout_of_record": {
                "corner": LAYOUT_OF_RECORD_CORNER,
                "decision_record": LAYOUT_OF_RECORD_DECISION,
                "stream": [f"layout/{name}" for name, _ in LAYOUT_COPIES.values()],
                "timing": (
                    "Every committed corner's `timing` is klt sta on that one DEF at "
                    "that corner's liberty deck; `timing.timed_def.sha256` names it."
                ),
                "physical_checks": (
                    "DRC, LVS and ERC of record are the layout-of-record corner's "
                    "stages. On any other corner, stages.place_and_route, extract, lvs "
                    "and drc describe that corner's own rebuild: a tool-load exercise "
                    "whose stream is not committed and which is not a verdict of record."
                ),
            },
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
                "role": (
                    "The layout of record: this build's GDS, DEF, as-built netlist and "
                    "extracted netlist are the committed layout/usb_utmi_top.* files, and "
                    "the STA sessions below time this build's DEF (decision record 0017)."
                    if summary["corner"] == LAYOUT_OF_RECORD_CORNER
                    else (
                        "A per-corner rebuild, kept as a tool-load exercise (decision "
                        "record 0017). Its stream is not committed and its timing is not "
                        "a verdict: the verdict is `timing`, measured on the "
                        f"{LAYOUT_OF_RECORD_CORNER} build's DEF at this corner."
                    )
                ),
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
                    "klt place-and-route's own pdk.sweep_corners breakdown: THIS "
                    "corner's rebuild re-timed against every committed liberty corner, "
                    "worst setup/hold slack and TNS per corner. A readout of the rebuild, "
                    "not the verdict: "
                    "the verdict is `timing`, klt sta on the layout-of-record DEF at "
                    "this corner's liberty deck (decision record 0017)."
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
                "input_content_hash": ((sta.get("provenance") or {}).get("input") or {}).get("content_hash"),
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
                "subject": (LAYOUT_OF_RECORD_SUBJECT if summary["corner"] == LAYOUT_OF_RECORD_CORNER else REBUILD_SUBJECT),
                "status": extract.get("status"),
                "deck": (extract.get("provenance") or {}).get("deck"),
                "net_count": extract.get("net_count"),
                "pin_count": extract.get("pin_count"),
                "device_count": extract.get("device_count"),
                "netlist_sha256": extract.get("netlist_sha256"),
            },
            "lvs": {
                "subject": (LAYOUT_OF_RECORD_SUBJECT if summary["corner"] == LAYOUT_OF_RECORD_CORNER else REBUILD_SUBJECT),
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
                "subject": (LAYOUT_OF_RECORD_SUBJECT if summary["corner"] == LAYOUT_OF_RECORD_CORNER else REBUILD_SUBJECT),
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


# #959: a run that files an upstream gap lists it here; no fixed list of closed
# issues is copied into every record.
TOOL_GAPS: list[str] = []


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
- **Layout of record**: the `{meta['design']['layout_of_record']['corner']}` build
  (`{meta['design']['layout_of_record']['decision_record']}`). This record times its
  DEF, committed as `{t['timed_def']['path']}` (`{t['timed_def']['sha256']}`), read
  from `{t['timed_def']['read_from']}`.

## What this record is

The real UTMI digital top `{meta['design']['hdl_toplevel']}`: the **layout of record**
timed at this corner with four STA sessions on its one DEF, and — on this corner's
own place-and-route rebuild — extraction, LVS and DRC. The rebuild is the layout of
record on `{meta['design']['layout_of_record']['corner']}` and a tool-load exercise on
every other corner, where its stream is not committed and its DRC and LVS are not
verdicts of record (`stages.*.subject`). All of it comes from the committed synthesis
netlist `{meta['design']['netlist']['path']}` (`{meta['design']['netlist']['sha256']}`).
It anchors design claims about that implementation — meaning its verdicts are evidence,
not that they passed.

## Gate findings

{chr(10).join(f'- {f}' for f in meta['gate_findings']) or '- none: every gate passed at this corner'}

## Timing — setup verdict: **{t['verdict'].upper()}**, hold verdict: **{t['hold_verdict'].upper()}**

| Field | Value |
| --- | --- |
| `worst_slack_ns` (setup WNS) | `{t['worst_slack_ns']}` |
| `total_negative_slack_ns` (setup TNS) | `{t['total_negative_slack_ns']}` |
| `worst_hold_slack_ns` | `{t['worst_hold_slack_ns']}` |
| `total_negative_hold_slack_ns` | `{t['total_negative_hold_slack_ns']}` |
| DEF timed (the layout of record) | `{t['timed_def']['path']}` `{t['timed_def']['sha256']}` |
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

### This corner's rebuild re-timed across the committed matrix (P&R's own sweep — a readout, not the verdict)

{par['role']}

{sweep}

## DRC — verdict: **{str(drc['status']).upper()}** ({drc['violation_count']} violations)

- Subject: {drc['subject']}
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

- Subject: {lvs['subject']}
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

- Subject: {s['extract']['subject']}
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
    reports: dict[str, StageReport],
) -> Path:
    """Copy this corner's requests and envelopes into the experiment, write its record.

    On the layout-of-record corner, `layout/<TOP>.gds` is not copied:
    `write_records` staged it there before the ERC read, and the record hashes
    that file where it lies, so the GDS digest it cites is the one the read
    ran against.
    The record's gating STA constraints are those of the request archived
    here, the one `klt sta` was handed; the template is not read again, so an
    edit to it since cannot reach the record (issue #932). A corner with no
    such request to archive records none.
    `reports` are the envelopes the gates read, beside the bytes of the
    scratch reports they were written to: the record's stage blocks are
    built from the former and the archived reports are the latter, so a
    scratch file changed since the corner ran reaches neither (issue #1045).
    """
    results = {stage: report.envelope for stage, report in reports.items()}
    artifacts_dir = ARTIFACTS_DIR / record_id
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    for stage in STAGE_ORDER:
        if stage in reports:
            (artifacts_dir / REPORT_NAMES[stage]).write_bytes(reports[stage].contents)
        request_name = REQUEST_NAMES.get(stage)
        if request_name is None:
            continue
        if request_name == REQUEST_NAMES["drc"]:
            (artifacts_dir / request_name).write_bytes(drc_invocation.contents)
        elif request_name == REQUEST_NAMES["sta"]:
            if sta_request is not None:
                (artifacts_dir / request_name).write_bytes(sta_request.contents)
        elif (work / request_name).is_file():
            shutil.copy2(work / request_name, artifacts_dir / request_name)
    artifacts = [
        {"path": run_flow.rel_to_repo(p), "content_hash": run_flow.sha256_file(p)}
        for p in sorted(artifacts_dir.iterdir())
        if p.is_file()
    ]
    # Only the layout-of-record corner carries the ERC read; the other corners'
    # records say so under stages.erc rather than borrowing its report.
    erc_report = erc if summary["corner"] == LAYOUT_OF_RECORD_CORNER else None
    if erc_report is not None:
        shutil.copy2(work / REPORT_NAMES["erc"], ERC_REPORT)
        artifacts.append({"path": run_flow.rel_to_repo(ERC_REPORT), "content_hash": run_flow.sha256_file(ERC_REPORT)})
    paths = summary.get("paths") or {}
    if summary["corner"] == LAYOUT_OF_RECORD_CORNER:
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


def timed_def_for(corner: str, corners: list[str]) -> Path | None:
    """The DEF `run_corner` stages for `corner`: the layout-of-record DEF, or None.

    `None` for the layout-of-record corner, which times its own build. For any
    other corner, the layout-of-record corner's DEF from this run when that
    corner is in it (it runs first), else the committed `layout/usb_utmi_top.def`.
    """
    if corner == LAYOUT_OF_RECORD_CORNER:
        return None
    if LAYOUT_OF_RECORD_CORNER in corners:
        return layout_of_record_def()
    return COMMITTED_DEF


def timed_def_plan(corner: str, corners: list[str]) -> str:
    """The dry-run's one line on which DEF this corner's STA sessions read."""
    if corner == LAYOUT_OF_RECORD_CORNER:
        return (f"this corner's own build ({PLAN_DEF}), the layout of record; it is committed as "
                f"{run_flow.rel_to_repo(COMMITTED_DEF)}")
    try:
        return f"the layout-of-record DEF {timed_def_for(corner, corners)}, staged into this corner's work dir"
    except run_flow.StageError as exc:
        return f"the layout-of-record DEF, staged into this corner's work dir -- NOT AVAILABLE: {exc}"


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
    ap.add_argument("--erc-klt-from", metavar="REQUIREMENT", default=DEFAULT_ERC_KLT_FROM,
                    help="run the ERC read through `uvx --from REQUIREMENT klt` (default: %(default)s). "
                         "The read needs klt >= 0.10.11 to use --omit-antenna-tables with --pdk")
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
    erc_klt_cmd = ["uvx", "--from", args.erc_klt_from, "klt"]

    print("flow/run_physical_utmi_top.py")
    print(f"  top      : {TOP}")
    print(f"  netlist  : {run_flow.rel_to_repo(NETLIST)}")
    print(f"  corners  : {', '.join(corners)}")
    print(f"  drc klt  : {klt_from} (deck {pinned_deck_hash(coverage)[:22]}...)")
    print(f"  erc klt  : {args.erc_klt_from} (needs >= 0.10.11: --omit-antenna-tables with --pdk)")
    print(f"  layout   : of record = the {LAYOUT_OF_RECORD_CORNER} build ({LAYOUT_OF_RECORD_DECISION});"
          " every corner's STA sessions read its DEF")
    print(f"  timing   : {TIMING_COVERAGE_NOTE}")
    if args.dry_run:
        for corner in run_order(corners):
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
            print(f"    timed def: {timed_def_plan(corner, corners)}")
            gates = "MISMATCH (see TEMPLATE PROBLEMS)" if bad else "identical to utmi_stub"
            print(f"    gates: PDN `power` block and LVS `power_connectivity` {gates}")
        print(f"\n  erc      : (when publishing {LAYOUT_OF_RECORD_CORNER})"
              f" {shlex.join([*erc_klt_cmd, *ERC_ARGV])}")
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

    summaries: list[dict] = []
    reports: dict[str, dict[str, StageReport]] = {}
    order = run_order(corners)
    for corner in order:
        print(f"\n== corner {corner} ==")
        try:
            # Resolved here, not ahead of the loop: a later corner reads the
            # layout-of-record DEF the first corner has just written.
            timed_def = timed_def_for(corner, order)
        except run_flow.StageError as exc:
            print(f"run_physical_utmi_top: {exc}", file=sys.stderr)
            return 2
        # Kept for the publisher only when records will be written; an
        # inspection run leaves only the work directory's scratch copies.
        kept = None if args.no_record else reports.setdefault(corner, {})
        summary = run_corner(corner, BUILD_ROOT / corner, env, klt_cmd=klt_cmd, coverage=coverage,
                             timed_def=timed_def, reports=kept)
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

    return write_records(summaries, corners, corners_cfg, subset_justification, env, coverage, or_version,
                         reports=reports, erc_klt_cmd=erc_klt_cmd)


def names_live_netlist(summary: dict, live_digest: str) -> bool:
    """Whether `summary` names `live_digest`, the digest of the netlist now at `NETLIST`.

    A summary's digest is the one `stage_netlist` verified, so it identifies
    the netlist place-and-route actually read; the committed file can be
    regenerated while the stages run.
    """
    return summary.get("input_netlist_sha256") == live_digest


def cited_def_hash(record_id: str | None) -> str | None:
    """The hash the physical record `record_id` recorded for `layout/usb_utmi_top.def`."""
    if record_id is None:
        return None
    meta = read_record_meta(RECORDS_DIR / f"{record_id}.md")
    for entry in (meta.get("provenance") or {}).get("artifacts") or []:
        if isinstance(entry, dict) and entry.get("path") == run_flow.rel_to_repo(COMMITTED_DEF):
            return entry.get("content_hash")
    return None


def timed_def_agreement(summaries: list[dict], record_build: dict | None) -> str | None:
    """Why these summaries cannot be minted together, or `None` when they can.

    Decision record 0017: every record times the DEF that stands as
    `layout/usb_utmi_top.def`. When the layout-of-record corner is in the run
    (`record_build` is its summary) that is the DEF its own build just wrote,
    which `commit_corner` commits; when it is not, that is the committed file,
    and the standing layout-of-record record must still cite it -- otherwise
    the new records would time a layout the standing record does not describe.
    Every summary's STA sessions must have read that DEF (`timed_def.sha256`).
    """
    if record_build is not None:
        expected = (record_build.get("timed_def") or {}).get("sha256")
        if not expected:
            return (f"the {LAYOUT_OF_RECORD_CORNER} summary names no DEF its STA sessions read "
                    "-- re-run the corner")
        if (record_build.get("paths") or {}).get("def") and run_flow.sha256_file(
            Path(record_build["paths"]["def"])
        ) != expected:
            return (f"the {LAYOUT_OF_RECORD_CORNER} build's DEF changed under the run -- re-run "
                    "the corner")
    else:
        if not COMMITTED_DEF.is_file():
            return (f"{run_flow.rel_to_repo(COMMITTED_DEF)} is not committed; run the "
                    f"{LAYOUT_OF_RECORD_CORNER} corner first")
        expected = run_flow.sha256_file(COMMITTED_DEF)
        standing = latest_record_of_kind(RECORDS_DIR, LAYOUT_OF_RECORD_CORNER, RECORD_KIND_PHYSICAL)
        if cited_def_hash(standing) != expected:
            return (f"the standing {LAYOUT_OF_RECORD_CORNER} physical record {standing} cites "
                    f"{cited_def_hash(standing)} for {run_flow.rel_to_repo(COMMITTED_DEF)}, not its "
                    f"current hash {expected}; run the {LAYOUT_OF_RECORD_CORNER} corner first")
    stragglers = [
        s["corner"] for s in summaries if (s.get("timed_def") or {}).get("sha256") != expected
    ]
    if stragglers:
        return (f"{', '.join(stragglers)} timed a DEF other than the layout of record "
                f"({expected[:19]}); one DEF, six verdicts -- re-run the corner(s)")
    return None


def write_records(
    summaries: list[dict],
    corners: list[str],
    corners_cfg: dict,
    subset_justification: str | None,
    env: dict,
    coverage: dict,
    or_version: str | None,
    *,
    reports: dict[str, dict[str, StageReport]],
    erc_klt_cmd: list[str],
) -> int:
    """Mint one physical record per summary; ERC runs here, on the layout-of-record corner.

    The layout-of-record corner (`ss_n40C_1v60`, decision record 0017) goes
    first when it is in the run: its routed GDS is staged under `layout/`
    once, the ERC read runs against that staged copy, and `commit_corner`
    hashes the same file for the record, so the GDS digest the record cites is
    the one the read ran against. Its summary must name that GDS source; when
    it does not, nothing is staged, read or written, and an older `layout/`
    file is never read in its place. A failed read restores the previous layout
    GDS. A run that leaves that corner out stages nothing and reads no ERC:
    its corners timed the committed DEF. `erc_klt_cmd` selects the release from
    `--erc-klt-from` for this read alone.
    Before any of that, every summary must name the netlist now in the tree,
    and that netlist the one the standing synthesis record pinned, so nothing
    is copied or read from a netlist place-and-route did not read; and every
    summary must have timed the DEF that stands as `layout/usb_utmi_top.def`
    (`timed_def_agreement`), so six records are six verdicts on one layout.
    `reports` are the stage reports each corner's run kept, by corner then
    stage; a corner's are released once its record is written.
    Returns the exit code: 1 when any gate failed, else 0 (the records stand
    either way); a stage error or an ERC failure returns 2 with no new record.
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
    record_build = next((s for s in summaries if s["corner"] == LAYOUT_OF_RECORD_CORNER), None)
    staged_gds = (record_build.get("paths") or {}).get("gds") if record_build is not None else None
    if record_build is not None and not staged_gds:
        print(f"\nrun_physical_utmi_top: the {LAYOUT_OF_RECORD_CORNER} summary names no routed GDS to stage as "
              f"layout/{LAYOUT_COPIES['gds'][0]} -- re-run the corner. No record written", file=sys.stderr)
        return 2
    disagreement = timed_def_agreement(summaries, record_build)
    if disagreement:
        print(f"\nrun_physical_utmi_top: {disagreement}. No record written", file=sys.stderr)
        return 2

    eligible = all(corner_eligible(s["timing"]) for s in summaries) and set(corners) == set(committed)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    short_sha = run_flow.git_revision()[:7]
    erc: dict | None = None
    written: list[Path] = []
    for summary in sorted(summaries, key=lambda s: s["corner"] != LAYOUT_OF_RECORD_CORNER):
        corner = summary["corner"]
        work = BUILD_ROOT / corner
        if corner == LAYOUT_OF_RECORD_CORNER:
            try:
                erc = stage_and_run_erc(staged_gds, env, erc_klt_cmd)
            except (run_flow.StageError, OSError) as exc:
                print(f"\nrun_physical_utmi_top: ERC failed on the layout-of-record corner:\n  {exc}", file=sys.stderr)
                return 2
            run_flow.write_json(work / REPORT_NAMES["erc"], erc)
            findings = erc_findings(corner, erc)
            summary["gate_findings"] += findings
            summary["stage_status"]["erc"] = "ran"
            for f in findings:
                print(f"  - {f}", file=sys.stderr)
        record_id = f"{stamp}-{short_sha}-{corner}"
        # Released once its record stands; cleared as well as dropped, so
        # nothing that was handed this dict keeps the corner's reports.
        corner_reports = reports.pop(corner)
        record = commit_corner(
            summary, work, record_id=record_id, corners_run=corners, corners_cfg=corners_cfg,
            subset_justification=subset_justification, item_5_eligible=eligible, erc=erc,
            coverage=coverage, or_version=or_version, synthesis_record=synthesis_record,
            synthesis_sha=synthesis_sha, drc_invocation=drc_invocations[corner],
            sta_request=sta_requests[corner], reports=corner_reports,
        )
        corner_reports.clear()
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


if __name__ == "__main__":
    sys.exit(main())
