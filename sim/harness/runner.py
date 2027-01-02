"""Run one experiment's PVT grid through `klt sim` and mint an evidence record.

The full grid (45 or 225 points, per the approved matrix the experiment/variant names) always goes to the batch backend, requested explicitly
(`--backend batch` on the klt command line *and* `backend` in the request). A
backend error fails the run: there is no local fallback for a grid. A local
backend exists only for single-corner debug probes that are never recorded.

The live testbench and matrix are each read once, before the request is built, and
the bytes those reads supplied are the copies the record freezes: an edit to either
file while the grid runs cannot archive inputs the run did not use.
"""

from __future__ import annotations

import datetime as _dt
import getpass
import json
import os
import shutil
import subprocess
from collections.abc import Iterable
from pathlib import Path

from . import HARNESS_VERSION, evidence_store as es, matrix as mx, pdk_pin, results as rs, spec_limits
from .integrity import read_text_bytes, sha256_bytes
from .evidence_store import StoreUnavailable  # noqa: F401  (re-exported for the CLI)

KLT = "klt"
WORK_DIR = mx.SIM_DIR / ".work"


class RunError(RuntimeError):
    pass


def lib_section_includes_bytes(lib_bytes: bytes) -> dict[str, list[str]]:
    """`.lib <section>` -> the `.include` targets between it and its `.endl`.

    Decode the captured bytes as `Path.read_text(errors="replace")` would, using the
    locale encoding, universal newlines and replacement characters for undecodable bytes.

    Every section declaration gets a key, empty ones included, so the mapping's keys are
    also the set of section names the library makes available."""
    out: dict[str, list[str]] = {}
    cur = None
    for line in read_text_bytes(lib_bytes, errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].lower() == ".lib":
            cur = parts[1]
            out.setdefault(cur, [])
        elif parts and parts[0].lower() == ".endl":
            cur = None
        elif cur is not None and parts and parts[0].lower() == ".include":
            out[cur].append(line.split(None, 1)[1].strip().strip('"'))
    return out


def expected_includes(section: str) -> list[str]:
    mos, res, cap = mx.SECTION_MAP[section]
    rc = f"r+c/res_{res}__cap_{cap}"
    return [f"corners/{mos}.spice", f"{rc}.spice", f"{rc}__lin.spice", f"corners/{mos}/specialized_cells.spice"]


def section_evidence(inc: dict[str, list[str]], sections) -> tuple[dict, list[str]]:
    """Return resolved includes per section and mismatches against the approved section map.

    `lib_section_includes_bytes` builds the input mapping from library bytes using the
    locale encoding, universal newlines and replacement characters for undecodable bytes."""
    ev, bad = {}, []
    for s in sections:
        got = inc.get(s)
        ev[s] = {**mx.section_parameters(s), "includes": got}
        if got != expected_includes(s):
            bad.append(f"{s}: library includes {got}, expected {expected_includes(s)}")
    return ev, bad


def check_env_with_sections(matrix: mx.Matrix) -> tuple[dict, list[str]]:
    """Confirm, on this host, the PDK, model library and corner sections, from one read of the library.

    Returns the `--check-env` fields and the name of every `.lib` section the library declares:
    the matrix's own, and any other, which a caller may need (the Monte Carlo campaigns name
    `tt_mm` and its siblings; no base matrix lists them). The library is read once -- its section
    mapping is parsed from the captured bytes and `lib_sha256` is their digest -- so a library
    replaced on disk after that read cannot be checked as one file and recorded as another."""
    _, pdk, commit, _ = pdk_pin.resolve_pinned_tree(
        matrix.pdk["name"], pdk_pin.ngspice_tree,
        pin=matrix.pdk["open_pdks_commit"], error=RunError,
    )
    lib = pdk / matrix.pdk["lib"]
    if not lib.is_file():
        raise RunError(f"model library missing: {lib}")
    lib_bytes = lib.read_bytes()
    inc = lib_section_includes_bytes(lib_bytes)
    missing = [s for s in matrix.process if s not in inc]
    if missing:
        raise RunError(f"{lib} has no .lib section(s) {missing}")
    sections, bad = section_evidence(inc, matrix.process)
    if bad:
        raise RunError("pinned library section mapping differs from the approved one: " + "; ".join(bad[:3]))
    return ({"path": str(pdk), "lib": str(lib), "lib_sha256": sha256_bytes(lib_bytes),
             "open_pdks_commit": commit, "sections_present": list(matrix.process), "sections": sections},
            list(inc))


def check_env(matrix: mx.Matrix) -> dict:
    """The `--check-env` fields of `check_env_with_sections`: the PDK, model library and corner
    sections on this host."""
    return check_env_with_sections(matrix)[0]


def verified_pdk(matrix: mx.Matrix, env: dict) -> dict:
    """The one PDK identity a run grades against and records, or a refusal of this host's library.

    `env` is the preflight result for `matrix` (`check_env`), which has already held the tree to
    the pinned open_pdks revision. The digest that same read measured is compared here with the
    matrix's `lib_sha256`: a library that is not the pinned one is a `RunError`. Both runners call
    this before they stage or submit anything, and each uses the returned identity for its record's
    `pdk` field (the Monte Carlo runner for its execution-host check too), so a record cannot
    carry an identity its run was not checked against. The identity is the matrix's PDK name and
    relative library path, the verified revision and the measured digest."""
    if env["lib_sha256"] != matrix.pdk["lib_sha256"]:
        raise RunError("installed PDK differs from the pin in sim/corners.json "
                       f"(open_pdks {env['open_pdks_commit']}, lib sha {env['lib_sha256']})")
    return {"name": matrix.pdk["name"], "open_pdks_commit": env["open_pdks_commit"],
            "lib_sha256": env["lib_sha256"], "lib": matrix.pdk["lib"]}


def _git(*args: str) -> str:
    r = subprocess.run(["git", "-C", str(mx.REPO_ROOT), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def git_metadata() -> dict:
    """The `git` field of an evidence record: the full HEAD and whether the tree is dirty."""
    return {"head": _git("rev-parse", "HEAD"), "dirty": bool(_git("status", "--porcelain"))}


def tool_version(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
        return (r.stdout or r.stderr).strip().splitlines()[0]
    except (OSError, IndexError):
        return "unavailable"


def allocate_record_id(records_dir: Path, now: _dt.datetime) -> str:
    sha = _git("rev-parse", "--short=7", "HEAD") or "0000000"
    rid = f"{now:%Y%m%d-%H%M%S}-{sha}"
    if (records_dir / f"{rid}.md").exists():
        raise RunError(f"record {rid} already exists; records are append-only (wait a second)")
    return rid


def invoke_klt(workdir: Path, backend: str, pdk_root: str | None = None) -> tuple[dict, str, int]:
    request_path, outdir = workdir / "request.json", workdir / "klt-out"
    cmd = [KLT, "sim", str(request_path), "--format", "json", "-o", str(outdir), "--backend", backend]
    if backend == "batch":
        # wait out a fleet capacity refusal instead of failing the recorded run (2am#6872)
        cmd += ["--wait-for-capacity", "600"]
    try:
        # pin the submitting host's klt to the checked install (local environment only; a request
        # field would be shipped to the fleet): with two installs of the PDK variant on the host
        # klt otherwise takes the first search-root match, which may not be the pinned build
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              env={**os.environ, "PDK_ROOT": pdk_root} if pdk_root else None)
    except FileNotFoundError as exc:
        raise RunError("klt not found on PATH") from exc
    try:
        report = json.loads(proc.stdout)
        if not isinstance(report, dict):
            raise ValueError("not an object")
    except ValueError as exc:
        output = proc.stderr if proc.stderr.strip() else proc.stdout
        raise RunError(
            f"klt sim ({backend}) produced no JSON report (exit {proc.returncode}); "
            f"{backend_failure_reason(output)}\n"
            f"stderr tail:\n{output[-1500:]}"
        ) from exc
    return report, proc.stderr or "", proc.returncode


#: Longest backend-failure reason a record states: the record is committed to a public repo and
#: the renderer keeps each problem on one line.
REASON_MAX_CHARS = 400


def _json_error(text: str) -> dict | None:
    """The `error` object of the first JSON object in `text` that carries one, else None.

    `klt: warning:` lines may precede the object, so every `{` is tried as its start."""
    decode = json.JSONDecoder().raw_decode
    for i, c in enumerate(text):
        if c == "{":
            try:
                obj, _ = decode(text, i)
            except ValueError:
                continue
            if isinstance(obj, dict) and isinstance(obj.get("error"), dict):
                return obj["error"]
    return None


def backend_failure_reason(output: str) -> str:
    """One line naming why `klt sim` printed no report, for the record's failure bullet.

    A refused request comes back as a JSON object with an `error` member -- its `message`, led by
    its `code` where the backend names one -- after any `klt: warning:` lines. Any other output
    (a traceback) is its non-empty lines joined on one line, keeping the end where the exception
    is; no output says so. The stored `klt-stderr.txt` keeps the error text: this reason and the
    last 1500 characters of the output."""
    text = output.strip()
    if not text:
        return "no output on stderr or stdout"
    err = _json_error(text)
    if err is not None:
        code = " ".join(str(err.get("code") or "").split())
        message = " ".join(str(err.get("message") or "").split())
        reason = f"{code}: {message}" if code and message else code or message
        if reason:
            return reason if len(reason) <= REASON_MAX_CHARS else reason[:REASON_MAX_CHARS - 3] + "..."
    return " | ".join(" ".join(ln.split()) for ln in text.splitlines() if ln.strip())[-REASON_MAX_CHARS:]


def compose_snapshot(deck: bytes, includes: Iterable[tuple[str, bytes]]) -> bytes:
    """The frozen netlist snapshot body, in the one shared format every runner emits.

    The deck's bytes, then for each include a `\n* ---- included: <path> ----\n` banner
    followed by the included file's bytes. Inlining is what makes the snapshot reproduce the
    simulated circuit (a deck whose DUT sits behind an `.include` has no device cards alone)
    and keeps its bytes distinct from the deck staged into the artifact store. The artifact
    manifest check would flag a byte-identical snapshot as a duplicate.
    """
    parts = [deck]
    for name, data in includes:
        parts.extend((f"\n* ---- included: {name} ----\n".encode(), data))
    return b"".join(parts)


def snapshot_body(base: Path, netlist: str, includes: list[str]) -> bytes:
    """Read the circuit files and compose them in the shared snapshot format."""
    included_bytes = ((name, (base / name).read_bytes()) for name in includes)
    return compose_snapshot((base / netlist).read_bytes(), included_bytes)


def write_snapshot(bench_dir: Path, rid: str, body: bytes) -> Path:
    """Write the frozen circuit to an append-only snapshot."""
    return es.write_new(bench_dir / "netlist-snapshots" / f"{rid}.spice", body)


def write_evidence(exp_dir: Path, rid: str, parts: dict) -> Path:
    """Store the run's raw outputs in the artifact store; commit the snapshot + records/<rid>.md.

    Nothing is written under sim/<bench>/ or manifests/ unless the put succeeded; on a store
    failure the staged files stay under sim/.work/.stage/ and StoreUnavailable is raised.

    The checks before the put only save a wasted upload. The manifest, the snapshot and the record
    are each created exclusively (`es.write_new`), in that order: one that another run with this
    id published during the put is kept, and this run stops there with what it had already
    published left in place (StoreUnavailable for the manifest, RunError for the other two).
    """
    bench = exp_dir.name
    snap = exp_dir / "netlist-snapshots" / f"{rid}.spice"
    rec = exp_dir / "records" / f"{rid}.md"
    for p in (snap, rec, exp_dir / "corners" / rid):
        if p.exists():
            raise RunError(f"{p} exists; evidence is append-only")
    files = {"request.json": parts["request_bytes"], "tb.json": parts["tb_bytes"],
             "corners.json": parts["matrix_bytes"], "klt-stderr.txt": parts["stderr"].encode()}
    if parts.get("report") is not None:
        files["report.json"] = (json.dumps(parts["report"], indent=2) + "\n").encode()
    files.update(parts["logs"])
    manifest = dict(parts["manifest"])
    manifest["snapshot_sha256"] = sha256_bytes(parts["body"])
    stored = es.store_run(bench, rid, WORK_DIR / ".stage" / bench / rid, files, manifest)
    try:
        write_snapshot(exp_dir, rid, parts["body"])
        es.write_new(rec, render_record(rid, manifest, stored, parts))
    except FileExistsError as exc:
        raise RunError(str(exc)) from exc
    return rec


#: Record prose used when a testbench declares no `record` block: the harness
#: smoke wording. Experiments that make real electrical claims override these
#: (see `tb["record"]` in sim/README.md); the defaults must not change.
SMOKE_RECORD_DEFAULTS = {
    "netlist_provenance": "schematic-level hand netlist (harness smoke deck); no layout, no PHY block",
    "statistical_convention": "not applicable (deterministic operating-point corners, no Monte Carlo)",
    "bounds": "the harness-only bounds in tb.json",
    "footer": "No design claim: this record is harness evidence only.",
}


def _measurement_ranges(m: dict) -> list[str]:
    """Per-measurement min/max over the corners that produced a value, with the corner ids.

    Empty (no header either) when no corner produced a measurement."""
    groups: dict[str, list[tuple]] = {}
    for r in m["results"]:
        for n, v in r["measurements"].items():
            groups.setdefault(n, []).append((v, r["corner_id"]))
    if not groups:
        return []
    rows = []
    for n, vals in sorted(groups.items()):
        lo, hi = min(vals), max(vals)
        rows.append(f"| `{n}` | {len(vals)} | {lo[0]:.6g} (`{lo[1]}`) | {hi[0]:.6g} (`{hi[1]}`) |")
    return ["| measurement | corners with a value | min (corner) | max (corner) |", "|---|---|---|---|"] + rows


def render_record(rid: str, m: dict, stored: tuple[str, list[dict]], parts: dict) -> str:
    """The record text. `stored` is the published store manifest's sha256 and rows (`es.store_run`)."""
    manifest_sha, rows = stored
    matrix_id = m.get("matrix_id", mx.LEGACY_ID)
    matrix_file = mx.APPROVED_MATRICES[matrix_id]["file"]
    rel = f"sim/{m['experiment']}"
    ok = sum(1 for r in m["results"] if r["status"] == "ok")
    meta = {**SMOKE_RECORD_DEFAULTS, **(parts.get("record_meta") or {})}
    detailed = bool(meta.get("detailed"))
    if not m["problems"]:
        problem_note = ""
    elif detailed:
        # Detailed records list every failure in their own section; only the count goes here.
        problem_note = f"; {len(m['problems'])} problem(s)"
    else:
        # Smoke wording, byte-identical to records minted before `detailed` existed.
        problem_note = f"; problems: {'; '.join(m['problems'][:5])}"
    lines = [
        f"# {m['experiment']} -- {rid}", "",
        f"- **Record ID**: {rid}",
        f"- **Status**: {m['status']}",
        f"- **Claim**: {parts['claim']}",
        f"- **Netlist provenance**: {meta['netlist_provenance']}",
        f"- **Corner matrix run**: {len(m['results'])} points = process {{{', '.join(m['axes']['process'])}}} x "
        f"temperature {{{', '.join(f'{t:g}' for t in m['axes']['temperature_c'])}}} C x supply "
        f"{{{', '.join(f'{v:g}' for v in m['axes']['supply_v'])}}} V (sim/{matrix_file}"
        f"{', matrix ' + matrix_id if matrix_id != mx.LEGACY_ID else ''}); full matrix, no subset",
        f"- **Statistical convention**: {meta['statistical_convention']}",
        f"- **Result**: {m['status']} -- {ok}/{len(m['results'])} corners simulated with finite measurements inside "
        f"{meta['bounds']}{problem_note}",
        f"- **Links**: {rel}/testbench/, {rel}/netlist-snapshots/{rid}.spice, "
        f"{es.manifest_citation(m['experiment'], rid, manifest_sha)}",
        f"- **Timestamp / author**: {m['started_utc']} / {m['author']}",
        f"- **Supersedes**: {parts.get('supersedes') or '(none)'}",
        "", "## Provenance", "",
        f"- backend: `{m['backend']}`; batch job id: `{m['job_id'] or 'none'}`",
        f"- klt: `{m['klt_version']}`; ngspice (execution host, from report): `{m['engine_version']}`",
        f"- PDK: `{m['pdk'].get('name')}` open_pdks `{m['pdk'].get('open_pdks_commit')}`; "
        f"model library sha256 `{m['pdk'].get('lib_sha256')}`",
        f"- harness {HARNESS_VERSION}; repo HEAD `{m['git']['head']}` dirty={m['git']['dirty']}",
    ]
    lines += es.stored_record_section(m['experiment'], rid, rows)
    if meta.get("method"):
        lines += ["", "## Method", ""] + [f"- {x}" for x in meta["method"]]
    if detailed:
        ranges = _measurement_ranges(m)
        lines += ["", "## Measurement ranges over the grid", ""]
        if ranges:
            lines += ranges
        else:
            lines += ["No corner produced a measurement; the ranges table is omitted."]
        if meta.get("corner_table"):
            cols = meta["corner_table"]
            lines += ["", "## Per-corner selection", ""]
            if ranges:
                lines += ["| corner | " + " | ".join(f"`{c}`" for c in cols) + " |",
                          "|---|" + "---|" * len(cols)]
                for r in m["results"]:
                    cells = [f"{r['measurements'][c]:.6g}" if c in r["measurements"] else "-" for c in cols]
                    lines.append(f"| `{r['corner_id']}` | " + " | ".join(cells) + " |")
            else:
                lines += ["No corner produced a measurement; the per-corner table is omitted."]
        lines += ["", "## Failures (corner id: measurement and value)", ""]
        lines += [f"- {p}" for p in m["problems"]] if m["problems"] else ["- none"]
    sl = parts.get("spec_limits") or {}
    if sl.get("mapping"):
        lines += ["", "## Spec limits (envelope) and harness cross-check", "",
                  "The request declared `measurements[].limits` generated from the ratified row "
                  "table `signoff/spec/analog-rows.json` (sim/harness/spec_limits.py), so `klt sim` "
                  "itself graded each bound per corner (column *envelope*). The harness re-derived "
                  "the same verdicts post-hoc from the tb.json checks (column *harness*); any "
                  "disagreement is listed under Failures and fails this record."]
        if sl.get("summary"):
            lines += [""] + spec_limits.render_cross(sl["summary"], sl["mapping"])
        else:
            lines += ["", "No corners ran: no envelope verdict exists to cross-check "
                      "(the limits were declared in the request)."]
    lines += ["", meta["footer"], ""]
    return "\n".join(lines)


def run(experiment: str, backend: str, record: bool, subset: dict, supersedes: str = "",
        runner_version_check: str | None = None, variant: str | None = None,
        hosts: int | None = None) -> int:
    exp_dir = mx.SIM_DIR / experiment
    tb_path = exp_dir / "testbench" / "tb.json"
    if not tb_path.is_file():
        raise RunError(f"no experiment {experiment!r}: {tb_path} missing")
    tb_bytes = tb_path.read_bytes()
    tb_raw = json.loads(read_text_bytes(tb_bytes))
    try:
        tb = rs.resolve_tb(tb_raw, variant)
        matrix, matrix_bytes = mx.load_by_id_with_bytes(tb["matrix_id"])
    except (rs.VariantError, mx.MatrixError) as exc:
        raise RunError(str(exc)) from exc
    body = snapshot_body(exp_dir / "testbench", tb["netlist"], tb.get("include", []))

    full = not any(subset.values())
    if record and not full:
        raise RunError("a subset run cannot be recorded; drop --corner/--temp/--supply or pass --no-write")
    if record and backend != "batch":
        raise RunError("recorded evidence requires the batch backend (full grids never run locally)")
    if backend != "batch" and full:
        raise RunError("the full grid must go through the batch backend; use --corner/--temp/--supply "
                       "for a single-corner local debug probe")

    if record:
        es.preflight()  # fail closed before simulating: recorded bytes go to the artifact store only
    env = check_env(matrix)  # submitting host: fails early if the pin is wrong
    pdk = verified_pdk(matrix, env)

    request = rs.build_request(tb, matrix, backend=backend, process=subset.get("process"),
                               temperature_c=subset.get("temperature_c"), supply_v=subset.get("supply_v"),
                               runner_version_check=runner_version_check, hosts=hosts)
    try:
        spec_map = spec_limits.apply(request, experiment, tb)
    except spec_limits.SpecLimitError as exc:
        raise RunError(f"spec limits: {exc}") from exc
    if full:
        problems = mx.check_request(request, matrix)
        if problems:
            raise RunError("resolved request is not the sky130 matrix: " + "; ".join(problems))
    now = _dt.datetime.now(_dt.timezone.utc)
    rid = allocate_record_id(exp_dir / "records", now)
    work = WORK_DIR / experiment / rid
    work.mkdir(parents=True, exist_ok=True)
    (work / request["netlist"]).write_bytes(body)
    request_bytes = (json.dumps(request, indent=2) + "\n").encode()
    (work / "request.json").write_bytes(request_bytes)

    corners = request["corners"]
    points = [(process, temp, supply) for process, temp, supply in matrix.points()
              if process in corners["process"] and temp in corners["temperature_c"]
              and supply in corners["supply_v"][matrix.supply_source]]
    print(f"experiment {experiment}: {len(points)} point(s), backend {backend}, record {rid if record else '(none)'}")

    if record:
        base = {
            "schema": "sky130-usb2-phy.sim.evidence/1", "record_id": rid, "experiment": experiment,
            "matrix_id": matrix.matrix_id, "variant": variant, "sections": env.get("sections"),
            "harness_version": HARNESS_VERSION, "backend": backend, "axes": {
                "process": list(matrix.process), "temperature_c": list(matrix.temperature_c),
                "supply_v": list(matrix.supply_v)},
            "started_utc": now.isoformat(timespec="seconds"), "author": f"{getpass.getuser()} (agent)",
            "git": git_metadata(), "klt_version": tool_version([KLT, "--version"]),
            "pdk": pdk,
        }
        parts = {"body": body, "request_bytes": request_bytes, "tb_bytes": tb_bytes,
                 "matrix_bytes": matrix_bytes, "claim": tb["claim"], "supersedes": supersedes,
                 "record_meta": tb.get("record") or {},
                 "logs": {}, "stderr": "", "report": None,
                 "spec_limits": {"mapping": spec_map}}

    try:
        report, stderr, code = invoke_klt(work, backend,
                                         str(Path(env["path"]).parent) if env.get("path") else None)
    except RunError as exc:
        # Backend failure: never fall back to a local grid. Preserve the attempt.
        print(f"BACKEND ERROR: {exc}")
        if record:
            parts["stderr"] = str(exc)
            parts["manifest"] = dict(base, status="FAIL", job_id=None, engine_version=None,
                                     problems=[f"backend error: {str(exc).splitlines()[0]}"],
                                     results=[{"corner_id": mx.corner_id(*p), "status": "missing",
                                               "measurements": {}} for p in points])
            print(f"failed attempt recorded: {write_evidence(exp_dir, rid, parts)}")
        return 2

    index = rs.index_corners(report)
    results, problems = rs.evaluate(index, points, tb)
    if spec_map:
        disagreements, cross_summary = spec_limits.cross_check(index, results, tb, spec_map)
        problems += disagreements
        if record:
            parts["spec_limits"]["summary"] = cross_summary
    jid = rs.job_id(report)
    if backend == "batch" and not jid:
        problems.append("batch run but the report carries no remote job id")
    if backend == "batch":
        pv = (report.get("provenance") or {}).get("pdk") or {}
        env_rep = report.get("environment") or {}
        if env_rep.get("models_lib_sha256") != matrix.pdk["lib_sha256"]:
            problems.append("execution host model library sha256 "
                            f"{env_rep.get('models_lib_sha256')} != pinned {matrix.pdk['lib_sha256']}")
        if matrix.pdk["open_pdks_commit"] not in str(pv.get("version", "")):
            problems.append(f"execution host PDK version {pv.get('version')!r} != pinned open_pdks commit")

    for p, r in zip(points, results):
        c = index.last.get(mx.key(*p))
        art = ((c or {}).get("artifacts") or {}).get("log")
        if c is not None and art and Path(art).is_file():
            data = Path(art).read_bytes()  # read in both modes: a read error must surface
            if record:
                parts["logs"][f"{r['corner_id']}.log"] = data
        elif c is not None:
            problems.append(f"{r['corner_id']}: raw ngspice log not retrievable ({art!r})")
    status = "PASS" if not problems else "FAIL"
    for p, r in zip(points, results):
        print(f"  {r['corner_id']:<18} {r['status']:<7} " + "  ".join(f"{k}={v:.4g}" for k, v in r["measurements"].items()))
    print(f"status {status}; job id {jid}; problems: {len(problems)}")
    for pr in problems[:10]:
        print("  -", pr)

    if record:
        parts.update(report=report, stderr=stderr)
        parts["manifest"] = dict(base, status=status, job_id=jid,
                                 engine_version=(report.get("environment") or {}).get("engine_version"),
                                 problems=problems, results=results, klt_exit_code=code)
        print(f"record: {write_evidence(exp_dir, rid, parts)}")
        shutil.rmtree(work / "klt-out", ignore_errors=True)
    return 0 if status == "PASS" else 1
