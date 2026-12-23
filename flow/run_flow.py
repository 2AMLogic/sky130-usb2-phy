#!/usr/bin/env python3
"""Drive this repo's digital physical flow and write one evidence record per corner.

Stages, in order, all through `klt` -- never a raw `openroad`/`klayout`
subprocess (CLAUDE.md):

    klt synthesize  ->  klt place-and-route  ->  klt sta
                                             ->  klt extract  ->  klt lvs
                                             ->  klt drc

Each stage is driven by a committed request document under `flow/`. This
script does exactly three things to those documents: it substitutes the
corner, it rewrites relative paths to absolute (so a per-corner build
directory cannot change what a request means), and it chains one stage's
output path into the next stage's input. It never invents a parameter that
is not in a committed file.

One of the six stages, `klt drc`, has no request-document surface in the
klt release that runs it (0.5.0, the one `flow/drc-deck-coverage.json` pins
the curated deck to), so its committed document carries a repo-local
`usb2phy.flow.drc-invocation/1` schema that this script translates into argv
(`drc_argv`, which `run_physical_utmi_top.py` reuses for the real-top
template). It is deliberately NOT labelled as a `klt` schema.

DRC runs through that pinned release (`--drc-klt-from` overrides); the other
stages use the installed klt. `flow/check_records.py` refuses a record whose
deck hash is not the pinned one, so a run on any other deck stops before it
writes one.

Usage:

    PDK=sky130A python3 flow/run_flow.py                 # every committed corner
    PDK=sky130A python3 flow/run_flow.py --corners tt_025C_1v80
    python3 flow/run_flow.py --dry-run                   # print the plan, run nothing

Exit codes: 0 all corners recorded and every gate passed, 1 a gate failed
(negative WNS with no waiver, DRC violations, LVS mismatch, ...), 2 a stage
or the environment failed outright.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FLOW_DIR = REPO_ROOT / "flow"
BUILD_DIR = FLOW_DIR / "build"  # gitignored scratch
LAYOUT_DIR = REPO_ROOT / "layout"

sys.path.insert(0, str(FLOW_DIR))
from check_records import (  # noqa: E402  (path set above on purpose)
    is_sentinel,
    pass_problem,
    sha256_file,
    waiver_problem,
)

sys.path.insert(0, str(REPO_ROOT / "sim" / "harness"))
import pdk_pin  # noqa: E402  (path set above on purpose; the shared pinned-PDK search, #304)

RECORD_SCHEMA = "usb2phy.flow.record/1"
EXPERIMENT = "smoke-utmi_stub"

TOOL_GAPS = [
    "https://github.com/2AMLogic/klayout-tools/issues/1865",
    "https://github.com/2AMLogic/klayout-tools/issues/1866",
    "https://github.com/2AMLogic/klayout-tools/issues/1867",
    "https://github.com/2AMLogic/klayout-tools/issues/1868",
    "https://github.com/2AMLogic/klayout-tools/issues/2073",
    "https://github.com/2AMLogic/klayout-tools/issues/2076",
]

UNCONSTRAINED_NOTE = (
    "No constrained timing path exists in this design, at any corner. "
    "`utmi_stub` is nine flip-flops whose D inputs are primary input ports and "
    "whose Q outputs are primary output ports -- there is no register-to-register "
    "path anywhere in it. Neither `klt place-and-route` nor `klt sta` has any "
    "surface for `set_input_delay`/`set_output_delay` or a caller-supplied SDC "
    "(both emit `create_clock` and nothing else), so the input and output ports "
    "carry no arrival or required time and OpenSTA has no startpoint or endpoint "
    "to time. Every timing field in this record is therefore OpenSTA's "
    "unconstrained sentinel -- literally `1e+39` -- and NOT a measured margin. "
    "It is a positive number, so a naive `wns >= 0` gate would read it as an "
    "enormous margin; this flow classifies it as its own verdict instead, and "
    "`flow/check_records.py` refuses any record that calls it a pass. Filed "
    "upstream as klayout-tools#1865. This record makes no timing-closure claim "
    "at this or any corner: the per-corner numbers are evidence that the "
    "multi-corner plumbing runs and reports, not evidence that anything closed."
)


class StageError(RuntimeError):
    pass


def log(message: str) -> None:
    print(message, flush=True)


def run_klt(
    args: list[str], cwd: Path, env: dict[str, str], klt_cmd: list[str] | None = None
) -> dict:
    """Run a klt subcommand with --format json and return the parsed envelope.

    `klt_cmd` replaces the plain `klt` executable, e.g. `uvx --from klayout-tools==0.5.0 klt`.
    """
    cmd = [*(klt_cmd or ["klt"]), *args, "--format", "json"]
    log(f"    $ (cd {cwd.relative_to(REPO_ROOT)} && {' '.join(cmd)})")
    result = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True)
    stdout = result.stdout.strip()
    if not stdout:
        raise StageError(
            f"`{' '.join(cmd)}` produced no JSON on stdout (exit {result.returncode})\n"
            f"{result.stderr.strip()}"
        )
    try:
        envelope = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise StageError(f"`{' '.join(cmd)}` emitted unparseable JSON: {exc}\n{stdout[:400]}")
    if isinstance(envelope, dict) and "error" in envelope:
        raise StageError(
            f"`{' '.join(cmd)}` failed: {envelope['error'].get('message', envelope['error'])}"
        )
    # `klt lvs` exits 3 on a mismatch and still emits a valid envelope -- that
    # is a verdict, not a crash, so it is handled by the caller, not here.
    if result.returncode not in (0, 3):
        raise StageError(
            f"`{' '.join(cmd)}` exited {result.returncode}\n{result.stderr.strip()}"
        )
    return envelope


def pinned_open_pdks_commit() -> str:
    """The open_pdks revision this repo pins (single source: sim/corners.json; shared read: `pdk_pin`)."""
    return pdk_pin.pinned_open_pdks_commit()


def resolve_pdk_root(env: dict[str, str]) -> str | None:
    """Resolve the PDK root, pin it into the env, and check its revision.

    An explicit `$PDK_ROOT` wins; otherwise `~/.ciel` is used when it holds the PDK, and exported
    as `PDK_ROOT`. Nothing else is searched: with the PDK in neither place this returns `None`.
    The resolved tree's open_pdks revision (its `SOURCES` file) must equal the pin in
    sim/corners.json; a mismatch raises `StageError` naming both revisions rather than silently
    running under a stale tree.
    """
    pdk = env.get("PDK") or "sky130A"
    root = env.get("PDK_ROOT")
    if not root:
        ciel = Path("~/.ciel").expanduser()
        if (ciel / pdk).is_dir():
            root = str(ciel)
            env["PDK_ROOT"] = root
            log(f"  PDK_ROOT was unset; pinned to the resolved root: {root}")
    if not root:
        return None
    # The shared revision check (sim/harness/pdk_pin.py): refuses a tree not at the sim pin,
    # naming both revisions.
    pdk_pin.check_pin(Path(root) / pdk, name=pdk, error=StageError)
    return root


def openroad_version() -> str | None:
    if shutil.which("openroad") is None:
        return None
    result = subprocess.run(["openroad", "-version"], capture_output=True, text=True)
    if result.returncode != 0:
        return None
    return result.stdout.strip().splitlines()[0].strip() if result.stdout.strip() else None


def git_revision() -> str:
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=False)
        handle.write("\n")


def abs_from_flow(value: str) -> str:
    """Resolve a path written relative to flow/ into an absolute path."""
    return str((FLOW_DIR / value).resolve())


def rel_to_repo(path: str | Path) -> str:
    p = Path(path)
    try:
        return str(p.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(p)


def envelope_path(value, field: str) -> str:
    """Resolve one `klt` response path field to an absolute filesystem path.

    Two shapes are in the wild for the same field, and this flow has to chain
    whichever one the installed `klt` emits into the next stage:

    * a plain absolute path string -- every stage emitted this before
      klayout-tools#1844, and `klt place-and-route`'s `def_path`/`gds_path`/
      `verilog_path` still do;
    * a `{"path": <repo-relative POSIX path>, "scope": "repo"|"external"|
      "absent"}` object -- `klt synthesize`'s `netlist_path`/`script_path`
      since klayout-tools#1844, with `schema_version` left at 1, so a
      consumer cannot detect the change from the envelope and must accept
      both shapes. Filed upstream as klayout-tools#2073.

    The object form is repo-relative to the *invoking* repo, which is this
    repo -- `run_flow.py` always runs `klt` with a cwd inside `flow/build/`.

    Only a reported path resolves here. A `klt synthesize` response that
    redacts its netlist as `scope: "external"` goes through
    `synthesize_netlist_path`, which locates the file from `run_id`.
    """
    if isinstance(value, str) and value:
        return str(Path(value).resolve())
    if isinstance(value, dict):
        scope = value.get("scope")
        path = value.get("path")
        if scope == "repo" and isinstance(path, str) and path:
            return str((REPO_ROOT / path).resolve())
        raise StageError(
            f"`{field}` is a path object this flow cannot resolve: {value!r}. "
            "Only `scope: \"repo\"` is chainable -- an `external`/`absent` "
            "scope carries no path at all (klayout-tools#2073)."
        )
    raise StageError(f"`{field}` is missing from the stage response: {value!r}")


def synthesize_netlist_path(response: dict, request_dir: Path) -> str:
    """Resolve a `klt synthesize` response's `netlist_path` to an absolute path.

    A path klt reports goes through `envelope_path` as before. But klt answers
    `{"path": null, "scope": "external"}` -- no path to chain -- when it cannot
    express the netlist's location relative to the invoking repo, as the
    installed klt does for a request under a git-ignored directory such as
    `flow/build/<corner>/`, where both drivers write theirs. The netlist was
    still written: into the run directory the response's `run_id` names, next
    to the request file -- `<request dir>/.klt/synthesize/<run_id>/
    <hdl_toplevel>_synth.v` (klt `docs/cli/synthesize.md`, "Artifacts written
    to `.klt/synthesize/<run_id>/`").

    `request_dir` is the directory the request file was passed from (the `cwd`
    `klt` ran in). The path is rebuilt from this response alone and the file
    has to exist: `.klt/synthesize/` keeps every earlier run, so searching it
    for a directory would chain another run's netlist.
    """
    field = "synthesize.netlist_path"
    value = response.get("netlist_path")
    if not (isinstance(value, dict) and value.get("scope") == "external" and not value.get("path")):
        return envelope_path(value, field)
    redacted = f"`{field}` is redacted as `scope: \"external\"`"
    for name in ("run_id", "hdl_toplevel"):
        item = response.get(name)
        if not (isinstance(item, str) and item):
            raise StageError(
                f"{redacted}, so the netlist is "
                "`<request dir>/.klt/synthesize/<run_id>/<hdl_toplevel>_synth.v`, but "
                f"`synthesize.{name}` is missing from the stage response: {item!r}"
            )
    netlist = (
        request_dir / ".klt" / "synthesize" / response["run_id"] / f"{response['hdl_toplevel']}_synth.v"
    ).resolve()
    if not netlist.is_file():
        raise StageError(
            f"{redacted} and the netlist is not at the path its `run_id` names: {netlist}. "
            "Every run keeps its own directory there, so this flow does not search for one."
        )
    return str(netlist)


# --------------------------------------------------------------------------
# Argument builder for the argv-only stage (klayout-tools#1867)
# --------------------------------------------------------------------------
def drc_argv(doc: dict, gds_path: str) -> list[str]:
    """Translate a drc-invocation document into `klt drc` argv.

    Pure: `doc` is the already-loaded `usb2phy.flow.drc-invocation/1` document
    (each driver passes its own template), `gds_path` is the resolved path the
    stage chains. An optional flag is emitted only when its key is present and
    truthy. An absent `engine` selects klt's `curated` deck, the engine both
    committed templates pin.
    """
    args = ["drc", gds_path, "--deck", doc["deck"], "--engine", doc.get("engine", "curated")]
    if doc.get("top"):
        args += ["--top", doc["top"]]
    for key, value in (doc.get("deck_vars") or {}).items():
        args += ["--deck-var", f"{key}={value}"]
    if doc.get("timeout_s"):
        args += ["--timeout-s", str(doc["timeout_s"])]
    return args


# --------------------------------------------------------------------------
# Request resolvers for the request-document stages (issues #553, #558, #929)
# --------------------------------------------------------------------------
def resolve_synth(template: Path, corner: str | None = None) -> dict:
    """Resolve a `klt.synthesize.request/1` template into a runnable request.

    Pure: loads a fresh copy of `template` (each driver passes its own) and
    changes exactly two things -- `pdk.corner`, only when `corner` is given
    (the stub driver's per-corner sweep overrides it; the real-top driver
    keeps the committed nominal corner), and `sources`, each rewritten from
    its committed `flow/`-relative path into an absolute one so a per-corner
    build directory cannot change which RTL a request means. Every other
    field passes through exactly as committed.
    """
    request = load_json(template)
    if corner is not None:
        request["pdk"]["corner"] = corner
    request["sources"] = [abs_from_flow(src) for src in request["sources"]]
    return request


def resolve_par(template: Path, corner: str, netlist: str) -> dict:
    """Resolve a `klt.place-and-route.request/1` template for one corner.

    Pure: loads a fresh copy of `template` (each driver passes its own) and
    substitutes exactly two fields -- `pdk.corner` and the synthesized
    `netlist` the stage chains in. `pdk.sweep_corners` is left exactly as
    committed: the request asks the built-at-this-corner design to be
    re-timed across the whole committed matrix in one OpenSTA session. Its
    per-corner rows are recorded as a cross-check against the separate
    per-corner `klt sta` run, which is the only way to get per-corner TNS
    (klayout-tools#1866).
    """
    request = load_json(template)
    request["pdk"]["corner"] = corner
    return chain_par(request, netlist)


def resolve_sta(template: Path, corner: str, def_path: str) -> dict:
    """Resolve a `klt.sta.request/1` template for one corner and its routed DEF.

    Pure, like `resolve_par`: substitutes `pdk.corner` and the `def` the stage
    chains in, nothing else.
    """
    request = load_json(template)
    request["pdk"]["corner"] = corner
    return chain_sta(request, def_path)


def resolve_extract(template: Path, gds_path: str, output: str) -> dict:
    """Resolve a `klt.extract.request/1` template with its two chained paths.

    Pure, like `resolve_par`: substitutes `file` (the routed GDS) and `output`
    (where the layout netlist goes), nothing else.
    """
    return chain_extract(load_json(template), gds_path, output)


def resolve_lvs(template: Path, layout_netlist: str, reference_netlist: str) -> dict:
    """Resolve a `klt.lvs.request/1` template with the two chained netlists.

    Pure, like `resolve_par`: substitutes `layout.netlist` (the extracted
    layout netlist) and `reference.netlist` (the as-built gate-level netlist);
    the `options.power_connectivity` gate stays exactly as committed.
    """
    return chain_lvs(load_json(template), layout_netlist, reference_netlist)


# The chained-path half of each resolver, on a request that is already loaded.
# A driver that resolves a request before the stage feeding it has run fills
# the path in with these once it exists, without opening the template again
# (issue #914). Each changes `request` in place and returns it.
def chain_par(request: dict, netlist: str) -> dict:
    request["netlist"] = netlist
    return request


def chain_sta(request: dict, def_path: str) -> dict:
    request["def"] = def_path
    return request


def chain_extract(request: dict, gds_path: str, output: str) -> dict:
    request["file"] = gds_path
    request["output"] = output
    return request


def chain_lvs(request: dict, layout_netlist: str, reference_netlist: str) -> dict:
    request["layout"]["netlist"] = layout_netlist
    request["reference"]["netlist"] = reference_netlist
    return request


# --------------------------------------------------------------------------
# Stages
# --------------------------------------------------------------------------
def stage_synthesize(corner: str, work: Path, env: dict[str, str]) -> dict:
    request = resolve_synth(FLOW_DIR / "request-synth-utmi_stub.json", corner)
    path = work / "request-synth.json"
    write_json(path, request)
    return run_klt(["synthesize", path.name], work, env)


def stage_place_and_route(
    corner: str, work: Path, netlist_path: str, env: dict[str, str]
) -> dict:
    request = resolve_par(FLOW_DIR / "request-par-utmi_stub.json", corner, netlist_path)
    path = work / "request-par.json"
    write_json(path, request)
    return run_klt(["place-and-route", path.name], work, env)


def stage_sta(corner: str, work: Path, def_path: str, env: dict[str, str]) -> dict:
    request = resolve_sta(FLOW_DIR / "request-sta-utmi_stub.json", corner, def_path)
    path = work / "request-sta.json"
    write_json(path, request)
    return run_klt(["sta", path.name], work, env)


def stage_extract(work: Path, gds_path: str, env: dict[str, str]) -> tuple[dict, str]:
    request = load_json(FLOW_DIR / "request-extract-utmi_stub.json")
    output = str((work / ".klt" / "extract" / Path(request["output"]).name).resolve())
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    path = work / "request-extract.json"
    write_json(path, chain_extract(request, gds_path, output))
    return run_klt(["extract", path.name], work, env), output


def stage_lvs(
    work: Path, layout_netlist: str, reference_netlist: str, env: dict[str, str]
) -> dict:
    request = resolve_lvs(
        FLOW_DIR / "request-lvs-utmi_stub.json", layout_netlist, reference_netlist
    )
    path = work / "request-lvs.json"
    write_json(path, request)
    return run_klt(["lvs", path.name], work, env)


def pinned_drc_release(coverage: dict) -> str:
    """The klt release `flow/drc-deck-coverage.json` enumerates the deck's gaps for."""
    return f"klayout-tools=={coverage['klt_release']['package_version']}"


def stage_drc(
    work: Path, gds_path: str, env: dict[str, str], coverage: dict, klt_from: str
) -> dict:
    """Run DRC through `uvx --from klt_from klt`; raise unless it ran the deck `coverage` pins."""
    doc = load_json(FLOW_DIR / "request-drc-utmi_stub.json")
    drc = run_klt(drc_argv(doc, gds_path), work, env, ["uvx", "--from", klt_from, "klt"])
    deck_hash = ((drc.get("provenance") or {}).get("deck") or {}).get("content_hash")
    if deck_hash != coverage["content_hash"]:
        raise StageError(
            f"DRC through {klt_from} ran deck {deck_hash} but flow/drc-deck-coverage.json pins "
            f"{coverage['content_hash']} -- flow/check_records.py would refuse the record"
        )
    return drc


# --------------------------------------------------------------------------
# Timing gate
# --------------------------------------------------------------------------
def evaluate_timing(wns, tns, waiver: dict | None) -> tuple[str, str]:
    """Classify one corner's timing result. Pure function -- unit tested.

    Returns `(verdict, note)` where verdict is one of pass / fail / waived /
    unconstrained. This is the gate issue #11 requires the flow to own:
    `klt place-and-route` reports scalar WNS/TNS and has no pass/fail concept.

    The rules live in check_records (`pass_problem`, `waiver_problem`) so this
    classifier and the record lint can never disagree about what a `pass` or a
    `waived` verdict requires.
    """
    if not isinstance(wns, (int, float)) or not isinstance(tns, (int, float)):
        return "fail", "STA reported no numeric slack at this corner."
    if is_sentinel(wns):
        return "unconstrained", UNCONSTRAINED_NOTE
    if wns < 0:
        if waiver is None:
            return (
                "fail",
                f"Negative setup WNS ({wns} ns, TNS {tns} ns) at this corner and no waiver "
                "in flow/waivers.json.",
            )
        problem = waiver_problem(waiver)
        if problem:
            return (
                "fail",
                f"Negative setup WNS ({wns} ns, TNS {tns} ns) at this corner and the "
                f"flow/waivers.json entry is not a written waiver: {problem}.",
            )
        return (
            "waived",
            f"Negative setup WNS ({wns} ns, TNS {tns} ns) waived: "
            f"{waiver.get('reason', '').strip()}",
        )
    problem = pass_problem(wns, tns)
    if problem:
        return (
            "fail",
            f"Setup WNS {wns} ns at this corner but {problem}; the gate requires "
            "WNS >= 0 and TNS >= 0.",
        )
    return (
        "pass",
        f"Setup WNS {wns} ns, TNS {tns} ns -- non-negative at this corner, measured "
        "against a real constrained path.",
    )


# --------------------------------------------------------------------------
# Record writing
# --------------------------------------------------------------------------
def gap_digest(coverage: dict) -> list[dict]:
    return [
        {"id": gap["id"], "kind": gap["kind"], "summary": gap["summary"]}
        for gap in coverage.get("known_gaps", [])
        if isinstance(gap, dict)
    ]


def warnings_only_mismatches(lvs: dict) -> list[dict]:
    return [
        {
            "category": m.get("category"),
            "severity": m.get("severity"),
            "description": m.get("description"),
        }
        for m in lvs.get("mismatches", [])
        if m.get("severity") != "error"
    ]


def latest_record_for_corner(records_dir: Path, corner: str) -> str | None:
    """The newest already-committed record id for this corner, or `None`.

    Records are append-only: a re-run never edits or deletes what came before,
    it mints a new record that names its predecessor in `supersedes`. Filling
    that field in is what lets `flow/check_records.py` tell a *frozen* record
    (evidence of what the flow reported against an earlier revision of its own
    committed request documents) from a *stale* one (a standing claim whose
    inputs have since changed underneath it). Leaving it `None` -- as this
    script did before issue #59 -- meant any deliberate request change, such
    as adding the `power` block, retro-failed the freshness check on every
    record ever written.

    Record ids are `<YYYYMMDD>-<HHMMSS>-<sha>-<corner>`, so a lexical max over
    the same corner's ids is a chronological max.
    """
    if not records_dir.is_dir():
        return None
    ids = sorted(
        p.stem for p in records_dir.glob(f"*-{corner}.md") if p.stem.endswith(f"-{corner}")
    )
    return ids[-1] if ids else None


def read_record_meta(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    start = text.index("<!-- record-meta") + len("<!-- record-meta")
    return json.loads(text[start : text.index("-->", start)])


def latest_record_of_kind(records_dir: Path, corner: str, kind: str) -> str | None:
    """The newest committed record id of one kind and corner, or `None`.

    Scoped to the kind on purpose: `utmi-top` holds synthesis-only, physical
    and postlayout-verification records side by side, and a record must never
    name another kind in `supersedes` (that would exempt it from freshness).
    """
    if not records_dir.is_dir():
        return None
    ids = []
    for path in records_dir.glob(f"*-{corner}.md"):
        if not path.stem.endswith(f"-{corner}"):
            continue
        try:
            meta = read_record_meta(path)
        except (ValueError, json.JSONDecodeError):
            continue
        if meta.get("record_kind") == kind:
            ids.append(path.stem)
    return sorted(ids)[-1] if ids else None


POWER_CONNECTIVITY_UNREPORTED_NOTE = (
    "This run's `klt lvs` emitted no `power_connectivity` block at all, so the "
    "power/ground half of LVS was NOT verified by this record. `klt lvs`'s "
    "reference form here is `gate-level-verilog`, whose reference netlist "
    "carries no supply pins; the signal compare therefore drops the layout's "
    "supply nets rather than failing on them, and a bare `status: \"match\"` "
    "from that compare says nothing whatsoever about whether the design is "
    "powered. The separate check that does say something -- "
    "`power_connectivity`, klayout-tools#1964 -- is missing from this klt "
    "build. Treat this as UNVERIFIED, never as a pass: that conflation is the "
    "exact defect issue #59 was filed about."
)

POWER_CONNECTIVITY_NOTE = (
    "`klt lvs`'s power/ground half of the verdict (klayout-tools#1964), "
    "reported beside `status` and never folded into it. A signal-only "
    "`gate-level-verilog` compare cannot see supply nets at all, so "
    "`status: \"match\"` alone is NOT a full-LVS pass -- this flow gates on "
    "both, and treats a `mismatch` here as a gate failure and an `unchecked` "
    "or absent block as UNVERIFIED. `expected_nets` comes from the committed "
    "`request-lvs-utmi_stub.json`: it makes the check absolute (each supply "
    "pin must reach the net named here) rather than merely self-consistent "
    "across instances. `unchecked_expected_pins` names any declared pin the "
    "check never resolved -- a non-empty list means part of this verdict was "
    "silently not asked (klayout-tools#1978) and this flow fails on it. Note "
    "that `power_pins` can also over-report: klayout-tools#2076 -- a dangling "
    "signal output is admitted as a power pin when the design has no other "
    "carrier of that pin name."
)


def power_connectivity_meta(lvs: dict) -> dict:
    """Extract `klt lvs`'s power/ground verdict, distinguishing 'not reported'.

    `klt lvs` gained the `power_connectivity` block in klayout-tools#1964. A
    klt build predating it emits no such key -- which must NOT be read as
    "power is fine", so it is recorded as its own `"unreported"` status with
    the klt version that produced it, rather than defaulting to a pass.
    """
    block = lvs.get("power_connectivity")
    if not isinstance(block, dict):
        return {
            "status": "unreported",
            "reason": (
                "this `klt lvs` build emits no `power_connectivity` block "
                "(predates klayout-tools#1964)"
            ),
            "klt_version": (lvs.get("provenance") or {}).get("klt_version"),
            "power_pins": None,
            "instance_count": None,
            "expected_nets": None,
            "unchecked_expected_pins": None,
            "finding_count": None,
            "findings": [],
            "note": POWER_CONNECTIVITY_UNREPORTED_NOTE,
        }
    return {
        "status": block.get("status"),
        "reason": block.get("reason"),
        "klt_version": (lvs.get("provenance") or {}).get("klt_version"),
        "power_pins": block.get("power_pins"),
        "instance_count": block.get("instance_count"),
        "expected_nets": block.get("expected_nets"),
        "unchecked_expected_pins": block.get("unchecked_expected_pins"),
        "finding_count": block.get("finding_count"),
        "findings": [
            {
                "category": f.get("category"),
                "severity": f.get("severity"),
                "description": f.get("description"),
            }
            for f in (block.get("findings") or [])
            if isinstance(f, dict)
        ],
        "note": POWER_CONNECTIVITY_NOTE,
    }


def build_record_meta(
    *,
    record_id: str,
    corner: str,
    corners_run: list[str],
    corners_cfg: dict,
    subset_justification: str | None,
    synth: dict,
    par: dict,
    par_paths: dict[str, str],
    sta: dict,
    extract: dict,
    lvs: dict,
    drc: dict,
    coverage: dict,
    verdict: str,
    note: str,
    waiver: dict | None,
    inputs: list[dict],
    artifacts: list[dict],
    or_version: str | None,
    committed_copies: dict | None,
    supersedes: str | None,
) -> dict:
    return {
        "schema": RECORD_SCHEMA,
        "record_id": record_id,
        "experiment": EXPERIMENT,
        "corner": corner,
        "created_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_revision": git_revision(),
        "supersedes": supersedes,
        "design": {
            "hdl_toplevel": synth.get("hdl_toplevel", "utmi_stub"),
            "sources": ["rtl/utmi_stub.v"],
            "anchors_design_claim": False,
            "what_this_is": (
                "Toolchain plumbing only. rtl/utmi_stub.v is nine flip-flops with no "
                "combinational logic and no USB protocol behaviour whatsoever. This "
                "record anchors no design claim about the USB 2.0 PHY."
            ),
        },
        "corner_matrix": {
            "committed": list(corners_cfg.get("committed", [])),
            "run": list(corners_run),
            "subset_justification": subset_justification,
            "source": corners_cfg.get("source"),
        },
        "timing": {
            "corner": corner,
            "worst_slack_ns": sta.get("worst_slack_ns"),
            "total_negative_slack_ns": sta.get("total_negative_slack_ns"),
            "worst_hold_slack_ns": sta.get("worst_hold_slack_ns"),
            "total_negative_hold_slack_ns": sta.get("total_negative_hold_slack_ns"),
            "setup_violation_count": sta.get("setup_violation_count"),
            "hold_violation_count": sta.get("hold_violation_count"),
            "verdict": verdict,
            "waiver": waiver,
            "note": note,
            "measured_by": "klt sta against this corner's own routed DEF",
        },
        "stages": {
            "synthesize": {
                "status": "ok",
                "engine": synth.get("engine"),
                "engine_version": synth.get("engine_version"),
                "instance_count": synth.get("instance_count"),
                "area_um2": synth.get("area_um2"),
                "sequential_area_um2": synth.get("sequential_area_um2"),
                "instance_counts_by_type": synth.get("instance_counts_by_type"),
                "liberty_deck": synth.get("provenance", {}).get("deck"),
            },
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
                "clock_skew_ns": par.get("clock_skew_ns"),
                "def_path": rel_to_repo(par_paths.get("def") or ""),
                "gds_path": rel_to_repo(par_paths.get("gds") or ""),
                "as_built_netlist_path": rel_to_repo(par_paths.get("verilog") or ""),
                "layer_map": par.get("layer_map"),
                "power": par.get("power"),
                "power_note": (
                    "`klt place-and-route`'s own echo of what request.power actually "
                    "applied: the PDN straps/global-connect rules/tapcell and filler "
                    "masters this build was configured with. `pdn: false` means no "
                    "power grid was generated at all -- only the request.power-"
                    "independent row-rail followpin fallback (`row_rail.emitted`), "
                    "which alone leaves every row's rail on its own island."
                ),
                "committed_copies": committed_copies,
                "committed_copies_note": (
                    "Only the nominal corner's physical artifacts are copied into the "
                    "repo under layout/. Every other corner's DEF/GDS live in gitignored "
                    "scratch (flow/build/<corner>/), so the paths above are provenance, "
                    "not retrievable files -- regenerate them with flow/run_flow.py."
                ),
                "native_corner_sweep": par.get("corners"),
                "native_corner_sweep_note": (
                    "klt place-and-route's own pdk.sweep_corners breakdown for this "
                    "physical build: worst setup/hold slack per corner, no per-corner "
                    "TNS (klayout-tools#1866). Recorded as a cross-check against the "
                    "per-corner klt sta runs, which do report TNS."
                ),
            },
            "sta": {
                "status": sta.get("status"),
                "engine": sta.get("engine"),
                "engine_version": sta.get("engine_version"),
                "geometry_source": sta.get("geometry_source"),
                "liberty_deck": sta.get("provenance", {}).get("deck"),
            },
            "extract": {
                "status": extract.get("status"),
                "deck": extract.get("provenance", {}).get("deck"),
                "net_count": extract.get("net_count"),
                "pin_count": extract.get("pin_count"),
                "device_count": extract.get("device_count"),
                "abstracted_cells": extract.get("abstracted_cells"),
                "netlist_sha256": extract.get("netlist_sha256"),
            },
            "lvs": {
                "status": lvs.get("status"),
                "engine": lvs.get("engine"),
                "engine_version": lvs.get("environment", {}).get("engine_version"),
                "error_count": lvs.get("error_count"),
                "mismatch_count": lvs.get("mismatch_count"),
                "category_counts": lvs.get("category_counts"),
                "counts": lvs.get("counts"),
                "warnings_only_mismatches": warnings_only_mismatches(lvs),
                "power_connectivity": power_connectivity_meta(lvs),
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
                    "content_hash": drc.get("provenance", {}).get("deck", {}).get(
                        "content_hash"
                    ),
                    "klt_release": coverage.get("klt_release"),
                    "known_coverage_gaps": gap_digest(coverage),
                    "full_enumeration": "flow/drc-deck-coverage.json",
                },
                "coverage": drc.get("coverage", {}),
            },
        },
        "provenance": {
            "klt_version": drc.get("provenance", {}).get("klt_version"),
            "klt_version_by_stage": {
                name: (envelope.get("provenance") or {}).get("klt_version")
                for name, envelope in (
                    ("synthesize", synth),
                    ("place_and_route", par),
                    ("sta", sta),
                    ("extract", extract),
                    ("lvs", lvs),
                    ("drc", drc),
                )
            },
            "klayout_version": drc.get("provenance", {}).get("klayout_version"),
            "openroad_version": or_version,
            "yosys_version": synth.get("engine_version"),
            "pdk": par.get("provenance", {}).get("pdk"),
            "inputs": inputs,
            "artifacts": artifacts,
        },
        "tool_gaps": TOOL_GAPS,
    }


def render_lvs_counts(counts) -> str:
    if not isinstance(counts, dict):
        return f"- Counts: {counts}"
    rows = ["| | layout | reference | matched |", "| --- | --- | --- | --- |"]
    for kind in ("nets", "devices", "pins"):
        entry = counts.get(kind) or {}
        rows.append(
            f"| {kind} | {entry.get('layout')} | {entry.get('reference')} | "
            f"{entry.get('matched')} |"
        )
    return "\n".join(rows)


def committed_copies_line(par_stage: dict) -> str:
    copies = par_stage.get("committed_copies")
    if not copies:
        return (
            "none — this is not the nominal corner, so its DEF/GDS stay in gitignored "
            "scratch; the hashes above are provenance for a file you regenerate, not a "
            "file you retrieve"
        )
    return ", ".join(f"`{path}`" for path in sorted(copies))


def render_functional_verification(fv: dict) -> str:
    """Render the optional seventh stage's prose from its own record-meta block.

    `run_flow.py` never produces this stage -- `flow/postlayout_verify_utmi_stub.py`
    does, and then mints its record through `build_record_meta`/`render_record`
    here rather than hand-writing a second one. That is the whole point: per
    `flow/README.md`'s "Required fields", the JSON is what the lint reads and
    the prose is what a human reads, and they are generated together from one
    source so they cannot drift apart. Everything below is read out of the
    `functional_verification` stage dict; nothing is restated independently.
    """
    dut = fv.get("design_under_test") or {}
    library = fv.get("cell_library") or {}
    testbench = fv.get("testbench") or {}
    sources = library.get("sources") or {}
    source_lines = "\n".join(f"  - `{name}` — `{digest}`" for name, digest in sorted(sources.items()))
    copied_from = fv.get("physical_stages_copied_from")
    copied_line = (
        f"""
This record **supersedes** `{copied_from}` (per the append-only convention —
that record is untouched on disk, never edited or deleted). The
synthesis/place-and-route/STA/extraction/LVS/DRC measurements below are
copied from it **unchanged**, regenerated from its own committed `klt`
envelopes rather than restated by hand; the only new work this record adds is
the `functional_verification` stage.
"""
        if copied_from
        else ""
    )
    return f"""
## Post-layout functional verification — verdict: **{str(fv.get('status')).upper()}**
{copied_line}
**Claim**: `{testbench.get('source')}` — the same cocotb testbench that already
passed against the pre-layout RTL — also passes against `{dut.get('path')}`,
the post-layout as-built gate-level netlist this flow committed.

**Result**: **{str(fv.get('status')).upper()}** — {fv.get('passed_count')}/{fv.get('test_count')} tests, \
{fv.get('failed_count')} failed, {fv.get('skipped_count')} skipped.

- Engine: `{fv.get('engine')}` `{fv.get('engine_version')}`, cocotb \
`{fv.get('cocotb_version')}`, random seed `{fv.get('random_seed')}`.
- Design under test: `{dut.get('path')}` (`{dut.get('content_hash')}`) — {dut.get('role')}
- Testbench: `{testbench.get('module')}` from `{testbench.get('source')}`. {testbench.get('note')}
- Cell library: `{library.get('name')}` for `{library.get('pdk')}` \
(`{library.get('pdk_version')}`), model: {library.get('model')}.
- `USE_POWER_PINS`: **{'yes' if library.get('power_pins_modeled') else 'no'}**. \
{library.get('power_pins_note')}
- PDK-external sources, cited by content hash (not under `provenance.inputs`,
  which is reserved for files this repo's own freshness check can re-hash):

{source_lines}

**Why `{Path(str(dut.get('path'))).name}` and not the extracted SPICE netlist**: \
{dut.get('why_not_the_extracted_spice_netlist')}

**SDF back-annotation: {'yes' if fv.get('sdf_back_annotation') else 'no'}.** {fv.get('sdf_note')}

**Scope**: {fv.get('scope_note')}

**Driver**: `{fv.get('driver_script')}`. {fv.get('driver_script_note')}
"""


def render_record(meta: dict) -> str:
    timing = meta["timing"]
    stages = meta["stages"]
    drc = stages["drc"]
    lvs = stages["lvs"]
    functional = stages.get("functional_verification")
    functional_section = render_functional_verification(functional) if functional else ""
    physical_evidence_id = (functional or {}).get("physical_stages_copied_from")
    if physical_evidence_id:
        raw_evidence = f"""Every `klt` JSON envelope behind the *physical-flow* numbers above is
committed verbatim under
`flow/{EXPERIMENT}/artifacts/{physical_evidence_id}/` — the superseded
record's own artifact directory. Those files are unchanged and this record
does not duplicate them. This record's own new envelope is committed at
`{functional.get('raw_envelope_artifact')}`."""
    else:
        raw_evidence = f"""Every `klt` JSON envelope behind the numbers above is committed verbatim under
`flow/{EXPERIMENT}/artifacts/{meta['record_id']}/`."""

    gap_lines = "\n".join(
        f"  - `{gap['id']}` ({gap['kind']}) — {gap['summary']}"
        for gap in drc["deck"]["known_coverage_gaps"]
    )
    warn_lines = (
        "\n".join(
            f"  - `{m['category']}` ({m['severity']}) — {m['description']}"
            for m in lvs["warnings_only_mismatches"]
        )
        or "  - none"
    )
    skipped = drc["coverage"].get("rules_skipped") or []
    unruled = drc["coverage"].get("layers_in_stream_without_rules") or []

    power = lvs["power_connectivity"]
    power_finding_lines = (
        "\n".join(
            f"  - `{f['category']}` ({f['severity']}) — {f['description']}"
            for f in power["findings"]
        )
        or "  - none"
    )
    power_pins = power.get("power_pins")
    power_pin_text = ", ".join(f"`{p}`" for p in power_pins) if power_pins else "—"

    return f"""<!-- record-meta
{json.dumps(meta, indent=2)}
-->

# Record {meta['record_id']}

- **Record ID**: `{meta['record_id']}`
- **Corner**: `{meta['corner']}` (one of {len(meta['corner_matrix']['committed'])} committed corners)
- **Created**: {meta['created_utc']} at git revision `{meta['git_revision'][:12]}`
- **Supersedes**: {meta['supersedes'] or '—'}

## What this record is, and is not

**`rtl/utmi_stub.v` is toolchain plumbing. This record anchors no design
claim.** The design under test is nine flip-flops with no combinational
logic — a registered pass-through using UTMI signal *names* and none of UTMI's
behaviour. The point of running it through the full physical flow is to make
every tool failure unambiguously a *tool* failure. Nothing here says anything
about the USB 2.0 PHY's eventual area, timing, or correctness.
{functional_section}
## Design provenance

- Source: `rtl/utmi_stub.v`
- Top: `{meta['design']['hdl_toplevel']}`
- Synthesized cells: **{stages['synthesize']['instance_count']}** \
({stages['synthesize']['area_um2']} µm²)
- Liberty corner: `{(stages['synthesize']['liberty_deck'] or {}).get('name')}`

## Physical implementation

- `klt place-and-route` status `{stages['place_and_route']['status']}`, \
`stage_reached: {stages['place_and_route']['stage_reached']}`, seed \
`{stages['place_and_route']['seed']}`
- Die {stages['place_and_route']['die_area_um2']} µm², core \
{stages['place_and_route']['core_area_um2']} µm², utilization \
{stages['place_and_route']['utilization_pct']}%, wirelength \
{stages['place_and_route']['wirelength_um']} µm
- Routing DRC violations (TritonRoute): \
{stages['place_and_route']['route_drc_violation_count']}; post-repair antenna \
violations: {stages['place_and_route']['antenna_violation_count']}
- DEF: `{stages['place_and_route']['def_path']}`
- GDS: `{stages['place_and_route']['gds_path']}`
- As-built netlist: `{stages['place_and_route']['as_built_netlist_path']}`
- Committed copies in this repo: {committed_copies_line(stages['place_and_route'])}

## Timing — verdict: **{timing['verdict'].upper()}**

| Field | Value |
| --- | --- |
| `worst_slack_ns` (setup WNS) | `{timing['worst_slack_ns']}` |
| `total_negative_slack_ns` (setup TNS) | `{timing['total_negative_slack_ns']}` |
| `worst_hold_slack_ns` | `{timing['worst_hold_slack_ns']}` |
| `total_negative_hold_slack_ns` | `{timing['total_negative_hold_slack_ns']}` |
| setup / hold violation count | {timing['setup_violation_count']} / {timing['hold_violation_count']} |

{timing['note']}

Measured by: {timing['measured_by']}.

## DRC — verdict: **{str(drc['status']).upper()}** ({drc['violation_count']} violations)

- Deck: `{drc['deck']['name']}` (`{drc['deck']['engine']}` engine), content hash
  `{drc['deck']['content_hash']}`, shipped by klt
  `{(drc['deck']['klt_release'] or {}).get('package_version')}`
  (`{(drc['deck']['klt_release'] or {}).get('git_tag')}`).
- **Known coverage gaps of this deck revision** (full text, with sources, in
  `flow/drc-deck-coverage.json`):

{gap_lines}

- Per-run coverage, from this run's own envelope: {len(skipped)} rule(s) never
  executed because their layers are absent from this stream; {len(unruled)}
  layer(s) present in the stream that no rule in the deck references. Read the
  clean verdict together with both numbers, never alone.

## LVS — verdict: **{str(lvs['status']).upper()}**

- Engine: **`{lvs['engine']}`** (KLayout `{lvs['engine_version']}`,
  `NetlistComparer` graph-isomorphism compare, in-process).
- Errors: {lvs['error_count']}; total mismatch entries: {lvs['mismatch_count']}.
- Reference: {lvs['reference']}.

{render_lvs_counts(lvs['counts'])}

- Warnings-only mismatches (non-`error` severity), listed in full:

{warn_lines}

### Power/ground connectivity — verdict: **{str(power['status']).upper()}**

Read together with the LVS verdict above, never instead of it. The verdict
above is the **signal** compare only: its reference is a `gate-level-verilog`
netlist, which carries no supply pins, so that compare drops the layout's
supply nets rather than failing on them. A `MATCH` there is not evidence the
design is powered. This section (`power_connectivity`), not the LVS `status`
above, is this flow's power verdict. Read `net_correspondence`
as saying nothing whatsoever about power. Filed upstream as
klayout-tools#2136; see `flow/README.md`'s "The power-connectivity rule".

- Power/ground pins checked: {power_pin_text}
- Instances covered: {power['instance_count'] if power['instance_count'] is not None else '—'}
- Findings: {power['finding_count'] if power['finding_count'] is not None else '—'}
- Reason (only set when the check did not run): {power['reason'] or '—'}
- Reported by `klt` `{power['klt_version'] or 'unknown'}`.

{power_finding_lines}

- {power['note']}

## Extraction

- `klt extract` status `{stages['extract']['status']}`, deck
  `{(stages['extract']['deck'] or {}).get('name')}`
  (`{(stages['extract']['deck'] or {}).get('content_hash')}`)
- {stages['extract']['net_count']} nets, {stages['extract']['pin_count']} pins,
  {stages['extract']['device_count']} devices (zero by construction — every
  standard cell is a pin-only black box at this granularity).

## Corner matrix

- Committed: {', '.join(f'`{c}`' for c in meta['corner_matrix']['committed'])}
- Run: {', '.join(f'`{c}`' for c in meta['corner_matrix']['run'])}
- Subset justification: {meta['corner_matrix']['subset_justification'] or '— (full matrix run)'}
- Source: {meta['corner_matrix']['source']}

## Toolchain provenance

- `klt` {meta['provenance']['klt_version']}, KLayout
  {meta['provenance']['klayout_version']}, OpenROAD
  {meta['provenance']['openroad_version']}, Yosys
  {meta['provenance']['yosys_version']}
- PDK: {meta['provenance']['pdk']}

## Tool gaps filed upstream while producing this record

{chr(10).join(f'- {url}' for url in meta['tool_gaps'])}

## Raw evidence

{raw_evidence}
"""


def rebuild_manifest(records_dir: Path) -> None:
    lines = [
        "# Append-only record manifest. One line per record: <sha256>  <filename>.",
        "# flow/check_records.py fails if a listed record is missing or its hash has",
        "# changed, and (against origin/main) if a line here was removed or rewritten.",
    ]
    for record in sorted(records_dir.glob("*.md")):
        lines.append(f"{sha256_file(record)}  {record.name}")
    (records_dir / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--corners",
        help="comma-separated corner subset to run (default: the full committed matrix)",
    )
    parser.add_argument(
        "--subset-justification",
        default=None,
        help="required when --corners names fewer than the full committed matrix",
    )
    parser.add_argument("--dry-run", action="store_true", help="print the plan and exit")
    parser.add_argument(
        "--keep-build",
        action="store_true",
        help="keep flow/build/<corner>/ from a previous run instead of clearing it",
    )
    parser.add_argument(
        "--drc-klt-from",
        metavar="REQUIREMENT",
        default=None,
        help=(
            "run the DRC stage through `uvx --from REQUIREMENT klt` (default: the release "
            "flow/drc-deck-coverage.json pins); the other stages use the installed klt"
        ),
    )
    args = parser.parse_args(argv)

    corners_cfg = load_json(FLOW_DIR / "corners.json")
    coverage = load_json(FLOW_DIR / "drc-deck-coverage.json")
    drc_klt_from = args.drc_klt_from or pinned_drc_release(coverage)
    waivers = load_json(FLOW_DIR / "waivers.json").get("waivers", {})
    committed = list(corners_cfg["committed"])
    nominal = corners_cfg["nominal"]

    corners_run = [c.strip() for c in args.corners.split(",")] if args.corners else committed
    unknown = [c for c in corners_run if c not in committed]
    if unknown:
        print(f"run_flow: corner(s) not in the committed matrix: {unknown}", file=sys.stderr)
        return 2

    subset_justification = args.subset_justification
    if len(corners_run) < len(committed) and not subset_justification:
        print(
            "run_flow: --corners names a subset of the committed matrix; "
            "--subset-justification is required (flow/check_records.py enforces it too)",
            file=sys.stderr,
        )
        return 2

    log("flow/run_flow.py")
    log(f"  experiment : {EXPERIMENT}")
    log(f"  corners    : {', '.join(corners_run)}")
    log(f"  nominal    : {nominal} (its DEF/GDS/as-built netlist are committed to layout/)")
    log(f"  drc klt    : {drc_klt_from} (deck {coverage['content_hash'][:22]}...)")
    if args.dry_run:
        log("  dry run -- nothing executed")
        return 0

    for tool in ("klt", "uvx"):
        if shutil.which(tool) is None:
            print(
                f"run_flow: `{tool}` is not on PATH -- see docs/environment-setup.md",
                file=sys.stderr,
            )
            return 2

    env = dict(os.environ)
    env.setdefault("PDK", "sky130A")
    try:
        pdk_root = resolve_pdk_root(env)
    except StageError as exc:
        print(f"run_flow: {exc}", file=sys.stderr)
        return 2
    if pdk_root is None:
        print(
            "run_flow: could not resolve a PDK root (PDK_ROOT is unset and ~/.ciel does not hold "
            "the PDK). Set PDK_ROOT explicitly -- see docs/environment-setup.md",
            file=sys.stderr,
        )
        return 2
    or_version = openroad_version()

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    short_sha = git_revision()[:7]

    experiment_dir = FLOW_DIR / EXPERIMENT
    records_dir = experiment_dir / "records"
    artifacts_root = experiment_dir / "artifacts"
    records_dir.mkdir(parents=True, exist_ok=True)
    artifacts_root.mkdir(parents=True, exist_ok=True)

    # Input hashes are identical for every corner in one sweep -- the corner is
    # a parameter substituted into these files, not a different set of files.
    input_paths = [
        REPO_ROOT / "rtl" / "utmi_stub.v",
        FLOW_DIR / "request-synth-utmi_stub.json",
        FLOW_DIR / "request-par-utmi_stub.json",
        FLOW_DIR / "request-sta-utmi_stub.json",
        FLOW_DIR / "request-extract-utmi_stub.json",
        FLOW_DIR / "request-lvs-utmi_stub.json",
        FLOW_DIR / "request-drc-utmi_stub.json",
        FLOW_DIR / "corners.json",
        FLOW_DIR / "drc-deck-coverage.json",
    ]

    gate_failures: list[str] = []
    power_unverified: list[str] = []
    written: list[Path] = []
    verdict_tally: dict[str, list[str]] = {}

    for corner in corners_run:
        log("")
        log(f"== corner {corner} ==")
        work = BUILD_DIR / corner
        if work.exists() and not args.keep_build:
            shutil.rmtree(work)
        work.mkdir(parents=True, exist_ok=True)

        try:
            log("  [1/6] klt synthesize")
            synth = stage_synthesize(corner, work, env)

            log("  [2/6] klt place-and-route")
            par = stage_place_and_route(
                corner,
                work,
                synthesize_netlist_path(synth, work),
                env,
            )
            if not par.get("gds_path"):
                raise StageError(
                    f"place-and-route reached {par.get('stage_reached')!r} but emitted no "
                    "gds_path -- nothing downstream can run"
                )
            par_paths = {
                "def": envelope_path(par.get("def_path"), "place-and-route.def_path"),
                "gds": envelope_path(par.get("gds_path"), "place-and-route.gds_path"),
                "verilog": envelope_path(
                    par.get("verilog_path"), "place-and-route.verilog_path"
                ),
            }

            log("  [3/6] klt sta")
            sta = stage_sta(corner, work, par_paths["def"], env)

            log("  [4/6] klt extract")
            extract, extracted_netlist = stage_extract(work, par_paths["gds"], env)

            log("  [5/6] klt lvs")
            lvs = stage_lvs(work, extracted_netlist, par_paths["verilog"], env)

            log("  [6/6] klt drc")
            drc = stage_drc(work, par_paths["gds"], env, coverage, drc_klt_from)
        except StageError as exc:
            print(f"\nrun_flow: stage failed at corner {corner}:\n  {exc}", file=sys.stderr)
            return 2

        record_id = f"{stamp}-{short_sha}-{corner}"
        supersedes = latest_record_for_corner(records_dir, corner)
        artifacts_dir = artifacts_root / record_id
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        for name, envelope in (
            ("synthesize-report.json", synth),
            ("place-and-route-report.json", par),
            ("sta-report.json", sta),
            ("extract-report.json", extract),
            ("lvs-report.json", lvs),
            ("drc-report.json", drc),
        ):
            write_json(artifacts_dir / name, envelope)
        for name in (
            "request-synth.json",
            "request-par.json",
            "request-sta.json",
            "request-extract.json",
            "request-lvs.json",
        ):
            if (work / name).exists():
                shutil.copy2(work / name, artifacts_dir / name)

        committed_copies: dict | None = None
        if corner == nominal:
            LAYOUT_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(par_paths["gds"], LAYOUT_DIR / "utmi_stub.gds")
            shutil.copy2(par_paths["def"], LAYOUT_DIR / "utmi_stub.def")
            shutil.copy2(par_paths["verilog"], LAYOUT_DIR / "utmi_stub.asbuilt.v")
            shutil.copy2(extracted_netlist, LAYOUT_DIR / "utmi_stub.extracted.spice")
            committed_copies = {
                "layout/utmi_stub.gds": "routed GDS (DEF merged with the standard-cell GDS views)",
                "layout/utmi_stub.def": "routed DEF",
                "layout/utmi_stub.asbuilt.v": "as-built gate-level netlist (the LVS reference)",
                "layout/utmi_stub.extracted.spice": "layout-derived netlist (the LVS layout side)",
            }
            log(f"  committed nominal-corner artifacts to {rel_to_repo(LAYOUT_DIR)}/")

        verdict, note = evaluate_timing(
            sta.get("worst_slack_ns"),
            sta.get("total_negative_slack_ns"),
            waivers.get(corner),
        )

        artifacts = [
            {
                "path": f"flow/{EXPERIMENT}/artifacts/{record_id}/{p.name}",
                "content_hash": sha256_file(p),
            }
            for p in sorted(artifacts_dir.iterdir())
            if p.is_file()
        ]
        inputs = [
            {"path": rel_to_repo(p), "content_hash": sha256_file(p)}
            for p in input_paths
            if p.exists()
        ]
        if corner == nominal:
            for name in (
                "utmi_stub.gds",
                "utmi_stub.def",
                "utmi_stub.asbuilt.v",
                "utmi_stub.extracted.spice",
            ):
                artifacts.append(
                    {
                        "path": f"layout/{name}",
                        "content_hash": sha256_file(LAYOUT_DIR / name),
                    }
                )

        meta = build_record_meta(
            record_id=record_id,
            corner=corner,
            corners_run=corners_run,
            corners_cfg=corners_cfg,
            subset_justification=subset_justification,
            synth=synth,
            par=par,
            par_paths=par_paths,
            sta=sta,
            extract=extract,
            lvs=lvs,
            drc=drc,
            coverage=coverage,
            verdict=verdict,
            note=note,
            waiver=waivers.get(corner) if verdict == "waived" else None,
            inputs=inputs,
            artifacts=artifacts,
            or_version=or_version,
            committed_copies=committed_copies,
            supersedes=supersedes,
        )
        record_path = records_dir / f"{record_id}.md"
        record_path.write_text(render_record(meta), encoding="utf-8")
        written.append(record_path)
        log(f"  record -> {rel_to_repo(record_path)}")

        power_meta = meta["stages"]["lvs"]["power_connectivity"]
        power_status = power_meta["status"]
        log(
            f"  verdicts: timing={verdict}  drc={drc.get('status')}"
            f"({drc.get('violation_count')})  lvs={lvs.get('status')}"
            f"(errors={lvs.get('error_count')})  power_connectivity={power_status}"
        )
        verdict_tally.setdefault(verdict, []).append(corner)
        if verdict == "fail":
            gate_failures.append(f"{corner}: timing gate failed -- {note}")
        if drc.get("status") != "clean":
            gate_failures.append(
                f"{corner}: DRC is {drc.get('status')!r} with "
                f"{drc.get('violation_count')} violation(s)"
            )
        if lvs.get("status") != "match" or lvs.get("error_count"):
            gate_failures.append(
                f"{corner}: LVS is {lvs.get('status')!r} with "
                f"{lvs.get('error_count')} error(s)"
            )
        # The power/ground half of LVS is a verdict in its own right -- a
        # signal-only `match` is NOT evidence the design is powered (issue #59).
        if power_status == "mismatch":
            gate_failures.append(
                f"{corner}: LVS power connectivity is 'mismatch' with "
                f"{power_meta.get('finding_count')} finding(s)"
            )
        elif power_status != "match":
            power_unverified.append(f"{corner} ({power_status})")
        # A declared `expected_nets` pin the check never resolved produces no
        # finding at all -- indistinguishable from "checked and correct"
        # without this field (klayout-tools#1978). Gate on it, or declaring a
        # pin name with a typo in it would quietly buy a weaker verdict.
        unchecked_pins = power_meta.get("unchecked_expected_pins")
        if unchecked_pins:
            gate_failures.append(
                f"{corner}: LVS power connectivity never resolved declared "
                f"pin(s) {', '.join(unchecked_pins)} -- that half of "
                "request-lvs-utmi_stub.json's expected_nets went unchecked"
            )

    rebuild_manifest(records_dir)
    log("")
    log(f"wrote {len(written)} record(s); refreshed {rel_to_repo(records_dir)}/MANIFEST.sha256")

    log("")
    log("timing verdicts by corner:")
    for verdict in ("pass", "waived", "unconstrained", "fail"):
        corners_with = verdict_tally.get(verdict)
        if corners_with:
            log(f"  {verdict:<14} {', '.join(corners_with)}")

    if gate_failures:
        print("\nrun_flow: GATE FAILURES", file=sys.stderr)
        for failure in gate_failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1

    unconstrained = verdict_tally.get("unconstrained", [])
    if unconstrained:
        log("")
        log(
            f"no gate failed, but {len(unconstrained)} corner(s) are UNCONSTRAINED: "
            "STA had no constrained timing path to measure, so this run closed no "
            "timing at those corners. That is not a pass -- see each record's "
            "timing.note and klayout-tools#1865."
        )
    if power_unverified:
        log("")
        log(
            f"no gate failed, but LVS power connectivity is UNVERIFIED at "
            f"{len(power_unverified)} corner(s): {', '.join(power_unverified)}. "
            "The LVS `match` above is the signal compare only; its "
            "gate-level-verilog reference carries no supply pins, so it cannot "
            "see whether the design is powered. That is not a pass -- see each "
            "record's stages.lvs.power_connectivity and klayout-tools#1964."
        )
    if not unconstrained and not power_unverified:
        log("all gates passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
