#!/usr/bin/env python3
"""Post-layout verification of the real UTMI top: T1 checklist item 7 (digital).

Issue #209. The UTMI cocotb suite (`verification/test_usb_utmi_top.py`) is
re-run against the as-built post-route netlist `layout/usb_utmi_top.asbuilt.v`
with real post-route delays back-annotated from an SDF file, through
`klt functional-verification`'s `options.sdf`. The cited envelope reads
`environment.sdf.annotated: true`; an unannotated gate-level run is the
pre-layout zero-delay simulation item 7 excludes.

Three stages, all against the COMMITTED layout of record
(`layout/usb_utmi_top.gds` / `.def` / `.asbuilt.v`, the files the latest
`physical` record of issue #117 wrote): the `ss_n40C_1v60` build since
decision record 0017, timed at `CORNER` below for the SDF:

  1. parasitics_extract  `klt extract` with `parasitics` and `spef` on the routed GDS:
                        real per-net R/C as SPEF. The same extraction
                        `klt place-and-route`'s `post_route_spef` runs inside
                        its own flow, re-run standalone so no physical record
                        is re-minted (a changed `request-par-*.json` would
                        stale all six standing physical records and every
                        2/3/4/11.digital citation).
  2. sta_sdf             `klt sta` with that SPEF and `sdf: true`: BOTH clock
                        domains declared, in asynchronous groups as
                        `request-sta-usb_utmi_top.json` declares them, so the
                        SDF is written by a session that has the whole design
                        under constraint. `write_sdf` follows `read_spef`.
  3. functional_verification (twice)
                        full suite: every test in the module, kept as the
                        measured disclosure of what the as-built netlist
                        cannot run. Selected suite: the port-observable tests,
                        the cited run.

Why the suite runs twice. Two tests are white-box RTL-structure assertions:
they measure synchronizer depth by watching an RTL-internal register follow
its port (`dut.term_select_144`, `dut.txvalid_144`, ...). Synthesis and P&R
rename those nets, so on any gate-level netlist the tests raise
AttributeError before asserting anything -- the synthesis-only record of
issue #104 already shows the same failure on the pre-CTS netlist. The suite
is NOT modified (out of scope: "changing the pre-layout suite"), and the
excluded tests are not hand-waved away: the full-suite run is recorded, each
excluded test must appear in it failing with AttributeError on exactly the
internal name it is declared to read, every other test must pass there, and
the cited run must then pass on exactly the remaining tests. A new white-box
test, or an excluded test that starts passing or failing differently, stops
the driver rather than shrinking the cited suite silently.

Usage:

    PDK=sky130A python3 flow/postlayout_verify_utmi_top.py
    PDK=sky130A python3 flow/postlayout_verify_utmi_top.py --no-record
    PDK=sky130A python3 flow/postlayout_verify_utmi_top.py --dry-run

`klt functional-verification` needs cocotb in klt's own environment, which
the shared worker's `klt` does not have; the default `--klt` is a throwaway
uvx environment of the released grader wheel with the extra installed.

Exit codes: 0 the cited regression passed with SDF annotated (and, unless
`--no-record`, a record was written), 1 a gate failed (the record is still
written: a failed run is evidence), 2 a stage or the environment failed
outright (no record; `summary.json` under `flow/build/utmi-top-postlayout/`
keeps what did run). A record is minted from the envelopes the gates were
computed on; the report files under `flow/build/utmi-top-postlayout/` are
kept for inspection only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import shutil
import sys
from pathlib import Path
from typing import Callable

FLOW_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(FLOW_DIR))
import run_flow  # noqa: E402  (path set above on purpose)
from run_flow import latest_record_of_kind, read_record_meta  # noqa: E402  (path set above on purpose)
from check_records import RECORD_KIND_POSTLAYOUT  # noqa: E402  (path set above on purpose)

REPO_ROOT = run_flow.REPO_ROOT
EXPERIMENT = "utmi-top"
TOP = "usb_utmi_top"
# The record's corner and the SDF delay corner: the parasitics are extracted
# and the SDF is written at tt_025C_1v80. The layout they come from is the
# one the layout-of-record corner's latest `physical` record wrote
# (`physical_record_for_layout`): the ss_n40C_1v60 build, decision record
# 0017. Before 0017 one name did both jobs.
CORNER = "tt_025C_1v80"
LAYOUT_OF_RECORD_CORNER = "ss_n40C_1v60"
LAYOUT_OF_RECORD_DECISION = "spec/decision-records/0017-utmi-top-layout-of-record.md"
CELL_LIBRARY = "sky130_fd_sc_hd"
RECORDS_DIR = FLOW_DIR / EXPERIMENT / "records"
ARTIFACTS_DIR = FLOW_DIR / EXPERIMENT / "artifacts"
BUILD_ROOT = run_flow.BUILD_DIR / "utmi-top-postlayout"
LAYOUT_DIR = REPO_ROOT / "layout"
VERIFICATION_DIR = REPO_ROOT / "verification"
SUMMARY_SCHEMA = "usb2phy.flow.postlayout-run-summary/1"
DEFAULT_KLT = (
    'uvx --from "klayout-tools[functional-verification]==0.10.0" --with cocotb==2.1.0 klt'
)

EXTRACT_REQUEST = FLOW_DIR / "request-extract-parasitics-usb_utmi_top.json"
STA_REQUEST = FLOW_DIR / "request-sta-sdf-usb_utmi_top.json"
FV_TEMPLATE = FLOW_DIR / EXPERIMENT / "postlayout-fv-request.template.json"
TESTBENCH = VERIFICATION_DIR / "test_usb_utmi_top.py"
TESTBENCH_MODULE = "test_usb_utmi_top"

STAGED_INPUTS = {
    "gds": (f"{TOP}.gds", LAYOUT_DIR / f"{TOP}.gds"),
    "def": (f"{TOP}.def", LAYOUT_DIR / f"{TOP}.def"),
    "asbuilt": (f"{TOP}.asbuilt.v", LAYOUT_DIR / f"{TOP}.asbuilt.v"),
}
COMMITTED_OUTPUTS = {"spef": f"{TOP}.spef", "sdf": f"{TOP}.sdf"}

STAGE_ORDER = [
    "parasitics_extract",
    "sta_sdf",
    "functional_verification_full_suite",
    "functional_verification",
]
REPORT_NAMES = {
    "parasitics_extract": "extract-parasitics-report.json",
    "sta_sdf": "sta-sdf-report.json",
    "functional_verification_full_suite": "functional-verification-full-suite-report.json",
    "functional_verification": "functional-verification-report.json",
}
REQUEST_NAMES = {
    "parasitics_extract": "invocation-extract-parasitics.json",
    "sta_sdf": "request-sta-sdf.json",
    "functional_verification_full_suite": "request-postlayout-fv-full-suite.json",
    "functional_verification": "request-postlayout-fv.json",
}
CITED_ARTIFACT = REPORT_NAMES["functional_verification"]

CLOCK_DOMAINS = [
    {"port": "clk_144", "period_ns": 6.944},
    {"port": "clk_utmi", "period_ns": 33.333},
]

WHITEBOX_TESTS: dict[str, dict] = {
    "test_control_input_synchronizer_depth_is_two": {
        "reads": ["term_select_144", "xcvr_select_144", "suspendm_144", "opmode_144"],
        "assert": "each 30 -> 144 MHz control crossing is a 2-flop synchronizer",
    },
    "test_txvalid_lags_dataout_by_the_skew_guard_flop": {
        "reads": ["txvalid_144", "dataout_144"],
        "assert": "TxValid lags DataOut by the skew-guard flop (depth 3 against 2)",
    },
}

SUBSET_JUSTIFICATION = (
    "One delay corner (tt_025C_1v80) on the committed layout of record: "
    "flow/run_physical_utmi_top.py copies the ss_n40C_1v60 build's DEF, GDS and "
    "as-built netlist into layout/ and leaves every other corner's rebuild in "
    "gitignored scratch (decision record 0017, layout/README.md). The parasitics, "
    "the SDF and the annotated regression are derived from that one committed "
    "stream at tt_025C_1v80, the delay corner the ruling kept. A second delay "
    "corner would re-run these stages on the same stream at another liberty deck; "
    "this record therefore establishes a post-layout functional claim at exactly "
    "one corner and none at the other five."
)

NO_TIMING_CLAIM = (
    "This record makes no timing-closure claim. The SDF-producing `klt sta` "
    "session's own numbers are quoted under stages.sta_sdf because it is the "
    "session that wrote the SDF, not because this stage gates on them: the "
    "timing evidence of record is the six-corner `physical` record this run "
    "consumed, and item 5 (digital) stays uncited there."
)

SDF_DATE_NOTE = (
    "OpenSTA stamps a `(DATE ...)` line into the SDF header, so two runs of "
    "this driver write different SDF bytes (klt sta docs, `sdf.content_hash`); "
    "the committed file is the one the cited regression annotated, bound by "
    "sha256 in the `klt sta` envelope (`sdf.content_hash`) and in the "
    "functional-verification envelope (`provenance.sdf_sha256`, "
    "`environment.sdf.file.sha256`). The SPEF is byte-reproducible (its "
    "`*DATE` is a fixed placeholder)."
)

CELL_LIBRARY_NOTE = (
    "The sky130_fd_sc_hd Verilog models are compiled WITHOUT the FUNCTIONAL "
    "define, so each cell carries its `specify` block -- the zero-delay timing "
    "branch the SDF's IOPATH entries annotate. klt rejects `options.sdf` "
    "together with FUNCTIONAL. As for every as-built netlist from OpenROAD's "
    "write_verilog, the cell instances connect no VPWR/VGND, so the library is "
    "compiled without USE_POWER_PINS; the supply evidence is the physical "
    "record's LVS power connectivity and ERC read, not this simulation."
)

PDK_SOURCES_NOTE = (
    "Resolved from the host's PDK install, not committed to this repo -- "
    "PDK-external files, cited by content hash both here and in the "
    "functional-verification envelope's environment.sources, never under "
    "provenance.inputs (which is reserved for files this repo's freshness "
    "check can re-hash)."
)

TESTBENCH_NOTE = (
    "Unmodified: the same verification/test_usb_utmi_top.py the pre-layout "
    "RTL run (verification/request-usb-utmi_top.json) uses, re-targeted at "
    "the as-built gate-level netlist only."
)

WHY_NOT_SPICE = (
    "klt functional-verification runs Verilog sources through Icarus; it has "
    "no SPICE-simulator path, so it cannot execute layout/usb_utmi_top."
    "extracted.spice. layout/usb_utmi_top.asbuilt.v is the practical, "
    "tool-available stand-in: the physical record's LVS stage proved it "
    "structurally equivalent to the extracted netlist (status: match), so "
    "exercising it with back-annotated post-route delays is a post-layout "
    "re-verification chained through LVS's own equivalence proof."
)

SELECTION_RULE = (
    "Every test in the module except the declared white-box tests, derived from "
    "the full-suite envelope (classify_full_suite), never hand-listed."
)

CDC_DISCLOSURE_NOTE = (
    "What the annotated run cannot exercise, each item measured from the "
    "cited envelope unless stated: (1) Icarus implements SDF delay annotation "
    "but no TIMINGCHECK section, so setup/hold/recovery/removal limits are "
    "never checked in simulation -- every TIMINGCHECK block is dropped and "
    "counted under sdf.dropped.timingcheck; the timing evidence remains the "
    "`klt sta` runs. (2) Zero-delay INTERCONNECT entries Icarus cannot insert "
    "are removed before annotation and counted by class "
    "(zero_delay_alias_port_interconnect, zero_delay_bus_port_source_"
    "interconnect, zero_delay_internal_bus_net_interconnect); each modelled "
    "no delay at any corner, so no delay was lost. (3) The two white-box "
    "synchronizer-depth tests (testcase_selection.excluded) read RTL-internal "
    "nets that synthesis renamed; they raise AttributeError on the as-built "
    "netlist and are not part of the cited run -- the CDC structure they pin "
    "is an RTL property, verified pre-layout, not re-verified here. The "
    "crossing's functional behaviour IS exercised: every loopback, TX-only "
    "and RX-only test drives bytes through both domains and the Gray-coded "
    "FIFO under annotated delays. (4) One corner only: the annotated delays "
    "are tt_025C_1v80, so no PVT extremum is simulated. (5) Both domains "
    "have a synthesized clock tree (`klt place-and-route` is given clk_144 "
    "and clk_utmi, see the physical record's clock_roots); the delays "
    "annotated on each tree are this one corner's, and the simulation checks "
    "no skew or insertion limit on either."
)

# #959: a run that files an upstream gap lists it here; no fixed list of closed
# issues is copied into every record.
TOOL_GAPS: list[str] = []

NO_CLAIMS = {
    "timing_closure": False,
    "signoff": False,
    "note": (
        "Evidence only. Read the record's per-stage verdicts; "
        "`claims.post_layout_functional` is true exactly when the cited "
        "functional-verification envelope passed with SDF annotated."
    ),
}

Runner = Callable[[list, Path, dict], dict]


class StageError(run_flow.StageError):
    """A stage failure of this driver; distinct so tests can target it."""


class SuiteDrift(StageError):
    """The testbench no longer matches the declared white-box exclusion list."""


# ---------------------------------------------------------------------------
# Pure request resolution and envelope reading (unit tested)
# ---------------------------------------------------------------------------
def resolve_extract_parasitics(template: Path, gds_path: str, def_path: str) -> dict:
    """The parasitics extraction request: the template with the staged GDS and DEF.

    Pure, like `run_flow.resolve_extract`: the committed template names the
    committed GDS/DEF for provenance; the driver substitutes the staged copies
    it hashes against them, so klt runs with every input inside the work
    directory the openroad container wrapper bind-mounts. `spef` stays
    relative, as committed: klt resolves it against the directory of the
    request document, which the driver saves in the work directory.
    """
    request = run_flow.load_json(template)
    request["file"] = gds_path
    request["def_net_connections"] = def_path
    request["def_pins"] = def_path
    return request


def resolve_sta_sdf(template: Path, corner: str, def_path: str, spef_path: str) -> dict:
    """The SDF-producing STA request: the template with three chained values.

    Pure, like `run_flow.resolve_sta`: a fresh copy of the committed template
    with `pdk.corner` and the two stage inputs substituted. The two-clock
    constraints and `sdf: true` pass through exactly as committed.
    """
    request = run_flow.load_json(template)
    request["pdk"]["corner"] = corner
    request["def"] = def_path
    request["spef"] = spef_path
    return request


def resolve_fv_request(
    template: Path,
    *,
    pdk_verilog: Path,
    netlist: Path,
    sdf: Path,
    testcase: list[str] | None,
) -> dict:
    """The functional-verification request from the committed template.

    `testcase` is `None` for the full suite and the selected list for the
    cited run. The template's `testcase` is always overwritten, never merged,
    so a stale template can never widen or narrow a run by accident.
    """
    request = run_flow.load_json(template)
    if "FUNCTIONAL" in ((request.get("options") or {}).get("defines") or {}):
        raise StageError("the post-layout FV template must not define FUNCTIONAL alongside options.sdf")
    request["sources"] = [
        str(pdk_verilog / "primitives.v"),
        str(pdk_verilog / f"{CELL_LIBRARY}.v"),
        str(netlist),
    ]
    request["testbench"]["testcase"] = testcase
    request["options"]["sdf"]["file"] = str(sdf)
    return request


def classify_full_suite(report: dict) -> dict:
    """Which tests the cited run selects, derived from the full-suite envelope.

    Returns `{"selected": [...], "excluded": [...], "test_count": n}`. Raises
    `SuiteDrift` when the envelope does not have the shape the exclusion list
    declares: a declared white-box test absent from the suite, one that
    passed, or one that failed with anything but AttributeError naming an
    internal net it is declared to read -- or any other test failing. The
    cited suite is computed here and never hand-listed, so a test added to
    the module is cited by default and only an explicitly declared, measured
    white-box failure leaves it out.
    """
    tests = [t for t in (report.get("tests") or []) if isinstance(t, dict)]
    by_name = {t.get("name"): t for t in tests}
    problems: list[str] = []
    excluded: list[dict] = []
    selected: list[str] = []
    missing = sorted(set(WHITEBOX_TESTS) - set(by_name))
    if missing:
        problems.append(f"declared white-box test(s) not in the suite: {missing}")
    for name, declared in WHITEBOX_TESTS.items():
        test = by_name.get(name)
        if test is None:
            continue
        message = str(test.get("error_message") or "")
        if test.get("status") == "passed":
            problems.append(f"{name} is declared white-box but passed on the as-built netlist")
        elif test.get("error_type") != "AttributeError" or not any(
            f"child object named {net}" in message for net in declared["reads"]
        ):
            problems.append(
                f"{name} is declared white-box but failed as {test.get('error_type')}: "
                f"{message[:160]!r}, not AttributeError on {declared['reads']}"
            )
        else:
            excluded.append(
                {
                    "name": name,
                    "reads": list(declared["reads"]),
                    "assert": declared["assert"],
                    "error_type": test.get("error_type"),
                    "error_message": message,
                }
            )
    for name, test in by_name.items():
        if name in WHITEBOX_TESTS:
            continue
        if test.get("status") != "passed":
            problems.append(f"{name} failed on the as-built netlist ({test.get('error_type')})")
        else:
            selected.append(name)
    if problems:
        raise SuiteDrift(
            "the full-suite run does not match the declared white-box exclusion list: "
            + "; ".join(problems)
        )
    return {"selected": selected, "excluded": excluded, "test_count": len(tests)}


_INSTANCE_RE = re.compile(
    r"^\s*(sky130_fd_sc_hd__\w+)\s+(\\[^\s(]+|[^\s(\\]+)\s*\((.*?)\);", re.M | re.S
)
_PIN_RE = re.compile(r"\.(\w+)\(([^()]*)\)")
_SDF_INSTANCE_RE = re.compile(r"\(INSTANCE\s+\\?([^\s)]+)")
_CLOCK_TREE_CELL_RE = re.compile(r"sky130_fd_sc_hd__(clk)?(buf|inv)_")
CLOCK_PORTS = ("clk_144", "clk_utmi")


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
    by construction and is listed, not hidden. Raises `StageError` for a flop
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
                raise StageError(
                    f"clock net {net!r} of flop {name!r} has {len(chain)} clock-tree "
                    "driver(s); cannot attribute the register to a clock domain"
                )
            driver_cell, driver_pins = by_name[chain[0]]
            if not _CLOCK_TREE_CELL_RE.search(driver_cell):
                raise StageError(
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


def fv_counts(report: dict) -> dict:
    tests = [t for t in (report.get("tests") or []) if isinstance(t, dict)]
    return {
        "status": report.get("status"),
        "test_count": report.get("test_count"),
        "passed_count": report.get("passed_count"),
        "failed_count": report.get("failed_count"),
        "skipped_count": report.get("skipped_count"),
        "failing_tests": [
            {
                "name": t.get("name"),
                "error_type": t.get("error_type"),
                "error_message": t.get("error_message"),
            }
            for t in tests
            if t.get("status") != "passed"
        ],
    }


def sdf_is_annotated(report: dict) -> bool:
    return ((report.get("environment") or {}).get("sdf") or {}).get("annotated") is True


def dropped_counts(report: dict) -> dict:
    dropped = ((report.get("environment") or {}).get("sdf") or {}).get("dropped") or {}
    return {name: int(block.get("count") or 0) for name, block in sorted(dropped.items())}


def test_names(report: dict) -> list[str]:
    return [t.get("name") for t in (report.get("tests") or []) if isinstance(t, dict)]


def gate_findings(results: dict, classification: dict | None) -> list[str]:
    """Apply the stage gates to whatever envelopes exist."""
    findings: list[str] = []
    extract = results.get("parasitics_extract")
    if extract is not None and extract.get("status") != "extracted":
        findings.append(f"parasitics extraction status is {extract.get('status')!r}, not 'extracted'")
    sta = results.get("sta_sdf")
    if sta is not None:
        if sta.get("status") != "ok":
            findings.append(f"SDF-producing STA session status is {sta.get('status')!r}")
        annotation = sta.get("spef_annotation") or {}
        if annotation.get("annotation_complete") is not True:
            findings.append(
                "the SPEF did not annotate every design net "
                f"({annotation.get('design_nets_annotated')}/{annotation.get('design_nets_total')})"
            )
        clocks = {c.get("port") for c in ((sta.get("clock_targets") or {}).get("clocks") or [])}
        if clocks != {d["port"] for d in CLOCK_DOMAINS}:
            findings.append(
                f"the SDF-producing session did not constrain both clock domains: {sorted(clocks)}"
            )
    full = results.get("functional_verification_full_suite")
    if full is not None and not sdf_is_annotated(full):
        findings.append("the full-suite run was not SDF-annotated")
    fv = results.get("functional_verification")
    if fv is not None:
        if not sdf_is_annotated(fv):
            findings.append("the cited run was not SDF-annotated (environment.sdf.annotated is not true)")
        if fv.get("status") != "pass" or fv.get("failed_count") != 0 or not fv.get("passed_count"):
            findings.append(
                f"the cited regression did not pass ({fv.get('status')}, "
                f"{fv.get('passed_count')}/{fv.get('test_count')})"
            )
        if classification is not None and sorted(test_names(fv)) != sorted(classification["selected"]):
            findings.append("the cited run's tests are not exactly the selected suite")
    return findings


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------
def layout_key(committed: Path) -> str:
    """The declared repository-relative path of a layout input, its digest key.

    Symlinks are deliberately not followed (`run_flow.rel_to_repo` does): an
    input replaced by an alias of another must still be checked against its own
    digest.
    """
    return committed.relative_to(REPO_ROOT).as_posix()


def stage_inputs(work: Path, layout_digests: dict[str, str]) -> dict[str, Path]:
    """Copy the committed layout artifacts into the work directory, hash-checked.

    The openroad container wrapper bind-mounts only `$PWD`, and `klt sta`
    runs it with the request's directory as `$PWD`, so the DEF must live in
    the work directory; the GDS and netlist are staged beside it so every
    stage reads bytes the driver has verified against `layout_digests`, the
    digests preflight checked against the latest physical record. The source
    files are not read again for that comparison, so a layout substituted
    since preflight is refused.
    """
    staged: dict[str, Path] = {}
    work.mkdir(parents=True, exist_ok=True)
    for _key, (name, committed) in STAGED_INPUTS.items():
        if not committed.is_file():
            raise StageError(
                f"missing {run_flow.rel_to_repo(committed)} -- run flow/run_physical_utmi_top.py first"
            )
        target = work / name
        shutil.copy2(committed, target)
        rel = layout_key(committed)
        if run_flow.sha256_file(target) != layout_digests.get(rel):
            raise StageError(f"staged {name} differs from the {rel} checked at preflight")
        staged[name] = target
    return staged


def cell_library_sources(pdk_root: str, pdk: str) -> list[Path]:
    verilog_dir = Path(pdk_root) / pdk / "libs.ref" / CELL_LIBRARY / "verilog"
    sources = [verilog_dir / "primitives.v", verilog_dir / f"{CELL_LIBRARY}.v"]
    missing = [str(p) for p in sources if not p.is_file()]
    if missing:
        raise StageError("missing PDK verilog source(s): " + ", ".join(missing))
    return sources


def fv_run(request: dict, env: dict, runner: Runner, klt_cmd: list[str] | None) -> dict:
    """Run `klt functional-verification` with an inline request from verification/.

    Inline JSON, as `flow/postlayout_verify_utmi_stub.py` does: `request_dir`
    for it is `os.getcwd()`, so the testbench module, `monitors` and the
    `usbfs` package resolve next to the committed suite without a
    `search_path` override, and klt's scratch lands under the gitignored
    `verification/.klt/`. klt exits 3 on a failing regression; `run_klt`
    accepts that as a verdict envelope.
    """
    return runner(
        ["functional-verification", json.dumps(request)], VERIFICATION_DIR, env, klt_cmd
    )


def run_stages(
    env: dict,
    work: Path,
    layout_digests: dict[str, str],
    runner: Runner = run_flow.run_klt,
    klt_cmd: list[str] | None = None,
) -> tuple[dict, dict[str, dict]]:
    """Run the stages; always writes summary.json, even on failure.

    `layout_digests` are the preflight layout digests the staged copies must match.

    Returns the summary and the envelopes its gate findings were computed
    from. The reports written under `work` are inspection copies.
    """
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    results: dict[str, dict] = {}
    requests: dict[str, object] = {}
    stage_status = {s: "not_run" for s in STAGE_ORDER}
    classification: dict | None = None
    coverage: dict | None = None
    error: str | None = None
    failed_stage: str | None = None
    produced: dict[str, str] = {}
    current: str | None = None
    launched: set[str] = set()
    pdk = env.get("PDK", "sky130A")
    pdk_root: str | None = None
    try:
        pdk_root = run_flow.resolve_pdk_root(env)
        if not pdk_root:
            raise StageError("could not resolve a PDK root (klt pdk find failed)")
        staged = stage_inputs(work, layout_digests)
        cell_sources = cell_library_sources(pdk_root, pdk)

        current = "parasitics_extract"
        launched.add(current)
        extract_request = resolve_extract_parasitics(
            EXTRACT_REQUEST, str(staged[f"{TOP}.gds"]), str(staged[f"{TOP}.def"])
        )
        run_flow.write_json(work / REQUEST_NAMES[current], extract_request)
        requests[current] = extract_request
        results[current] = runner(["extract", REQUEST_NAMES[current]], work, env, klt_cmd)
        spef = (work / extract_request["spef"]).resolve()
        if not spef.is_file():
            raise StageError(f"extraction reported success but wrote no SPEF at {spef}")
        produced["spef"] = str(spef)
        stage_status[current] = "ran"

        current = "sta_sdf"
        launched.add(current)
        sta_request = resolve_sta_sdf(STA_REQUEST, CORNER, str(staged[f"{TOP}.def"]), str(spef))
        run_flow.write_json(work / REQUEST_NAMES[current], sta_request)
        requests[current] = sta_request
        results[current] = runner(["sta", REQUEST_NAMES[current]], work, env, klt_cmd)
        sdf_record = results[current].get("sdf")
        sdf = run_flow.envelope_path(
            sdf_record.get("path") if isinstance(sdf_record, dict) else sdf_record, "sta.sdf"
        )
        if not Path(sdf).is_file():
            raise StageError(f"`klt sta` reported an SDF at {sdf} but no such file exists")
        produced["sdf"] = sdf
        stage_status[current] = "ran"

        current = "functional_verification_full_suite"
        launched.add(current)
        full_request = resolve_fv_request(
            FV_TEMPLATE, pdk_verilog=cell_sources[0].parent, netlist=staged[f"{TOP}.asbuilt.v"],
            sdf=Path(sdf), testcase=None,
        )
        requests[current] = full_request
        results[current] = fv_run(full_request, env, runner, klt_cmd)
        stage_status[current] = "ran"

        current = "functional_verification"
        classification = classify_full_suite(results["functional_verification_full_suite"])
        launched.add(current)
        fv_request = resolve_fv_request(
            FV_TEMPLATE, pdk_verilog=cell_sources[0].parent, netlist=staged[f"{TOP}.asbuilt.v"],
            sdf=Path(sdf), testcase=classification["selected"],
        )
        requests[current] = fv_request
        results[current] = fv_run(fv_request, env, runner, klt_cmd)
        stage_status[current] = "ran"
        coverage = clock_domain_coverage(
            staged[f"{TOP}.asbuilt.v"].read_text(encoding="utf-8"), Path(sdf).read_text(encoding="utf-8")
        )
        current = None
    except run_flow.StageError as exc:
        error = str(exc)
        failed_stage = current
        if current is not None and current in launched and stage_status[current] == "not_run":
            stage_status[current] = "failed"
    findings = gate_findings(results, classification)
    if error:
        findings.append(f"stage failure at {failed_stage or 'setup'}: {error}")
    summary = {
        "schema": SUMMARY_SCHEMA,
        "experiment": EXPERIMENT,
        "top": TOP,
        "corner": CORNER,
        "created_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_revision": run_flow.git_revision(),
        "stage_status": stage_status,
        "requests": requests,
        "paths": produced,
        "environment": {"pdk": pdk, "pdk_root": pdk_root},
        "classification": classification,
        "clock_domain_coverage": coverage,
        "gate_findings": findings,
        "stage_error": error,
        "failed_stage": failed_stage,
        "claims": dict(NO_CLAIMS),
    }
    for stage, envelope in results.items():
        run_flow.write_json(work / REPORT_NAMES[stage], envelope)
    run_flow.write_json(work / "summary.json", summary)
    return summary, results


# ---------------------------------------------------------------------------
# Record writing
# ---------------------------------------------------------------------------
def layout_hashes() -> dict[str, str]:
    return {
        layout_key(committed): run_flow.sha256_file(committed)
        for _name, committed in STAGED_INPUTS.values()
        if committed.is_file()
    }


def physical_record_for_layout(records_dir: Path, artifacts: dict[str, str]) -> str:
    """The latest layout-of-record `physical` record, checked to be the one that wrote the layout.

    Binds this stage to the committed layout: each staged input's hash must be
    the hash the physical record's `provenance.artifacts` recorded, so a P&R
    re-run that replaced `layout/usb_utmi_top.*` makes this driver refuse
    until the record names the new producing run. That record is the
    `ss_n40C_1v60` corner's (decision record 0017), whichever corner this
    stage's delays are derived at.
    """
    latest = latest_record_of_kind(records_dir, LAYOUT_OF_RECORD_CORNER, "physical")
    if latest is None:
        raise StageError(
            f"no physical record of {LAYOUT_OF_RECORD_CORNER} under {run_flow.rel_to_repo(records_dir)}"
        )
    recorded = {
        entry.get("path"): entry.get("content_hash")
        for entry in (read_record_meta(records_dir / f"{latest}.md").get("provenance") or {}).get(
            "artifacts", []
        )
    }
    for rel, digest in artifacts.items():
        if recorded.get(rel) != digest:
            raise StageError(
                f"{rel} hashes to {digest} but the latest physical record {latest} wrote "
                f"{recorded.get(rel)} -- re-run flow/run_physical_utmi_top.py first"
            )
    return latest


def rtl_sources() -> list[str]:
    return sorted(run_flow.rel_to_repo(p) for p in (REPO_ROOT / "rtl").glob("usb_*.v"))


def input_paths() -> list[Path]:
    """The files a post-layout record hashes into `provenance.inputs`.

    This driver's own source is deliberately not among them (#867, operator
    ruling of 2026-12-22): a record names the revision that minted it in
    `git_revision`, and the lint re-derives every verdict from the committed
    envelopes, so hashing the minting script bought only forced re-runs.
    """
    paths = [committed for _name, committed in STAGED_INPUTS.values()]
    paths += [
        EXTRACT_REQUEST,
        STA_REQUEST,
        FV_TEMPLATE,
        TESTBENCH,
        VERIFICATION_DIR / "monitors.py",
        FLOW_DIR / "corners.json",
    ]
    paths += sorted((VERIFICATION_DIR / "usbfs").glob("*.py"))
    return paths


def record_input_hashes(layout_digests: dict[str, str]) -> dict[str, str]:
    """Collect provenance inputs before writing any of the record's outputs."""
    required_inputs = {committed for _name, committed in STAGED_INPUTS.values()}
    inputs = {}
    for path in input_paths():
        required = path in required_inputs
        rel = layout_key(path) if required else run_flow.rel_to_repo(path)
        if required:
            if not path.is_file():
                raise StageError(f"missing required layout input {rel}")
            if rel not in layout_digests:
                raise StageError(f"required layout input {rel} was not verified")
            inputs[rel] = layout_digests[rel]
        elif path.exists():
            inputs[rel] = run_flow.sha256_file(path)
    return inputs


def _as_sha256(value) -> str | None:
    if value is None:
        return None
    return "sha256:" + str(value).removeprefix("sha256:")


def classify_extract_warnings(warnings: list) -> dict[str, int]:
    """Count the extraction's warnings by the mechanism each one reports.

    Pure. klt returns free-text warnings; the classes below are the ones this
    stage's committed runs produce, so a record can say what its warnings are
    instead of quoting 69 strings. Anything unrecognised lands in `other` and
    is still counted.
    """
    counts: dict[str, int] = {}
    for warning in warnings:
        text = str(warning)
        if "substrate-formed device body" in text:
            key = "abstract_cell_without_substrate_tie_label"
        elif "--abstract-cells" in text and "onto the same net" in text:
            key = "abstract_cell_pins_tied_on_one_net"
        elif text.startswith("kept ") and "--def-pins" in text:
            key = "def_pins_kept_internal"
        elif "join no extracted net" in text:
            key = "dead_metal"
        elif "connectivity graph" in text:
            key = "layers_outside_deck"
        elif text.startswith("--spef:"):
            key = "spef_omitted_nets_unknown_to_def"
        elif "hierarchical names containing" in text and "renamed with" in text:
            key = "hierarchical_net_names_renamed"
        else:
            key = "other"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def extract_stage(envelope: dict, request: dict, spef_rel: str, spef_sha256: str) -> dict:
    parasitics = envelope.get("parasitics") or {}
    provenance = envelope.get("provenance") or {}
    deck = provenance.get("deck") or {}
    warnings = envelope.get("warnings") or []
    categories = classify_extract_warnings(warnings)
    return {
        "status": envelope.get("status"),
        "deck": {
            "name": deck.get("name"),
            "content_hash": deck.get("content_hash"),
            "parasitic_corner": (deck.get("options") or {}).get("parasitic_corner"),
        },
        "input_content_hash": (provenance.get("input") or {}).get("content_hash"),
        "spef": {
            "path": spef_rel,
            "sha256": spef_sha256,
            "produced_path": envelope.get("spef_path") if isinstance(envelope.get("spef_path"), str) else None,
        },
        "net_count": envelope.get("net_count"),
        "pin_count": envelope.get("pin_count"),
        "r_count": parasitics.get("r_count"),
        "c_count": parasitics.get("c_count"),
        "cc_count": parasitics.get("cc_count"),
        "integrity": {
            key: (parasitics.get("integrity") or {}).get(key)
            for key in ("nets_checked", "nets_with_findings", "open_nets", "short_candidates")
        },
        "report_shape": parasitics.get("report_shape"),
        "klt_version": provenance.get("klt_version"),
        "klayout_version": provenance.get("klayout_version"),
        "klayout_version_mismatch": provenance.get("klayout_version_mismatch"),
        "request": request,
        "warnings": {"count": len(warnings), "categories": categories},
        "note": (
            "Real per-net lumped RC (one series R and one ground C per net, plus "
            "vertical-overlap coupling) of the committed routed stream at the deck's "
            "default parasitic corner, written as SPEF for the SDF-producing session. "
            "The warning classes: abstract_cell_without_substrate_tie_label is the "
            "deck's per-cell notice for an abstracted standard cell that draws an "
            "untapped NMOS body with no in-cell tie label (it concerns a transistor-"
            "level compare of those cells, not the cell-level black-box extraction "
            "this stage runs); abstract_cell_pins_tied_on_one_net is VPB and VPWR "
            "declared separately on every cell and tied to VPWR by design; "
            "def_pins_kept_internal is the --def-pins demotion doing its job; "
            "dead_metal is filler and artwork no via lands on; layers_outside_deck "
            "are label and pin layers no rule of the connectivity graph references; "
            "spef_omitted_nets_unknown_to_def are SPEF blocks for nets the DEF does "
            "not name (floating cell outputs such as the CTS dummy loads), which "
            "OpenSTA would reject and attach to no driver; "
            "hierarchical_net_names_renamed are nets named inside a generate block, "
            "whose '.' ngspice reads as its own hierarchy separator, written with "
            "'_' so that every node keeps an addressable name."
        ),
    }


def _produced_path(record) -> str | None:
    """The repo-relative path string of a `{path, scope}` envelope (or a plain string)."""
    if isinstance(record, dict):
        record = record.get("path")
    return record if isinstance(record, str) else None


def sta_stage(envelope: dict, request: dict, sdf_rel: str, spef_rel: str) -> dict:
    annotation = dict(envelope.get("spef_annotation") or {})
    completeness = envelope.get("constraint_completeness") or {}
    sdf_record = envelope.get("sdf") or {}
    return {
        "status": envelope.get("status"),
        "engine": envelope.get("engine"),
        "engine_version": envelope.get("engine_version"),
        "liberty_deck": (envelope.get("provenance") or {}).get("deck"),
        "geometry_source": envelope.get("geometry_source"),
        "constraints": request.get("constraints"),
        "clock_targets": envelope.get("clock_targets"),
        "timing_status": envelope.get("timing_status"),
        "parasitics_source": (envelope.get("electrical_checks") or {}).get("parasitics_source"),
        "spef": {"path": spef_rel, "sha256": _as_sha256(envelope.get("spef_content_hash"))},
        "sdf": {
            "path": sdf_rel,
            "sha256": sdf_record.get("content_hash"),
            "produced_path": _produced_path(sdf_record),
            "date_stamped": True,
        },
        "spef_annotation": {
            key: annotation.get(key)
            for key in (
                "nets_annotated",
                "nets_total",
                "design_nets_annotated",
                "design_nets_total",
                "annotation_complete",
                "annotation_warning",
                "reader_warning_count",
                "unannotated_driver_count",
                "partially_unannotated_driver_count",
                "floating_driver_count",
                "delay_changed",
            )
        },
        "worst_slack_ns": envelope.get("worst_slack_ns"),
        "total_negative_slack_ns": envelope.get("total_negative_slack_ns"),
        "worst_hold_slack_ns": envelope.get("worst_hold_slack_ns"),
        "total_negative_hold_slack_ns": envelope.get("total_negative_hold_slack_ns"),
        "setup_violation_count": envelope.get("setup_violation_count"),
        "hold_violation_count": envelope.get("hold_violation_count"),
        "constraint_completeness": {
            "status": completeness.get("status"),
            "unconstrained_endpoints": (completeness.get("unconstrained_endpoints") or {}).get("count"),
            "unclocked_registers": (completeness.get("unclocked_registers") or {}).get("count"),
        },
        "role": (
            "The session that wrote the SDF, with both clock domains declared in "
            "asynchronous groups and the extracted SPEF read before write_sdf. Its "
            "numbers are quoted, not gated; this record makes no timing claim."
        ),
        "note": NO_TIMING_CLAIM,
    }


def fv_stage(
    envelope: dict,
    request: dict,
    *,
    cell_sources: list[Path],
    netlist_rel: str,
    sdf_rel: str,
    artifact_rel: str,
    role: str,
    pdk: str,
) -> dict:
    environment = envelope.get("environment") or {}
    sdf = environment.get("sdf") or {}
    sources = [entry for entry in (environment.get("sources") or []) if isinstance(entry, dict)]
    dut_entry = next(
        (
            entry
            for entry in sources
            if isinstance(entry.get("path"), str) and Path(entry["path"]).name == f"{TOP}.asbuilt.v"
        ),
        {},
    )
    external = [entry.get("sha256") for entry in sources if entry.get("path") is None]
    provenance = envelope.get("provenance") or {}
    testbench = request.get("testbench") or {}
    testcase = testbench.get("testcase")
    return {
        **fv_counts(envelope),
        "engine": envelope.get("engine"),
        "engine_version": environment.get("engine_version"),
        "cocotb_version": environment.get("cocotb_version"),
        "hdl_toplevel": envelope.get("hdl_toplevel"),
        "testbench": {
            "module": testbench.get("module"),
            "source": run_flow.rel_to_repo(TESTBENCH),
            "testcase_count": None if testcase is None else len(testcase),
            "note": TESTBENCH_NOTE,
        },
        "random_seed": (request.get("options") or {}).get("random_seed"),
        "sdf": {
            "annotated": sdf.get("annotated"),
            "file": {
                "path": sdf_rel,
                "produced_path": _produced_path(sdf.get("file")),
                "sha256": _as_sha256(provenance.get("sdf_sha256")),
            },
            "corner": sdf.get("corner"),
            "entries": sdf.get("entries"),
            "partial": sdf.get("partial"),
            "dropped": dropped_counts(envelope),
            "timescale": sdf.get("timescale"),
            "time_unit": sdf.get("time_unit"),
        },
        "design_under_test": {
            "path": netlist_rel,
            "sha256": dut_entry.get("sha256"),
            "simulated_path": dut_entry.get("path"),
            "role": (
                "as-built post-route gate-level netlist (the DUT; the LVS reference of the "
                "physical record). The envelope's environment.sources names the staged copy "
                "in flow/build/, hash-checked byte for byte against the committed file"
            ),
            "why_not_the_extracted_spice_netlist": WHY_NOT_SPICE,
        },
        "cell_library": {
            "name": CELL_LIBRARY,
            "pdk": pdk,
            "model": "timing (specify-block) branch: no FUNCTIONAL define, no USE_POWER_PINS",
            "power_pins_modeled": False,
            "sources": {
                source.name: (external[i] if i < len(external) else None)
                for i, source in enumerate(cell_sources)
            },
            "sources_note": PDK_SOURCES_NOTE,
        },
        "source_pin": (provenance.get("input") or {}).get("content_hash"),
        "request_sha256": provenance.get("request_sha256"),
        "cell_library_note": CELL_LIBRARY_NOTE,
        "role": role,
        "raw_envelope_artifact": artifact_rel,
    }


def build_record_meta(
    *,
    summary: dict,
    results: dict,
    cell_sources: list[Path],
    artifacts: list[dict],
    corners_cfg: dict,
    pdk: str,
    supersedes: str | None,
    physical_record: str,
    sdf_rel: str,
    spef_rel: str,
    input_hashes: dict[str, str],
) -> dict:
    """Assemble metadata from the verified envelopes and collected input digests."""
    requests = summary["requests"]
    classification = summary.get("classification") or {"selected": [], "excluded": [], "test_count": 0}
    netlist_rel = layout_key(STAGED_INPUTS["asbuilt"][1])
    artifact_dir = f"flow/{EXPERIMENT}/artifacts/{summary['record_id']}"
    fv = results["functional_verification"]
    fv_block = fv_stage(
        fv,
        requests["functional_verification"],
        cell_sources=cell_sources,
        netlist_rel=netlist_rel,
        sdf_rel=sdf_rel,
        artifact_rel=f"{artifact_dir}/{CITED_ARTIFACT}",
        pdk=pdk,
        role="The cited run: the port-observable tests under back-annotated post-route delays.",
    )
    fv_block["testcase_selection"] = {
        "rule": SELECTION_RULE,
        "selected_count": len(classification["selected"]),
        "excluded": classification["excluded"],
    }
    fv_block["clock_domain_coverage"] = summary.get("clock_domain_coverage")
    fv_block["cdc_disclosure"] = CDC_DISCLOSURE_NOTE
    full_block = fv_stage(
        results["functional_verification_full_suite"],
        requests["functional_verification_full_suite"],
        cell_sources=cell_sources,
        netlist_rel=netlist_rel,
        sdf_rel=sdf_rel,
        artifact_rel=f"{artifact_dir}/{REPORT_NAMES['functional_verification_full_suite']}",
        pdk=pdk,
        role=(
            "Disclosure, not the cited run: the whole module on the as-built netlist under the "
            "same SDF, recording exactly which tests a gate-level DUT cannot run and how they fail."
        ),
    )
    klt_by_stage = {name: (env.get("provenance") or {}).get("klt_version") for name, env in results.items()}
    passed = fv.get("status") == "pass" and sdf_is_annotated(fv)
    return {
        "schema": run_flow.RECORD_SCHEMA,
        "record_kind": RECORD_KIND_POSTLAYOUT,
        "record_id": summary["record_id"],
        "experiment": EXPERIMENT,
        "corner": CORNER,
        "created_utc": summary["created_utc"],
        "git_revision": summary["git_revision"],
        "supersedes": supersedes,
        "design": {
            "hdl_toplevel": TOP,
            "sources": rtl_sources(),
            "anchors_design_claim": True,
            "what_this_is": (
                "The real UTMI digital top (usb_utmi_top), as built: its committed post-route "
                "gate-level netlist re-verified through the UTMI cocotb suite with back-annotated "
                "post-route delays. This record anchors claims about that as-built "
                "implementation -- whatever its verdicts say."
            ),
            "netlist": {
                "path": netlist_rel,
                "sha256": input_hashes[netlist_rel],
                "role": "the DUT: as-built post-route gate-level netlist (the LVS reference)",
                "physical_record": physical_record,
            },
            "layout": {
                key: {
                    "path": layout_key(committed),
                    "sha256": input_hashes[layout_key(committed)],
                }
                for key in ("gds", "def")
                for _name, committed in [STAGED_INPUTS[key]]
            },
            "layout_of_record": {
                "corner": LAYOUT_OF_RECORD_CORNER,
                "decision_record": LAYOUT_OF_RECORD_DECISION,
                "delay_corner": CORNER,
            },
        },
        "corner_matrix": {
            "committed": list(corners_cfg.get("committed", [])),
            "run": [CORNER],
            "subset_justification": SUBSET_JUSTIFICATION,
            "source": corners_cfg.get("source"),
        },
        "stages": {
            "parasitics_extract": extract_stage(
                results["parasitics_extract"],
                requests["parasitics_extract"],
                spef_rel,
                next(
                    (a["content_hash"] for a in artifacts if a.get("path") == spef_rel), None
                ),
            ),
            "sta_sdf": sta_stage(results["sta_sdf"], requests["sta_sdf"], sdf_rel, spef_rel),
            "functional_verification_full_suite": full_block,
            "functional_verification": fv_block,
        },
        "provenance": {
            "klt_version": (fv.get("provenance") or {}).get("klt_version"),
            "klt_version_note": (
                "klt_version is the cited functional-verification run's; klt_version_by_stage "
                "is authoritative for every stage."
            ),
            "klt_version_by_stage": klt_by_stage,
            "klayout_version": (results["parasitics_extract"].get("provenance") or {}).get("klayout_version"),
            "openroad_version": results["sta_sdf"].get("engine_version"),
            "pdk": (results["sta_sdf"].get("provenance") or {}).get("pdk"),
            "inputs": [{"path": rel, "content_hash": digest} for rel, digest in input_hashes.items()],
            "artifacts": artifacts,
        },
        "tool_gaps": TOOL_GAPS,
        "gate_findings": list(summary["gate_findings"]),
        "sdf_reproducibility": SDF_DATE_NOTE,
        "claims": {**NO_CLAIMS, "post_layout_functional": bool(passed)},
    }


def render_record(meta: dict) -> str:
    s = meta["stages"]
    fv, full, sta, ext = (
        s["functional_verification"],
        s["functional_verification_full_suite"],
        s["sta_sdf"],
        s["parasitics_extract"],
    )
    cov = fv.get("clock_domain_coverage") or {}
    domains = cov.get("clock_domains") or {}
    excluded = (
        "\n".join(
            f"  - `{e['name']}` reads {', '.join(e['reads'])} ({e['assert']}); on the as-built "
            f"netlist: {e['error_type']}: {e['error_message']}"
            for e in fv["testcase_selection"]["excluded"]
        )
        or "  - none"
    )
    dropped = "\n".join(f"  - `{k}`: {v}" for k, v in fv["sdf"]["dropped"].items()) or "  - none"
    unannotated = (
        ", ".join(f"{u['instance']} ({u['cell']})" for u in (cov.get("unannotated_instances") or []))
        or "none"
    )
    failing = (
        "\n".join(
            f"  - `{t['name']}`: {t['error_type']}: {t['error_message']}" for t in full["failing_tests"]
        )
        or "  - none"
    )
    domain_rows = "\n".join(
        f"| `{port}` | {d['registers']} | {d['annotated_registers']} |" for port, d in domains.items()
    )
    completeness = sta["constraint_completeness"] or {}
    artifacts = "\n".join(
        f"- `{a['path']}` `{a['content_hash']}`" for a in meta["provenance"]["artifacts"]
    )
    return f"""<!-- record-meta
{json.dumps(meta, indent=2)}
-->

# {meta['record_id']}

**Post-layout verification record** (`record_kind: `{meta['record_kind']}``) for experiment
`{meta['experiment']}` (`{meta['design']['hdl_toplevel']}`), T1 checklist item 7 (digital).
The UTMI cocotb suite re-run on the committed as-built netlist
`{meta['design']['netlist']['path']}` (`{meta['design']['netlist']['sha256']}`) with
back-annotated post-route delays. `design.anchors_design_claim` is true: this is the real datapath.

## Gate findings

{chr(10).join(f'- {f}' for f in meta['gate_findings']) or '- none: every gate passed'}

## Functional verification — cited run: **{str(fv['status']).upper()}**, SDF annotated **{fv['sdf']['annotated']}**

| Field | Value |
| --- | --- |
| engine / cocotb | `{fv['engine']}` {fv['engine_version']} / cocotb {fv['cocotb_version']} |
| tests | {fv['passed_count']} passed, {fv['failed_count']} failed, {fv['skipped_count']} skipped of {fv['test_count']} |
| SDF | `{fv['sdf']['file']['path']}` `{fv['sdf']['file']['sha256']}`, corner `{fv['sdf']['corner']}`, entries `{fv['sdf']['entries']}`, partial `{fv['sdf']['partial']}`, timescale `{fv['sdf']['timescale']}` |
| source pin | `{fv['source_pin']}` |
| random seed | {fv['random_seed']} |

### Clock-domain coverage of the SDF over the as-built netlist

| Domain | Registers | Annotated |
| --- | --- | --- |
{domain_rows}
| all | {cov.get('registers')} | {sum(d['annotated_registers'] for d in domains.values())} |

Instances with an SDF CELL: {cov.get('annotated_instances')} of {cov.get('instances')}. Without one: {unannotated}.

{cov.get('note')}

### Tests excluded from the cited run (white-box, measured on the full suite)

{excluded}

### SDF entries not applied by Icarus

{dropped}

{fv['cdc_disclosure']}

## Functional verification — full suite (disclosure): **{str(full['status']).upper()}**, SDF annotated **{full['sdf']['annotated']}**

{full['passed_count']} passed, {full['failed_count']} failed, {full['skipped_count']} skipped of {full['test_count']}.

{failing}

## The SDF-producing STA session (quoted, not gated)

- `klt sta` status `{sta['status']}`, engine {sta['engine']} {sta['engine_version']}, deck `{(sta['liberty_deck'] or {}).get('name')}`, geometry `{sta['geometry_source']}`, parasitics `{sta['parasitics_source']}`
- Clocks: `{json.dumps(sta['clock_targets'])}`
- SPEF `{sta['spef']['path']}` `{sta['spef']['sha256']}`; annotated {sta['spef_annotation']['design_nets_annotated']}/{sta['spef_annotation']['design_nets_total']} design nets (`annotation_complete` {sta['spef_annotation']['annotation_complete']}, reader warnings {sta['spef_annotation']['reader_warning_count']})
- SDF `{sta['sdf']['path']}` `{sta['sdf']['sha256']}` (written at `{sta['sdf']['produced_path']}`)
- Setup WNS {sta['worst_slack_ns']} ns, TNS {sta['total_negative_slack_ns']} ns, {sta['setup_violation_count']} violators; hold WNS {sta['worst_hold_slack_ns']} ns, TNS {sta['total_negative_hold_slack_ns']} ns, {sta['hold_violation_count']} violators; timing_status `{sta['timing_status']}`; constraint_completeness `{completeness.get('status')}` ({completeness.get('unconstrained_endpoints')} unconstrained endpoints)

{sta['note']}

## Parasitics extraction

- `klt extract` with `parasitics` set: status `{ext['status']}`, deck `{(ext['deck'] or {}).get('name')}` (`{(ext['deck'] or {}).get('content_hash')}`, parasitic corner `{(ext['deck'] or {}).get('parasitic_corner')}`), klt {ext['klt_version']}, KLayout {ext['klayout_version']} (tested-version mismatch: {ext['klayout_version_mismatch']})
- Input `{ext['input_content_hash']}`; {ext['net_count']} nets, {ext['pin_count']} pins; {ext['r_count']} resistors, {ext['c_count']} capacitors, {ext['cc_count']} coupling capacitors; integrity `{json.dumps(ext['integrity'])}`
- Warnings: {ext['warnings']['count']} (`{json.dumps(ext['warnings']['categories'])}`)

{ext['note']}

## Cell library

{fv['cell_library_note']}

{fv['cell_library']['sources_note']} Sources: `{json.dumps(fv['cell_library']['sources'])}`

## Why the gate-level netlist, not the extracted SPICE

{fv['design_under_test']['why_not_the_extracted_spice_netlist']}

## Corner matrix

- Committed: {', '.join(f'`{c}`' for c in meta['corner_matrix']['committed'])}
- Run: {', '.join(f'`{c}`' for c in meta['corner_matrix']['run'])}
- Subset justification: {meta['corner_matrix']['subset_justification']}

## SDF reproducibility

{meta['sdf_reproducibility']}

## Toolchain provenance

- klt by stage: `{json.dumps(meta['provenance']['klt_version_by_stage'])}`
- KLayout {meta['provenance']['klayout_version']}, OpenROAD {meta['provenance']['openroad_version']}
- PDK: {json.dumps(meta['provenance']['pdk'])}

## Claims

`claims.post_layout_functional` is **{meta['claims']['post_layout_functional']}**; `timing_closure` and `signoff` are false. {meta['claims']['note']}

## Raw evidence

Every resolved request and raw `klt` envelope behind the numbers above is committed
verbatim under `flow/{meta['experiment']}/artifacts/{meta['record_id']}/`.

{artifacts}
"""


def mint_record(summary: dict, results: dict, staged_digests: dict[str, str]) -> Path:
    """Commit the requests, envelopes, SPEF and SDF, then write the record.

    `results` are the envelopes `run_stages` computed the summary's gate
    findings from, so the record and the exit status describe the same run;
    the reports saved under the build directory are inspection copies and are
    never read back.

    Before copying evidence, require the four envelopes, check the layout
    against the latest physical record and against `staged_digests` (what
    the stages ran on), check the produced SPEF and SDF against their
    envelopes, and collect the input digests. Required layout
    files must still exist when collected. Check copies against the verified
    output digests before writing the record and manifest.
    """
    missing = [REPORT_NAMES[s] for s in STAGE_ORDER if s not in results]
    if missing:
        raise StageError(f"the stage run produced no {missing}; nothing to record")
    produced = {key: Path(path) for key, path in summary["paths"].items()}
    for key, path in produced.items():
        if not path.is_file():
            raise StageError(f"produced {key} file {path} is gone; nothing to record")
    layout_digests = layout_hashes()
    physical_record = physical_record_for_layout(RECORDS_DIR, layout_digests)
    # A newer physical record can vouch for bytes the tools never read.
    changed = [
        rel
        for rel in sorted(layout_digests.keys() | staged_digests.keys())
        if layout_digests.get(rel) != staged_digests.get(rel)
    ]
    if changed:
        raise StageError(f"{', '.join(changed)} changed since the stages ran; nothing to record")
    supersedes = latest_record_of_kind(RECORDS_DIR, CORNER, RECORD_KIND_POSTLAYOUT)
    sdf_hash = run_flow.sha256_file(produced["sdf"])
    recorded = ((results["sta_sdf"].get("sdf") or {}).get("content_hash"),) + tuple(
        (env.get("provenance") or {}).get("sdf_sha256") for env in (
            results["functional_verification"], results["functional_verification_full_suite"],
        )
    )
    if any(h != sdf_hash and h != sdf_hash.removeprefix("sha256:") for h in recorded):
        raise StageError(
            f"the produced SDF hashes to {sdf_hash} but an envelope recorded {recorded} -- "
            "the cited regression did not annotate this file"
        )
    spef_hash = run_flow.sha256_file(produced["spef"])
    if results["sta_sdf"].get("spef_content_hash") not in (spef_hash, spef_hash.removeprefix("sha256:")):
        raise StageError(f"the produced SPEF hashes to {spef_hash}, not what `klt sta` read")
    verified = {"spef": spef_hash, "sdf": sdf_hash}
    input_hashes = record_input_hashes(layout_digests)

    record_id = "{stamp}-{sha}-{corner}".format(
        stamp=dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S"),
        sha=summary["git_revision"][:7],
        corner=CORNER,
    )
    summary["record_id"] = record_id
    artifacts_dir = ARTIFACTS_DIR / record_id
    artifacts_dir.mkdir(parents=True, exist_ok=False)
    for stage in STAGE_ORDER:
        run_flow.write_json(artifacts_dir / REPORT_NAMES[stage], results[stage])
        run_flow.write_json(artifacts_dir / REQUEST_NAMES[stage], summary["requests"][stage])
    committed = {}
    for key, name in COMMITTED_OUTPUTS.items():
        shutil.copy2(produced[key], LAYOUT_DIR / name)
        copied = run_flow.sha256_file(LAYOUT_DIR / name)
        if copied != verified[key]:
            raise StageError(
                f"committed copy {name} differs from the produced file the envelopes hashed: "
                f"{copied} != {verified[key]}"
            )
        committed[f"layout/{name}"] = verified[key]
    artifacts = [
        {"path": run_flow.rel_to_repo(p), "content_hash": run_flow.sha256_file(p)}
        for p in sorted(artifacts_dir.iterdir())
        if p.is_file()
    ] + [{"path": rel, "content_hash": digest} for rel, digest in committed.items()]
    pdk = summary["environment"]["pdk"]
    meta = build_record_meta(
        summary=summary,
        results=results,
        cell_sources=cell_library_sources(summary["environment"]["pdk_root"], pdk),
        artifacts=artifacts,
        corners_cfg=run_flow.load_json(FLOW_DIR / "corners.json"),
        pdk=pdk,
        supersedes=supersedes,
        physical_record=physical_record,
        sdf_rel=f"layout/{COMMITTED_OUTPUTS['sdf']}",
        spef_rel=f"layout/{COMMITTED_OUTPUTS['spef']}",
        input_hashes=input_hashes,
    )
    record_path = RECORDS_DIR / f"{record_id}.md"
    record_path.write_text(render_record(meta), encoding="utf-8")
    run_flow.rebuild_manifest(RECORDS_DIR)
    return record_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pdk", default=os.environ.get("PDK", "sky130A"))
    parser.add_argument(
        "--klt",
        default=DEFAULT_KLT,
        help="command prefix for klt (its environment needs cocotb for functional-verification)",
    )
    parser.add_argument("--dry-run", action="store_true", help="print the plan and exit")
    parser.add_argument(
        "--no-record",
        action="store_true",
        help="run the stages and write only summary.json; mint no record",
    )
    args = parser.parse_args(argv)

    env = dict(os.environ)
    env["PDK"] = args.pdk
    klt_cmd = shlex.split(args.klt)
    print("flow/postlayout_verify_utmi_top.py")
    print(f"  top      : {TOP} at {CORNER}")
    print(f"  inputs   : {', '.join(run_flow.rel_to_repo(c) for _n, c in STAGED_INPUTS.values())}")
    print(f"  klt      : {args.klt}")
    if args.dry_run:
        print(f"  parasitics: klt extract <{REQUEST_NAMES['parasitics_extract']}>  (staged gds + def -> spef)")
        print("  sta_sdf  : klt sta <request-sta-sdf.json>  (both clocks; spef -> sdf)")
        print("  fv       : klt functional-verification <inline request> x2 (full suite, then selected)")
        print("  dry run -- nothing executed")
        return 0
    if shutil.which(klt_cmd[0]) is None:
        print(f"postlayout_verify_utmi_top: `{klt_cmd[0]}` is not on PATH", file=sys.stderr)
        return 2
    try:
        missing = [run_flow.rel_to_repo(c) for _n, c in STAGED_INPUTS.values() if not c.is_file()]
        if missing:
            raise StageError(
                "missing " + ", ".join(missing) + " -- run flow/run_physical_utmi_top.py first"
            )
        layout_digests = layout_hashes()
        physical_record_for_layout(RECORDS_DIR, layout_digests)
    except run_flow.StageError as exc:
        print(f"postlayout_verify_utmi_top: {exc}", file=sys.stderr)
        return 2

    summary, results = run_stages(env, BUILD_ROOT, layout_digests, klt_cmd=klt_cmd)
    print(f"  stages   : {summary['stage_status']}")
    for finding in summary["gate_findings"]:
        print(f"  - {finding}", file=sys.stderr)
    if summary["stage_error"]:
        print(
            "\npostlayout_verify_utmi_top: a stage failed; no record written (see summary.json)",
            file=sys.stderr,
        )
        return 2
    if args.no_record:
        return 1 if summary["gate_findings"] else 0
    try:
        record = mint_record(summary, results, layout_digests)
    except run_flow.StageError as exc:
        print(f"postlayout_verify_utmi_top: {exc}", file=sys.stderr)
        return 2
    print(f"  record   : {run_flow.rel_to_repo(record)}")
    return 1 if summary["gate_findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
