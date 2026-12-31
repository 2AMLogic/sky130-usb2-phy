#!/usr/bin/env python3
"""Synthesize the real UTMI datapath (`usb_utmi_top`) and write one synthesis-only record.

Shared helpers come from `flow/run_flow.py`, which is a library and no longer
a driver (the `smoke-utmi_stub` driver that lived there was retired in #1013;
that experiment's records are frozen). This driver runs only
stage 1 -- `klt synthesize` -- for the experiment `utmi-top`, plus a
gate-level re-run of `verification/test_usb_utmi_top.py` against the
resulting netlist. It does no place-and-route, STA, extraction, LVS or DRC;
the record it writes says so (`record_kind: "synthesis-only"`,
`stages.<stage>.status: "not_run"`), and `flow/check_records.py` refuses a
synthesis-only record that carries any result for a stage that did not run.

Steps:

  1. `klt synthesize` the committed request `flow/request-synth-usb_utmi_top.json`
     twice, from two clean scratch directories under `flow/build/utmi-top/`,
     and require the two netlists to be byte-identical (no normalisation is
     applied -- the Yosys output carries no host paths or timestamps). The
     template is read once: one resolved, serialized request goes to both runs
     and into the record, which cites the template bytes it used.
  2. Check the compared bytes against run A's envelope, then write them to
     `design/netlist/usb_utmi_top.v`.
  3. Run the existing RTL suite and the same suite against the netlist
     (`klt functional-verification`, sky130_fd_sc_hd behavioural models
     supplied as extra sources) and keep the exact outcomes.
  4. Recheck the published netlist. Write the envelopes, gate-level request
     and record, then refresh `flow/utmi-top/records/MANIFEST.sha256`.

Usage:

    PDK=sky130A python3 flow/run_synth_utmi_top.py
    python3 flow/run_synth_utmi_top.py --dry-run

`klt functional-verification` needs cocotb in klt's own environment, which the
shared worker's `klt` does not have and this repo does not install into host
tools. The default `--fv-klt` is therefore a throwaway uvx environment:
`uvx --from klayout-tools==0.8.0 --with cocotb==2.0.1 klt`.

One run at a time per checkout: a run holds a lock under flow/build/utmi-top/
from before it picks its record ID until the record and manifest are written,
so records are published in ID order and the `supersedes` chain cannot fork. A
run started while another holds the lock is refused.

Exit codes: 0 recorded, 2 a stage or the environment failed outright (or another
run holds the lock), 1 the two synthesis runs disagreed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

FLOW_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(FLOW_DIR))
sys.path.append(str(FLOW_DIR.parent / "sim"))
import run_flow  # noqa: E402  (path set above on purpose)
from harness.integrity import prefixed_sha256_bytes as sha256_bytes  # noqa: E402
from harness.integrity import prefixed_sha256_file as sha256_file  # noqa: E402
from record_projections import (  # noqa: E402
    RECORD_KIND_SYNTH_ONLY,
    RECORD_SCHEMA,
    SYNTH_REPORT_FILENAME,
    format_record_meta,
    fv_counts,
)
from utmi_port_suite import UTMI_PORT_TESTS, port_suite_passed, without_test_selectors  # noqa: E402

REPO_ROOT = run_flow.REPO_ROOT
EXPERIMENT = "utmi-top"
TOP = "usb_utmi_top"
SYNTH_REQUEST = FLOW_DIR / "request-synth-usb_utmi_top.json"
# Basename of the resolved request, in each scratch run and in the archive.
RESOLVED_SYNTH_REQUEST_FILENAME = "request-synth.json"
FV_TEMPLATE = FLOW_DIR / EXPERIMENT / "gatelevel-fv-request.template.json"
RTL_FV_REQUEST = REPO_ROOT / "verification" / "request-usb-utmi_top.json"
NETLIST_REL = "design/netlist/usb_utmi_top.v"
CELL_LIBRARY = "sky130_fd_sc_hd"
DEFAULT_FV_KLT = "uvx --from klayout-tools==0.8.0 --with cocotb==2.0.1 klt"
SCRATCH = run_flow.BUILD_DIR / EXPERIMENT

FLIP_FLOP_RE = re.compile(r"^sky130_fd_sc_hd__(s?e?df|dlx|dlr|dlxb|dlrb|dfx)")

CLOCKS = [
    {
        "port": "clk_144",
        "frequency_mhz": 144,
        "period_ns": 6.944,
        "role": "bit-recovery / RX framing / TX serialiser domain",
    },
    {
        "port": "clk_utmi",
        "frequency_mhz": 30,
        "period_ns": 33.333,
        "role": "UTMI interface domain (RxValid/DataIn/TxReady/...)",
    },
]

CLOCK_NOTE = (
    "The design has TWO clocks -- `clk_144` at 144 MHz and `clk_utmi` at 30 MHz, "
    "asynchronous to each other and joined by the CDC in rtl/usb_rx_cdc.v and the "
    "2-flop synchronisers in rtl/usb_utmi_top.v. `klt synthesize`'s request carries "
    "a single `constraints.clock_period_ns`; the committed request sets 33.333 "
    "(the 30 MHz period) and that value only steers ABC's delay target. It does not "
    "describe the 144 MHz domain, and no per-clock constraint was applied. Nothing "
    "in this record is a timing claim for either domain."
)

STAGES_NOT_RUN_REASON = (
    "Out of scope for this record: issue #104 is synthesis only. Place and route, "
    "timing, extraction, LVS and DRC for the real top are the follow-on issue #105; "
    "nothing here is a result for this stage."
)

SUBSET_JUSTIFICATION = (
    "Nominal-corner synthesis only (tt_025C_1v80). Logic synthesis here is not "
    "PVT-dependent in the way timing is: Yosys/ABC map against one liberty deck "
    "(the nominal one `klt synthesize` selects) and the resulting netlist is the "
    "same structural object at every corner. The other five corners of the "
    "committed matrix matter for STA, which was not run; this record therefore "
    "establishes no six-corner timing claim and no timing claim at all."
)

GATE_LEVEL_NOTES = [
    "Zero-delay functional models only: sky130_fd_sc_hd primitives.v + "
    "sky130_fd_sc_hd.v compiled with -DFUNCTIONAL and without USE_POWER_PINS "
    "(the synthesised netlist instantiates cells without VPWR/VGND). No SDF, no "
    "timing, no power-aware simulation.",
    "The entire port-level suite (verification/test_usb_utmi_top.py) runs on RTL and "
    "the synthesized netlist. verification/test_usb_utmi_top_cdc_depth.py checks "
    "the internal CDC registers separately on RTL.",
]


def say(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------------------
def liberty_cell_areas(pdk_root: str, variant: str, deck_name: str) -> dict[str, float]:
    lib = Path(pdk_root) / variant / "libs.ref" / CELL_LIBRARY / "lib" / f"{deck_name}.lib"
    if not lib.is_file():
        raise run_flow.StageError(f"liberty file not found for area-by-cell: {lib}")
    areas: dict[str, float] = {}
    current = None
    cell_re = re.compile(r'^\s*cell\s*\(\s*"?([^")\s]+)"?\s*\)')
    area_re = re.compile(r"^\s*area\s*:\s*([0-9.eE+-]+)\s*;")
    for line in lib.read_text(encoding="utf-8", errors="replace").splitlines():
        m = cell_re.match(line)
        if m:
            current = m.group(1)
            continue
        m = area_re.match(line)
        if m and current and current not in areas:
            areas[current] = float(m.group(1))
    return areas


def synth_once(tag: str, request_bytes: bytes, env: dict[str, str]) -> tuple[dict, Path]:
    """One `klt synthesize` from `request_bytes` in a fresh scratch directory.

    Both runs are handed the same serialized request (issue #1049), so the
    reproducibility experiment compares the committed request with itself, not
    with whatever the template became between the runs.
    """
    work = SCRATCH / tag
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    req_path = work / RESOLVED_SYNTH_REQUEST_FILENAME
    req_path.write_bytes(request_bytes)
    envelope = run_flow.run_klt(["synthesize", req_path.name], work, env)
    netlist = Path(run_flow.synthesize_netlist_path(envelope, work))
    return envelope, netlist


def fv_run(fv_klt: list[str], request: dict, env: dict[str, str]) -> tuple[dict, int]:
    """Run `klt functional-verification` with an inline request from verification/.

    Inline JSON, as `flow/postlayout_verify_utmi_top.py` does: `request_dir`
    for it is `os.getcwd()`, so the testbench module and `monitors` resolve
    next to the committed suite without a request file being written into the
    tree. Returns the parsed report and klt's actual exit status -- 3 is a
    failing regression, a verdict the caller records rather than an error.
    Inherited cocotb selectors are dropped so the whole module runs.
    """
    cmd = [*fv_klt, "functional-verification", json.dumps(request), "--format", "json"]
    shown = [*fv_klt, "functional-verification", "<inline request>", "--format", "json"]
    say(f"    $ (cd verification && {' '.join(shown)})")
    result = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT / "verification"),
        env=without_test_selectors(env),
        capture_output=True,
        text=True,
    )
    try:
        return json.loads(result.stdout), result.returncode
    except json.JSONDecodeError:
        raise run_flow.StageError(
            f"functional-verification emitted no JSON (exit {result.returncode}): "
            f"{result.stderr.strip()[:400]}"
        )


def require_whole_suite(report: dict, label: str) -> None:
    """Refuse a pass that does not cover the port suite; the record says it all ran.

    A failing report is left alone: it is a verdict the record carries.
    """
    if report.get("status") == "pass" and not port_suite_passed(report):
        raise run_flow.StageError(
            f"{label} functional verification reports a pass without covering the "
            f"{len(UTMI_PORT_TESTS)}-test port suite "
            f"({report.get('passed_count')}/{report.get('test_count')})"
        )


def fv_summary(report: dict, rc: int) -> dict:
    counts = fv_counts(report, strict_tests=True)
    return {
        "status": counts.pop("status"),
        "exit_code": rc,
        **counts,
        "engine": report.get("engine"),
        "engine_version": (report.get("environment") or {}).get("engine_version"),
        "cocotb_version": (report.get("environment") or {}).get("cocotb_version"),
    }


def repo_sources(request: dict) -> list[str]:
    """The resolved request's absolute sources as the record cites them."""
    return [str(Path(s).relative_to(REPO_ROOT)) for s in request["sources"]]


def read_klt_version(klt_cmd: list[str], env: dict[str, str]) -> str | None:
    r = subprocess.run([*klt_cmd, "--version"], capture_output=True, text=True, env=env)
    return r.stdout.strip() if r.returncode == 0 else None


def render(meta: dict) -> str:
    s = meta["stages"]["synthesize"]
    fv = meta["stages"]["gate_level_functional_verification"]
    rtl = meta["stages"]["rtl_functional_verification"]
    rows = "\n".join(
        f"| `{c}` | {n} | {s['area_by_cell_um2'][c]:.4f} |"
        for c, n in sorted(s["instance_counts_by_type"].items())
    )
    failing = (
        "\n".join(f"  - `{t['name']}`: {t['error_type']}: {t['error_message']}" for t in fv["failing_tests"])
        or "  - none"
    )
    artifacts = "\n".join(f"- `{a['path']}` `{a['content_hash']}`" for a in meta["provenance"]["artifacts"])
    return f"""{format_record_meta(meta)}

# {meta['record_id']}

**Synthesis-only record** for experiment `{EXPERIMENT}` (`{meta['design']['hdl_toplevel']}`).
Stages 2-6 (place and route, STA, extraction, LVS, DRC) were NOT run; this record
makes no timing, DRC or LVS claim. `design.anchors_design_claim` is true because
this is the real datapath, not the toolchain-smoke stub.

## Synthesis

- Engine: yosys {s['engine_version']}, deck `{s['liberty_deck']['name']}`, corner `{meta['corner']}`
- Cells: **{s['instance_count']}**, of which **{s['flip_flop_count']}** flip-flops
- Area: {s['area_um2']} um^2 total, {s['sequential_area_um2']} um^2 sequential
- Netlist: `{s['netlist']['path']}` `sha256:{s['netlist']['sha256']}`
- Reproduction: {s['reproduction']['note']}
- Structural verdict: `{json.dumps(s['structural'])}`

### Structural finding

{s['comb_loop_finding']}

### Clocks

{meta['design']['clock_note']}

### Area by cell

| cell | count | area (um^2) |
|---|---:|---:|
{rows}

## Functional verification

- RTL (`verification/request-usb-utmi_top.json`): {rtl['status']} -- {rtl['passed_count']}/{rtl['test_count']} passed.
- Gate level (this netlist + sky130_fd_sc_hd models): **{fv['status']}** -- {fv['passed_count']}/{fv['test_count']} passed, {fv['failed_count']} failed.
{failing}

{chr(10).join('- ' + n for n in fv['notes'])}

## Not run

Place and route, STA, extraction, LVS and DRC: {STAGES_NOT_RUN_REASON}

## Artifacts

{artifacts}
"""


# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--fv-klt", default=DEFAULT_FV_KLT, help="command prefix for klt functional-verification")
    args = ap.parse_args(argv)
    if args.dry_run:
        return run(args)

    SCRATCH.mkdir(parents=True, exist_ok=True)
    with (SCRATCH / "writer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("run_synth_utmi_top: another run holds the writer lock; retry when it has finished", file=sys.stderr)
            return 2
        return run(args)


def run(args: argparse.Namespace) -> int:
    """Synthesize, verify and publish one record; `main` holds the writer lock."""
    template = SYNTH_REQUEST.read_bytes()
    request = run_flow.resolve_synth(template.decode("utf-8"))
    request_bytes = run_flow.json_bytes(request)
    sources = repo_sources(request)
    # Each JSON input is read once, where it is used; the record pins those bytes.
    corners_path = FLOW_DIR / "corners.json"
    corners_bytes = corners_path.read_bytes()
    corners_cfg = json.loads(corners_bytes.decode("utf-8"))
    corner = request["pdk"]["corner"]
    say("flow/run_synth_utmi_top.py")
    say(f"  experiment : {EXPERIMENT}")
    say(f"  request    : {run_flow.rel_to_repo(SYNTH_REQUEST)}  (corner {corner})")
    say(f"  sources    : {len(sources)} rtl/usb_*.v")
    if args.dry_run:
        say("  dry run -- nothing executed")
        return 0

    env = dict(os.environ)
    env.setdefault("PDK", "sky130A")
    try:
        pdk_root = run_flow.resolve_pdk_root(env)
    except run_flow.StageError as exc:
        print(f"run_synth_utmi_top: {exc}", file=sys.stderr)
        return 2
    if pdk_root is None:
        print("run_synth_utmi_top: could not resolve a PDK root", file=sys.stderr)
        return 2
    variant = env["PDK"]

    artifacts_dir = None
    try:
        say("  [1/3] klt synthesize (run A)")
        env_a, net_a = synth_once("run-a", request_bytes, env)
        say("        klt synthesize (run B, fresh scratch dir)")
        _, net_b = synth_once("run-b", request_bytes, env)
        bytes_a = net_a.read_bytes()
        bytes_b = net_b.read_bytes()
        netlist_digest = sha256_bytes(bytes_a)
        if bytes_a != bytes_b:
            print(
                "run_synth_utmi_top: the two synthesis runs produced DIFFERENT netlists "
                f"({netlist_digest} vs {sha256_bytes(bytes_b)}); refusing to commit. "
                "A normalisation rule must be documented and committed first.",
                file=sys.stderr,
            )
            return 1
        sha = netlist_digest.removeprefix("sha256:")
        if sha != env_a["netlist_sha256"]:
            raise run_flow.StageError("captured netlist hash != envelope netlist_sha256")
        # Reserve the record ID before replacing the shared netlist: a colliding
        # run must not change the bytes a standing record cites.
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
        revision = run_flow.git_revision()
        record_id = f"{stamp}-{revision[:7]}-{corner}"
        experiment_dir = FLOW_DIR / EXPERIMENT
        records_dir = experiment_dir / "records"
        artifacts_dir = experiment_dir / "artifacts" / record_id
        records_dir.mkdir(parents=True, exist_ok=True)
        artifacts_dir.mkdir(parents=True, exist_ok=False)
        netlist_dest = REPO_ROOT / NETLIST_REL
        netlist_dest.parent.mkdir(parents=True, exist_ok=True)
        netlist_dest.write_bytes(bytes_a)

        stats_path = next(net_a.parent.glob(f"{TOP}_stats.json"))
        stats = run_flow.load_json(stats_path)
        areas = liberty_cell_areas(pdk_root, variant, env_a["provenance"]["deck"]["name"])
        counts = env_a["instance_counts_by_type"]
        area_by_cell = {c: round(n * areas[c], 4) for c, n in counts.items()}
        if abs(sum(area_by_cell.values()) - env_a["area_um2"]) > 0.01:
            raise run_flow.StageError("per-cell area does not sum to the envelope area_um2")
        ff = sum(n for c, n in counts.items() if FLIP_FLOP_RE.match(c))

        fv_klt = shlex.split(args.fv_klt)
        say("  [2/3] RTL functional verification")
        rtl_template = RTL_FV_REQUEST.read_bytes()
        rtl_req = json.loads(rtl_template.decode("utf-8"))
        rtl_req["sources"] = [str((RTL_FV_REQUEST.parent / s).resolve()) for s in rtl_req["sources"]]
        rtl_rep, rtl_rc = fv_run(fv_klt, rtl_req, env)
        require_whole_suite(rtl_rep, "RTL")

        say("  [3/3] gate-level functional verification")
        verilog_dir = Path(pdk_root) / variant / "libs.ref" / CELL_LIBRARY / "verilog"
        gl_template = FV_TEMPLATE.read_bytes()
        gl_req = json.loads(gl_template.decode("utf-8"))
        gl_req["sources"] = [
            str(verilog_dir / "primitives.v"),
            str(verilog_dir / f"{CELL_LIBRARY}.v"),
            str(netlist_dest),
        ]
        gl_rep, gl_rc = fv_run(fv_klt, gl_req, env)
        require_whole_suite(gl_rep, "gate-level")
        fv_klt_version = read_klt_version(fv_klt, env)
        if sha256_file(netlist_dest) != netlist_digest:
            raise run_flow.StageError(f"{NETLIST_REL} no longer matches the compared netlist")
    except run_flow.StageError as exc:
        if artifacts_dir is not None:
            artifacts_dir.rmdir()  # release the still-empty reservation
        print(f"\nrun_synth_utmi_top: stage failed:\n  {exc}", file=sys.stderr)
        return 2

    gl_request_path = artifacts_dir / "request-gatelevel-fv.json"
    payloads = {
        artifacts_dir / RESOLVED_SYNTH_REQUEST_FILENAME: request_bytes,
        artifacts_dir / SYNTH_REPORT_FILENAME: run_flow.json_bytes(env_a),
        artifacts_dir / "functional-verification-rtl-report.json": run_flow.json_bytes(rtl_rep),
        gl_request_path: run_flow.json_bytes(gl_req),
        artifacts_dir / "functional-verification-gatelevel-report.json": run_flow.json_bytes(gl_rep),
    }
    artifacts = []
    for path, payload in sorted(payloads.items()):
        path.write_bytes(payload)
        artifacts.append({"path": path.relative_to(REPO_ROOT).as_posix(), "content_hash": sha256_bytes(payload)})
    artifacts.append({"path": NETLIST_REL, "content_hash": netlist_digest})

    structural = env_a.get("structural") or {}
    if not structural:
        verdict = "No structural verdict: the `klt synthesize` envelope supplies none."
    else:
        critical = structural.get("has_critical") or structural.get("comb_loops")
        verdict = (
            f"{'Critical structural finding' if critical else 'No critical structural finding'}: "
            f"`klt synthesize` structural verdict `{json.dumps(structural)}`."
        )
    comb_loop_finding = f"{verdict} Tool diagnostics are in the archived `{SYNTH_REPORT_FILENAME}`."
    inputs = [
        {"path": p, "content_hash": sha256_file(REPO_ROOT / p)} for p in sources
    ] + [
        {"path": run_flow.rel_to_repo(SYNTH_REQUEST), "content_hash": sha256_bytes(template)},
    ] + [
        {"path": run_flow.rel_to_repo(p), "content_hash": digest}
        for p, digest in (
            (FV_TEMPLATE, sha256_bytes(gl_template)),
            (RTL_FV_REQUEST, sha256_bytes(rtl_template)),
            *(
                (p, sha256_file(p))
                for p in (
                    REPO_ROOT / "verification" / "test_usb_utmi_top.py",
                    REPO_ROOT / "verification" / "monitors.py",
                )
            ),
            (corners_path, sha256_bytes(corners_bytes)),
        )
    ]

    not_run = {"status": "not_run", "reason": STAGES_NOT_RUN_REASON}
    meta = {
        "schema": RECORD_SCHEMA,
        "record_kind": RECORD_KIND_SYNTH_ONLY,
        "record_id": record_id,
        "experiment": EXPERIMENT,
        "corner": corner,
        "created_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_revision": revision,
        "supersedes": run_flow.latest_record_of_kind(records_dir, corner, RECORD_KIND_SYNTH_ONLY),
        "design": {
            "hdl_toplevel": TOP,
            "sources": sources,
            "anchors_design_claim": True,
            "what_this_is": (
                "The real UTMI digital datapath (usb_utmi_top and its submodules) mapped to "
                "sky130_fd_sc_hd by Yosys. Evidence for the gate-level netlist existing and "
                "its size; no timing, physical, DRC or LVS claim."
            ),
            "clocks": CLOCKS,
            "clock_note": CLOCK_NOTE,
        },
        "corner_matrix": {
            "committed": list(corners_cfg["committed"]),
            "run": [corner],
            "subset_justification": SUBSET_JUSTIFICATION,
            "source": corners_cfg.get("source"),
        },
        "stages": {
            "synthesize": {
                "status": "ok",
                "engine": env_a.get("engine"),
                "engine_version": env_a.get("engine_version"),
                "instance_count": env_a["instance_count"],
                "flip_flop_count": ff,
                "area_um2": env_a["area_um2"],
                "sequential_area_um2": env_a["sequential_area_um2"],
                "instance_counts_by_type": counts,
                "area_by_cell_um2": area_by_cell,
                "area_by_cell_note": (
                    "count x the liberty `area` attribute of the deck named below; the sum "
                    "is checked against the envelope's area_um2."
                ),
                "hierarchical_stats": {
                    m.lstrip("\\"): {
                        "num_cells": v.get("num_cells"),
                        "area_um2": v.get("area"),
                        "sequential_area_um2": v.get("sequential_area"),
                    }
                    for m, v in stats["modules"].items()
                },
                "structural": env_a.get("structural"),
                "klt_exit_code": 3 if (env_a.get("structural") or {}).get("has_critical") else 0,
                "comb_loop_finding": comb_loop_finding,
                "warnings": env_a.get("warnings"),
                "critical_path_estimate": {
                    **(env_a.get("timing") or {}),
                    "note": "ABC's own estimate, single clock target; NOT a timing result.",
                },
                "liberty_deck": env_a["provenance"]["deck"],
                "netlist": {"path": NETLIST_REL, "sha256": sha},
                "reproduction": {
                    "runs": 2,
                    "byte_identical": True,
                    "normalisation": "none",
                    "note": (
                        "Two `klt synthesize` runs from the committed request, each in a fresh "
                        "scratch directory (flow/build/utmi-top/run-a, run-b), produced "
                        f"byte-identical netlists (sha256 {sha}). The Yosys header comment "
                        "carries the Yosys version and git sha but no host path or timestamp, "
                        "so no normalisation is applied. A different Yosys build may differ."
                    ),
                },
            },
            "place_and_route": dict(not_run),
            "sta": dict(not_run),
            "extract": dict(not_run),
            "lvs": dict(not_run),
            "drc": dict(not_run),
            "rtl_functional_verification": fv_summary(rtl_rep, rtl_rc),
            "gate_level_functional_verification": {
                **fv_summary(gl_rep, gl_rc),
                "request": gl_request_path.relative_to(REPO_ROOT).as_posix(),
                "request_template": run_flow.rel_to_repo(FV_TEMPLATE),
                "netlist": NETLIST_REL,
                "cell_models": [
                    f"{CELL_LIBRARY}/verilog/primitives.v",
                    f"{CELL_LIBRARY}/verilog/{CELL_LIBRARY}.v",
                ],
                "fv_klt_version": fv_klt_version,
                "notes": GATE_LEVEL_NOTES,
            },
        },
        "provenance": {
            "klt_version": env_a["provenance"]["klt_version"],
            "klayout_version": env_a["provenance"].get("klayout_version"),
            "openroad_version": None,
            "yosys_version": env_a.get("engine_version"),
            "pdk": env_a["provenance"].get("pdk"),
            "inputs": inputs,
            "artifacts": artifacts,
        },
        "tool_gaps": [],
    }

    record_path = records_dir / f"{record_id}.md"
    record_path.write_text(render(meta), encoding="utf-8")
    run_flow.rebuild_manifest(records_dir)
    say(f"  record -> {run_flow.rel_to_repo(record_path)}")
    say(f"  cells {meta['stages']['synthesize']['instance_count']}  ff {ff}  "
        f"gate-level FV {gl_rep.get('status')} ({gl_rep.get('passed_count')}/{gl_rep.get('test_count')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
