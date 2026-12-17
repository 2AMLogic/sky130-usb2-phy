"""Toolchain-free tests: matrix, request, result validation, mocked batch runner.

No klt, ngspice or PDK is needed; `klt sim` is replaced by a stub.
"""

import copy
import json
import shutil
from pathlib import Path

import pytest

from conftest import full_environment, full_provenance, synthetic_report, track_opens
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


def test_matrix_loader_returns_the_bytes_of_its_one_read(monkeypatch):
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
    monkeypatch.setattr(mx, "CORNERS_JSON", mx.SIM_DIR / "corners-resistor-sets.json")
    with pytest.raises(mx.MatrixError, match="declares"):
        mx.load_by_id_with_bytes(mx.LEGACY_ID)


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
    monkeypatch.setattr(mx, "CORNERS_JSON", sim / "corners.json")
    monkeypatch.setattr(runner, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(runner, "check_env", lambda m: {
        "open_pdks_commit": m.pdk["open_pdks_commit"], "lib_sha256": m.pdk["lib_sha256"]})
    monkeypatch.setattr(runner, "tool_version", lambda cmd: "klt test")
    monkeypatch.setattr(runner, "_git", lambda *a: "abcdef0" if "--short=7" in a
                        else ("abcdef0" * 5 + "abcde" if "rev-parse" in a else ""))
    return sim


def stub_klt(monkeypatch, tmp_path, report=None, error=None):
    calls = []

    def fake(request_path, outdir, backend, workdir, pdk_root=None):
        calls.append(backend)
        if error:
            raise runner.RunError(error)
        rep = copy.deepcopy(report or fake_report())
        for c in rep["corners"]:
            log = tmp_path / f"{c['process']}{c['temperature_c']}{c['supply_v']['vsup']}.log"
            log.write_text("ngspice log\n")
            c["artifacts"] = {"log": str(log)}
        body = (workdir / "body.spice").read_bytes()
        rep["environment"]["netlist_sha256"] = runner.sha256_bytes(body)
        return rep, "", 0

    monkeypatch.setattr(runner, "invoke_klt", fake)
    return calls


def test_batch_success_writes_a_record_the_lint_accepts(sandbox, monkeypatch, tmp_path):
    calls = stub_klt(monkeypatch, tmp_path)
    assert runner.run("smoke-inverter", "batch", True, {}) == 0
    assert calls == ["batch"]
    assert lint.lint_all(sandbox) == []
    rec = next((sandbox / "smoke-inverter/records").glob("*.md")).read_text()
    assert "- **Status**: PASS" in rec and "klt-sim-test" in rec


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


def test_backend_error_fails_without_any_local_run(sandbox, monkeypatch, tmp_path):
    calls = stub_klt(monkeypatch, tmp_path, error="batch submit failed: no credentials")
    monkeypatch.setattr(runner.subprocess, "run",
                        lambda cmd, *a, **k: pytest.fail(f"a subprocess was launched during a mocked run: {cmd}"))
    assert runner.run("smoke-inverter", "batch", True, {}) == 2
    assert calls == ["batch"]  # exactly one attempt, on batch, no fallback
    rec = next((sandbox / "smoke-inverter/records").glob("*.md")).read_text()
    assert "- **Status**: FAIL" in rec
    assert lint.lint_all(sandbox) == []  # a failed attempt is preserved, valid, failed evidence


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
