"""The shared `klt drc` argument builder (#549).

`klt drc` is argv-only in the release the curated deck is pinned to
(klayout-tools#1867): each driver translates a committed
`usb2phy.flow.drc-invocation/1` document into argv. That translation lives
once -- `run_flow.drc_argv` -- and both drivers call it with their own
template: the stub's `stage_drc` here, `run_physical_utmi_top.py` in its own
tests.

The expected lists were captured from the two drivers' separate translations
as they stood before the builders were shared (`fae63916`), with mocked
runners, so they pin the argv itself rather than an interpretation of it.

Mocked runners only. No `klt`, no PDK, no network.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FLOW_DIR))
import run_flow  # noqa: E402

GDS = "/in/a.gds"

DRC_ALL = {
    "deck": "sky130",
    "engine": "klayout",
    "top": "x_top",
    "deck_vars": {"var_a": 1, "var_b": "text", "var_c": 0.5},
    "timeout_s": 120,
}
DRC_MIN = {"deck": "sky130"}
COVERAGE = {"content_hash": "sha256:pinned"}
DRC_OK = {"status": "ok", "provenance": {"deck": {"content_hash": "sha256:pinned"}}}

DRC_ALL_ARGV = [
    "drc", GDS, "--deck", "sky130", "--engine", "klayout", "--top", "x_top",
    "--deck-var", "var_a=1",
    "--deck-var", "var_b=text",
    "--deck-var", "var_c=0.5",
    "--timeout-s", "120",
]
DRC_MIN_ARGV = ["drc", GDS, "--deck", "sky130", "--engine", "curated"]


# --------------------------------------------------------------------------
# The pure builder
# --------------------------------------------------------------------------
@pytest.mark.parametrize("template", ["utmi_stub", "usb_utmi_top"])
def test_committed_templates_translate_to_the_pinned_argv(template):
    drc = run_flow.load_json(FLOW_DIR / f"request-drc-{template}.json")
    assert run_flow.drc_argv(drc, GDS) == [
        "drc", GDS, "--deck", "sky130", "--engine", "curated", "--top", template,
    ]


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
# The stub stage: committed template in, builder argv out
# --------------------------------------------------------------------------
def record_run_klt(monkeypatch) -> list[dict]:
    calls: list[dict] = []

    def fake(args, cwd, env, klt_cmd=None):
        calls.append({"args": list(args), "cwd": cwd, "env": env, "klt_cmd": klt_cmd})
        return copy.deepcopy(DRC_OK)

    monkeypatch.setattr(run_flow, "run_klt", fake)
    return calls


def test_stage_drc_runs_the_builder_argv_through_the_named_release(tmp_path, monkeypatch):
    (tmp_path / "request-drc-utmi_stub.json").write_text(json.dumps(DRC_ALL))
    monkeypatch.setattr(run_flow, "FLOW_DIR", tmp_path)
    calls = record_run_klt(monkeypatch)
    work, env = tmp_path / "w", {"PDK": "sky130A"}
    assert run_flow.stage_drc(work, GDS, env, COVERAGE, "klayout-tools==1.2.3") == DRC_OK
    assert calls == [
        {"args": DRC_ALL_ARGV, "cwd": work, "env": env,
         "klt_cmd": ["uvx", "--from", "klayout-tools==1.2.3", "klt"]},
    ]


def test_stub_stage_reads_the_committed_stub_template(tmp_path, monkeypatch):
    calls = record_run_klt(monkeypatch)
    run_flow.stage_drc(tmp_path / "w", GDS, {}, COVERAGE, "klayout-tools==1.2.3")
    assert [c["args"] for c in calls] == [
        ["drc", GDS, "--deck", "sky130", "--engine", "curated", "--top", "utmi_stub"],
    ]
