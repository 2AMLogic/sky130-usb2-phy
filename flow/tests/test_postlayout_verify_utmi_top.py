"""Mocked tests for `flow/postlayout_verify_utmi_top.py`. No klt, PDK or network."""

from __future__ import annotations

import copy
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
import run_flow  # noqa: E402
import postlayout_verify_utmi_top as pv  # noqa: E402
from record_projections import (  # noqa: E402
    ClockCoverageError,
    clock_domain_coverage,
    parse_netlist_instances,
    sdf_instances,
)

EXPECTED_CLOCKS = [
    {"port": "clk_144", "period_ns": 6.944},
    {"port": "clk_utmi", "period_ns": 33.333},
]

REAL_ENVELOPES = FLOW_DIR / "utmi-top" / "artifacts"
COMMITTED = sorted(REAL_ENVELOPES.glob("*/functional-verification-full-suite-report.json"))
STANDING = run_flow.read_record_meta(
    FLOW_DIR / "utmi-top" / "records" / f"{COMMITTED[-1].parent.name}.md"
)["stages"]


def committed_full_suite() -> dict:
    assert COMMITTED, "no committed post-layout record to read the full-suite envelope from"
    return json.loads(COMMITTED[-1].read_text())


def synthetic_pdk(tmp_path: Path) -> Path:
    verilog = tmp_path / "pdk" / "sky130A" / "libs.ref" / pv.CELL_LIBRARY / "verilog"
    verilog.mkdir(parents=True)
    (verilog / "primitives.v").write_text("`timescale 1ns/1ps\n")
    (verilog / f"{pv.CELL_LIBRARY}.v").write_text("`timescale 1ns/1ps\n")
    return tmp_path / "pdk"


def test_extract_request_substitutes_only_the_staged_layout():
    template = json.loads(pv.EXTRACT_REQUEST.read_text())
    request = pv.resolve_extract_parasitics(pv.EXTRACT_REQUEST, "/w/g.gds", "/w/d.def")
    assert request == {
        **template, "file": "/w/g.gds", "def_net_connections": "/w/d.def", "def_pins": "/w/d.def"}
    assert list(request) == list(template)


def test_committed_extract_template_states_the_whole_run():
    """The template a record pins names every setting of the run, the slim report included."""
    assert json.loads(pv.EXTRACT_REQUEST.read_text()) == {
        "schema": "klt.extract.request/1",
        "file": "layout/usb_utmi_top.gds",
        "deck": "sky130",
        "top": "usb_utmi_top",
        "abstract_cells": "sky130_fd_sc_hd__*",
        "def_net_names": True,
        "def_net_connections": "layout/usb_utmi_top.def",
        "def_pins": "layout/usb_utmi_top.def",
        "parasitics": True,
        "spef": ".klt/extract/usb_utmi_top.spef",
        "report_parasitics": "slim",
        "no_netlist": True,
        "omit_dead_metal": True,
    }


def test_sta_sdf_request_substitutes_only_the_chained_values():
    request = pv.resolve_sta_sdf(pv.STA_REQUEST, "ss_n40C_1v60", "/w/d.def", "/w/s.spef")
    assert request["pdk"]["corner"] == "ss_n40C_1v60"
    assert request["def"] == "/w/d.def" and request["spef"] == "/w/s.spef"
    assert request["sdf"] is True
    assert request["constraints"]["clocks"] == EXPECTED_CLOCKS
    assert request["constraints"]["clock_groups"] == [["clk_144"], ["clk_utmi"]]
    assert request["geometry_source"] == "routed"
    template = json.loads(pv.STA_REQUEST.read_text())
    assert template["pdk"]["corner"] == pv.CORNER
    assert set(template) <= {
        "schema", "constraints", "def", "geometry_source", "hdl_toplevel", "macros", "pdk",
        "sdc_check", "sdf", "sdf_time_unit", "spef", "verilog",
    }


def test_fv_request_substitutes_sources_sdf_and_testcase(tmp_path):
    cells = [tmp_path / "b.v", tmp_path / "a.v"]
    request = pv.resolve_fv_request(
        pv.FV_TEMPLATE, cell_sources=cells, netlist=Path("/w/n.v"), sdf=Path("/w/n.sdf"),
        testcase=["test_a"],
    )
    assert request["sources"] == [*map(str, cells), "/w/n.v"]
    assert request["testbench"] == {"module": pv.TESTBENCH.stem, "testcase": ["test_a"]}
    assert request["options"]["sdf"] == {"file": "/w/n.sdf", "corner": "typ"}
    assert "FUNCTIONAL" not in (request["options"].get("defines") or {})
    assert request["engine"] == "icarus"
    full = pv.resolve_fv_request(
        pv.FV_TEMPLATE, cell_sources=cells, netlist=Path("/w/n.v"), sdf=Path("/w/n.sdf"), testcase=None
    )
    assert full["testbench"]["testcase"] is None


def test_fv_template_cannot_combine_functional_with_sdf(tmp_path, monkeypatch):
    template = tmp_path / "t.json"
    doc = json.loads(pv.FV_TEMPLATE.read_text())
    doc["options"]["defines"] = {"FUNCTIONAL": "1"}
    template.write_text(json.dumps(doc))
    with pytest.raises(pv.StageError, match="FUNCTIONAL"):
        pv.resolve_fv_request(
            template, cell_sources=[tmp_path / "cells.v"], netlist=Path("/w/n.v"), sdf=Path("/w/n.sdf"), testcase=None
        )


def test_classification_selects_everything_but_the_measured_whitebox_failures():
    full = committed_full_suite()
    result = pv.classify_full_suite(full)
    assert result["test_count"] == len(full["tests"])
    assert sorted(e["name"] for e in result["excluded"]) == sorted(pv.WHITEBOX_TESTS)
    assert all(e["error_type"] == "AttributeError" for e in result["excluded"])
    assert len(result["selected"]) == result["test_count"] - len(pv.WHITEBOX_TESTS)
    assert not set(result["selected"]) & set(pv.WHITEBOX_TESTS)
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    assert sorted(t["name"] for t in cited["tests"]) == sorted(result["selected"])


def _full_suite_with(edit) -> dict:
    full = copy.deepcopy(committed_full_suite())
    edit(full)
    return full


def test_a_declared_whitebox_test_that_passes_is_drift():
    def passing(full):
        for t in full["tests"]:
            if t["name"] in pv.WHITEBOX_TESTS:
                t["status"], t["error_type"], t["error_message"] = "passed", None, None
    with pytest.raises(pv.SuiteDrift, match="declared white-box but passed"):
        pv.classify_full_suite(_full_suite_with(passing))


def test_a_declared_whitebox_test_failing_for_another_reason_is_not_excluded():
    def other_failure(full):
        for t in full["tests"]:
            if t["name"] in pv.WHITEBOX_TESTS:
                t["error_type"], t["error_message"] = "AssertionError", "depth 3, expected 2"
    with pytest.raises(pv.SuiteDrift, match="not AttributeError"):
        pv.classify_full_suite(_full_suite_with(other_failure))


def test_missing_retired_transceiver_select_is_not_a_whitebox_exclusion():
    full = committed_full_suite()
    depth_test = next(t for t in full["tests"] if t["name"] == "test_control_input_synchronizer_depth_is_two")
    depth_test["error_message"] = "klt_sdf_dut_wrapper contains no child object named xcvr_select_144"

    with pytest.raises(pv.SuiteDrift, match="xcvr_select_144"):
        pv.classify_full_suite(full)


def test_a_port_observable_test_failing_on_the_asbuilt_netlist_is_drift():
    def failing(full):
        full["tests"][0]["status"] = "failed"
        full["tests"][0]["error_type"] = "AssertionError"
    with pytest.raises(pv.SuiteDrift, match="failed on the as-built netlist"):
        pv.classify_full_suite(_full_suite_with(failing))


def test_a_declared_whitebox_test_missing_from_the_suite_is_drift():
    def dropped(full):
        full["tests"] = [t for t in full["tests"] if t["name"] not in pv.WHITEBOX_TESTS]
    with pytest.raises(pv.SuiteDrift, match="not in the suite"):
        pv.classify_full_suite(_full_suite_with(dropped))


def test_a_new_port_observable_test_is_cited_by_default():
    def added(full):
        full["tests"].append({"name": "test_added_later", "status": "passed", "sim_time_ns": 1.0})
    result = pv.classify_full_suite(_full_suite_with(added))
    assert "test_added_later" in result["selected"]


NETLIST = (FLOW_DIR.parent / "layout" / "usb_utmi_top.asbuilt.v").read_text()


def test_clock_domain_coverage_counts_both_domains_from_the_committed_netlist():
    sdf = "\n".join(
        f'(CELL (CELLTYPE "x") (INSTANCE {name})))' for name, _c, _p in parse_netlist_instances(NETLIST)
    )
    coverage = clock_domain_coverage(NETLIST, sdf)
    stated = STANDING["functional_verification"]["clock_domain_coverage"]
    assert coverage["registers"] == stated["registers"]
    assert coverage["clock_domains"] == stated["clock_domains"]
    assert coverage["annotated_instances"] == coverage["instances"]
    assert coverage["unannotated_instances"] == []
    assert coverage["sdf_cells"] == coverage["instances"]


def test_clock_domain_coverage_lists_what_the_sdf_does_not_name():
    instances = parse_netlist_instances(NETLIST)
    flops = [name for name, _c, pins in instances if "CLK" in pins]
    conb = [name for name, cell, _p in instances if cell.endswith("conb_1")]
    named = [name for name, _c, _p in instances if name not in set(flops[:1] + conb)]
    sdf = "\n".join(f'(INSTANCE \\{n}))' for n in named)
    coverage = clock_domain_coverage(NETLIST, sdf)
    assert coverage["unannotated_instances"] == [
        {"instance": n, "cell": "sky130_fd_sc_hd__conb_1"} for n in sorted(conb)
    ] or {u["instance"] for u in coverage["unannotated_instances"]} == set(conb) | {flops[0]}
    assert coverage["annotated_instances"] == coverage["instances"] - len(conb) - 1
    missing_by_domain = {
        port: d["registers"] - d["annotated_registers"] for port, d in coverage["clock_domains"].items()
    }
    assert sum(missing_by_domain.values()) == 1


def test_clock_domain_coverage_refuses_to_guess_an_undriven_clock():
    # Both domains reach their registers through a clock tree, so no CLK pin names a clock
    # port; any one register on a net nothing drives is the case to refuse.
    broken, edits = re.subn(r"\.CLK\([^)]+\)", ".CLK(nowhere_net)", NETLIST, count=1)
    assert edits == 1
    with pytest.raises(ClockCoverageError, match="clock net"):
        clock_domain_coverage(broken, "")


def test_sdf_instance_names_are_read_in_netlist_spelling():
    text = r'(INSTANCE u_rx_path\/u_rx_cdc\/_163_) (INSTANCE _13_) (INSTANCE top)'
    assert sdf_instances(text) == {"u_rx_path/u_rx_cdc/_163_", "_13_", "top"}


def test_extract_warnings_are_classified_by_mechanism():
    envelope = json.loads((COMMITTED[-1].parent / "extract-parasitics-report.json").read_text())
    counts = pv.classify_extract_warnings(envelope["warnings"])
    assert sum(counts.values()) == len(envelope["warnings"])
    assert "other" not in counts
    assert {"count": len(envelope["warnings"]), "categories": counts} == (
        STANDING["parasitics_extract"]["warnings"]
    )
    assert set(counts) == {
        "abstract_cell_pins_tied_on_one_net", "abstract_cell_without_substrate_tie_label",
        "dead_metal", "def_pins_kept_internal", "hierarchical_net_names_renamed",
        "layers_outside_deck", "spef_omitted_nets_unknown_to_def",
    }
    assert pv.classify_extract_warnings(["something new", "something new"]) == {"other": 2}
    assert pv.classify_extract_warnings([]) == {}


def _fv(status="pass", annotated=True, names=("test_a", "test_b")):
    return {
        "status": status,
        "test_count": len(names), "passed_count": len(names) if status == "pass" else 0,
        "failed_count": 0 if status == "pass" else len(names), "skipped_count": 0,
        "tests": [{"name": n, "status": "passed" if status == "pass" else "failed"} for n in names],
        "environment": {"sdf": {"annotated": annotated}},
    }


def test_gates_pass_on_a_annotated_passing_cited_run():
    results = {
        "parasitics_extract": {"status": "extracted"},
        "sta_sdf": {"status": "ok", "spef_annotation": {"annotation_complete": True},
                    "clock_targets": {"clocks": EXPECTED_CLOCKS}},
        "functional_verification_full_suite": _fv(),
        "functional_verification": _fv(),
    }
    assert pv.gate_findings(results, {"selected": ["test_a", "test_b"]}) == []


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (lambda r: r["functional_verification"].__setitem__("status", "fail"), "did not pass"),
        (lambda r: r["functional_verification"]["environment"]["sdf"].__setitem__("annotated", False), "not SDF-annotated"),
        (lambda r: r["functional_verification_full_suite"]["environment"]["sdf"].__setitem__("annotated", False), "full-suite"),
        (lambda r: r["sta_sdf"]["spef_annotation"].__setitem__("annotation_complete", False), "annotate every design net"),
        (lambda r: r["sta_sdf"]["clock_targets"].__setitem__("clocks", EXPECTED_CLOCKS[:1]), "both clock domains"),
        (lambda r: r["parasitics_extract"].__setitem__("status", "error"), "not 'extracted'"),
    ],
)
def test_each_gate_fires_on_its_own_condition(mutate, expected):
    results = {
        "parasitics_extract": {"status": "extracted"},
        "sta_sdf": {"status": "ok", "spef_annotation": {"annotation_complete": True},
                    "clock_targets": {"clocks": list(EXPECTED_CLOCKS)}},
        "functional_verification_full_suite": _fv(),
        "functional_verification": _fv(),
    }
    mutate(results)
    assert any(expected in f for f in pv.gate_findings(results, {"selected": ["test_a", "test_b"]}))


def test_cited_run_must_be_exactly_the_selected_suite():
    results = {"functional_verification": _fv()}
    assert any("selected suite" in f for f in pv.gate_findings(results, {"selected": ["test_a"]}))


def fake_runner(full_suite: dict, cited: dict, work_sdf: Path, calls: list):
    def run(args, cwd, env, klt_cmd=None):
        calls.append(list(args))
        stage = args[0]
        if stage == "extract":
            (cwd / ".klt" / "extract").mkdir(parents=True, exist_ok=True)
            (cwd / ".klt" / "extract" / "usb_utmi_top.spef").write_text("*SPEF\n")
            return {"status": "extracted", "provenance": {"klt_version": "0.10.0"}}
        if stage == "sta":
            work_sdf.parent.mkdir(parents=True, exist_ok=True)
            work_sdf.write_text("(DELAYFILE (DATE \"x\"))\n")
            return {"status": "ok", "sdf": {"path": str(work_sdf), "scope": "absent"},
                    "spef_content_hash": run_flow.sha256_file(cwd / ".klt" / "extract" / "usb_utmi_top.spef"),
                    "spef_annotation": {"annotation_complete": True},
                    "clock_targets": {"clocks": [dict(d) for d in EXPECTED_CLOCKS]},
                    "provenance": {"klt_version": "0.10.0"}}
        request = json.loads(args[1])
        report = copy.deepcopy(full_suite if request["testbench"]["testcase"] is None else cited)
        report["environment"]["sdf"]["file"] = {"path": None, "scope": "external"}
        return report

    return run


@pytest.fixture
def pdk_env(tmp_path, monkeypatch):
    root = synthetic_pdk(tmp_path)
    monkeypatch.setattr(run_flow, "resolve_pdk_root", lambda env: str(root))
    monkeypatch.setattr(run_flow, "git_revision", lambda: "0123456789abcdef")
    return {"PDK": "sky130A", "PDK_ROOT": str(root)}


def test_run_stages_runs_extract_sta_then_both_suites(tmp_path, pdk_env, monkeypatch):
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    calls: list = []
    work_sdf = tmp_path / "work" / ".klt" / "sta" / "usb_utmi_top.tt_025C_1v80.sdf"
    work = tmp_path / "work"
    template = tmp_path / pv.FV_TEMPLATE.name
    shutil.copyfile(pv.FV_TEMPLATE, template)
    monkeypatch.setattr(pv, "FV_TEMPLATE", template)
    run = fake_runner(full, cited, work_sdf, calls)

    def runner(args, cwd, env, klt_cmd):
        report = run(args, cwd, env, klt_cmd)
        if args[0] == "functional-verification" and json.loads(args[1])["testbench"]["testcase"] is None:
            edited = json.loads(template.read_text())
            edited["options"]["random_seed"] += 1
            template.write_text(json.dumps(edited))
        return report

    summary, envelopes = pv.run_stages(
        pdk_env, work, pv.layout_hashes(), runner=runner, klt_cmd=["klt"]
    )
    assert summary["stage_error"] is None
    assert summary["stage_status"] == {s: "ran" for s in pv.STAGE_ORDER}
    assert summary["gate_findings"] == []
    assert [c[0] for c in calls] == ["extract", "sta", "functional-verification", "functional-verification"]
    assert calls[0] == ["extract", "invocation-extract-parasitics.json"]
    extract_request = json.loads((work / "invocation-extract-parasitics.json").read_text())
    assert extract_request == summary["requests"]["parasitics_extract"] == pv.resolve_extract_parasitics(
        pv.EXTRACT_REQUEST, str(work / "usb_utmi_top.gds"), str(work / "usb_utmi_top.def"))
    # klt resolves the relative `spef` beside the saved request, where the driver looks for it.
    assert summary["paths"]["spef"] == str((work / extract_request["spef"]).resolve())
    full_request = json.loads(calls[2][1])
    cited_request = json.loads(calls[3][1])
    assert summary["requests"]["functional_verification_full_suite"] == full_request
    assert summary["requests"]["functional_verification"] == cited_request
    assert full_request["testbench"]["testcase"] is None
    expected = copy.deepcopy(full_request)
    expected["testbench"]["testcase"] = summary["classification"]["selected"]
    assert cited_request == expected
    assert cited_request["options"]["sdf"]["file"] == str(work_sdf)
    expected_sources = [
        *map(str, pv.cell_library_sources(pdk_env["PDK_ROOT"], pdk_env["PDK"])),
        str(work / "usb_utmi_top.asbuilt.v"),
    ]
    assert full_request["sources"] == cited_request["sources"] == expected_sources
    assert [Path(p).name for p in expected_sources[:2]] == ["primitives.v", f"{pv.CELL_LIBRARY}.v"]
    stated = STANDING["functional_verification"]["clock_domain_coverage"]
    assert summary["clock_domain_coverage"]["registers"] == stated["registers"]
    assert summary["paths"]["sdf"] == str(work_sdf)
    assert json.loads((work / "summary.json").read_text())["classification"]["selected"] == (
        summary["classification"]["selected"]
    )
    assert [json.loads((work / pv.REPORT_NAMES[s]).read_text()) for s in pv.STAGE_ORDER] == [
        envelopes[s] for s in pv.STAGE_ORDER
    ]


def test_run_stages_stops_when_the_full_suite_drifts(tmp_path, pdk_env):
    def drift(full):
        full["tests"][0]["status"] = "failed"
        full["tests"][0]["error_type"] = "AssertionError"
    full = _full_suite_with(drift)
    calls: list = []
    summary, _envelopes = pv.run_stages(
        pdk_env, tmp_path / "work", pv.layout_hashes(), runner=fake_runner(full, _fv(), tmp_path / "s.sdf", calls), klt_cmd=["klt"]
    )
    assert summary["stage_status"]["functional_verification"] == "not_run"
    assert "functional_verification" not in summary["requests"]
    assert summary["stage_status"]["functional_verification_full_suite"] == "ran"
    assert "exclusion list" in summary["stage_error"]
    assert [c[0] for c in calls] == ["extract", "sta", "functional-verification"]


def test_run_stages_records_a_failing_cited_run_as_evidence(tmp_path, pdk_env):
    full = committed_full_suite()
    cited = _fv(status="fail", names=[t["name"] for t in full["tests"] if t["name"] not in pv.WHITEBOX_TESTS])
    calls: list = []
    summary, _envelopes = pv.run_stages(
        pdk_env, tmp_path / "work", pv.layout_hashes(), runner=fake_runner(full, cited, tmp_path / "s.sdf", calls), klt_cmd=["klt"]
    )
    assert summary["stage_error"] is None
    assert any("did not pass" in f for f in summary["gate_findings"])


def test_run_stages_refuses_a_missing_sdf(tmp_path, pdk_env):
    def runner(args, cwd, env, klt_cmd=None):
        if args[0] == "sta":
            return {"status": "ok", "sdf": {"path": str(cwd / "nowhere.sdf"), "scope": "repo"}}
        return fake_runner(_fv(), _fv(), tmp_path / "s.sdf", [])(args, cwd, env, klt_cmd)
    summary, _envelopes = pv.run_stages(pdk_env, tmp_path / "work", pv.layout_hashes(), runner=runner, klt_cmd=["klt"])
    assert summary["failed_stage"] == "sta_sdf"
    assert "no such file" in summary["stage_error"]


def test_run_stages_reports_an_unattributable_clock(mint_tree, pdk_env):
    netlist = mint_tree / "layout" / "usb_utmi_top.asbuilt.v"
    netlist.write_text("sky130_fd_sc_hd__dfxtp_1 ff (.CLK(undriven));\n")
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    runner = fake_runner(committed_full_suite(), cited, mint_tree / "s.sdf", [])
    work = mint_tree / "work"

    pv.run_stages(pdk_env, work, pv.layout_hashes(), runner=runner)

    summary = json.loads((work / "summary.json").read_text())
    error = (
        "clock net 'undriven' of flop 'ff' has 0 clock-tree driver(s); "
        "cannot attribute the register to a clock domain"
    )
    assert summary["failed_stage"] == "functional_verification"
    assert summary["stage_error"] == error
    assert summary["gate_findings"] == [f"stage failure at functional_verification: {error}"]
    assert summary["clock_domain_coverage"] is None


def test_layout_binding_names_the_latest_layout_of_record_physical_record(monkeypatch):
    """Decision record 0017: the layout is the ss_n40C_1v60 build; the delays stay tt_025C_1v80."""
    assert pv.LAYOUT_OF_RECORD_CORNER == "ss_n40C_1v60" and pv.CORNER == "tt_025C_1v80"
    records = FLOW_DIR / "utmi-top" / "records"
    latest = pv.latest_record_of_kind(records, pv.LAYOUT_OF_RECORD_CORNER, "physical")
    assert latest == max(
        path.stem for path in records.glob(f"*-{pv.LAYOUT_OF_RECORD_CORNER}.md")
        if run_flow.read_record_meta(path).get("record_kind") == "physical"
    )
    reads: list[str] = []
    real = run_flow.read_record_meta
    with monkeypatch.context() as patched:
        patched.setattr(run_flow, "read_record_meta", lambda p: reads.append(p.stem) or real(p))
        assert pv.physical_record_for_layout(records, pv.layout_hashes()) == latest
    assert reads[-1] == latest and reads.count(latest) == 1
    assert pv.latest_record_of_kind(records, "ss_n40C_1v60", pv.RECORD_KIND_POSTLAYOUT) is None
    postlayout = pv.latest_record_of_kind(records, pv.CORNER, pv.RECORD_KIND_POSTLAYOUT)
    assert postlayout and run_flow.read_record_meta(records / f"{postlayout}.md")["record_kind"] == (
        pv.RECORD_KIND_POSTLAYOUT
    )
    drifted = dict(pv.layout_hashes())
    drifted["layout/usb_utmi_top.gds"] = "sha256:" + "0" * 64
    with pytest.raises(pv.StageError, match="re-run flow/run_physical_utmi_top.py"):
        pv.physical_record_for_layout(records, drifted)


def test_inputs_cover_the_suite_the_run_consumes():
    inputs = {run_flow.rel_to_repo(p) for p in pv.input_paths()}
    assert {
        "layout/usb_utmi_top.gds", "layout/usb_utmi_top.def", "layout/usb_utmi_top.asbuilt.v",
        "flow/request-extract-parasitics-usb_utmi_top.json", "flow/request-sta-sdf-usb_utmi_top.json",
        "flow/utmi-top/postlayout-fv-request.template.json", "verification/test_usb_utmi_top.py",
        "verification/monitors.py", "flow/corners.json",
        "verification/usbfs/__init__.py", "verification/usbfs/packets.py",
    } <= inputs
    assert "verification/request-usb-utmi_top.json" not in inputs
    # #867: the minting script is not an input. A record names the revision
    # that minted it in `git_revision`, and the lint re-derives every verdict
    # from the committed envelopes.
    assert "flow/postlayout_verify_utmi_top.py" not in inputs
    assert not hasattr(pv, "DRIVER_PATH")


def _synthetic_sdf() -> str:
    return "(DELAYFILE\n" + "".join(
        f' (CELL (CELLTYPE "{cell}") (INSTANCE {name}))\n)'
        for name, cell, _pins in parse_netlist_instances(NETLIST)
    ) + "\n"


def minting_runner(calls: list, full: dict, cited: dict):
    """A runner whose envelopes carry the hashes a minted record is linted against."""

    def run(args, cwd, env, klt_cmd=None):
        calls.append(list(args))
        stage = args[0]
        if stage == "extract":
            (cwd / ".klt" / "extract").mkdir(parents=True, exist_ok=True)
            spef = cwd / ".klt" / "extract" / "usb_utmi_top.spef"
            spef.write_text("*SPEF\n")
            return {"status": "extracted", "net_count": 1, "pin_count": 1,
                    "parasitics": {"r_count": 1, "c_count": 1, "cc_count": 0},
                    "provenance": {"klt_version": "0.10.0", "klayout_version": "0.30.14",
                                   "input": {"content_hash": pv.run_flow.sha256_file(cwd / "usb_utmi_top.gds")},
                                   "deck": {"name": "sky130", "content_hash": "sha256:d"}}}
        if stage == "sta":
            sdf = cwd / ".klt" / "sta" / "usb_utmi_top.tt_025C_1v80.sdf"
            sdf.parent.mkdir(parents=True, exist_ok=True)
            sdf.write_text(_synthetic_sdf())
            return {"status": "ok", "engine": "openroad", "engine_version": "x",
                    "sdf": {"path": str(sdf), "scope": "absent", "content_hash": pv.run_flow.sha256_file(sdf)},
                    "spef_content_hash": pv.run_flow.sha256_file(cwd / ".klt" / "extract" / "usb_utmi_top.spef"),
                    "spef_annotation": {"annotation_complete": True},
                    "clock_targets": {"clocks": [dict(d) for d in EXPECTED_CLOCKS]},
                    "constraint_completeness": {"status": "incomplete"},
                    "provenance": {"klt_version": "0.10.0", "pdk": {"name": "sky130A"}, "deck": {"name": "tt"}}}
        request = json.loads(args[1])
        report = copy.deepcopy(full if request["testbench"]["testcase"] is None else cited)
        netlist = Path(request["sources"][2])
        sdf = Path(request["options"]["sdf"]["file"])
        report["environment"]["sources"] = [
            {"path": None, "scope": "external", "sha256": "p"},
            {"path": None, "scope": "external", "sha256": "l"},
            {"path": str(netlist), "scope": "repo", "sha256": pv.run_flow.sha256_file(netlist).removeprefix("sha256:")},
        ]
        report["environment"]["sdf"] = {
            "file": {"path": str(sdf), "scope": "absent", "sha256": pv.run_flow.sha256_file(sdf)},
            "corner": "typ", "entries": "all", "annotated": True, "partial": True,
            "dropped": {"timingcheck": {"count": 1}}, "timescale": "1ns", "time_unit": "1ns",
        }
        report["provenance"] = {"klt_version": "0.10.0", "input": {"role": "source", "content_hash": "sha256:s"},
                                "sdf_sha256": pv.run_flow.sha256_file(sdf).removeprefix("sha256:")}
        return report

    return run


def no_sdf_runner():
    """A minting runner whose STA session reports an SDF it never wrote."""

    def run(args, cwd, env, klt_cmd=None):
        if args[0] == "sta":
            return {"status": "ok", "sdf": {"path": str(cwd / "nowhere.sdf"), "scope": "repo"}}
        return minting_runner([], committed_full_suite(), _fv())(args, cwd, env, klt_cmd)

    return run


def scanned_by_filename(records: Path, scan) -> dict[str, dict]:
    """The filename-keyed metadata `lint_experiment` hands `check_postlayout`.

    Built the way the scan builds it, so a record whose metadata does not
    parse is absent from the lookup and its format error lands in `scan`,
    on the cited record.
    """
    import check_records

    by_filename = {}
    for path in sorted(records.glob("*.md")):
        meta = check_records.extract_record_meta(check_records.FileReads().text(path), path, scan)
        if meta is not None:
            by_filename[path.name] = meta
    return by_filename


@pytest.fixture
def mint_tree(tmp_path, monkeypatch):
    """The driver's write targets moved to a throwaway tree the lint reads as the repo.

    The committed layout inputs and the RTL sources are copied beside the
    records so `check_postlayout`, pointed at the same tree, re-hashes what
    a minted record cites exactly as it would in the real repo.
    """
    import check_records

    records = tmp_path / "flow" / "utmi-top" / "records"
    records.mkdir(parents=True)
    for record in (FLOW_DIR / "utmi-top" / "records").glob("*.md"):
        (records / record.name).write_bytes(record.read_bytes())
    shutil.copytree(FLOW_DIR.parent / "rtl", tmp_path / "rtl")
    layout = tmp_path / "layout"
    layout.mkdir()
    for committed in pv.STAGED_INPUTS.values():
        shutil.copy2(committed, layout / committed.name)
    corners = tmp_path / "flow" / "corners.json"
    shutil.copy2(pv.CORNERS_PATH, corners)
    monkeypatch.setattr(pv, "CORNERS_PATH", corners)
    monkeypatch.setattr(pv, "RECORDS_DIR", records)
    monkeypatch.setattr(pv, "ARTIFACTS_DIR", tmp_path / "flow" / "utmi-top" / "artifacts")
    monkeypatch.setattr(pv, "STAGED_INPUTS", {
        key: layout / committed.name for key, committed in pv.STAGED_INPUTS.items()
    })
    monkeypatch.setattr(pv, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(run_flow, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(check_records, "REPO_ROOT", tmp_path)
    return tmp_path


def test_mint_record_traces_a_renamed_asbuilt_netlist_in_both_runs(mint_tree, pdk_env, monkeypatch):
    original = pv.STAGED_INPUTS["asbuilt"]
    netlist = original.rename(original.with_name("impl.v"))
    monkeypatch.setitem(pv.STAGED_INPUTS, "asbuilt", netlist)
    physical_id = pv.latest_record_of_kind(pv.RECORDS_DIR, pv.LAYOUT_OF_RECORD_CORNER, "physical")
    physical = pv.RECORDS_DIR / f"{physical_id}.md"
    physical.write_text(physical.read_text().replace(pv.layout_key(original), pv.layout_key(netlist)))

    work = mint_tree / "work"
    digests = pv.layout_hashes()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    summary, envelopes = pv.run_stages(
        pdk_env, work, digests, runner=minting_runner([], committed_full_suite(), cited), klt_cmd=["klt"]
    )
    assert summary["stage_error"] is None
    meta = run_flow.read_record_meta(pv.mint_record(summary, envelopes, digests))
    selection = meta["stages"]["functional_verification"]["testcase_selection"]
    assert {row["name"] for row in selection["excluded"]} == set(pv.WHITEBOX_TESTS)
    for stage in ("functional_verification_full_suite", "functional_verification"):
        dut = meta["stages"][stage]["design_under_test"]
        assert dut["path"] == "layout/impl.v"
        assert dut["simulated_path"] == str(work / "impl.v")
        assert dut["sha256"] == digests["layout/impl.v"].removeprefix("sha256:")
        assert "layout/impl.v" in dut["why_not_the_extracted_spice_netlist"]


def test_mint_record_writes_a_record_the_lint_accepts(mint_tree, pdk_env, monkeypatch):
    import check_records

    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    work = mint_tree / "work"
    summary, envelopes = pv.run_stages(
        pdk_env, work, pv.layout_hashes(), runner=minting_runner([], full, cited), klt_cmd=["klt"]
    )
    assert summary["stage_error"] is None, summary["stage_error"]
    staged_digests = pv.layout_hashes()
    hashed: list[Path] = []
    sha256_file = run_flow.sha256_file

    def counting_sha256_file(path):
        hashed.append(Path(path))
        return sha256_file(path)

    original = pv.CORNERS_PATH.read_bytes()
    matrix = json.loads(original)
    reads: list[Path] = []
    path_open = Path.open

    def observe_open(path, mode="r", *args, **kwargs):
        if "r" in mode or "+" in mode:
            reads.append(path)
        if "w" in mode and path.is_relative_to(pv.ARTIFACTS_DIR):
            with path_open(pv.CORNERS_PATH, "w", encoding="utf-8") as handle:
                json.dump({**matrix, "committed": ["edited"], "source": "edited"}, handle)
        return path_open(path, mode, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(run_flow, "sha256_file", counting_sha256_file)
        patch.setattr(Path, "open", observe_open)
        record = pv.mint_record(summary, envelopes, staged_digests)
    assert reads.count(pv.CORNERS_PATH) == 1
    assert [path for path in reads if path.is_relative_to(pv.ARTIFACTS_DIR)] == []
    meta = run_flow.read_record_meta(record)
    assert meta["corner_matrix"] == {
        "committed": matrix["committed"],
        "run": [pv.CORNER],
        "subset_justification": pv.SUBSET_JUSTIFICATION,
        "source": matrix["source"],
    }
    pins = {i["path"]: i["content_hash"] for i in meta["provenance"]["inputs"]}
    assert pins["flow/corners.json"] == pv.sha256_bytes(original)
    assert [i["path"] for i in meta["provenance"]["inputs"]] == [
        pv.layout_key(p) if p in pv.STAGED_INPUTS.values() else run_flow.rel_to_repo(p)
        for p in pv.input_paths()
    ]
    # The edit left the checkout stale against the pin, for the lint to flag.
    assert sha256_file(pv.CORNERS_PATH) != pins["flow/corners.json"]
    pv.CORNERS_PATH.write_bytes(original)
    layout = mint_tree / "layout"
    verified = [
        *pv.STAGED_INPUTS.values(),
        *(Path(path) for path in summary["paths"].values()),
        *(mint_tree / rel for rel in pv.POSTLAYOUT_OUTPUT_PATHS.values()),
    ]
    assert len(verified) == 7 and sorted(hashed.count(p) for p in verified) == [1] * 7
    assert record.parent == mint_tree / "flow" / "utmi-top" / "records"
    assert record.name == f"{summary['record_id']}.md"
    assert (layout / "usb_utmi_top.sdf").is_file()
    assert (layout / "usb_utmi_top.spef").is_file()
    assert meta["record_kind"] == pv.RECORD_KIND_POSTLAYOUT
    assert meta["claims"]["post_layout_functional"] is True
    assert meta["stages"]["functional_verification"]["sdf"]["dropped"] == {"timingcheck": 1}
    assert meta["design"]["sources"] == sorted(f"rtl/{p.name}" for p in (mint_tree / "rtl").glob("usb_*.v"))
    assert meta["design"]["netlist"]["physical_record"] == pv.latest_record_of_kind(
        pv.RECORDS_DIR, pv.LAYOUT_OF_RECORD_CORNER, "physical"
    )
    assert meta["stages"]["functional_verification"]["design_under_test"]["sha256"] == (
        sha256_file(pv.STAGED_INPUTS["asbuilt"]).removeprefix("sha256:")
    )
    documents = {name: envelopes[stage] for stage, name in pv.REPORT_NAMES.items()}
    documents.update({name: summary["requests"][stage] for stage, name in pv.REQUEST_NAMES.items()})
    expected_artifacts = []
    for name, document in sorted(documents.items()):
        path = pv.ARTIFACTS_DIR / record.stem / name
        emitted = path.read_bytes()
        assert emitted == run_flow.json_bytes(document)
        expected_artifacts.append({
            "path": str(path.relative_to(mint_tree)),
            "content_hash": pv.sha256_bytes(emitted),
        })
    for key in ("spef", "sdf"):
        expected_artifacts.append({
            "path": f"layout/usb_utmi_top.{key}",
            "content_hash": sha256_file(Path(summary["paths"][key])),
        })
    assert meta["provenance"]["artifacts"] == expected_artifacts
    findings = check_records.Findings()
    check_records.check_postlayout(
        meta,
        record,
        findings,
        by_filename=scanned_by_filename(pv.RECORDS_DIR, check_records.Findings()),
        reads=check_records.FileReads(),
    )
    assert findings.items == []
    check_records.check_required_fields(meta, record, findings)
    assert findings.items == []
    manifest = (mint_tree / "flow" / "utmi-top" / "records" / "MANIFEST.sha256").read_text()
    assert record.name in manifest


@pytest.mark.parametrize(
    "record_meta",
    ["{not json}", "9" * (sys.int_info.str_digits_check_threshold + 1)],
    ids=["invalid-json", "oversized-integer"],
)
def test_lint_reports_a_cited_physical_record_it_cannot_parse_as_a_failed_citation(
    mint_tree, record_meta, request
):
    """A malformed cited record is the citing record's citation failure, not a crash.

    The citation is resolved from the records the scan parsed, and a record it
    cannot parse is not among them, so the citation fails on the citing
    record; the format error itself stays with the cited record, where the
    main scan reports it.
    """
    import check_records

    records = mint_tree / "flow" / "utmi-top" / "records"
    latest = pv.latest_record_of_kind(records, pv.CORNER, pv.RECORD_KIND_POSTLAYOUT)
    record = records / f"{latest}.md"
    meta = run_flow.read_record_meta(record)
    physical_id = meta["design"]["netlist"]["physical_record"]
    cited = records / f"{physical_id}.md"
    cited.write_text(f"<!-- record-meta\n{record_meta}\n-->\n", encoding="utf-8")

    original_limit = sys.get_int_max_str_digits()
    request.addfinalizer(lambda: sys.set_int_max_str_digits(original_limit))
    sys.set_int_max_str_digits(sys.int_info.str_digits_check_threshold)
    with pytest.raises(ValueError) as rejected:
        json.loads(f"\n{record_meta}\n")

    scan = check_records.Findings()
    by_filename = scanned_by_filename(records, scan)
    assert cited.name not in by_filename
    assert scan.items == [("record-meta", f"{cited.name}: record-meta is not valid JSON: {rejected.value}")]

    findings = check_records.Findings()
    check_records.check_postlayout(meta, record, findings, by_filename=by_filename, reads=check_records.FileReads())
    assert any(
        tag == "postlayout"
        and msg == f"{record.name}: design.netlist.physical_record {physical_id!r} is not a committed "
        "physical record -- the post-layout verification must name the run that produced the layout"
        for tag, msg in findings.items
    ), findings.items
    assert "record-meta" not in {tag for tag, _ in findings.items}


def test_mint_record_refuses_before_writing_when_the_sdf_is_not_the_annotated_one(mint_tree, pdk_env):
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    work = mint_tree / "work"
    runner = minting_runner([], full, cited)

    def tampered(args, cwd, env, klt_cmd=None):
        envelope = runner(args, cwd, env, klt_cmd)
        if args[0] == "sta":
            Path(cwd / ".klt" / "sta" / "usb_utmi_top.tt_025C_1v80.sdf").write_text("(DELAYFILE)\n")
        return envelope

    summary, envelopes = pv.run_stages(pdk_env, work, pv.layout_hashes(), runner=tampered, klt_cmd=["klt"])
    with pytest.raises(pv.StageError, match="did not annotate this file"):
        pv.mint_record(summary, envelopes, pv.layout_hashes())
    assert not (mint_tree / "flow" / "utmi-top" / "artifacts").exists()
    assert not (mint_tree / "layout" / "usb_utmi_top.sdf").exists()


@pytest.mark.parametrize("changed", ["produced file", "committed copy"])
@pytest.mark.parametrize("role", ["spef", "sdf"])
def test_mint_record_refuses_a_committed_copy_that_is_not_the_verified_file(
    mint_tree, pdk_env, monkeypatch, changed, role
):
    """The copy is checked against the digest the envelopes verified, not against the produced file as it is now.

    A produced file rewritten after its envelope hashed it must fail the same
    way a corrupted destination does: neither is the bytes the record would cite.
    """
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    work = mint_tree / "work"
    summary, envelopes = pv.run_stages(
        pdk_env, work, pv.layout_hashes(), runner=minting_runner([], full, cited), klt_cmd=["klt"]
    )
    destination = mint_tree / pv.POSTLAYOUT_OUTPUT_PATHS[role]
    copy2 = shutil.copy2

    def rewrite(path):
        path.write_bytes(path.read_bytes() + b"(CORRUPTED)\n")

    def tampered_copy2(src, dst, *args, **kwargs):
        if dst == destination and changed == "produced file":
            rewrite(Path(src))
        copy2(src, dst, *args, **kwargs)
        if dst == destination and changed == "committed copy":
            rewrite(Path(dst))

    monkeypatch.setattr(shutil, "copy2", tampered_copy2)
    with pytest.raises(pv.StageError, match=rf"committed copy usb_utmi_top\.{role}"):
        pv.mint_record(summary, envelopes, pv.layout_hashes())
    assert not (pv.RECORDS_DIR / f"{summary['record_id']}.md").exists()


@pytest.mark.parametrize("key", ["gds", "def", "asbuilt"])
def test_mint_record_refuses_a_layout_input_removed_after_verification(
    mint_tree, pdk_env, monkeypatch, key
):
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    work = mint_tree / "work"
    summary, envelopes = pv.run_stages(
        pdk_env, work, pv.layout_hashes(), runner=minting_runner([], full, cited), klt_cmd=["klt"]
    )
    assert summary["stage_error"] is None, summary["stage_error"]
    run_flow.rebuild_manifest(pv.RECORDS_DIR)
    manifest = pv.RECORDS_DIR / "MANIFEST.sha256"
    before = manifest.read_bytes()
    records = set(pv.RECORDS_DIR.glob("*.md"))
    physical_record_for_layout = pv.physical_record_for_layout
    missing = pv.STAGED_INPUTS[key]

    def remove_after_verification(records_dir, artifacts):
        result = physical_record_for_layout(records_dir, artifacts)
        missing.rename(work / missing.name)
        return result

    monkeypatch.setattr(pv, "physical_record_for_layout", remove_after_verification)
    with pytest.raises(pv.StageError, match="missing required layout input") as exc:
        pv.mint_record(summary, envelopes, pv.layout_hashes())
    assert run_flow.rel_to_repo(missing) in str(exc.value)
    assert set(pv.RECORDS_DIR.glob("*.md")) == records
    assert manifest.read_bytes() == before
    assert not pv.ARTIFACTS_DIR.exists()
    assert all(not (mint_tree / rel).exists() for rel in pv.POSTLAYOUT_OUTPUT_PATHS.values())


@pytest.mark.parametrize(
    "content",
    [None, b"{not json}", b"\xff\xfe", b"[]", "directory"],
    ids=["missing", "invalid-json", "not-utf8", "non-object", "unreadable"],
)
def test_cli_refuses_an_unusable_corner_matrix_before_writing(
    mint_tree, pdk_env, monkeypatch, capsys, content
):
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    records = set(pv.RECORDS_DIR.glob("*.md"))
    manifest = pv.RECORDS_DIR / "MANIFEST.sha256"
    before = manifest.read_bytes() if manifest.exists() else None
    pv.CORNERS_PATH.unlink()
    if content == "directory":
        pv.CORNERS_PATH.mkdir()
    elif content is not None:
        pv.CORNERS_PATH.write_bytes(content)

    status, _run = run_cli(mint_tree, monkeypatch, minting_runner([], full, cited))

    assert status == 2
    assert "corner matrix" in capsys.readouterr().err
    assert set(pv.RECORDS_DIR.glob("*.md")) == records
    assert (manifest.read_bytes() if manifest.exists() else None) == before
    assert not pv.ARTIFACTS_DIR.exists()
    assert all(not (mint_tree / rel).exists() for rel in pv.POSTLAYOUT_OUTPUT_PATHS.values())


def test_mint_record_refuses_a_run_without_every_envelope(mint_tree, pdk_env):
    summary, envelopes = pv.run_stages(pdk_env, mint_tree / "work", pv.layout_hashes(), runner=no_sdf_runner(), klt_cmd=["klt"])
    assert set(envelopes) == set(pv.STAGE_ORDER[:2])
    with pytest.raises(pv.StageError, match="nothing to record"):
        pv.mint_record(summary, envelopes, pv.layout_hashes())
    assert not pv.ARTIFACTS_DIR.exists()
    assert not (mint_tree / "layout" / "usb_utmi_top.sdf").exists()


def run_cli(mint_tree, monkeypatch, runner, argv=("--klt", "klt"), after_gating=None):
    """Drive `main` in the throwaway tree with a fake tool runner.

    Returns the exit status and what `run_stages` returned. `after_gating`
    runs between the gates and the record writer, where a change to the build
    directory would land.
    """
    seen = {}
    run_stages = pv.run_stages

    def stages(env, work, layout_digests, klt_cmd=None):
        seen["run"] = run_stages(env, work, layout_digests, runner=runner, klt_cmd=klt_cmd)
        if after_gating is not None:
            after_gating(work, seen["run"])
        return seen["run"]

    monkeypatch.setattr(pv, "run_stages", stages)
    monkeypatch.setattr(pv, "BUILD_ROOT", mint_tree / "build")
    monkeypatch.setattr(pv.shutil, "which", lambda _command: "/bin/klt")
    return pv.main(list(argv)), seen["run"]


def test_cli_mints_the_record_from_the_gated_envelopes_not_the_saved_reports(mint_tree, pdk_env, monkeypatch):
    """A build-directory report replaced after gating is inspection data, never evidence."""
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    records = set(pv.RECORDS_DIR.glob("*.md"))
    replaced = {}

    def replace_the_saved_cited_report(work, _run):
        saved = json.loads((work / pv.CITED_ARTIFACT).read_text())
        saved.update(status="fail", failed_count=1)
        (work / pv.CITED_ARTIFACT).write_text(json.dumps(saved))
        replaced.update(saved)

    status, (summary, envelopes) = run_cli(
        mint_tree, monkeypatch, minting_runner([], full, cited), after_gating=replace_the_saved_cited_report
    )
    (record,) = set(pv.RECORDS_DIR.glob("*.md")) - records
    artifacts = pv.ARTIFACTS_DIR / record.stem
    for stage in pv.STAGE_ORDER:
        assert json.loads((artifacts / pv.REPORT_NAMES[stage]).read_text()) == envelopes[stage]
    assert json.loads((mint_tree / "build" / pv.CITED_ARTIFACT).read_text()) == replaced
    assert replaced["status"] == "fail" and envelopes["functional_verification"]["status"] == "pass"
    meta = run_flow.read_record_meta(record)
    assert meta["gate_findings"] == summary["gate_findings"] == []
    assert meta["claims"]["post_layout_functional"] is True
    assert meta["stages"]["functional_verification"]["status"] == "pass"
    assert status == 0


def test_cli_records_a_failed_gate_and_exits_1(mint_tree, pdk_env, monkeypatch):
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    cited.update(status="fail", failed_count=1)
    records = set(pv.RECORDS_DIR.glob("*.md"))
    status, (summary, _envelopes) = run_cli(mint_tree, monkeypatch, minting_runner([], full, cited))
    (record,) = set(pv.RECORDS_DIR.glob("*.md")) - records
    meta = run_flow.read_record_meta(record)
    assert status == 1
    assert meta["gate_findings"] == summary["gate_findings"] != []
    assert meta["claims"]["post_layout_functional"] is False
    assert meta["stages"]["functional_verification"]["status"] == "fail"


def test_cli_exits_2_without_a_record_when_a_stage_fails(mint_tree, pdk_env, monkeypatch):
    records = set(pv.RECORDS_DIR.glob("*.md"))
    status, (summary, _envelopes) = run_cli(mint_tree, monkeypatch, no_sdf_runner())
    assert status == 2 and summary["stage_error"]
    assert set(pv.RECORDS_DIR.glob("*.md")) == records
    assert not pv.ARTIFACTS_DIR.exists()
    assert not (mint_tree / "layout" / "usb_utmi_top.sdf").exists()


def test_cli_no_record_leaves_the_build_directory_only(mint_tree, pdk_env, monkeypatch):
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    records = set(pv.RECORDS_DIR.glob("*.md"))
    status, _run = run_cli(
        mint_tree, monkeypatch, minting_runner([], full, cited), argv=("--klt", "klt", "--no-record")
    )
    assert status == 0
    assert set(pv.RECORDS_DIR.glob("*.md")) == records
    assert not pv.ARTIFACTS_DIR.exists()
    assert (mint_tree / "build" / "summary.json").is_file()


def _rewrite_layout(path: Path) -> None:
    path.write_bytes(path.read_bytes() + b"\n// substituted\n")


@pytest.mark.parametrize("argv", [("--klt", "klt"), ("--klt", "klt", "--no-record")], ids=["record", "no-record"])
@pytest.mark.parametrize("key", ["gds", "def", "asbuilt"])
def test_cli_refuses_a_layout_substituted_between_preflight_and_staging(
    mint_tree, pdk_env, monkeypatch, key, argv
):
    """The source is restored before any tool could return, so only the preflight digest can catch it."""
    source = pv.STAGED_INPUTS[key]
    original = source.read_bytes()
    stage_inputs = pv.stage_inputs

    def substituted(work, layout_digests):
        _rewrite_layout(source)
        try:
            return stage_inputs(work, layout_digests)
        finally:
            source.write_bytes(original)

    monkeypatch.setattr(pv, "stage_inputs", substituted)
    records = set(pv.RECORDS_DIR.glob("*.md"))
    calls: list = []
    runner = minting_runner(calls, committed_full_suite(), _fv())
    status, (summary, envelopes) = run_cli(mint_tree, monkeypatch, runner, argv=argv)
    assert status == 2
    assert calls == [] and envelopes == {}
    assert "checked at preflight" in summary["stage_error"]
    assert set(pv.RECORDS_DIR.glob("*.md")) == records
    assert not pv.ARTIFACTS_DIR.exists()


@pytest.mark.parametrize("new_record", [False, True], ids=["old record", "new matching record"])
def test_cli_refuses_to_mint_over_a_layout_changed_after_staging(
    mint_tree, pdk_env, monkeypatch, capsys, new_record
):
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    source = pv.STAGED_INPUTS["asbuilt"]

    def change_the_layout(_work, _run):
        _rewrite_layout(source)
        if new_record:
            meta = {"provenance": {"artifacts": [
                {"path": rel, "content_hash": digest} for rel, digest in pv.layout_hashes().items()
            ]}}
            monkeypatch.setattr(pv, "latest_record_with_meta", lambda *_args: ("newer", meta))

    records = set(pv.RECORDS_DIR.glob("*.md"))
    status, _run = run_cli(
        mint_tree, monkeypatch, minting_runner([], full, cited), after_gating=change_the_layout
    )
    assert status == 2
    expected = "changed since the stages ran" if new_record else "latest physical record"
    assert expected in capsys.readouterr().err
    assert set(pv.RECORDS_DIR.glob("*.md")) == records
    assert not pv.ARTIFACTS_DIR.exists()


def _alias(source: Path, other: Path) -> None:
    source.unlink()
    source.symlink_to(other)


ALIASES = [("gds", "def"), ("def", "asbuilt"), ("asbuilt", "gds")]


@pytest.mark.parametrize("key, other", ALIASES)
def test_cli_refuses_a_layout_aliased_to_another_between_preflight_and_staging(
    mint_tree, pdk_env, monkeypatch, key, other
):
    """The alias must be checked against its own digest, not its target's."""
    source = pv.STAGED_INPUTS[key]
    target = pv.STAGED_INPUTS[other]
    stage_inputs = pv.stage_inputs

    def aliased(work, layout_digests):
        _alias(source, target)
        return stage_inputs(work, layout_digests)

    monkeypatch.setattr(pv, "stage_inputs", aliased)
    records = set(pv.RECORDS_DIR.glob("*.md"))
    calls: list = []
    runner = minting_runner(calls, committed_full_suite(), _fv())
    status, (summary, envelopes) = run_cli(mint_tree, monkeypatch, runner)
    assert status == 2
    assert calls == [] and envelopes == {}
    assert "checked at preflight" in summary["stage_error"]
    assert set(pv.RECORDS_DIR.glob("*.md")) == records
    assert not pv.ARTIFACTS_DIR.exists()


@pytest.mark.parametrize("new_record", [False, True], ids=["old record", "new matching record"])
@pytest.mark.parametrize("key, other", ALIASES)
def test_cli_refuses_to_mint_over_a_layout_aliased_to_another_after_staging(
    mint_tree, pdk_env, monkeypatch, capsys, key, other, new_record
):
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    source = pv.STAGED_INPUTS[key]
    target = pv.STAGED_INPUTS[other]

    def alias_the_layout(_work, _run):
        _alias(source, target)
        if new_record:
            meta = {"provenance": {"artifacts": [
                {"path": rel, "content_hash": digest} for rel, digest in pv.layout_hashes().items()
            ]}}
            monkeypatch.setattr(pv, "latest_record_with_meta", lambda *_args: ("newer", meta))

    records = set(pv.RECORDS_DIR.glob("*.md"))
    status, _run = run_cli(
        mint_tree, monkeypatch, minting_runner([], full, cited), after_gating=alias_the_layout
    )
    assert status == 2
    expected = "changed since the stages ran" if new_record else "latest physical record"
    assert expected in capsys.readouterr().err
    assert set(pv.RECORDS_DIR.glob("*.md")) == records
    assert not pv.ARTIFACTS_DIR.exists()


def test_cli_hashes_each_layout_source_at_preflight_and_minting_only(mint_tree, pdk_env, monkeypatch):
    full = committed_full_suite()
    cited = json.loads((COMMITTED[-1].parent / pv.CITED_ARTIFACT).read_text())
    hashed: list[Path] = []
    sha256_file = run_flow.sha256_file

    def counting_sha256_file(path):
        hashed.append(Path(path))
        return sha256_file(path)

    monkeypatch.setattr(run_flow, "sha256_file", counting_sha256_file)
    status, _run = run_cli(mint_tree, monkeypatch, minting_runner([], full, cited))
    assert status == 0
    for source in pv.STAGED_INPUTS.values():
        assert hashed.count(source) == 2
        assert hashed.count(mint_tree / "build" / source.name) >= 1
