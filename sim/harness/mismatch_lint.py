"""Toolchain-free lint for the append-only mismatch Monte Carlo evidence under sim/.

Needs only python3: no klt, no ngspice, no PDK, never submits a job. Per
`sim/<experiment>/records/<record-id>.md` of an experiment with `testbench/mc.json` it checks the
record format, the evidence directory `campaigns/<record-id>/` (every file present and matching
its SHA-256, via evidence_lint.check_evidence_dir) and re-derives the verdict from the raw
files: the requests (batch, one `*_mm` corner, mismatch only, staged pinned models), the deck
hashes against the klt reports, the negative-control deck against the nominal deck put through
the runner's own transformation (`mismatch.apply_control_replacements`), the executed-PDK
identity, the pairing hashes in each sample set, and the grading of every `klt yield` report
(`mismatch.grade`). A PASS record cannot survive any of these; a FAIL record must state its
problems.

Each committed campaign member the verdict is derived from is read once, and every check judges
the bytes the file map verified: the file-map digest, the klt report's netlist hash and the
nominal/control skew comparison (decks); the report's run checks and the sample set's derivation
pins (reports); and the request, yield, sample-set and limits checks, decoded from the frozen
`mc.json`, the requests, the yield reports, the sample sets and the limits files. The batch
bookkeeping and the klt transcript are hashed for the file map only. The PDK identity of each
record is judged against the one read of `sim/pdk-pins.json` an invocation makes: the lazy reader
`evidence_lint.lint_all` creates is handed to the corner records and the Monte Carlo records
alike (`matrix.pin_reader`), and an invocation that judges no committed record never opens it.

Campaign and yield completeness is checked against the corners the record *declares it covers*
(`evidence.json` `corners`), not the full declared matrix, so a `--corner`-scoped run can land
one corner per record. On the committed-evidence path that declaration is checked against the
frozen `mc.json` and fails closed (`covered_corners`); on the stored-evidence path the record's
`Corners run` declaration is cross-checked against the committed manifest (`stored_coverage`).
Neither path lets a record declare less coverage than was run and pass — but a stored record's
PASS/FAIL verdict is still not re-derivable here: those bytes live in the artifact store.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Callable
from pathlib import Path

from . import evidence_lint as el, matrix as mx, mismatch as mm
from .integrity import check_record_header, load_json_bytes, read_text_bytes, sha256_bytes

REQUIRED_FIELDS = ("Record ID", "Status", "Claim", "Netlist provenance", "Corners run", "Statistical convention",
                   "Monte Carlo", "Result", "Links", "Timestamp / author", "Supersedes")
CAMPAIGN_INPUTS = (".spice", ".request.json", ".report.json", ".samples.json", ".limits.json", ".yield.json")
FROZEN_SPEC = "mc.json"


def judged(name: str) -> bool:
    """`check_evidence_dir`'s `keep`: whether `derive` is handed member `name`'s verified bytes.

    The campaign members the verdict is derived from, by suffix (`CAMPAIGN_INPUTS`): the decks and
    the simulator reports, and the JSON the re-derivation decodes -- each request, yield report,
    sample set and limits file -- plus the frozen `mc.json` (`FROZEN_SPEC`), named outright.
    Everything else, the batch bookkeeping and the klt transcript, is hashed for the file map and
    dropped."""
    return name == FROZEN_SPEC or name.endswith(CAMPAIGN_INPUTS)


def member_bytes(cdir: Path, rid: str, members: dict[str, bytes], name: str, bad: list[str]) -> bytes | None:
    """The member `name`'s bytes as `check_evidence_dir` read them to verify the file map, or None
    with a finding on `bad` when the file map verified no bytes of it (the member checks say
    nothing about a file that is neither listed nor on disk)."""
    raw = members.get(name)
    if raw is None:
        bad.append(f"{rid}: unreadable JSON {name} ({el.missing_file(cdir / name)})")
    return raw


def member_json(cdir: Path, rid: str, members: dict[str, bytes], name: str, bad: list[str]):
    """`member_bytes` decoded with `load_json_bytes`: None with a finding on `bad` when the file
    map verified no bytes of the member or it is not JSON."""
    raw = member_bytes(cdir, rid, members, name, bad)
    return None if raw is None else load_json_bytes(raw, name, bad, rid)


SpecReader = Callable[[], tuple[object, str | None, str | None]]


def live_spec_reader(exp_dir: Path) -> SpecReader:
    """A lazy reader of one experiment's live `testbench/mc.json`: `(document, sha256, error)`.

    The file is read the first time the reader is called and never again. The digest and the
    document come from the same bytes, so every record sharing the reader is compared with one
    definition of the experiment, even if the file is edited mid-lint. A read or parse failure is
    captured too, as `error` (with no document or digest), for the caller to report under its own
    record id. Nothing is read until a record needs the spec.
    """
    path = exp_dir / "testbench" / "mc.json"

    @functools.cache
    def read() -> tuple[object, str | None, str | None]:
        try:
            raw = path.read_bytes()
            document = json.loads(read_text_bytes(raw))
        except (OSError, ValueError) as exc:
            return None, None, f"unreadable JSON {path.name} ({exc})"
        return document, sha256_bytes(raw), None

    return read


def check_record(exp_dir: Path, rec: Path, read_pins: Callable[[], dict] | None = None,
                 read_manifest: el.ManifestReader | None = None,
                 read_spec: SpecReader | None = None) -> list[str]:
    """Problems with one Monte Carlo record.

    `read_pins` is the invocation's reader of sim/pdk-pins.json (`mx.pin_reader`), the same one
    the corner records are judged through; without one the pin file is read for this record alone.
    `read_manifest` is likewise the invocation's reader of cited manifests (`el.manifest_reader`).
    `read_spec` is the experiment's reader of its live mc.json (`live_spec_reader`), which only a
    stored record needs; without one the spec is read for this record alone.
    """
    rid = rec.stem
    fields, text, problems = check_record_header(rec, exp_dir / "records", REQUIRED_FIELDS)
    if fields is None:
        return problems
    status = fields.get("Status")
    cdir = exp_dir / "campaigns" / rid
    cite = el.manifest_cite(fields.get("Links", ""))
    if cite is not None:
        # bytes live in the artifact store: PASS/FAIL cannot be re-derived here (klt artifact
        # get/verify does that). The Links citation is resolved once, and the manifest it names is
        # the one both the Stored evidence table and the record's declared corner coverage are
        # checked against (stored_coverage): another record's manifest cited elsewhere in the text
        # must not steer either check.
        data, errs = el.load_cited_manifest(cite, rid, exp_dir.parent.parent, read_manifest)
        problems += errs
        if data is not None:  # None: missing or unreadable, reported above
            problems += el.check_stored_table(text, rid, data)
            problems += stored_coverage(fields, rid, exp_dir, data, read_spec)
        if cdir.exists():
            problems.append(f"{rid}: campaigns/{rid}/ is committed but the record cites stored evidence")
        return problems
    if not cdir.is_dir():
        return problems + [f"{rid}: campaigns/{rid}/ missing"]
    cited = re.search(r"evidence\.json sha256 `([0-9a-f]{64})`", fields.get("Links", ""))
    if not cited:
        problems.append(f"{rid}: Links must cite the evidence.json sha256")
    errs, m, members = el.check_evidence_dir(cdir, rid, cited.group(1) if cited else None, keep=judged)
    problems += errs
    if m is None or errs:
        return problems
    if m.get("schema") != mm.EVIDENCE_SCHEMA:
        return problems + [f"{rid}: evidence.json schema is {m.get('schema')!r}"]
    if m.get("status") != status:
        problems.append(f"{rid}: record Status {status} != evidence.json status {m.get('status')}")
    bad_pin = mx.pin_problem(m.get("pdk") or {}, rid, read_pins)
    if bad_pin:
        problems.append(f"{rid}: {bad_pin}")
    derived, why = derive(cdir, rid, m, members)
    problems += why
    if derived is not None:
        if status == "PASS" and derived:
            problems += [f"{rid}: a PASS record has a failing criterion: {p}" for p in derived]
        if status == "FAIL" and not m.get("problems"):
            problems.append(f"{rid}: FAIL record must state its problems")
        if status == "FAIL" and not derived:
            problems.append(f"{rid}: FAIL record, but every criterion re-derives as met")
        if sorted(derived) != sorted(m.get("problems", [])) and status == "PASS":
            problems.append(f"{rid}: evidence.json problems disagree with the re-derived list")
    return problems


CORNERS_RUN_ID_RE = re.compile(r"^\s*(?P<id>[A-Za-z0-9_]+)\s*:")
CORNERS_RUN_DEF_RE = re.compile(r"^\s*(?P<id>[A-Za-z0-9_]+)\s*:\s*(?P<proc>\S+)\s*/\s*(?P<temp>-?\d+(?:\.\d+)?)"
                                r"\s*C\s*/\s*(?P<volt>\d+(?:\.\d+)?)\s*V\b")
COVERS_ALL_RE = re.compile(r"covers all (\d+) corner\(s\) mc\.json declares")
COVERS_SOME_RE = re.compile(r"covers (\d+) of the (\d+) corner\(s\) mc\.json declares")
NO_CLAIM_RE = re.compile(r"makes no claim about ([^;)]*)")


def _num_eq(text: str, value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and float(text) == float(value)


def stored_coverage(fields: dict, rid: str, exp_dir: Path, data: dict,
                    read_spec: SpecReader | None = None) -> list[str]:
    """Corner coverage of a stored-citation record, re-derived from committed bytes only.

    A stored record's PASS/FAIL cannot be re-derived here (the bytes live in the artifact store),
    but the corners it ran are: the cited manifest is committed and its campaign object names are
    `campaign_stem()` = `<receiver>-<corner>-<kind>`, so the forward membership test
    `<receiver>-<corner>-nominal.request.json` among the entry basenames yields the corner set
    that actually ran. `data` is that manifest -- the one the record's Links citation resolved to,
    already loaded by the caller (`check_record`), so the table and coverage checks cannot each
    pick a different citation. This fails closed on the same shapes `covered_corners` rejects on the
    committed path (an empty or unparseable declaration, an id the live mc.json does not declare,
    a duplicate, and a covered corner whose rendered definition differs) plus the shape this check
    exists for: a manifest showing corners the record does not claim to cover. When the manifest's
    mc.json sha256 equals the live `testbench/mc.json` the two specs are byte-identical and the
    corner definitions are compared; when they differ the frozen spec is out of reach and the
    check degrades to ids plus the record's own coverage clause, cross-checked for internal
    consistency only: a degraded record's corner count `M` is taken on the record's word, because
    nothing committed records the frozen corner set (see sim/README.md) — never silently
    claiming full confidence.

    `read_spec` supplies the live spec and its digest (`live_spec_reader`): `lint_experiment`
    passes one reader, so its records share a single capture. Without one the file is read here,
    on every call.
    """
    bad: list[str] = []
    spec, spec_sha, spec_error = (read_spec or live_spec_reader(exp_dir))()
    if spec_error:
        bad.append(f"{rid}: {spec_error}")
    if not isinstance(spec, dict) or spec.get("schema") != mm.SCHEMA:
        return bad + [f"{rid}: live testbench/mc.json is missing or not a {mm.SCHEMA} document; "
                      f"corner coverage cannot be checked"]
    rcv_ids = [r["id"] for r in spec.get("receivers", []) if isinstance(r, dict) and isinstance(r.get("id"), str)]
    corners = {c["id"]: c for c in spec.get("corners", []) if isinstance(c, dict) and isinstance(c.get("id"), str)}
    if not rcv_ids or not corners:
        return bad + [f"{rid}: live mc.json declares no receivers/corners; corner coverage cannot be checked"]
    nominal = {f"{mm.campaign_stem(r, c, 'nominal')}.request.json": c for r in rcv_ids for c in corners}
    if len(nominal) != len(rcv_ids) * len(corners):
        return bad + [f"{rid}: mc.json receivers x corners yields ambiguous campaign object names; "
                      f"coverage cannot be derived from the manifest"]
    basenames = {(e.get("name") or "").rsplit("/", 1)[-1] for e in data["entries"] if isinstance(e, dict)}
    ran = {nominal[name] for name in nominal.keys() & basenames}
    if not ran:
        return bad + [f"{rid}: the cited manifest has no mismatch campaign object "
                      f"(<receiver>-<corner>-nominal.request.json); no corner coverage could be established"]
    declared: dict[str, str] = {}
    for seg in (s.strip() for s in fields.get("Corners run", "").split(";")):
        m = CORNERS_RUN_ID_RE.match(seg)
        if not m:
            continue
        if m["id"] in declared:
            return bad + [f"{rid}: Corners run declares covered corner {m['id']!r} more than once"]
        declared[m["id"]] = seg
    if not declared:
        return bad + [f"{rid}: Corners run must declare the corners it covers as "
                      f"`<id>: <process> / <T> C / <V> V` entries; got {fields.get('Corners run', '')!r}"]
    unknown = sorted(set(declared) - set(corners))
    if unknown:
        return bad + [f"{rid}: Corners run covers corner(s) {unknown}, which the live mc.json does "
                      f"not declare (declared: {sorted(corners)})"]
    unclaimed = sorted(ran - set(declared))
    if unclaimed:
        bad.append(f"{rid}: the cited manifest shows campaign evidence for corner(s) {unclaimed} that "
                   f"the record does not claim to cover")
    ghost = sorted(set(declared) - ran)
    if ghost:
        bad.append(f"{rid}: Corners run claims corner(s) {ghost} for which the cited manifest shows "
                   f"no campaign evidence")
    mc_entries = [e for e in data["entries"] if isinstance(e, dict)
                  and (e.get("name") or "").rsplit("/", 1)[-1] == "mc.json"]
    shas = sorted({e["sha256"] for e in mc_entries if isinstance(e.get("sha256"), str)})
    byte_exact = len(shas) == 1 and shas[0] == spec_sha
    if len(shas) != 1:
        bad.append(f"{rid}: the cited manifest has no single mc.json object; which spec the campaign "
                   f"froze cannot be established")
    elif byte_exact:
        for cid, seg in declared.items():
            d = CORNERS_RUN_DEF_RE.match(seg)
            if d is None:
                bad.append(f"{rid}: covered corner {cid!r} in Corners run is not "
                           f"`<id>: <process> / <T> C / <V> V`; its definition cannot be compared "
                           f"with the live mc.json")
            elif (d["proc"] != str(corners[cid].get("process")) or not _num_eq(d["temp"], corners[cid].get("temperature_c"))
                  or not _num_eq(d["volt"], corners[cid].get("supply_v"))):
                bad.append(f"{rid}: covered corner {cid!r} differs from the corner the live mc.json declares")
    uncovered = set(corners) - set(declared)
    for fname in ("Corners run", "Result"):
        fval = fields.get(fname, "")
        all_m, some_m = COVERS_ALL_RE.search(fval), COVERS_SOME_RE.search(fval)
        claim = NO_CLAIM_RE.search(fval)
        degraded = " (frozen mc.json differs from live; clause checked for internal consistency only)"
        if all_m:
            total = int(all_m.group(1))
            if byte_exact:
                if total != len(corners) or uncovered:
                    bad.append(f"{rid}: {fname} claims full coverage of {total} corner(s) but the record "
                               f"declares {len(declared)} of the {len(corners)} the live mc.json declares")
            elif total != len(declared):
                bad.append(f"{rid}: {fname} claims full coverage of {total} corner(s) but the record "
                           f"declares {len(declared)} of them{degraded}")
            if claim:
                names = set(re.findall(r"`([A-Za-z0-9_]+)`", claim.group(1)))
                bad.append(f"{rid}: {fname} claims full coverage but also makes no claim about {sorted(names)}")
        elif some_m:
            n, total = int(some_m.group(1)), int(some_m.group(2))
            if byte_exact:
                if total != len(corners) or n != len(declared) or n >= total:
                    bad.append(f"{rid}: {fname} claims {n} of the {total} corner(s) but the record declares "
                               f"{len(declared)} of the {len(corners)} the live mc.json declares")
                else:
                    names = set(re.findall(r"`([A-Za-z0-9_]+)`", claim.group(1))) if claim else set()
                    if names != uncovered:
                        bad.append(f"{rid}: {fname} makes no claim about {sorted(names)} but the declared "
                                   f"coverage leaves {sorted(uncovered)} uncovered")
            elif n != len(declared) or n >= total:
                bad.append(f"{rid}: {fname} claims {n} of the {total} corner(s) but the record declares "
                           f"{len(declared)} of them{degraded}")
            else:
                raw = re.findall(r"`([A-Za-z0-9_]+)`", claim.group(1)) if claim else []
                names = set(raw)
                if len(raw) > len(names):
                    bad.append(f"{rid}: {fname} makes no claim about {sorted(names)} but names a corner "
                               f"more than once{degraded}")
                overlap = sorted(names & set(declared))
                if overlap:
                    bad.append(f"{rid}: {fname} makes no claim about {overlap} but Corners run declares "
                               f"it covered{degraded}")
                if len(names) != total - n:
                    bad.append(f"{rid}: {fname} makes no claim about {sorted(names)} but the clause leaves "
                               f"{total - n} corner(s) unclaimed{degraded}")
    return bad


def covered_corners(rid: str, m: dict, declared: dict[str, dict]) -> tuple[dict[str, dict] | None, list[str]]:
    """The corners a record claims to cover, checked against the frozen mc.json.

    A run scoped with `--corner` records a subset of the declared corners, so completeness is
    derived from this declaration rather than from the full matrix. That only holds if the
    declaration itself cannot be fudged, so this **fails closed**: a missing, empty or
    malformed `corners` list, a corner the frozen mc.json does not declare, a duplicate, or a
    covered corner whose definition differs from the frozen one all return `None` (no coverage
    could be established) instead of an empty set, which would make an empty record lint clean.

    Returns `(covered by id, problems)`; `covered` is None when the declaration is unusable.
    """
    corners = m.get("corners")
    if not isinstance(corners, list) or not corners:
        return None, [f"{rid}: evidence.json must declare the corners it covers in a non-empty "
                      f"`corners` list; got {corners!r}"]
    out: dict[str, dict] = {}
    for c in corners:
        if not isinstance(c, dict) or not isinstance(c.get("id"), str):
            return None, [f"{rid}: evidence.json `corners` entry {c!r} is not a corner declaration"]
        cid = c["id"]
        if cid in out:
            return None, [f"{rid}: evidence.json declares covered corner {cid!r} more than once"]
        if cid not in declared:
            return None, [f"{rid}: evidence.json covers corner {cid!r}, which the frozen mc.json "
                          f"does not declare (declared: {sorted(declared)})"]
        if c != declared[cid]:
            return None, [f"{rid}: evidence.json covered corner {cid!r} differs from the corner the "
                          f"frozen mc.json declares"]
        out[cid] = c
    return out, []


def derive(cdir: Path, rid: str, m: dict, members: dict[str, bytes]) -> tuple[list[str] | None, list[str]]:
    """(criteria failures re-derived from the raw files, structural problems with the evidence).

    `members` is the campaign members `evidence_lint.check_evidence_dir` read to verify the file
    map -- the decks, the simulator reports and the JSON documents the verdict is derived from --
    so each check judges the file the file map verified rather than whatever a later open of it
    would hand back. Precondition: `check_evidence_dir` found no problem with `m`'s directory, so
    `m["files"][name]` is the sha256 of `members[name]`; the klt report's netlist hash and each
    sample set's derivation pins are compared with those verified digests rather than hashing the
    bytes again. The nominal/control skew comparison decodes the deck bytes as `read_text()`
    would; a report is decoded from its bytes for its run checks; the frozen `mc.json`, each request and each yield report, sample set and
    limits file are decoded from their bytes. A required JSON member the file map verified no bytes
    of is reported here (the member checks say nothing about a file that is neither listed nor on
    disk)."""
    bad: list[str] = []
    spec = member_json(cdir, rid, members, FROZEN_SPEC, bad)
    if not isinstance(spec, dict) or spec.get("schema") != mm.SCHEMA:
        return None, bad + [f"{rid}: frozen mc.json is missing or not a {mm.SCHEMA} document"]
    rcvs = {r["id"]: r for r in spec["receivers"]}
    corners = {c["id"]: c for c in spec["corners"]}
    mc = spec["monte_carlo"]
    if m.get("monte_carlo") != mc:
        bad.append(f"{rid}: evidence.json monte_carlo differs from the frozen mc.json")
    if not (isinstance(mc.get("seed"), int) and mc.get("vary") == "mismatch" and mc.get("n", 0) >= 2):
        bad.append(f"{rid}: monte_carlo must record an integer seed, vary 'mismatch' and n >= 2")
    covered, cov_bad = covered_corners(rid, m, corners)
    if covered is None:
        return None, bad + cov_bad
    failing: list[str] = []
    want = {(r, c, k) for r in rcvs for c in covered for k in ("nominal", "control")}
    got = {(c["receiver"], c["corner"], c["kind"]) for c in m.get("campaigns", [])}
    if want != got:
        bad.append(f"{rid}: campaigns {sorted(got)} != declared receivers x covered corners "
                   f"{sorted(covered)} x (nominal, control)")
    bodies: dict[tuple, str] = {}
    for c in m.get("campaigns", []):
        stem = c["stem"]
        rcv, corner = rcvs.get(c["receiver"]), corners.get(c["corner"])
        if rcv is None or corner is None or stem != mm.campaign_stem(c["receiver"], c["corner"], c["kind"]):
            bad.append(f"{rid}: campaign {stem} does not match the declared receivers/corners")
            continue
        request = member_json(cdir, rid, members, f"{stem}.request.json", bad)
        if not isinstance(request, dict):
            continue
        control = c["kind"] == "control"
        expect = mm.build_request(spec, rcv, corner, control, f"{stem}.spice",
                                  (request.get("batch") or {}).get("runner_version_check"))
        if request != expect:
            bad.append(f"{rid}: {stem}.request.json is not the request the frozen mc.json generates")
        if request.get("backend") != "batch":
            bad.append(f"{rid}: {stem}: a Monte Carlo record must come from the batch backend")
        if not str(request["corners"]["process"][0]).endswith("_mm"):
            bad.append(f"{rid}: {stem}: process section {request['corners']['process']} is not a mismatch (`*_mm`) section")
        raw = members[f"{stem}.spice"]
        bodies[(c["receiver"], c["corner"], c["kind"])] = read_text_bytes(raw)
        if not c.get("report"):
            failing.append(f"{stem}: campaign did not complete (no report)")
            continue
        name = f"{stem}.report.json"
        report_raw = member_bytes(cdir, rid, members, name, bad)
        if report_raw is None:
            continue
        report = load_json_bytes(report_raw, name, bad, rid)
        if not isinstance(report, dict):
            continue
        env = report.get("environment") or {}
        if env.get("netlist_sha256") != m["files"][f"{stem}.spice"]:
            bad.append(f"{rid}: {stem}: deck sha256 differs from the netlist hash in the klt report")
        mcs = [x for x in report.get("corners", []) if isinstance(x, dict) and x.get("monte_carlo")]
        if len(mcs) != request["monte_carlo"]["n"]:
            bad.append(f"{rid}: {stem}: report has {len(mcs)} Monte Carlo samples, request asked for "
                       f"{request['monte_carlo']['n']}")
        if (env.get("monte_carlo") or {}).get("seed") != mc["seed"]:
            bad.append(f"{rid}: {stem}: report seed {(env.get('monte_carlo') or {}).get('seed')!r} != {mc['seed']}")
        ex = mm.exec_pdk(report)
        if c.get("exec_pdk") != ex:
            bad.append(f"{rid}: {stem}: evidence.json exec_pdk differs from the report")
        failing += mm.pdk_problems(stem, ex, m["pdk"])
    for (r, cn, k), body in bodies.items():
        if k != "control":
            continue
        nominal = bodies.get((r, cn, "nominal"))
        if nominal is None:
            continue
        try:
            derived = mm.apply_control_replacements(rcvs[r], nominal)
        except mm.ControlReplacementError as exc:
            bad.append(f"{rid}: {r}-{cn}: nominal deck does not contain control replacement {exc.find!r} once")
            continue
        if derived != body:
            bad.append(f"{rid}: {r}-{cn}: control deck is not the nominal deck plus the declared skew")
    ys = {(y["receiver"], y["corner"]): y for y in m.get("yields", [])}
    if set(ys) != {(r, c) for r in rcvs for c in covered}:
        failing.append(f"yield reports present for {sorted(ys)}, expected every (receiver, corner) "
                       f"over the covered corners {sorted(covered)}")
    for (r, cn), y in ys.items():
        rcv, corner = rcvs.get(r), corners.get(cn)
        if rcv is None or corner is None:
            bad.append(f"{rid}: yield entry {r}/{cn} is not a declared receiver/corner")
            continue
        yld = member_json(cdir, rid, members, y["yield"], bad)
        samples = member_json(cdir, rid, members, y["samples"], bad)
        limits = member_json(cdir, rid, members, y["limits"], bad)
        if not all(isinstance(x, dict) for x in (yld, samples, limits)):
            continue
        if limits != mm.resolve_limits(spec, rcv, corner):
            bad.append(f"{rid}: {y['limits']} is not the row limits the frozen mc.json declares at this corner")
        der = samples.get("derivation") or {}
        for key, kind in (("nominal", "nominal"), ("negative_control", "control")):
            src = (der.get(key) or {}).get("content_hash")
            name = f"{mm.campaign_stem(r, cn, kind)}.report.json"
            if name in members and src != f"sha256:{m['files'][name]}":
                bad.append(f"{rid}: {y['samples']}: {key} hash does not pin {name}")
        if yld.get("status") != y.get("yield_status"):
            bad.append(f"{rid}: {y['yield']}: status {yld.get('status')!r} != evidence.json {y.get('yield_status')!r}")
        digest, probs = mm.grade(rcv, yld)
        if digest != y.get("measurements"):
            bad.append(f"{rid}: {y['yield']}: evidence.json measurement digest differs from the yield report")
        for name, d in digest.items():
            if d.get("n") is not None and d["n"] + (d.get("errored") or 0) + (d.get("failed_unmeasurable") or 0) \
                    + (d.get("censored") or 0) + (d.get("inconclusive") or 0) != mc["n"]:
                bad.append(f"{rid}: {y['yield']}: {name} accounts for "
                           f"{d['n'] + (d.get('errored') or 0) + (d.get('failed_unmeasurable') or 0) + (d.get('censored') or 0) + (d.get('inconclusive') or 0)}"
                           f" samples, the campaign drew {mc['n']}")
        failing += [f"{r}-{cn}: {p}" for p in probs]
    return failing, bad


def lint_experiment(exp_dir: Path, read_pins: Callable[[], dict] | None = None,
                    read_manifest: el.ManifestReader | None = None) -> list[str]:
    """Problems with one experiment's Monte Carlo records.

    `read_pins` is the invocation's reader of sim/pdk-pins.json (`mx.pin_reader`), shared with
    every other experiment of both record families; without one this experiment gets its own.
    `read_manifest` (`el.manifest_reader`) is shared, and defaulted, the same way.
    The live `testbench/mc.json` is captured at most once per call (`live_spec_reader`), so all
    of the experiment's stored records are compared with the same spec.
    A stored campaign summary (`campaigns/*.md`) is not judged here: `evidence_lint.lint_all`
    checks every experiment's, once (`check_campaign_summaries`). What is left under
    `campaigns/` is a legacy evidence directory `campaigns/<id>/`, which a record must cite.
    """
    problems: list[str] = []
    read_pins = read_pins if read_pins is not None else mx.pin_reader()
    read_manifest = read_manifest if read_manifest is not None else el.manifest_reader()
    read_spec = live_spec_reader(exp_dir)
    rec_dir = exp_dir / "records"
    rids = set()
    for rec in sorted(rec_dir.glob("*.md")) if rec_dir.is_dir() else []:
        rids.add(rec.stem)
        problems += check_record(exp_dir, rec, read_pins, read_manifest, read_spec)
    d = exp_dir / "campaigns"
    for p in sorted(d.iterdir()) if d.is_dir() else []:
        if not (p.is_file() and p.suffix == ".md") and p.stem not in rids:
            problems.append(f"campaigns/{p.name}: no summary record cites it")
    return problems


def lint_all(sim_dir: Path = mx.SIM_DIR, read_pins: Callable[[], dict] | None = None,
             read_manifest: el.ManifestReader | None = None) -> list[str]:
    """Problems with every Monte Carlo experiment under `sim_dir`.

    `read_pins` is the invocation's reader of sim/pdk-pins.json (`mx.pin_reader`), the one
    `evidence_lint.lint_all` hands both record families; without one this call makes its own. `read_manifest`
    (`el.manifest_reader`) is shared, and defaulted, the same way.
    """
    problems: list[str] = []
    read_pins = read_pins if read_pins is not None else mx.pin_reader()
    read_manifest = read_manifest if read_manifest is not None else el.manifest_reader()
    for exp in sorted(p for p in sim_dir.iterdir() if (p / "testbench" / "mc.json").is_file()):
        problems += [f"{exp.name}: {p}" for p in lint_experiment(exp, read_pins, read_manifest)]
    return problems
