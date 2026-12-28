"""The shared `klt drc` argument builder (#549).

`klt drc` is argv-only in the release the curated deck is pinned to
(klayout-tools#1867): a driver translates a committed
`usb2phy.flow.drc-invocation/1` document into argv. That translation lives
once -- `run_flow.drc_argv` -- and `run_physical_utmi_top.py` calls it with
the real top's template (pinned end to end in `test_run_physical_utmi_top.py`).
Both committed templates are translated here: `request-drc-utmi_stub.json` has
no driver any more (#1013 retired the stub's), but it is still a committed
request document the lint validates, and the real top's template is held to
its shape.

The expected lists were captured from the two drivers' separate translations
as they stood before the builders were shared (`fae63916`), with mocked
runners, so they pin the argv itself rather than an interpretation of it.

Pure functions only. No `klt`, no PDK, no network.
"""

from __future__ import annotations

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

DRC_ALL_ARGV = [
    "drc", GDS, "--deck", "sky130", "--engine", "klayout", "--top", "x_top",
    "--deck-var", "var_a=1",
    "--deck-var", "var_b=text",
    "--deck-var", "var_c=0.5",
    "--timeout-s", "120",
]
DRC_MIN_ARGV = ["drc", GDS, "--deck", "sky130", "--engine", "curated"]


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
