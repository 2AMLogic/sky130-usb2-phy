"""The shared `klt` request resolvers (#553, #558, #929).

`klt synthesize`, `klt place-and-route`, `klt sta`, `klt extract` and
`klt lvs` each take a request document, and both UTMI drivers build that
document the same way from their own committed template: substitute the corner
(synthesis: only the stub sweep; extraction and LVS name none) and the chained
path(s), change nothing else. That substitution lives once --
`run_flow.resolve_synth` / `resolve_par` / `resolve_sta` / `resolve_extract` /
`resolve_lvs` -- and each driver calls it with its own template: the stub's
`stage_*` functions here, `run_physical_utmi_top.py` in its own tests and
`run_synth_utmi_top.py` in `test_run_synth_utmi_top.py`.

Every resolver pins the WHOLE resolved document against
`{**template, <substituted fields>}`, so a resolver that touched or dropped
anything else -- the PAR `pdk.sweep_corners` list, the LVS `power_connectivity`
options -- fails here rather than silently changing a request. Key order is
pinned too: `run_flow.write_json` keeps insertion order, so the bytes a stage
hands to `klt` depend on it.

Mocked runners only. No `klt`, no PDK, no network.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
import run_flow  # noqa: E402

CORNERS = json.loads((FLOW_DIR / "corners.json").read_text())["committed"]
TOPS = ["utmi_stub", "usb_utmi_top"]

NETLIST = "/w/.klt/synthesize/x_synth.v"
DEF = "/w/.klt/place-and-route/x.def"
GDS = "/w/.klt/place-and-route/x.gds"
LAYOUT = "/w/.klt/extract/x.gate.spice"
REFERENCE = "/w/.klt/place-and-route/x.v"


def template(stage: str, top: str) -> Path:
    return FLOW_DIR / f"request-{stage}-{top}.json"


# --------------------------------------------------------------------------
# The pure resolvers: committed template + chained paths in, request out
# --------------------------------------------------------------------------
@pytest.mark.parametrize("corner", CORNERS)
@pytest.mark.parametrize("top", TOPS)
def test_resolve_par_substitutes_the_corner_and_netlist_only(top, corner):
    doc = run_flow.load_json(template("par", top))
    resolved = run_flow.resolve_par(template("par", top), corner, NETLIST)
    assert resolved == {**doc, "netlist": NETLIST, "pdk": {**doc["pdk"], "corner": corner}}
    assert resolved["pdk"]["sweep_corners"] == CORNERS  # the complete committed sweep
    assert resolved["hdl_toplevel"] == top
    assert list(resolved) == list(doc) and list(resolved["pdk"]) == list(doc["pdk"])


@pytest.mark.parametrize("corner", CORNERS)
@pytest.mark.parametrize("top", TOPS)
def test_resolve_sta_substitutes_the_corner_and_def_only(top, corner):
    doc = run_flow.load_json(template("sta", top))
    resolved = run_flow.resolve_sta(template("sta", top), corner, DEF)
    assert resolved == {**doc, "def": DEF, "pdk": {**doc["pdk"], "corner": corner}}
    assert list(resolved) == list(doc) and list(resolved["pdk"]) == list(doc["pdk"])


@pytest.mark.parametrize("top", TOPS)
def test_resolve_extract_substitutes_the_gds_and_the_output_only(top):
    doc = run_flow.load_json(template("extract", top))
    resolved = run_flow.resolve_extract(template("extract", top), GDS, LAYOUT)
    assert resolved == {**doc, "file": GDS, "output": LAYOUT}
    assert resolved["top"] == top
    assert resolved["abstract_cells"] == "sky130_fd_sc_hd__*" and resolved["def_net_names"] is True
    assert list(resolved) == list(doc)


@pytest.mark.parametrize("name", [*TOPS, "parasitics-usb_utmi_top"])
def test_extraction_templates_are_klt_requests_without_notes(name):
    """klt refuses a request with a key it does not know, a `_note` included."""
    doc = run_flow.load_json(FLOW_DIR / f"request-extract-{name}.json")
    assert doc["schema"] == "klt.extract.request/1"
    assert [key for key in doc if key.startswith("_")] == []


def test_resolve_extract_passes_a_key_it_does_not_know_through(tmp_path):
    """What the flag translators dropped without a word now reaches klt, which judges it."""
    path = tmp_path / "request.json"
    path.write_text(json.dumps({"file": "a", "output": "b", "parasitics": True, "def_netnames": True}))
    assert run_flow.resolve_extract(path, GDS, LAYOUT) == {
        "file": GDS, "output": LAYOUT, "parasitics": True, "def_netnames": True}


@pytest.mark.parametrize("top", TOPS)
def test_resolve_lvs_substitutes_the_two_netlists_only(top):
    doc = run_flow.load_json(template("lvs", top))
    resolved = run_flow.resolve_lvs(template("lvs", top), LAYOUT, REFERENCE)
    assert resolved == {
        **doc,
        "layout": {**doc["layout"], "netlist": LAYOUT},
        "reference": {**doc["reference"], "netlist": REFERENCE},
    }
    power = resolved["options"]["power_connectivity"]
    assert power["expected_nets"] == {"VPWR": "VPWR", "VGND": "VGND"}
    assert list(resolved) == list(doc)
    assert list(resolved["layout"]) == list(doc["layout"])
    assert list(resolved["reference"]) == list(doc["reference"])
    assert list(resolved["options"]) == list(doc["options"])


@pytest.mark.parametrize("corner", CORNERS)
@pytest.mark.parametrize("top", TOPS)
def test_resolve_synth_substitutes_the_corner_and_sources_only(top, corner):
    doc = run_flow.load_json(template("synth", top))
    resolved = run_flow.resolve_synth(template("synth", top), corner)
    assert resolved == {
        **doc,
        "sources": [str((FLOW_DIR / s).resolve()) for s in doc["sources"]],
        "pdk": {**doc["pdk"], "corner": corner},
    }
    assert resolved["hdl_toplevel"] == top
    assert all(Path(s).is_absolute() and Path(s).is_file() for s in resolved["sources"])
    assert list(resolved) == list(doc) and list(resolved["pdk"]) == list(doc["pdk"])


@pytest.mark.parametrize("top", TOPS)
def test_resolve_synth_without_a_corner_keeps_the_committed_one(top):
    doc = run_flow.load_json(template("synth", top))
    nominal = json.loads((FLOW_DIR / "corners.json").read_text())["nominal"]
    resolved = run_flow.resolve_synth(template("synth", top))
    assert resolved["pdk"] == doc["pdk"] and doc["pdk"]["corner"] == nominal
    assert resolved == run_flow.resolve_synth(template("synth", top), nominal)


# --------------------------------------------------------------------------
# A chained path that is not known yet is filled in later, by the same substitution
# --------------------------------------------------------------------------
@pytest.mark.parametrize("top", TOPS)
def test_filling_in_a_chained_path_later_equals_resolving_with_it(top):
    par = run_flow.resolve_par(template("par", top), "c", "<netlist>")
    sta = run_flow.resolve_sta(template("sta", top), "c", "<def>")
    extract = run_flow.resolve_extract(template("extract", top), "<gds>", "<output>")
    lvs = run_flow.resolve_lvs(template("lvs", top), "<layout>", "<reference>")
    assert run_flow.chain_par(par, NETLIST) is par
    assert run_flow.chain_sta(sta, DEF) is sta
    assert run_flow.chain_extract(extract, GDS, LAYOUT) is extract
    assert run_flow.chain_lvs(lvs, LAYOUT, REFERENCE) is lvs
    # Compared as JSON text: key order is part of what a stage hands to `klt`.
    assert json.dumps(par) == json.dumps(run_flow.resolve_par(template("par", top), "c", NETLIST))
    assert json.dumps(sta) == json.dumps(run_flow.resolve_sta(template("sta", top), "c", DEF))
    assert json.dumps(extract) == json.dumps(
        run_flow.resolve_extract(template("extract", top), GDS, LAYOUT))
    assert json.dumps(lvs) == json.dumps(
        run_flow.resolve_lvs(template("lvs", top), LAYOUT, REFERENCE))


# --------------------------------------------------------------------------
# No shared state: every call resolves a fresh document
# --------------------------------------------------------------------------
def _append_sweep(request: dict) -> None:
    request["pdk"]["sweep_corners"].append("bogus_corner")


def _rename_library(request: dict) -> None:
    request["pdk"]["cell_library"] = "bogus_library"


def _drop_abstraction(request: dict) -> None:
    del request["abstract_cells"]


def _rewire_power(request: dict) -> None:
    request["options"]["power_connectivity"]["expected_nets"]["VPWR"] = "bogus_net"


def _reroute_source(request: dict) -> None:
    request["sources"][0] = "/bogus.v"


@pytest.mark.parametrize(
    "resolve,template_name,chained,mutate",
    [
        pytest.param(run_flow.resolve_synth, "request-synth-utmi_stub.json", ("c",),
                     _reroute_source, id="synth"),
        pytest.param(run_flow.resolve_par, "request-par-utmi_stub.json", ("c", NETLIST),
                     _append_sweep, id="par"),
        pytest.param(run_flow.resolve_sta, "request-sta-utmi_stub.json", ("c", DEF),
                     _rename_library, id="sta"),
        pytest.param(run_flow.resolve_extract, "request-extract-utmi_stub.json", (GDS, LAYOUT),
                     _drop_abstraction, id="extract"),
        pytest.param(run_flow.resolve_lvs, "request-lvs-utmi_stub.json", (LAYOUT, REFERENCE),
                     _rewire_power, id="lvs"),
    ],
)
def test_every_call_resolves_a_fresh_document(resolve, template_name, chained, mutate):
    path = FLOW_DIR / template_name
    pristine = run_flow.load_json(path)
    clean = resolve(path, *chained)
    dirty = resolve(path, *chained)
    mutate(dirty)
    assert dirty != clean
    assert resolve(path, *chained) == clean
    assert run_flow.load_json(path) == pristine


# --------------------------------------------------------------------------
# The stub stages: committed template in, request file + `klt` argv out
# --------------------------------------------------------------------------
def record_run_klt(monkeypatch) -> list[dict]:
    calls: list[dict] = []

    def fake(args, cwd, env, klt_cmd=None):
        calls.append({"args": list(args), "cwd": cwd})
        return {"status": "ok"}

    monkeypatch.setattr(run_flow, "run_klt", fake)
    return calls


@pytest.mark.parametrize("corner", CORNERS)
def test_stub_stages_write_the_resolved_request_and_run_klt_on_it(tmp_path, monkeypatch, corner):
    calls = record_run_klt(monkeypatch)
    run_flow.stage_synthesize(corner, tmp_path, {})
    run_flow.stage_place_and_route(corner, tmp_path, NETLIST, {})
    run_flow.stage_sta(corner, tmp_path, DEF, {})
    envelope, output = run_flow.stage_extract(tmp_path, GDS, {})
    run_flow.stage_lvs(tmp_path, LAYOUT, REFERENCE, {})
    assert envelope == {"status": "ok"}
    assert output == str((tmp_path / ".klt" / "extract" / "utmi_stub.gate.spice").resolve())
    assert Path(output).parent.is_dir()
    assert calls == [
        {"args": ["synthesize", "request-synth.json"], "cwd": tmp_path},
        {"args": ["place-and-route", "request-par.json"], "cwd": tmp_path},
        {"args": ["sta", "request-sta.json"], "cwd": tmp_path},
        {"args": ["extract", "request-extract.json"], "cwd": tmp_path},
        {"args": ["lvs", "request-lvs.json"], "cwd": tmp_path},
    ]

    synth = run_flow.load_json(template("synth", "utmi_stub"))
    par = run_flow.load_json(template("par", "utmi_stub"))
    sta = run_flow.load_json(template("sta", "utmi_stub"))
    extract = run_flow.load_json(template("extract", "utmi_stub"))
    lvs = run_flow.load_json(template("lvs", "utmi_stub"))
    assert json.loads((tmp_path / "request-synth.json").read_text()) == {
        **synth,
        "sources": [str((FLOW_DIR / s).resolve()) for s in synth["sources"]],
        "pdk": {**synth["pdk"], "corner": corner},
    }
    assert json.loads((tmp_path / "request-par.json").read_text()) == {
        **par,
        "netlist": NETLIST,
        "pdk": {**par["pdk"], "corner": corner},
    }
    assert json.loads((tmp_path / "request-sta.json").read_text()) == {
        **sta,
        "def": DEF,
        "pdk": {**sta["pdk"], "corner": corner},
    }
    assert json.loads((tmp_path / "request-extract.json").read_text()) == {
        **extract,
        "file": GDS,
        "output": output,
    }
    assert json.loads((tmp_path / "request-lvs.json").read_text()) == {
        **lvs,
        "layout": {**lvs["layout"], "netlist": LAYOUT},
        "reference": {**lvs["reference"], "netlist": REFERENCE},
    }
    assert sorted(p.name for p in tmp_path.iterdir() if p.is_file()) == [
        "request-extract.json",
        "request-lvs.json",
        "request-par.json",
        "request-sta.json",
        "request-synth.json",
    ]
