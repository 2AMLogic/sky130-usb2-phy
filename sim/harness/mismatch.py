"""Mismatch Monte Carlo campaigns: one `klt sim` MC request per (receiver, corner), graded by `klt yield`.

An experiment directory with `testbench/mc.json` (instead of `testbench/tb.json`) is a Monte
Carlo mismatch experiment. For every receiver it declares and every corner it names, the runner
builds two `klt sim` requests -- the nominal campaign and a deterministic negative-control
campaign (same deck and seeds with one fixed skew) -- submits all of them to the batch fleet in
one `klt sim --batch-set` (never local: there is no fallback), pairs them with `klt
yield-samples`, grades the pair with `klt yield`, and mints an append-only record under
`sim/<experiment>/records/`. The raw evidence goes to the artifact store (`klt artifact put`); only
the manifest under `manifests/artifacts/` and the record are committed. Records minted before the
store existed keep their `campaigns/<record-id>/` directories and are linted as before.

`grade`, the sample count of a report (`sample_count_problems`), the samples each leg of a yield
measurement accounts for (`accounting_problems`, which `grade` applies), the control-deck
transformation (`apply_control_replacements`) and the file/hash conventions are shared with
`mismatch_lint`, so the runner and the toolchain-free lint apply one rule.
"""

from __future__ import annotations

import datetime as _dt
import getpass
import json
import os
import shutil
import subprocess
from pathlib import Path

from . import HARNESS_VERSION, evidence_store as es, matrix as mx, results as rs, runner
from .integrity import read_text_bytes, write_text_bytes

SCHEMA = "sky130-usb2-phy.sim.mismatch/1"
EVIDENCE_SCHEMA = "sky130-usb2-phy.sim.mismatch-evidence/1"
REQUEST_SUFFIX = ".request.json"  # a campaign request is `<campaign_stem()><REQUEST_SUFFIX>`
REPORT_SUFFIX = ".report.json"


class MismatchError(RuntimeError):
    pass


class ControlReplacementError(MismatchError):
    """A control replacement that does not match the deck exactly once when its turn comes.

    `find` is that replacement's text and `count` how many times it matched.
    """

    def __init__(self, rcv_id: str, find: str, count: int):
        super().__init__(f"{rcv_id}: control replacement {find!r} matches {count} times, expected exactly once")
        self.find = find
        self.count = count


def load_spec_with_bytes(exp_dir: Path) -> tuple[dict, bytes]:
    """`load_spec` plus the bytes it was parsed from, out of one read.

    A run hands those bytes to the recorder, so the `mc.json` it archives -- and the digest the
    manifest cites -- is the spec its requests were built from (or, for `--from-work`, compared
    with), whatever the live file says by the time the fleet is done.
    """
    raw = (exp_dir / "testbench" / "mc.json").read_bytes()
    spec = json.loads(read_text_bytes(raw))
    if spec.get("schema") != SCHEMA:
        raise MismatchError(f"{exp_dir.name}: mc.json schema is {spec.get('schema')!r}, expected {SCHEMA!r}")
    return spec, raw


def load_spec(exp_dir: Path) -> dict:
    """The parsed spec alone (the `--list` listing)."""
    return load_spec_with_bytes(exp_dir)[0]


def select_corners(spec: dict, corner_ids: list[str] | None) -> list[dict]:
    """The corners one run covers: every corner the spec declares, or the subset named by id.

    Unlike `--only` (a no-write debugging subset of individual campaigns), a corner subset is
    *recordable*: `mc.json`'s own statistical convention makes each (receiver, corner) its own
    Monte Carlo population with nothing pooled across corners, so a record that declares the
    corners it covers is a complete claim about those corners and silent about the rest. Spec
    order is preserved and a repeated id selects once; an unknown id is an error.
    """
    declared = {c["id"]: c for c in spec["corners"]}
    if not corner_ids:
        return list(spec["corners"])
    unknown = sorted({c for c in corner_ids if c not in declared})
    if unknown:
        raise MismatchError(f"{spec.get('experiment', '?')}: unknown corner id(s) {unknown}; "
                            f"mc.json declares {sorted(declared)}")
    want = set(corner_ids)
    return [c for c in spec["corners"] if c["id"] in want]


def build_body(exp_dir: Path, rcv: dict, control: bool,
               nominals: dict[tuple[str, ...], str]) -> bytes:
    """The testbench deck plus the included design netlists; the control applies its replacements.

    `nominals` holds the nominal text of each (testbench, *includes) already assembled. A run passes
    one dict throughout, so a control and its nominal deck come from the same read of their sources
    and differ by the declared replacements alone, whatever the live files say by then.
    """
    source = (rcv["netlist"], *rcv.get("include", []))
    if source not in nominals:
        tb_dir = exp_dir / "testbench"
        # Read as text to normalize newlines before matching control replacements.
        deck = (tb_dir / rcv["netlist"]).read_text().encode()
        includes = ((name, (tb_dir / name).read_text().encode()) for name in source[1:])
        nominals[source] = runner.compose_snapshot(deck, includes).decode()
    text = nominals[source]
    if control:
        text = apply_control_replacements(rcv, text)
    return text.encode()


def apply_control_replacements(rcv: dict, text: str) -> str:
    """The negative-control deck: `text` with the receiver's control replacements applied in order.

    Each replacement must match the deck as the ones before it left it exactly once; zero or
    several matches raise `ControlReplacementError`, naming the receiver and the replacement.
    """
    for rep in rcv["control"]["replace"]:
        count = text.count(rep["find"])
        if count != 1:
            raise ControlReplacementError(rcv["id"], rep["find"], count)
        text = text.replace(rep["find"], rep["with"])
    return text


def campaign_stem(rcv_id: str, corner_id: str, kind: str) -> str:
    return f"{rcv_id}-{corner_id}-{kind}"


def build_request(spec: dict, rcv: dict, corner: dict, control: bool, body_name: str,
                  runner_version_check: str | None = None) -> dict:
    mc = spec["monte_carlo"]
    request = {
        "netlist": body_name,
        "engine": "ngspice",
        "backend": "batch",
        "models": {"pdk": mx.PDK_NAME, "lib": mx.NGSPICE_LIB},
        "corners": {"process": [corner["process"]], "supply_v": {"vsup": [corner["supply_v"]]},
                    "temperature_c": [corner["temperature_c"]]},
        "monte_carlo": {"n": mc["n_control"] if control else mc["n"], "seed": mc["seed"], "vary": mc["vary"]},
        "analysis": rcv["analysis"],
        "measurements": [dict(name=n, **m) for n, m in rcv["measure"].items()],
        # the fleet image's PDK can lag the submitter's pin (the worker stamp differs after a
        # re-pin): stage the submitter's model files so the executed models are the pinned ones
        "options": {"timeout_s": 900, "stage_model_inputs": True},
    }
    hosts = (spec.get("remote_hosts") or {}).get("control" if control else "nominal", 1)
    if hosts > 1:
        # the fleet kills a job at its whole-job ceiling (3600 s) and loses every unit of it, so a
        # 400-sample campaign is sharded into jobs that each fit
        request["remote"] = {"hosts": hosts}
    batch = dict(spec.get("batch") or {})
    if runner_version_check:
        batch["runner_version_check"] = runner_version_check
    if batch:
        request["batch"] = batch
    return request


def resolve_limits(spec: dict, rcv: dict, corner: dict) -> dict:
    """The `klt yield --limits` document for one (receiver, corner): row limits at the corner supply."""
    y = spec["yield"]
    vdd = corner["supply_v"]
    out = {}
    for name, lim in rcv["limits"].items():
        r = {k: v for k, v in lim.items() if k in ("min", "max", "exclusive_min", "exclusive_max")}
        if "min_frac_vdd" in lim:
            r["min"] = round(lim["min_frac_vdd"] * vdd, 6)
        if "max_frac_vdd" in lim:
            r["max"] = round(lim["max_frac_vdd"] * vdd, 6)
        r["target_yield"] = y["target_yield"]
        out[name] = r
    return {"confidence": y["confidence"], "target_ci_halfwidth": y["target_ci_halfwidth"],
            "min_samples": 2, "measurements": out}


# the `klt yield` per-measurement counts of samples left out of the yield, in digest/finding order;
# `grade` reads this list for its digest and findings, `accounting_problems` for a leg's total
EXCLUDED_COUNTS = ("errored", "failed_unmeasurable", "censored", "inconclusive")
# the two legs of a graded measurement as a finding names them, each with the `monte_carlo` key
# of the sample count its campaign's request asks for (`build_request`)
LEGS = (("nominal", "n"), ("negative-control", "n_control"))


def accounting_problems(name: str, leg: str, counts: dict, requested: int | None) -> list[str]:
    """Why one leg of measurement `name` does not account for the samples its request asked for, or [].

    `counts` is what `klt yield` reports for the leg: the measurement itself for the nominal
    leg, its `negative_control` for the control. A leg accounts for the `n` readings its yield
    is over plus the ones left out of it (`EXCLUDED_COUNTS`; a count that is missing or null
    adds nothing, and the control leg reports no `inconclusive`). A leg without an `n` has no
    total to compare and is not a finding: a control klt marks `not_applicable` carries a
    verdict and a reason only, and a measurement may have no control.

    `klt yield` judges the readings it is given -- 399 are as sufficient to it as 400 -- and a
    reading can be missing from a draw whose row is in the report, which `sample_count_problems`
    counts as a sample. So the total is compared here, for both callers of `grade`; a reading
    too few and one too many are both findings. Equal totals do not show that one draw's reading
    was not repeated in place of another's.
    """
    if counts.get("n") is None:
        return []
    total = counts["n"] + sum(counts.get(k) or 0 for k in EXCLUDED_COUNTS)
    if total == requested:
        return []
    return [f"{name}: the yield report accounts for {total} {leg} samples, the request asked for {requested}"]


def grade(rcv: dict, yld: dict, mc: dict) -> tuple[dict, list[str], list[str]]:
    """Per-measurement digest of a `klt yield` report, the problems that stop it being a PASS,
    and the legs that do not account for the samples requested.

    PASS needs, for every row measurement: the yield claim supported at the stated confidence
    (`status` pass), no errored / unmeasurable / censored / inconclusive sample, a sample-size
    verdict other than `insufficient`, a detected negative control for each measurement the
    declared skew is expected to degrade (`control.must_detect`), and a non-zero sample spread
    for the measurements that evidence mismatch activity (`spread_measures`).

    The third list is the sample accounting (`accounting_problems`) of each measurement's two
    legs against the experiment's `monte_carlo` settings `mc`: `n` for the nominal leg,
    `n_control` for the negative control. It is returned apart from the criteria because the
    callers file it differently: a run adds both lists to its problems, so a miscounted leg is
    never a PASS, and the evidence lint reports a miscount in committed evidence as a structural
    error. The digest carries the nominal counts only, as it always has.
    """
    problems: list[str] = []
    miscounted: list[str] = []
    ms = {m.get("name"): m for m in yld.get("measurements", []) if isinstance(m, dict)}
    digest = {}
    for name in rcv["limits"]:
        m = ms.get(name)
        if m is None:
            problems.append(f"{name}: missing from the yield report")
            continue
        emp = ((m.get("yield") or {}).get("empirical") or {})
        ci = emp.get("confidence_interval") or {}
        nc = m.get("negative_control") or {}
        dist = m.get("distribution") or {}
        digest[name] = {
            "status": m.get("status"), "n": m.get("n"),
            **{k: m.get(k) for k in EXCLUDED_COUNTS},
            "limits": m.get("limits"),
            "empirical_yield": emp.get("estimate"), "yield_ci_low": ci.get("low"),
            "yield_ci_high": ci.get("high"), "stddev": dist.get("stddev"), "mean": dist.get("mean"),
            "min": dist.get("min"), "max": dist.get("max"),
            "sample_size_verdict": (m.get("sample_size") or {}).get("verdict"),
            "negative_control_verdict": nc.get("verdict"),
            "negative_control_yield": ((nc.get("yield") or {}).get("empirical") or {}).get("estimate"),
        }
        for (leg, key), counts in zip(LEGS, (m, nc)):
            miscounted += accounting_problems(name, leg, counts, mc.get(key))
        if m.get("status") != "pass":
            problems.append(f"{name}: yield status {m.get('status')!r}, empirical yield "
                            f"{emp.get('estimate')} (95 % interval {ci.get('low')}..{ci.get('high')}), "
                            f"target {((m.get('limits') or {}).get('target_yield'))}")
        for k in EXCLUDED_COUNTS:
            if m.get(k):
                problems.append(f"{name}: {k} = {m.get(k)} sample(s); the yield is conditional on the rest")
        if (m.get("sample_size") or {}).get("verdict") in (None, "insufficient"):
            problems.append(f"{name}: sample_size.verdict is {(m.get('sample_size') or {}).get('verdict')!r}")
        if name in rcv["control"]["must_detect"] and nc.get("verdict") != "detected":
            problems.append(f"{name}: negative control verdict {nc.get('verdict')!r}, expected 'detected'")
        if name in rcv["spread_measures"] and not (isinstance(dist.get("stddev"), (int, float))
                                                    and dist["stddev"] > 0):
            problems.append(f"{name}: sample stddev {dist.get('stddev')!r}; mismatch did not vary the measurement")
    return digest, problems, miscounted


def exec_pdk(report: dict) -> dict:
    """What a batch report says about the models the fleet actually executed.

    The hosts are the ones `results.batch_hosts` reads, the lookup the corner runner takes its
    job id from: the one job under `environment.remote`, or one entry per shard under
    `environment.remote.fleet` for a sharded run (`remote.hosts` > 1). Every host counts.
    `models_staged` is true only if there is a host and each one shows it, so an entry that is
    not an object, or says nothing about its PDK, is a host that did not stage; `job_ids` is
    empty unless every host carries an id.
    """
    env = report.get("environment") or {}
    hosts, job_ids = rs.batch_hosts(report)
    pdks = [(host.get("worker_environment") or {}).get("pdk") or {} for host in hosts]
    return {
        "provenance_pdk_version": ((report.get("provenance") or {}).get("pdk") or {}).get("version"),
        "models_lib_sha256": env.get("models_lib_sha256"),
        "models_staged": bool(pdks) and all(pdk.get("models_staged") is True for pdk in pdks),
        "worker_image_pdk_stamps": sorted({pdk["stamp_text"] for pdk in pdks if pdk.get("stamp_text")}),
        "job_ids": job_ids,
        "instance_types": sorted({host["instance_type"] for host in hosts if host.get("instance_type")}),
        "lifecycles": sorted({host["lifecycle"] for host in hosts if host.get("lifecycle")}),
    }


def pdk_problems(stem: str, ex: dict, pdk: dict) -> list[str]:
    """Why the executed models are not demonstrably the pinned ones, or []."""
    out = []
    if ex.get("models_staged") is not True:
        out.append(f"{stem}: models_staged is {ex.get('models_staged')!r}; the fleet image's PDK "
                   f"({ex.get('worker_image_pdk_stamps')!r}) would have run, not the pinned one")
    if pdk["open_pdks_commit"] not in str(ex.get("provenance_pdk_version")):
        out.append(f"{stem}: report provenance PDK {ex.get('provenance_pdk_version')!r} is not the pinned "
                   f"open_pdks {pdk['open_pdks_commit']}")
    if ex.get("models_lib_sha256") != pdk["lib_sha256"]:
        out.append(f"{stem}: models library sha256 {ex.get('models_lib_sha256')} != pinned {pdk['lib_sha256']}")
    if not ex.get("job_ids"):
        out.append(f"{stem}: the report does not carry a batch job id for every host")
    return out


def job_id_problems(stem: str, ex: dict, named: list[str] | None) -> list[str]:
    """Why a report's hosts are not the jobs its batch envelope names (`named`), or [].

    `exec_pdk` can only judge the hosts a report lists: with one entry deleted whole, every host
    left has staged the models and carries an id. The envelope still names the job. klt fills an
    envelope entry's `job_ids` from the hosts of the report it collected, then adds any job
    still outstanding, so the two lists are equal, in order, for a complete report that is the
    one klt wrote. The runner compares them before it grades a report, and the evidence lint on
    a committed one, whose `evidence.json` keeps the envelope's list. A report with no id list
    is `pdk_problems`' finding, not a second one here.
    """
    reported = ex.get("job_ids")
    if not reported or reported == named:
        return []
    return [f"{stem}: the report's hosts carry batch job ids {reported!r}, the batch envelope names {named!r}"]


def sample_count_problems(stem: str, report: dict, requested: int) -> list[str]:
    """Why a klt report does not hold the samples its request asked for (`monte_carlo.n`), or [].

    A sample is a `corners` row carrying Monte Carlo data. `klt yield` grades the rows it is given
    -- 399 draws are as statistically sufficient to it as 400 -- and a record states the requested
    counts, so the count is compared here: by the runner before it ranks or grades a report, and
    by the evidence lint on a committed one. A missing draw and an extra one are both findings.
    """
    drawn = sum(1 for row in report.get("corners") or [] if isinstance(row, dict) and row.get("monte_carlo"))
    if drawn == requested:
        return []
    return [f"{stem}: report has {drawn} Monte Carlo samples, request asked for {requested}"]


def sample_problems(stem: str, report: dict, requested: int) -> list[str]:
    """Why a klt report is not `requested` simulated samples, or [].

    The sample count (`sample_count_problems`), then the status of every row: `pass` and `fail`
    both mean the sample simulated, anything else that it errored, was lost or was interrupted.
    """
    problems = sample_count_problems(stem, report, requested)
    rows = report.get("corners") or []
    if not all(isinstance(row, dict) and row.get("status") in ("pass", "fail") for row in rows):
        problems.append(f"{stem}: not every sample simulated (a lost, interrupted or errored "
                        "sample); the report is kept as the evidence of that")
    return problems


def _complete(raw: bytes, requested: int) -> bool:
    """Whether the report bytes `raw` are `requested` simulated samples (`sample_problems` finds
    nothing); ones that cannot be parsed are not complete."""
    try:
        return not sample_problems("", json.loads(read_text_bytes(raw)), requested)
    except ValueError:
        return False


def _work_json_bytes(document: dict) -> bytes:
    return write_text_bytes(json.dumps(document, indent=2) + "\n")


def _check_inputs(directory: Path, inputs: dict[str, bytes]) -> None:
    for name, generated in inputs.items():
        if (directory / name).read_bytes() != generated:
            raise MismatchError(f"{directory}: {name} differs from what mc.json generates now")


def _run(cmd: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


def run(experiment: str, klt: str, runner_version_check: str | None,
        max_in_flight: int, record: bool, only: list[str] | None = None, supersedes: str = "",
        capacity_retries: int = 0, from_work: list[Path] | None = None,
        corner_ids: list[str] | None = None) -> int:
    exp_dir = mx.SIM_DIR / experiment
    spec, spec_bytes = load_spec_with_bytes(exp_dir)
    # reject a bad corner selection from the committed spec alone, before anything needs the store
    covered = select_corners(spec, corner_ids)
    if record:
        es.preflight()  # fail closed before submitting the grid: recorded bytes go to the artifact store only
    matrix = mx.load_by_id(mx.LEGACY_ID)
    env_info, available = runner.check_env_with_sections(matrix)
    # mismatch-specific sections (e.g. tt_mm) are outside the base matrix, so the available names
    # are the library's own section keys, from the one read the PDK check made
    missing = [c["process"] for c in covered if c["process"] not in available]
    if missing:
        raise MismatchError(f"{env_info['lib']} has no .lib section(s) {missing}")
    if record and only:
        raise MismatchError("a subset run cannot be recorded; drop --only or pass --no-write")
    # the PVT runner's check: a library that is not the pinned one is refused before anything is
    # staged, submitted or collected, and the verified identity is the one the reports are held to
    # and the record carries
    pdk = runner.verified_pdk(matrix, env_info)

    now = _dt.datetime.now(_dt.timezone.utc)
    rid = runner.allocate_record_id(exp_dir / "records", now)
    work = runner.WORK_DIR / experiment / rid
    work.mkdir(parents=True, exist_ok=True)
    campaigns = []
    nominals: dict[tuple[str, ...], str] = {}
    for rcv in spec["receivers"]:
        bodies: dict[str, bytes] = {}  # by kind: a corner changes the request, never the deck
        for corner in covered:
            for kind in ("nominal", "control"):
                stem = campaign_stem(rcv["id"], corner["id"], kind)
                if only and rcv["id"] not in only and stem not in only:
                    continue
                if kind not in bodies:
                    bodies[kind] = build_body(exp_dir, rcv, kind == "control", nominals)
                deck_name = f"{stem}.spice"
                (work / deck_name).write_bytes(bodies[kind])
                request = build_request(spec, rcv, corner, kind == "control", deck_name, runner_version_check)
                encoded = _work_json_bytes(request)
                request_name = f"{stem}{REQUEST_SUFFIX}"
                (work / request_name).write_bytes(encoded)
                campaigns.append({"receiver": rcv["id"], "corner": corner["id"], "kind": kind, "stem": stem,
                                  "request": request_name, "samples": request["monte_carlo"]["n"],
                                  "inputs": {request_name: encoded, deck_name: bodies[kind]}})
    scope = (f"all {len(spec['corners'])} declared corner(s)" if len(covered) == len(spec["corners"])
             else f"{len(covered)} of {len(spec['corners'])} declared corner(s) "
                  f"({', '.join(c['id'] for c in covered)})")
    print(f"experiment {experiment}: {len(campaigns)} campaign request(s) over {scope}, backend batch, "
          f"record {rid if record else '(none)'}")

    envelopes: dict[str, bytes] = {}  # by member name: batch envelopes and klt transcript as staged, for publication
    if from_work:
        # re-collect finished batch-sets (e.g. the harness stopped after the fleet did its work, or
        # a Spot reclaim lost one request and only that request was submitted again): reuse their
        # output, but only if each request and deck is exactly what this spec generates -- nothing
        # is resubmitted and nothing is edited. A campaign takes its report from the LAST directory
        # that has a complete one (every sample its request asks for, each simulated:
        # `sample_problems`), else from the last that has any.
        # Only the selected output directories are copied, once every candidate has been compared.
        # Each report is read once: the bytes that ranked the attempt are the ones staged.
        # Attempts are matched to a campaign by request filename, as the envelope lookup below
        # matches them: klt echoes each path as it was submitted (`x`, `./x`, an absolute path),
        # and every spelling of one campaign's request is staged to the same output directory.
        # by request filename: envelope entry, its report's path, that report's bytes (or why it was unreadable)
        chosen: dict[str, tuple[dict, Path | None, bytes | OSError | None]] = {}
        staged_as = {c["request"]: c for c in campaigns}
        for k, d in enumerate(from_work):
            envelope_bytes = (d / "klt-batch-set.json").read_bytes()
            src = json.loads(read_text_bytes(envelope_bytes))
            envelopes[f"klt-batch-set-{k}.json"] = envelope_bytes
            (work / f"klt-batch-set-{k}.json").write_bytes(envelope_bytes)
            for r in src.get("requests", []):
                name = Path(r["request"]).name
                campaign = staged_as.get(name)
                if campaign is None:
                    continue
                _check_inputs(d, campaign["inputs"])
                rep = d / r["report"] if r.get("report") else None
                if rep is not None and not rep.is_file():
                    rep = None
                raw: bytes | OSError | None = None
                if rep is not None:
                    try:
                        raw = rep.read_bytes()
                    except OSError as exc:
                        raw = exc  # incomplete for ranking; raised below if this attempt is selected
                complete = isinstance(raw, bytes) and _complete(raw, campaign["samples"])
                if name in chosen:
                    kept, kept_rep, _ = chosen[name]
                    # complete beats incomplete beats no report; the later of two equals wins
                    if (kept["complete"], kept_rep is not None) > (complete, rep is not None):
                        continue
                    del chosen[name]  # so that the replacement goes last in the envelope
                report = f"out/{campaign['stem']}.request/report.json" if rep is not None else None
                chosen[name] = ({**r, "report": report, "complete": complete, "from": d.name}, rep, raw)
        for entry, rep, raw in chosen.values():
            if rep is None:
                continue
            if isinstance(raw, OSError):
                raise raw
            staged = work / entry["report"]
            # everything in the output directory but the report, which is written from `raw`
            shutil.copytree(rep.parent, staged.parent,
                            ignore=lambda src, _: {rep.name} if Path(src) == rep.parent else set())
            staged.write_bytes(raw)
        envelope = {"requests": [entry for entry, _, _ in chosen.values()]}
        envelopes["klt-batch-set.json"] = _work_json_bytes(envelope)
        (work / "klt-batch-set.json").write_bytes(envelopes["klt-batch-set.json"])
        envelopes["klt-stderr.txt"] = write_text_bytes("".join(
            f"--- {d.name} ---\n" + (d / "klt-stderr.txt").read_text() for d in from_work))
        (work / "klt-stderr.txt").write_bytes(envelopes["klt-stderr.txt"])
    else:
        cmd = [klt, "sim", "--batch-set", *[c["request"] for c in campaigns],
               "--max-in-flight", str(max_in_flight), "-o", "out", "--format", "json"]
        if capacity_retries:
            cmd += ["--capacity-retries", str(capacity_retries)]
        proc = _run(cmd, work, {**os.environ, "PDK_ROOT": str(Path(env_info["path"]).parent)})
        try:
            envelope = json.loads(proc.stdout)
        except ValueError as exc:
            raise MismatchError(f"klt sim --batch-set produced no JSON envelope (exit {proc.returncode}); "
                                f"stderr tail:\n{(proc.stderr or proc.stdout)[-1500:]}") from exc
        envelopes["klt-stderr.txt"] = write_text_bytes(proc.stderr or "")
        (work / "klt-stderr.txt").write_bytes(envelopes["klt-stderr.txt"])
        envelopes["klt-batch-set.json"] = write_text_bytes(proc.stdout)
        (work / "klt-batch-set.json").write_bytes(envelopes["klt-batch-set.json"])
    problems: list[str] = []
    by_request = {Path(r["request"]).name: r for r in envelope.get("requests", [])}
    for c in campaigns:
        r = by_request.get(c["request"]) or {}
        c["job_ids"] = r.get("job_ids") or []
        report = r.get("report")
        path = None
        if report:
            path = Path(report) if Path(report).is_absolute() else work / report
        if path is None or not path.is_file():
            problems.append(f"{c['stem']}: campaign did not complete: {json.dumps(r.get('error'))}")
            c["report"] = None
        else:
            raw = path.read_bytes()
            c["report"] = f"{c['stem']}{REPORT_SUFFIX}"
            (work / c["report"]).write_bytes(raw)
            if record:
                c["report_bytes"] = raw  # published as graded, never re-read from the work file
            doc = json.loads(read_text_bytes(raw))
            # a miscounted or partly simulated report is a finding; the report stays as its evidence
            problems += sample_problems(c["stem"], doc, c["samples"])
            c["exec_pdk"] = exec_pdk(doc)
            problems += pdk_problems(c["stem"], c["exec_pdk"], pdk)
            problems += job_id_problems(c["stem"], c["exec_pdk"], c["job_ids"])
    if problems:
        print("BATCH ERROR: " + "; ".join(problems))
        if not record:
            return 2
    return _grade_and_record(spec, spec_bytes, exp_dir, work, rid, now, klt, pdk, campaigns, problems, record,
                             supersedes, covered=covered, envelopes=envelopes,
                             collected_from=[d.name for d in from_work] if from_work else None)


def _grade_and_record(spec, spec_bytes: bytes, exp_dir, work, rid, now, klt, pdk, campaigns, problems, record,
                      supersedes, *, covered: list[dict], envelopes: dict[str, bytes],
                      collected_from: list[str] | None = None) -> int:
    """Grade each (receiver, covered corner) pair and, for a recorded run, mint its record.

    `pdk` is the verified identity of the run (`runner.verified_pdk`): the one its reports were
    held to, recorded as the manifest's `pdk` field."""
    yields = []
    files: dict[str, bytes] = {}
    cpath = {(c["receiver"], c["corner"], c["kind"]): c for c in campaigns}
    for rcv in spec["receivers"]:
        for corner in covered:
            nom, ctl = cpath.get((rcv["id"], corner["id"], "nominal")), cpath.get((rcv["id"], corner["id"], "control"))
            if not nom or not ctl or not nom["report"] or not ctl["report"]:
                continue
            stem = f"{rcv['id']}-{corner['id']}"
            limits_name = f"{stem}.limits.json"
            limits_bytes = _work_json_bytes(resolve_limits(spec, rcv, corner))
            (work / limits_name).write_bytes(limits_bytes)
            ys = _run([klt, "yield-samples", nom["report"], "--negative-control", ctl["report"], "--description",
                       rcv["control"]["description"], "--format", "json"], work)
            if ys.returncode != 0:
                problems.append(f"{stem}: klt yield-samples exit {ys.returncode}: {(ys.stderr or ys.stdout)[-400:]}")
                continue
            samples_name = f"{stem}.samples.json"
            samples_bytes = write_text_bytes(ys.stdout)
            (work / samples_name).write_bytes(samples_bytes)
            yr = _run([klt, "yield", samples_name, "--limits", limits_name, "--format", "json"], work)
            try:
                yld = json.loads(yr.stdout)
            except ValueError:
                problems.append(f"{stem}: klt yield produced no JSON (exit {yr.returncode}): "
                                f"{(yr.stderr or yr.stdout)[-400:]}")
                continue
            yield_name = f"{stem}.yield.json"
            yield_bytes = _work_json_bytes(yld)
            (work / yield_name).write_bytes(yield_bytes)
            if record:
                files[limits_name] = limits_bytes
                files[samples_name] = samples_bytes
                files[yield_name] = yield_bytes
            digest, probs, miscounted = grade(rcv, yld, spec["monte_carlo"])
            probs += miscounted  # a leg short of, or over, its request is not a PASS either
            problems += [f"{stem}: {p}" for p in probs]
            yields.append({"receiver": rcv["id"], "corner": corner["id"], "yield_status": yld.get("status"),
                           "samples": samples_name, "limits": limits_name,
                           "yield": yield_name, "measurements": digest})
            print(f"  {stem:<16} yield status {yld.get('status')}; problems {len(probs)}")
    # the covered corners, not every declared one: a corner-scoped run is complete when every
    # (receiver, covered corner) population is graded, and the record declares that coverage
    expected = len(spec["receivers"]) * len(covered)
    if len(yields) != expected:
        problems.append(f"{len(yields)} of {expected} (receiver, corner) yield reports were produced")
    status = "PASS" if not problems else "FAIL"
    print(f"status {status}; problems: {len(problems)}")
    for p in problems[:12]:
        print("  -", p)
    if not record:
        return 0 if status == "PASS" else 1

    git = runner.git_metadata()
    cdir = exp_dir / "campaigns" / rid
    rec = exp_dir / "records" / f"{rid}.md"
    if cdir.exists() or rec.exists() or es.manifest_path(exp_dir.name, rid).exists():
        raise MismatchError(f"{rid}: evidence exists; records are append-only")
    # the spec as loaded, not the live file: the requests were built (or compared) from these bytes
    # the envelopes (the job ids come from them) and transcript this run staged, never re-read or
    # searched for in work
    files.update({"mc.json": spec_bytes, **envelopes})
    camp_rows = []
    for c in campaigns:
        # Catch a replaced work file before publishing evidence for this campaign.
        _check_inputs(work, c["inputs"])
        files.update(c["inputs"])
        if c["report"]:
            files[c["report"]] = c["report_bytes"]
        camp_rows.append({"receiver": c["receiver"], "corner": c["corner"], "kind": c["kind"],
                          "stem": c["stem"], "job_ids": c["job_ids"], "report": bool(c["report"]),
                          "exec_pdk": c.get("exec_pdk")})
    manifest = {
        "schema": EVIDENCE_SCHEMA, "record_id": rid, "experiment": exp_dir.name, "status": status,
        "problems": problems, "backend": "batch", "harness_version": HARNESS_VERSION,
        "started_utc": now.isoformat(timespec="seconds"), "author": f"{getpass.getuser()} (agent)",
        "git": git, "klt_version": runner.tool_version([klt, "--version"]), "pdk": pdk,
        "collected_from_batch_set": collected_from,
        "monte_carlo": spec["monte_carlo"], "yield": spec["yield"],
        # the corners this record covers (a subset of the frozen mc.json's when the run was
        # scoped with --corner); mismatch_lint derives campaign/yield completeness from it
        "corners": covered, "campaigns": camp_rows, "yields": yields,
    }
    bench = exp_dir.name
    stored = es.store_run(bench, rid, runner.WORK_DIR / ".stage" / bench / rid, files, manifest)
    try:
        # exclusive: a record another run with this id published during the put is kept
        es.write_new(rec, render_record(spec, rid, manifest, stored, supersedes))
    except FileExistsError as exc:
        raise MismatchError(str(exc)) from exc
    print(f"record: {rec}")
    return 0 if status == "PASS" else 1


def _fmt(x):
    return "-" if x is None else (f"{x:.6g}" if isinstance(x, float) else str(x))


def coverage_clause(covered: list[str], declared: list[str]) -> str:
    """How a record covering the corner ids `covered` states its coverage of the `declared` ones.

    `render_record` writes this text and `mismatch_lint.stored_coverage` compares a record with it.
    """
    uncovered = [c for c in declared if c not in covered]
    if not uncovered:
        return f"covers all {len(declared)} corner(s) mc.json declares"
    return (f"covers {len(covered)} of the {len(declared)} corner(s) mc.json declares and "
            f"makes no claim about {', '.join(f'`{c}`' for c in uncovered)}")


def render_record(spec: dict, rid: str, m: dict, stored: tuple[str, list[dict]], supersedes: str = "") -> str:
    """The record text. `stored` is the published store manifest's sha256 and rows (`es.store_run`)."""
    manifest_sha, rows = stored
    meta = spec["record"]
    rel = f"sim/{m['experiment']}"
    mc, y = m["monte_carlo"], m["yield"]
    corners = "; ".join(f"{c['id']}: {c['process']} / {c['temperature_c']:g} C / {c['supply_v']:g} V" for c in m["corners"])
    jobs = sorted({j for c in m["campaigns"] for j in c["job_ids"]})
    # state the coverage in the record text: a corner-scoped record must not be skim-read as full
    declared_ids = [c["id"] for c in spec["corners"]]
    covered_ids = [c["id"] for c in m["corners"]]
    coverage = coverage_clause(covered_ids, declared_ids)
    scoped = f" -- this record {coverage}" if set(declared_ids) - set(covered_ids) else ""
    lines = [
        f"# {m['experiment']} -- {rid}", "",
        f"- **Record ID**: {rid}",
        f"- **Status**: {m['status']}",
        f"- **Claim**: {spec['claim']}",
        f"- **Netlist provenance**: {meta['netlist_provenance']}",
        f"- **Corners run**: {corners} ({coverage}; each corner a separate Monte Carlo population; basis for the binding corner in the Method section)",
        f"- **Statistical convention**: {meta['statistical_convention']}",
        f"- **Monte Carlo**: seed {mc['seed']}, vary {mc['vary']}, n = {mc['n']} per corner per receiver, "
        f"n = {mc['n_control']} per negative-control campaign; confidence {y['confidence']}, "
        f"target_yield {y['target_yield']}, target CI half-width {y['target_ci_halfwidth']}; {y['sample_size_justification']}",
        f"- **Result**: {m['status']} -- " + ("every row measurement meets its yield claim, with a sufficient sample size and a detected negative control"
                                            if m["status"] == "PASS" else f"{len(m['problems'])} problem(s), listed under Failures; the failure is evidence, not a waived result") + scoped,
        f"- **Links**: {rel}/testbench/, {es.manifest_citation(m['experiment'], rid, manifest_sha)}",
        f"- **Timestamp / author**: {m['started_utc']} / {m['author']}",
        f"- **Supersedes**: {supersedes or '(none)'}",
        "", "## Provenance", "",
        f"- backend: `batch`; batch job ids: {', '.join(f'`{j}`' for j in jobs) or 'none'}",
        f"- klt: `{m['klt_version']}`",
        f"- PDK: `{m['pdk']['name']}` open_pdks `{m['pdk']['open_pdks_commit']}`; model library sha256 `{m['pdk']['lib_sha256']}`",
        f"- harness {HARNESS_VERSION}; repo HEAD `{m['git']['head']}` dirty={m['git']['dirty']}"]
    if m.get("collected_from_batch_set"):
        srcs = ", ".join(f"`{d}`" for d in m["collected_from_batch_set"])
        lines.append(f"- collected (`--from-work`) from the finished batch-set output(s) {srcs} (original envelopes: "
                     "`klt-batch-set-<n>.json`, in that order): the requests and decks were byte-compared with what mc.json "
                     "generates and nothing was resubmitted by the collection; a campaign takes its report from the last "
                     "directory with a complete one (every sample simulated), or from the last with any report when "
                     "none is complete, and the batch job ids above are those of the reports used")
    lines += es.stored_record_section(m['experiment'], rid, rows)
    lines += ["", "## Method", ""] + [f"- {x}" for x in meta["method"]]
    for c in m["corners"]:
        lines.append(f"- Corner `{c['id']}`: {c['basis']}.")
    lines += ["", "## Yield per receiver and corner", "",
              "| receiver | corner | measurement | limits | n | errored | empirical yield (95 % interval) | stddev | sample size | negative control (yield) | status |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for yl in m["yields"]:
        for name, d in yl["measurements"].items():
            lim = d.get("limits") or {}
            lo = f"{'(' if lim.get('exclusive_min') else '['}{_fmt(lim.get('min'))}"
            hi = f"{_fmt(lim.get('max'))}{')' if lim.get('exclusive_max') else ']'}"
            lines.append(f"| {yl['receiver']} | {yl['corner']} | `{name}` | {lo}, {hi} | {_fmt(d['n'])} | {_fmt(d['errored'])} | "
                         f"{_fmt(d['empirical_yield'])} ({_fmt(d['yield_ci_low'])}..{_fmt(d['yield_ci_high'])}) | "
                         f"{_fmt(d['stddev'])} | {d['sample_size_verdict']} | "
                         f"{d['negative_control_verdict']} ({_fmt(d['negative_control_yield'])}) | {d['status']} |")
    lines += ["", "## Failures", ""] + ([f"- {p}" for p in m["problems"]] if m["problems"] else ["- none"])
    lines += ["", meta["footer"], ""]
    return "\n".join(lines)
