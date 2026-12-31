#!/usr/bin/env python3
"""Shared helpers for this repo's digital-flow drivers. Nothing here is a driver.

`flow/run_synth_utmi_top.py`, `flow/run_physical_utmi_top.py` and
`flow/postlayout_verify_utmi_top.py` import this module for what they have in
common: running `klt` (`run_klt`), resolving and chaining the committed
request documents (`resolve_*` / `chain_*`), the pinned-PDK root, the record
selector (`latest_record_of_kind`), the timing and power verdicts
(`evaluate_timing`, `power_connectivity_meta`) and the small I/O helpers. The
analog layout records (`layout/analog/run_checks_common.py`) import it for the
PDK root, the git revision and `rebuild_manifest`.

This file used to end in `main`, which ran `rtl/utmi_stub.v` through all six
stages and minted the `smoke-utmi_stub` records. That path was retired in
#1013 once the real UTMI top had its own drivers, and the stub records stand
frozen: `flow/check_records.py` no longer asks freshness of them. To run a
trivial design through the flow again, `git show` this file at `366e3231`
(the last revision that still had the driver), or hand-run the `klt` chain
the `flow/request-*-utmi_stub.json` documents describe.

Every stage goes through `klt` -- never a raw `openroad`/`klayout` subprocess
(CLAUDE.md) -- and no parameter is ever invented: a resolver loads a fresh
copy of a committed template and substitutes the corner and the chained paths
into it, nothing else.

One stage, `klt drc`, has no request-document surface in the klt release
that runs it (0.5.0, the one `flow/drc-deck-coverage.json` pins the curated
deck to), so its committed documents carry a repo-local
`usb2phy.flow.drc-invocation/1` schema that `drc_argv` translates into argv.
It is deliberately NOT labelled as a `klt` schema.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FLOW_DIR = REPO_ROOT / "flow"
BUILD_DIR = FLOW_DIR / "build"  # gitignored scratch

sys.path.insert(0, str(FLOW_DIR))
from record_projections import (  # noqa: E402  (path set above on purpose)
    RECORD_SCHEMA as RECORD_SCHEMA,
    is_sentinel,
    parse_record_meta,
    pass_problem,
)

# Appended, never inserted at the front: `sim/check_records.py` would shadow
# the flow lint for anything that imports it by name.
sys.path.append(str(REPO_ROOT / "sim"))
from harness.integrity import prefixed_sha256_file as sha256_file  # noqa: E402

sys.path.insert(0, str(REPO_ROOT / "sim" / "harness"))
import pdk_pin  # noqa: E402  (path set above on purpose; the shared pinned-PDK search, #304)

# The sky130_fd_sc_hd Verilog models both gate-level verification drivers
# compile, relative to the PDK variant's `libs.ref`. Order matters:
# `primitives.v` comes first, and each driver appends its DUT after these.
CELL_MODELS = (
    "sky130_fd_sc_hd/verilog/primitives.v",
    "sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v",
)

UNCONSTRAINED_NOTE = (
    "OpenSTA returned its unconstrained sentinel: no constrained path was timed."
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


def json_bytes(data) -> bytes:
    """The bytes `write_json` writes, so one document can be serialized once
    and the same bytes handed to every consumer."""
    return (json.dumps(data, indent=2, sort_keys=False) + "\n").encode("utf-8")


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(data))


def rel_to_repo(path: str | Path) -> str:
    p = Path(path)
    try:
        return str(p.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(p)


def rtl_sources() -> list[str]:
    """The sorted, repo-relative `rtl/usb_*.v` in the tree, listed afresh per call."""
    return sorted(rel_to_repo(p) for p in (REPO_ROOT / "rtl").glob("usb_*.v"))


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
    repo -- the drivers always run `klt` with a cwd inside `flow/build/`.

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
    `flow/build/<tag>/`, where `run_synth_utmi_top.py` writes its request. The netlist was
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
    (`run_physical_utmi_top.py` passes the real top's), `gds_path` is the
    resolved path the stage chains. An optional flag is emitted only when its
    key is present and truthy. An absent `engine` selects klt's `curated` deck,
    the engine both committed templates pin.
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
def resolve_synth(template_text: str) -> dict:
    """Resolve a `klt.synthesize.request/1` template into a runnable request.

    Pure: parses `template_text`, the committed template's UTF-8 text as its
    driver read it from disk once (issue #1049), and changes exactly one
    thing -- `sources`, each rewritten from its committed `flow/`-relative
    path into an absolute one so the build directory cannot change which RTL a
    request means. Every other field, `pdk.corner` included, passes through
    exactly as committed, in the committed key order. Every call returns a
    fresh document.
    """
    request = json.loads(template_text)
    request["sources"] = [str((FLOW_DIR / src).resolve()) for src in request["sources"]]
    return request


def resolve_par(template: Path, corner: str, netlist: str) -> dict:
    """Resolve a `klt.place-and-route.request/1` template for one corner.

    Pure: loads a fresh copy of `template` (each driver passes its own) and
    substitutes exactly two fields -- `pdk.corner` and the synthesized
    `netlist` the stage chains in. `pdk.sweep_corners` is left exactly as
    committed: the request asks the built-at-this-corner design to be
    re-timed across the whole committed matrix in one OpenSTA session. Its
    per-corner rows are recorded as a cross-check against the separate
    per-corner `klt sta` run.
    """
    request = load_json(template)
    request["pdk"]["corner"] = corner
    return chain_par(request, netlist)


def resolve_sta(template: Path, corner: str, def_path: str) -> dict:
    """Resolve a `klt.sta.request/1` template for one corner and its routed DEF.

    Pure, like `resolve_par`: substitutes `pdk.corner` and the `def` the stage
    chains in, nothing else.
    """
    return bind_sta(load_json(template), corner, def_path)


def bind_sta(request: dict, corner: str, def_path: str) -> dict:
    """`resolve_sta`'s substitutions, on a template the driver already loaded.

    For a driver that reads the template itself to hash the same bytes (issue
    #1726). Changes `request` in place and returns it.
    """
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
# Timing gate
# --------------------------------------------------------------------------
def evaluate_timing(wns, tns) -> tuple[str, str]:
    """Classify one corner's timing result. Pure function -- unit tested.

    Returns `(verdict, note)` where verdict is one of pass / fail /
    unconstrained. This is the gate issue #11 requires the flow to own:
    `klt place-and-route` reports scalar WNS/TNS and has no pass/fail concept.

    The rule lives in record_projections (`pass_problem`) so this classifier and the
    record lint can never disagree about what a `pass` verdict requires.
    """
    if not isinstance(wns, (int, float)) or not isinstance(tns, (int, float)):
        return "fail", "STA reported no numeric slack at this corner."
    if is_sentinel(wns):
        return "unconstrained", UNCONSTRAINED_NOTE
    if wns < 0:
        return (
            "fail",
            f"Negative setup WNS ({wns} ns, TNS {tns} ns) at this corner.",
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
# Record helpers the drivers share
# --------------------------------------------------------------------------
def gap_digest(coverage: dict) -> list[dict]:
    return [
        {"id": gap["id"], "kind": gap["kind"], "summary": gap["summary"]}
        for gap in coverage.get("known_gaps", [])
        if isinstance(gap, dict)
    ]


def render_toolchain_provenance(provenance: dict) -> str:
    """The toolchain section of a physical or post-layout record, without a final newline."""
    return f"""## Toolchain provenance

- klt by stage: `{json.dumps(provenance['klt_version_by_stage'])}`
- KLayout {provenance['klayout_version']}, OpenROAD {provenance['openroad_version']}
- PDK: {json.dumps(provenance['pdk'])}"""


def read_record_meta(path: Path) -> dict:
    return parse_record_meta(path.read_text(encoding="utf-8"))


def latest_record_with_meta(records_dir: Path, corner: str, kind: str) -> tuple[str, dict] | None:
    """The newest committed record of one kind and corner, as `(id, meta)`, or `None`.

    Scoped to the kind on purpose: `utmi-top` holds synthesis-only, physical
    and postlayout-verification records side by side, and a record must never
    name another kind in `supersedes` (that would exempt it from freshness).

    Candidates are read newest first and the search stops at the first match,
    so a caller that needs the record's fields takes them from here instead of
    reading the file again.
    """
    if not records_dir.is_dir():
        return None
    for path in sorted(records_dir.glob(f"*-{corner}.md"), key=lambda p: p.stem, reverse=True):
        # `glob` reads `corner` as a pattern; the corner asked for is literal.
        if not path.stem.endswith(f"-{corner}"):
            continue
        try:
            meta = read_record_meta(path)
        except (ValueError, json.JSONDecodeError):
            continue
        if meta.get("record_kind") == kind:
            return path.stem, meta
    return None


def latest_record_of_kind(records_dir: Path, corner: str, kind: str) -> str | None:
    """The id alone of `latest_record_with_meta`, for a `supersedes` field."""
    latest = latest_record_with_meta(records_dir, corner, kind)
    return latest[0] if latest else None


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


def rebuild_manifest(records_dir: Path) -> None:
    lines = [
        "# Append-only record manifest. One line per record: <sha256>  <filename>.",
        "# flow/check_records.py fails if a listed record is missing or its hash has",
        "# changed, and (against origin/main) if a line here was removed or rewritten.",
    ]
    for record in sorted(records_dir.glob("*.md")):
        lines.append(f"{sha256_file(record)}  {record.name}")
    (records_dir / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
