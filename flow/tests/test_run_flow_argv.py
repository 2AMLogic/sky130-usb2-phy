"""The shared `klt extract` / `klt drc` argument builders (#549).

`klt extract` and `klt drc` are argv-only (klayout-tools#1867): each driver
translates a committed `usb2phy.flow.*-invocation/1` document into argv. That
translation lives once -- `run_flow.extract_argv` / `run_flow.drc_argv` -- and
both drivers call it with their own template: the stub's `stage_extract` /
`stage_drc` here, `run_physical_utmi_top.py` in its own tests.

The expected lists were captured from the two drivers' separate translations
as they stood before the builders were shared (`fae63916`), with mocked
runners, so they pin the argv itself rather than an interpretation of it.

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

GDS = "/in/a.gds"
OUT = "/out/x.gate.spice"

EXTRACT_ALL = {
    "schema": "usb2phy.flow.extract-invocation/1",
    "deck": "sky130",
    "top": "x_top",
    "output": "some/dir/x_top.gate.spice",
    "abstract_cells": "sky130_fd_sc_hd__*",
    "abstract_cell_lef": "/pdk/cells.lef",
    "def_net_names": True,
    "deck_options": {"opt_a": 1, "opt_b": "text", "opt_c": 2.5},
}
EXTRACT_MIN = {"deck": "sky130", "top": "x_top", "output": ".klt/extract/x.gate.spice"}
DRC_ALL = {
    "deck": "sky130",
    "engine": "klayout",
    "top": "x_top",
    "deck_vars": {"var_a": 1, "var_b": "text", "var_c": 0.5},
    "timeout_s": 120,
}
DRC_MIN = {"deck": "sky130"}

EXTRACT_ALL_ARGV = [
    "extract", GDS, "--deck", "sky130", "--top", "x_top", "-o", OUT,
    "--abstract-cells", "sky130_fd_sc_hd__*",
    "--abstract-cell-lef", "/pdk/cells.lef",
    "--def-net-names",
    "--deck-option", "opt_a=1",
    "--deck-option", "opt_b=text",
    "--deck-option", "opt_c=2.5",
]
EXTRACT_MIN_ARGV = ["extract", GDS, "--deck", "sky130", "--top", "x_top", "-o", OUT]
DRC_ALL_ARGV = [
    "drc", GDS, "--deck", "sky130", "--engine", "klayout", "--top", "x_top",
    "--deck-var", "var_a=1",
    "--deck-var", "var_b=text",
    "--deck-var", "var_c=0.5",
    "--timeout-s", "120",
]
DRC_MIN_ARGV = ["drc", GDS, "--deck", "sky130", "--engine", "curated"]


# --------------------------------------------------------------------------
# The pure builders
# --------------------------------------------------------------------------
@pytest.mark.parametrize("template", ["utmi_stub", "usb_utmi_top"])
def test_committed_templates_translate_to_the_pinned_argv(template):
    extract = run_flow.load_json(FLOW_DIR / f"request-extract-{template}.json")
    drc = run_flow.load_json(FLOW_DIR / f"request-drc-{template}.json")
    assert run_flow.extract_argv(extract, GDS, OUT) == [
        "extract", GDS, "--deck", "sky130", "--top", template, "-o", OUT,
        "--abstract-cells", "sky130_fd_sc_hd__*",
        "--def-net-names",
    ]
    assert run_flow.drc_argv(drc, GDS) == [
        "drc", GDS, "--deck", "sky130", "--engine", "curated", "--top", template,
    ]


def test_extract_argv_emits_every_optional_flag():
    assert run_flow.extract_argv(EXTRACT_ALL, GDS, OUT) == EXTRACT_ALL_ARGV


def test_extract_argv_omits_absent_and_falsy_options():
    assert run_flow.extract_argv(EXTRACT_MIN, GDS, OUT) == EXTRACT_MIN_ARGV
    off = dict(
        EXTRACT_ALL,
        abstract_cells="",
        abstract_cell_lef=None,
        def_net_names=False,
        deck_options={},
    )
    assert run_flow.extract_argv(off, GDS, OUT) == EXTRACT_MIN_ARGV


def test_drc_argv_emits_every_optional_flag():
    assert run_flow.drc_argv(DRC_ALL, GDS) == DRC_ALL_ARGV


def test_drc_argv_defaults_to_the_curated_engine_and_no_optional_flag():
    assert run_flow.drc_argv(DRC_MIN, GDS) == DRC_MIN_ARGV


@pytest.mark.parametrize(
    "doc,expected",
    [
        ({"deck": "sky130", "top": "", "deck_vars": {}, "timeout_s": 0}, DRC_MIN_ARGV),
        ({"deck": "sky130", "top": None, "deck_vars": None}, DRC_MIN_ARGV),
        (dict(DRC_ALL, timeout_s=12.5), DRC_ALL_ARGV[:-2] + ["--timeout-s", "12.5"]),
        ({"deck": "sky130", "engine": "klayout", "deck_vars": {"v": 2}},
         ["drc", GDS, "--deck", "sky130", "--engine", "klayout", "--deck-var", "v=2"]),
    ],
)
def test_drc_argv_optional_variants(doc, expected):
    assert run_flow.drc_argv(doc, GDS) == expected


# --------------------------------------------------------------------------
# The stub stages: committed template in, builder argv out
# --------------------------------------------------------------------------
def record_run_klt(monkeypatch) -> list[dict]:
    calls: list[dict] = []

    def fake(args, cwd, env, klt_cmd=None):
        calls.append({"args": list(args), "cwd": cwd, "env": env, "klt_cmd": klt_cmd})
        return {"status": "ok"}

    monkeypatch.setattr(run_flow, "run_klt", fake)
    return calls


def use_stub_templates(tmp_path: Path, monkeypatch, extract_doc: dict, drc_doc: dict) -> None:
    (tmp_path / "request-extract-utmi_stub.json").write_text(json.dumps(extract_doc))
    (tmp_path / "request-drc-utmi_stub.json").write_text(json.dumps(drc_doc))
    monkeypatch.setattr(run_flow, "FLOW_DIR", tmp_path)


def test_stage_extract_runs_the_builder_argv_under_the_template_output_name(tmp_path, monkeypatch):
    use_stub_templates(tmp_path, monkeypatch, EXTRACT_ALL, DRC_ALL)
    calls = record_run_klt(monkeypatch)
    work, env = tmp_path / "w", {"PDK": "sky130A"}
    envelope, output = run_flow.stage_extract(work, GDS, env)
    expected_output = str((work / ".klt" / "extract" / "x_top.gate.spice").resolve())
    assert output == expected_output
    assert Path(output).parent.is_dir()
    assert envelope == {"status": "ok"}
    assert calls == [
        {
            "args": [
                "extract", GDS, "--deck", "sky130", "--top", "x_top", "-o", expected_output,
                "--abstract-cells", "sky130_fd_sc_hd__*",
                "--abstract-cell-lef", "/pdk/cells.lef",
                "--def-net-names",
                "--deck-option", "opt_a=1",
                "--deck-option", "opt_b=text",
                "--deck-option", "opt_c=2.5",
            ],
            "cwd": work,
            "env": env,
            "klt_cmd": None,
        }
    ]


def test_stage_drc_runs_the_builder_argv_and_forwards_the_alternate_executable(
    tmp_path, monkeypatch
):
    use_stub_templates(tmp_path, monkeypatch, EXTRACT_MIN, DRC_ALL)
    calls = record_run_klt(monkeypatch)
    work, env = tmp_path / "w", {"PDK": "sky130A"}
    alt = ["uvx", "--from", "klayout-tools==0.5.0", "klt"]
    assert run_flow.stage_drc(work, GDS, env, alt) == {"status": "ok"}
    assert run_flow.stage_drc(work, GDS, env) == {"status": "ok"}
    assert calls == [
        {"args": DRC_ALL_ARGV, "cwd": work, "env": env, "klt_cmd": alt},
        {"args": DRC_ALL_ARGV, "cwd": work, "env": env, "klt_cmd": None},
    ]


def test_stub_stages_read_the_committed_stub_templates(tmp_path, monkeypatch):
    calls = record_run_klt(monkeypatch)
    work = tmp_path / "w"
    _, output = run_flow.stage_extract(work, GDS, {})
    run_flow.stage_drc(work, GDS, {})
    assert output == str((work / ".klt" / "extract" / "utmi_stub.gate.spice").resolve())
    assert [c["args"] for c in calls] == [
        [
            "extract", GDS, "--deck", "sky130", "--top", "utmi_stub", "-o", output,
            "--abstract-cells", "sky130_fd_sc_hd__*",
            "--def-net-names",
        ],
        ["drc", GDS, "--deck", "sky130", "--engine", "curated", "--top", "utmi_stub"],
    ]
