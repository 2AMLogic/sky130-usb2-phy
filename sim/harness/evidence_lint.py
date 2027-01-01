"""Toolchain-free lint for the append-only analog evidence under sim/.

Needs only python3 and git: no klt, no ngspice, no PDK, never submits a job.

Per `sim/<slug>/records/<record-id>.md` it checks the record format, the
immutable netlist snapshot, and the evidence directory `corners/<record-id>/`
(request, raw klt envelope, testbench and matrix copies, per-corner logs,
`evidence.json`) -- every file present and matching its recorded SHA-256. A
PASS record is re-derived from the raw envelope: exactly the frozen matrix's
unique tuples (45 for the original matrix, 225 for the approved resistor-set matrix; the
frozen matrix must equal an approved configuration), each simulated successfully with
finite measurements inside the testbench bounds, a batch job id, and a request that is the sky130 matrix
(no gf180 path / `typical` / 125 C / +-10 % supply). Each evidence file is read once: the digest
the `evidence.json` file map is verified with is taken over bytes that are handed to the checks
that judge the file -- the frozen matrix (parsed once; its approved-configuration and PDK pin
check of every record and the PASS re-derivation share the one validated matrix), the testbench,
the request and the report -- so the verdict judges the bytes the manifest authenticated. Each
record is read once: its header check and, for a record citing stored evidence, its Stored
evidence table check share the one read.

A netlist snapshot needs a record of its own stem in every experiment. Where there is no
`testbench/tb.json` -- `diff-driver-pex`, whose testbenches are `tb-static.json` and `tb-sq.json`
-- no corner record format applies, so `lint_all` checks `netlist-snapshots/` against the names
of the `records/*.md` files alone (`record_files`, the listing both record lints take their ids
from): a snapshot left by a run that never minted its record fails there too.

A cited artifact manifest is read, hashed and parsed once per invocation (`manifest_reader`),
however many records and campaign summaries cite it: every citation of a path is judged against
the digest and entries of that one read, its expected sha256 and its own tables separately.

A stored campaign summary (`sim/<slug>/campaigns/<name>.md`, `run_store_evidence.py`) is a
standalone evidence record: `check_campaign_summaries` judges every one of them by the same
`check_stored_summary` -- a manifest cited by sha256 and a Stored evidence table listing exactly
its objects -- whatever testbench configuration its experiment has, with or without a
`records/<name>.md` of its own. The Monte Carlo lint leaves these files to that check and
reports only a legacy `campaigns/<id>/` evidence directory that no record cites.

`sim/pdk-pins.json` is read once per invocation (`lint_all`), the first time a committed record
is judged against a pin: every corner record's frozen matrix and every Monte Carlo record's PDK
identity are judged through one lazy reader (`matrix.pin_reader`), so a run decides every record
by the same pin document, and a run that only checks stored citations never opens the file.

Append-only is enforced against an explicit base ref (`--base-ref`, CI passes
FLOW_LINT_BASE_REF): any added file under records/, netlist-snapshots/ or
corners/ is fine; a modified, deleted, renamed or type-changed one fails, and
an unresolvable base ref FAILS (a shallow clone must not silently skip it).
"""

from __future__ import annotations

import argparse
import errno
import functools
import json
import os
import re
from collections.abc import Callable
from pathlib import Path

from . import append_only as ao, artifact_manifest as am, integrity, matrix as mx, results as rs

REQUIRED_FIELDS = ("Record ID", "Status", "Claim", "Netlist provenance", "Corner matrix run",
                   "Statistical convention", "Result", "Links", "Timestamp / author", "Supersedes")
CORNER_LOG_RE = re.compile(r"^(?P<p>[a-z]+(?:_[a-z]+)?)_(?P<t>-?\d+(?:\.\d+)?)c_(?P<v>\d+\.\d\d)v\.log$")
EVIDENCE_PATH_RE = re.compile(r"^(sim/[^/]+/(records|netlist-snapshots|corners|campaigns)/|manifests/artifacts/)")
MANIFEST_CITE_RE = re.compile(r"(manifests/artifacts/[\w.-]+\.manifest\.json) \(manifest sha256 `([0-9a-f]{64})`\)")
STORED_ROW_RE = re.compile(r"^\| `([^`]+)` \| (\d+) \| `([0-9a-f]{64})` \|$", re.MULTILINE)
UNREADABLE_EVIDENCE = "PASS record lacks readable corners/tb/request/report evidence"
#: The JSON members of a committed corner record the lint judges itself: the frozen matrix of every
#: record, and the testbench, request and report a PASS verdict is re-derived from.
CORNER_INPUTS = frozenset({"corners.json", "tb.json", "request.json", "report.json"})


def missing_file(path: Path) -> FileNotFoundError:
    """The error reading an absent `path` raises, for a finding about a file that is neither listed
    in the evidence file map nor on disk (the member checks report nothing for it)."""
    return FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(path))


def check_append_only(repo: Path, base_ref: str) -> list[str]:
    """Only additions are allowed under sim/*/{records,netlist-snapshots,corners,campaigns}/.

    A thin naming of the shared rule: merge-base diff, fail-closed on an
    unresolvable base ref. `flow/check_records.py` calls the same
    implementation (issue #276), so the two evidence lints cannot disagree
    about what "append-only" means.
    """
    mb, problems = ao.resolve_merge_base(repo, base_ref)
    if mb is not None:
        problems = ao.check_paths_append_only(
            repo, mb, ("sim", "manifests"), EVIDENCE_PATH_RE.match, base_ref)
    return [f"append-only: {problem}" for problem in problems]


def manifest_cite(text: str) -> tuple[str, str] | None:
    """The first manifest citation in `text` as `(repo-relative manifest path, cited sha256)`."""
    m = MANIFEST_CITE_RE.search(text)
    return (m.group(1), m.group(2)) if m else None


#: None for a missing file, otherwise (digest, manifest, errors). A failed read has no digest.
ManifestReader = Callable[[Path], "tuple[str | None, dict | None, list[str]] | None"]


def manifest_reader() -> ManifestReader:
    """A lazy reader of the cited artifact manifests for one lint invocation.

    Each path is read, hashed and parsed the first time it is asked for and never again, so the
    digest and the entries come from the same bytes and every citation of the path is judged
    against them: a manifest replaced while the lint runs cannot be accepted under two digests.
    Failed reads are cached too. A later invocation reads the files anew.
    """
    @functools.cache
    def read(path: Path) -> tuple[str | None, dict | None, list[str]] | None:
        if not path.is_file():
            return None
        raw, data, errors = am.read_manifest(path)
        digest = integrity.sha256_bytes(raw) if raw is not None else None
        return digest, data, errors

    return read


def load_cited_manifest(cite: tuple[str, str], ident: str, repo: Path,
                        read_manifest: ManifestReader | None = None) -> tuple[dict | None, list[str]]:
    """`(manifest, problems)` for a citation `manifest_cite` returned.

    The cited file must exist under `repo` and hash to the cited sha256. `read_manifest` is the
    invocation's reader (`manifest_reader`); without one the file is read for this citation
    alone. Either way it is read once: the digest and the parsed entries come from the same
    bytes, so a manifest replaced between a hash read and a parse read cannot be accepted as one
    version and checked as another. A failed read produces a finding without a digest comparison.
    A bad hash or an invalid entry still leaves the parsed manifest available for the caller's
    checks.
    """
    read_manifest = read_manifest if read_manifest is not None else manifest_reader()
    loaded = read_manifest(repo / cite[0])
    if loaded is None:
        return None, [f"{ident}: cited manifest {cite[0]} is missing"]
    digest, data, errs = loaded
    problems = []
    if digest is not None and digest != cite[1]:
        problems.append(f"{ident}: manifest sha256 does not match the one cited")
    problems += [f"{ident}: {e}" for e in errs]
    return data, problems


def check_stored_table(text: str, ident: str, data: dict) -> list[str]:
    """The "Stored evidence" table in `text` must list exactly the manifest `data`'s objects."""
    rows = {(n, int(sz), sh) for n, sz, sh in STORED_ROW_RE.findall(text)}
    stored = {(e.get("name"), e["size"], e["sha256"]) for e in data["entries"] if isinstance(e, dict)
              and "size" in e and "sha256" in e}
    problems = []
    if not stored <= rows:
        problems.append(f"{ident}: Stored evidence table lacks manifest object(s) "
                        f"{sorted(n or '?' for n, _, _ in stored - rows)[:3]}")
    extra = {r for r in rows - stored if r[1] != 0}
    if extra:
        problems.append(f"{ident}: Stored evidence table lists object(s) not in the manifest "
                        f"{sorted(n for n, _, _ in extra)[:3]}")
    return problems


def check_cited_evidence(cite: tuple[str, str], text: str, ident: str, repo: Path,
                         read_manifest: ManifestReader | None = None) -> tuple[dict | None, list[str]]:
    """`(manifest, problems)` for stored evidence: the cited manifest (`load_cited_manifest`), then
    the "Stored evidence" table in `text` against it.

    The caller selects `cite` (a record reads its Links alone). The table is compared whenever
    there is a manifest, including one with a wrong digest or invalid entries. The manifest is
    returned so a further check judges the same entries as the table."""
    data, problems = load_cited_manifest(cite, ident, repo, read_manifest)
    if data is not None:
        problems += check_stored_table(text, ident, data)
    return data, problems


def check_stored_summary(text: str, ident: str, repo: Path,
                         read_manifest: ManifestReader | None = None) -> list[str]:
    """A record/summary whose bytes live in the artifact store: it must cite a manifest in the repo
    (by sha256) and its "Stored evidence" table must list exactly the manifest's objects."""
    cite = manifest_cite(text)
    if cite is None:
        return [f"{ident}: no manifest citation (manifests/artifacts/<name>.manifest.json (manifest sha256 `...`))"]
    return check_cited_evidence(cite, text, ident, repo, read_manifest)[1]


def cited_evidence_sha256(links: str, rid: str, problems: list[str]) -> str | None:
    """Return the first evidence.json digest in Links, recording a finding if absent."""
    match = re.search(r"evidence\.json sha256 `([0-9a-f]{64})`", links)
    if match:
        return match.group(1)
    problems.append(f"{rid}: Links must cite the evidence.json sha256")
    return None


def check_evidence_dir(cdir: Path, rid: str, record_sha_of_manifest: str | None,
                       keep: Callable[[str], bool] | None = None) -> tuple[list[str], dict | None, dict[str, bytes]]:
    """`(problems, manifest, kept)` for the evidence directory `cdir` and its `evidence.json`; the
    manifest is None when the file is missing, unreadable or not a JSON object.

    `evidence.json` is read once: when the record cites its sha256, the digest is taken over those
    bytes and the same bytes are parsed, so a manifest replaced between a hash read and a parse
    read cannot be accepted under the cited digest and its members checked against another's file
    map. A wrong digest is reported, and the parsed manifest is still returned for the member
    checks.

    Each member is read once too: its digest is taken over the bytes read, and a member whose
    name `keep` accepts is handed back in `kept` as those same bytes, so a caller's own check of
    that file judges what the file map was verified against rather than a file replaced since
    (a second read could hand it either version). A member `keep` does not name is hashed and
    dropped; without `keep`, `kept` is empty."""
    problems: list[str] = []
    kept: dict[str, bytes] = {}
    manifest_path = cdir / "evidence.json"
    if not manifest_path.is_file():
        return [f"{rid}: {cdir.name}/evidence.json missing"], None, kept
    try:
        raw = manifest_path.read_bytes()
    except OSError as exc:
        return [f"{rid}: unreadable JSON {manifest_path.name} ({exc})"], None, kept
    if record_sha_of_manifest and integrity.sha256_bytes(raw) != record_sha_of_manifest:
        problems.append(f"{rid}: evidence.json sha256 does not match the one cited in the record's Links")
    m = integrity.load_json_bytes(raw, manifest_path.name, problems, rid)
    if not isinstance(m, dict):
        return problems, None, kept
    if m.get("record_id") != rid:
        problems.append(f"{rid}: evidence.json record_id is {m.get('record_id')!r}")
    files = m.get("files")
    if not isinstance(files, dict):
        return problems + [f"{rid}: evidence.json has no files map"], m, kept
    on_disk = {p.name for p in cdir.iterdir() if p.name != "evidence.json"}
    for name in sorted(set(files) - on_disk):
        problems.append(f"{rid}: referenced evidence {name} is missing")
    for name in sorted(on_disk - set(files)):
        problems.append(f"{rid}: unreferenced file {name} in evidence directory")
    for name, digest in files.items():
        if name in on_disk:
            raw = (cdir / name).read_bytes()
            if integrity.sha256_bytes(raw) != digest:
                problems.append(f"{rid}: {name} sha256 mismatch (evidence was altered)")
            if keep is not None and keep(name):
                kept[name] = raw
    return problems, m, kept


def check_pass_record(exp_dir: Path, cdir: Path, rid: str, m: dict, matrix: mx.Matrix,
                      inputs: dict[str, bytes]) -> list[str]:
    """Re-derive the verdict of a PASS record from the raw envelope, against its frozen `matrix` as
    the matrix loader validated it (an approved configuration of its full expansion).

    `inputs` holds the testbench, request and report bytes as `check_evidence_dir` read them to
    verify the file map, so the verdict judges the files that were verified rather than whatever a
    later open of each would hand back."""
    problems: list[str] = []
    try:
        tb = json.loads(integrity.read_text_bytes(inputs["tb.json"]))
        request = json.loads(integrity.read_text_bytes(inputs["request.json"]))
        report = json.loads(integrity.read_text_bytes(inputs["report.json"]))
    except KeyError as exc:
        return [f"{rid}: {UNREADABLE_EVIDENCE} ({missing_file(cdir / exc.args[0])})"]
    except ValueError as exc:
        return [f"{rid}: {UNREADABLE_EVIDENCE} ({exc})"]
    # The matrix must be the one this record's experiment variant, evidence manifest and (for
    # resistor-set matrices) section mapping name.
    try:
        tb = rs.resolve_tb(tb, m.get("variant"))
    except rs.VariantError as exc:
        return [f"{rid}: {exc}"]
    manifest_id = m.get("matrix_id", mx.LEGACY_ID)
    if tb["matrix_id"] != matrix.matrix_id or manifest_id != matrix.matrix_id:
        problems.append(f"{rid}: testbench/manifest matrix id "
                        f"{tb['matrix_id']!r}/{manifest_id!r} != corners.json {matrix.matrix_id!r}")
    if matrix.matrix_id != mx.LEGACY_ID:
        sections = m.get("sections")
        want = {s: mx.section_parameters(s) for s in matrix.process}
        got = {s: {k: v for k, v in (d or {}).items() if k != "includes"} for s, d in (sections or {}).items()} \
            if isinstance(sections, dict) else None
        if got != want:
            problems.append(f"{rid}: evidence.json section mapping is missing or differs from the approved "
                            "section -> (MOS, resistor set, capacitor set) map")
        elif any(d.get("includes") is None for d in sections.values()):
            problems.append(f"{rid}: evidence.json section mapping lacks the resolved library includes")
        pin = (m.get("pdk") or {})
        if pin.get("lib_sha256") != matrix.pdk.get("lib_sha256") or \
                pin.get("open_pdks_commit") != matrix.pdk.get("open_pdks_commit"):
            problems.append(f"{rid}: evidence PDK identity differs from the pin in corners.json")
    problems += [f"{rid}: request: {p}" for p in mx.check_request(request, matrix)]
    if request.get("backend") != "batch" or m.get("backend") != "batch":
        problems.append(f"{rid}: a PASS record must come from the batch backend")
    if len(m.get("results", [])) != matrix.expected_points:
        problems.append(f"{rid}: evidence.json lists {len(m.get('results', []))} results, "
                        f"expected {matrix.expected_points}")
    results, errs = rs.evaluate(report, matrix.points(), tb)
    problems += [f"{rid}: {e}" for e in errs]
    report_job_id = rs.job_id(report)
    if not report_job_id or report_job_id != m.get("job_id"):
        problems.append(f"{rid}: batch job id missing or inconsistent with evidence.json")
    snap = exp_dir / "netlist-snapshots" / f"{rid}.spice"
    if snap.is_file() and (report.get("environment") or {}).get("netlist_sha256") != integrity.sha256_file(snap):
        problems.append(f"{rid}: snapshot sha256 differs from the netlist hash in the klt envelope")
    for r in results:
        if f"{r['corner_id']}.log" not in m["files"]:
            problems.append(f"{rid}: raw log for {r['corner_id']} missing")
    for name in m["files"]:
        if name.endswith(".log") and not CORNER_LOG_RE.match(name):
            problems.append(f"{rid}: log name {name} does not parse as <process>_<temp>c_<supply>v.log")
    if [r["status"] for r in m.get("results", [])] != [r["status"] for r in results]:
        problems.append(f"{rid}: evidence.json results disagree with the raw report")
    return problems


def lint_experiment(exp_dir: Path, read_pins: Callable[[], dict] | None = None,
                    read_manifest: ManifestReader | None = None) -> list[str]:
    """Problems with one experiment's corner records.

    `read_pins` is the invocation's reader of sim/pdk-pins.json (`mx.pin_reader`), shared with
    every other experiment of both record families; without one this experiment gets its own.
    `read_manifest` (`manifest_reader`) is shared, and defaulted, the same way.
    """
    problems: list[str] = []
    read_pins = read_pins if read_pins is not None else mx.pin_reader()
    read_manifest = read_manifest if read_manifest is not None else manifest_reader()
    records, rids = record_files(exp_dir)
    for rec in records:
        rid = rec.stem
        fields, text, errs = integrity.check_record_header(rec, rec.parent, REQUIRED_FIELDS)
        problems += errs
        if fields is None:
            continue
        status = fields.get("Status")
        if not (exp_dir / "netlist-snapshots" / f"{rid}.spice").is_file():
            problems.append(f"{rid}: netlist-snapshots/{rid}.spice missing")
        cdir = exp_dir / "corners" / rid
        cite = manifest_cite(fields.get("Links", ""))
        if cite is not None:
            # Other fields can cite related runs. Links identifies this record's stored evidence.
            problems += check_cited_evidence(cite, text, rid, exp_dir.parent.parent, read_manifest)[1]
            if cdir.exists():
                problems.append(f"{rid}: corners/{rid}/ is committed but the record cites stored evidence")
            continue
        if not cdir.is_dir():
            problems.append(f"{rid}: corners/{rid}/ missing")
            continue
        cited = cited_evidence_sha256(fields.get("Links", ""), rid, problems)
        errs, m, inputs = check_evidence_dir(cdir, rid, cited,
                                             keep=lambda name: name in CORNER_INPUTS)
        problems += errs
        if m is None:
            continue
        if m.get("status") != status:
            problems.append(f"{rid}: record Status {status} != evidence.json status {m.get('status')}")
        # Any record, PASS or FAIL, freezes an approved matrix and is judged against the PDK pin it
        # ran under. It is parsed once, from the bytes the member check hashed, and shared: the
        # PASS re-derivation grades the same validated matrix the pin check saw. Absent is only a
        # PASS record's problem; anything else is reported here.
        frozen, matrix_err = None, None
        raw = inputs.get("corners.json")
        if raw is not None:
            try:
                frozen = mx.from_bytes(raw)
            except (OSError, ValueError, mx.MatrixError) as exc:
                matrix_err = exc
                problems.append(f"{rid}: frozen corners.json is not an approved matrix ({exc})")
            else:
                bad_pin = mx.pin_problem(frozen.pdk, rid, read_pins)
                if bad_pin:
                    problems.append(f"{rid}: frozen corners.json: {bad_pin}")
        if status == "PASS" and not errs:
            if frozen is None:
                # Member checks already report unlisted paths. Preserve the missing-file error
                # when the matrix is absent and those checks passed.
                matrix_err = matrix_err if matrix_err is not None else missing_file(cdir / "corners.json")
                problems.append(f"{rid}: {UNREADABLE_EVIDENCE} ({matrix_err})")
            else:
                problems += check_pass_record(exp_dir, cdir, rid, m, frozen, inputs)
        if status == "FAIL" and m.get("status") == "FAIL" and not m.get("problems"):
            problems.append(f"{rid}: FAIL record must state its problems")
    for sub in ("netlist-snapshots", "corners"):
        problems += uncited_entries(exp_dir / sub, rids)
    return problems


def record_files(exp_dir: Path) -> tuple[list[Path], set[str]]:
    """`(paths, stems)`: the experiment's `records/*.md` in name order, and the stems they carry.

    The stems are the ids an entry of a snapshot or evidence directory is cited under
    (`uncited_entries`). They come from the file names alone: a record whose header a lint
    rejects, or whose experiment no record lint reads, still cites its entries. A missing
    `records/` has none.
    """
    records = exp_dir / "records"
    paths = sorted(records.glob("*.md")) if records.is_dir() else []
    return paths, {p.stem for p in paths}


def uncited_entries(directory: Path, rids: set[str]) -> list[str]:
    """One problem per entry of the evidence `directory` whose stem is not in `rids`, sorted.

    A missing directory has none. A regular `.md` file under `campaigns/` is a standalone
    summary, judged by `check_campaign_summaries`, and is skipped here.
    """
    campaigns = directory.name == "campaigns"
    return [f"{directory.name}/{p.name}: no summary record cites it"
            for p in (sorted(directory.iterdir()) if directory.is_dir() else [])
            if p.stem not in rids and not (campaigns and p.suffix == ".md" and p.is_file())]


def check_campaign_summaries(experiments: list[Path], read_manifest: ManifestReader) -> list[str]:
    """Problems with every stored campaign summary of `experiments`, each named by its experiment.

    `experiments` is the invocation's sorted listing of `sim/` (`lint_all`); an entry without a
    `campaigns/` directory is skipped.

    A regular `sim/<slug>/campaigns/<name>.md` (`run_store_evidence.py`) is a standalone
    evidence record: `check_stored_summary` judges its manifest citation and Stored evidence
    table on their own, whether or not a `records/<name>.md` or any prose names it, and in an
    experiment with a corner testbench, a Monte Carlo testbench, both or neither. Prose that
    explains how a campaign was used is not parsed: a summary no record mentions, a superseded
    run kept for its stored bytes, is checked like any other. Each summary is read once, and
    each manifest they cite once through `read_manifest` (`manifest_reader`).
    """
    problems: list[str] = []
    for exp in (p for p in experiments if (p / "campaigns").is_dir()):
        repo = exp.parent.parent
        for summary in sorted((exp / "campaigns").glob("*.md")):
            if not summary.is_file():
                continue
            ident = f"campaigns/{summary.name}"
            try:
                text = summary.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                problems.append(f"{exp.name}: {ident}: unreadable campaign summary ({exc})")
                continue
            problems += [f"{exp.name}: {p}" for p in check_stored_summary(text, ident, repo, read_manifest)]
    return problems


def lint_all(sim_dir: Path = mx.SIM_DIR) -> list[str]:
    """Problems with every experiment under `sim_dir`: the corner records, then the stored
    campaign summaries (every experiment's, once), then the Monte Carlo records.

    The first pass also takes, in the same name order, each experiment that has a
    `netlist-snapshots/` and no `testbench/tb.json`: its snapshots must each share a stem with a
    `records/*.md` file (`record_files`), and nothing else of it is judged there -- no header
    check, no `corners/` scan.

    One pin reader (`mx.pin_reader`) serves the whole invocation -- both record families -- and
    is read lazily, so a tree with no committed record never opens sim/pdk-pins.json; the next
    invocation reads the file anew. One `manifest_reader`
    likewise serves every citation of all three passes. `sim_dir` is listed once, and all three
    passes select their experiments from that one sorted listing.
    """
    problems: list[str] = []
    read_pins = mx.pin_reader()
    read_manifest = manifest_reader()
    for matrix_id, cfg in mx.APPROVED_MATRICES.items():
        path = sim_dir / cfg["file"]
        if matrix_id != mx.LEGACY_ID and not path.is_file():
            continue  # optional supplemental matrix
        try:
            mx.load_by_id(matrix_id, sim_dir=sim_dir)
        except mx.MatrixIdMismatch as exc:
            problems.append(str(exc))
        except (OSError, ValueError) as exc:
            problems.append(f"{path.name}: {exc}")
    experiments = sorted(sim_dir.iterdir())
    for exp in experiments:
        snapshots = exp / "netlist-snapshots"
        if (exp / "testbench" / "tb.json").is_file():
            found = lint_experiment(exp, read_pins, read_manifest)
        elif snapshots.is_dir():
            found = uncited_entries(snapshots, record_files(exp)[1])
        else:
            continue
        problems += [f"{exp.name}: {p}" for p in found]
    problems += check_campaign_summaries(experiments, read_manifest)
    from . import mismatch_lint  # imported here: it imports this module

    for exp in (p for p in experiments if (p / "testbench" / "mc.json").is_file()):
        problems += [f"{exp.name}: {p}" for p in mismatch_lint.lint_experiment(exp, read_pins, read_manifest)]
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Analog evidence-record lint (toolchain-free).")
    ap.add_argument("--base-ref", default=None, help="git ref the append-only rule is enforced against")
    ap.add_argument("--no-append-only", action="store_true", help="skip the git check (unit tests / local format check)")
    args = ap.parse_args(argv)
    problems = lint_all()
    if not args.no_append_only:
        problems += check_append_only(mx.REPO_ROOT, args.base_ref or "")
    for p in problems:
        print(f"FAIL {p}")
    print("analog evidence lint: " + ("FAILED" if problems else "OK"))
    return 1 if problems else 0
