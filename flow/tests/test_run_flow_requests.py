"""The shared `klt` request resolvers (#553, #558, #929).

`klt synthesize`, `klt place-and-route`, `klt sta`, `klt extract` and
`klt lvs` each take a request document, and the real top's drivers build that
document the same way from a committed template: substitute the corner where
the stage has one (extraction and LVS name none) and the chained path(s),
change nothing else. That substitution lives once --
`run_flow.resolve_synth` / `resolve_par` / `resolve_sta` / `resolve_extract` /
`resolve_lvs` -- and each driver calls it with its own template:
`run_physical_utmi_top.py` in its own tests and `run_synth_utmi_top.py` in
`test_run_synth_utmi_top.py`.

Both committed template sets are resolved here. The stub's
(`request-*-utmi_stub.json`) has had no driver since #1013 retired it, but the
documents stay committed: the lint validates them, and the real top's static
gate holds its P&R and LVS requests against them. A resolver is pinned on them
as on any committed template.

Every resolver pins the WHOLE resolved document against
`{**template, <substituted fields>}`, so a resolver that touched or dropped
anything else -- the PAR `pdk.sweep_corners` list, the LVS `power_connectivity`
options -- fails here rather than silently changing a request. Key order is
pinned too: `run_flow.write_json` keeps insertion order, so the bytes a stage
hands to `klt` depend on it. `resolve_synth` takes its template as the UTF-8
text its driver read from disk once (issue #1049); the others take a `Path`.

Pure functions only. No `klt`, no PDK, no network.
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


def _text(path: Path) -> str:
    """How a driver hands the synth template over: its UTF-8 text, read once (#1049)."""
    return path.read_text(encoding="utf-8")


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
    resolved = run_flow.resolve_synth(_text(template("synth", top)), corner)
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
    resolved = run_flow.resolve_synth(_text(template("synth", top)))
    assert resolved["pdk"] == doc["pdk"] and doc["pdk"]["corner"] == nominal
    assert resolved == run_flow.resolve_synth(_text(template("synth", top)), nominal)


def test_json_bytes_is_what_write_json_writes(tmp_path):
    """One serialization serves every consumer of a request document."""
    document = {"schema": "klt.synthesize.request/1", "sources": ["b.v", "a.v"], "pdk": {"c": 1}}
    path = tmp_path / "request.json"
    run_flow.write_json(path, document)
    assert path.read_bytes() == run_flow.json_bytes(document) == (
        json.dumps(document, indent=2) + "\n"
    ).encode("utf-8")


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


def _file(path: Path) -> Path:
    """How the other drivers hand their templates over: the file itself."""
    return path


@pytest.mark.parametrize(
    "resolve,template_name,hand_over,chained,mutate",
    [
        pytest.param(run_flow.resolve_synth, "request-synth-utmi_stub.json", _text, ("c",),
                     _reroute_source, id="synth"),
        pytest.param(run_flow.resolve_par, "request-par-utmi_stub.json", _file, ("c", NETLIST),
                     _append_sweep, id="par"),
        pytest.param(run_flow.resolve_sta, "request-sta-utmi_stub.json", _file, ("c", DEF),
                     _rename_library, id="sta"),
        pytest.param(run_flow.resolve_extract, "request-extract-utmi_stub.json", _file,
                     (GDS, LAYOUT), _drop_abstraction, id="extract"),
        pytest.param(run_flow.resolve_lvs, "request-lvs-utmi_stub.json", _file, (LAYOUT, REFERENCE),
                     _rewire_power, id="lvs"),
    ],
)
def test_every_call_resolves_a_fresh_document(resolve, template_name, hand_over, chained, mutate):
    """Each resolver is fed its template the way its driver hands it over."""
    path = FLOW_DIR / template_name
    pristine = run_flow.load_json(path)
    clean = resolve(hand_over(path), *chained)
    dirty = resolve(hand_over(path), *chained)
    mutate(dirty)
    assert dirty != clean
    assert resolve(hand_over(path), *chained) == clean
    assert run_flow.load_json(path) == pristine
