"""Toolchain-free tests: matrix, request, result validation, mocked batch runner.

No klt, ngspice or PDK is needed; `klt sim` is replaced by a stub.
"""

import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import run_corners
from conftest import (full_environment, full_provenance, stage_synthetic_outputs, synthetic_report, track_calls,
                      track_opens)
from harness import evidence_lint as lint, matrix as mx, results as rs, runner

SIM = Path(__file__).resolve().parents[1]
TB = json.loads((SIM / "smoke-inverter/testbench/tb.json").read_text())
MATRIX = mx.load()


def test_matrix_is_exactly_45_unique_sky130_tuples():
    pts = MATRIX.points()
    assert len(pts) == len({mx.key(*p) for p in pts}) == 45
    assert set(MATRIX.process) == {"tt", "ff", "ss", "fs", "sf"}
    assert set(MATRIX.temperature_c) == {-40, 27, 100}
    assert set(MATRIX.supply_v) == {3.0, 3.3, 3.6}
    assert MATRIX.pdk["name"] == "sky130A" and MATRIX.pdk["lib"].endswith("sky130.lib.spice")


def test_request_is_the_matrix_and_has_no_inherited_gf180_defaults():
    req = rs.build_request(TB, MATRIX, backend="batch")
    assert mx.check_request(req, MATRIX) == []
    text = json.dumps(req)
    for banned in ("sm141064", "gf180", "typical", "125", "2.97", "3.63"):
        assert banned not in text
    assert req["backend"] == "batch"


def test_gf180_style_request_is_rejected():
    req = rs.build_request(TB, MATRIX, backend="batch")
    req["models"] = {"pdk": "gf180mcuD", "lib": "libs.tech/ngspice/sm141064.ngspice"}
    req["corners"]["process"] = ["typical", "ff", "ss", "fs", "sf"]
    req["corners"]["temperature_c"] = [-40, 27, 125]
    req["corners"]["supply_v"] = {"vsup": [2.97, 3.3, 3.63]}
    problems = mx.check_request(req, MATRIX)
    assert any("models.pdk" in p for p in problems)
    assert any("models.lib" in p for p in problems)
    assert any("differ from corners.json" in p for p in problems)


def test_duplicate_or_dropped_tuple_is_rejected():
    req = rs.build_request(TB, MATRIX, backend="batch")
    req["corners"]["temperature_c"] = [-40, 27, 27]
    assert any("duplicate" in p for p in mx.check_request(req, MATRIX))
    req["corners"]["temperature_c"] = [-40, 27]
    assert any("differ" in p for p in mx.check_request(req, MATRIX))


def test_matrix_loader_returns_the_bytes_of_its_one_read(tmp_path, monkeypatch):
    """`load_by_id_with_bytes` hands back the approved matrix and the bytes it was validated
    from, out of one read: a file replaced after that read cannot supply the bytes a runner
    freezes. `load_by_id` keeps returning the matrix alone."""
    path, raw = mx.CORNERS_JSON, mx.CORNERS_JSON.read_bytes()
    assert mx.load_by_id(mx.LEGACY_ID) == MATRIX
    opened = track_opens(monkeypatch, {path}, b'{"matrix_id": "replaced"}')
    assert mx.load_by_id_with_bytes(mx.LEGACY_ID) == (MATRIX, raw)
    assert opened == [path]
    with pytest.raises(mx.MatrixError, match="not approved"):
        mx.load_by_id_with_bytes("self-declared")
    wrong = mx.APPROVED_MATRICES[mx.RESISTOR_SETS_ID]["file"]
    shutil.copy(SIM / wrong, tmp_path / path.name)
    assert lint.lint_all(tmp_path) == [
        f"{path.name} declares {mx.RESISTOR_SETS_ID!r}, expected {mx.LEGACY_ID!r}"
    ]
    with pytest.raises(mx.MatrixError, match="declares"):
        mx.load_by_id_with_bytes(mx.LEGACY_ID, sim_dir=tmp_path)


def fake_report(tamper=None):
    def values_for(p, t, v):
        vals = {"voh_v": v, "vol_v": 1e-9, "vm_v": v * (0.45 + 0.01 * MATRIX.process.index(p)), "isup_ua": 50.0}
        return {n: x * (-1e-6 if n == "isup_ua" else 1.0) for n, x in vals.items()}
    return synthetic_report(MATRIX, values_for, tamper=tamper,
                            environment=full_environment(MATRIX), provenance=full_provenance(MATRIX))


def test_complete_report_passes():
    results, problems = rs.evaluate(fake_report(), MATRIX.points(), TB)
    assert problems == [] and len(results) == 45 and all(r["status"] == "ok" for r in results)


@pytest.mark.parametrize("tamper,needle", [
    (lambda r: r["corners"].pop(), "missing from report"),
    (lambda r: r["corners"].append(copy.deepcopy(r["corners"][0])), "duplicate corner"),
    (lambda r: r["corners"][3].update(status="error"), "simulation status"),
    (lambda r: r["corners"][3]["measurements"][0].update(value=float("nan")), "non-finite"),
    (lambda r: r["corners"][3]["measurements"][1].update(value=None), "non-finite"),
    (lambda r: r["corners"][3]["measurements"].pop(), "missing or non-finite"),
    (lambda r: r["corners"][3]["measurements"][0].update(value=1.0), "below min"),
    (lambda r: r["corners"].append({**copy.deepcopy(r["corners"][0]), "temperature_c": 125.0}), "unexpected corner"),
])
def test_incomplete_or_failed_grid_never_passes(tamper, needle):
    _, problems = rs.evaluate(fake_report(tamper=tamper), MATRIX.points(), TB)
    assert any(needle in p for p in problems), problems


def test_flat_vm_means_corners_did_not_take_effect():
    def flatten(r):
        for c in r["corners"]:
            c["measurements"][2]["value"] = 0.5 * c["supply_v"]["vsup"]
    _, problems = rs.evaluate(fake_report(tamper=flatten), MATRIX.points(), TB)
    assert any("spread" in p for p in problems)


# ---- mocked runner ----------------------------------------------------------

@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    sim = tmp_path / "sim"
    (sim / "smoke-inverter").mkdir(parents=True)
    shutil.copytree(SIM / "smoke-inverter/testbench", sim / "smoke-inverter/testbench")
    shutil.copy(SIM / "corners.json", sim / "corners.json")
    monkeypatch.setattr(mx, "SIM_DIR", sim)
    monkeypatch.setattr(runner, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(runner, "check_env", lambda m: {
        "open_pdks_commit": m.pdk["open_pdks_commit"], "lib_sha256": m.pdk["lib_sha256"]})
    monkeypatch.setattr(runner, "tool_version", lambda cmd: "klt test")
    monkeypatch.setattr(runner, "_git", lambda *a: "abcdef0" if "--short=7" in a
                        else ("abcdef0" * 5 + "abcde" if "rev-parse" in a else ""))
    return sim


def stub_klt(monkeypatch, tmp_path, report=None, error=None):
    calls = []

    def fake(workdir, backend, pdk_root=None):
        calls.append(backend)
        if error:
            raise runner.RunError(error)
        rep = copy.deepcopy(report or fake_report())
        request = json.loads((workdir / "request.json").read_bytes())
        stage_synthetic_outputs(rep, tmp_path, workdir, request)
        return rep, "", 0

    monkeypatch.setattr(runner, "invoke_klt", fake)
    return calls


def test_runner_stages_deck_at_generated_netlist_name(sandbox, monkeypatch, tmp_path):
    request = rs.build_request(TB, MATRIX, backend="batch")
    request["netlist"] = "renamed.spice"
    monkeypatch.setattr(rs, "build_request", lambda *args, **kwargs: request)
    stub_klt(monkeypatch, tmp_path)

    assert run_corners.main(["smoke-inverter", "--no-write"]) == 0
    work, = (runner.WORK_DIR / "smoke-inverter").iterdir()
    deck = sandbox / "smoke-inverter/testbench" / TB["netlist"]
    assert (work / request["netlist"]).read_bytes() == deck.read_bytes()


def test_batch_success_writes_a_record_the_lint_accepts(sandbox, monkeypatch, tmp_path):
    calls = stub_klt(monkeypatch, tmp_path)
    assert runner.run("smoke-inverter", "batch", True, {}) == 0
    assert calls == ["batch"]
    assert lint.lint_all(sandbox) == []
    rec = next((sandbox / "smoke-inverter/records").glob("*.md")).read_text()
    assert "- **Status**: PASS" in rec and "klt-sim-test" in rec


# ---- one verified PDK identity: refused before staging, recorded as checked (#2113) --------------

PROBE = ["--backend", "local", "--no-write", "--corner", "tt", "--temp", "27", "--supply", "3.3"]


@pytest.mark.parametrize("argv", [[], ["--no-write"], PROBE], ids=["recorded", "no-write", "local-probe"])
def test_a_library_that_is_not_the_pinned_one_is_refused_before_anything_is_staged(sandbox, monkeypatch, tmp_path,
                                                                                  capsys, argv):
    """The preflight finds the pinned revision and a library whose digest is not the matrix's. The
    full grid, recorded or not, and a single-corner local probe each exit 3 naming the measured
    digest: no work directory, no klt call, no record."""
    measured = "0" * 64
    monkeypatch.setattr(runner, "check_env", lambda m: {
        "open_pdks_commit": m.pdk["open_pdks_commit"], "lib_sha256": measured})
    calls = stub_klt(monkeypatch, tmp_path)
    assert run_corners.main(["smoke-inverter", *argv]) == 3
    assert capsys.readouterr().err == ("error: installed PDK differs from the pin in sim/corners.json "
                                       f"(open_pdks {MATRIX.pdk['open_pdks_commit']}, lib sha {measured})\n")
    assert calls == [] and not runner.WORK_DIR.exists()
    assert not (sandbox / "smoke-inverter/records").exists()


def test_a_record_carries_the_identity_its_preflight_was_verified_as(sandbox, monkeypatch, tmp_path):
    """The `pdk` field of a record is what `verified_pdk` returned for the run's preflight, and the
    run asks for it once: the matrix's PDK name and library path, the revision and the digest the
    preflight reported."""
    stub_klt(monkeypatch, tmp_path)
    verified = track_calls(monkeypatch, runner, "verified_pdk")
    assert runner.run("smoke-inverter", "batch", True, {}) == 0
    (matrix, env), = verified
    assert matrix == MATRIX and env == runner.check_env(MATRIX)
    rid = next((sandbox / "smoke-inverter/records").glob("*.md")).stem
    evidence = json.loads((tmp_path / "work/.stage/smoke-inverter" / rid / "evidence.json").read_bytes())
    assert evidence["pdk"] == runner.verified_pdk(MATRIX, env) == {
        "name": "sky130A", "open_pdks_commit": MATRIX.pdk["open_pdks_commit"],
        "lib_sha256": MATRIX.pdk["lib_sha256"], "lib": "libs.tech/ngspice/sky130.lib.spice"}


def test_inputs_replaced_after_loading_are_frozen_as_loaded(sandbox, monkeypatch, tmp_path):
    """Both live files are replaced once the run has loaded its configuration. The request and
    the PASS verdict still come from the loaded testbench and matrix, and the record freezes
    their bytes: neither file is opened again, so an edit made while the grid runs -- here a new
    claim and timeout, and a matrix declaring one point -- cannot reach the evidence."""
    tb_path = sandbox / "smoke-inverter/testbench/tb.json"
    matrix_path = sandbox / "corners.json"
    tb_bytes, matrix_bytes = tb_path.read_bytes(), matrix_path.read_bytes()
    opened = track_opens(monkeypatch, {tb_path, matrix_path})
    check_env = runner.check_env

    def replace_after_loading(matrix):
        env = check_env(matrix)
        tb = json.loads(tb_bytes)
        tb.update(claim="replaced while the grid ran", timeout_s=1)
        tb_path.write_text(json.dumps(tb))
        live = json.loads(matrix_bytes)
        live["expected_points"] = 1
        matrix_path.write_text(json.dumps(live))
        opened.clear()
        return env

    monkeypatch.setattr(runner, "check_env", replace_after_loading)
    stub_klt(monkeypatch, tmp_path)
    assert runner.run("smoke-inverter", "batch", True, {}) == 0
    assert opened == []
    rid = next((sandbox / "smoke-inverter/records").glob("*.md")).stem
    stage = tmp_path / "work/.stage/smoke-inverter" / rid
    request_bytes = (stage / "request.json").read_bytes()
    evidence = json.loads((stage / "evidence.json").read_bytes())
    assert json.loads(request_bytes) == rs.build_request(TB, MATRIX, backend="batch")
    assert evidence["status"] == "PASS" and len(evidence["results"]) == 45
    assert evidence["axes"] == {"process": list(MATRIX.process), "temperature_c": list(MATRIX.temperature_c),
                                "supply_v": list(MATRIX.supply_v)}
    for name, original in (("tb.json", tb_bytes), ("corners.json", matrix_bytes)):
        assert (stage / name).read_bytes() == original
        assert evidence["files"][name] == runner.sha256_bytes(original)
    rec = (sandbox / "smoke-inverter/records" / f"{rid}.md").read_text()
    assert f"- **Claim**: {TB['claim']}" in rec and "45/45 corners simulated" in rec


def listing(matrix: mx.Matrix) -> str:
    """What `--list` prints for a matrix."""
    lines = [f"{i:>2} {mx.corner_id(*p)}" for i, p in enumerate(matrix.points(), 1)]
    return "\n".join([*lines, f"{len(matrix.points())} points; pdk {matrix.pdk['name']} {matrix.pdk['lib']}"]) + "\n"


def test_cli_experiment_opens_its_matrix_once_and_resolves_its_testbench_once(sandbox, monkeypatch, tmp_path):
    """`run_corners.py <experiment>` opens the 45-point matrix once -- the runner's read, whose
    bytes the record freezes -- and resolves the testbench once. `--matrix` serves `--list` and
    `--check-env` only: the CLI used to load and discard it on the way to an experiment, and the
    runner to resolve the variant a second time for its matrix id (#1041)."""
    calls = stub_klt(monkeypatch, tmp_path)
    paths = {sandbox / "corners.json", sandbox / "corners-resistor-sets.json"}
    opened = track_opens(monkeypatch, paths)
    resolved = track_calls(monkeypatch, rs, "resolve_tb")
    assert run_corners.main(["smoke-inverter"]) == 0
    assert calls == ["batch"]
    assert opened == [sandbox / "corners.json"]
    assert [c[1] for c in resolved] == [None]
    assert lint.lint_all(sandbox) == []


def test_cli_debug_subset_grades_approved_points_in_matrix_order(sandbox, monkeypatch, capsys):
    def empty_report(workdir, backend, pdk_root):
        request = json.loads((workdir / "request.json").read_bytes())
        assert request["corners"] == {
            "process": ["ss", "off-matrix", "tt", "ss"],
            "temperature_c": list(MATRIX.temperature_c),
            "supply_v": {MATRIX.supply_source: [3.3]},
        }
        return {"corners": []}, "", 0

    monkeypatch.setattr(runner, "invoke_klt", empty_report)
    git_calls = track_calls(monkeypatch, runner, "_git")
    version_calls = track_calls(monkeypatch, runner, "tool_version")
    assert run_corners.main(["smoke-inverter", "--backend", "local", "--no-write",
                             "--corner", "ss", "off-matrix", "tt", "ss", "--supply", "3.3"]) == 1
    assert git_calls == [("rev-parse", "--short=7", "HEAD")]
    assert version_calls == []
    missing = [line.strip() for line in capsys.readouterr().out.splitlines() if "missing from report" in line]
    assert missing == [f"- {mx.corner_id(process, temp, 3.3)}: missing from report"
                       for process in ("tt", "ss") for temp in MATRIX.temperature_c]


@pytest.mark.parametrize("matrix_id", [mx.LEGACY_ID, mx.RESISTOR_SETS_ID])
def test_list_prints_the_matrix_the_flag_selects(capsys, matrix_id):
    assert run_corners.main(["--list", "--matrix", matrix_id]) == 0
    assert capsys.readouterr().out == listing(mx.load_by_id(matrix_id))


def test_check_env_opens_only_the_matrix_the_flag_selects(sandbox, monkeypatch, capsys):
    """`--check-env --matrix pvt225-mos-rc` checks the 225-point matrix and opens no other; an
    experiment named beside an inspection flag is not run."""
    shutil.copy(SIM / "corners-resistor-sets.json", sandbox / "corners-resistor-sets.json")
    matrix = mx.load_by_id(mx.RESISTOR_SETS_ID)
    check_env = runner.check_env
    checked = track_calls(monkeypatch, runner, "check_env")
    monkeypatch.setattr(runner, "run", lambda *a, **k: pytest.fail("an inspection flag reached the runner"))
    opened = track_opens(monkeypatch, {sandbox / "corners.json", sandbox / "corners-resistor-sets.json"})
    assert run_corners.main(["--check-env", "--matrix", mx.RESISTOR_SETS_ID, "smoke-inverter"]) == 0
    assert opened == [sandbox / "corners-resistor-sets.json"]
    assert len(checked) == 1 and checked[0][0] == matrix
    assert capsys.readouterr().out == "".join(f"{k}: {v}\n" for k, v in check_env(matrix).items())


def test_list_takes_precedence_over_check_env_and_the_experiment(sandbox, monkeypatch, capsys):
    shutil.copy(SIM / "corners-resistor-sets.json", sandbox / "corners-resistor-sets.json")
    matrix = mx.load_by_id(mx.RESISTOR_SETS_ID)
    for name in ("check_env", "run"):
        monkeypatch.setattr(runner, name, lambda *a, _name=name, **k: pytest.fail(f"{_name} ran under --list"))
    opened = track_opens(monkeypatch, {sandbox / "corners.json", sandbox / "corners-resistor-sets.json"})
    argv = ["--list", "--check-env", "--matrix", mx.RESISTOR_SETS_ID, "smoke-inverter"]
    assert run_corners.main(argv) == 0
    assert opened == [sandbox / "corners-resistor-sets.json"]
    assert capsys.readouterr().out == listing(matrix)


def test_backend_error_fails_without_any_local_run(sandbox, monkeypatch, tmp_path):
    calls = stub_klt(monkeypatch, tmp_path, error="batch submit failed: no credentials")
    monkeypatch.setattr(runner.subprocess, "run",
                        lambda cmd, *a, **k: pytest.fail(f"a subprocess was launched during a mocked run: {cmd}"))
    assert runner.run("smoke-inverter", "batch", True, {}) == 2
    assert calls == ["batch"]  # exactly one attempt, on batch, no fallback
    rec = next((sandbox / "smoke-inverter/records").glob("*.md")).read_text()
    assert "- **Status**: FAIL" in rec
    assert lint.lint_all(sandbox) == []  # a failed attempt is preserved, valid, failed evidence


# ---- what a refused `klt sim` printed, as the record's failure bullet states it ------------

BACKEND_ERROR = "backend error: klt sim (batch) produced no JSON report (exit {}); "
KLT_WARNING = ("klt: warning: 2 installs provide PDK variant 'sky130A'; read /home/ubuntu/.ciel "
               "(search root: ~/.ciel), skipped /home/ubuntu/.volare (search root: ~/.volare).\n")


def klt_error(message, code=None):
    """The JSON object `klt` prints for a refused request: `code` only where the backend has one."""
    err = {"command": "sim", "message": message, **({"code": code} if code else {})}
    return json.dumps({"schema_version": 1, "error": err}, indent=2) + "\n"


def stub_klt_process(monkeypatch, stdout="", stderr="", returncode=1):
    """Replace the `klt sim` subprocess with one that printed no report -- `stdout`/`stderr` are
    what the backend printed -- so the run fails through the real `invoke_klt`."""
    monkeypatch.setattr(runner.subprocess, "run",
                        lambda cmd, *a, **k: subprocess.CompletedProcess(cmd, returncode, stdout, stderr))


def failed_record(sim, monkeypatch, **printed):
    """Run the experiment against a `klt sim` that printed no report (`printed` as
    `stub_klt_process` takes it); the record the failed attempt minted."""
    stub_klt_process(monkeypatch, **printed)
    assert runner.run("smoke-inverter", "batch", True, {}) == 2
    return next((sim / "smoke-inverter/records").glob("*.md")).read_text()


def failures_bullets(record):
    """The bullets of a record's `## Failures` section."""
    section = record.split("\n## Failures", 1)[1].split("\n## ", 1)[0]
    return [ln for ln in section.splitlines() if ln.startswith("- ")]


@pytest.fixture
def detailed(sandbox):
    """The sandbox experiment with a `record.detailed` block, as the analog blocks have: its
    failures get a `## Failures` section of their own."""
    path = sandbox / "smoke-inverter/testbench/tb.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "record": {"detailed": True}}))
    return sandbox


NO_CAPACITY = "batch backend failed: no capacity in any of the 30 pools after 3 attempt(s)"
MAX_UNITS = "request.batch.max_units_per_job 20 leaves a job of 19 units"
MAX_INSTANCES = ("batch backend failed: 8 instance(s) already running + 1 requested exceeds "
                 "BATCH_MAX_CONCURRENT_INSTANCES=8")
TRACEBACK = ('Traceback (most recent call last):\n  File "/home/u/.local/bin/klt", line 8, in <module>\n\n'
             "KeyError: 'timeout_s'\n")


@pytest.mark.parametrize("printed,reason", [
    ({"stderr": klt_error(NO_CAPACITY, code="batch_no_capacity")}, f"batch_no_capacity: {NO_CAPACITY}"),
    ({"stderr": KLT_WARNING + klt_error(MAX_UNITS, code="batch_max_units_per_job_invalid")},
     f"batch_max_units_per_job_invalid: {MAX_UNITS}"),
    ({"stderr": klt_error(MAX_INSTANCES)}, MAX_INSTANCES),
    ({"stderr": TRACEBACK},
     ('Traceback (most recent call last): | File "/home/u/.local/bin/klt", line 8, in <module> | '
      "KeyError: 'timeout_s'")),
    ({"stderr": "usage: klt sim REQUEST\n", "returncode": 2}, "usage: klt sim REQUEST"),
    ({"stdout": "[1, 2]\n", "returncode": 0}, "[1, 2]"),
    ({}, "no output on stderr or stdout"),
    ({"stderr": " \n\n"}, "no output on stderr or stdout"),
    ({"stderr": " \n", "stdout": "worker stopped before startup\n"}, "worker stopped before startup"),
], ids=["json-code", "warning-then-json-code", "json-no-code", "traceback", "usage-on-stderr",
        "array-on-stdout", "no-output", "blank-output",
        "blank-stderr-stdout"])
def test_backend_failure_bullet_names_what_the_backend_printed(detailed, monkeypatch, printed, reason):
    """The bullet is one line carrying the backend's own reason: a JSON error's `code` and
    `message`, after any `klt: warning:` lines; else the non-empty lines of what was printed,
    tail first; else that nothing was. The stored evidence stays valid."""
    rec = failed_record(detailed, monkeypatch, **printed)
    [bullet] = failures_bullets(rec)
    assert bullet == "- " + BACKEND_ERROR.format(printed.get("returncode", 1)) + reason
    assert lint.lint_all(detailed) == []


def test_backend_failure_reason_reaches_a_smoke_records_result_line(sandbox, monkeypatch):
    """A record without a `## Failures` section states the problem in its `Result` line, so a
    message that spans lines in the JSON object arrives there on one line."""
    stderr = KLT_WARNING + klt_error("first line\n  second line", code="batch_no_capacity")
    rec = failed_record(sandbox, monkeypatch, stderr=stderr)
    assert "\n## Failures" not in rec
    [result] = [ln for ln in rec.splitlines() if ln.startswith("- **Result**: ")]
    assert result.endswith("; problems: " + BACKEND_ERROR.format(1) + "batch_no_capacity: first line second line")


def test_a_long_backend_error_message_is_cut_to_its_head(detailed, monkeypatch):
    """The record is committed to a public repo: the reason is bounded, and a JSON message keeps
    its start, where the backend says what went wrong. The object is parsed whole, before the
    stored tail is cut: longer than that tail, it still reads as the error it is."""
    stderr = klt_error("x" * 3000, code="batch_no_capacity")
    [bullet] = failures_bullets(failed_record(detailed, monkeypatch, stderr=stderr))
    reason = bullet.removeprefix("- " + BACKEND_ERROR.format(1))
    assert len(reason) == runner.REASON_MAX_CHARS
    assert reason.startswith("batch_no_capacity: xxx") and reason.endswith("...")


def test_a_long_traceback_is_cut_to_its_tail(detailed, monkeypatch):
    """The reason is bounded the other way round for a traceback: it keeps its end, where the
    exception is named, and its first lines give way."""
    lines = [f'  File "line{i}.py", line {i}' for i in range(60)]
    stderr = "\n".join(lines) + "\nKeyError: 'timeout_s'\n"
    [bullet] = failures_bullets(failed_record(detailed, monkeypatch, stderr=stderr))
    reason = bullet.removeprefix("- " + BACKEND_ERROR.format(1))
    assert len(reason) <= runner.REASON_MAX_CHARS
    assert reason.endswith("KeyError: 'timeout_s'") and "line0" not in reason


def test_incomplete_batch_result_is_recorded_as_fail(sandbox, monkeypatch, tmp_path):
    rep = fake_report()
    rep["corners"].pop()
    stub_klt(monkeypatch, tmp_path, report=rep)
    assert runner.run("smoke-inverter", "batch", True, {}) == 1
    rec = next((sandbox / "smoke-inverter/records").glob("*.md")).read_text()
    assert "- **Status**: FAIL" in rec


def test_full_grid_cannot_run_locally_and_subsets_cannot_be_recorded(sandbox, monkeypatch, tmp_path):
    calls = stub_klt(monkeypatch, tmp_path)
    with pytest.raises(runner.RunError):
        runner.run("smoke-inverter", "local", False, {})
    with pytest.raises(runner.RunError):
        runner.run("smoke-inverter", "batch", True, {"process": ["tt"]})
    assert calls == []


def test_job_id_of_a_sharded_report_joins_every_member_and_needs_all():
    fleet = [{"job_id": "klt-sim-a"}, {"job_id": "klt-sim-b"}]
    assert rs.job_id({"environment": {"remote": {"fleet": fleet}}}) == "klt-sim-a,klt-sim-b"
    assert rs.job_id({"environment": {"remote": {"fleet": fleet + [None]}}}) is None


@pytest.mark.parametrize("remote", ["klt-sim-a", {"id": "klt-sim-a"}, {"fleet": []}, None])
def test_job_id_reads_only_the_field_klt_writes(remote):
    assert rs.job_id({"environment": {"remote": remote}}) is None


def test_batch_hosts_keeps_every_position_and_gives_ids_only_when_each_host_has_one():
    """The one host lookup both record families use: a one-job report is its own host, a sharded
    one lists its fleet in order. An entry that is not an object stays in place as an empty host,
    and one host without an id empties the id list rather than shortening it (#2093)."""
    direct = {"job_id": "klt-sim-a", "instance_type": "c7i"}
    assert rs.batch_hosts({"environment": {"remote": direct}}) == ([direct], ["klt-sim-a"])
    a, b, c = ({"job_id": f"klt-sim-{x}", "lifecycle": "spot"} for x in "abc")
    assert rs.batch_hosts({"environment": {"remote": {"fleet": [a, b, c]}}}) == (
        [a, b, c], ["klt-sim-a", "klt-sim-b", "klt-sim-c"])
    assert rs.batch_hosts({"environment": {"remote": {"fleet": [a, None, c]}}}) == ([a, {}, c], [])
    unnamed = {"lifecycle": "spot"}
    assert rs.batch_hosts({"environment": {"remote": {"fleet": [a, b, unnamed]}}}) == ([a, b, unnamed], [])
    assert rs.batch_hosts({"environment": {"remote": {"fleet": ["klt-sim-a", 7]}}}) == ([{}, {}], [])


@pytest.mark.parametrize("report", [{}, {"environment": None}, {"environment": {"remote": None}},
                                    {"environment": {"remote": "klt-sim-a"}},
                                    {"environment": {"remote": {"fleet": [], "job_id": "klt-sim-a"}}}])
def test_batch_hosts_of_a_report_that_names_no_host_is_empty(report):
    assert rs.batch_hosts(report) == ([], [])
    assert rs.job_id(report) is None
