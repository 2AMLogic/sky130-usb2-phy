"""Unit tests for layout/analog/run_checks_common.py ERC substrate isolation checks."""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "layout" / "analog"))
import run_checks_common as rcc

ANALOG_LEAVES = (
    "differential_driver",
    "differential_receiver",
    "dplus_pullup",
    "se_receiver_dm",
    "se_receiver_dp",
)
ANALOG_README = REPO_ROOT / "layout" / "analog" / "README.md"
ERC_COMMAND_LINE = re.compile(r"^\s*klt\s+erc\s+\S+\.gds\b")


def _driver_cfg() -> rcc.LeafConfig:
    return rcc.LeafConfig(
        here=REPO_ROOT / "layout" / "analog" / "differential_driver",
        issue=220,
        supply_nets=("VDD", "VSS"),
        claim_subject="the differential_driver leaf's",
        bulk_note_tail=".",
    )


def _clean_erc_report(supply_nets: tuple[str, str] = ("VDD", "VSS")) -> dict:
    sa, sb = supply_nets
    return {
        "status": "clean_partial",
        "erc_status": "clean",
        "erc_finding_count": 0,
        "erc_findings": [],
        "nets": [
            {"name": sa, "matched_islands": 1},
            {"name": sb, "matched_islands": 1},
        ],
        "erc_coverage": {
            "checked": [
                "erc.floating_gate:[\"gate0\"]",
                f"erc.missing_tie:[\"nwell_{sa.lower()}\"]",
                "erc.missing_tie:[\"psub_vss\"]",
                f"erc.net_connectivity:[\"{sa}\"]",
                f"erc.net_connectivity:[\"{sb}\"]",
                "erc.supply_short",
                "erc.supply_short.substrate",
            ],
            "skipped": [],
            "inapplicable": [],
            "checked_by_assertion": [],
            "checked_by_well_assertion": ["erc.missing_tie:[\"psub_vss\"]"],
            "layers_in_stream_without_declaration": [],
        },
        "provenance": {
            "klt_version": "0.10.0",
            "klayout_version": "0.30.14",
            "pdk": {"name": "sky130", "source": "built-in", "version": None},
            "deck": {
                "name": "sky130",
                "content_hash": "sha256:325e3e3961a67f0ea98be5aa5157fff686d63cad5943c2c18bcc8ac5d0f2f1fc",
                "released": True,
            },
            "input": {"content_hash": "sha256:" + "1" * 64, "role": "layout"},
            "spec": {"content_hash": "sha256:" + "2" * 64},
            "substrate_bodies": [
                {"kind": "substrate", "id": "vsubs", "ties": ["psub_vss"]},
                {"kind": "well", "id": "412930,47580,691650,61760", "ties": [f"nwell_{sa.lower()}"]},
            ],
        },
    }


def test_erc_argv_passes_sky130_deck_and_pdk():
    cfg = _driver_cfg()
    assert rcc.erc_argv(cfg) == [
        "erc",
        "layout/analog/differential_driver/differential_driver.gds",
        "layout/analog/differential_driver/erc-supply-spec.json",
        "--top",
        "differential_driver",
        "--deck",
        "sky130",
        "--pdk",
        "sky130",
    ]


@pytest.mark.parametrize("leaf", ANALOG_LEAVES)
def test_supply_spec_comment_carries_no_standalone_erc_command(leaf):
    """A spec's `_comment` names where the command is documented; it carries
    no copy of its own. Until #965 each spec printed a `klt erc` line without
    `--deck sky130`, which exits 0, reads clean and skips the substrate short
    check, and the five copies went stale when `erc_argv()` gained the deck.
    `ERC_COMMAND_LINE` matches a command's first line (`klt erc <gds> ...`),
    not the prose header `klt erc supply spec for ...`."""
    spec = json.loads(
        (REPO_ROOT / "layout" / "analog" / leaf / "erc-supply-spec.json").read_text(
            encoding="utf-8"
        )
    )
    comment = spec["_comment"]
    assert not any(ERC_COMMAND_LINE.match(line) for line in comment), comment
    joined = " ".join(comment)
    assert '"Substrate isolation by leaf (item 11)"' in joined, joined
    assert "layout/analog/README.md" in joined, joined


def test_readme_documents_the_runners_erc_invocation(tmp_path, monkeypatch):
    """The README's one documented `klt erc` command is the argument list the
    runner launches, so the specs' pointer leads to what the runner runs."""
    cfg = _driver_cfg()
    launched: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        launched.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="{}\n", stderr="")

    monkeypatch.setattr(rcc.subprocess, "run", fake_run)
    rcc.klt(rcc.erc_argv(cfg), {}, tmp_path / "erc-supply-report.json")
    placeholders = {cfg.gds: "<gds>", cfg.erc_spec: "<spec>", cfg.block: "<leaf>"}
    documented = " ".join(placeholders.get(arg, arg) for arg in launched[0])
    assert documented == (
        "klt erc <gds> <spec> --top <leaf> --deck sky130 --pdk sky130 --format json"
    )
    readme = ANALOG_README.read_text(encoding="utf-8")
    section = readme.split("## Substrate isolation by leaf (item 11)", 1)[1]
    assert f"`{documented}`" in section, documented


def test_erc_findings_accepts_decided_clean_substrate_isolation():
    assert rcc.erc_findings(_clean_erc_report(), ("VDD", "VSS")) == []
    assert rcc.erc_findings(_clean_erc_report(("VPU", "VSS")), ("VPU", "VSS")) == []


def test_erc_findings_accepts_a_skipped_row_that_is_no_tie():
    """A skipped row is a skipped tie by its rule id alone (issue #1053): a
    skipped rule of another kind whose reason mentions a tie does not refuse
    the run, and the record then carries no skipped tie."""
    rep = _clean_erc_report()
    rep["erc_coverage"]["skipped"] = [
        {"id": "erc.floating_gate:[\"gate0\"]", "reason": "missing_tie_in_related_check"}
    ]

    assert rcc.erc_findings(rep, ("VDD", "VSS")) == []
    assert rcc.analog_erc_fields(rep)["ties_skipped"] == []


def test_erc_findings_rejects_missing_isolation_input_even_with_one_island_each():
    rep = _clean_erc_report()
    rep["provenance"]["deck"] = None
    rep["provenance"].pop("substrate_bodies")
    rep["erc_coverage"]["checked"] = [
        c for c in rep["erc_coverage"]["checked"] if not c.startswith("erc.supply_short")
    ]
    rep["erc_coverage"]["inapplicable"] = [
        {
            "id": "erc.supply_short",
            "reason": "substrate_isolation_undecidable",
            "missing": ["--deck naming the PDK family, so the isolation layers can be measured"],
        }
    ]
    failures = rcc.erc_findings(rep, ("VDD", "VSS"))
    assert any("erc.supply_short.substrate" in f for f in failures), failures
    assert any("deck" in f.lower() for f in failures), failures


def test_erc_findings_rejects_non_isolating_deck():
    rep = _clean_erc_report()
    rep["provenance"]["deck"] = {
        "name": "asap7",
        "content_hash": "sha256:5c58a50e5f6a9099810b3fde37eaa8d93b0897653cb6597a831baac1f5ebee76",
        "released": True,
    }
    rep["provenance"].pop("substrate_bodies")
    rep["erc_coverage"]["checked"] = [
        c for c in rep["erc_coverage"]["checked"] if not c.startswith("erc.supply_short")
    ]
    rep["erc_coverage"]["inapplicable"] = [
        {
            "id": "erc.supply_short",
            "reason": "substrate_isolation_undecidable",
            "missing": ["the asap7 deck does not identify substrate isolation islands"],
        }
    ]
    failures = rcc.erc_findings(rep, ("VDD", "VSS"))
    assert any("erc.supply_short.substrate" in f for f in failures), failures
    assert any("substrate_isolation_undecidable" in f for f in failures), failures


def test_erc_findings_rejects_wrong_family_deck_that_still_decides_isolation():
    rep = _clean_erc_report()
    rep["provenance"]["deck"] = {
        "name": "gf180mcu",
        "content_hash": "sha256:" + "a" * 64,
        "released": True,
    }
    failures = rcc.erc_findings(rep, ("VDD", "VSS"))
    assert any("pinned 'sky130' deck" in f for f in failures), failures


def test_erc_findings_rejects_right_name_wrong_deck_hash():
    rep = _clean_erc_report()
    rep["provenance"]["deck"]["content_hash"] = "sha256:" + "b" * 64
    failures = rcc.erc_findings(rep, ("VDD", "VSS"))
    assert any("pinned 'sky130' deck" in f for f in failures), failures


def test_erc_findings_rejects_substrate_short_finding():
    rep = _clean_erc_report()
    rep["erc_status"] = "violations"
    rep["erc_finding_count"] = 1
    rep["erc_findings"] = [
        {
            "rule": "erc.supply_short",
            "via": "substrate",
            "net": "VDD",
            "other_net": "VSS",
        }
    ]
    failures = rcc.erc_findings(rep, ("VDD", "VSS"))
    assert any("erc_status" in f or "findings" in f for f in failures), failures


def test_erc_findings_rejects_nonempty_findings_with_zero_count():
    rep = _clean_erc_report()
    rep["erc_findings"] = [{"rule": "erc.supply_short"}]

    assert rcc.erc_findings(rep, ("VDD", "VSS")) == [
        "ERC erc_status 'clean' with 0 finding(s): [{'rule': 'erc.supply_short'}]"
    ]


@pytest.mark.parametrize(
    "mutator,expected",
    [
        (lambda r: r["nets"][0].update(matched_islands=2), "supply islands"),
        (
            lambda r: r["erc_coverage"].update(
                checked=[c for c in r["erc_coverage"]["checked"] if not c.startswith("erc.missing_tie")]
            ),
            "missing_tie",
        ),
        (
            lambda r: r["erc_coverage"].update(
                skipped=[{"id": "erc.missing_tie:[\"psub_vss\"]", "reason": "degenerate_tap_declaration"}]
            ),
            "skipped",
        ),
        (lambda r: r["provenance"]["deck"].update(content_hash=""), "deck"),
        (lambda r: r["erc_coverage"]["checked"].remove("erc.supply_short.substrate"), "erc.supply_short.substrate"),
    ],
)
def test_erc_findings_rejects_incomplete_erc(mutator, expected):
    rep = copy.deepcopy(_clean_erc_report())
    mutator(rep)
    failures = rcc.erc_findings(rep, ("VDD", "VSS"))
    assert any(expected in f for f in failures), failures
