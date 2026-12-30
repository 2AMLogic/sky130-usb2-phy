"""Toolchain-free tests for resistor-set (sheet-resistance) corner coverage (#126).

No klt, ngspice or PDK: the library text is synthetic and `klt sim` is a stub. They prove the
approved-matrix policy (a self-declared matrix is rejected), the 225-point expansion, the
section -> parameter-set mapping check, variant resolution that cannot relax a bound, and that
the lint validates new 225-point records and legacy 45-point records each against their own
frozen, approved matrix. They say nothing about the circuit; that is the recorded batch run.
"""

import copy
import json
import re
import shutil
from pathlib import Path

import pytest

import run_corners
from conftest import (RL, copy_committed_record, full_environment, full_provenance, synthetic_report, track_calls,
                      track_opens, v_of)
from harness import evidence_lint as lint, evidence_store as es, matrix as mx, pdk_pin, results as rs, runner
from harness.integrity import sha256_file

SIM = Path(__file__).resolve().parents[1]
EXP = SIM / "dplus-pullup-tolerance"
TB = json.loads((EXP / "testbench/tb.json").read_text())
LEGACY = mx.load()
RES = mx.load_by_id(mx.RESISTOR_SETS_ID)
VTB = rs.resolve_tb(TB, "resistor-sets")
# the single self-contained legacy 45-point PASS record the sandbox seeds (Supersedes: (none))
LEGACY45_RID = "20261009-172948-d85f0dc"


def test_resistor_matrix_is_225_unique_points_over_25_sections():
    pts = RES.points()
    assert len(pts) == len({mx.key(*p) for p in pts}) == 225 == RES.expected_points
    assert len(set(RES.process)) == 25 and set(RES.process) == set(mx.SECTION_MAP)
    # every MOS corner is crossed with every resistor/capacitor set, plus typical
    assert {(m, r, c) for m, r, c in mx.SECTION_MAP.values()} == {
        (m, *rc) for m in mx.MOS_CORNERS for rc in mx.RC_SETS.values()}
    assert RES.matrix_id == mx.RESISTOR_SETS_ID and LEGACY.matrix_id == mx.LEGACY_ID
    assert set(LEGACY.process) <= set(RES.process) and len(LEGACY.points()) == 45
    assert set(RES.temperature_c) == set(LEGACY.temperature_c) and set(RES.supply_v) == set(LEGACY.supply_v)


def test_bare_suffix_sections_carry_the_tt_mos_corner():
    assert mx.SECTION_MAP["hh"] == ("tt", "high", "high") and mx.SECTION_MAP["ss_hl"] == ("ss", "high", "low")
    assert mx.SECTION_MAP["lh"] == ("tt", "low", "high") and mx.SECTION_MAP["ff"] == ("ff", "typical", "typical")


def _data(matrix_file="corners-resistor-sets.json"):
    return json.loads((SIM / matrix_file).read_text())


@pytest.mark.parametrize("mutate,needle", [
    (lambda d: d["process"].append("tt_xx"), "not an approved"),
    (lambda d: d["process"].remove("hh"), "expands to"),          # omitted resistor set
    (lambda d: d["process"].append("tt"), "duplicate"),          # duplicate tuples
    (lambda d: d.update(matrix_id="self-declared"), "not an approved"),
    (lambda d: d.update(schema="sky130-usb2-phy.sim.corners/9"), "schema"),
    (lambda d: d.update(supply_v=[3.0, 3.6]), "expands to"),
    (lambda d: d.update(temperature_c=[-40.0, 27.0, 125.0]), "approved"),
    (lambda d: d.update(supply_v=[2.97, 3.3, 3.63]), "approved"),
    (lambda d: d["pdk"].update(name="gf180mcuD"), "sky130A"),
    (lambda d: d.update(supply_source="vdd"), "approved"),
])
def test_unapproved_or_incomplete_matrices_are_rejected(mutate, needle):
    d = _data()
    mutate(d)
    with pytest.raises(mx.MatrixError, match=needle):
        mx.from_dict(d)


def test_a_shrunk_matrix_cannot_claim_the_approved_id_even_if_self_consistent():
    d = _data()
    d["process"] = [p for p in d["process"] if p not in ("hh", "sf_hh", "ff_hh", "ss_hh", "fs_hh")]
    d["expected_points"] = len(d["process"]) * 9
    with pytest.raises(mx.MatrixError, match="approved"):
        mx.from_dict(d)


def test_legacy_45_point_schema_stays_valid_and_cannot_smuggle_resistor_sections():
    assert mx.from_dict(_data("corners.json")).matrix_id == mx.LEGACY_ID
    d = _data("corners.json")
    d["process"][0] = "hh"
    with pytest.raises(mx.MatrixError):
        mx.from_dict(d)
    d = _data("corners.json")
    d["process"] += ["ll"]
    d["expected_points"] = 54
    with pytest.raises(mx.MatrixError):
        mx.from_dict(d)


def test_request_must_equal_the_selected_matrix():
    req = rs.build_request(VTB, RES, backend="batch")
    assert mx.check_request(req, RES) == []
    assert any("differ" in p for p in mx.check_request(req, LEGACY))  # not the 45-point matrix
    short = copy.deepcopy(req)
    short["corners"]["process"].remove("lh")
    assert any("missing" in p for p in mx.check_request(short, RES))
    dup = copy.deepcopy(req)
    dup["corners"]["process"].append("hh")
    assert any("duplicate" in p for p in mx.check_request(dup, RES))
    base = rs.build_request(rs.resolve_tb(TB), LEGACY, backend="batch")
    assert any("extra" in p or "differ" in p for p in mx.check_request(base, RES))


# ---- section mapping against the (synthetic) library text

def _lib(broken=None):
    lines = []
    for sec, (mos, res, cap) in mx.SECTION_MAP.items():
        inc = runner.expected_includes(sec)
        if sec == broken:
            inc = [i.replace("res_high", "res_typical") for i in inc]
        lines += [f".lib {sec}", ".param mc_mm_switch=0"] + [f'.include "{i}"' for i in inc] + [f".endl {sec}", ""]
    return "\n".join(lines).encode()


def _inc(broken=None):
    return runner.lib_section_includes_bytes(_lib(broken=broken))


def test_section_mapping_is_checked_against_the_library():
    ev, bad = runner.section_evidence(_inc(), RES.process)
    assert bad == [] and ev["ss_hl"]["includes"][1] == "r+c/res_high__cap_low.spice"
    ev, bad = runner.section_evidence(_inc(broken="hh"), RES.process)
    assert len(bad) == 1 and bad[0].startswith("hh:")


def test_a_section_missing_from_the_library_is_a_mismatch():
    lib = _lib().replace(b".lib lh\n", b".lib lh_renamed\n").replace(b".endl lh\n", b".endl lh_renamed\n")
    _, bad = runner.section_evidence(runner.lib_section_includes_bytes(lib), RES.process)
    assert any(b.startswith("lh:") for b in bad)


def test_pinned_library_mapping_if_installed():
    hit = pdk_pin.search_tree("sky130A", pdk_pin.ngspice_tree)
    if hit is None:
        pytest.skip("sky130A not installed here")
    _, pdk = hit
    lib = pdk / RES.pdk["lib"]
    if sha256_file(lib) != RES.pdk["lib_sha256"]:
        pytest.skip("installed library is not the pinned one")
    ev, bad = runner.section_evidence(runner.lib_section_includes_bytes(lib.read_bytes()), RES.process)
    assert bad == []
    if pdk_pin.open_pdks_commit(pdk) != RES.pdk["open_pdks_commit"]:
        pytest.skip("installed PDK is not at the pinned open_pdks revision")
    # the one-read preflight digests and maps that same installed library to the pin (#796)
    env, available = runner.check_env_with_sections(RES)
    assert env["lib"] == str(lib) and env["lib_sha256"] == RES.pdk["lib_sha256"]
    assert env["sections"] == ev and env["sections_present"] == list(RES.process)
    assert set(available) == set(runner.lib_section_includes_bytes(lib.read_bytes()))
    assert "tt_mm" in available  # a section no base matrix names, which the Monte Carlo runner needs


# ---- variants

def test_variant_selects_the_matrix_and_cannot_relax_a_bound():
    assert rs.resolve_tb(TB)["matrix_id"] == mx.LEGACY_ID
    assert VTB["matrix_id"] == mx.RESISTOR_SETS_ID
    for k in ("trim", "checks", "measure", "analysis", "netlist", "include"):
        assert VTB[k] == TB[k]
    assert (VTB["trim"]["lo_ohm"], VTB["trim"]["hi_ohm"], VTB["trim"]["target_ohm"]) == (1425, 1575, 1500)
    assert "variants" not in VTB and "225" in VTB["claim"] and "45-point" not in VTB["claim"]
    assert VTB["record"]["method"][:2] == TB["record"]["method"][:2]
    with pytest.raises(rs.VariantError):
        rs.resolve_tb(TB, "nope")
    bad = copy.deepcopy(TB)
    bad["variants"]["resistor-sets"]["trim"] = {"lo_ohm": 1000}
    with pytest.raises(rs.VariantError, match="may not override"):
        rs.resolve_tb(bad, "resistor-sets")


def test_variant_inherits_the_explicit_base_matrix():
    tb = {"matrix_id": mx.RESISTOR_SETS_ID, "variants": {"same-grid": {}}}
    assert rs.resolve_tb(tb)["matrix_id"] == mx.RESISTOR_SETS_ID
    assert rs.resolve_tb(tb, "same-grid")["matrix_id"] == mx.RESISTOR_SETS_ID


# ---- mocked batch run of the variant, and the lint

def fake_report(matrix, tamper=None):
    def values_for(p, t, v):
        _, res, _ = mx.SECTION_MAP[p]
        rscale = {"typical": 1.0, "low": 0.9, "high": 1.1}[res] * (1.0 + (t - 27.0) * 0.0009)
        vals = {f"vdp_c{k:02d}_v": v_of((1950.0 - 52.0 * k) * rscale, v) for k in range(16)}
        vals.update({"voff_d1_v": 2e-6, "voff_d0_v": 2e-6, "ioff_d1_na": 0.1, "ioff_d0_na": 0.1,
                     "ioff_dz_na": 0.1, "ioff_dh_na": -0.001, "isup_d1_na": 0.1, "isup_d0_na": 0.1,
                     "isup_dz_na": 0.1, "isup_dh_na": 0.01})
        # the two derived `expr` measurements carrying row 6-14's bounds
        vals.update(r_c00_ohm=1950.0 * rscale, r_c15_ohm=(1950.0 - 52.0 * 15) * rscale)
        return {n: x / float(TB["measure"][n].get("scale", 1.0)) for n, x in vals.items()}
    return synthetic_report(matrix, values_for, tamper=tamper,
                            environment=full_environment(matrix), provenance=full_provenance(matrix))


def test_good_225_report_passes_and_missing_resistor_set_fails():
    results, problems = rs.evaluate(fake_report(RES), RES.points(), VTB)
    assert problems == [] and len(results) == 225
    _, problems = rs.evaluate(fake_report(RES, lambda r: r["corners"].__setitem__(
        slice(None), [c for c in r["corners"] if c["process"] != "hh"])), RES.points(), VTB)
    assert sum("missing from report" in p for p in problems) == 9
    # incomplete trim-code data in one resistor-set corner fails closed
    def drop_code(r):
        c = next(c for c in r["corners"] if c["process"] == "sf_lh")
        c["measurements"] = [m for m in c["measurements"] if m["name"] != "vdp_c07_v"]
    _, problems = rs.evaluate(fake_report(RES, drop_code), RES.points(), VTB)
    assert any("vdp_c07_v" in p for p in problems)


def test_no_passing_code_at_a_resistor_corner_is_a_failure_not_relaxed():
    def high_r(r):
        for c in r["corners"]:
            if c["process"] == "hl" and c["temperature_c"] == 100.0 and c["supply_v"]["vsup"] == 3.0:
                for m in c["measurements"]:
                    if m["name"].startswith("vdp_c"):
                        k = int(m["name"][5:7])
                        m["value"] = v_of(1700.0 - k * 3, 3.0)
    _, problems = rs.evaluate(fake_report(RES, high_r), RES.points(), VTB)
    assert any("hl_100c_3.00v" in p and "no trim code inside [1425, 1575]" in p for p in problems)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    sim = tmp_path / "sim"
    sim.mkdir()
    shutil.copytree(EXP / "testbench", sim / EXP.name / "testbench")
    (tmp_path / "design/netlist").mkdir(parents=True)
    shutil.copy(SIM.parent / "design/netlist/dplus_pullup.spice", tmp_path / "design/netlist/dplus_pullup.spice")
    for f in ("corners.json", "corners-resistor-sets.json"):
        shutil.copy(SIM / f, sim / f)
    monkeypatch.setattr(mx, "SIM_DIR", sim)
    monkeypatch.setattr(mx, "CORNERS_JSON", sim / "corners.json")
    monkeypatch.setattr(runner, "WORK_DIR", tmp_path / "work")

    def env(m):
        ev, bad = runner.section_evidence(_inc(), m.process)
        assert bad == []
        return {"open_pdks_commit": m.pdk["open_pdks_commit"], "lib_sha256": m.pdk["lib_sha256"], "sections": ev}

    monkeypatch.setattr(runner, "check_env", env)
    monkeypatch.setattr(runner, "tool_version", lambda cmd: "klt test")
    monkeypatch.setattr(runner, "_git", lambda *a: "abcdef0" if "--short=7" in a
                        else ("abcdef0" * 5 + "abcde" if "rev-parse" in a else ""))

    def fake(workdir, backend, pdk_root=None):
        req = json.loads((workdir / "request.json").read_text())
        mat = RES if len(req["corners"]["process"]) == 25 else LEGACY
        rep = fake_report(mat)
        for c in rep["corners"]:
            log = tmp_path / f"{c['process']}{c['temperature_c']}{c['supply_v']['vsup']}.log"
            log.write_text("ngspice log\n")
            c["artifacts"] = {"log": str(log)}
        body = (workdir / req["netlist"]).read_bytes()
        rep["environment"]["netlist_sha256"] = runner.sha256_bytes(body)
        return rep, "", 0

    monkeypatch.setattr(runner, "invoke_klt", fake)
    monkeypatch.setattr(runner.subprocess, "run",
                        lambda cmd, *a, **k: pytest.fail(f"a subprocess was launched during a mocked run: {cmd}"))
    return sim


def test_variant_run_writes_a_225_point_record_the_lint_accepts(sandbox):
    copy_committed_record(EXP, sandbox / EXP.name, LEGACY45_RID)
    assert lint.lint_all(sandbox) == []  # legacy 45-point records validate against their own matrix
    assert runner.run("dplus-pullup-tolerance", "batch", True, {}, variant="resistor-sets") == 0
    new = sorted({p.stem for p in (sandbox / EXP.name / "records").glob("*.md")} - {LEGACY45_RID})
    assert len(new) == 1
    rid = new[0]
    rec = (sandbox / EXP.name / "records" / f"{rid}.md").read_text()
    assert "225 points" in rec and "sim/corners-resistor-sets.json" in rec and "pvt225-mos-rc" in rec
    assert "- **Status**: PASS" in rec and "225 unique" not in rec
    assert lint.lint_all(sandbox) == []
    assert not (sandbox / EXP.name / "corners" / rid).exists()  # bytes went to the store, not to git
    cdir = sandbox.parent / "work/.stage" / EXP.name / rid
    man = json.loads((cdir / "evidence.json").read_text())
    frozen = (SIM / "corners-resistor-sets.json").read_bytes()
    assert (cdir / "corners.json").read_bytes() == frozen
    assert man["files"]["corners.json"] == runner.sha256_bytes(frozen)
    assert man["variant"] == "resistor-sets" and man["matrix_id"] == mx.RESISTOR_SETS_ID
    assert man["sections"]["ss_hl"]["resistor_set"] == "high" and len(man["sections"]) == 25
    assert len([n for n in man["files"] if n.endswith(".log")]) == 225


def test_variant_run_indexes_each_report_row_once(sandbox, monkeypatch, tmp_path):
    report = fake_report(RES)
    expected, problems = rs.evaluate(report, RES.points(), VTB)
    assert problems == []
    rows = report["corners"]
    common_log = tmp_path / "original.log"
    common_log.write_bytes(b"original log\n")
    for row in rows:
        row["artifacts"]["log"] = str(common_log)
    rows[1]["artifacts"]["log"] = None

    # Give the duplicate a different value, limit verdict and raw log.
    name = "r_c00_ohm"
    duplicate = copy.deepcopy(rows[0])
    duplicate["status"] = "error"
    next(m for m in duplicate["measurements"] if m["name"] == name).update(value=0, status="fail")
    last_log = tmp_path / "last.log"
    last_log.write_bytes(b"last log\r\n\xff")
    duplicate["artifacts"]["log"] = str(last_log)
    rows.reverse()
    rows.extend([None, duplicate, {}])
    monkeypatch.setattr(runner, "invoke_klt", lambda *args: (report, "", 0))
    parsed = track_calls(monkeypatch, rs, "corner_key")

    assert runner.run(EXP.name, "batch", True, {}, variant="resistor-sets") == 1
    record, = (sandbox / EXP.name / "records").glob("*.md")
    stage = runner.WORK_DIR / ".stage" / EXP.name / record.stem
    evidence = json.loads((stage / "evidence.json").read_bytes())
    assert evidence["results"] == expected
    cid, missing_log_id = (r["corner_id"] for r in expected[:2])
    original_value = expected[0]["measurements"][name]
    assert evidence["problems"] == [
        "malformed corner entry in report", f"duplicate corner in report: {cid}",
        "malformed corner entry in report",
        f"{cid}: {name}={original_value:g} envelope limit verdict 'fail' disagrees "
        "with the harness cross-check (inside tb.json bounds)",
        f"{missing_log_id}: raw ngspice log not retrievable (None)",
    ]
    assert "| 224/1 | 225/0 | 1 |" in record.read_text()
    assert (stage / f"{cid}.log").read_bytes() == last_log.read_bytes()
    assert not (stage / f"{missing_log_id}.log").exists()
    assert parsed == [(row,) for row in rows if isinstance(row, dict)]


def test_unrecorded_run_still_retrieves_every_log(sandbox, monkeypatch, tmp_path, capsys):
    report = fake_report(RES)
    log = tmp_path / "corner.log"
    log.write_bytes(b"ngspice log\n")
    for row in report["corners"]:
        row["artifacts"] = {"log": str(log)}
    report["corners"][0]["artifacts"] = {}
    monkeypatch.setattr(runner, "invoke_klt", lambda *args: (report, "", 0))
    reads = track_calls(monkeypatch, runner.Path, "read_bytes")

    assert runner.run(EXP.name, "batch", False, {}, variant="resistor-sets") == 1
    assert reads.count((log,)) == 224
    assert "raw ngspice log not retrievable (None)" in capsys.readouterr().out

    real_read = runner.Path.read_bytes

    def broken(path):
        if path == log:
            raise OSError("log read failed")
        return real_read(path)

    monkeypatch.setattr(runner.Path, "read_bytes", broken)
    with pytest.raises(OSError, match="log read failed"):
        runner.run(EXP.name, "batch", False, {}, variant="resistor-sets")


def _reseal(sim, rid, edit):
    """Apply `edit(cdir)` then re-seal every hash so only the semantic check can catch it."""
    cdir = sim / EXP.name / "corners" / rid
    edit(cdir)
    m = json.loads((cdir / "evidence.json").read_text())
    for name in m["files"]:
        m["files"][name] = lint.sha256_file(cdir / name)
    (cdir / "evidence.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    recp = sim / EXP.name / "records" / f"{rid}.md"
    recp.write_text(re.sub(r"evidence\.json sha256 `[0-9a-f]{64}`",
                           f"evidence.json sha256 `{lint.sha256_file(cdir / 'evidence.json')}`", recp.read_text()))


def _materialize(sim, rid):
    """Turn the stored-evidence record into the historical committed form (corners/<rid>/ + evidence.json
    sha in Links) so the semantic re-derivation can be tampered with and re-sealed."""
    cdir = sim / EXP.name / "corners" / rid
    shutil.copytree(sim.parent / "work/.stage" / EXP.name / rid, cdir)
    recp = sim / EXP.name / "records" / f"{rid}.md"
    text = re.sub(r"manifests/artifacts/\S+ \(manifest sha256 `[0-9a-f]{64}`\)",
                  f"sim/{EXP.name}/corners/{rid}/ (evidence.json sha256 `{lint.sha256_file(cdir / 'evidence.json')}`)",
                  recp.read_text())
    recp.write_text(text.split("## Stored evidence")[0] + "\n")


def test_lint_rejects_resealed_tampering_of_a_resistor_set_record(sandbox):
    assert runner.run("dplus-pullup-tolerance", "batch", True, {}, variant="resistor-sets") == 0
    rid = next(iter((sandbox / EXP.name / "records").glob("*.md"))).stem
    _materialize(sandbox, rid)
    assert lint.lint_all(sandbox) == []
    pristine = shutil.copytree(sandbox, sandbox.parent / "pristine")

    def narrow_matrix(cdir):  # self-declare a matrix without the hh sets
        d = json.loads((cdir / "corners.json").read_text())
        d["process"] = [p for p in d["process"] if not p.endswith("hh") and p != "hh"]
        d["expected_points"] = len(d["process"]) * 9
        (cdir / "corners.json").write_text(json.dumps(d, indent=2) + "\n")

    def drop_mapping(cdir):
        m = json.loads((cdir / "evidence.json").read_text())
        m["sections"].pop("hh")
        (cdir / "evidence.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")

    def wrong_mapping(cdir):
        m = json.loads((cdir / "evidence.json").read_text())
        m["sections"]["hh"]["resistor_set"] = "typical"
        (cdir / "evidence.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")

    def legacy_tb(cdir):  # claim the base experiment while using the 225 matrix
        m = json.loads((cdir / "evidence.json").read_text())
        m["variant"] = None
        (cdir / "evidence.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")

    def drop_corner(cdir):
        r = json.loads((cdir / "report.json").read_text())
        r["corners"] = [c for c in r["corners"] if not (c["process"] == "lh" and c["temperature_c"] == -40.0)]
        (cdir / "report.json").write_text(json.dumps(r, indent=2) + "\n")

    for edit, needle in ((narrow_matrix, "approved"), (drop_mapping, "section mapping"),
                         (wrong_mapping, "section mapping"), (legacy_tb, "matrix id"),
                         (drop_corner, "missing from report")):
        sim = sandbox.parent / f"t_{edit.__name__}"
        shutil.copytree(pristine, sim)
        _reseal(sim, rid, edit)
        probs = lint.lint_all(sim)
        assert any(needle in p for p in probs), (edit.__name__, probs[:3])


def test_variant_run_still_fails_closed_on_backend_error(sandbox, monkeypatch):
    def boom(*a, **k):
        raise runner.RunError("batch submit failed: no credentials")

    monkeypatch.setattr(runner, "invoke_klt", boom)
    assert runner.run("dplus-pullup-tolerance", "batch", True, {}, variant="resistor-sets") == 2
    assert lint.lint_all(sandbox) == []


def test_full_225_grid_cannot_run_locally_or_be_a_recorded_subset(sandbox):
    with pytest.raises(runner.RunError):
        runner.run("dplus-pullup-tolerance", "local", False, {}, variant="resistor-sets")
    with pytest.raises(runner.RunError):
        runner.run("dplus-pullup-tolerance", "batch", True, {"process": ["hh"]}, variant="resistor-sets")
    with pytest.raises(runner.RunError):
        runner.run("dplus-pullup-tolerance", "batch", True, {}, variant="nope")


def test_variant_run_opens_only_the_225_point_matrix_and_reaches_preflight(sandbox, monkeypatch):
    """`--variant resistor-sets` through the CLI while sim/corners.json is broken: the 225-point
    matrix is opened once, the testbench resolved once and the PDK check reached with that
    matrix. The CLI used to load the 45-point matrix first and discard it, which stopped this
    valid run (#1041). The record freezes the bytes of the one read and passes the lint."""
    (sandbox / "corners.json").write_text('{"schema": "not-a-corners-file"}\n')
    opened = track_opens(monkeypatch, {sandbox / "corners.json", sandbox / "corners-resistor-sets.json"})
    resolved = track_calls(monkeypatch, rs, "resolve_tb")
    checked = track_calls(monkeypatch, runner, "check_env")
    assert run_corners.main(["dplus-pullup-tolerance", "--variant", "resistor-sets"]) == 0
    assert opened == [sandbox / "corners-resistor-sets.json"]
    assert [c[1] for c in resolved] == ["resistor-sets"]
    assert len(checked) == 1 and checked[0][0].matrix_id == mx.RESISTOR_SETS_ID
    rid = next((sandbox / EXP.name / "records").glob("*.md")).stem
    cdir = sandbox.parent / "work/.stage" / EXP.name / rid
    frozen = (SIM / "corners-resistor-sets.json").read_bytes()
    assert (cdir / "corners.json").read_bytes() == frozen
    man = json.loads((cdir / "evidence.json").read_text())
    assert man["status"] == "PASS" and man["matrix_id"] == mx.RESISTOR_SETS_ID and len(man["results"]) == 225
    problems = lint.lint_all(sandbox)
    assert len(problems) == 1 and problems[0].startswith("corners.json: "), problems


def test_base_run_still_rejects_its_own_malformed_matrix(sandbox, monkeypatch, capsys):
    """The base experiment names the 45-point matrix, so the same broken sim/corners.json stops
    it before the store preflight, the PDK check or any simulation, and records nothing."""
    (sandbox / "corners.json").write_text('{"schema": "not-a-corners-file"}\n')
    monkeypatch.setattr(es, "preflight", lambda: pytest.fail("the store preflight ran"))
    monkeypatch.setattr(runner, "check_env", lambda m: pytest.fail("the PDK check ran"))
    monkeypatch.setattr(runner, "invoke_klt", lambda *a, **k: pytest.fail("klt sim was invoked"))
    assert run_corners.main(["dplus-pullup-tolerance"]) == 3
    assert "corners.json schema must be" in capsys.readouterr().err
    assert not (sandbox / EXP.name / "records").exists()


def test_committed_225_point_record_rederives_independently():
    """The committed batch record, recomputed here from the raw V(DP) with its own formula."""
    pass_recs = []
    for p in sorted((EXP / "corners").iterdir()):
        m = json.loads((p / "evidence.json").read_text())
        if m.get("variant") == "resistor-sets" and m["status"] == "PASS":
            pass_recs.append((p, m))
    if not pass_recs:
        pytest.skip("no PASS resistor-sets record committed yet")
    cdir, m = pass_recs[-1]
    rep = json.loads((cdir / "report.json").read_text())
    assert len(rep["corners"]) == 225 and m["job_id"] and len(m["sections"]) == 25
    assert m["pdk"]["lib_sha256"] == RES.pdk["lib_sha256"]
    seen = set()
    for c in rep["corners"]:
        vpu = c["supply_v"]["vsup"]
        v = {x["name"]: x["value"] for x in c["measurements"]}
        r = [(vpu - v[f"vdp_c{k:02d}_v"]) / (v[f"vdp_c{k:02d}_v"] / RL) for k in range(16)]
        assert any(1425 <= x <= 1575 for x in r), (c["process"], c["temperature_c"], vpu)
        seen.add(mx.key(c["process"], c["temperature_c"], vpu))
    assert seen == {mx.key(*p) for p in RES.points()}
