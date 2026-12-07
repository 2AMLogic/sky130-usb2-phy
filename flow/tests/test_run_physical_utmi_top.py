"""Mocked tests for `flow/run_physical_utmi_top.py`. No klt, PDK or network."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
import run_flow  # noqa: E402
import run_physical_utmi_top as rp  # noqa: E402

CORNERS = json.loads((FLOW_DIR / "corners.json").read_text())["committed"]


def fake_runner(overrides=None, fail_at=None, calls=None):
    overrides = overrides or {}

    def run(args, cwd, env):
        stage = args[0]
        if calls is not None:
            calls.append(list(args))
        if fail_at == stage:
            raise run_flow.StageError(f"{stage} blew up")
        if stage in overrides:
            return overrides[stage]
        if stage == "place-and-route":
            return {"def_path": "/x/a.def", "gds_path": {"path": "flow/build/a.gds", "scope": "repo"},
                    "verilog_path": "/x/a.v"}
        if stage == "sta":
            return {"worst_slack_ns": 0.5, "total_negative_slack_ns": 0.0}
        if stage == "extract":
            out = Path(args[args.index("-o") + 1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("* mocked extracted netlist\n")
            return {"status": "ok"}
        if stage == "lvs":
            return {"status": "match", "error_count": 0,
                    "power_connectivity": {"status": "match", "unchecked_expected_pins": []}}
        if stage == "drc":
            return {"status": "clean", "violation_count": 0}
        raise AssertionError(stage)

    return run


@pytest.mark.parametrize("corner", CORNERS)
def test_templates_and_corner_substitution(corner):
    assert rp.static_gate_problems(corner) == []
    par = rp.resolve_par(corner, "/n.v")
    assert par["pdk"]["corner"] == corner
    assert par["hdl_toplevel"] == "usb_utmi_top"
    assert par["constraints"] == {"clock_port": "clk_144", "clock_period_ns": 6.944}
    assert par["pdk"]["sweep_corners"] == CORNERS
    assert rp.resolve_sta(corner, "d")["pdk"]["corner"] == corner


def test_pdn_and_lvs_gate_match_stub():
    stub = run_flow.load_json(rp.STUB_PAR)
    assert rp.resolve_par("tt_025C_1v80", "n")["power"] == stub["power"]
    lvs = rp.resolve_lvs("a", "b")
    assert lvs["options"]["power_connectivity"]["expected_nets"] == {"VPWR": "VPWR", "VGND": "VGND"}


def test_input_netlist_is_committed_top():
    assert rp.NETLIST.is_file()
    assert rp.NETLIST.name == "usb_utmi_top.v"


def test_dry_run_all_corners(capsys):
    assert rp.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    for c in CORNERS:
        assert f"== corner {c} ==" in out
    assert "design/netlist/usb_utmi_top.v" in out
    assert "TEMPLATE PROBLEMS" not in out and "nothing executed" in out
    assert "clk_utmi" in out
    for c in CORNERS:
        assert f"par.pdk.corner={c}  sta.pdk.corner={c}" in out
    assert out.count("identical to utmi_stub") == len(CORNERS)


def test_unknown_corner_rejected():
    assert rp.main(["--dry-run", "--corners", "bogus"]) == 2


def test_happy_path_chains_and_retains(tmp_path):
    calls = []
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, fake_runner(calls=calls))
    assert [c[0] for c in calls] == ["place-and-route", "sta", "extract", "lvs", "drc"]
    work = tmp_path / "w"
    sta_req = json.loads((work / "request-sta.json").read_text())
    assert sta_req["def"] == "/x/a.def"
    assert sta_req["pdk"]["corner"] == "tt_025C_1v80"
    assert calls[2][1].endswith("a.gds") or calls[2][1].endswith("flow/build/a.gds")
    lvs_req = json.loads((work / "request-lvs.json").read_text())
    assert lvs_req["reference"]["netlist"] == "/x/a.v"
    assert lvs_req["layout"]["netlist"].endswith("usb_utmi_top.gate.spice")
    for stage in rp.STAGE_ORDER:
        assert (work / f"{stage}-report.json").is_file()
    assert s["gate_findings"] == [] and s["timing"]["verdict"] == "pass"
    assert s["claims"]["timing_closure"] is False
    assert s["timing"]["coverage"]["cdc_covered"] is False


def test_sentinel_timing_is_not_closure(tmp_path):
    r = fake_runner({"sta": {"worst_slack_ns": 1e39, "total_negative_slack_ns": 0.0}})
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, r)
    assert s["timing"]["verdict"] == "unconstrained"
    assert any("not a constrained pass" in f for f in s["gate_findings"])


def test_negative_slack_preserved(tmp_path):
    r = fake_runner({"sta": {"worst_slack_ns": -0.7, "total_negative_slack_ns": -3.0}})
    s = rp.run_corner("ss_n40C_1v60", tmp_path / "w", {}, r)
    assert s["timing"]["verdict"] == "fail" and s["timing"]["worst_slack_ns"] == -0.7
    assert s["stage_status"]["drc"] == "ran"  # later stages still ran


def test_negative_tns_under_nonnegative_wns_is_not_a_pass(tmp_path):
    # The gate needs WNS >= 0 AND TNS >= 0; a clean WNS does not launder the TNS.
    r = fake_runner({"sta": {"worst_slack_ns": 0.0, "total_negative_slack_ns": -0.25}})
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, r)
    assert s["timing"]["verdict"] == "fail"
    assert s["timing"]["worst_slack_ns"] == 0.0 and s["timing"]["total_negative_slack_ns"] == -0.25
    assert "TNS is negative (-0.25)" in s["timing"]["note"]
    assert any("not a constrained pass" in f for f in s["gate_findings"])
    assert s["claims"]["timing_closure"] is False


def test_stage_failure_keeps_partial_results(tmp_path):
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, fake_runner(fail_at="lvs"))
    assert s["failed_stage"] == "lvs"
    assert s["stage_status"] == {"place_and_route": "ran", "sta": "ran", "extract": "ran",
                                 "lvs": "failed", "drc": "not_run"}
    assert (tmp_path / "w" / "summary.json").is_file()
    assert (tmp_path / "w" / "place_and_route-report.json").is_file()


def test_missing_stage_output(tmp_path):
    r = fake_runner({"place-and-route": {"def_path": "/x/a.def", "verilog_path": "/x/a.v"}})
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, r)
    assert s["failed_stage"] == "place_and_route"
    assert "gds_path" in s["stage_error"]
    assert s["stage_status"]["sta"] == "not_run"


def test_missing_extract_netlist_fails_before_lvs(tmp_path):
    # extract "succeeds" but writes no -o file and reports no netlist_path
    r = fake_runner({"extract": {"status": "ok"}})
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, r)
    assert s["failed_stage"] == "extract"
    assert "netlist_path" in s["stage_error"]
    assert s["stage_status"]["lvs"] == "not_run"
    assert (tmp_path / "w" / "extract-report.json").is_file()  # raw envelope kept


def test_sta_without_numeric_slack_is_not_pass(tmp_path):
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, fake_runner({"sta": {}}))
    assert s["timing"]["verdict"] == "fail"
    assert any("not a constrained pass" in f for f in s["gate_findings"])


def test_power_and_lvs_gates(tmp_path):
    bad = {"status": "match", "error_count": 0}  # no power_connectivity -> unreported
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, fake_runner({"lvs": bad}))
    assert any("power connectivity" in f for f in s["gate_findings"])
    mism = {"status": "mismatch", "error_count": 2,
            "power_connectivity": {"status": "mismatch"}}
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w2", {}, fake_runner({"lvs": mism}))
    assert any("LVS is" in f for f in s["gate_findings"])


def test_drc_dirty(tmp_path):
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w",  {},
                      fake_runner({"drc": {"status": "violations", "violation_count": 4}}))
    assert any("DRC" in f for f in s["gate_findings"])


# --------------------------------------------------------------------------
# `klt extract` / `klt drc` argv come from the shared builders in run_flow (#549)
# --------------------------------------------------------------------------
def test_committed_templates_pinned_argv():
    extract_doc = run_flow.load_json(rp.REQUESTS["extract"])
    drc_doc = run_flow.load_json(rp.REQUESTS["drc"])
    assert rp.extract_argv("/g/a.gds", "/o/x.spice") == run_flow.extract_argv(
        extract_doc, "/g/a.gds", "/o/x.spice"
    ) == [
        "extract", "/g/a.gds", "--deck", "sky130", "--top", "usb_utmi_top", "-o", "/o/x.spice",
        "--abstract-cells", "sky130_fd_sc_hd__*", "--def-net-names",
    ]
    assert rp.drc_argv("/g/a.gds") == run_flow.drc_argv(drc_doc, "/g/a.gds") == [
        "drc", "/g/a.gds", "--deck", "sky130", "--engine", "curated", "--top", "usb_utmi_top",
    ]


# --------------------------------------------------------------------------
# PAR / STA / LVS requests come from the shared resolvers in run_flow (#553)
# --------------------------------------------------------------------------
@pytest.mark.parametrize("corner", CORNERS)
def test_committed_templates_pinned_requests(corner):
    par_doc = run_flow.load_json(rp.REQUESTS["place_and_route"])
    sta_doc = run_flow.load_json(rp.REQUESTS["sta"])
    lvs_doc = run_flow.load_json(rp.REQUESTS["lvs"])
    assert rp.resolve_par(corner, "/n.v") == run_flow.resolve_par(
        rp.REQUESTS["place_and_route"], corner, "/n.v"
    ) == {**par_doc, "netlist": "/n.v", "pdk": {**par_doc["pdk"], "corner": corner}}
    assert rp.resolve_sta(corner, "/a.def") == run_flow.resolve_sta(
        rp.REQUESTS["sta"], corner, "/a.def"
    ) == {**sta_doc, "def": "/a.def", "pdk": {**sta_doc["pdk"], "corner": corner}}
    assert rp.resolve_lvs("/a.spice", "/a.v") == run_flow.resolve_lvs(
        rp.REQUESTS["lvs"], "/a.spice", "/a.v"
    ) == {**lvs_doc,
          "layout": {**lvs_doc["layout"], "netlist": "/a.spice"},
          "reference": {**lvs_doc["reference"], "netlist": "/a.v"}}


def test_dry_run_prints_the_committed_extract_and_drc_argv(capsys):
    assert rp.main(["--dry-run", "--corners", "tt_025C_1v80"]) == 0
    out = capsys.readouterr().out
    out_path = rp.BUILD_ROOT / "tt_025C_1v80" / ".klt" / "extract" / "usb_utmi_top.gate.spice"
    assert (
        f"klt extract <PAR gds_path> --deck sky130 --top usb_utmi_top -o {out_path} "
        "--abstract-cells sky130_fd_sc_hd__* --def-net-names"
    ) in out
    assert "klt drc <PAR gds_path> --deck sky130 --engine curated --top usb_utmi_top" in out


EXTRACT_ALL_FLAGS = [
    "--abstract-cells", "sky130_fd_sc_hd__*",
    "--abstract-cell-lef", "/pdk/cells.lef",
    "--def-net-names",
    "--deck-option", "opt_a=1",
    "--deck-option", "opt_b=text",
    "--deck-option", "opt_c=2.5",
]
DRC_ALL_FLAGS = [
    "--engine", "klayout",
    "--top", "x_top",
    "--deck-var", "var_a=1",
    "--deck-var", "var_b=text",
    "--deck-var", "var_c=0.5",
    "--timeout-s", "120",
]


@pytest.mark.parametrize(
    "extract_doc,drc_doc,extract_flags,drc_flags",
    [
        pytest.param(
            {"deck": "sky130", "top": "x_top", "output": ".klt/extract/x.gate.spice",
             "abstract_cells": "sky130_fd_sc_hd__*", "abstract_cell_lef": "/pdk/cells.lef",
             "def_net_names": True, "deck_options": {"opt_a": 1, "opt_b": "text", "opt_c": 2.5}},
            {"deck": "sky130", "engine": "klayout", "top": "x_top",
             "deck_vars": {"var_a": 1, "var_b": "text", "var_c": 0.5}, "timeout_s": 120},
            EXTRACT_ALL_FLAGS, DRC_ALL_FLAGS,
            id="every_optional_flag",
        ),
        pytest.param(
            {"deck": "sky130", "top": "x_top", "output": ".klt/extract/x.gate.spice"},
            {"deck": "sky130"},
            [], ["--engine", "curated"],
            id="defaults",
        ),
    ],
)
def test_optional_flags_reach_the_plan_the_runner_and_the_saved_invocations(
    tmp_path, monkeypatch, extract_doc, drc_doc, extract_flags, drc_flags
):
    ep, dp = tmp_path / "request-extract-x.json", tmp_path / "request-drc-x.json"
    ep.write_text(json.dumps(extract_doc))
    dp.write_text(json.dumps(drc_doc))
    monkeypatch.setitem(rp.REQUESTS, "extract", ep)
    monkeypatch.setitem(rp.REQUESTS, "drc", dp)
    work = tmp_path / "w"
    planned_out = work / ".klt" / "extract" / "usb_utmi_top.gate.spice"
    steps = {s["stage"]: s["cmd"] for s in rp.plan("tt_025C_1v80", work)}
    assert steps["extract"] == [
        "extract", "<PAR gds_path>", "--deck", "sky130", "--top", "x_top", "-o", str(planned_out),
        *extract_flags,
    ]
    assert steps["drc"] == ["drc", "<PAR gds_path>", "--deck", "sky130", *drc_flags]

    calls = []
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(calls=calls))
    assert s["stage_error"] is None and s["gate_findings"] == []
    gds = str((run_flow.REPO_ROOT / "flow" / "build" / "a.gds").resolve())
    extract = [
        "extract", gds, "--deck", "sky130", "--top", "x_top", "-o", str(planned_out.resolve()),
        *extract_flags,
    ]
    drc = ["drc", gds, "--deck", "sky130", *drc_flags]
    assert calls[2] == extract and calls[4] == drc
    assert json.loads((work / "invocation-extract.json").read_text()) == {
        "argv": ["klt", *extract]
    }
    assert json.loads((work / "invocation-drc.json").read_text()) == {"argv": ["klt", *drc]}


def test_extract_output_falls_back_to_the_envelope_netlist(tmp_path):
    fallback = tmp_path / "envelope-netlist.spice"
    fallback.write_text("* reported by the envelope\n")
    inner = fake_runner()

    def run(args, cwd, env):
        if args[0] == "extract":
            return {"status": "ok", "netlist_path": str(fallback)}
        return inner(args, cwd, env)

    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, run)
    assert s["stage_error"] is None
    lvs_req = json.loads((work / "request-lvs.json").read_text())
    assert lvs_req["layout"]["netlist"] == str(fallback)
