"""Mocked tests for `flow/run_physical_utmi_top.py`. No klt, PDK or network."""

from __future__ import annotations

import errno
import functools
import hashlib
import json
import os
import re
import shutil
import signal
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
import check_records  # noqa: E402
import run_flow  # noqa: E402
import run_physical_utmi_top as rp  # noqa: E402

CORNERS = json.loads((FLOW_DIR / "corners.json").read_text())["committed"]
COVERAGE = run_flow.load_json(FLOW_DIR / "drc-deck-coverage.json")
PINNED = COVERAGE["content_hash"]
PINNED_RELEASE = f"klayout-tools=={COVERAGE['klt_release']['package_version']}"
# What `klt place-and-route` echoes once it has built a tree for each declared domain.
BOTH_ROOTS = [{"port": "clk_144", "period_ns": 6.944, "clocked_registers": 269},
              {"port": "clk_utmi", "period_ns": 33.333, "clocked_registers": 43}]


def fake_runner(overrides=None, fail_at=None, calls=None, klt_cmds=None):
    overrides = overrides or {}

    def run(args, cwd, env, klt_cmd=None):
        stage = args[0]
        if calls is not None:
            calls.append(list(args))
        if klt_cmds is not None:
            klt_cmds.append(klt_cmd)
        if fail_at == stage:
            raise run_flow.StageError(f"{stage} blew up")
        if stage in overrides:
            return overrides[stage]
        if stage == "place-and-route":
            # The DEF every STA session reads is hashed into the summary and the record
            # (decision record 0017: one DEF, six verdicts), so the mocked PAR output
            # has to be a file that exists.
            built = cwd / "a.def"
            built.write_text("mocked a.def\n")
            return {"def_path": str(built), "gds_path": {"path": "flow/build/a.gds", "scope": "repo"},
                    "verilog_path": "/x/a.v", "clock_roots": BOTH_ROOTS}
        if stage == "sta":
            # As the real envelope does: it hashes the DEF its request named.
            read = Path(json.loads((cwd / args[1]).read_text())["def"])
            return {"worst_slack_ns": 0.5, "total_negative_slack_ns": 0.0,
                    "worst_hold_slack_ns": 0.1, "total_negative_hold_slack_ns": 0.0,
                    "provenance": {"input": {"content_hash": run_flow.sha256_file(read)}}}
        if stage == "extract":
            out = Path(json.loads((cwd / args[1]).read_text())["output"])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("* mocked extracted netlist\n")
            return {"status": "ok"}
        if stage == "lvs":
            return {"status": "match", "error_count": 0,
                    "power_connectivity": {"status": "match", "unchecked_expected_pins": []}}
        if stage == "drc":
            return {"status": "clean", "violation_count": 0,
                    "provenance": {"deck": {"content_hash": PINNED}}}
        raise AssertionError(stage)

    return run


def par_outputs(dir_: Path) -> dict:
    """A PAR envelope naming mocked def/gds/verilog files that exist under `dir_`."""
    d = dir_ / "par"
    d.mkdir()
    for name in ("a.def", "a.gds", "a.v"):
        (d / name).write_text(f"mocked {name}\n")
    return {"place-and-route": {"def_path": str(d / "a.def"), "gds_path": str(d / "a.gds"),
                                "verilog_path": str(d / "a.v"), "clock_roots": BOTH_ROOTS}}


def regenerating_runner(read: list, dir_: Path):
    """Every stage succeeds, but PAR notes the digest it read and the source is regenerated."""
    inner = fake_runner(par_outputs(dir_))

    def run(args, cwd, env, klt_cmd=None):
        if args[0] == "place-and-route":
            request = json.loads((Path(cwd) / args[1]).read_text())
            read.append(run_flow.sha256_file(Path(request["netlist"])))
            rp.NETLIST.write_text(rp.NETLIST.read_text() + "// regenerated while the stages ran\n")
        return inner(args, cwd, env, klt_cmd)

    return run


@pytest.mark.parametrize("corner", CORNERS)
def test_templates_and_corner_substitution(corner, tmp_path):
    requests = rp.resolve_requests(corner, tmp_path)
    assert rp.static_gate_problems(requests) == []
    par = requests["place_and_route"]
    assert par["pdk"]["corner"] == corner
    assert par["hdl_toplevel"] == "usb_utmi_top"
    assert par["constraints"] == {"clocks": rp.CLOCK_DOMAINS, "clock_groups": rp.CLOCK_GROUPS}
    assert par["pdk"]["sweep_corners"] == CORNERS
    assert requests["sta"]["pdk"]["corner"] == corner


def test_par_template_declares_the_clocks_the_gating_sta_template_does(tmp_path):
    """Place-and-route builds a tree for every domain the gate then times (issue #557)."""
    requests = rp.resolve_requests("tt_025C_1v80", tmp_path)
    par = requests["place_and_route"]["constraints"]
    assert par == requests["sta"]["constraints"]
    assert [c["port"] for c in par["clocks"]] == ["clk_144", "clk_utmi"]
    assert {c["port"]: c["period_ns"] for c in par["clocks"]} == {"clk_144": 6.944, "clk_utmi": 33.333}


PAR_CLOCK_DRIFTS = {
    "scalar-pair": {"clock_port": "clk_144", "clock_period_ns": 6.944},
    "list-without-clk_utmi": {"clocks": [{"port": "clk_144", "period_ns": 6.944}],
                              "clock_groups": [["clk_144"]]},
    "list-without-groups": {"clocks": [{"port": "clk_144", "period_ns": 6.944},
                                       {"port": "clk_utmi", "period_ns": 33.333}]},
    "another-utmi-period": {"clocks": [{"port": "clk_144", "period_ns": 6.944},
                                       {"port": "clk_utmi", "period_ns": 16.667}],
                            "clock_groups": [["clk_144"], ["clk_utmi"]]},
    "one-synchronous-group": {"clocks": [{"port": "clk_144", "period_ns": 6.944},
                                         {"port": "clk_utmi", "period_ns": 33.333}],
                              "clock_groups": [["clk_144", "clk_utmi"]]},
    "no-clock": {},
}


@pytest.mark.parametrize("constraints", PAR_CLOCK_DRIFTS.values(), ids=PAR_CLOCK_DRIFTS)
def test_a_par_template_that_does_not_declare_both_domains_is_a_static_gate_problem(
        monkeypatch, tmp_path, constraints):
    """A one-clock P&R request cannot come back: the 30 MHz domain would lose its tree."""
    bad = tmp_path / "request-par-x.json"
    doc = run_flow.load_json(rp.REQUESTS["place_and_route"])
    doc["constraints"] = constraints
    bad.write_text(json.dumps(doc))
    monkeypatch.setitem(rp.REQUESTS, "place_and_route", bad)
    requests = rp.resolve_requests("tt_025C_1v80", tmp_path)
    problems = rp.static_gate_problems(requests)
    assert [p for p in problems if p.startswith("PAR constraints")], problems
    calls = []
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, fake_runner(calls=calls))
    assert s["stage_error"] and "PAR constraints" in s["stage_error"] and calls == []


def test_sta_templates_declare_both_clock_domains(tmp_path):
    requests = rp.resolve_requests("tt_025C_1v80", tmp_path)
    gate = requests["sta"]["constraints"]
    assert gate == {"clocks": rp.CLOCK_DOMAINS, "clock_groups": rp.CLOCK_GROUPS}
    assert requests["sta_cdc"]["constraints"] == {"clocks": rp.CLOCK_DOMAINS}
    assert requests["sta_clk_144"]["constraints"] == {
        "clock_port": "clk_144", "clock_period_ns": 6.944}
    assert requests["sta_clk_utmi"]["constraints"] == {
        "clock_port": "clk_utmi", "clock_period_ns": 33.333}


def test_pdn_and_lvs_gate_match_stub(tmp_path):
    stub = run_flow.load_json(rp.STUB_PAR)
    requests = rp.resolve_requests("tt_025C_1v80", tmp_path)
    assert requests["place_and_route"]["power"] == stub["power"]
    lvs = requests["lvs"]
    assert lvs["options"]["power_connectivity"]["expected_nets"] == {"VPWR": "VPWR", "VGND": "VGND"}


def test_input_netlist_is_committed_top():
    assert rp.NETLIST.is_file()
    assert rp.NETLIST.name == "usb_utmi_top.v"


def test_template_drift_is_a_static_gate_problem(monkeypatch, tmp_path):
    bad = tmp_path / "request-sta-x.json"
    doc = run_flow.load_json(rp.REQUESTS["sta"])
    doc["constraints"] = {"clock_port": "clk_144", "clock_period_ns": 6.944}
    bad.write_text(json.dumps(doc))
    monkeypatch.setitem(rp.REQUESTS, "sta", bad)
    requests = rp.resolve_requests("tt_025C_1v80", tmp_path)
    problems = rp.static_gate_problems(requests)
    assert any("both committed clock domains" in p for p in problems)
    assert any("asynchronous groups" in p for p in problems)
    calls = []
    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(calls=calls))
    assert "both committed clock domains" in s["stage_error"]
    assert "asynchronous groups" in s["stage_error"]
    assert s["failed_stage"] is None and calls == []
    assert not [p.name for p in work.iterdir() if p.name.startswith("request-")]


# --------------------------------------------------------------------------
# The requests the static gate checked are the ones the stages receive (#914)
# --------------------------------------------------------------------------
CHECKED_STAGES = ("place_and_route", *rp.STA_STAGES, "lvs")
ONE_CLOCK = {"clock_port": "clk_144", "clock_period_ns": 6.944}
# One top-level block per checked template, replaced by a value the static gate refuses.
GATE_REFUSED = {
    "place_and_route": ("constraints", ONE_CLOCK),
    "sta": ("constraints", ONE_CLOCK),
    "sta_clk_144": ("constraints", {"clock_port": "clk_144", "clock_period_ns": 10.0}),
    "sta_clk_utmi": ("constraints", {"clock_port": "clk_utmi", "clock_period_ns": 10.0}),
    "sta_cdc": ("constraints", {"clocks": rp.CLOCK_DOMAINS, "clock_groups": rp.CLOCK_GROUPS}),
    "lvs": ("options", {}),
}


def template_copy(monkeypatch, tmp_path, stage: str) -> Path:
    """Point `stage` at a temporary copy of its committed template."""
    copy = tmp_path / rp.REQUESTS[stage].name
    shutil.copy2(rp.REQUESTS[stage], copy)
    monkeypatch.setitem(rp.REQUESTS, stage, copy)
    return copy


def drift(copy: Path, stage: str) -> None:
    """Rewrite a template copy into one the static gate refuses."""
    key, value = GATE_REFUSED[stage]
    copy.write_text(json.dumps({**json.loads(copy.read_text()), key: value}))


def checked_template_reads(monkeypatch) -> Callable[[], list[int]]:
    """How often each of the six checked templates has been opened, in `CHECKED_STAGES` order."""
    reads: list[Path] = []
    load_json = run_flow.load_json

    def counting(path):
        reads.append(Path(path))
        return load_json(path)

    monkeypatch.setattr(run_flow, "load_json", counting)
    return lambda: [reads.count(rp.REQUESTS[stage]) for stage in CHECKED_STAGES]


def test_a_gating_sta_template_edited_during_place_and_route_does_not_reach_sta(tmp_path, monkeypatch):
    """`klt sta` is handed the clocks the gate accepted, not a later read of the template."""
    copy = template_copy(monkeypatch, tmp_path, "sta")
    checked = json.loads(copy.read_text())
    reads = checked_template_reads(monkeypatch)
    inner = fake_runner()

    def run(args, cwd, env, klt_cmd=None):
        if args[0] == "place-and-route":
            drift(copy, "sta")
        return inner(args, cwd, env, klt_cmd)

    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, run)
    assert s["stage_error"] is None and s["gate_findings"] == []
    saved = json.loads((work / "request-sta.json").read_text())
    assert saved["constraints"] == {"clocks": rp.CLOCK_DOMAINS, "clock_groups": rp.CLOCK_GROUPS}
    assert saved == {**checked, "def": str(work / "a.def"), "pdk": {**checked["pdk"], "corner": "tt_025C_1v80"}}
    assert reads() == [1] * len(CHECKED_STAGES)
    # The edit is one the gate refuses; the run simply never read it.
    requests = rp.resolve_requests("tt_025C_1v80", work)
    problems = rp.static_gate_problems(requests)
    assert any("both committed clock domains" in p for p in problems)
    assert any("asynchronous groups" in p for p in problems)


@pytest.mark.parametrize("stage", CHECKED_STAGES)
def test_every_stage_receives_the_request_the_gate_checked(tmp_path, monkeypatch, stage):
    """A template that drifts once the gate has passed cannot change what its stage is handed."""
    copy = template_copy(monkeypatch, tmp_path, stage)
    key = GATE_REFUSED[stage][0]
    checked = json.loads(copy.read_text())[key]
    stage_netlist = rp.stage_netlist

    def drift_while_staging(work):
        drift(copy, stage)
        return stage_netlist(work)

    # Netlist staging is the first thing the runner does after the gate.
    monkeypatch.setattr(rp, "stage_netlist", drift_while_staging)
    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner())
    assert s["stage_error"] is None and s["gate_findings"] == []
    assert json.loads((work / rp.REQUEST_NAMES[stage]).read_text())[key] == checked
    assert json.loads(copy.read_text())[key] != checked
    requests = rp.resolve_requests("tt_025C_1v80", work)
    assert rp.static_gate_problems(requests)


def test_an_extraction_template_edited_during_place_and_route_does_not_reach_klt(tmp_path, monkeypatch):
    copy = template_copy(monkeypatch, tmp_path, "extract")
    committed = json.loads(copy.read_text())
    inner = fake_runner()

    def run(args, cwd, env, klt_cmd=None):
        if args[0] == "place-and-route":
            copy.write_text(json.dumps({**committed, "abstract_cells": "nothing_*"}))
        return inner(args, cwd, env, klt_cmd)

    work = tmp_path / "w"
    assert rp.run_corner("tt_025C_1v80", work, {}, run)["stage_error"] is None
    saved = json.loads((work / rp.REQUEST_NAMES["extract"]).read_text())
    assert saved["abstract_cells"] == committed["abstract_cells"] == "sky130_fd_sc_hd__*"


def test_dry_run_plans_from_the_requests_it_checked(monkeypatch, capsys):
    reads = checked_template_reads(monkeypatch)
    assert rp.main(["--dry-run"]) == 0
    assert "TEMPLATE PROBLEMS" not in capsys.readouterr().out
    assert reads() == [len(CORNERS)] * len(CHECKED_STAGES)


def timed_def_lines(out: str) -> dict[str, str]:
    """Each previewed corner's `timed def:` line."""
    lines = {}
    for block in out.split("== corner ")[1:]:
        (line,) = [ln for ln in block.splitlines() if ln.startswith("    timed def: ")]
        lines[block.split()[0]] = line
    return lines


def reject_summary_reads(monkeypatch) -> None:
    load_json = run_flow.load_json

    def load(path):
        assert Path(path).name != "summary.json", f"the driver read {path}"
        return load_json(path)

    monkeypatch.setattr(run_flow, "load_json", load)


def test_dry_run_all_corners(monkeypatch, capsys):
    reject_summary_reads(monkeypatch)
    assert rp.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    lines = timed_def_lines(out)
    assert list(lines) == rp.run_order(CORNERS)
    assert "this corner's own build" in lines.pop(rp.LAYOUT_OF_RECORD_CORNER)
    for line in lines.values():
        assert f"the DEF the {rp.LAYOUT_OF_RECORD_CORNER} corner produces in this run" in line
        assert "staged into this corner's work dir" in line
    for c in CORNERS:
        assert f"== corner {c} ==" in out
    assert "design/netlist/usb_utmi_top.v" in out
    assert "TEMPLATE PROBLEMS" not in out and "nothing executed" in out
    assert "clk_utmi" in out and "sta_cdc" in out and "sta_clk_utmi" in out
    assert "erc layout/usb_utmi_top.gds" in out and "--deck sky130 --pdk sky130" in out
    for c in CORNERS:
        assert f"par.pdk.corner={c}  sta.pdk.corner={c}" in out
    assert out.count("identical to utmi_stub") == len(CORNERS)


def test_dry_run_single_corner_names_the_committed_def(monkeypatch, capsys):
    reject_summary_reads(monkeypatch)
    assert rp.main(["--dry-run", "--corners", "tt_025C_1v80"]) == 0
    line = timed_def_lines(capsys.readouterr().out)["tt_025C_1v80"]
    assert f"the committed {run_flow.rel_to_repo(rp.COMMITTED_DEF)}" in line
    assert "staged into this corner's work dir" in line


def test_unknown_corner_rejected():
    assert rp.main(["--dry-run", "--corners", "bogus"]) == 2


def test_happy_path_chains_and_retains(tmp_path):
    calls = []
    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(calls=calls))
    assert [c[0] for c in calls] == [
        "place-and-route", "sta", "sta", "sta", "sta", "extract", "lvs", "drc"]
    assert [Path(c[1]).name for c in calls[1:5]] == [
        "request-sta.json", "request-sta-clk_144.json", "request-sta-clk_utmi.json",
        "request-sta-cdc.json"]
    for name in ("request-sta.json", "request-sta-clk_144.json",
                 "request-sta-clk_utmi.json", "request-sta-cdc.json"):
        req = json.loads((work / name).read_text())
        assert req["def"] == str(work / "a.def") and req["pdk"]["corner"] == "tt_025C_1v80"
    assert calls[5] == ["extract", "invocation-extract.json"]
    extract_req = json.loads((work / "invocation-extract.json").read_text())
    assert extract_req == {
        **run_flow.load_json(rp.REQUESTS["extract"]),
        "file": str((run_flow.REPO_ROOT / "flow" / "build" / "a.gds").resolve()),
        "output": str(rp.extract_output(work).resolve()),
    }
    lvs_req = json.loads((work / "request-lvs.json").read_text())
    assert lvs_req["reference"]["netlist"] == "/x/a.v"
    assert lvs_req["layout"]["netlist"].endswith("usb_utmi_top.gate.spice")
    for name in rp.REPORT_NAMES.values():
        if name != "erc-report.json":
            assert (work / name).is_file(), name
    assert s["gate_findings"] == [] and s["timing"]["verdict"] == "pass"
    assert s["timing"]["hold_verdict"] == "pass"
    assert s["claims"]["timing_closure"] is False
    assert s["timing"]["coverage"]["cdc"]["timed"] is False
    assert s["stage_status"] == {k: "ran" for k in rp.STAGE_ORDER}


def test_netlist_is_staged_byte_identical_into_the_work_dir(tmp_path):
    work = tmp_path / "w"
    rp.run_corner("tt_025C_1v80", work, {}, fake_runner())
    staged = work / "usb_utmi_top.v"
    assert staged.read_bytes() == rp.NETLIST.read_bytes()
    assert json.loads((work / "request-par.json").read_text())["netlist"] == str(staged)
    copy, digest = rp.stage_netlist(tmp_path / "w2")
    assert copy.read_bytes() == rp.NETLIST.read_bytes()
    assert digest == run_flow.sha256_file(rp.NETLIST)


@pytest.mark.parametrize("which", ["netlist", "timed_def"])
def test_a_corrupted_staged_copy_is_refused_with_its_own_diagnostic(tmp_path, monkeypatch, which):
    source = tmp_path / "usb_utmi_top.def"
    source.write_text("VERSION 5.8 ;\n")
    work = tmp_path / "w"
    if which == "netlist":
        monkeypatch.setattr(rp, "NETLIST", source)
        staged = work / source.name
        stage = lambda: rp.stage_netlist(work)
        expected = f"staged netlist {staged} differs from {run_flow.rel_to_repo(source)}"
    else:
        staged = work / rp.TIMED_DEF_DIR / source.name
        stage = lambda: rp.stage_timed_def(work, source)
        expected = f"staged {staged} differs from {source}"
    monkeypatch.setattr(rp, "shutil", SimpleNamespace(
        copy2=lambda src, dst: Path(dst).write_text("corrupted\n")))
    with pytest.raises(run_flow.StageError) as refused:
        stage()  # raises, so no path or digest is returned
    assert str(refused.value) == expected


def test_summary_names_the_netlist_par_read_not_a_source_regenerated_mid_run(tmp_path, monkeypatch):
    source = tmp_path / "usb_utmi_top.v"
    source.write_text("module usb_utmi_top(input a); endmodule\n")
    monkeypatch.setattr(rp, "NETLIST", source)
    before = run_flow.sha256_file(source)
    read = []
    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, regenerating_runner(read, tmp_path))
    assert s["stage_error"] is None and read == [before]
    assert s["input_netlist_sha256"] == before == run_flow.sha256_file(work / "usb_utmi_top.v")
    assert run_flow.sha256_file(source) != before


@pytest.mark.parametrize("how,failed_stage", [
    ("template_gate_refuses_first", None), ("staged_copy_differs", "place_and_route")])
def test_until_the_copy_is_verified_there_is_no_input_digest(tmp_path, monkeypatch, how, failed_stage):
    source = tmp_path / "usb_utmi_top.v"
    source.write_text("module usb_utmi_top(input a); endmodule\n")
    monkeypatch.setattr(rp, "NETLIST", source)
    if how == "template_gate_refuses_first":
        bad = tmp_path / "request-sta-x.json"
        doc = run_flow.load_json(rp.REQUESTS["sta"])
        doc["constraints"] = {"clock_port": "clk_144", "clock_period_ns": 6.944}
        bad.write_text(json.dumps(doc))
        monkeypatch.setitem(rp.REQUESTS, "sta", bad)
    else:
        monkeypatch.setattr(rp, "shutil", SimpleNamespace(
            copy2=lambda src, dst: Path(dst).write_text("not what synthesis wrote\n"),
            rmtree=shutil.rmtree))
    calls = []
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, fake_runner(calls=calls))
    assert s["failed_stage"] == failed_stage and s["stage_error"] and calls == []
    assert s["input_netlist"] == str(source) and s["input_netlist_sha256"] is None


def test_sentinel_timing_is_not_closure(tmp_path):
    r = fake_runner({"sta": {"worst_slack_ns": 1e39, "total_negative_slack_ns": 0.0}})
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, r)
    assert s["timing"]["verdict"] == "unconstrained"
    assert any("not a constrained pass" in f for f in s["gate_findings"])
    assert rp.corner_eligible(s["timing"]) is False


def test_negative_slack_preserved(tmp_path):
    r = fake_runner({"sta": {"worst_slack_ns": -0.7, "total_negative_slack_ns": -3.0}})
    s = rp.run_corner("ss_n40C_1v60", tmp_path / "w", {}, r)
    assert s["timing"]["verdict"] == "fail" and s["timing"]["worst_slack_ns"] == -0.7
    assert s["stage_status"]["drc"] == "ran"  # later stages still ran
    assert rp.corner_eligible(s["timing"]) is False


def test_negative_tns_under_nonnegative_wns_is_not_a_pass(tmp_path):
    # The gate needs WNS >= 0 AND TNS >= 0; a clean WNS does not launder the TNS.
    r = fake_runner({"sta": {"worst_slack_ns": 0.0, "total_negative_slack_ns": -0.25}})
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, r)
    assert s["timing"]["verdict"] == "fail"
    assert s["timing"]["worst_slack_ns"] == 0.0 and s["timing"]["total_negative_slack_ns"] == -0.25
    assert "TNS is negative (-0.25)" in s["timing"]["note"]
    assert any("not a constrained pass" in f for f in s["gate_findings"])
    assert s["claims"]["timing_closure"] is False


def test_negative_hold_is_its_own_gate_finding(tmp_path):
    r = fake_runner({"sta": {"worst_slack_ns": 1.0, "total_negative_slack_ns": 0.0,
                             "worst_hold_slack_ns": -0.05, "total_negative_hold_slack_ns": -0.2}})
    s = rp.run_corner("ff_n40C_1v95", tmp_path / "w", {}, r)
    assert s["timing"]["verdict"] == "pass" and s["timing"]["hold_verdict"] == "fail"
    assert any("hold verdict 'fail'" in f for f in s["gate_findings"])
    assert rp.corner_eligible(s["timing"]) is False


def par_with_roots(dir_: Path, roots) -> dict:
    outputs = par_outputs(dir_)
    if roots is ...:
        del outputs["place-and-route"]["clock_roots"]
    else:
        outputs["place-and-route"]["clock_roots"] = roots
    return outputs


def test_a_tree_for_each_declared_domain_is_no_finding(tmp_path):
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, fake_runner(par_with_roots(tmp_path, BOTH_ROOTS)))
    assert s["stage_error"] is None and s["gate_findings"] == []
    assert rp.clock_root_findings("tt_025C_1v80", {"clock_roots": list(reversed(BOTH_ROOTS))}) == []


MISSING_TREES = {
    "clk_144-alone": [BOTH_ROOTS[0]],
    "clk_utmi-alone": [BOTH_ROOTS[1]],
    "no-root": [],
    "no-clock_roots-field": ...,
    "null": None,
    "not-a-list": {"clk_144": 269, "clk_utmi": 43},
    "clk_utmi-clocks-no-register": [BOTH_ROOTS[0], {**BOTH_ROOTS[1], "clocked_registers": 0}],
    "clk_utmi-count-unreported": [BOTH_ROOTS[0], {"port": "clk_utmi", "period_ns": 33.333}],
    "clk_utmi-count-is-a-bool": [BOTH_ROOTS[0], {**BOTH_ROOTS[1], "clocked_registers": True}],
    "clk_utmi-at-another-period": [BOTH_ROOTS[0], {**BOTH_ROOTS[1], "period_ns": 16.667}],
    "an-undeclared-root": [*BOTH_ROOTS, {"port": "clk_480", "period_ns": 2.083, "clocked_registers": 4}],
    "a-root-listed-twice": [*BOTH_ROOTS, BOTH_ROOTS[1]],
    "a-root-listed-twice-once-with-no-period": [*BOTH_ROOTS, {**BOTH_ROOTS[1], "period_ns": None}],
    "a-period-that-is-not-a-number": [BOTH_ROOTS[0], {**BOTH_ROOTS[1], "period_ns": {"ns": 33.333}}],
    "a-root-that-is-not-an-object": [BOTH_ROOTS[0], "clk_utmi"],
}


@pytest.mark.parametrize("roots", MISSING_TREES.values(), ids=MISSING_TREES)
def test_a_declared_domain_without_a_clock_tree_is_a_gate_finding(tmp_path, roots):
    """Place-and-route can reach CTS having dropped a declared clock; that never reads as a pass.

    The finding does not stop the corner: the later stages still run and the
    record stands, with the finding at its head and the driver's exit code 1.
    """
    s = rp.run_corner("ss_n40C_1v60", tmp_path / "w", {}, fake_runner(par_with_roots(tmp_path, roots)))
    assert s["stage_error"] is None and s["stage_status"]["drc"] == "ran"
    (finding,) = s["gate_findings"]
    assert finding.startswith("ss_n40C_1v60: place-and-route clock roots")
    assert "clk_144" in finding and "clk_utmi" in finding
    assert s["timing"]["verdict"] == "pass" and s["timing"]["hold_verdict"] == "pass"


def test_clock_root_gate_is_silent_until_place_and_route_has_run(tmp_path):
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, fake_runner(fail_at="place-and-route"))
    assert s["failed_stage"] == "place_and_route"
    assert not [f for f in s["gate_findings"] if "clock roots" in f]


def test_stage_failure_keeps_partial_results(tmp_path):
    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(fail_at="lvs"))
    assert s["failed_stage"] == "lvs"
    assert s["stage_status"] == {"place_and_route": "ran", "sta": "ran", "sta_clk_144": "ran",
                                  "sta_clk_utmi": "ran", "sta_cdc": "ran", "extract": "ran",
                                  "lvs": "failed", "drc": "not_run"}
    assert (work / "place-and-route-report.json").is_file()
    assert (work / "request-lvs.json").is_file()
    files = json.loads((work / "summary.json").read_text())["files"]
    assert list(files.items()) == [
        (stage, {"envelope": rp.REPORT_NAMES[stage], "request": rp.REQUEST_NAMES[stage]})
        for stage in ("place_and_route", *rp.STA_STAGES, "extract")
    ]


def test_missing_stage_output(tmp_path):
    work = tmp_path / "w"
    r = fake_runner({"place-and-route": {"def_path": "/x/a.def", "verilog_path": "/x/a.v"}})
    s = rp.run_corner("tt_025C_1v80", work, {}, r)
    assert s["failed_stage"] == "place_and_route"
    assert "gds_path" in s["stage_error"]
    assert s["stage_status"]["sta"] == "not_run"
    assert json.loads((work / "summary.json").read_text())["files"] == {
        "place_and_route": {"envelope": "place-and-route-report.json", "request": "request-par.json"}
    }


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
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {},
                      fake_runner({"drc": {"status": "violations", "violation_count": 4,
                                           "provenance": {"deck": {"content_hash": PINNED}}}}))
    assert any("DRC" in f for f in s["gate_findings"])


# --------------------------------------------------------------------------
# DRC runs through the release flow/drc-deck-coverage.json pins
# --------------------------------------------------------------------------
def test_drc_runs_through_the_pinned_release(tmp_path):
    klt_cmds = []
    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(klt_cmds=klt_cmds))
    assert s["stage_error"] is None
    assert klt_cmds == [None] * 7 + [["uvx", "--from", PINNED_RELEASE, "klt"]]
    assert rp.pinned_drc_release(COVERAGE) == "klayout-tools==0.5.0"
    assert json.loads((work / "invocation-drc.json").read_text())["klt_from"] == (
        "klayout-tools==0.5.0")


def test_drc_on_another_deck_is_a_stage_error(tmp_path):
    r = fake_runner({"drc": {"status": "clean", "violation_count": 0,
                             "provenance": {"deck": {"content_hash": "sha256:other"}}}})
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, r)
    assert s["failed_stage"] == "drc"
    assert "drc-deck-coverage.json pins" in s["stage_error"]


# --------------------------------------------------------------------------
# timing coverage and item-5 eligibility
# --------------------------------------------------------------------------
def complete_sta(**extra):
    return {"worst_slack_ns": 0.5, "total_negative_slack_ns": 0.0,
            "worst_hold_slack_ns": 0.1, "total_negative_hold_slack_ns": 0.0,
            "timing_status": "constrained",
            "clock_targets": {"clocks": rp.CLOCK_DOMAINS, "clock_groups": rp.CLOCK_GROUPS},
            "constraint_completeness": {"status": "complete", "unclocked_registers": {"count": 0},
                                        "unconstrained_endpoints": {"count": 0}},
            **extra}


def test_coverage_is_read_from_the_sta_envelope(tmp_path):
    sta = complete_sta(constraint_completeness={
        "status": "incomplete", "unclocked_registers": {"count": 0, "sample": []},
        "unconstrained_endpoints": {"count": 33, "sample": ["DataIn[0]", "Clock"]}})
    s = rp.run_corner("tt_025C_1v80", tmp_path / "w", {}, fake_runner({"sta": sta}))
    cov = s["timing"]["coverage"]
    assert cov["clocks_applied"] == rp.CLOCK_DOMAINS
    assert cov["constraint_completeness"] == {
        "status": "incomplete", "unconstrained_endpoints": 33, "unclocked_registers": 0,
        "unconstrained_endpoint_sample": ["DataIn[0]", "Clock"], "unclocked_register_sample": []}
    assert cov["cdc"] == {"mode": "asynchronous", "timed": False}
    # the readouts and the CDC probe are recorded, never gated
    assert "sta_clk_144" not in [f.split(":")[1].strip()[:10] for f in s["gate_findings"] if ":" in f]


def test_item5_eligibility_is_strict(tmp_path):
    assert rp.corner_eligible(
        rp.run_corner("tt_025C_1v80", tmp_path / "a", {}, fake_runner({"sta": complete_sta()}))["timing"]
    ) is True
    unclocked = complete_sta(constraint_completeness={
        "status": "incomplete", "unclocked_registers": {"count": 43},
        "unconstrained_endpoints": {"count": 0}})
    assert rp.corner_eligible(
        rp.run_corner("tt_025C_1v80", tmp_path / "b", {}, fake_runner({"sta": unclocked}))["timing"]
    ) is False
    missing_domain = complete_sta(clock_targets={
        "clocks": [rp.CLOCK_DOMAINS[0]], "clock_groups": []})
    assert rp.corner_eligible(
        rp.run_corner("tt_025C_1v80", tmp_path / "c", {}, fake_runner({"sta": missing_domain}))["timing"]
    ) is False
    assert rp.corner_eligible(
        rp.run_corner("ss_n40C_1v60", tmp_path / "d", {},
                      fake_runner({"sta": complete_sta(worst_slack_ns=-1.15,
                                                        total_negative_slack_ns=-13.9)}))["timing"]
    ) is False


def test_item5_eligibility_rejects_an_extra_clock_port():
    sta = complete_sta(clock_targets={
        "clocks": [*rp.CLOCK_DOMAINS, {"port": "extra_clk", "period_ns": 10}],
        "clock_groups": rp.CLOCK_GROUPS,
    })
    _, timing = rp.gate_findings("tt_025C_1v80", {"sta": sta})
    assert rp.corner_eligible(timing) is False


# --------------------------------------------------------------------------
# the supply-to-signal pairing is read from the envelope
# --------------------------------------------------------------------------
def test_supply_to_signal_pairings_are_read_from_the_envelope():
    lvs = {"power_connectivity": {"power_pins": ["VGND", "VPWR"]},
           "net_correspondence": [
               {"layout": "VGND", "reference": None, "pin": True},
               {"layout": "VGND", "reference": "TXREADY", "pin": True},
               {"layout": "DataIn[0]", "reference": "DataIn[0]", "pin": True},
               {"layout": "VPB", "reference": "x", "pin": True},
           ]}
    assert rp.supply_to_signal_pairings(lvs) == [
        {"layout": "VGND", "reference": "TXREADY", "pin": True},
        {"layout": "VPB", "reference": "x", "pin": True},
    ]
    assert rp.supply_to_signal_pairings({"net_correspondence": []}) == []


def test_the_rendered_power_section_discloses_the_correspondence_artifact():
    """`render_record()` must disclose the artifact in the power section.

    The power verdict is only trustworthy to a reader who knows not to read
    `net_correspondence` as a power statement, so every record that carries a
    `power_connectivity` verdict must say so in the same breath. Pinned on the
    live renderer over the standing physical records. The stub's renderer went
    with its driver (#1013); its standing records are checked as committed
    text in `test_check_records.py`.
    """
    metas = {p: run_flow.read_record_meta(p) for p in sorted(rp.RECORDS_DIR.glob("*.md"))}
    physical = {p: m for p, m in metas.items() if m.get("record_kind") == rp.RECORD_KIND_PHYSICAL}
    superseded = check_records.superseded_record_ids(list(physical.values()))
    disclosed = 0
    for path, meta in physical.items():
        if path.stem in superseded:
            continue
        assert "power_connectivity" in meta["stages"]["lvs"], path.name
        after_power = rp.render_record(meta).partition("### Power/ground connectivity")[2]
        power, section_end, _ = after_power.partition("\n## ")
        assert section_end, path.name
        pairing = power.partition("### Supply-to-signal correspondence artifact (#66, #69)")
        assert pairing[1], path.name
        assert "reference" in pairing[2], path.name
        disclosed += 1
    assert disclosed, "no standing physical record carries a power_connectivity verdict"


def test_erc_gates():
    # The committed form (issue #954): `--omit-antenna-tables` keeps only the
    # non-passing rows in `gates[]` and counts every gate in `antenna_summary`.
    ok = {"status": "violations", "erc_status": "clean", "erc_finding_count": 0,
          "nets": [{"name": "VPWR", "matched_islands": 1}, {"name": "VGND", "matched_islands": 1}],
          "erc_coverage": {"checked": ["erc.missing_tie:[\"a\"]", "erc.supply_short",
                                       "erc.supply_short.substrate"],
                           "skipped": [], "inapplicable": []},
          "antenna_tables_omitted": True,
          "gates": [{"gate_id": "g", "net": "n", "antenna_verdict": "violate"}],
          "antenna_summary": {"gates": {"pass": 0, "pass_partial": 2, "violate": 1, "unchecked": 0, "exempt": 0}}}
    assert rp.erc_findings("tt_025C_1v80", ok) == []
    split = dict(ok, nets=[{"name": "VPWR", "matched_islands": 2}])
    assert any("one island" in f for f in rp.erc_findings("tt_025C_1v80", split))
    skipped = dict(ok, erc_coverage={"checked": ["erc.missing_tie:[\"a\"]"],
                                     "skipped": ["erc.missing_tie:[\"b\"]"], "inapplicable": []})
    findings = rp.erc_findings("tt_025C_1v80", skipped)
    assert any("supply_short" in f for f in findings) and any("skipped tie" in f for f in findings)
    meta = rp.erc_meta(ok)
    assert meta["antenna"]["verdicts"] == {"pass": 0, "pass_partial": 2, "violate": 1, "unchecked": 0, "exempt": 0}
    assert [g["gate_id"] for g in meta["antenna"]["violating_gates"]] == ["g"]
    assert meta["supply_islands"] == {"VPWR": 1, "VGND": 1} and meta["ties_skipped"] == []
    # A report klt wrote without the flag has no count to quote: the record
    # says so (None) rather than re-counting a `gates[]` that may be truncated.
    full = {k: v for k, v in ok.items() if k != "antenna_summary"}
    assert rp.erc_meta(full)["antenna"]["verdicts"] is None


def test_erc_argv_omits_the_antenna_tables():
    assert rp.ERC_ARGV == [
        "erc", "layout/usb_utmi_top.gds", "layout/erc-supply-spec-usb_utmi_top.json",
        "--top", "usb_utmi_top", "--deck", "sky130", "--pdk", "sky130", "--omit-antenna-tables",
    ]


# --------------------------------------------------------------------------
# ERC needs the committed spec and GDS
# --------------------------------------------------------------------------
def test_erc_refuses_without_the_committed_spec_or_gds(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "LAYOUT_DIR", tmp_path)
    monkeypatch.setattr(rp, "ERC_SPEC", tmp_path / "missing.json")
    with pytest.raises(run_flow.StageError, match="ERC supply spec missing"):
        rp.run_erc({}, fake_runner(), klt_cmd=["klt"])
    monkeypatch.setattr(rp, "ERC_SPEC", tmp_path / "spec.json")
    (tmp_path / "spec.json").write_text("{}")
    with pytest.raises(run_flow.StageError, match="not committed yet"):
        rp.run_erc({}, fake_runner(), klt_cmd=["klt"])


# --------------------------------------------------------------------------
# `klt drc` argv comes from the shared builder in run_flow (#549)
# --------------------------------------------------------------------------
def test_committed_drc_template_pinned_argv():
    drc_doc = run_flow.load_json(rp.REQUESTS["drc"])
    assert rp.drc_argv("/g/a.gds") == run_flow.drc_argv(drc_doc, "/g/a.gds") == [
        "drc", "/g/a.gds", "--deck", "sky130", "--engine", "curated", "--top", "usb_utmi_top",
    ]


# --------------------------------------------------------------------------
# PAR / STA / extraction / LVS requests come from the shared resolvers in run_flow (#553, #929)
# --------------------------------------------------------------------------
@pytest.mark.parametrize("corner", CORNERS)
def test_committed_templates_pinned_requests(corner, tmp_path):
    """The bundle is what the gate checks and every stage is handed (issue #914), so it is
    pinned stage by stage against its committed document: an entry resolved from another
    stage's template fails here (issue #1060)."""
    par_doc = run_flow.load_json(FLOW_DIR / "request-par-usb_utmi_top.json")
    sta_doc = run_flow.load_json(FLOW_DIR / "request-sta-usb_utmi_top.json")
    clk_144_doc = run_flow.load_json(FLOW_DIR / "request-sta-clk_144-usb_utmi_top.json")
    clk_utmi_doc = run_flow.load_json(FLOW_DIR / "request-sta-clk_utmi-usb_utmi_top.json")
    cdc_doc = run_flow.load_json(FLOW_DIR / "request-sta-cdc-usb_utmi_top.json")
    extract_doc = run_flow.load_json(FLOW_DIR / "request-extract-usb_utmi_top.json")
    lvs_doc = run_flow.load_json(FLOW_DIR / "request-lvs-usb_utmi_top.json")
    extracted = str(rp.extract_output(tmp_path))

    def session(doc):
        return {**doc, "def": "<PAR def_path under .klt/place-and-route>", "pdk": {**doc["pdk"], "corner": corner}}

    assert rp.resolve_requests(corner, tmp_path) == {
        "place_and_route": {**par_doc, "netlist": str(tmp_path / "usb_utmi_top.v"),
                            "pdk": {**par_doc["pdk"], "corner": corner}},
        "sta": session(sta_doc),
        "sta_clk_144": session(clk_144_doc),
        "sta_clk_utmi": session(clk_utmi_doc),
        "sta_cdc": session(cdc_doc),
        "extract": {**extract_doc, "file": "<PAR gds_path>", "output": extracted},
        "lvs": {**lvs_doc,
                "layout": {**lvs_doc["layout"], "netlist": extracted},
                "reference": {**lvs_doc["reference"], "netlist": "<PAR verilog_path>"}},
    }


def test_every_resolved_sta_session_plans_the_def_placeholder(tmp_path):
    """The DEF to time is chained in as each session launches, not when the request is resolved."""
    requests = rp.resolve_requests("ss_n40C_1v60", tmp_path)
    assert {requests[stage]["def"] for stage in rp.STA_STAGES} == {
        "<PAR def_path under .klt/place-and-route>"}


def test_dry_run_prints_the_extraction_request_and_the_committed_drc_argv(capsys):
    assert rp.main(["--dry-run", "--corners", "tt_025C_1v80"]) == 0
    out = capsys.readouterr().out
    assert "klt extract invocation-extract.json\n" in out
    assert "klt drc <PAR gds_path> --deck sky130 --engine curated --top usb_utmi_top" in out


DRC_ALL_FLAGS = [
    "--engine", "klayout",
    "--top", "x_top",
    "--deck-var", "var_a=1",
    "--deck-var", "var_b=text",
    "--deck-var", "var_c=0.5",
    "--timeout-s", "120",
]


@pytest.mark.parametrize(
    "extract_doc,drc_doc,drc_flags",
    [
        pytest.param(
            {"schema": "klt.extract.request/1", "file": "x.gds", "deck": "sky130", "top": "x_top",
             "output": ".klt/extract/x.gate.spice", "abstract_cells": "sky130_fd_sc_hd__*",
             "abstract_cell_lef": "/pdk/cells.lef", "def_net_names": True,
             "deck_options": {"opt_a": 1, "opt_b": "text", "opt_c": 2.5}, "parasitics": True},
            {"deck": "sky130", "engine": "klayout", "top": "x_top",
             "deck_vars": {"var_a": 1, "var_b": "text", "var_c": 0.5}, "timeout_s": 120},
            DRC_ALL_FLAGS,
            id="every_optional_setting",
        ),
        pytest.param(
            {"file": "x.gds", "output": ".klt/extract/x.gate.spice"},
            {"deck": "sky130"},
            ["--engine", "curated"],
            id="defaults",
        ),
    ],
)
def test_optional_settings_reach_the_plan_the_runner_and_the_saved_invocations(
    tmp_path, monkeypatch, capsys, extract_doc, drc_doc, drc_flags
):
    ep, dp = tmp_path / "request-extract-x.json", tmp_path / "request-drc-x.json"
    ep.write_text(json.dumps(extract_doc))
    dp.write_text(json.dumps(drc_doc))
    monkeypatch.setitem(rp.REQUESTS, "extract", ep)
    monkeypatch.setitem(rp.REQUESTS, "drc", dp)
    work = tmp_path / "w"
    planned_out = work / ".klt" / "extract" / "usb_utmi_top.gate.spice"
    requests = rp.resolve_requests("tt_025C_1v80", work)
    assert requests["extract"] == {
        **extract_doc, "file": "<PAR gds_path>", "output": str(planned_out)}
    commands = preview_commands(capsys)
    assert commands["extract"] == ["extract", "invocation-extract.json"]
    assert commands["drc"] == ["drc", *f"<PAR gds_path> --deck sky130 {' '.join(drc_flags)}".split()]

    calls = []
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(calls=calls))
    assert s["stage_error"] is None and s["gate_findings"] == []
    gds = str((run_flow.REPO_ROOT / "flow" / "build" / "a.gds").resolve())
    drc = ["drc", gds, "--deck", "sky130", *drc_flags]
    assert calls[5] == ["extract", "invocation-extract.json"] and calls[7] == drc
    assert json.loads((work / "invocation-extract.json").read_text()) == {
        **extract_doc, "file": gds, "output": str(planned_out.resolve())}
    assert json.loads((work / "invocation-drc.json").read_text()) == {
        "argv": ["klt", *drc], "klt_from": PINNED_RELEASE}


def test_extract_output_falls_back_to_the_envelope_netlist(tmp_path):
    fallback = tmp_path / "envelope-netlist.spice"
    fallback.write_text("* reported by the envelope\n")
    inner = fake_runner()

    def run(args, cwd, env, klt_cmd=None):
        if args[0] == "extract":
            return {"status": "ok", "netlist_path": str(fallback)}
        return inner(args, cwd, env, klt_cmd)

    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, run)
    assert s["stage_error"] is None
    lvs_req = json.loads((work / "request-lvs.json").read_text())
    assert lvs_req["layout"]["netlist"] == str(fallback)


def preview_commands(capsys):
    """The `klt` argv the one-corner dry run prints for each stage, in printed order."""
    capsys.readouterr()
    assert rp.main(["--dry-run", "--corners", "tt_025C_1v80"]) == 0
    lines = (line.split() for line in capsys.readouterr().out.splitlines())
    return {w[0]: w[2:] for w in lines
            if len(w) > 2 and w[0] in rp.STAGE_ORDER and w[1] == "klt" and w[2] != ":"}


def check_preview_matches_run(work, commands, calls, summary):
    """Every previewed stage ran once, in order, as printed, and was recorded so."""
    assert list(commands) == rp.STAGE_ORDER
    assert len(calls) == len(commands)
    for (stage, cmd), call in zip(commands.items(), calls):
        request_name = rp.REQUEST_NAMES[stage]
        assert call[0] == cmd[0]
        assert (work / request_name).is_file()
        assert summary["files"][stage] == {
            "envelope": rp.REPORT_NAMES[stage], "request": request_name}
        if stage != "drc":
            assert call == cmd == [call[0], request_name]
        else:
            assert json.loads((work / request_name).read_text())["argv"] == ["klt", *call]


def test_preview_and_runner_agree_on_order_and_request_files(tmp_path, capsys):
    work = tmp_path / "w"
    commands = preview_commands(capsys)
    assert [stage for stage, cmd in commands.items() if cmd[0] == "sta"] == list(rp.STA_STAGES)
    calls = []
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(calls=calls))
    assert s["stage_error"] is None and s["gate_findings"] == []
    check_preview_matches_run(work, commands, calls, s)


@pytest.mark.parametrize("stage", rp.STAGE_ORDER)
def test_a_renamed_request_file_reaches_the_preview_the_runner_and_the_summary(
    tmp_path, monkeypatch, capsys, stage
):
    renamed = f"requests/renamed-{stage}.json"
    monkeypatch.setitem(rp.REQUEST_NAMES, stage, renamed)
    work = tmp_path / "w"
    commands = preview_commands(capsys)
    calls = []
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(calls=calls))
    assert s["stage_error"] is None
    check_preview_matches_run(work, commands, calls, s)
    if stage != "drc":
        assert commands[stage][1:] == [renamed]


# --------------------------------------------------------------------------
# supersedes stays within the physical kind
# --------------------------------------------------------------------------
def test_supersedes_only_physical_records(tmp_path):
    records = tmp_path / "records"
    records.mkdir()
    (records / "20261207-062115-bc42d86-tt_025C_1v80.md").write_text(
        "<!-- record-meta\n" + json.dumps({"record_kind": "synthesis-only"}) + "\n-->\n")
    (records / "20261208-000000-abc0000-tt_025C_1v80.md").write_text(
        "<!-- record-meta\n" + json.dumps({"record_kind": "physical"}) + "\n-->\n")
    assert run_flow.latest_record_of_kind(records, "tt_025C_1v80", rp.RECORD_KIND_PHYSICAL) == (
        "20261208-000000-abc0000-tt_025C_1v80")
    assert run_flow.latest_record_of_kind(records, "ss_n40C_1v60", rp.RECORD_KIND_PHYSICAL) is None
    assert run_flow.latest_record_of_kind(records, "tt_025C_1v80", rp.RECORD_KIND_SYNTH_ONLY) == (
        "20261207-062115-bc42d86-tt_025C_1v80")


def _trace_record_reads(monkeypatch):
    reads: list[str] = []
    real = run_flow.read_record_meta

    def traced(path):
        reads.append(path.stem)
        return real(path)

    monkeypatch.setattr(run_flow, "read_record_meta", traced)
    return reads


def test_record_lookup_reads_newest_first_and_stops_at_the_match(tmp_path, monkeypatch):
    def write(stem, text):
        (tmp_path / f"{stem}.md").write_text(text)
        return stem

    def meta(kind):
        return "<!-- record-meta\n" + json.dumps({"record_kind": kind}) + "\n-->\n"

    corner = "tt_025C_1v80"
    older = write(f"20261201-000000-abc0000-{corner}", meta("physical"))
    winner = write(f"20261202-000000-abc0000-{corner}", meta("physical"))
    malformed = write(f"20261203-000000-abc0000-{corner}", "no record-meta header\n")
    wrong_kind = write(f"20261204-000000-abc0000-{corner}", meta("synthesis-only"))
    write("20261205-000000-abc0000-ss_n40C_1v60", meta("physical"))
    reads = _trace_record_reads(monkeypatch)

    assert run_flow.latest_record_with_meta(tmp_path, corner, "physical") == (
        winner, {"record_kind": "physical"})
    assert reads == [wrong_kind, malformed, winner]
    reads.clear()
    assert run_flow.latest_record_with_meta(tmp_path, corner, "no-such-kind") is None
    assert reads == [wrong_kind, malformed, winner, older]
    assert run_flow.latest_record_with_meta(tmp_path / "absent", corner, "physical") is None


def test_record_lookup_takes_the_corner_literally(monkeypatch):
    records = rp.RECORDS_DIR
    assert run_flow.latest_record_of_kind(records, "tt_025C_1v80", "physical") is not None
    reads = _trace_record_reads(monkeypatch)

    assert run_flow.latest_record_with_meta(records, "tt_*", "physical") is None
    assert run_flow.latest_record_of_kind(records, "tt_*", "physical") is None
    assert reads == []


def test_a_stale_standing_def_digest_reads_the_standing_record_once(tmp_path, monkeypatch):
    records = tmp_path / "records"
    records.mkdir()
    stem = f"20261208-000000-abc0000-{rp.LAYOUT_OF_RECORD_CORNER}"
    cited = "sha256:" + "0" * 64
    (records / f"{stem}.md").write_text("<!-- record-meta\n" + json.dumps({
        "record_kind": "physical",
        "provenance": {"artifacts": [
            {"path": run_flow.rel_to_repo(rp.COMMITTED_DEF), "content_hash": cited}]},
    }) + "\n-->\n")
    monkeypatch.setattr(rp, "RECORDS_DIR", records)
    reads = _trace_record_reads(monkeypatch)

    why = rp.timed_def_agreement([], None)
    assert f"{stem} cites {cited} for" in why
    assert reads == [stem]


# --------------------------------------------------------------------------
# Publishing names the netlist place-and-route read
# --------------------------------------------------------------------------
# The one mocked corner a publication run mints: the layout-of-record corner,
# whose build `write_records` commits and whose ERC it takes (decision record
# 0017). The synthesis record it must pin still resolves at the nominal corner.
RECORD_CORNER = rp.LAYOUT_OF_RECORD_CORNER
CLEAN_ERC = {
    "status": "violations", "erc_status": "clean", "erc_finding_count": 0,
    "nets": [{"name": "VPWR", "matched_islands": 1}, {"name": "VGND", "matched_islands": 1}],
    "erc_coverage": {"checked": ["erc.missing_tie:[\"a\"]", "erc.supply_short"],
                     "skipped": [], "inapplicable": []},
    "antenna_tables_omitted": True,
    "gates": [{"gate_id": "g", "net": "n", "antenna_verdict": "violate"}],
    "antenna_summary": {"gates": {"pass": 0, "pass_partial": 2, "violate": 1, "unchecked": 0, "exempt": 0}},
}
OVERRIDE = "klayout-tools==0.5.0+local"
PUBLISH = ["--corners", RECORD_CORNER, "--subset-justification", "one mocked corner"]
SYNTHESIS_RECORD = f"20261217-000000-abcdef0-{rp.NOMINAL_CORNER}"


def sandbox(monkeypatch, tmp_path, runner, erc) -> Path:
    """`rp.main` with nothing real: a temporary source netlist, every output under tmp_path."""
    source = tmp_path / "usb_utmi_top.v"
    source.write_text("module usb_utmi_top(input a); endmodule\n")
    (tmp_path / "layout").mkdir()
    (tmp_path / "erc-spec.json").write_text("{}")
    (tmp_path / "bin").mkdir()
    klt = tmp_path / "bin" / "klt"
    klt.write_text("#!/bin/sh\nexit 1\n")
    klt.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(rp, "NETLIST", source)
    monkeypatch.setattr(rp, "BUILD_ROOT", tmp_path / "build")
    monkeypatch.setattr(rp, "RECORDS_DIR", tmp_path / "records")
    monkeypatch.setattr(rp, "ARTIFACTS_DIR", tmp_path / "artifacts")
    monkeypatch.setattr(rp, "LAYOUT_DIR", tmp_path / "layout")
    monkeypatch.setattr(rp, "ERC_SPEC", tmp_path / "erc-spec.json")
    monkeypatch.setattr(rp, "ERC_REPORT", tmp_path / "layout" / "erc-report.json")
    monkeypatch.setattr(rp.run_flow, "resolve_pdk_root", lambda env: "/pdk")
    monkeypatch.setattr(rp.run_flow, "openroad_version", lambda: None)
    monkeypatch.setattr(rp, "run_corner", functools.partial(rp.run_corner, runner=runner))
    monkeypatch.setattr(rp, "run_erc", erc)
    return source


def refuse_erc(env):
    pytest.fail("ERC ran before the netlist was checked")


def write_synthesis_record(netlist: dict) -> None:
    synthesis = {
        "record_kind": "synthesis-only",
        "stages": {"synthesize": {"netlist": netlist}},
    }
    rp.RECORDS_DIR.mkdir()
    (rp.RECORDS_DIR / f"{SYNTHESIS_RECORD}.md").write_text(
        "<!-- record-meta\n" + json.dumps(synthesis) + "\n-->\n"
    )


def test_publishing_refuses_a_netlist_par_did_not_read_before_writing_evidence(
        tmp_path, monkeypatch, capsys):
    source = sandbox(monkeypatch, tmp_path, regenerating_runner([], tmp_path), refuse_erc)
    assert rp.main(PUBLISH) == 2
    err = capsys.readouterr().err
    assert RECORD_CORNER in err and "re-run" in err
    assert "is not the netlist place-and-route read for" in err
    assert not rp.RECORDS_DIR.exists() and not rp.ARTIFACTS_DIR.exists()
    assert not (rp.LAYOUT_DIR / "usb_utmi_top.gds").exists() and not rp.ERC_REPORT.exists()
    saved = json.loads((rp.BUILD_ROOT / RECORD_CORNER / "summary.json").read_text())["input_netlist_sha256"]
    assert saved != run_flow.sha256_file(source)


@pytest.mark.parametrize(
    ("netlist", "error"),
    [
        pytest.param(None, "no standing synthesis record", id="missing-record"),
        pytest.param({}, "does not pin a netlist digest", id="missing-pin"),
        pytest.param({"sha256": "0" * 64}, "is not the netlist the standing", id="mismatched-pin"),
    ],
)
def test_publishing_requires_a_matching_standing_synthesis_pin(
        tmp_path, monkeypatch, capsys, netlist, error):
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), refuse_erc)
    if netlist is not None:
        write_synthesis_record(netlist)
    assert rp.main(PUBLISH) == 2
    assert error in capsys.readouterr().err
    assert [p.name for p in rp.RECORDS_DIR.glob("*")] == (
        [f"{SYNTHESIS_RECORD}.md"] if netlist is not None else []
    )
    assert not rp.ARTIFACTS_DIR.exists()
    assert list(rp.LAYOUT_DIR.iterdir()) == []
    assert not (rp.BUILD_ROOT / RECORD_CORNER / rp.REPORT_NAMES["erc"]).exists()


@pytest.mark.parametrize("move_source", [False, True], ids=["source-present", "source-moved-in-erc"])
def test_record_netlist_fields_are_the_digest_the_summary_verified(
        tmp_path, monkeypatch, move_source):
    moved = tmp_path / "moved-netlist.v"

    def erc(env, klt_cmd=None):
        if move_source:
            source.rename(moved)
        return CLEAN_ERC

    source = sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), erc)
    digest = run_flow.sha256_file(source)
    synth_pin = digest.removeprefix("sha256:")
    write_synthesis_record({"sha256": synth_pin})
    assert rp.main(PUBLISH) == 0
    if move_source:
        assert not source.exists()
        moved.rename(source)
    summary = json.loads((rp.BUILD_ROOT / RECORD_CORNER / "summary.json").read_text())
    (record,) = (p for p in rp.RECORDS_DIR.glob("*.md") if p.stem != SYNTHESIS_RECORD)
    meta = run_flow.read_record_meta(record)
    assert summary["input_netlist_sha256"] == digest
    netlist = meta["design"]["netlist"]
    assert netlist["sha256"] == digest
    assert netlist["synthesis_record"] == SYNTHESIS_RECORD
    assert netlist["synthesis_record_netlist_sha256"] == synth_pin
    assert [e for e in meta["provenance"]["inputs"] if e["path"] == netlist["path"]] == [
        {"path": netlist["path"], "content_hash": digest}]


def test_each_physical_record_lists_the_rtl_once_and_hashes_what_it_names(tmp_path, monkeypatch):
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), lambda env, klt_cmd=None: CLEAN_ERC)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST).removeprefix("sha256:")})
    committed = sorted((run_flow.REPO_ROOT / "rtl").glob("usb_*.v"))
    # A second listing within one record would see the tree without its last file.
    listings = [committed, committed[:-1]]
    glob = Path.glob
    calls = []

    def changing_glob(self, pattern, *args, **kwargs):
        if self == run_flow.REPO_ROOT / "rtl" and pattern == "usb_*.v":
            calls.append(pattern)
            return iter(listings[min(len(calls), len(listings)) - 1])
        return glob(self, pattern, *args, **kwargs)

    monkeypatch.setattr(Path, "glob", changing_glob)

    def publish() -> dict:
        assert rp.main(PUBLISH) == 0
        (record,) = (p for p in rp.RECORDS_DIR.glob("*.md") if p.stem != SYNTHESIS_RECORD)
        meta = run_flow.read_record_meta(record)
        record.unlink()  # two runs in the same second share a record id
        return meta

    for listed, files in enumerate(listings, start=1):
        meta = publish()
        assert len(calls) == listed
        assert meta["design"]["sources"] == [run_flow.rel_to_repo(p) for p in files]
        hashed = {e["path"]: e["content_hash"] for e in meta["provenance"]["inputs"]}
        assert [hashed.get(s) for s in meta["design"]["sources"]] == [
            run_flow.sha256_file(p) for p in files]


# --------------------------------------------------------------------------
# The record cites the GDS the ERC read
# --------------------------------------------------------------------------
def erc_on_the_staged_gds(rebuild: Path | None = None):
    """An ERC read of the staged layout GDS that reports the digest it read, as `klt erc` does."""
    def erc(env, klt_cmd=None):
        if rebuild is not None:
            rebuild.write_text("rebuilt after the ERC read\n")
        return {**CLEAN_ERC, "provenance": {
            "input": {"content_hash": run_flow.sha256_file(rp.LAYOUT_DIR / "usb_utmi_top.gds")}}}

    return erc


def test_record_cites_the_gds_the_erc_read_however_the_build_gds_moves_after(tmp_path, monkeypatch):
    build_gds = tmp_path / "par" / "a.gds"
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), erc_on_the_staged_gds(build_gds))
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST).removeprefix("sha256:")})
    assert rp.main(PUBLISH) == 0
    staged = rp.LAYOUT_DIR / "usb_utmi_top.gds"
    (record,) = (p for p in rp.RECORDS_DIR.glob("*.md") if p.stem != SYNTHESIS_RECORD)
    meta = run_flow.read_record_meta(record)
    cited = [e for e in meta["provenance"]["artifacts"] if e["path"] == "layout/usb_utmi_top.gds"]
    assert cited == [{"path": "layout/usb_utmi_top.gds", "content_hash": run_flow.sha256_file(staged)}]
    assert meta["stages"]["erc"]["input_content_hash"] == cited[0]["content_hash"]
    assert build_gds.read_text() == "rebuilt after the ERC read\n"
    assert staged.read_text() == "mocked a.gds\n"
    assert sorted(p.name for p in rp.LAYOUT_DIR.iterdir()) == [
        "erc-report.json", "usb_utmi_top.asbuilt.v", "usb_utmi_top.def", "usb_utmi_top.extracted.spice",
        "usb_utmi_top.gds"]


@pytest.mark.parametrize("replace_scratch", [False, True], ids=["unchanged", "replaced-after-gate"])
def test_publishes_the_erc_report_the_gate_evaluated(tmp_path, monkeypatch, replace_scratch):
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), lambda env, klt_cmd=None: CLEAN_ERC)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST)})
    scratch = rp.BUILD_ROOT / RECORD_CORNER / rp.REPORT_NAMES["erc"]
    expected = run_flow.json_bytes(CLEAN_ERC)
    replacement = run_flow.json_bytes({**CLEAN_ERC, "erc_status": "violations", "erc_finding_count": 7})
    evaluate = rp.erc_findings

    def evaluate_then_replace(corner, envelope):
        findings = evaluate(corner, envelope)
        assert scratch.read_bytes() == expected
        if replace_scratch:
            scratch.write_bytes(replacement)
        return findings

    monkeypatch.setattr(rp, "erc_findings", evaluate_then_replace)
    assert rp.main(PUBLISH) == 0
    assert scratch.read_bytes() == (replacement if replace_scratch else expected)
    assert rp.ERC_REPORT.read_bytes() == expected
    meta, _ = published_record()
    assert meta["gate_findings"] == []
    assert meta["stages"]["erc"]["erc_finding_count"] == 0
    assert {"path": run_flow.rel_to_repo(rp.ERC_REPORT),
            "content_hash": f"sha256:{hashlib.sha256(expected).hexdigest()}"} in meta["provenance"]["artifacts"]


@pytest.mark.parametrize("existing_layout", [False, True], ids=["first-run", "existing-layout"])
def test_failed_erc_preserves_published_layout(tmp_path, monkeypatch, capsys, existing_layout):
    def fail_erc(env, klt_cmd):
        assert gds.read_text() == "mocked a.gds\n"
        raise run_flow.StageError("ERC runner failed")

    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), fail_erc)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST)})
    gds = rp.LAYOUT_DIR / "usb_utmi_top.gds"
    if existing_layout:
        gds.write_text("previous layout\n")
        rp.ERC_REPORT.write_text("previous ERC report\n")

    assert rp.main(PUBLISH) == 2
    assert "ERC runner failed" in capsys.readouterr().err
    assert list(rp.RECORDS_DIR.iterdir()) == [rp.RECORDS_DIR / f"{SYNTHESIS_RECORD}.md"]
    assert not rp.ARTIFACTS_DIR.exists()
    if existing_layout:
        assert set(rp.LAYOUT_DIR.iterdir()) == {gds, rp.ERC_REPORT}
        assert gds.read_text() == "previous layout\n"
        assert rp.ERC_REPORT.read_text() == "previous ERC report\n"
    else:
        assert not list(rp.LAYOUT_DIR.iterdir())


def refuse_stale_erc(env):
    pytest.fail("ERC read a layout file no summary named")


def test_publishing_refuses_a_nominal_summary_that_names_no_gds_source(
        tmp_path, monkeypatch, capsys):
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), refuse_stale_erc)
    old = rp.LAYOUT_DIR / "usb_utmi_top.gds"
    old.write_text("an older layout, from a run no summary names\n")
    run = rp.run_corner

    def sourceless(corner, work, env, **kwargs):
        summary = run(corner, work, env, **kwargs)
        del summary["paths"]["gds"]
        run_flow.write_json(work / "summary.json", summary)
        return summary

    monkeypatch.setattr(rp, "run_corner", sourceless)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST).removeprefix("sha256:")})
    assert rp.main(PUBLISH) == 2
    assert "names no routed GDS" in capsys.readouterr().err
    assert list(rp.LAYOUT_DIR.iterdir()) == [old]
    assert old.read_text() == "an older layout, from a run no summary names\n"
    assert [p.name for p in rp.RECORDS_DIR.glob("*")] == [f"{SYNTHESIS_RECORD}.md"]
    assert not rp.ARTIFACTS_DIR.exists() and not rp.ERC_REPORT.exists()
    assert not (rp.BUILD_ROOT / RECORD_CORNER / rp.REPORT_NAMES["erc"]).exists()


# --------------------------------------------------------------------------
# The record quotes the constraints of the STA request it archives (issue #932)
# --------------------------------------------------------------------------
def published_record() -> tuple[dict, Path]:
    """The one physical record a mocked publication minted, and its artifacts directory."""
    (record,) = (p for p in rp.RECORDS_DIR.glob("*.md") if p.stem != SYNTHESIS_RECORD)
    return run_flow.read_record_meta(record), rp.ARTIFACTS_DIR / record.stem


def test_record_quotes_the_archived_sta_request_not_a_template_edited_since(tmp_path, monkeypatch):
    """A gating template edited during place-and-route reaches no stage, archive or record."""
    copy = template_copy(monkeypatch, tmp_path, "sta")
    name = rp.REQUEST_NAMES["sta"]
    handed = []
    inner = fake_runner(par_outputs(tmp_path))

    def run(args, cwd, env, klt_cmd=None):
        if args[0] == "place-and-route":
            drift(copy, "sta")
        elif args == ["sta", name]:
            handed.append(json.loads((Path(cwd) / name).read_text()))
        return inner(args, cwd, env, klt_cmd)

    sandbox(monkeypatch, tmp_path, run, lambda env, klt_cmd=None: CLEAN_ERC)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST).removeprefix("sha256:")})
    assert rp.main(PUBLISH) == 0
    meta, artifacts = published_record()
    (request,) = handed
    archived = json.loads((artifacts / name).read_text())
    assert archived == request
    assert meta["stages"]["sta"]["constraints"] == archived["constraints"] == {
        "clocks": rp.CLOCK_DOMAINS, "clock_groups": rp.CLOCK_GROUPS}
    # The template now declares one clock; the record never opened it again.
    assert json.loads(copy.read_text())["constraints"] == ONE_CLOCK


@pytest.mark.parametrize("stage", ["sta", "drc"])
@pytest.mark.parametrize("change", ["replaced", "malformed", "deleted"])
def test_publishes_inputs_as_launched(tmp_path, monkeypatch, stage, change):
    launched = {}
    inner = fake_runner(par_outputs(tmp_path))

    def runner(args, cwd, env, klt_cmd=None):
        if args != ["sta", rp.REQUEST_NAMES["sta"]] and args[0] != "drc":
            return inner(args, cwd, env, klt_cmd)
        key = args[0]
        path = cwd / rp.REQUEST_NAMES[key]
        launched[key] = path.read_bytes()
        if key == "drc":
            assert json.loads(launched[key]) == {"argv": ["klt", *args], "klt_from": klt_cmd[2]}
        result = inner(args, cwd, env, klt_cmd)
        if key == stage:
            if change == "deleted":
                path.unlink()
            elif change == "malformed":
                path.write_bytes(b"{")
            else:
                fields = {"constraints": ONE_CLOCK} if key == "sta" else {"klt_from": "another-runner"}
                run_flow.write_json(path, {**json.loads(launched[key]), **fields})
        return result

    sandbox(monkeypatch, tmp_path, runner, lambda env, klt_cmd=None: CLEAN_ERC)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST)})
    assert rp.main(PUBLISH + ["--drc-klt-from", OVERRIDE]) == 0
    meta, artifacts = published_record()
    for key in ("sta", "drc"):
        archived = artifacts / rp.REQUEST_NAMES[key]
        assert archived.read_bytes() == launched[key]
        digest = f"sha256:{hashlib.sha256(launched[key]).hexdigest()}"
        assert {"path": run_flow.rel_to_repo(archived), "content_hash": digest} in meta["provenance"]["artifacts"]
    assert meta["stages"]["sta"]["constraints"] == json.loads(launched["sta"])["constraints"] == {
        "clocks": rp.CLOCK_DOMAINS, "clock_groups": rp.CLOCK_GROUPS}
    assert meta["stages"]["drc"]["deck"]["runner"] == json.loads(launched["drc"])["klt_from"] == OVERRIDE


@pytest.mark.parametrize("stage", ["sta", "drc"])
def test_missing_retained_input_in_later_corner_stops_publication(tmp_path, monkeypatch, capsys, stage):
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)),
            lambda env, klt_cmd=None: pytest.fail("ERC ran before all corner inputs were checked"))
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST)})
    other = next(c for c in CORNERS if c != RECORD_CORNER)
    standing_gds = rp.LAYOUT_DIR / "usb_utmi_top.gds"
    standing_gds.write_bytes(b"standing layout")
    run = rp.run_corner

    def drop_input(corner, work, env, **kwargs):
        summary = run(corner, work, env, **kwargs)
        assert summary["stage_error"] is None
        if corner == other:
            reports = kwargs["reports"]
            reports[stage] = reports[stage]._replace(stage_input=None)
        return summary

    monkeypatch.setattr(rp, "run_corner", drop_input)
    assert rp.main(["--corners", f"{RECORD_CORNER},{other}", "--subset-justification", "mocked corners"]) == 2
    error = capsys.readouterr().err
    assert other in error and rp.REQUEST_NAMES[stage] in error
    assert standing_gds.read_bytes() == b"standing layout"
    assert list(rp.LAYOUT_DIR.iterdir()) == [standing_gds]
    assert not rp.ARTIFACTS_DIR.exists()
    assert list(rp.RECORDS_DIR.iterdir()) == [rp.RECORDS_DIR / f"{SYNTHESIS_RECORD}.md"]


# --------------------------------------------------------------------------
# A record is built from the envelopes the gates read, not from the scratch files
# --------------------------------------------------------------------------
# What the mocked DRC replacement leaves in the work directory: seven
# violations where the gate read a clean run.
SEVEN_VIOLATIONS = {"status": "violations", "violation_count": 7,
                    "provenance": {"deck": {"content_hash": PINNED}}}


def drc_report_at_erc(original: list[bytes], replacement: dict | None = None):
    """An ERC read that notes the work directory's DRC report and may replace it.

    The publisher runs after the corners, in the process that ran them; the
    ERC read is the step between a corner's stages and its record.
    """
    def erc(env, klt_cmd=None):
        source = rp.BUILD_ROOT / RECORD_CORNER / rp.REPORT_NAMES["drc"]
        original.append(source.read_bytes())
        if replacement is not None:
            source.write_text(json.dumps(replacement, indent=2) + "\n")
        return CLEAN_ERC

    return erc


@pytest.mark.parametrize("replacement", [None, SEVEN_VIOLATIONS], ids=["unchanged", "replaced-during-erc"])
def test_the_record_freezes_the_drc_report_the_gate_read(tmp_path, monkeypatch, replacement):
    """The verdict, the archived bytes and the digest are the run's, whatever the scratch file says."""
    original: list[bytes] = []
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), drc_report_at_erc(original, replacement))
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST).removeprefix("sha256:")})
    assert rp.main(PUBLISH) == 0
    meta, artifacts = published_record()
    (frozen,) = original
    clean = {"status": "clean", "violation_count": 0, "provenance": {"deck": {"content_hash": PINNED}}}
    assert json.loads(frozen) == clean
    name = rp.REPORT_NAMES["drc"]
    assert (artifacts / name).read_bytes() == frozen
    assert {"path": run_flow.rel_to_repo(artifacts / name),
            "content_hash": f"sha256:{hashlib.sha256(frozen).hexdigest()}"} in meta["provenance"]["artifacts"]
    assert meta["stages"]["drc"]["status"] == "clean"
    assert meta["stages"]["drc"]["violation_count"] == 0
    assert meta["gate_findings"] == []
    record = rp.RECORDS_DIR / f"{meta['record_id']}.md"
    assert "## DRC — verdict: **CLEAN** (0 violations)" in record.read_text()
    pinned = run_flow.load_json(rp.FLOW_DIR / "drc-deck-coverage.json")["known_gaps"]
    assert meta["stages"]["drc"]["deck"]["known_coverage_gaps"] == [
        {key: gap[key] for key in ("id", "kind", "summary")} for gap in pinned
    ]
    scratch = rp.BUILD_ROOT / RECORD_CORNER / name
    assert json.loads(scratch.read_text()) == (clean if replacement is None else SEVEN_VIOLATIONS)


def test_archive_pins_match_files_in_order_and_only_copied_requests_are_reread(tmp_path, monkeypatch):
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), lambda env, klt_cmd=None: CLEAN_ERC)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST).removeprefix("sha256:")})
    archive_reads = []
    real_open = Path.open

    def track_reads(path, mode="r", *args, **kwargs):
        if mode.startswith("r") and path.is_relative_to(rp.ARTIFACTS_DIR):
            archive_reads.append(path.name)
        return real_open(path, mode, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", track_reads)
        assert rp.main(PUBLISH) == 0

    assert sorted(archive_reads) == sorted(
        rp.REQUEST_NAMES[stage] for stage in rp.STAGE_ORDER if stage not in ("sta", "drc"))
    meta, artifacts = published_record()
    work = rp.BUILD_ROOT / RECORD_CORNER
    archived = sorted(artifacts.iterdir())
    assert [p.name for p in archived] == sorted(
        name for stage in rp.STAGE_ORDER for name in (rp.REPORT_NAMES[stage], rp.REQUEST_NAMES[stage]))
    assert meta["provenance"]["artifacts"] == [
        {"path": run_flow.rel_to_repo(p), "content_hash": run_flow.sha256_file(p)} for p in [*archived, rp.ERC_REPORT]
    ] + [
        {"path": rel, "content_hash": run_flow.sha256_file(rp.LAYOUT_DIR / Path(rel).name)}
        for rel in rp.LAYOUT_OF_RECORD_PATHS.values()
    ]
    for path in archived:
        assert path.read_bytes() == (work / path.name).read_bytes(), path.name
    for stage in rp.STAGE_ORDER:
        name = rp.REPORT_NAMES[stage]
        scratch = (work / name).read_bytes()
        envelope = json.loads(scratch)
        assert scratch == (json.dumps(envelope, indent=2) + "\n").encode("utf-8"), stage
        if "status" in envelope:
            assert meta["stages"][stage]["status"] == envelope["status"], stage


def test_a_copied_request_deleted_during_the_erc_read_stops_publication(tmp_path, monkeypatch):
    """A stage request that cannot be archived leaves the corner without a record."""
    name = rp.REQUEST_NAMES["lvs"]

    def erc_deleting_the_lvs_request(env, klt_cmd=None):
        (rp.BUILD_ROOT / RECORD_CORNER / name).unlink()
        return CLEAN_ERC

    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), erc_deleting_the_lvs_request)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST)})
    with pytest.raises(FileNotFoundError) as raised:
        rp.main(PUBLISH)
    assert Path(raised.value.filename) == rp.BUILD_ROOT / RECORD_CORNER / name
    assert list(rp.RECORDS_DIR.iterdir()) == [rp.RECORDS_DIR / f"{SYNTHESIS_RECORD}.md"]


def test_a_stage_report_is_serialized_once_into_the_scratch_file_and_the_kept_copy(tmp_path):
    envelope = {"status": "clean", "violation_count": 0, "rule_counts": {"x.1": [1, 2]}, "note": "µm – é",
                "provenance": {"deck": {"content_hash": PINNED}}}
    runner = fake_runner({**par_outputs(tmp_path), "drc": envelope})
    reference = tmp_path / "reference.json"
    run_flow.write_json(reference, envelope)
    kept: dict[str, rp.StageReport] = {}
    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, runner, reports=kept)
    assert s["stage_error"] is None and list(kept) == rp.STAGE_ORDER
    assert kept["drc"].contents == reference.read_bytes()
    assert {stage for stage, report in kept.items() if report.stage_input is not None} == {"sta", "drc"}

    def scratch_reports(work: Path) -> list[bytes]:
        return [(work / rp.REPORT_NAMES[stage]).read_bytes() for stage in rp.STAGE_ORDER]

    assert [report.contents for report in kept.values()] == scratch_reports(work)
    assert [json.loads(report.contents) for report in kept.values()] == [
        report.envelope for report in kept.values()]
    # A run that keeps nothing writes the same scratch reports.
    work_only = tmp_path / "w2"
    rp.run_corner("tt_025C_1v80", work_only, {}, runner)
    assert scratch_reports(work_only) == scratch_reports(work)


def test_an_inspection_run_keeps_only_the_scratch_files(tmp_path, monkeypatch):
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)), refuse_erc)
    kept = {}
    run = rp.run_corner

    def run_showing_what_is_kept(corner, work, env, **kwargs):
        kept[corner] = kwargs.get("reports")
        return run(corner, work, env, **kwargs)

    monkeypatch.setattr(rp, "run_corner", run_showing_what_is_kept)
    assert rp.main(["--corners", RECORD_CORNER, "--no-record"]) == 0
    assert kept == {RECORD_CORNER: None}
    for stage in rp.STAGE_ORDER:
        assert (rp.BUILD_ROOT / RECORD_CORNER / rp.REPORT_NAMES[stage]).is_file()
        assert (rp.BUILD_ROOT / RECORD_CORNER / rp.REQUEST_NAMES[stage]).is_file()


def physical_publish_sandbox(monkeypatch, tmp_path) -> None:
    """A mocked physical sweep with a standing synthesis record."""
    source = sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path)),
                     lambda env, klt_cmd=None: dict(CLEAN_ERC))
    write_synthesis_record({"sha256": run_flow.sha256_file(source)})


OTHER_CORNER = "tt_025C_1v80"
PUBLISH_TWO = ["--corners", f"{OTHER_CORNER},{RECORD_CORNER}", "--subset-justification", "mocked corners"]


def count_manifest_rebuilds(monkeypatch) -> list[Path]:
    rebuilt: list[Path] = []
    rebuild = run_flow.rebuild_manifest

    def counting(records_dir):
        rebuilt.append(records_dir)
        rebuild(records_dir)

    monkeypatch.setattr(rp.run_flow, "rebuild_manifest", counting)
    return rebuilt


def assert_manifest_registers_every_record_present() -> None:
    lines = (rp.RECORDS_DIR / "MANIFEST.sha256").read_text().splitlines()
    assert [line for line in lines if not line.startswith("#")] == [
        f"{run_flow.sha256_file(p)}  {p.name}" for p in sorted(rp.RECORDS_DIR.glob("*.md"))]


def test_each_corner_s_reports_are_released_once_its_record_is_written(tmp_path, monkeypatch, capsys):
    """Two corners publish from the process that ran them; neither set of reports outlives its record."""
    physical_publish_sandbox(monkeypatch, tmp_path)
    rebuilt = count_manifest_rebuilds(monkeypatch)
    other = OTHER_CORNER
    kept, stages = {}, {}
    run = rp.run_corner

    def run_showing_what_is_kept(corner, work, env, **kwargs):
        summary = run(corner, work, env, **kwargs)
        kept[corner] = kwargs.get("reports")
        stages[corner] = list(kept[corner]) if kept[corner] is not None else None
        return summary

    monkeypatch.setattr(rp, "run_corner", run_showing_what_is_kept)
    code = rp.main(PUBLISH_TWO)
    assert code == 0, capsys.readouterr().err
    assert rebuilt == [rp.RECORDS_DIR]
    assert_manifest_registers_every_record_present()
    assert stages == {RECORD_CORNER: rp.STAGE_ORDER, other: rp.STAGE_ORDER}
    assert kept == {RECORD_CORNER: {}, other: {}}
    records = {m["corner"]: p for p in rp.RECORDS_DIR.glob("*.md")
               for m in [run_flow.read_record_meta(p)] if m.get("record_kind") == rp.RECORD_KIND_PHYSICAL}
    assert set(records) == {RECORD_CORNER, other}
    for corner, record in records.items():
        names = [rp.REPORT_NAMES[stage] for stage in rp.STAGE_ORDER]
        for name in [*names, rp.REQUEST_NAMES["sta"], rp.REQUEST_NAMES["drc"]]:
            assert (rp.ARTIFACTS_DIR / record.stem / name).read_bytes() == (
                rp.BUILD_ROOT / corner / name).read_bytes(), (corner, name)


def test_a_partial_record_is_removed_to_make_space_for_the_manifest(tmp_path, monkeypatch):
    physical_publish_sandbox(monkeypatch, tmp_path)
    run_flow.rebuild_manifest(rp.RECORDS_DIR)
    manifest = rp.RECORDS_DIR / "MANIFEST.sha256"
    rebuilt = count_manifest_rebuilds(monkeypatch)
    write_text = Path.write_text
    free_bytes_after_first_publish = 4096

    def write_with_limited_space(path, data, *args, **kwargs):
        if path.is_relative_to(rp.RECORDS_DIR) and OTHER_CORNER in path.name:
            contents = data.encode("utf-8")
            assert len(contents) > free_bytes_after_first_publish
            path.write_bytes(contents[:free_bytes_after_first_publish])
            raise OSError(errno.ENOSPC, "staging write ran out of space")
        if path == manifest:
            occupied = sum(p.stat().st_size for p in rp.RECORDS_DIR.rglob("*.tmp"))
            available = free_bytes_after_first_publish - occupied
            if len(data.encode("utf-8")) - path.stat().st_size > available:
                raise OSError(errno.ENOSPC, "manifest rewrite ran out of space")
        return write_text(path, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", write_with_limited_space)
    with pytest.raises(OSError, match="staging write ran out of space") as exc:
        rp.main(PUBLISH_TWO)

    assert exc.value.errno == errno.ENOSPC
    assert rebuilt == [rp.RECORDS_DIR]
    assert_manifest_registers_every_record_present()
    record, = rp.RECORDS_DIR.glob(f"*-{RECORD_CORNER}.md")
    assert set(rp.RECORDS_DIR.iterdir()) == {manifest, record, rp.RECORDS_DIR / f"{SYNTHESIS_RECORD}.md"}


def test_sigint_during_the_manifest_scan_defers_until_all_corners_are_registered(tmp_path, monkeypatch):
    physical_publish_sandbox(monkeypatch, tmp_path)
    run_flow.rebuild_manifest(rp.RECORDS_DIR)
    rebuilt = count_manifest_rebuilds(monkeypatch)
    sha256_file = run_flow.sha256_file
    sent = False

    def interrupt_first_manifest_digest(path):
        nonlocal sent
        if rebuilt and not sent:
            assert path.parent == rp.RECORDS_DIR
            sent = True
            os.kill(os.getpid(), signal.SIGINT)
        return sha256_file(path)

    monkeypatch.setattr(run_flow, "sha256_file", interrupt_first_manifest_digest)
    with pytest.raises(KeyboardInterrupt):
        rp.main([])

    assert sent
    assert rebuilt == [rp.RECORDS_DIR]
    records = [run_flow.read_record_meta(p) for p in rp.RECORDS_DIR.glob("*.md") if p.stem != SYNTHESIS_RECORD]
    assert sorted(record["corner"] for record in records) == sorted(CORNERS)
    assert_manifest_registers_every_record_present()


@pytest.mark.parametrize("renamed", [False, True], ids=["before-rename", "after-rename"])
def test_interrupt_at_first_record_rename(tmp_path, monkeypatch, renamed):
    physical_publish_sandbox(monkeypatch, tmp_path)
    run_flow.rebuild_manifest(rp.RECORDS_DIR)
    manifest = rp.RECORDS_DIR / "MANIFEST.sha256"
    original = manifest.read_bytes()
    existing = set(rp.RECORDS_DIR.iterdir())
    rebuilt = count_manifest_rebuilds(monkeypatch)
    replace = Path.replace

    def interrupt(staged, target):
        if target.parent == rp.RECORDS_DIR:
            if renamed:
                replace(staged, target)
            raise KeyboardInterrupt
        return replace(staged, target)

    monkeypatch.setattr(Path, "replace", interrupt)
    with pytest.raises(KeyboardInterrupt):
        rp.main(PUBLISH_TWO)

    if renamed:
        record, = set(rp.RECORDS_DIR.iterdir()) - existing
        assert record.name.endswith(f"-{RECORD_CORNER}.md")
        assert rebuilt == [rp.RECORDS_DIR]
        assert_manifest_registers_every_record_present()
    else:
        assert set(rp.RECORDS_DIR.iterdir()) == existing
        assert rebuilt == []
        assert manifest.read_bytes() == original


def test_publishers_with_the_same_record_id_stage_independently(tmp_path, monkeypatch):
    physical_publish_sandbox(monkeypatch, tmp_path)

    class FixedDatetime(rp.dt.datetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, 12, 30, tzinfo=tz)

    monkeypatch.setattr(rp.dt, "datetime", FixedDatetime)
    rebuilt = count_manifest_rebuilds(monkeypatch)
    replace = Path.replace
    write_text = Path.write_text

    def overlap(staged, target):
        if target.parent != rp.RECORDS_DIR:
            return replace(staged, target)
        complete = staged.read_bytes()

        def fail_partway(path, data, *args, **kwargs):
            if path.is_relative_to(rp.RECORDS_DIR) and RECORD_CORNER in path.name:
                write_text(path, data[:96], *args, **kwargs)
                # Resume the waiting publisher's rename during the partial write.
                replace(staged, target)
                raise OSError("disk full")
            return write_text(path, data, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(Path, "write_text", fail_partway)
            with pytest.raises(OSError, match="disk full"):
                rp.main(PUBLISH)
        assert target.read_bytes() == complete
        return target

    monkeypatch.setattr(Path, "replace", overlap)
    assert rp.main(PUBLISH) == 0
    assert rebuilt == [rp.RECORDS_DIR]
    assert_manifest_registers_every_record_present()


# --------------------------------------------------------------------------
# The ERC read's klt is --erc-klt-from's, and the read's alone (issue #954)
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "options,requirement",
    [
        pytest.param([], "klayout-tools==0.10.12", id="default"),
        pytest.param(["--erc-klt-from", "klayout-tools==0.10.11"], "klayout-tools==0.10.11", id="override"),
    ],
)
def test_erc_klt_from_reaches_the_erc_read_alone(tmp_path, monkeypatch, capsys, options, requirement):
    """ERC and DRC use independent releases while the layout stages use PATH."""
    erc_cmds: list = []

    def erc(env, klt_cmd=None):
        erc_cmds.append(klt_cmd)
        return CLEAN_ERC

    stage_cmds: list = []
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path), klt_cmds=stage_cmds), erc)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST)})
    assert rp.main(PUBLISH + options) == 0
    assert erc_cmds == [["uvx", "--from", requirement, "klt"]]
    assert stage_cmds.count(None) == len(stage_cmds) - 1  # every stage but DRC
    assert stage_cmds[-1] == ["uvx", "--from", "klayout-tools==0.5.0", "klt"]

    assert rp.main(PUBLISH + options + ["--dry-run"]) == 0
    assert f"uvx --from {requirement} klt {' '.join(rp.ERC_ARGV)}" in capsys.readouterr().out


@pytest.mark.parametrize("override", [None, "", OVERRIDE, f"  {OVERRIDE}  "],
                         ids=["default", "empty", "override", "padded"])
def test_drc_requirement_in_command_invocation_and_record(tmp_path, monkeypatch, override):
    klt_cmds = []
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path), klt_cmds=klt_cmds),
            lambda env, klt_cmd=None: CLEAN_ERC)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST)})
    options = ["--drc-klt-from", override] if override is not None else []
    assert rp.main(PUBLISH + options) == 0

    requirement = override or PINNED_RELEASE
    assert klt_cmds[-1] == ["uvx", "--from", requirement, "klt"]
    invocation = rp.BUILD_ROOT / RECORD_CORNER / rp.REQUEST_NAMES["drc"]
    assert run_flow.load_json(invocation)["klt_from"] == requirement.strip()
    (record,) = (p for p in rp.RECORDS_DIR.glob("*.md") if p.stem != SYNTHESIS_RECORD)
    assert run_flow.read_record_meta(record)["stages"]["drc"]["deck"]["runner"] == requirement.strip()


def test_whitespace_only_override_stops_before_drc_or_publication(tmp_path, monkeypatch):
    calls = []
    sandbox(monkeypatch, tmp_path, fake_runner(par_outputs(tmp_path), calls=calls),
            lambda env, klt_cmd=None: CLEAN_ERC)
    write_synthesis_record({"sha256": run_flow.sha256_file(rp.NETLIST)})
    assert rp.main(PUBLISH + ["--drc-klt-from", "  "]) == 2
    work = rp.BUILD_ROOT / RECORD_CORNER
    assert run_flow.load_json(work / "summary.json")["failed_stage"] == "drc"
    assert all(call[0] != "drc" for call in calls)
    assert not (work / rp.REQUEST_NAMES["drc"]).exists()
    assert list(rp.RECORDS_DIR.iterdir()) == [rp.RECORDS_DIR / f"{SYNTHESIS_RECORD}.md"]


# --------------------------------------------------------------------------
# One DEF, six verdicts (decision record 0017, issue #902)
# --------------------------------------------------------------------------
def test_two_corners_two_jobs():
    """The nominal corner is the synthesis corner; the layout of record is another build."""
    assert rp.NOMINAL_CORNER == "tt_025C_1v80"
    assert rp.LAYOUT_OF_RECORD_CORNER == "ss_n40C_1v60"
    assert (rp.LAYOUT_DIR / "usb_utmi_top.def") == rp.COMMITTED_DEF


def test_the_layout_of_record_corner_runs_first():
    order = rp.run_order(["tt_025C_1v80", "ff_100C_1v95", "ss_n40C_1v60", "ss_100C_1v60"])
    assert order == ["ss_n40C_1v60", "tt_025C_1v80", "ff_100C_1v95", "ss_100C_1v60"]
    assert rp.run_order([rp.LAYOUT_OF_RECORD_CORNER]) == [rp.LAYOUT_OF_RECORD_CORNER]


def test_every_sta_session_reads_the_staged_layout_of_record_def(tmp_path):
    """A corner that is not the layout of record times a verified copy of the layout of record."""
    source = tmp_path / "lor" / "usb_utmi_top.def"
    source.parent.mkdir()
    source.write_text("VERSION 5.8 ;\n")
    calls = []
    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(calls=calls), timed_def=source)
    assert s["stage_error"] is None and s["gate_findings"] == []
    staged = work / rp.TIMED_DEF_DIR / "usb_utmi_top.def"
    assert staged.read_bytes() == source.read_bytes()
    for name in ("request-sta.json", "request-sta-clk_144.json", "request-sta-clk_utmi.json",
                 "request-sta-cdc.json"):
        assert json.loads((work / name).read_text())["def"] == str(staged)
    # The rebuild's own DEF still feeds nothing the timing verdict reads.
    assert s["paths"]["def"] == str(work / "a.def")
    assert s["timed_def"] == {
        "path": run_flow.rel_to_repo(staged), "sha256": run_flow.sha256_file(source),
        "source": "the ss_n40C_1v60 corner's build of this run", "layout_of_record": False,
    }


def test_the_layout_of_record_corner_times_its_own_build(tmp_path):
    calls = []
    work = tmp_path / "w"
    s = rp.run_corner(rp.LAYOUT_OF_RECORD_CORNER, work, {}, fake_runner(calls=calls))
    assert s["stage_error"] is None
    assert s["timed_def"]["sha256"] == run_flow.sha256_file(work / "a.def")
    assert s["timed_def"]["layout_of_record"] is True
    assert json.loads((work / "request-sta.json").read_text())["def"] == str(work / "a.def")
    assert not (work / rp.TIMED_DEF_DIR).exists()


def test_a_missing_layout_of_record_def_fails_before_any_stage_runs(tmp_path):
    calls = []
    work = tmp_path / "w"
    s = rp.run_corner("tt_025C_1v80", work, {}, fake_runner(calls=calls),
                      timed_def=tmp_path / "nowhere.def")
    assert s["failed_stage"] == "timed_def" and "run the ss_n40C_1v60 corner first" in s["stage_error"]
    assert calls == [] and all(v == "not_run" for v in s["stage_status"].values())
    assert s["timed_def"]["sha256"] is None


def sweep(tmp_path, monkeypatch, runner, corners: list[str]) -> int:
    """An inspection run of `corners` through `rp.main`, which may not read a summary back."""
    sandbox(monkeypatch, tmp_path, runner, refuse_erc)
    reject_summary_reads(monkeypatch)
    return rp.main(["--corners", ",".join(corners), "--no-record"])


def sta_defs(corner: str) -> set[str]:
    """The DEF each of `corner`'s STA requests named."""
    work = rp.BUILD_ROOT / corner
    return {json.loads((work / rp.REQUEST_NAMES[stage]).read_text())["def"] for stage in rp.STA_STAGES}


def test_a_full_sweep_hands_the_built_def_to_the_other_corners(tmp_path, monkeypatch, capsys):
    outputs = par_outputs(tmp_path)
    assert sweep(tmp_path, monkeypatch, fake_runner(outputs), CORNERS) == 0, capsys.readouterr().err
    built = Path(outputs["place-and-route"]["def_path"])
    assert sta_defs(rp.LAYOUT_OF_RECORD_CORNER) == {str(built)}
    for corner in CORNERS:
        if corner != rp.LAYOUT_OF_RECORD_CORNER:
            staged = rp.BUILD_ROOT / corner / rp.TIMED_DEF_DIR / built.name
            assert sta_defs(corner) == {str(staged)}
            assert staged.read_bytes() == built.read_bytes()


def test_a_sweep_without_the_layout_of_record_corner_times_the_committed_def(
        tmp_path, monkeypatch, capsys):
    committed = tmp_path / "committed.def"
    committed.write_text("committed def\n")
    monkeypatch.setattr(rp, "COMMITTED_DEF", committed)
    corner = "tt_025C_1v80"
    code = sweep(tmp_path, monkeypatch, fake_runner(par_outputs(tmp_path)), [corner])
    assert code == 0, capsys.readouterr().err
    staged = rp.BUILD_ROOT / corner / rp.TIMED_DEF_DIR / committed.name
    assert sta_defs(corner) == {str(staged)}
    assert staged.read_bytes() == committed.read_bytes()


def test_a_build_that_returns_no_def_stops_the_sweep(tmp_path, monkeypatch, capsys):
    calls = []
    runner = fake_runner(fail_at="place-and-route", calls=calls)
    assert sweep(tmp_path, monkeypatch, runner, CORNERS) == 2
    assert f"no routed DEF from the {rp.LAYOUT_OF_RECORD_CORNER} corner" in capsys.readouterr().err
    assert [call[0] for call in calls] == ["place-and-route"]
    assert [p.name for p in rp.BUILD_ROOT.iterdir()] == [rp.LAYOUT_OF_RECORD_CORNER]


def summaries(tmp_path: Path, digests: dict[str, str | None]) -> list[dict]:
    (tmp_path / "lor").mkdir(exist_ok=True)
    (tmp_path / "lor" / "usb_utmi_top.def").write_text("def\n")
    return [
        {"corner": corner, "timed_def": {"sha256": digest},
         "paths": {"def": str(tmp_path / "lor" / "usb_utmi_top.def")} if corner == rp.LAYOUT_OF_RECORD_CORNER else "/x/a.def"}
        for corner, digest in digests.items()
    ]


def test_publishing_refuses_a_run_whose_corners_timed_different_defs(tmp_path):
    summaries(tmp_path, {})
    digest = run_flow.sha256_file(tmp_path / "lor" / "usb_utmi_top.def")
    good = summaries(tmp_path, {"ss_n40C_1v60": digest, "tt_025C_1v80": digest, "ff_100C_1v95": digest})
    assert rp.timed_def_agreement(good, good[0]) is None
    bad = summaries(tmp_path, {"ss_n40C_1v60": digest, "tt_025C_1v80": digest, "ff_100C_1v95": "sha256:other"})
    problem = rp.timed_def_agreement(bad, bad[0])
    assert problem and problem.startswith("ff_100C_1v95 timed a DEF other than the layout of record")


def test_publishing_without_the_layout_of_record_corner_binds_to_the_committed_def(tmp_path, monkeypatch):
    """A run that leaves that corner out times layout/usb_utmi_top.def, and the standing record must still cite it."""
    committed = tmp_path / "layout" / "usb_utmi_top.def"
    committed.parent.mkdir()
    committed.write_text("def\n")
    monkeypatch.setattr(rp, "COMMITTED_DEF", committed)
    monkeypatch.setattr(rp, "RECORDS_DIR", tmp_path / "records")
    digest = run_flow.sha256_file(committed)
    others = summaries(tmp_path, {"tt_025C_1v80": digest, "ff_100C_1v95": digest})
    assert "cites None" in rp.timed_def_agreement(others, None)
    rp.RECORDS_DIR.mkdir()
    (rp.RECORDS_DIR / "20990101-000000-abcdef0-ss_n40C_1v60.md").write_text(
        "<!-- record-meta\n" + json.dumps({"record_kind": "physical", "provenance": {"artifacts": [
            {"path": run_flow.rel_to_repo(committed), "content_hash": digest}]}}) + "\n-->\n"
    )
    assert rp.timed_def_agreement(others, None) is None
    committed.write_text("a new def\n")
    problem = rp.timed_def_agreement(others, None)
    assert problem and "run the ss_n40C_1v60 corner first" in problem
    assert not committed.is_file() or rp.COMMITTED_DEF == committed
    (tmp_path / "layout" / "usb_utmi_top.def").unlink()
    assert "is not committed" in rp.timed_def_agreement(others, None)


def explanation_fields(node, prefix: str = "") -> set[str]:
    """Dotted paths of a record's free-text explanation fields: `note`, `notes` and `*_note`."""
    found: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            path = f"{prefix}.{key}" if prefix else key
            if key in ("note", "notes") or key.endswith("_note"):
                found.add(path)
            found |= explanation_fields(value, path)
    elif isinstance(node, list):
        for item in node:
            found |= explanation_fields(item, prefix)
    return found


def test_a_run_mints_six_verdicts_on_one_def_and_one_record_carrying_the_stream(
        tmp_path, monkeypatch, capsys):
    """Decision record 0017: every corner's record times one DEF; only the layout of record's carries the stream."""
    outputs = par_outputs(tmp_path)
    par = outputs["place-and-route"]
    par["power"] = {"pdn": True, "power_net": "VPWR", "ground_net": "VGND"}
    source = sandbox(monkeypatch, tmp_path, fake_runner(outputs), lambda env, klt_cmd=None: dict(CLEAN_ERC))
    write_synthesis_record({"sha256": run_flow.sha256_file(source)})
    lookups: list[str] = []

    def moving_head() -> str:  # HEAD that moves between lookups
        lookups.append(f"{len(lookups) + 1:x}" * 40)
        return lookups[-1]

    monkeypatch.setattr(run_flow, "git_revision", moving_head)
    other = "tt_025C_1v80"
    code = rp.main(["--corners", f"{other},{RECORD_CORNER}", "--subset-justification", "mocked corners"])
    assert code == 0, capsys.readouterr().err
    assert len(lookups) == 1
    metas = {m["corner"]: m for m in (
        run_flow.read_record_meta(p) for p in sorted(rp.RECORDS_DIR.glob("*.md")))
        if m.get("record_kind") == rp.RECORD_KIND_PHYSICAL}
    assert set(metas) == {RECORD_CORNER, other}
    (sweep,) = {m["record_id"].removesuffix(f"-{c}") for c, m in metas.items()}
    assert sweep.endswith(f"-{lookups[0][:7]}")
    for corner, meta in metas.items():
        assert meta["git_revision"] == lookups[0]
        assert json.loads((rp.BUILD_ROOT / corner / "summary.json").read_text())["git_revision"] == lookups[0]
    committed = run_flow.sha256_file(rp.LAYOUT_DIR / "usb_utmi_top.def")
    for corner, meta in metas.items():
        assert meta["timing"]["timed_def"]["sha256"] == committed
        assert meta["timing"]["timed_def"]["path"] == "layout/usb_utmi_top.def"
        assert meta["stages"]["sta"]["input_content_hash"] == committed
        assert meta["design"]["layout_of_record"]["corner"] == RECORD_CORNER
        par_stage = meta["stages"]["place_and_route"]
        assert par_stage["power"] == par["power"]
        assert "power_note" not in par_stage
        power_note = meta["stages"]["lvs"]["power_connectivity"]["note"]
        assert power_note == run_flow.POWER_CONNECTIVITY_NOTE
        # The note is one text for every driver: a request it names must be one this run read (#1984).
        listed = {Path(e["path"]).name for e in meta["provenance"]["inputs"]}
        assert rp.REQUESTS["lvs"].name in listed
        assert set(re.findall(r"request-[\w.-]+\.json", power_note)) <= listed
        # How the flow works is explained in flow/README.md and layout/README.md, not in each record (#2130).
        assert explanation_fields(meta) == {
            "timing.note", "timing.coverage.note", "stages.lvs.power_connectivity.note",
            "provenance.klt_version_note", "claims.note"}
        assert meta["timing"]["coverage"]["cdc"] == {"mode": "asynchronous", "timed": False}
        assert set(meta["design"]["layout_of_record"]) == {"corner", "decision_record", "stream"}
        page = (rp.RECORDS_DIR / f"{meta['record_id']}.md").read_text(encoding="utf-8")
        assert f"- Clock roots: `{json.dumps(par_stage['clock_roots'])}`\n" in page
    of_record, other_meta = metas[RECORD_CORNER], metas[other]
    assert of_record["stages"]["erc"]["ran"] is True
    assert of_record["timing"]["timed_def"]["layout_of_record"] is True
    assert other_meta["timing"]["timed_def"]["layout_of_record"] is False
    cited = {a["path"] for a in of_record["provenance"]["artifacts"]}
    assert set(check_records.PHYSICAL_LAYOUT_COPIES) <= cited
    assert of_record["stages"]["erc"]["report"] in cited
    assert (rp.LAYOUT_DIR / "usb_utmi_top.def").read_bytes() == Path(par["def_path"]).read_bytes()
    assert "layout of record" in of_record["stages"]["place_and_route"]["role"]
    assert other_meta["stages"]["erc"]["ran"] is False
    assert other_meta["stages"]["erc"]["reason"].strip()
    assert not [a for a in other_meta["provenance"]["artifacts"] if a["path"].startswith("layout/")]
    assert "tool-load exercise" in other_meta["stages"]["place_and_route"]["role"]
    assert "not a verdict of record" in other_meta["stages"]["lvs"]["subject"]
    # The synthesis record the physical records pin still resolves at the nominal corner.
    assert of_record["design"]["netlist"]["synthesis_record"] == SYNTHESIS_RECORD
    assert rp.NOMINAL_CORNER in SYNTHESIS_RECORD and rp.NOMINAL_CORNER != RECORD_CORNER
