"""Tests for the shared analog leaf check runner (`layout/analog/run_checks_common.py`).

Exercises all five leaf entry points with frozen reports and isolation-layer
measurements from `flow/analog-layout-<leaf>/` and mocked `gen.py` / `klt`
subprocesses. The live measurement test requires `klayout.db`.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import inspect
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
FLOW_DIR = REPO_ROOT / "flow"
ANALOG_DIR = REPO_ROOT / "layout" / "analog"

sys.path.insert(0, str(FLOW_DIR))
sys.path.insert(0, str(ANALOG_DIR))

import check_records
import record_projections
import run_checks_common

LEAVES = (
    "differential_driver",
    "differential_receiver",
    "dplus_pullup",
    "se_receiver_dm",
    "se_receiver_dp",
)

_META_RE = re.compile(r"<!-- record-meta\n(.*?)\n-->", re.DOTALL)

ERC_STAGE_KEYS = [
    "status",
    "erc_status",
    "erc_finding_count",
    "spec_sha256",
    "deck",
    "supply_islands",
    "ties_checked",
    "ties_skipped",
    "ties_checked_by_well_assertion",
    "supply_short_checked",
    "supply_short_inapplicable",
    "checked_by_assertion",
    "layers_in_stream_without_declaration",
    "substrate_bodies",
    "isolation_layers",
    "status_note",
]


def _load_leaf_module(leaf: str):
    path = ANALOG_DIR / leaf / "run_checks.py"
    name = f"_test_analog_run_checks_{leaf}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _latest_committed_record(leaf: str) -> tuple[Path, dict, Path]:
    records_dir = FLOW_DIR / f"analog-layout-{leaf}" / "records"
    latest = max(records_dir.glob("2*.md"))
    meta = _extract_meta(latest)
    artifacts_dir = FLOW_DIR / f"analog-layout-{leaf}" / "artifacts" / latest.stem
    return latest, meta, artifacts_dir


def _extract_meta(record_path: Path) -> dict:
    match = _META_RE.search(record_path.read_text(encoding="utf-8"))
    assert match is not None, f"missing record-meta block in {record_path}"
    return json.loads(match.group(1))


def _prepare_scratch_leaf(
    tmp_path: Path, leaf: str, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, object, run_checks_common.LeafConfig, dict[str, str], dict]:
    scratch_root = tmp_path / "repo"
    scratch_leaf = scratch_root / "layout" / "analog" / leaf
    scratch_leaf.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        ANALOG_DIR / leaf,
        scratch_leaf,
        ignore=shutil.ignore_patterns("__pycache__", "*-report.json"),
    )
    shutil.copy2(
        ANALOG_DIR / "gen_common.py",
        scratch_root / "layout" / "analog" / "gen_common.py",
    )
    leaf_mod = _load_leaf_module(leaf)
    cfg = dataclasses.replace(leaf_mod.CONFIG, here=scratch_leaf)
    for rel in cfg.inputs_after_common:
        dest = scratch_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / rel, dest)

    netlist_dest = scratch_root / "design" / "netlist" / f"{leaf}.spice"
    netlist_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "design" / "netlist" / f"{leaf}.spice", netlist_dest)

    pdk_pins_dest = scratch_root / "sim" / "pdk-pins.json"
    pdk_pins_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "sim" / "pdk-pins.json", pdk_pins_dest)

    fake_pdk = tmp_path / "pdk"
    native_deck = fake_pdk / "sky130A" / run_checks_common.NATIVE_DECK
    native_deck.parent.mkdir(parents=True, exist_ok=True)
    native_deck.write_text("# stub native drc deck\n", encoding="utf-8")

    monkeypatch.setattr(run_checks_common, "REPO_ROOT", scratch_root)
    monkeypatch.setattr(run_checks_common, "FLOW_DIR", scratch_root / "flow")
    monkeypatch.setattr(check_records, "REPO_ROOT", scratch_root)
    monkeypatch.setattr(
        run_checks_common.run_flow, "resolve_pdk_root", lambda _env: str(fake_pdk)
    )
    monkeypatch.setattr(
        run_checks_common.run_flow,
        "git_revision",
        lambda: "338f1e90e7480000000000000000000000000000",
    )
    if hasattr(leaf_mod, "REPO_ROOT"):
        monkeypatch.setattr(leaf_mod, "REPO_ROOT", scratch_root)

    _, committed_meta, artifacts_dir = _latest_committed_record(leaf)

    def frozen_isolation_layers(gds_path: Path, top: str, erc_spec: dict) -> dict:
        assert (gds_path, top, erc_spec) == (
            scratch_root / cfg.gds,
            leaf,
            json.loads((scratch_root / cfg.erc_spec).read_text(encoding="utf-8")),
        )
        return committed_meta["stages"]["erc"]["isolation_layers"]

    monkeypatch.setattr(
        run_checks_common, "measure_isolation_layers", frozen_isolation_layers
    )
    frozen_reports = {
        stage: (artifacts_dir / filename).read_text(encoding="utf-8")
        for stage, filename in run_checks_common.REPORTS.items()
    }
    return scratch_root, fake_pdk, leaf_mod, cfg, frozen_reports, committed_meta


def _install_mock_subprocesses(
    monkeypatch: pytest.MonkeyPatch,
    frozen_reports: dict[str, str],
    stdout: dict[str, str] | None = None,
) -> dict[str, object]:
    """Mock `gen.py --check` and every `klt` call; `stdout` replaces a stage's report text."""
    captured: dict[str, object] = {
        "commands": [],
        "native_lvs_request": None,
        "native_lvs_ref_bytes": None,
        "curated_request_path": None,
    }
    overrides = stdout or {}

    def report_text(stage: str) -> str:
        return overrides.get(stage, frozen_reports[stage])

    def fake_run(cmd, *, cwd=None, env=None, capture_output=False, text=False, encoding=None):
        captured["commands"].append(list(cmd))
        if cmd[0] == sys.executable and cmd[1].endswith("gen.py") and "--check" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")
        if cmd[0] == "klt":
            verb = cmd[1]
            if verb == "drc":
                stage = "drc_curated" if "--deck" in cmd else "drc_native"
                return subprocess.CompletedProcess(cmd, 0, stdout=report_text(stage), stderr="")
            if verb == "lvs":
                target = cmd[2]
                if Path(target).name == "request-lvs-curated.json":
                    captured["curated_request_path"] = target
                    rep = json.loads(report_text("lvs_curated"))
                    rc = 0 if rep.get("status") == "match" else 3
                    return subprocess.CompletedProcess(
                        cmd, rc, stdout=report_text("lvs_curated"), stderr=""
                    )
                req = json.loads(Path(target).read_text(encoding="utf-8"))
                captured["native_lvs_request"] = req
                ref_path = Path(req["reference"]["netlist"])
                if ref_path.is_file():
                    captured["native_lvs_ref_bytes"] = ref_path.read_bytes()
                return subprocess.CompletedProcess(cmd, 0, stdout=report_text("lvs"), stderr="")
            if verb == "erc":
                return subprocess.CompletedProcess(cmd, 0, stdout=report_text("erc"), stderr="")
        raise AssertionError(f"unexpected subprocess command: {cmd!r}")

    monkeypatch.setattr(run_checks_common.subprocess, "run", fake_run)
    return captured


def _install_volatile_inputs(
    monkeypatch: pytest.MonkeyPatch, first_read: dict[Path, bytes]
) -> dict[Path, int]:
    resolved = {path.resolve(): (path, data) for path, data in first_read.items()}
    reads = dict.fromkeys(first_read, 0)
    real_read_text = Path.read_text
    real_read_bytes = Path.read_bytes

    def serve(self: Path) -> bytes | None:
        entry = resolved.get(self.resolve())
        if entry is None:
            return None
        path, data = entry
        reads[path] += 1
        return data if reads[path] == 1 else data + b"\n"

    def volatile_read_text(self: Path, *args, **kwargs):
        data = serve(self)
        if data is None:
            return real_read_text(self, *args, **kwargs)
        encoding = kwargs.get("encoding") or (args[0] if args else None) or "utf-8"
        return data.decode(encoding)

    def volatile_read_bytes(self: Path):
        data = serve(self)
        return real_read_bytes(self) if data is None else data

    monkeypatch.setattr(Path, "read_text", volatile_read_text)
    monkeypatch.setattr(Path, "read_bytes", volatile_read_bytes)
    return reads


def test_block_follows_the_leaf_directory():
    cfg = _load_leaf_module("dplus_pullup").CONFIG
    cfg.here = cfg.here.with_name("renamed_leaf")
    assert cfg.block == "renamed_leaf"
    with pytest.raises(AttributeError):
        cfg.block = "another_leaf"


def test_leaf_config_has_no_redundant_lvs_reference_fields():
    field_names = {f.name for f in dataclasses.fields(run_checks_common.LeafConfig)}
    assert "lvs_reference" not in field_names
    assert "inputs_after_netlist" not in field_names


@pytest.mark.parametrize(
    ("helper", "positional"),
    [
        ("run_all", (None, {}, "")),
        ("mint_record", (None, {}, "")),
        ("build_meta", (None, {}, "", "", None)),
    ],
)
def test_helpers_require_the_validated_native_lvs_request(helper: str, positional: tuple):
    """`native_lvs` is a required keyword on every helper: none re-reads
    `request-lvs.json`, so a run and its record are bound to one validated
    request by construction (issue #1029)."""
    parameter = inspect.signature(getattr(run_checks_common, helper)).parameters["native_lvs"]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is inspect.Parameter.empty
    with pytest.raises(TypeError, match="native_lvs"):
        getattr(run_checks_common, helper)(*positional)


def test_driver_generated_reference_matches_committed_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    driver_mod = _load_leaf_module("differential_driver")
    source = tmp_path / driver_mod.NETLIST
    source.parent.mkdir(parents=True)
    shutil.copyfile(REPO_ROOT / driver_mod.NETLIST, source)
    replacement = tmp_path / "edited.spice"
    replacement.write_bytes(b"* a newer schematic export\n")
    original_open = Path.open

    def open_then_replace(path, *args, **kwargs):
        handle = original_open(path, *args, **kwargs)
        if path == source and replacement.exists():
            # The open handle sees the committed export. A second open sees the edit.
            replacement.replace(source)
        return handle

    monkeypatch.setattr(run_checks_common, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(Path, "open", open_then_replace)
    generated = driver_mod.derive_lvs_reference().encode("utf-8")
    assert not replacement.exists()
    committed = (
        ANALOG_DIR / "differential_driver" / "lvs-reference.spice"
    ).read_bytes()
    assert generated == committed


def _overwrite_working_erc_before_mint(
    monkeypatch: pytest.MonkeyPatch, cfg: run_checks_common.LeafConfig, overlap: bytes
) -> None:
    """An overlapping run rewrites the shared working ERC report after the checks
    validated it and before `--record` mints (issue #1043)."""
    real_mint_record = run_checks_common.mint_record

    def mint_after_an_overlapping_run(*args, **kwargs):
        (cfg.here / run_checks_common.REPORTS["erc"]).write_bytes(overlap)
        return real_mint_record(*args, **kwargs)

    monkeypatch.setattr(run_checks_common, "mint_record", mint_after_an_overlapping_run)


def _artifact_digests(meta: dict) -> dict[str, str]:
    return {Path(a["path"]).name: a["content_hash"] for a in meta["provenance"]["artifacts"]}


@pytest.mark.parametrize("leaf", LEAVES)
def test_all_leaves_match_committed_record_metadata_and_native_lvs_request(
    leaf: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    scratch_root, fake_pdk, leaf_mod, cfg, frozen_reports, committed_meta = _prepare_scratch_leaf(
        tmp_path, leaf, monkeypatch
    )
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports)
    gds_path, pin_path = scratch_root / cfg.gds, scratch_root / "sim" / "pdk-pins.json"
    gds_bytes, pin_bytes = gds_path.read_bytes(), pin_path.read_bytes()
    reads = _install_volatile_inputs(monkeypatch, {gds_path: gds_bytes, pin_path: pin_bytes})
    overlap = b'{"status": "clean", "erc_status": "clean", "overlap": "another run"}\n'
    _overwrite_working_erc_before_mint(monkeypatch, cfg, overlap)
    # HEAD "moves" after the first lookup: a second one would disagree with it.
    first_sha, moved_sha = "1" * 40, "2" * 40
    revision_lookups: list[str] = []

    def moving_revision() -> str:
        revision_lookups.append(moved_sha if revision_lookups else first_sha)
        return revision_lookups[-1]

    monkeypatch.setattr(run_checks_common.run_flow, "git_revision", moving_revision)
    monkeypatch.setattr(sys, "argv", [str(cfg.here / "run_checks.py"), "--record"])

    rc = leaf_mod.main(cfg)
    assert rc == 0
    assert reads == {gds_path: 1, pin_path: 1}
    assert (cfg.here / run_checks_common.REPORTS["erc"]).read_bytes() == overlap

    raw_req = json.loads((scratch_root / cfg.lvs_request).read_text(encoding="utf-8"))
    expected_native_req = {k: v for k, v in raw_req.items() if k != "_comment"}
    expected_native_req["layout"] = {
        **expected_native_req["layout"],
        "file": str(scratch_root / expected_native_req["layout"]["file"]),
    }
    expected_native_req["reference"] = {
        **expected_native_req["reference"],
        "netlist": str(scratch_root / expected_native_req["reference"]["netlist"]),
    }
    expected_native_req["deck_file"] = expected_native_req["deck_file"].replace(
        "$PDK_ROOT", str(fake_pdk)
    )
    assert captured["native_lvs_request"] == expected_native_req
    assert list(captured["native_lvs_request"]) == list(expected_native_req)
    assert captured["curated_request_path"] == str(
        cfg.here / "request-lvs-curated.json"
    )
    assert sum(cmd[:2] == ["klt", "lvs"] for cmd in captured["commands"]) == 2

    records = sorted((scratch_root / "flow" / cfg.experiment / "records").glob("2*.md"))
    assert len(records) == 1
    new_meta = _extract_meta(records[0])

    assert revision_lookups == [first_sha]
    assert new_meta["git_revision"] == first_sha
    assert new_meta["record_id"] == records[0].stem
    assert records[0].stem.split("-")[2] == first_sha[:7]

    digests = _artifact_digests(new_meta)
    for stage, filename in run_checks_common.REPORTS.items():
        stdout = frozen_reports[stage].encode("utf-8")
        frozen = scratch_root / "flow" / cfg.experiment / "artifacts" / records[0].stem / filename
        assert frozen.read_bytes() == stdout
        assert digests[filename] == "sha256:" + hashlib.sha256(stdout).hexdigest()
        if stage != "erc":
            assert (cfg.here / filename).read_bytes() == stdout

    assert (
        new_meta["stages"]["lvs"]["reference"]
        == committed_meta["stages"]["lvs"]["reference"]
    )
    assert new_meta["stages"]["lvs"]["reference"] == raw_req["reference"]["netlist"]
    assert "lvs_baseline" not in new_meta["stages"]
    artifact_names = {Path(a["path"]).name for a in new_meta["provenance"]["artifacts"]}
    assert "lvs-curated-report.json" in artifact_names
    assert "lvs-curated-baseline-report.json" not in artifact_names
    assert new_meta["stages"]["lvs_curated"]["reference"] == cfg.netlist
    assert [i["path"] for i in new_meta["provenance"]["inputs"]] == [
        i["path"] for i in committed_meta["provenance"]["inputs"]
    ]
    assert new_meta["provenance"]["inputs"] == committed_meta["provenance"]["inputs"]
    by_path = {i["path"]: i["content_hash"] for i in new_meta["provenance"]["inputs"]}
    assert by_path[cfg.gds] == "sha256:" + hashlib.sha256(gds_bytes).hexdigest()
    assert new_meta["reproducibility"]["gds_sha256"] == by_path[cfg.gds]
    assert by_path["sim/pdk-pins.json"] == "sha256:" + hashlib.sha256(pin_bytes).hexdigest()
    assert new_meta["provenance"]["pdk"] == {
        "name": "sky130A",
        "open_pdks_commit": json.loads(pin_bytes)["current"]["open_pdks_commit"],
    }
    assert (
        new_meta["stages"]["erc"]["isolation_layers"]
        == committed_meta["stages"]["erc"]["isolation_layers"]
    )
    assert new_meta["stages"]["erc"] == committed_meta["stages"]["erc"]
    assert list(new_meta["stages"]["erc"]) == list(committed_meta["stages"]["erc"]) == ERC_STAGE_KEYS

    findings = check_records.Findings()
    check_records.check_analog_layout(new_meta, records[0], findings, reads=check_records.FileReads())
    assert not findings.items, findings.items

    if leaf == "differential_driver":
        committed_ref = (
            ANALOG_DIR / "differential_driver" / "lvs-reference.spice"
        ).read_bytes()
        assert captured["native_lvs_ref_bytes"] == committed_ref
        assert (cfg.here / "lvs-reference.spice").read_bytes() == committed_ref


def _assert_stage_commands(
    launched: list[list[str]], cfg: run_checks_common.LeafConfig, fake_pdk: Path
) -> None:
    """The five `klt` launches: each stage's own arguments, then one format pair."""
    native_lvs_request = launched[2][2]
    assert Path(native_lvs_request).name == "request-lvs.json"
    expected = [
        ["drc", "--deck", "sky130", cfg.gds, "--top", cfg.block],
        [
            "drc", cfg.gds, "--top", cfg.block, "--engine", "klayout", "--pdk", "sky130A",
            "--deck-file", f"{fake_pdk}/sky130A/{run_checks_common.NATIVE_DECK}",
            "--expect-rule-categories", str(run_checks_common.NATIVE_RULE_CATEGORIES),
            *(
                arg
                for name, value in run_checks_common.NATIVE_DECK_VARS.items()
                for arg in ("--deck-var", f"{name}={value}")
            ),
        ],
        ["lvs", native_lvs_request],
        ["lvs", str(cfg.here / "request-lvs-curated.json")],
        [
            "erc", cfg.gds, cfg.erc_spec, "--top", cfg.block,
            "--deck", "sky130", "--pdk", "sky130",
        ],
    ]
    assert launched == [["klt", *args, "--format", "json"] for args in expected]

    placeholders = {cfg.gds: "<gds>", cfg.erc_spec: "<spec>", cfg.block: "<leaf>"}
    documented = " ".join(placeholders.get(arg, arg) for arg in launched[-1])
    readme = (ANALOG_DIR / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Substrate isolation by leaf (item 11)", 1)[1]
    assert f"`{documented}`" in section, documented


@pytest.mark.parametrize("leaf", LEAVES)
@pytest.mark.parametrize("record", (False, True))
def test_reports_are_the_byte_exact_stdout_with_a_final_newline(
    leaf: str, record: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    """Each working report, and with `--record` each frozen copy, is the
    invocation's own UTF-8 stdout, with one final newline added when the tool
    omitted it (issue #1043)."""
    scratch_root, fake_pdk, leaf_mod, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path / "chip's lab", leaf, monkeypatch
    )
    stdout = {
        stage: json.dumps(
            {**json.loads(text), "_note": "non-ASCII \u00b5m \u2713 \u2014 \u00e9 \u6f22"},
            ensure_ascii=False,
        )
        for stage, text in frozen_reports.items()
    }
    assert all(not text.endswith("\n") for text in stdout.values())
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports, stdout)
    monkeypatch.setattr(
        sys, "argv", [str(cfg.here / "run_checks.py")] + (["--record"] if record else [])
    )

    assert leaf_mod.main(cfg) == 0

    launched = [cmd for cmd in captured["commands"] if cmd[0] == "klt"]
    _assert_stage_commands(launched, cfg, fake_pdk)
    logged = [
        shlex.split(line)[1:]
        for line in capsys.readouterr().out.splitlines()
        if line.lstrip().startswith("$ ")
    ]
    assert logged == launched

    expected = {
        run_checks_common.REPORTS[stage]: text.encode("utf-8") + b"\n"
        for stage, text in stdout.items()
    }
    for filename, data in expected.items():
        assert (cfg.here / filename).read_bytes() == data
    records_dir = scratch_root / "flow" / cfg.experiment / "records"
    assert records_dir.exists() is record
    if record:
        (record_md,) = records_dir.glob("2*.md")
        digests = _artifact_digests(_extract_meta(record_md))
        for filename, data in expected.items():
            frozen = records_dir.parent / "artifacts" / record_md.stem / filename
            assert frozen.read_bytes() == data
            assert digests[filename] == "sha256:" + hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("leaf", LEAVES)
def test_committed_supply_correspondence_is_the_shared_projection_of_the_frozen_report(leaf: str):
    """The rows each stored record carries are the projection of its frozen
    curated LVS report, from the leaf's configured supply pair and from the
    recorded ERC supply names alike: each supply paired with itself, as a pin."""
    _, committed_meta, artifacts_dir = _latest_committed_record(leaf)
    report = json.loads((artifacts_dir / "lvs-curated-report.json").read_text(encoding="utf-8"))
    cfg = _load_leaf_module(leaf).CONFIG
    expected = [{"layout": net, "reference": net, "pin": True} for net in cfg.supply_nets]

    assert record_projections.supply_net_correspondence(report, cfg.supply_nets) == expected
    assert record_projections.supply_net_correspondence(
        report, set(committed_meta["stages"]["erc"]["supply_islands"])
    ) == expected
    assert committed_meta["stages"]["lvs_curated"]["supply_net_correspondence"] == expected


def test_writer_records_the_shared_projection_with_the_leaf_s_own_supplies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """`build_meta` projects the run's curated LVS report, with the leaf's
    configured supply pair, through the one shared projection the lint expects
    (issue #748)."""
    _scratch_root, fake_pdk, _, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "dplus_pullup", monkeypatch
    )
    reports = {stage: json.loads(text) for stage, text in frozen_reports.items()}
    projected = [{"layout": "VPU", "reference": "VSS", "pin": False}]
    calls: list[tuple[dict, object]] = []

    def spy(report: dict, supply_nets):
        calls.append((report, supply_nets))
        return projected

    monkeypatch.setattr(run_checks_common, "supply_net_correspondence", spy)
    meta = run_checks_common.build_meta(
        cfg,
        reports,
        str(fake_pdk),
        "20261213-000000-338f1e9-dplus_pullup",
        None,
        native_lvs=run_checks_common.load_native_lvs_request(cfg),
        git_revision=run_checks_common.run_flow.git_revision(),
    )

    assert cfg.supply_nets == ("VPU", "VSS")
    assert calls == [(reports["lvs_curated"], ("VPU", "VSS"))]
    assert meta["stages"]["lvs_curated"]["supply_net_correspondence"] == projected


def test_writer_records_the_shared_erc_projection_of_its_in_memory_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """`build_meta` takes the eleven ERC fields from the report object its
    checks read, through the one projection the lint re-applies to the frozen
    copy (issue #1053), and the stage keeps its keys where they were."""
    _scratch_root, fake_pdk, _, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "dplus_pullup", monkeypatch
    )
    reports = {stage: json.loads(text) for stage, text in frozen_reports.items()}
    projected = record_projections.analog_erc_fields(reports["erc"])
    calls: list[dict] = []

    def spy(report: dict):
        calls.append(report)
        return dict(projected)

    monkeypatch.setattr(run_checks_common, "analog_erc_fields", spy)
    meta = run_checks_common.build_meta(
        cfg,
        reports,
        str(fake_pdk),
        "20261213-000000-338f1e9-dplus_pullup",
        None,
        native_lvs=run_checks_common.load_native_lvs_request(cfg),
        git_revision=run_checks_common.run_flow.git_revision(),
    )

    assert len(calls) == 1 and calls[0] is reports["erc"]
    erc = meta["stages"]["erc"]
    assert {key: erc[key] for key in projected} == projected
    assert list(erc) == ERC_STAGE_KEYS
    assert erc["status"] == reports["erc"]["status"]
    assert (
        erc["ties_checked_by_well_assertion"]
        == reports["erc"]["erc_coverage"]["checked_by_well_assertion"]
    )
    assert (
        erc["layers_in_stream_without_declaration"]
        == reports["erc"]["erc_coverage"]["layers_in_stream_without_declaration"]
    )


SKIPPED_TIE = {"id": "erc.missing_tie:[\"psub_vss\"]", "reason": "degenerate_tap_declaration", "count": 1}
SKIPPED_OTHER = {"id": "erc.floating_gate:[\"gate7\"]", "reason": "missing_tie_in_related_check", "count": 1}


def _run_leaf_with_skipped_erc_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, leaf: str, skipped: list[dict]
) -> tuple[Path, int, list[Path]]:
    """Run one leaf's `--record` against its frozen reports, with `skipped` as
    the ERC coverage's `skipped` rows: the scratch root, exit code and records."""
    scratch_root, _, leaf_mod, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, leaf, monkeypatch
    )
    erc = json.loads(frozen_reports["erc"])
    erc["erc_coverage"]["skipped"] = skipped
    _install_mock_subprocesses(monkeypatch, frozen_reports, {"erc": json.dumps(erc)})
    monkeypatch.setattr(sys, "argv", [str(cfg.here / "run_checks.py"), "--record"])

    rc = leaf_mod.main(cfg)

    records = sorted((scratch_root / "flow" / cfg.experiment / "records").glob("2*.md"))
    return scratch_root, rc, records


@pytest.mark.parametrize("leaf", LEAVES)
def test_unrelated_skipped_row_is_no_skipped_tie_for_the_run_the_record_or_the_lint(
    leaf: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A skipped row is a skipped tie by its rule id alone (issue #1053). A row
    of another rule whose reason mentions a tie passes the runner's gate, is
    recorded as no skipped tie, and lints clean against the frozen copy that
    carries it -- where the lint's search for the word counted it as a tie."""
    scratch_root, rc, records = _run_leaf_with_skipped_erc_rows(
        tmp_path, monkeypatch, leaf, [SKIPPED_OTHER]
    )

    assert rc == 0
    (record_md,) = records
    meta = _extract_meta(record_md)
    assert meta["stages"]["erc"]["ties_skipped"] == []
    frozen = (
        scratch_root / "flow" / f"analog-layout-{leaf}" / "artifacts" / record_md.stem
        / run_checks_common.REPORTS["erc"]
    )
    assert json.loads(frozen.read_text(encoding="utf-8"))["erc_coverage"]["skipped"] == [SKIPPED_OTHER]

    findings = check_records.Findings()
    check_records.check_analog_layout(meta, record_md, findings, reads=check_records.FileReads())
    assert not findings.items, findings.items


@pytest.mark.parametrize("leaf", LEAVES)
def test_skipped_tie_refuses_the_run_and_mints_no_record(
    leaf: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    """A real skipped tie among unrelated skipped rows still fails the run
    before any record is minted, naming the tie alone."""
    _scratch_root, rc, records = _run_leaf_with_skipped_erc_rows(
        tmp_path, monkeypatch, leaf, [SKIPPED_OTHER, SKIPPED_TIE]
    )

    assert rc == 1
    assert records == []
    assert f"ERC skipped tie check(s): {[SKIPPED_TIE]}" in capsys.readouterr().out


def test_live_isolation_layer_measurements_match_committed_records():
    pytest.importorskip("klayout.db")
    for leaf in LEAVES:
        cfg = _load_leaf_module(leaf).CONFIG
        _, committed_meta, _ = _latest_committed_record(leaf)
        measured = run_checks_common.measure_isolation_layers(
            REPO_ROOT / cfg.gds,
            leaf,
            json.loads((REPO_ROOT / cfg.erc_spec).read_text(encoding="utf-8")),
        )
        assert measured == committed_meta["stages"]["erc"]["isolation_layers"], leaf


def test_driver_renamed_reference_updates_generation_tool_and_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    scratch_root, _, driver_mod, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "differential_driver", monkeypatch
    )
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports)

    old_ref = cfg.here / "lvs-reference.spice"
    old_ref.unlink()
    renamed_rel = "layout/analog/differential_driver/lvs-reference-renamed.spice"
    req_path = scratch_root / cfg.lvs_request
    req_doc = json.loads(req_path.read_text(encoding="utf-8"))
    req_doc["reference"]["netlist"] = renamed_rel
    req_path.write_text(json.dumps(req_doc, indent=2) + "\n", encoding="utf-8")

    monkeypatch.setattr(sys, "argv", [str(cfg.here / "run_checks.py"), "--record"])
    rc = driver_mod.main(cfg)
    assert rc == 0

    renamed_path = scratch_root / renamed_rel
    committed_ref = (
        ANALOG_DIR / "differential_driver" / "lvs-reference.spice"
    ).read_bytes()
    assert renamed_path.is_file()
    assert renamed_path.read_bytes() == committed_ref
    assert not old_ref.exists()
    assert captured["native_lvs_request"]["reference"]["netlist"] == str(renamed_path)
    assert captured["native_lvs_ref_bytes"] == committed_ref

    records = sorted((scratch_root / "flow" / cfg.experiment / "records").glob("2*.md"))
    assert len(records) == 1
    meta = _extract_meta(records[0])
    assert meta["stages"]["lvs"]["reference"] == renamed_rel
    assert meta["stages"]["lvs_curated"]["reference"] == cfg.netlist

    input_paths = [entry["path"] for entry in meta["provenance"]["inputs"]]
    netlist_idx = input_paths.index(cfg.netlist)
    assert input_paths[netlist_idx + 1] == renamed_rel
    assert "layout/analog/differential_driver/lvs-reference.spice" not in input_paths
    by_path = {
        entry["path"]: entry["content_hash"] for entry in meta["provenance"]["inputs"]
    }
    assert by_path[renamed_rel] == run_checks_common.sha256_file(renamed_path)
    assert by_path[cfg.lvs_request] == run_checks_common.sha256_file(req_path)


@pytest.mark.parametrize("leaf", ("differential_driver", "differential_receiver"))
def test_native_request_is_read_once_per_run(
    leaf: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    scratch_root, _, leaf_mod, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, leaf, monkeypatch
    )
    _install_mock_subprocesses(monkeypatch, frozen_reports)

    target = (scratch_root / cfg.lvs_request).resolve()
    reads = 0
    real_read_text = Path.read_text
    real_read_bytes = Path.read_bytes

    def counting_read_text(self: Path, *args, **kwargs):
        nonlocal reads
        if self.resolve() == target:
            reads += 1
        return real_read_text(self, *args, **kwargs)

    def counting_read_bytes(self: Path):
        nonlocal reads
        if self.resolve() == target:
            reads += 1
        return real_read_bytes(self)

    monkeypatch.setattr(Path, "read_text", counting_read_text)
    monkeypatch.setattr(Path, "read_bytes", counting_read_bytes)
    monkeypatch.setattr(sys, "argv", [str(cfg.here / "run_checks.py"), "--record"])

    assert leaf_mod.main(cfg) == 0
    assert reads == 1


@pytest.mark.parametrize(
    "bad_reference",
    [
        "design/netlist/differential_driver.spice",
        "layout/analog/differential_receiver/lvs-reference.spice",
        "layout/analog/lvs-reference.spice",
        "layout/analog/differential_driver/../escape.spice",
        "../escape.spice",
        "/tmp/escape.spice",
        "layout/analog/differential_driver/gen.py",
        "layout/analog/differential_driver/request-lvs.json",
        "layout/analog/differential_driver/.spice",
        "layout/analog/differential_driver/sub/lvs-reference.spice",
        "layout/analog/differential_driver/lvs-reference.spice/",
        "",
    ],
)
def test_driver_rejects_unsafe_generated_reference_destinations(
    bad_reference: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    scratch_root, _, driver_mod, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "differential_driver", monkeypatch
    )
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports)

    source_netlist = scratch_root / cfg.netlist
    source_before = source_netlist.read_bytes()
    gen_before = (cfg.here / "gen.py").read_bytes()

    req_path = scratch_root / cfg.lvs_request
    req_doc = json.loads(req_path.read_text(encoding="utf-8"))
    req_doc["reference"]["netlist"] = bad_reference
    req_path.write_text(json.dumps(req_doc, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(ValueError):
        run_checks_common.load_native_lvs_request(cfg)

    monkeypatch.setattr(sys, "argv", [str(cfg.here / "run_checks.py"), "--record"])
    rc = driver_mod.main(cfg)
    assert rc == 2
    assert capsys.readouterr().err.strip()
    assert captured["commands"] == []
    assert source_netlist.read_bytes() == source_before
    assert (cfg.here / "gen.py").read_bytes() == gen_before


def test_driver_rejects_symlink_generated_reference_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    scratch_root, _, _, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "differential_driver", monkeypatch
    )
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports)

    outside = tmp_path / "outside.spice"
    outside.write_text("* sentinel\n", encoding="utf-8")
    source_netlist = scratch_root / cfg.netlist
    source_before = source_netlist.read_bytes()

    for link_name, target in (
        ("escape-link.spice", outside),
        ("source-link.spice", source_netlist),
    ):
        link_path = cfg.here / link_name
        link_path.symlink_to(target)
        req_path = scratch_root / cfg.lvs_request
        req_doc = json.loads(req_path.read_text(encoding="utf-8"))
        req_doc["reference"]["netlist"] = (
            f"layout/analog/differential_driver/{link_name}"
        )
        req_path.write_text(json.dumps(req_doc, indent=2) + "\n", encoding="utf-8")

        with pytest.raises(ValueError):
            run_checks_common.load_native_lvs_request(cfg)

    assert captured["commands"] == []
    assert outside.read_text(encoding="utf-8") == "* sentinel\n"
    assert source_netlist.read_bytes() == source_before


def test_driver_rejects_destination_sharing_the_source_inode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    scratch_root, _, driver_mod, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "differential_driver", monkeypatch
    )
    source = scratch_root / cfg.netlist
    original = source.read_bytes()
    dest = cfg.here / "lvs-reference.spice"
    dest.unlink()
    dest.hardlink_to(source)

    cfg.derive_lvs_reference = lambda: pytest.fail("unexpected reference generation")
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports)
    monkeypatch.setattr(sys, "argv", [str(cfg.here / "run_checks.py")])
    assert driver_mod.main(cfg) == 2
    assert captured["commands"] == []
    assert source.read_bytes() == original
    assert dest.samefile(source)


def test_driver_publishes_generated_reference_as_a_fresh_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _, fake_pdk, _, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "differential_driver", monkeypatch
    )
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports)
    dest = cfg.here / "lvs-reference.spice"
    previous = b"* previous reference\n"
    dest.write_bytes(previous)
    with dest.open("rb") as old_file:
        _, failures = run_checks_common.run_all(
            cfg, {}, str(fake_pdk), native_lvs=run_checks_common.load_native_lvs_request(cfg)
        )
        assert not failures
        assert old_file.read() == previous
    expected = (ANALOG_DIR / cfg.block / dest.name).read_bytes()
    assert dest.read_bytes() == captured["native_lvs_ref_bytes"] == expected


@pytest.mark.parametrize("symlink_to_source", [False, True], ids=["file", "symlink"])
def test_non_driver_distinct_reference_appears_in_provenance_after_netlist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, symlink_to_source: bool
):
    scratch_root, _, leaf_mod, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "dplus_pullup", monkeypatch
    )
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports)

    custom_rel = "layout/analog/dplus_pullup/custom-ref.spice"
    custom_path = scratch_root / custom_rel
    if symlink_to_source:
        custom_path.symlink_to(scratch_root / cfg.netlist)
    else:
        custom_path.write_text("* custom reference\n", encoding="utf-8")

    req_path = scratch_root / cfg.lvs_request
    req_doc = json.loads(req_path.read_text(encoding="utf-8"))
    req_doc["reference"]["netlist"] = custom_rel
    req_path.write_text(json.dumps(req_doc, indent=2) + "\n", encoding="utf-8")

    monkeypatch.setattr(sys, "argv", [str(cfg.here / "run_checks.py"), "--record"])
    assert leaf_mod.main(cfg) == 0

    assert captured["native_lvs_request"]["reference"]["netlist"] == str(custom_path)
    records = sorted((scratch_root / "flow" / cfg.experiment / "records").glob("2*.md"))
    meta = _extract_meta(records[0])
    assert meta["stages"]["lvs"]["reference"] == custom_rel
    inputs = meta["provenance"]["inputs"]
    input_paths = [entry["path"] for entry in inputs]
    netlist_idx = input_paths.index(cfg.netlist)
    assert input_paths[netlist_idx + 1] == custom_rel
    assert inputs[netlist_idx + 1]["content_hash"] == run_checks_common.sha256_file(
        custom_path
    )


def test_driver_rejects_directory_named_like_spice_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    scratch_root, _, _, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "differential_driver", monkeypatch
    )
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports)

    (cfg.here / "dir.spice").mkdir()
    req_path = scratch_root / cfg.lvs_request
    req_doc = json.loads(req_path.read_text(encoding="utf-8"))
    req_doc["reference"]["netlist"] = "layout/analog/differential_driver/dir.spice"
    req_path.write_text(json.dumps(req_doc, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="directory"):
        run_checks_common.load_native_lvs_request(cfg)
    assert captured["commands"] == []


def test_build_meta_direct_call_records_the_reference_of_the_request_it_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """`build_meta` does not re-read `request-lvs.json`: the reference and
    the request digest it records are the validated request's (issue #1029)."""
    scratch_root, fake_pdk, _, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "differential_driver", monkeypatch
    )
    renamed_rel = "layout/analog/differential_driver/direct-meta-ref.spice"
    (scratch_root / renamed_rel).write_text("* direct meta ref\n", encoding="utf-8")
    req_path = scratch_root / cfg.lvs_request
    req_doc = json.loads(req_path.read_text(encoding="utf-8"))
    req_doc["reference"]["netlist"] = renamed_rel
    req_path.write_text(json.dumps(req_doc, indent=2) + "\n", encoding="utf-8")
    native_lvs = run_checks_common.load_native_lvs_request(cfg)

    reports = {stage: json.loads(text) for stage, text in frozen_reports.items()}
    meta = run_checks_common.build_meta(
        cfg,
        reports,
        str(fake_pdk),
        "20261213-000000-338f1e9-differential_driver",
        None,
        native_lvs=native_lvs,
        git_revision=run_checks_common.run_flow.git_revision(),
    )
    assert native_lvs.reference == renamed_rel
    assert meta["stages"]["lvs"]["reference"] == renamed_rel
    input_paths = [entry["path"] for entry in meta["provenance"]["inputs"]]
    assert input_paths[input_paths.index(cfg.netlist) + 1] == renamed_rel
    by_path = {entry["path"]: entry["content_hash"] for entry in meta["provenance"]["inputs"]}
    assert by_path[cfg.lvs_request] == native_lvs.content_hash
    assert by_path[renamed_rel] == run_checks_common.sha256_file(scratch_root / renamed_rel)


def test_build_meta_binds_erc_spec_digest_to_the_bytes_it_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A spec replaced after its first read must not split the isolation
    declaration from the provenance digest (issue #1808)."""
    scratch_root, fake_pdk, _, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "dplus_pullup", monkeypatch
    )
    spec_path = scratch_root / cfg.erc_spec
    original = spec_path.read_bytes()
    read_bytes = Path.read_bytes

    def replace_after_read(path: Path) -> bytes:
        data = read_bytes(path)
        if path == spec_path:
            path.write_bytes(b'{"ties": [{"isolation_boxes": [[0, 0, 1, 1]]}]}')
        return data

    measured: list[dict] = []

    def record_spec(gds_path: Path, top: str, erc_spec: dict) -> dict:
        measured.append(erc_spec)
        return {}

    native_lvs = run_checks_common.load_native_lvs_request(cfg)
    monkeypatch.setattr(Path, "read_bytes", replace_after_read)
    monkeypatch.setattr(run_checks_common, "measure_isolation_layers", record_spec)
    meta = run_checks_common.build_meta(
        cfg,
        {stage: json.loads(text) for stage, text in frozen_reports.items()},
        str(fake_pdk),
        "20261231-000000-338f1e9-dplus_pullup",
        None,
        native_lvs=native_lvs,
        git_revision=run_checks_common.run_flow.git_revision(),
    )

    assert spec_path.read_bytes() != original
    assert measured == [json.loads(original)]
    by_path = {entry["path"]: entry["content_hash"] for entry in meta["provenance"]["inputs"]}
    assert by_path[cfg.erc_spec] == run_checks_common.sha256_bytes(original)


@pytest.mark.parametrize("leaf", LEAVES)
def test_leaf_cli_help_preserved(leaf: str):
    proc = subprocess.run(
        [sys.executable, str(ANALOG_DIR / leaf / "run_checks.py"), "--help"],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "--record" in proc.stdout
    assert "--supersedes RECORD_ID" in proc.stdout


def test_resolve_supersedes_defaults_to_the_newest_record(tmp_path: Path):
    records = tmp_path / "records"
    records.mkdir()
    for stem in ("20261101-000000-0000000-dplus_pullup", "20261102-000000-0000000-dplus_pullup"):
        (records / f"{stem}.md").write_text("record\n", encoding="utf-8")
    assert (
        run_checks_common.resolve_supersedes(records)
        == "20261102-000000-0000000-dplus_pullup"
    )
    assert run_checks_common.resolve_supersedes(tmp_path / "none") is None


def test_resolve_supersedes_names_an_existing_tip_and_refuses_any_other_id(tmp_path: Path):
    """A forked chain keeps several standing tips and a re-run retires only the
    one its record names (issue #965). The id must be a record of this leaf: an
    unknown one, or another leaf's, would stand as a new tip while the stale one
    it was meant to replace stays standing."""
    records = tmp_path / "records"
    records.mkdir()
    tips = ("20261101-000000-0000000-dplus_pullup", "20261102-000000-0000000-dplus_pullup")
    for stem in tips:
        (records / f"{stem}.md").write_text("record\n", encoding="utf-8")
    assert run_checks_common.resolve_supersedes(records, tips[0]) == tips[0]
    for unknown in ("20261103-000000-0000000-dplus_pullup", "20261101-000000-0000000-se_receiver_dm"):
        with pytest.raises(ValueError, match="--supersedes"):
            run_checks_common.resolve_supersedes(records, unknown)


def test_record_supersedes_the_named_standing_tip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    scratch_root, _, leaf_mod, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "dplus_pullup", monkeypatch
    )
    _install_mock_subprocesses(monkeypatch, frozen_reports)
    records_dir = scratch_root / "flow" / cfg.experiment / "records"
    older, newer = "20261101-000000-0000000-dplus_pullup", "20261102-000000-0000000-dplus_pullup"
    for stem in (older, newer):
        records_dir.mkdir(parents=True, exist_ok=True)
        (records_dir / f"{stem}.md").write_text("record\n", encoding="utf-8")

    monkeypatch.setattr(
        sys,
        "argv",
        [str(cfg.here / "run_checks.py"), "--record", "--supersedes", older],
    )
    assert leaf_mod.main(cfg) == 0

    minted = [p for p in records_dir.glob("2*.md") if p.stem not in (older, newer)]
    assert len(minted) == 1
    assert _extract_meta(minted[0])["supersedes"] == older
    manifest = (records_dir / "MANIFEST.sha256").read_text(encoding="utf-8")
    assert all(f"  {p.name}\n" in manifest for p in records_dir.glob("2*.md"))


@pytest.mark.parametrize("unknown", ["20261101-000000-0000000-dplus_pullup", ""])
def test_record_refuses_an_unknown_supersedes_before_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys, unknown: str
):
    scratch_root, _, leaf_mod, cfg, frozen_reports, _ = _prepare_scratch_leaf(
        tmp_path, "dplus_pullup", monkeypatch
    )
    captured = _install_mock_subprocesses(monkeypatch, frozen_reports)
    monkeypatch.setattr(
        sys,
        "argv",
        [str(cfg.here / "run_checks.py"), "--record", "--supersedes", unknown],
    )
    assert leaf_mod.main(cfg) == 2
    assert "--supersedes" in capsys.readouterr().err
    assert captured["commands"] == []
    assert not (scratch_root / "flow" / cfg.experiment / "records").exists()


def test_supersedes_requires_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    _, _, leaf_mod, cfg, _, _ = _prepare_scratch_leaf(tmp_path, "dplus_pullup", monkeypatch)
    monkeypatch.setattr(sys, "argv", [str(cfg.here / "run_checks.py"), "--supersedes", "x"])
    with pytest.raises(SystemExit) as exc:
        leaf_mod.main(cfg)
    assert exc.value.code == 2
    assert "--supersedes requires --record" in capsys.readouterr().err


@pytest.mark.parametrize("leaf", LEAVES)
def test_leaf_help_does_not_load_the_flow_record_linter(leaf: str) -> None:
    script = run_checks_common.REPO_ROOT / "layout" / "analog" / leaf / "run_checks.py"
    probe = (
        "import runpy, sys\n"
        f"sys.argv = [{str(script)!r}, '--help']\n"
        f"sys.path.insert(0, {str(script.parent)!r})\n"
        "try:\n"
        f"    runpy.run_path({str(script)!r}, run_name='__main__')\n"
        "except SystemExit as exc:\n"
        "    assert exc.code == 0, exc.code\n"
        "else:\n"
        "    raise AssertionError('--help did not exit')\n"
        "assert 'check_records' not in sys.modules\n"
    )
    done = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
