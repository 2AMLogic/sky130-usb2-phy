"""Negative controls for signoff/check.py's artifact-anchored items 9 and 10.

Run: python3 -m pytest signoff/tests -v

Each test works on a throwaway copy of the files the inventories list, so the
real tree is never mutated.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SIGNOFF = Path(__file__).resolve().parent.parent
REAL_ROOT = SIGNOFF.parent


def _load_check():
    spec = importlib.util.spec_from_file_location("signoff_check", SIGNOFF / "check.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["signoff_check"] = module
    spec.loader.exec_module(module)
    return module


def _pinned_klt_skip_reason(check) -> str | None:
    """Why the grader-dependent tests cannot run here: None when the klt on
    PATH is the pinned grader, else the gate's own reason, on one line."""
    problem = check.probe_grader()[0]
    return None if problem is None else " ".join(problem.split())


_KLT_SKIP_REASON = _pinned_klt_skip_reason(_load_check())
needs_pinned_klt = pytest.mark.skipif(
    _KLT_SKIP_REASON is not None,
    reason=_KLT_SKIP_REASON or "klt on PATH is the pinned grader",
)


class _Stage:
    """Copies the real tree's files into a throwaway tree, each once.

    Several items name the same inputs. For example, a leaf GDS is both an
    item 2 inventory member and a native-check input. Each test gets its own
    writable copy of every file (issue #732).
    """

    def __init__(self, real_root: Path, root: Path):
        self._real_root = real_root
        self._root = root
        self._copied: set[Path] = set()

    def adopt(self, directory: Path, ignore: tuple[str, ...] = ()) -> None:
        """Copy a real-tree directory in bulk and count its files as copied."""
        shutil.copytree(directory, self._root / directory.relative_to(self._real_root),
                        ignore=shutil.ignore_patterns(*ignore))
        self._copied.update(
            f for f in directory.rglob("*")
            if f.is_file() and not set(ignore).intersection(f.relative_to(directory).parts)
        )

    def copy(self, source: Path) -> None:
        """Copy a real-tree file to its repository-relative path in the copy."""
        if source not in self._copied:
            self._copied.add(source)
            shutil.copy(source, _mk(self._root / source.relative_to(self._real_root)))


def _stage_tree(root: Path) -> None:
    """Copy the signoff directory and its evidence inputs into root."""
    check = _load_check()
    stage = _Stage(REAL_ROOT, root)
    stage.adopt(SIGNOFF, ignore=("tests",))
    names = [v[0] for v in check.ANCHORED.values()]
    for name in names:
        inventory = json.loads((REAL_ROOT / name).read_text())
        for member in check._members(inventory):
            stage.copy(REAL_ROOT / member["path"])
    for _inventory, envelope_rel in check.ATTESTED.values():
        envelope = json.loads((REAL_ROOT / envelope_rel).read_text())
        for entry in envelope["attestation"]["checks"]:
            if entry["check"] == "present":
                stage.copy(REAL_ROOT / entry["path"])
    manifest = json.loads((REAL_ROOT / "signoff" / "block-manifest.json").read_text())
    for cite in manifest["evidence"][check.ITEM6_ANALOG_KEY]:
        stage.copy(REAL_ROOT / cite["file"])
        if cite.get("artifact_manifest"):
            # Store-pinned: the samples bytes stay in the fleet store, so only
            # the committed store manifest is copied, for the offline pin.
            rel = cite["artifact_manifest"]
            stage.copy(REAL_ROOT / rel)
            continue
        report = REAL_ROOT / cite["file"]
        samples = report.parent / json.loads(report.read_text())["samples"]
        stage.copy(samples)
    # Item-5 analog citations: store-pinned corner reports (issue #458). The
    # verdict envelope is committed and copied; the rest of each run stays in
    # the fleet store, so only its committed store manifest is copied beside it.
    for cite in manifest["evidence"][check.ITEM5_ANALOG_KEY]:
        stage.copy(REAL_ROOT / cite["file"])
        rel = cite["artifact_manifest"]
        stage.copy(REAL_ROOT / rel)
    # Native analog citations (items 3, 4, 11): the cited envelopes, the leaf
    # records dirs (for the latest-record check) and each LVS reference netlist.
    envelope_paths = dict.fromkeys(
        REAL_ROOT / cite["file"]
        for key in check.NATIVE_CITATIONS
        for cite in native_citations(manifest, key)
    )
    for envelope_path in envelope_paths:
        stage.copy(envelope_path)
        if envelope_path.name in check.LVS_ENGINES:
            ref = check._repo_rel(json.loads(envelope_path.read_text())["reference"])
            stage.copy(REAL_ROOT / ref)
    for leaf in check.NATIVE_LEAVES:
        # The gate takes only the greatest record name of each leaf. Ask it
        # here, while check.REPO_ROOT is still the real tree.
        latest = check._latest_leaf_record(leaf, {})
        _mk(root / f"flow/analog-layout-{leaf}/records/{latest}.md").touch()
        gds = f"layout/analog/{leaf}/{leaf}.gds"
        stage.copy(REAL_ROOT / gds)
        erc_spec = f"layout/analog/{leaf}/erc-supply-spec.json"
        stage.copy(REAL_ROOT / erc_spec)
    # Item 2 digital (issue #207): the stream attestation binds the stream and
    # the flow's inputs by hash, and check_item2_digital binds the stream to
    # the latest physical record of the layout-of-record corner.
    stream_envelope = json.loads((REAL_ROOT / check.ITEM2_DIGITAL[1]).read_text())
    for member in stream_envelope["provenance"]["input"]["paths"]:
        rel = member["path"]["path"]
        stage.copy(REAL_ROOT / rel)
    # Digital items 3, 4, 11 (issue #118): the real top's native envelopes and
    # the committed artifacts check_digital_native re-hashes them against.
    for key in check.DIGITAL_CITATIONS:
        for rel in check._cited_files(manifest["evidence"][key]):
            stage.copy(REAL_ROOT / rel)
    for rel in (
        check.DIGITAL_STREAM,
        check.DIGITAL_EXTRACTED,
        check.DIGITAL_ASBUILT,
        check.DIGITAL_NETLIST,
        "layout/erc-supply-spec-usb_utmi_top.json",  # the spec the ERC report pins
    ):
        stage.copy(REAL_ROOT / rel)
    # A digital item 7 citation also needs the post-layout envelopes.
    item7 = manifest["evidence"].get(check.ITEM7_DIGITAL_KEY)
    if item7:
        for name in (
            check.ITEM7_ENVELOPE,
            check.ITEM7_FV_REQUEST,
            check.ITEM7_STA_ENVELOPE,
            check.ITEM7_EXTRACT_ENVELOPE,
        ):
            rel = f"{check.DIGITAL_DIR}/{Path(item7['file']).parent.name}/{name}"
            stage.copy(REAL_ROOT / rel)
    # Items 2 and 7 share a records directory, and the gate reads only the
    # latest record of each kind (issue #1932).
    for stem, _meta in check._latest_digital_records(REAL_ROOT).values():
        stage.copy(REAL_ROOT / check.ITEM2_RECORDS / f"{stem}.md")
    for rel in (check.ITEM7_SDF, check.ITEM7_SPEF, "layout/usb_utmi_top.def"):
        if (REAL_ROOT / rel).is_file():
            stage.copy(REAL_ROOT / rel)
    stage.copy(REAL_ROOT / "spec" / "usb2-phy.md")
    stage.copy(REAL_ROOT / "docs" / "characterization.md")
    # klt resolves a `scope: repo` input path against the repo root it finds
    # from the evidence file; give the copy one.
    (root / ".git").mkdir()


@pytest.fixture(scope="module")
def staged_tree(tmp_path_factory) -> Path:
    """Build the shared tree once. Tests must only modify their own copies."""
    root = tmp_path_factory.mktemp("staged")
    _stage_tree(root)
    return root


@pytest.fixture()
def tree(staged_tree, tmp_path, monkeypatch):
    """Give each test its own writable copy and a fresh checker."""
    shutil.copytree(staged_tree, tmp_path, dirs_exist_ok=True)
    check = _load_check()
    monkeypatch.setattr(check, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(check, "SIGNOFF_DIR", tmp_path / "signoff")
    monkeypatch.setattr(check, "MANIFEST", tmp_path / "signoff" / "block-manifest.json")
    # check_evidence_envelopes globs this constant (derived from the real root
    # at import time); main()-level tests need it pointed at the copy too.
    monkeypatch.setattr(check, "EVIDENCE_DIR", tmp_path / "signoff" / "evidence")
    # A --regen through main() rewrites the report and reads the grader pin:
    # both must land in the copy, never in the real tree.
    monkeypatch.setattr(check, "REPORT", tmp_path / "signoff" / "signoff-report.json")
    monkeypatch.setattr(check, "TOOLCHAIN", tmp_path / "signoff" / "toolchain.json")
    return check, tmp_path


def _mk(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def test_fresh_copy_passes(tree):
    check, _ = tree
    assert check.check_inventory_members()


def test_staging_copies_each_input_once(tmp_path, monkeypatch):
    """Each input copy, native LVS report read and UTMI records scan occurs once."""
    copied = []
    real_copyfile = shutil.copyfile
    check = _load_check()
    records = REAL_ROOT / check.ITEM2_RECORDS
    scanned = _track_scans(monkeypatch, {records})
    manifest = manifest_for(check)
    lvs_reports = {
        REAL_ROOT / cite["file"]
        for key in check.NATIVE_CITATIONS
        for cite in native_citations(manifest, key)
        if Path(cite["file"]).name in check.LVS_ENGINES
    }
    opened = _track_opens(monkeypatch, lvs_reports)

    def copyfile(source, dest, *args, **kwargs):
        # copy, copy2 and copytree all write through copyfile.
        copied.append(str(dest))
        return real_copyfile(source, dest, *args, **kwargs)

    monkeypatch.setattr(shutil, "copyfile", copyfile)
    _stage_tree(tmp_path)
    repeated = sorted({dest for dest in copied if copied.count(dest) > 1})
    assert copied
    assert not repeated, f"copied more than once: {repeated}"
    assert scanned == [records]
    assert sorted(opened) == sorted(lvs_reports)


@pytest.mark.parametrize(
    "mutated",
    [
        "verification/test_usb_rx.py",  # item 9 member
        "sim/smoke-inverter/testbench/tb.json",  # item 9 analog member
        "README.md",  # item 10 member
        "LICENSE",  # item 10 member
        "sim/check_records.py",  # item 10 member, kept pinned by #526 option a
        "sim/harness/append_only.py",  # item 10 member, kept pinned by #526 option a
    ],
)
def test_mutating_an_inventoried_file_fails_the_gate(tree, mutated, capsys):
    check, root = tree
    with (root / mutated).open("a") as handle:
        handle.write("\n// mutated\n")
    assert not check.check_inventory_members()
    assert mutated in capsys.readouterr().err


@pytest.mark.parametrize(
    "unpinned",
    [
        "signoff/check.py",  # the gate's own source
        "flow/check_records.py",  # the flow-side evidence lint
    ],
)
def test_mutating_an_unpinned_gate_source_leaves_the_gate_true(tree, unpinned, capsys):
    """The gate's own source and flow/check_records.py are deliberately not
    item-10 members (operator ruling on #526, option a): each re-pin they
    forced owed a --regen under the pinned grader. Editing either must not
    stale the inventory, and neither may be named in the gate's output."""
    check, root = tree
    shutil.copy(REAL_ROOT / unpinned, _mk(root / unpinned))
    with (root / unpinned).open("a") as handle:
        handle.write("\n# mutated\n")
    assert check.check_inventory_members()
    assert unpinned not in capsys.readouterr().err


def manifest_for(check):
    return json.loads(check.MANIFEST.read_text())


def native_citations(manifest, row):
    entries = manifest["evidence"][row]
    return [part for pair in entries for part in pair] if row == "11.analog" else entries


def test_attested_item1_fresh_copy_passes(tree):
    check, _ = tree
    assert check.check_attested(manifest_for(check))


@pytest.mark.parametrize("mutated", ["rtl/usb_rx_cdc.v", "flow/request-synth-usb_utmi_top.json"])
def test_mutating_an_item1_source_fails_the_gate(tree, mutated, capsys):
    check, root = tree
    with (root / mutated).open("a") as handle:
        handle.write("\n// mutated\n")
    assert not check.check_attested(manifest_for(check))
    assert mutated in capsys.readouterr().err


@pytest.mark.parametrize(
    "edit", ["inventory", "missing_binding", "member_hash", "set_hash", "manifest_pin"]
)
def test_item1_input_set_must_match_the_tree_and_manifest(tree, edit):
    check, root = tree
    manifest = manifest_for(check)
    inventory, evidence = check.ATTESTED["1.digital"]
    envelope = json.loads((root / evidence).read_text())
    binding = envelope["provenance"]["input"]
    if edit == "inventory":
        with (root / inventory).open("a") as handle:
            handle.write(" ")
    elif edit == "missing_binding":
        binding["paths"].pop()
    elif edit == "member_hash":
        binding["paths"][0]["content_hash"] = binding["paths"][1]["content_hash"]
    elif edit == "set_hash":
        binding["content_hash"] = manifest["evidence"]["1.digital"]["content_hash"] = (
            "sha256:" + "0" * 64
        )
    else:
        manifest["evidence"]["1.digital"]["content_hash"] = "sha256:" + "0" * 64
    (root / evidence).write_text(json.dumps(envelope))
    assert not check.check_attested(manifest)


@pytest.mark.parametrize(
    ("envelope_pin", "citation", "expected"),
    [
        ("pin", {"file": "env.json", "content_hash": "pin"}, True),
        ("pin", None, False),
        ("pin", ["env.json", "pin"], False),
        ("pin", {"file": "other.json", "content_hash": "pin"}, False),
        ("pin", {"file": "env.json", "content_hash": "stale"}, False),
        ("stale", {"file": "env.json", "content_hash": "pin"}, False),
    ],
)
def test_the_attested_set_pin_needs_envelope_and_citation(envelope_pin, citation, expected):
    check = _load_check()
    binding = {"content_hash": envelope_pin}
    assert check._pins_attested_set("pin", "env.json", binding, citation) is expected


@pytest.mark.parametrize("caller", ["check_attested", "pins_only"])
def test_each_item1_inventory_is_read_once(tree, monkeypatch, caller):
    """check_attested and the grader-free --pins-only run open each item 1
    inventory exactly once: one read supplies the source and derived-file
    roles and the inventory's sha256 alike."""
    check, root = tree
    inventories = {root / inventory for inventory, _envelope in check.ATTESTED.values()}
    opened = _track_opens(monkeypatch, inventories)
    if caller == "pins_only":
        assert check.main(["--pins-only"]) == 0
    else:
        assert check.check_attested(manifest_for(check))
    assert len(inventories) == 2
    assert sorted(opened) == sorted(inventories)


@pytest.mark.parametrize("key", ["1.digital", "1.analog"])
def test_an_item1_inventory_is_judged_on_the_bytes_it_hashed(tree, monkeypatch, key, capsys):
    """The roles the envelope's present checks are held to come off the same
    bytes whose sha256 joins the attested input set. Read twice, an inventory
    replaced between the reads -- here one with a newline appended on the
    first read and the committed bytes on the second -- parsed to the same
    roles and hashed to the committed digest, and passed."""
    check, root = tree
    inventory, evidence = check.ATTESTED[key]
    path = root / inventory
    committed = path.read_bytes()
    path.write_bytes(committed + b"\n")
    opened = _track_opens(monkeypatch, {path}, committed)
    assert not check.check_attested(manifest_for(check))
    assert opened == [path]
    assert f"must bind every file and {inventory}" in capsys.readouterr().err


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        pytest.param(
            "mode_0", marks=pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-0 file")
        ),
        "malformed",
        "invalid_utf8",
        "utf8_bom",
    ],
)
def test_an_item1_inventory_that_cannot_be_read_fails_on_its_diagnostic(tree, capsys, damage):
    """The one read supplies the roles and the digest alike, so an inventory
    that is missing, unreadable or not UTF-8 JSON fails on its existing
    diagnostic instead of raising out of the gate."""
    check, root = tree
    inventory, evidence = check.ATTESTED["1.digital"]
    path = root / inventory
    if damage == "missing":
        path.unlink()
    elif damage == "mode_0":
        path.chmod(0)
    elif damage == "utf8_bom":
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    elif damage == "invalid_utf8":
        path.write_bytes(path.read_bytes() + b"\xff")
    else:
        path.write_bytes(b"{")
    assert not check.check_attested(manifest_for(check))
    assert f"{inventory} / {evidence}: unreadable" in capsys.readouterr().err


def test_item9_inventory_is_complete_for_the_real_tree():
    check = _load_check()
    inventory = json.loads((REAL_ROOT / check.ANCHORED["9"][0]).read_text())
    assert check.check_item9_complete(list(check._members(inventory)), REAL_ROOT)


def test_repeated_inventory_member_is_hashed_once_per_gate_run(tree, monkeypatch, capsys):
    check, root = tree
    rel = "verification/test_usb_bit_sync.py"
    source = root / rel
    opened = _track_opens(monkeypatch, {source})
    assert check.main(["--pins-only"]) == 0
    assert opened == [source]

    source.write_text("# edited between gate runs\n")
    opened.clear()
    assert check.main(["--pins-only"]) == 1
    assert opened == [source]
    assert capsys.readouterr().err.count(f"inventoried file {rel} changed since") == 2


def test_repeated_inventory_member_is_checked_against_each_pin(tree, capsys):
    check, root = tree
    rel = "verification/test_usb_bit_sync.py"
    path = root / check.ANCHORED["9"][0]
    inventory = json.loads(path.read_text())
    _, second = (member for member in check._members(inventory) if member["path"] == rel)
    second["sha256"] = "sha256:" + "0" * 64
    path.write_text(json.dumps(inventory))

    assert not check.check_inventory_members()
    assert capsys.readouterr().err.count(f"inventoried file {rel} changed since") == 1


@pytest.mark.parametrize(
    "added",
    [
        "verification/test_new_suite.py",  # a new cocotb suite
        "verification/request-new-suite.json",  # its klt request
        "sim/new-block/testbench/tb.json",  # a new analog testbench
    ],
)
def test_an_uninventoried_testbench_fails_the_gate(tree, added, capsys):
    check, root = tree
    assert check.check_inventory_members()
    _mk(root / added).write_text("{}\n")
    assert not check.check_inventory_members()
    assert added in capsys.readouterr().err


def test_item9_completeness_is_judged_on_the_members_that_were_rehashed(tree, monkeypatch, capsys):
    """The rehash sequence parses the item 9 inventory once, and the list it
    proves complete is the one whose member hashes it re-checked. Parsed
    twice, an inventory whose first parse -- the re-hashed one -- came back
    empty passed: zero members re-hashed, every path found by the second
    parse. The one parse re-hashes nothing and fails on every testbench the
    tree holds."""
    check, root = tree
    name = check.ANCHORED["9"][0]
    parsed = _track_json_reads(monkeypatch, root / name, {"testbenches": []})
    assert not check.run_rehash_checks(manifest_for(check))
    assert parsed == [root / name]
    err = capsys.readouterr().err
    expected = check.expected_item9_files(root)
    assert expected
    for path in expected:
        assert f"{name}: {path} is a testbench file but is not inventoried" in err


def test_a_stale_member_and_an_uninventoried_testbench_are_both_reported(tree, capsys):
    """A listed file whose hash fails does not skip completeness: the one
    pass reports the stale member and the uninventoried testbench alike."""
    check, root = tree
    stale = "verification/test_usb_rx.py"
    with (root / stale).open("a") as handle:
        handle.write("\n# mutated\n")
    added = "verification/test_new_suite.py"
    _mk(root / added).write_text("{}\n")
    assert not check.check_inventory_members()
    err = capsys.readouterr().err
    assert f"inventoried file {stale} changed since the inventory was taken" in err
    assert f"{added} is a testbench file but is not inventoried" in err


# --- one read per anchored evidence envelope (issue #632) ---------------------
#
# The rehash sequence judges an anchored envelope twice: its pinned hash
# against the inventory and the manifest (the generic freshness check), and
# its item number, inventory binding and citation path (the anchored
# check). Both run on the one parse, so the binding is judged on the
# version whose pin was verified, and each required envelope is read even
# when the evidence directory is gone.

ANCHORED_ITEMS = ["2.analog", "9", "10"]


def test_rehash_reads_each_anchored_and_attested_envelope_once(tree, monkeypatch):
    """The anchored checks share a read, and only the attestation checks
    open the attested envelopes."""
    check, root = tree
    envelopes = {root / entry[1] for entry in check.ANCHORED.values()}
    envelopes.update(root / envelope for _, envelope in check.ATTESTED.values())
    envelopes.add(root / check.ITEM2_DIGITAL[1])
    opened = _track_opens(monkeypatch, envelopes)
    assert check.run_rehash_checks(manifest_for(check))
    assert len(envelopes) == 6
    assert sorted(opened) == sorted(envelopes)


@pytest.mark.parametrize("item", ANCHORED_ITEMS)
@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        ("inventory_pin", "now hashes to"),
        ("manifest_pin", "the manifest pins"),
        ("item_number", "must declare t1_item"),
        ("inventory_source", "must name its inventory"),
        ("inventory_binding", "and bind"),
        ("citation_path", "must cite"),
    ],
)
def test_each_envelope_validation_independently_rejects_an_invalid_fixture(
    tree, item, edit, expected, capsys
):
    """Generic freshness against the inventory pin and against the manifest
    pin; the anchored item number, inventory source, binding and citation
    path: each alone fails the gate, its diagnostic the only one reported."""
    check, root = tree
    rel = check.ANCHORED[item][1]
    manifest = manifest_for(check)
    envelope = json.loads((root / rel).read_text())
    bogus = "sha256:" + "0" * 64
    if edit == "inventory_pin":
        # Envelope and manifest move together, as a --regen writes them, so
        # only the comparison with the inventory's real hash can fail.
        envelope["provenance"]["input"]["content_hash"] = bogus
        manifest["evidence"][item]["content_hash"] = bogus
    elif edit == "manifest_pin":
        manifest["evidence"][item]["content_hash"] = bogus
    elif edit == "item_number":
        envelope["t1_item"] = 99
    elif edit == "inventory_source":
        inventory = check.ANCHORED[item][0]
        other = "signoff/inventory/other.json"
        shutil.copyfile(root / inventory, root / other)
        envelope["source"] = other
    elif edit == "inventory_binding":
        envelope["provenance"]["input"]["path"]["path"] = "signoff/inventory/other.json"
    else:
        manifest["evidence"][item]["file"] = "signoff/evidence/other.json"
    (root / rel).write_text(json.dumps(envelope))

    assert not check.check_evidence_envelopes(manifest)
    failures = [
        line for line in capsys.readouterr().err.splitlines() if line.startswith("FAIL ")
    ]
    assert len(failures) == 1
    assert rel in failures[0] and expected in failures[0]


def test_a_stale_pin_and_a_broken_binding_are_both_reported(tree, capsys):
    """A generic freshness failure on an envelope does not skip its anchored
    checks: the one pass reports both against the same parse."""
    check, root = tree
    rel = check.ANCHORED["10"][1]
    envelope = json.loads((root / rel).read_text())
    envelope["t1_item"] = 11
    (root / rel).write_text(json.dumps(envelope))
    with (root / check.ANCHORED["10"][0]).open("a") as handle:
        handle.write(" ")
    assert not check.check_evidence_envelopes(manifest_for(check))
    err = capsys.readouterr().err
    assert f"{rel}: pinned" in err and "now hashes to" in err
    assert f"{rel}: must declare t1_item 10" in err


@pytest.mark.parametrize("item", ANCHORED_ITEMS)
def test_a_missing_anchored_envelope_fails_the_gate(tree, item, capsys):
    """A required envelope nothing discovers any more is still read for its
    own sake: the gate fails on its diagnostic instead of skipping it."""
    check, root = tree
    rel = check.ANCHORED[item][1]
    (root / rel).unlink()
    assert not check.run_rehash_checks(manifest_for(check))
    assert f"{rel}: unreadable" in capsys.readouterr().err


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-0 file")
@pytest.mark.parametrize("item", ANCHORED_ITEMS)
def test_an_unreadable_anchored_envelope_fails_the_gate(tree, item, capsys):
    """A required envelope that cannot be read is neither fresh nor bound:
    the gate fails on its diagnostic instead of skipping it."""
    check, root = tree
    rel = check.ANCHORED[item][1]
    (root / rel).chmod(0)
    assert not check.run_rehash_checks(manifest_for(check))
    assert f"{rel}: unreadable" in capsys.readouterr().err


def test_an_absent_evidence_directory_fails_on_every_anchored_envelope(tree, capsys):
    """With no evidence directory there is nothing to discover, so each of
    the three required envelopes is read because it is required: the gate
    fails on all three rather than vacuously on none."""
    check, root = tree
    shutil.rmtree(check.EVIDENCE_DIR)
    assert not check.run_rehash_checks(manifest_for(check))
    err = capsys.readouterr().err
    for _, rel, _ in check.ANCHORED.values():
        assert f"{rel}: unreadable" in err


@needs_pinned_klt
@pytest.mark.parametrize("item", ["9", "10"])
def test_grader_renders_stale_when_the_bound_inventory_moves(tree, item):
    """Changing the audited artifact without re-pinning is stale_evidence."""
    check, root = tree
    inventory = root / check.ANCHORED[item][0]
    inventory.write_text(inventory.read_text() + " ")
    proc = subprocess.run(
        ["klt", "signoff", "--manifest", "signoff/block-manifest.json", "--format", "json"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    report = json.loads(proc.stdout)
    rows = [i for i in report["items"] if i["tier"] == "T1" and i["id"] == int(item)]
    assert rows and all(r["reason"] == "stale_evidence" for r in rows)


# --- one read per anchored inventory (issue #657) ------------------------------
#
# A rehash run judges each anchored inventory twice: the generic envelope
# check hashes it against the envelope's and the manifest's pins, and
# check_inventory_members parses it and re-hashes the files it lists. Both
# judge one read of the file, so the member list that is verified is the one
# the pinned bytes list. --regen's refresh reads each inventory once as well
# (issue #676): the members are re-hashed from that read and the pin it
# publishes is the digest of those same bytes. Every read of an inventory
# goes through Path.open, so that is where these tests count and swap.


def _anchored_inventories(check, root: Path) -> dict[str, Path]:
    return {name: root / name for name, _envelope, _claim in check.ANCHORED.values()}


def _inventory_without_readme(path: Path) -> dict:
    """The item 10 inventory as it would read with README.md no longer listed."""
    inventory = json.loads(path.read_text())
    for artifact in inventory["artifacts"]:
        artifact["members"] = [m for m in artifact["members"] if m["path"] != "README.md"]
    return inventory


def _item9_inventory_without(path: Path, testbench: str) -> dict:
    """The item 9 inventory as it would read with one testbench no longer listed."""
    inventory = json.loads(path.read_text())
    inventory["testbenches"] = [t for t in inventory["testbenches"] if t["id"] != testbench]
    return inventory


@pytest.mark.parametrize(
    "caller",
    [
        "run_rehash_checks",
        "check_evidence_envelopes",
        "check_inventory_members",
        "refresh_anchored",
        "pins_only",
    ],
)
def test_each_anchored_inventory_is_read_once(tree, monkeypatch, caller):
    """One gate run opens each of the three anchored inventories exactly once,
    though the envelope check hashes it and the member check parses it; called
    standalone, each check takes its own single read, --regen's refresh reads
    it once to re-hash its members and derive its pin, and --pins-only, which
    is the same loop, no more."""
    check, root = tree
    inventories = _anchored_inventories(check, root)
    opened = _track_opens(monkeypatch, set(inventories.values()))
    if caller == "run_rehash_checks":
        assert check.run_rehash_checks(manifest_for(check))
    elif caller == "check_evidence_envelopes":
        assert check.check_evidence_envelopes(manifest_for(check))
    elif caller == "check_inventory_members":
        assert check.check_inventory_members()
    elif caller == "refresh_anchored":
        check.refresh_anchored(manifest_for(check))
    else:
        assert check.main(["--pins-only"]) == 0
    assert len(inventories) == 3
    assert sorted(opened) == sorted(inventories.values())


@pytest.mark.parametrize("item", ANCHORED_ITEMS)
def test_an_anchored_source_alias_uses_the_saved_inventory(tree, monkeypatch, item):
    check, root = tree
    name, rel, _claim = check.ANCHORED[item]
    envelope_path = root / rel
    envelope = json.loads(envelope_path.read_text())
    alias = f"signoff/evidence/../inventory/{Path(name).name}"
    envelope["source"] = alias
    envelope_path.write_text(json.dumps(envelope))
    opened = _track_opens(monkeypatch, {root / name, root / alias})

    assert check.run_rehash_checks(manifest_for(check))
    assert opened == [root / name]


def test_an_anchored_inventory_is_judged_on_the_bytes_it_hashed(tree, monkeypatch, capsys):
    """The members re-hashed are the ones the pinned bytes list. Read twice,
    an inventory whose first read -- the one hashed against the envelope's
    pin -- returned the committed bytes and whose second returned a
    replacement that no longer lists the edited README.md passed the gate:
    the pin matched on bytes the member list never came from. The one read
    keeps the committed bytes for both checks and reports the stale README."""
    check, root = tree
    name = check.ANCHORED["10"][0]
    path = root / name
    replacement = json.dumps(_inventory_without_readme(path), indent=2) + "\n"
    with (root / "README.md").open("a") as handle:
        handle.write("\n")
    opened = _track_opens(monkeypatch, {path}, replacement.encode())
    assert not check.run_rehash_checks(manifest_for(check))
    assert opened == [path]
    err = capsys.readouterr().err
    assert f"{name}: inventoried file README.md changed since the inventory was taken" in err
    assert f"{check.ANCHORED['10'][1]}: pinned" not in err


def test_a_second_gate_run_sees_an_inventory_replaced_since_the_first(tree, capsys):
    """Nothing of the read is kept between invocations: an inventory replaced
    after one passing run is read anew by the next, which hashes the
    replacement against the envelope's pin and re-hashes the files it lists."""
    check, root = tree
    manifest = manifest_for(check)
    assert check.run_rehash_checks(manifest)
    name, envelope = check.ANCHORED["10"][0], check.ANCHORED["10"][1]
    replacement = _inventory_without_readme(root / name)
    (root / name).write_text(json.dumps(replacement, indent=2) + "\n")
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest)
    captured = capsys.readouterr()
    listed = len(list(check._members(replacement)))
    assert f"{envelope}: pinned" in captured.err and "now hashes to" in captured.err
    assert f"ok   {name}: {listed} inventoried files re-hash" in captured.out
    assert f"{name}: " not in captured.err


@pytest.mark.parametrize(
    ("damage", "on_envelope"),
    [
        ("missing", "source {name!r} does not exist"),
        pytest.param(
            "mode_0",
            "source {name!r} is unreadable",
            marks=pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-0 file"),
        ),
        ("malformed", "pinned"),
        ("invalid_utf8", "pinned"),
    ],
)
def test_an_anchored_inventory_that_cannot_be_read_fails_both_checks(
    tree, capsys, damage, on_envelope
):
    """The one read supplies the envelope's digest and the member list alike,
    so an inventory that is missing, unreadable or not UTF-8 JSON has
    neither: the gate fails on the members' unreadable diagnostic and on the
    envelope's own, instead of raising out of the gate."""
    check, root = tree
    name, envelope = check.ANCHORED["10"][0], check.ANCHORED["10"][1]
    path = root / name
    if damage == "missing":
        path.unlink()
    elif damage == "mode_0":
        path.chmod(0)
    elif damage == "invalid_utf8":
        path.write_bytes(path.read_bytes() + b"\xff")
    else:
        path.write_bytes(b"{")
    assert not check.run_rehash_checks(manifest_for(check))
    err = capsys.readouterr().err
    assert f"{name}: unreadable" in err
    assert f"{envelope}: " + on_envelope.format(name=name) in err


def test_a_damaged_inventory_is_reported_though_its_envelope_cannot_be_read(tree, capsys):
    """Each inventory is read for its own sake, whatever its envelope did:
    with the item 10 envelope gone the inventory is still parsed, and one
    that is malformed fails on its own diagnostic too."""
    check, root = tree
    name, envelope = check.ANCHORED["10"][0], check.ANCHORED["10"][1]
    (root / envelope).unlink()
    (root / name).write_bytes(b"{")
    assert not check.run_rehash_checks(manifest_for(check))
    err = capsys.readouterr().err
    assert f"{envelope}: unreadable" in err
    assert f"{name}: unreadable" in err


@pytest.mark.parametrize(
    ("caller", "diagnostic"),
    [
        ("check_evidence_envelopes", "{envelope}: pinned"),
        ("check_inventory_members", "{name}: unreadable"),
    ],
)
def test_a_standalone_check_reads_the_inventories_itself(
    tree, monkeypatch, capsys, caller, diagnostic
):
    """Called outside run_rehash_checks, each check takes its own read of
    every inventory and keeps nothing for its next call: an inventory damaged
    between two standalone calls is reported by the second, in that check's
    own words."""
    check, root = tree
    manifest = manifest_for(check)

    def run():
        if caller == "check_evidence_envelopes":
            return check.check_evidence_envelopes(manifest)
        return check.check_inventory_members()

    inventories = _anchored_inventories(check, root)
    opened = _track_opens(monkeypatch, set(inventories.values()))
    assert run()
    assert sorted(opened) == sorted(inventories.values())
    name, envelope = check.ANCHORED["10"][0], check.ANCHORED["10"][1]
    (root / name).write_bytes(b"{")
    capsys.readouterr()
    assert not run()
    assert diagnostic.format(name=name, envelope=envelope) in capsys.readouterr().err


def _manifest(root: Path) -> dict:
    return json.loads((root / "signoff" / "block-manifest.json").read_text())


def test_item6_binding_passes_on_the_real_tree(tree):
    check, root = tree
    assert check.check_item6_binding(_manifest(root), root)


def test_editing_the_spec_markdown_fails_the_item6_gate(tree, capsys):
    check, root = tree
    with (root / "spec" / "usb2-phy.md").open("a") as handle:
        handle.write("\nA new row.\n")
    assert not check.check_item6_binding(_manifest(root), root)
    assert "now hashes to" in capsys.readouterr().err


@pytest.mark.parametrize("edit", ["drop", "add"])
def test_a_statement_row_mismatch_fails_the_item6_gate(tree, edit, capsys):
    check, root = tree
    path = root / check.ITEM6_STATEMENT
    statement = json.loads(path.read_text())
    if edit == "drop":
        statement["rows"].pop()
    else:
        statement["rows"].append({"id": "extra-row", "class": "x", "reason": "y"})
    path.write_text(json.dumps(statement))
    assert not check.check_item6_binding(_manifest(root), root)
    assert "must account for exactly the rows" in capsys.readouterr().err


# --- one read of the item-6 digital statement per gate run (issue #679) ------
#
# The rehash sequence judges the item-6 digital statement twice: the generic
# evidence scan opens every top-level evidence JSON, the statement among
# them, to decide whether the generic freshness checks apply, and
# check_item6_binding holds the statement's rows to the rows file's. Both run
# on the one parse run_rehash_checks takes up front, so the rows judged are
# the ones the scan looked at. Called standalone, each check reads the
# statement itself, and the next pass opens it afresh.


def _statement_versions(check, root: Path) -> dict[str, dict]:
    """Two statements built from the committed one: one with no rows, and one
    keeping every row while declaring itself a generic envelope that names no
    source. Neither passes the gate when both checks see it."""
    committed = json.loads((root / check.ITEM6_STATEMENT).read_text())
    return {"no-rows": {"rows": []}, "sourceless-generic": dict(committed, kind="generic")}


_SOURCELESS = 'a generic envelope must name the artifact it wraps in "source"'
_NO_ROWS = "must account for exactly the rows"


@pytest.mark.parametrize("caller", ["run_rehash_checks", "pins_only"])
def test_one_gate_run_reads_the_item6_statement_once(tree, monkeypatch, caller):
    """A passing run opens the statement exactly once though the scan and the
    row check both look at it; --pins-only, the same loop, no more."""
    check, root = tree
    statement = root / check.ITEM6_STATEMENT
    opened = _track_opens(monkeypatch, {statement})
    if caller == "pins_only":
        assert check.main(["--pins-only"]) == 0
    else:
        assert check.run_rehash_checks(manifest_for(check))
    assert opened == [statement]


def test_the_item6_rows_are_judged_on_the_statement_the_scan_saw(tree, monkeypatch, capsys):
    """The rows held to the rows file come from the one parse the scan looked
    at. Read twice, a statement whose first read -- the scan's -- held no
    rows and whose second -- the row check's -- held every row of a
    sourceless generic envelope passed the gate: the scan saw no generic
    envelope to verify, and the row check every row it wanted. The one read
    keeps the rowless version for both and reports the missing rows."""
    check, root = tree
    statement = root / check.ITEM6_STATEMENT
    versions = _statement_versions(check, root)
    statement.write_text(json.dumps(versions["no-rows"]))
    opened = _track_opens(
        monkeypatch, {statement}, json.dumps(versions["sourceless-generic"]).encode()
    )
    assert not check.run_rehash_checks(manifest_for(check))
    assert opened == [statement]
    err = capsys.readouterr().err
    assert f"{check.ITEM6_STATEMENT}: {_NO_ROWS} of {check.ITEM6_SPEC}" in err
    assert _SOURCELESS not in err


@pytest.mark.parametrize(
    ("version", "reported", "unreported"),
    [
        ("sourceless-generic", _SOURCELESS, _NO_ROWS),
        ("no-rows", _NO_ROWS, _SOURCELESS),
    ],
)
def test_a_second_gate_run_sees_the_item6_statement_replaced_since_the_first(
    tree, capsys, version, reported, unreported
):
    """Nothing of the parse is kept between invocations: a statement replaced
    after one passing run is read anew by the next, and the check the
    replacement concerns reports it -- the scan a sourceless generic
    envelope, the row check a statement with no rows -- and the other passes
    on the same parse."""
    check, root = tree
    manifest = manifest_for(check)
    assert check.run_rehash_checks(manifest)
    replaced = _statement_versions(check, root)[version]
    (root / check.ITEM6_STATEMENT).write_text(json.dumps(replaced))
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest)
    err = capsys.readouterr().err
    assert f"{check.ITEM6_STATEMENT}: {reported}" in err
    assert unreported not in err


@pytest.mark.parametrize(
    ("damage", "discovered"),
    [
        ("missing", False),
        pytest.param(
            "mode_0", True, marks=pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-0 file")
        ),
        ("malformed", True),
        ("invalid_utf8", True),
    ],
)
def test_an_item6_statement_that_cannot_be_read_fails_the_gate(
    tree, monkeypatch, capsys, damage, discovered
):
    """The one read supplies the scan and the row check alike, so a statement
    that is missing, unreadable or not JSON fails the gate on each check's
    own diagnostic, from a single open. A missing statement is nothing the
    scan discovers: only the row check reports it."""
    check, root = tree
    path = root / check.ITEM6_STATEMENT
    if damage == "missing":
        path.unlink()
    elif damage == "mode_0":
        path.chmod(0)
    elif damage == "invalid_utf8":
        path.write_bytes(path.read_bytes() + b"\xff")
    else:
        path.write_bytes(b"{")
    opened = _track_opens(monkeypatch, {path})
    assert not check.run_rehash_checks(manifest_for(check))
    assert opened == [path]
    err = capsys.readouterr().err
    assert "item 6 (digital): rows file or statement unreadable" in err
    scanned = f"{check.ITEM6_STATEMENT}: unreadable" in err
    assert scanned is discovered


@pytest.mark.parametrize(
    ("caller", "version", "reported"),
    [
        ("check_evidence_envelopes", "sourceless-generic", _SOURCELESS),
        ("check_item6_binding", "no-rows", _NO_ROWS),
    ],
)
def test_a_standalone_item6_check_reads_the_statement_itself(
    tree, monkeypatch, capsys, caller, version, reported
):
    """Called outside run_rehash_checks, each check takes its own read of the
    statement and keeps nothing for its next call: a statement replaced
    between two standalone calls is judged as it stands by the second."""
    check, root = tree
    statement = root / check.ITEM6_STATEMENT
    replaced = _statement_versions(check, root)[version]
    probe = getattr(check, caller)
    opened = _track_opens(monkeypatch, {statement})
    assert probe(manifest_for(check))
    assert opened == [statement]
    statement.write_text(json.dumps(replaced))
    opened.clear()
    capsys.readouterr()
    assert not probe(manifest_for(check))
    assert opened == [statement]
    assert reported in capsys.readouterr().err


@pytest.mark.parametrize(
    ("caller", "version", "reported"),
    [
        ("check_evidence_envelopes", "sourceless-generic", _SOURCELESS),
        ("check_item6_binding", "no-rows", _NO_ROWS),
    ],
)
def test_each_item6_check_judges_the_statement_it_is_handed(
    tree, monkeypatch, capsys, caller, version, reported
):
    """What a check is handed is what it judges: handed the pass's parse of
    the statement, each check reports on that object and opens nothing."""
    check, root = tree
    statement = _statement_versions(check, root)[version]
    opened = _track_opens(monkeypatch, {root / check.ITEM6_STATEMENT})
    manifest = manifest_for(check)
    if caller == "check_evidence_envelopes":
        assert not check.check_evidence_envelopes(manifest, statement=statement)
    else:
        assert not check.check_item6_binding(manifest, root, statement=statement)
    assert opened == []
    assert reported in capsys.readouterr().err


def test_editing_the_spec_markdown_fails_the_item6_analog_gate(tree, capsys):
    check, root = tree
    with (root / "spec" / "usb2-phy.md").open("a") as handle:
        handle.write("\nA new row.\n")
    assert not check.check_item6_analog(_manifest(root), root)
    assert "now hashes to" in capsys.readouterr().err


def test_a_drifted_cited_samples_document_fails_the_item6_analog_gate(tree, capsys):
    check, root = tree
    cite = _manifest(root)["evidence"][check.ITEM6_ANALOG_KEY][0]
    report = root / cite["file"]
    samples = report.parent / json.loads(report.read_text())["samples"]
    with samples.open("a") as handle:
        handle.write("\n")
    assert not check.check_item6_analog(_manifest(root), root)
    assert "samples document now hashes to" in capsys.readouterr().err


def test_a_numeric_samples_field_is_not_a_filename(tree, capsys):
    """A committed-report citation takes only a string as its samples
    reference, as the grader does: a file named like the number is not read,
    by the gate or by --regen."""
    check, root = tree
    manifest = _manifest(root)
    cite = manifest["evidence"][check.ITEM6_ANALOG_KEY][0]
    assert "artifact_manifest" not in cite
    report = root / cite["file"]
    report.write_text(json.dumps({**json.loads(report.read_text()), "samples": 123}))
    (report.parent / "123").write_text("{}\n")
    before = cite["content_hash"]

    assert check.item6_yield_pin(root, cite)[0] is None
    assert not check.check_item6_analog(manifest, root)
    assert "the samples document it names is unreadable" in capsys.readouterr().err
    check.refresh_item6(manifest)
    assert cite["content_hash"] == before


@pytest.fixture(params=["5.analog", "6.analog"])
def analog_row_gate(tree, request):
    check, root = tree
    key = request.param
    gates = {
        check.ITEM5_ANALOG_KEY: check.check_item5_analog,
        check.ITEM6_ANALOG_KEY: check.check_item6_analog,
    }
    return key, _manifest(root), gates[key]


@pytest.mark.parametrize("edit", ["drop", "add"])
def test_a_declared_row_mismatch_fails_the_analog_gate(analog_row_gate, edit, capsys):
    key, manifest, gate = analog_row_gate
    declared = manifest["spec_rows"][key]
    if edit == "drop":
        declared.pop()
    else:
        declared.append({"id": "6-99"})
    assert not gate(manifest)
    assert f"spec_rows.{key} must equal the rows" in capsys.readouterr().err


def test_malformed_citation_does_not_hide_a_later_stale_pin(analog_row_gate, capsys):
    key, manifest, gate = analog_row_gate
    cite = manifest["evidence"][key][0]
    cite["content_hash"] = "stale"
    manifest["evidence"][key] = [None, cite]

    assert not gate(manifest)
    errors = capsys.readouterr().err.splitlines()
    rel, report = ("", "sim corner") if key == "5.analog" else (None, "yield")
    assert errors[:2] == [
        f"FAIL {rel}: must cite declared rows only; undeclared none cited",
        f"FAIL a {key} citation must name its committed klt {report} report ('file')",
    ]
    assert "pinned to stale" in errors[2]


@pytest.mark.parametrize(
    ("rows", "diagnostic"),
    [
        (["6-99", "6-98"], "['6-98', '6-99']"),
        ([], "none cited"),
    ],
)
def test_invalid_citation_rows_still_allow_pin_checks(
    analog_row_gate, rows, diagnostic, capsys
):
    key, manifest, gate = analog_row_gate
    cite = manifest["evidence"][key][0]
    cite["rows"] = rows
    row_error = (
        f"FAIL {cite['file']}: must cite declared rows only; undeclared {diagnostic}"
    )
    assert not gate(manifest)
    assert row_error in capsys.readouterr().err.splitlines()

    expected_pin = cite["content_hash"]
    cite["content_hash"] = "sha256:" + "0" * 64
    assert not gate(manifest)
    errors = capsys.readouterr().err.splitlines()
    assert row_error in errors
    pin_error = f"FAIL {cite['file']}: pinned to {cite['content_hash']}"
    assert any(line.startswith(pin_error) and expected_pin in line for line in errors)


# --- store-pinned item-6 citations (issue #331) -----------------------------
#
# The driver-matching and pull-up reports are committed, but their samples
# documents live in the fleet artifact store: a citation pins the samples
# entry's recorded sha256 through a committed manifests/artifacts/*.manifest.json
# (klayout-tools#5963). All store-shape tests run offline and write no samples
# bytes -- the shape's whole point is that none are needed. check_item6_analog
# resolves a citation's expected hash through one function, item6_yield_pin,
# which first binds the committed report to the stored yield entry; --regen
# uses the same function (issue #542), so a report that is not the stored
# verdict keeps its stale pin instead of being re-pinned from the store.

STORE_RECORD = "bench/20261115-000000-abc1234"
STORE_SAMPLES_SHA = "b" * 64
STORE_MANIFEST = "manifests/artifacts/bench-20261115-000000-abc1234.manifest.json"
STORE_MEMBER = f"{STORE_RECORD}/m-tt.samples.json"
STORE_YIELD_MEMBER = f"{STORE_RECORD}/m-tt.yield.json"
STORE_ENVELOPE = "signoff/evidence/bench/m-tt.yield.json"
STORE_ENVELOPE_TEXT = json.dumps({"samples": "m-tt.samples.json", "status": "pass"}) + "\n"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _store_entries(yield_sha: str | None = None) -> list[dict]:
    return [
        {"sha256": yield_sha or _sha(STORE_ENVELOPE_TEXT), "size": 10, "name": STORE_YIELD_MEMBER},
        {"sha256": STORE_SAMPLES_SHA, "size": 10, "name": STORE_MEMBER},
    ]


def _add_store_manifest(
    root: Path,
    rel: str = STORE_MANIFEST,
    entries: list | None = None,
) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema_version": 1, "entries": _store_entries() if entries is None else entries}))
    return rel


def _append_citation(root: Path, cite: dict) -> None:
    path = root / "signoff" / "block-manifest.json"
    manifest = json.loads(path.read_text())
    manifest["evidence"]["6.analog"] = manifest["evidence"]["6.analog"] + [cite]
    path.write_text(json.dumps(manifest))


def _add_store_citation(root: Path, envelope: str = STORE_ENVELOPE_TEXT, entries: list | None = None, **overrides) -> dict:
    """A well-formed store-pinned citation on a fresh copy, then `overrides`.

    The committed report's own sha256 is what the store manifest records for
    its yield entry, so the pair is consistent unless a test breaks one side.
    """
    _mk(root / STORE_ENVELOPE).write_text(envelope)
    _add_store_manifest(root, entries=entries)
    cite = {
        "file": STORE_ENVELOPE,
        "artifact_manifest": STORE_MANIFEST,
        "artifact_member": STORE_MEMBER,
        "content_hash": f"sha256:{STORE_SAMPLES_SHA}",
        "rows": ["6-14"],
    }
    cite.update(overrides)
    _append_citation(root, cite)
    return cite


def test_a_store_pinned_citation_passes_offline(tree):
    check, root = tree
    _add_store_citation(root)
    assert not (root / STORE_ENVELOPE).parent.joinpath("m-tt.samples.json").exists()
    assert check.check_item6_analog(_manifest(root), root)


def test_prefixed_store_digests_resolve_alongside_malformed_rows(tree):
    check, root = tree
    entries = _store_entries()
    for entry in entries:
        entry["sha256"] = f"sha256:{entry['sha256']}"
    entries.extend([None, {"name": [STORE_MEMBER], "sha256": STORE_SAMPLES_SHA}])
    cite = _add_store_citation(root, entries=entries)
    assert check.item6_yield_pin(root, cite) == (cite["content_hash"], "")


def test_the_real_trees_store_pinned_citations_carry_no_samples_bytes(tree):
    """Every store-pinned citation in the committed manifest resolves with
    nothing next to its report but the report: the fixture copies no samples
    document for one, and the gate still passes on the copy."""
    check, root = tree
    cites = [c for c in _manifest(root)["evidence"][check.ITEM6_ANALOG_KEY] if c.get("artifact_manifest")]
    assert len(cites) == 10
    for cite in cites:
        assert (root / cite["artifact_manifest"]).is_file()
        assert not (root / cite["file"]).parent.joinpath(Path(cite["artifact_member"]).name).exists()
    assert check.check_item6_analog(_manifest(root), root)


def test_a_store_citation_missing_its_samples_entry_fails(tree, capsys):
    check, root = tree
    _add_store_citation(root, entries=[_store_entries()[0]])
    assert not check.check_item6_analog(_manifest(root), root)
    err = capsys.readouterr().err
    assert f"{STORE_MANIFEST}#{STORE_MEMBER}" in err
    assert "unreadable or inconsistent" in err


def test_a_store_citation_missing_its_yield_entry_fails(tree, capsys):
    """The committed report is bound to the stored yield entry; without
    that entry the binding cannot be checked."""
    check, root = tree
    _add_store_citation(root, entries=[_store_entries()[1]])
    assert not check.check_item6_analog(_manifest(root), root)
    assert "yield entry paired with the samples member" in capsys.readouterr().err


def test_a_store_citation_pinned_to_a_moved_entry_fails(tree, capsys):
    check, root = tree
    _add_store_citation(root, content_hash="sha256:" + "c" * 64)
    assert not check.check_item6_analog(_manifest(root), root)
    err = capsys.readouterr().err
    assert "store manifest records" in err and "append-only" in err


def test_a_store_citation_whose_manifest_is_missing_fails(tree):
    check, root = tree
    _add_store_citation(root)
    (root / STORE_MANIFEST).unlink()
    assert not check.check_item6_analog(_manifest(root), root)


def test_a_store_citation_whose_manifest_is_outside_the_store_dir_fails(tree):
    """Only manifests/artifacts/ is the committed record of the store; a
    manifest parked anywhere else pins nothing."""
    check, root = tree
    _add_store_citation(root, artifact_manifest=STORE_MANIFEST.replace("manifests/artifacts/", "evidence/"))
    _add_store_manifest(root, rel="evidence/bench-20261115-000000-abc1234.manifest.json")
    assert not check.check_item6_analog(_manifest(root), root)


def test_a_store_citation_without_a_pin_fails(tree, capsys):
    check, root = tree
    _add_store_citation(root, content_hash=None)
    assert not check.check_item6_analog(_manifest(root), root)
    assert "must pin its samples document's content_hash" in capsys.readouterr().err


@pytest.mark.parametrize("edit", ["drop_manifest", "drop_member"])
def test_a_store_citation_naming_only_one_store_key_fails(tree, edit, capsys):
    check, root = tree
    overrides = {"artifact_manifest": None} if edit == "drop_manifest" else {"artifact_member": None}
    _add_store_citation(root, **overrides)
    assert not check.check_item6_analog(_manifest(root), root)
    assert "never one alone" in capsys.readouterr().err


def test_a_member_naming_the_yield_entry_fails(tree, capsys):
    """The member is the SAMPLES entry; naming the yield entry instead pins
    the report's own sha256, not the samples document's."""
    check, root = tree
    _add_store_citation(root, artifact_member=STORE_YIELD_MEMBER)
    assert not check.check_item6_analog(_manifest(root), root)
    assert "must be the full store name of the samples entry" in capsys.readouterr().err


def test_a_non_string_member_fails_rather_than_raising(tree, capsys):
    """`artifact_member` is whatever the manifest's author wrote. A
    non-string one must fail the gate -- and be left alone by --regen, which
    now shares the resolver -- rather than raise."""
    check, root = tree
    _add_store_citation(root, artifact_member=5)
    assert not check.check_item6_analog(_manifest(root), root)
    assert "must be the full store name of the samples entry" in capsys.readouterr().err
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    assert not check.check_item6_analog(manifest, root)


def test_a_member_not_matching_the_reports_samples_reference_fails(tree, capsys):
    check, root = tree
    other = f"{STORE_RECORD}/other.samples.json"
    _add_store_citation(root, artifact_member=other, entries=_store_entries() + [{"sha256": "d" * 64, "size": 1, "name": other}])
    assert not check.check_item6_analog(_manifest(root), root)
    assert "must be the full store name of the samples entry" in capsys.readouterr().err


def test_a_member_matching_by_basename_passes(tree):
    """The report names its samples by the bare name the run used; the
    store records the full member path. The grader's own default resolution
    pairs them by basename, and so does this binding."""
    check, root = tree
    text = json.dumps({"samples": "../../elsewhere/m-tt.samples.json", "status": "pass"}) + "\n"
    _add_store_citation(root, envelope=text, entries=_store_entries(_sha(text)))
    assert check.check_item6_analog(_manifest(root), root)


def test_an_edited_committed_report_fails_and_is_not_repinnable(tree, capsys):
    """The report IS the verdict the grader reads. One edited byte -- here a
    flipped status -- must fail the gate, and --regen must not absorb it:
    the stored verdict is append-only and the bytes are not a pin. The pin
    starts stale, as it would be once the samples entry had moved: the
    edited report no longer binds to its stored yield entry, so --regen
    cannot resolve a pin for the citation at all and must leave the stale
    one exactly as written -- the resolution the gate refused is the one
    --regen uses, as for an item-5 citation."""
    check, root = tree
    stale = "sha256:" + "c" * 64
    _add_store_citation(root, content_hash=stale)
    (root / STORE_ENVELOPE).write_text(STORE_ENVELOPE_TEXT.replace('"pass"', '"fail"'))
    assert not check.check_item6_analog(_manifest(root), root)
    err = capsys.readouterr().err
    assert "must be the stored verdict byte-for-byte" in err
    assert "klt artifact get" in err
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    note = capsys.readouterr().err
    assert "pin left untouched" in note and "must be the stored verdict" in note
    assert manifest["evidence"][check.ITEM6_ANALOG_KEY][-1]["content_hash"] == stale
    assert not check.check_item6_analog(manifest, root)


@pytest.mark.parametrize("report", ["missing", "no_samples_reference"])
def test_a_store_citation_whose_report_cannot_be_read_fails(tree, capsys, report):
    check, root = tree
    if report == "missing":
        _add_store_citation(root)
        (root / STORE_ENVELOPE).unlink()
    else:
        text = json.dumps({"status": "pass"}) + "\n"
        _add_store_citation(root, envelope=text, entries=_store_entries(_sha(text)))
    assert not check.check_item6_analog(_manifest(root), root)
    assert "must be committed and name its samples document" in capsys.readouterr().err


def test_item6_report_with_utf8_bom_fails_and_keeps_its_pin(tree, capsys):
    check, root = tree
    text = "\ufeff" + STORE_ENVELOPE_TEXT
    stale = "sha256:" + "c" * 64
    _add_store_citation(root, envelope=text, entries=_store_entries(_sha(text)), content_hash=stale)

    assert not check.check_item6_analog(_manifest(root), root)
    assert "must be committed and name its samples document" in capsys.readouterr().err
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    assert manifest["evidence"][check.ITEM6_ANALOG_KEY][-1]["content_hash"] == stale


def test_a_citation_without_a_file_fails(tree, capsys):
    check, root = tree
    _add_store_manifest(root)
    _append_citation(
        root,
        {"artifact_manifest": STORE_MANIFEST, "artifact_member": STORE_MEMBER, "content_hash": f"sha256:{STORE_SAMPLES_SHA}", "rows": ["6-14"]},
    )
    assert not check.check_item6_analog(_manifest(root), root)
    assert "must name its committed klt yield report" in capsys.readouterr().err


def test_regen_repins_a_store_citation_from_the_store_manifest(tree):
    check, root = tree
    _add_store_citation(root, content_hash="sha256:" + "c" * 64)
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    cite = manifest["evidence"][check.ITEM6_ANALOG_KEY][-1]
    assert cite["content_hash"] == f"sha256:{STORE_SAMPLES_SHA}"
    assert check.check_item6_analog(manifest, root)


@needs_pinned_klt
def test_grader_resolves_the_committed_store_pinned_citations_offline(tree):
    """The committed manifest's ten store-pinned citations grade with the
    samples bytes absent and no broker: every pin verifies, rows 6-06 and
    6-14 leave uncovered_rows, and no citation is refused for its shape
    (stale / unverifiable / invalid). What each report says -- pass or
    fail -- is the report's own; this asserts the shape, not the verdict."""
    check, root = tree
    proc = subprocess.run(
        ["klt", "signoff", "--manifest", "signoff/block-manifest.json", "--format", "json"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    row = next(
        i for i in json.loads(proc.stdout)["items"]
        if i["tier"] == "T1" and i["id"] == 6 and i["partition"] == "analog"
    )
    detail = row["detail"]
    assert detail["uncovered_rows"] == []
    assert detail["content_hash_pin"] == "verified"
    graded = {c["citation"]: c for c in row["citations_graded"]}
    pinned = [c for c in _manifest(root)["evidence"][check.ITEM6_ANALOG_KEY] if c.get("artifact_manifest")]
    assert len(pinned) == 10 and len(graded) == 16
    for cite in pinned:
        got = graded[cite["file"]]
        assert got["status"] in ("met", "unmet") and got["reason"] in (
            None, "check_failed", "negative_control_not_detected",
        ), got
        assert got["input_verified"] is None  # store-pinned: the samples bytes were not re-hashed
        # A negative-control refusal is decided before the pin is compared,
        # so that one citation carries no hash; every other pin is echoed.
        assert got["content_hash"] in (None, cite["content_hash"])


# --- store-pinned item-5 citations (issue #458) ------------------------------
#
# The six limit-carrying 45-point `klt sim` corner reports are committed as
# the stored bytes and cited file-backed. The grader reads the verdict from
# the file and compares the manifest's pin against the report's recorded
# provenance.input.content_hash (its netlist's sha256) -- never the report
# file's own sha256. check_item5_analog resolves that pin through one
# function, item5_corner_pin, which first binds the committed bytes to the
# store manifest's recorded sha256; --regen uses the same function. Every
# test here runs offline against the tree fixture's copies.


def _item5_cites(root: Path) -> list[dict]:
    return _manifest(root)["evidence"]["5.analog"]


def _edit_item5_citation(root: Path, index: int = 0, **overrides) -> dict:
    """Rewrite one committed item-5 citation on a fresh copy with `overrides`."""
    path = root / "signoff" / "block-manifest.json"
    manifest = json.loads(path.read_text())
    cite = manifest["evidence"]["5.analog"][index]
    cite.update(overrides)
    path.write_text(json.dumps(manifest))
    return cite


def _store_digest(root: Path, cite: dict) -> str:
    entries = json.loads((root / cite["artifact_manifest"]).read_text())["entries"]
    return "sha256:" + next(e["sha256"] for e in entries if e["name"] == cite["artifact_member"])


def _input_pin(root: Path, cite: dict) -> str:
    return json.loads((root / cite["file"]).read_text())["provenance"]["input"]["content_hash"]


def test_the_real_trees_item5_citations_are_store_pinned(tree):
    """Seven citations, each a committed copy of a stored corner report: the
    bytes equal the store manifest's digest, and the pin is the input hash
    the report records -- which is never the report file's own sha256."""
    check, root = tree
    cites = _item5_cites(root)
    assert len(cites) == 7
    for cite in cites:
        assert (root / cite["artifact_manifest"]).is_file()
        assert check.sha256_file(root / cite["file"]) == _store_digest(root, cite)
        assert cite["content_hash"] == _input_pin(root, cite)
        assert cite["content_hash"] != check.sha256_file(root / cite["file"])
        assert json.loads((root / cite["file"]).read_text())["coverage"]["measurements_with_limits"] > 0
    assert sorted(r for c in cites for r in c["rows"]) == [
        "6-04", "6-05", "6-06", "6-07", "6-08", "6-09", "6-10", "6-11", "6-11", "6-14", "6-16", "6-17",
    ]
    assert check.check_item5_analog(_manifest(root), root)


def test_editing_the_spec_markdown_fails_the_item5_analog_gate(tree, capsys):
    check, root = tree
    with (root / "spec" / "usb2-phy.md").open("a") as handle:
        handle.write("\nA new row.\n")
    assert not check.check_item5_analog(_manifest(root), root)
    assert "now hashes to" in capsys.readouterr().err


@pytest.mark.parametrize(
    "member",
    ["driver-static/20261120-231636-18ee366/nonexistent.json", ["corner.json"]],
    ids=["missing", "non-string"],
)
def test_an_item5_citation_with_an_unresolved_store_member_fails_and_is_not_repinned(tree, capsys, member):
    """The regression the Hermit suggestion described: a citation whose file
    is a well-formed report but whose store member does not exist must fail
    verification, and --regen must leave its stale pin untouched rather than
    silently deriving a pin from the file."""
    check, root = tree
    cite = _edit_item5_citation(root, artifact_member=member, content_hash="stale")
    assert not check.check_item5_analog(_manifest(root), root)
    err = capsys.readouterr().err
    assert f"{cite['artifact_manifest']}#{cite['artifact_member']}" in err
    assert "unreadable or inconsistent" in err
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    assert manifest["evidence"][check.ITEM5_ANALOG_KEY][0]["content_hash"] == "stale"
    assert not check.check_item5_analog(manifest, root)


def test_a_citation_whose_store_manifest_is_missing_fails_and_is_not_repinned(tree, capsys):
    check, root = tree
    cite = _edit_item5_citation(root, content_hash="stale")
    (root / cite["artifact_manifest"]).unlink()
    assert not check.check_item5_analog(_manifest(root), root)
    assert "unreadable or inconsistent" in capsys.readouterr().err
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    assert manifest["evidence"][check.ITEM5_ANALOG_KEY][0]["content_hash"] == "stale"


def test_a_store_manifest_outside_the_store_dir_pins_nothing(tree):
    """Only manifests/artifacts/ is the committed record of the store."""
    check, root = tree
    cite = _item5_cites(root)[0]
    parked = "signoff/evidence/parked.manifest.json"
    shutil.copy(root / cite["artifact_manifest"], _mk(root / parked))
    _edit_item5_citation(root, artifact_manifest=parked)
    assert not check.check_item5_analog(_manifest(root), root)


@pytest.mark.parametrize(
    "overrides",
    [
        {"artifact_manifest": None},
        {"artifact_member": None},
        {"artifact_manifest": None, "artifact_member": None},
    ],
    ids=["drop_manifest", "drop_member", "drop_both"],
)
def test_an_item5_citation_without_both_store_keys_fails(tree, capsys, overrides):
    """A file-only item-5 citation cannot be bound to the store, so it is not
    a citation check.py accepts; the keys go together or not at all."""
    check, root = tree
    _edit_item5_citation(root, **overrides)
    assert not check.check_item5_analog(_manifest(root), root)
    assert "never one alone" in capsys.readouterr().err


def test_an_item5_citation_without_a_file_fails(tree, capsys):
    check, root = tree
    _edit_item5_citation(root, file=None)
    assert not check.check_item5_analog(_manifest(root), root)
    assert "must name its committed klt sim corner report" in capsys.readouterr().err


def test_a_file_hash_pin_on_a_limit_carrying_report_fails(tree, capsys):
    """The pre-#458 pin was the report file's sha256. That is not what the
    grader compares: on a limit-carrying report klt renders it
    stale_evidence, so check.py must refuse it too and --regen must replace
    it with the input hash the report records."""
    check, root = tree
    cite = _edit_item5_citation(root, content_hash=check.sha256_file(root / _item5_cites(root)[0]["file"]))
    assert not check.check_item5_analog(_manifest(root), root)
    assert "for its input" in capsys.readouterr().err
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    assert manifest["evidence"][check.ITEM5_ANALOG_KEY][0]["content_hash"] == _input_pin(root, cite)
    assert check.check_item5_analog(manifest, root)


def test_a_stale_item5_pin_fails_and_regen_repins_it(tree):
    check, root = tree
    cite = _edit_item5_citation(root, content_hash="sha256:" + "c" * 64)
    assert not check.check_item5_analog(_manifest(root), root)
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    assert manifest["evidence"][check.ITEM5_ANALOG_KEY][0]["content_hash"] == _input_pin(root, cite)
    assert check.check_item5_analog(manifest, root)


def test_an_edited_item5_report_fails_and_is_not_repinnable(tree, capsys):
    """The report IS the verdict the grader reads. One appended byte must
    fail the gate against the store digest, and --regen must not absorb it:
    the stored verdict is append-only and the committed bytes are not a pin."""
    check, root = tree
    rel = _item5_cites(root)[0]["file"]
    with (root / rel).open("a") as handle:
        handle.write("\n")
    assert not check.check_item5_analog(_manifest(root), root)
    err = capsys.readouterr().err
    assert "must be the stored verdict byte-for-byte" in err
    assert "klt artifact get" in err
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    assert manifest["evidence"][check.ITEM5_ANALOG_KEY][0] == _item5_cites(root)[0]
    assert not check.check_item5_analog(manifest, root)


def test_item5_report_with_utf8_bom_fails_and_keeps_its_pin(tree, capsys):
    check, root = tree
    stale = "sha256:" + "c" * 64
    cite = _edit_item5_citation(root, content_hash=stale)
    report = root / cite["file"]
    data = b"\xef\xbb\xbf" + report.read_bytes()
    report.write_bytes(data)
    store = root / cite["artifact_manifest"]
    manifest = json.loads(store.read_text())
    entry = next(e for e in manifest["entries"] if e["name"] == cite["artifact_member"])
    entry.update(sha256=hashlib.sha256(data).hexdigest(), size=len(data))
    store.write_text(json.dumps(manifest))

    assert not check.check_item5_analog(_manifest(root), root)
    assert "the report is unreadable or records no provenance.input.content_hash" in capsys.readouterr().err
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    assert manifest["evidence"][check.ITEM5_ANALOG_KEY][0]["content_hash"] == stale


# --- one read per store-backed report (issue #607) ---------------------------
#
# Each store-backed resolver opens its cited report once and takes both the
# digest it verifies and the metadata its pin comes from off that one buffer.
# Opened twice, a report replaced between the opens could supply metadata
# from a different version than the one verified against the store. Every
# open in check.py -- read_text, read_bytes, sha256_file -- goes through
# Path.open, so that is where these tests count and swap.


def _track_opens(
    monkeypatch, paths: set[Path], replacement: bytes | None = None, modes: list[str] | None = None
) -> list[Path]:
    """Record every open of a path in ``paths``; with ``replacement``, serve
    those bytes instead of the file on every read after the first -- what a
    report replaced between two opens looks like to a resolver that opens
    it twice. With ``modes``, append each recorded open's mode beside it."""
    real_open = Path.open
    opened = []

    def open_(self, mode="r", *args, **kwargs):
        if self in paths:
            opened.append(self)
            if modes is not None:
                modes.append(mode)
            if replacement is not None and len(opened) > 1 and mode in ("r", "rb"):
                if "b" in mode:
                    return io.BytesIO(replacement)
                return io.TextIOWrapper(io.BytesIO(replacement))
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_)
    return opened


def _track_json_reads(monkeypatch, path: Path, first_parsed: object) -> list[Path]:
    """Record every json.loads of ``path``'s committed text -- a JSON read,
    as against the byte digest the generic envelope check takes of the same
    file -- returning ``first_parsed`` for the first and the file's own
    content for each after it: what an inventory replaced between two parses
    looks like to a gate that parses it twice."""
    text = path.read_text()
    real_loads = json.loads
    parsed = []

    def loads(s, *args, **kwargs):
        if s != text:
            return real_loads(s, *args, **kwargs)
        parsed.append(path)
        return first_parsed if len(parsed) == 1 else real_loads(s, *args, **kwargs)

    monkeypatch.setattr(json, "loads", loads)
    return parsed


def _store_backed_cites(check, root: Path) -> list[dict]:
    manifest = _manifest(root)
    return manifest["evidence"][check.ITEM5_ANALOG_KEY] + [
        c for c in manifest["evidence"][check.ITEM6_ANALOG_KEY] if c.get("artifact_manifest")
    ]


@pytest.mark.parametrize(
    ("caller", "count"),
    [("check_item5_analog", 7), ("check_item6_analog", 10), ("refresh_item6", 17)],
)
def test_each_store_backed_report_is_read_once(tree, monkeypatch, caller, count):
    """Verification for each item and --regen open every store-backed
    report they judge exactly once: as many opens as distinct reports."""
    check, root = tree
    reports = {root / c["file"] for c in _store_backed_cites(check, root)}
    opened = _track_opens(monkeypatch, reports)
    if caller == "refresh_item6":
        check.refresh_item6(_manifest(root))
    else:
        assert getattr(check, caller)(_manifest(root), root)
    assert len(reports) == 17
    assert len(opened) == count == len(set(opened))


def test_an_item5_pin_comes_from_the_report_that_was_hashed(tree, monkeypatch):
    """A report replaced after the resolver's first open must not supply
    the pin: the input hash is read off the same bytes that matched the
    store digest, never off whatever a second open returns."""
    check, root = tree
    cite = _item5_cites(root)[0]
    report = root / cite["file"]
    expected = _input_pin(root, cite)
    replaced = json.loads(report.read_text())
    replaced["provenance"]["input"]["content_hash"] = "sha256:" + "e" * 64
    _track_opens(monkeypatch, {report}, (json.dumps(replaced) + "\n").encode())
    assert check.item5_corner_pin(root, cite) == (expected, "")


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-0 file")
def test_an_unreadable_item5_report_fails_rather_than_raising(tree, capsys):
    """The one read supplies the digest and the pin alike, so a report that
    cannot be read has neither: the gate fails on the existing diagnostic
    instead of raising out of the resolver."""
    check, root = tree
    cite = _item5_cites(root)[0]
    (root / cite["file"]).chmod(0)
    assert check.item5_corner_pin(root, cite)[0] is None
    assert not check.check_item5_analog(_manifest(root), root)
    assert "the report is unreadable or records no provenance.input.content_hash" in capsys.readouterr().err


def test_a_store_pinned_item6_report_is_judged_on_the_bytes_its_digest_came_from(tree, monkeypatch):
    """The samples reference the member is matched against comes off the
    same buffer whose sha256 is compared to the store entry. Opened twice,
    a report that is not the stored verdict passed once the second open
    returned the stored bytes."""
    check, root = tree
    _add_store_citation(root)
    stored = (root / STORE_ENVELOPE).read_bytes()
    (root / STORE_ENVELOPE).write_bytes(STORE_ENVELOPE_TEXT.replace('"pass"', '"fail"').encode())
    _track_opens(monkeypatch, {root / STORE_ENVELOPE}, stored)
    pin, why = check.item6_yield_pin(root, _manifest(root)["evidence"][check.ITEM6_ANALOG_KEY][-1])
    assert pin is None
    assert "must be the stored verdict byte-for-byte" in why


# --- one read per store-backed artifact-store manifest (issues #617, #649) --
#
# A store-pinned item-6 citation resolves two entries from one committed
# artifact-store manifest: the yield entry its report is verified against
# and the samples entry its pin comes from. Item 5 resolves one. Within one
# pass each manifest is indexed once: item 5's seven
# citations each have their own manifest, and item 6's ten citations share
# the five campaign manifests, so the two yield citations of a campaign are
# judged against the same version of it. The indexes are the pass's
# own; the next pass reads the file as it stands then.


def _store_pinned_cites(check, root: Path, *keys: str) -> list[dict]:
    return [c for key in keys for c in _manifest(root)["evidence"][getattr(check, key)] if c.get("artifact_manifest")]


def _campaign_pair(check, root: Path) -> tuple[dict, dict, Path]:
    """The first campaign's two item-6 yield citations, in manifest order,
    and the one committed store manifest they share."""
    cites = _store_pinned_cites(check, root, "ITEM6_ANALOG_KEY")
    first = cites[0]
    second = next(c for c in cites[1:] if c["artifact_manifest"] == first["artifact_manifest"])
    return first, second, root / first["artifact_manifest"]


def _campaign_version(entries: list[dict], cite: dict) -> bytes:
    """A version of a campaign manifest holding only what ``cite`` resolves:
    its samples entry and the paired yield entry its report is verified
    against -- an incomplete campaign, which fails that citation's partner."""
    member = cite["artifact_member"]
    names = {member, member[: -len(".samples.json")] + ".yield.json"}
    return json.dumps({"schema_version": 1, "entries": [e for e in entries if e["name"] in names]}).encode()


def _edit_item6_citation(root: Path, cite: dict, **overrides) -> None:
    """Rewrite the citation sharing ``cite``'s store member on the copy's
    block manifest with ``overrides``."""
    path = root / "signoff" / "block-manifest.json"
    block = json.loads(path.read_text())
    for c in block["evidence"]["6.analog"]:
        if c.get("artifact_member") == cite["artifact_member"]:
            c.update(overrides)
    path.write_text(json.dumps(block))


@pytest.mark.parametrize(
    ("caller", "keys", "citations", "opens"),
    [
        ("check_item5_analog", ("ITEM5_ANALOG_KEY",), 7, 7),
        ("check_item6_analog", ("ITEM6_ANALOG_KEY",), 10, 5),
        ("refresh_item6", ("ITEM5_ANALOG_KEY", "ITEM6_ANALOG_KEY"), 17, 12),
    ],
)
def test_each_pass_parses_each_store_manifest_once(tree, monkeypatch, caller, keys, citations, opens):
    """Verification for each item and --regen open each store-backed
    artifact-store manifest exactly once per pass: item 5's seven citations
    each name their own, item 6's ten citations share the five campaign
    manifests, and --regen runs both passes."""
    check, root = tree
    cites = _store_pinned_cites(check, root, *keys)
    opened = _track_opens(monkeypatch, {root / c["artifact_manifest"] for c in cites})
    if caller == "refresh_item6":
        check.refresh_item6(_manifest(root))
    else:
        assert getattr(check, caller)(_manifest(root), root)
    assert len(cites) == citations
    assert len(opened) == opens == len(set(opened))


def test_paired_yield_citations_traverse_the_campaign_entries_once(tree, monkeypatch):
    check, root = tree
    first, second, path = _campaign_pair(check, root)
    snapshot = path.read_text()
    loads = json.loads
    traversals = 0

    class CountedEntries(list):
        def __iter__(self):
            nonlocal traversals
            traversals += 1
            return super().__iter__()

    def count_traversals(data):
        doc = loads(data)
        if data == snapshot:
            doc["entries"] = CountedEntries(doc["entries"])
        return doc

    monkeypatch.setattr(check.json, "loads", count_traversals)
    manifests = {}
    for cite in (first, second):
        assert check.item6_yield_pin(root, cite, manifests) == (cite["content_hash"], "")
    assert traversals == 1


def test_both_citations_of_a_campaign_are_judged_against_one_manifest_version(tree, monkeypatch, capsys):
    """Each campaign manifest supplies two yield citations, and one manifest
    index serves both. Parsed per citation, a manifest replaced between
    the two opens -- here first a version holding only the first report's
    entries, then one holding only the second's -- passed both citations
    against a campaign that never held both at once, where either version
    alone fails. The second citation fails because its entry is missing
    from the first snapshot."""
    check, root = tree
    first, second, manifest = _campaign_pair(check, root)
    entries = json.loads(manifest.read_text())["entries"]
    for cite in (first, second):
        manifest.write_bytes(_campaign_version(entries, cite))
        assert not check.check_item6_analog(_manifest(root), root)
        capsys.readouterr()
    manifest.write_bytes(_campaign_version(entries, first))
    opened = _track_opens(monkeypatch, {manifest}, _campaign_version(entries, second))
    assert not check.check_item6_analog(_manifest(root), root)
    assert opened == [manifest]
    err = capsys.readouterr().err
    assert f"{second['artifact_manifest']}#{second['artifact_member']}" in err
    assert "yield entry paired with the samples member is unreadable or inconsistent" in err


def test_regen_judges_both_citations_of_a_campaign_against_one_manifest_version(tree, monkeypatch, capsys):
    """--regen's item-6 pass parses each campaign manifest once for both of
    its citations, with the gate's scope. Parsed per citation, a manifest
    swapped between the opens re-pinned the second citation off a version
    the first was never judged against. The second citation must resolve to
    nothing off the first snapshot: its stale pin is left as written and
    the reason noted, as for any citation whose entry does not resolve."""
    check, root = tree
    first, second, manifest = _campaign_pair(check, root)
    entries = json.loads(manifest.read_text())["entries"]
    stale = "sha256:" + "c" * 64
    _edit_item6_citation(root, first, content_hash=stale)
    _edit_item6_citation(root, second, content_hash=stale)
    manifest.write_bytes(_campaign_version(entries, first))
    opened = _track_opens(monkeypatch, {manifest}, _campaign_version(entries, second))
    block = _manifest(root)
    check.refresh_item6(block)
    assert opened == [manifest]
    pins = {c.get("artifact_member"): c["content_hash"] for c in block["evidence"][check.ITEM6_ANALOG_KEY]}
    assert pins[first["artifact_member"]] != stale
    assert pins[second["artifact_member"]] == stale
    note = capsys.readouterr().err
    assert "pin left untouched" in note
    assert f"{second['artifact_manifest']}#{second['artifact_member']}" in note


@pytest.mark.parametrize("earlier", ["check_item6_analog", "refresh_item6"])
@pytest.mark.parametrize("later", ["check_item6_analog", "refresh_item6"])
def test_a_later_pass_reads_the_campaign_manifest_as_it_stands_then(
    tree, monkeypatch, capsys, earlier, later
):
    """The parsed manifests are one pass's own: nothing is kept between the
    gate's pass, --regen's and the next invocation. After a pass judged a
    campaign against an incomplete version, a pass that follows opens the
    restored file once and resolves both citations from it."""
    check, root = tree
    first, second, manifest = _campaign_pair(check, root)
    entries = json.loads(manifest.read_text())["entries"]
    manifest.write_bytes(_campaign_version(entries, first))
    if earlier == "refresh_item6":
        check.refresh_item6(_manifest(root))
        assert "pin left untouched" in capsys.readouterr().err
    else:
        assert not check.check_item6_analog(_manifest(root), root)
        assert "yield entry paired with the samples member" in capsys.readouterr().err
    manifest.write_text(json.dumps({"schema_version": 1, "entries": entries}))
    if later == "refresh_item6":
        # The gate compares a citation's pin; --regen is the pass that
        # derives one, so only its later pass starts from a stale pin.
        _edit_item6_citation(root, second, content_hash="sha256:" + "c" * 64)
    opened = _track_opens(monkeypatch, {manifest})
    if later == "refresh_item6":
        block = _manifest(root)
        check.refresh_item6(block)
        cite = next(
            c for c in block["evidence"][check.ITEM6_ANALOG_KEY] if c.get("artifact_member") == second["artifact_member"]
        )
        recorded = next(e["sha256"] for e in entries if e["name"] == second["artifact_member"])
        assert cite["content_hash"] == f"sha256:{recorded}"
        assert "pin left untouched" not in capsys.readouterr().err
    else:
        assert check.check_item6_analog(_manifest(root), root)
    assert opened == [manifest]


def test_a_non_string_manifest_path_fails_rather_than_raising(tree, capsys):
    """`artifact_manifest` is whatever the manifest's author wrote. A
    non-string one is never a key of the pass's parsed manifests: it
    resolves to nothing and fails the gate, as unread."""
    check, root = tree
    _add_store_citation(root, artifact_manifest=["manifests/artifacts/x.manifest.json"])
    assert not check.check_item6_analog(_manifest(root), root)
    assert "unreadable or inconsistent" in capsys.readouterr().err


@pytest.mark.parametrize("rejected_first", [True, False], ids=["rejected-first", "valid-first"])
@pytest.mark.parametrize("pass_name", ["gate", "regen"])
def test_store_manifest_path_is_validated_for_each_citation(tree, capsys, rejected_first, pass_name):
    check, root = tree
    first, second, _ = _campaign_pair(check, root)
    rejected, valid = (first, second) if rejected_first else (second, first)
    rejected_path = f"./{rejected['artifact_manifest']}"
    problem = (
        f"{rejected_path}#{rejected['artifact_member']}: the artifact-store manifest or the yield "
        "entry paired with the samples member is unreadable or inconsistent"
    )
    _edit_item6_citation(root, rejected, artifact_manifest=rejected_path)

    if pass_name == "gate":
        assert not check.check_item6_analog(_manifest(root), root)
        err = capsys.readouterr().err
        assert err.count("FAIL ") == 1
        assert problem in err
    else:
        stale = "sha256:" + "c" * 64
        _edit_item6_citation(root, rejected, content_hash=stale)
        _edit_item6_citation(root, valid, content_hash=stale)
        block = _manifest(root)
        check.refresh_item6(block)
        pins = {c.get("artifact_member"): c["content_hash"] for c in block["evidence"][check.ITEM6_ANALOG_KEY]}
        assert pins[valid["artifact_member"]] == valid["content_hash"]
        assert pins[rejected["artifact_member"]] == stale
        err = capsys.readouterr().err
        assert err.count("pin left untouched") == 1
        assert problem in err


@pytest.mark.parametrize("entry", ["yield", "samples"])
@pytest.mark.parametrize("duplicate", ["copy", "missing-digest-first", "invalid-digest-last"])
def test_a_duplicated_store_entry_fails_only_the_citation_that_names_it(tree, capsys, entry, duplicate):
    """A repeated name fails its citation even if only one row has a digest.
    The campaign's other citation still resolves from the shared index."""
    check, root = tree
    first, second, manifest = _campaign_pair(check, root)
    entries = json.loads(manifest.read_text())["entries"]
    name = second["artifact_member"]
    if entry == "yield":
        name = name[: -len(".samples.json")] + ".yield.json"
    if duplicate == "copy":
        entries.append(next(e for e in entries if e["name"] == name))
    elif duplicate == "missing-digest-first":
        entries.insert(0, {"name": name})
    else:
        entries.append({"name": name, "sha256": 42})
    manifest.write_text(json.dumps({"schema_version": 1, "entries": entries}))
    assert not check.check_item6_analog(_manifest(root), root)
    err = capsys.readouterr().err
    assert err.count("FAIL ") == 1
    assert f"{second['artifact_manifest']}#{second['artifact_member']}" in err
    assert "unreadable or inconsistent" in err


def test_an_item6_pin_comes_from_the_manifest_that_verified_the_report(tree, monkeypatch):
    """Both entries a store-pinned citation resolves come off one read of
    the manifest. Read twice, a manifest replaced between the reads -- here
    one whose paired yield entry is gone and whose samples entry has moved
    -- had the report verified against the first snapshot and returned the
    pin the second records, for a samples entry nothing was verified
    against."""
    check, root = tree
    _add_store_citation(root)
    moved = json.dumps({"schema_version": 1, "entries": [{"sha256": "d" * 64, "size": 10, "name": STORE_MEMBER}]})
    opened = _track_opens(monkeypatch, {root / STORE_MANIFEST}, moved.encode())
    cite = _manifest(root)["evidence"][check.ITEM6_ANALOG_KEY][-1]
    assert check.item6_yield_pin(root, cite) == (f"sha256:{STORE_SAMPLES_SHA}", "")
    assert opened == [root / STORE_MANIFEST]


@pytest.mark.parametrize("item", ["5", "6"])
def test_a_store_manifest_whose_entries_are_not_a_list_fails_rather_than_raising(tree, capsys, item):
    """The one read parses the manifest; an ``entries`` that is not a list
    leaves nothing to look a name up in. Each item's resolver, sharing that
    lookup, fails the gate on its existing diagnostic -- looking a name up
    in a non-list once raised out of the resolver."""
    check, root = tree
    if item == "6":
        _add_store_citation(root, entries=5)
    else:
        (root / _item5_cites(root)[0]["artifact_manifest"]).write_text(json.dumps({"schema_version": 1, "entries": 5}))
    assert not getattr(check, f"check_item{item}_analog")(_manifest(root), root)
    assert "unreadable or inconsistent" in capsys.readouterr().err


# Both analog gates check their declared row IDs against the rows file.

@pytest.mark.parametrize("item", ["5", "6"])
def test_a_duplicated_declared_row_fails_the_analog_gate(tree, item, capsys):
    """The declared ids are compared as a sorted list, not a set: a repeated
    id leaves the set equal and must still be a mismatch."""
    check, root = tree
    path = root / "signoff" / "block-manifest.json"
    manifest = json.loads(path.read_text())
    declared = manifest["spec_rows"][getattr(check, f"ITEM{item}_ANALOG_KEY")]
    declared.append(dict(declared[-1]))
    path.write_text(json.dumps(manifest))
    assert not getattr(check, f"check_item{item}_analog")(_manifest(root), root)
    err = capsys.readouterr().err
    assert "must equal the rows" in err
    assert "missing [], extra []" in err


@pytest.mark.parametrize("item", ["5", "6"])
def test_an_unreadable_rows_file_fails_the_analog_gate(tree, item, capsys):
    """With no rows file there is nothing to judge citations against: the
    check reports the file and stops rather than grading against no rows."""
    check, root = tree
    (root / getattr(check, f"ITEM{item}_ANALOG_SPEC")).unlink()
    assert not getattr(check, f"check_item{item}_analog")(_manifest(root), root)
    err = capsys.readouterr().err
    assert "rows file unreadable" in err
    assert "undeclared" not in err


@needs_pinned_klt
def test_grader_grades_the_committed_item5_citations_offline(tree):
    """The committed manifest's seven item-5 citations grade from the tree
    alone, with no broker: every citation met, no row failed or uncovered,
    and no citation refused as stale -- which a file-hash pin would be."""
    check, root = tree
    proc = subprocess.run(
        ["klt", "signoff", "--manifest", "signoff/block-manifest.json", "--format", "json"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    row = next(
        i for i in json.loads(proc.stdout)["items"]
        if i["tier"] == "T1" and i["id"] == 5 and i["partition"] == "analog"
    )
    detail = row["detail"]
    assert detail["failed_rows"] == []
    assert detail["uncovered_rows"] == []
    graded = {c["citation"]: c for c in row["citations_graded"]}
    cites = _item5_cites(root)
    assert len(graded) == len(cites) == 7
    for cite in cites:
        got = graded[cite["file"]]
        assert got["status"] == "met" and got["reason"] is None, got
        assert got["content_hash"] == cite["content_hash"]
        assert got["content_hash"] != check.sha256_file(root / cite["file"])

SCAN_WORDS = ("sigma", "σ", "yield", "cpk", "offset", "mismatch", "matching", "accuracy", "monte carlo", "std dev")


def test_item6_texts_avoid_the_graders_statistical_vocabulary():
    check = _load_check()
    for rel in (check.ITEM6_SPEC, check.ITEM6_STATEMENT):
        data = json.loads((REAL_ROOT / rel).read_text())
        rows = [r for r in data["rows"]]
        text = json.dumps(rows, ensure_ascii=False).lower()
        assert not [w for w in SCAN_WORDS if w in text], rel


@needs_pinned_klt
def test_grader_refuses_a_scan_word_in_a_statement_class(tree):
    check, root = tree
    path = root / check.ITEM6_STATEMENT
    statement = json.loads(path.read_text())
    statement["rows"][0]["class"] = "yield bound"
    path.write_text(json.dumps(statement))
    manifest = _manifest(root)
    check.refresh_item6(manifest)
    check.save_manifest(manifest)
    proc = subprocess.run(
        ["klt", "signoff", "--manifest", "signoff/block-manifest.json", "--format", "json"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    row = [i for i in json.loads(proc.stdout)["items"] if i["id"] == 6 and i["partition"] == "digital"][0]
    assert row["status"] != "not_applicable"


# --- native analog citations (items 3, 4, 11) and the item-2 layout inventory


def test_native_citations_pass_on_the_real_tree(tree):
    check, _ = tree
    assert check.check_native_citations(manifest_for(check))


@pytest.mark.parametrize("leaf", ["differential_driver", "se_receiver_dp"])
def test_a_one_byte_leaf_gds_change_fails_the_native_gate(tree, leaf, capsys):
    """A stream edited between two invocations is re-read by the second: each
    of the leaf's DRC, LVS and ERC reports keeps its own stale finding against
    the one digest that run observed."""
    check, root = tree
    gds = root / f"layout/analog/{leaf}/{leaf}.gds"
    assert check.check_native_citations(manifest_for(check))
    capsys.readouterr()
    data = bytearray(gds.read_bytes())
    data[-1] ^= 0x01
    gds.write_bytes(bytes(data))
    assert not check.check_native_citations(manifest_for(check))
    err = capsys.readouterr().err
    assert f"{leaf}.gds changed since the envelope was produced" in err
    names = {
        Path(c["file"]).name
        for key in check.NATIVE_CITATIONS
        for c in native_citations(manifest_for(check), key)
        if f"/analog-layout-{leaf}/" in c["file"]
    }
    assert len(names) == 3
    for name in names:
        assert (
            f"/{name}: its layout layout/analog/{leaf}/{leaf}.gds changed since the envelope was produced"
            in err
        )
    # The same edit also trips the item-2 inventory (the GDS is a member).
    assert not check.check_inventory_members()


def test_a_changed_lvs_reference_netlist_fails_the_native_gate(tree, capsys):
    check, root = tree
    with (root / "design/netlist/se_receiver_dm.spice").open("a") as handle:
        handle.write("* mutated\n")
    assert not check.check_native_citations(manifest_for(check))
    assert "reference netlist design/netlist/se_receiver_dm.spice" in capsys.readouterr().err


@pytest.mark.parametrize("row", ["3.analog", "4.analog", "11.analog"])
def test_a_missing_leaf_citation_fails_the_native_gate(tree, capsys, row):
    check, _ = tree
    manifest = manifest_for(check)
    manifest["evidence"][row].pop()
    assert not check.check_native_citations(manifest)
    assert "se_receiver_dp" in capsys.readouterr().err


def test_per_leaf_lvs_engine_selection(tree, capsys):
    check, root = tree
    manifest = manifest_for(check)
    # Only the driver uses different SPICE inputs for the two engines.
    refs = {}
    for row in ("4.analog", "11.analog"):
        refs[row] = next(
            c for c in native_citations(manifest, row)
            if "differential_driver/" in c["file"] and "/lvs-" in c["file"]
        )
    selected = Path(refs["4.analog"]["file"])
    other = selected.with_name(next(n for n in check.LVS_ENGINES if n != selected.name))
    other_env = json.loads((REAL_ROOT / other).read_text())
    shutil.copy(REAL_ROOT / other, root / other)
    reference = check._repo_rel(other_env["reference"])
    shutil.copy(REAL_ROOT / reference, _mk(root / reference))

    alternate = {"file": str(other), "content_hash": other_env["provenance"]["input"]["content_hash"]}
    manifest["evidence"]["4.analog"].append(alternate)
    assert not check.check_native_citations(manifest)
    assert "more than one lvs report" in capsys.readouterr().err
    manifest["evidence"]["4.analog"].remove(alternate)
    refs["4.analog"].update(alternate)
    assert not check.check_native_citations(manifest)
    assert "same LVS report" in capsys.readouterr().err
    refs["11.analog"].update(alternate)
    assert check.check_native_citations(manifest)
    with (root / reference).open("a") as handle:
        handle.write("* changed\n")
    assert not check.check_native_citations(manifest)
    assert f"reference netlist {reference} changed" in capsys.readouterr().err


@pytest.mark.parametrize("row", ["4.analog", "11.analog"])
def test_duplicate_lvs_selection_fails(tree, row):
    check, _ = tree
    manifest = manifest_for(check)
    citations = manifest["evidence"][row]
    if row == "11.analog":
        citations = citations[0]
    citations.append(next(c for c in citations if "/lvs-" in c["file"]))
    assert not check.check_native_citations(manifest)


def test_item11_requires_erc_for_each_leaf(tree):
    check, _ = tree
    manifest = manifest_for(check)
    citations = manifest["evidence"]["11.analog"][0]
    citations.remove(next(c for c in citations if c["file"].endswith("/erc-supply-report.json")))
    assert not check.check_native_citations(manifest)


def test_item11_rejects_flat_citations(tree):
    check, _ = tree
    manifest = manifest_for(check)
    manifest["evidence"]["11.analog"] = native_citations(manifest, "11.analog")
    assert not check.check_native_citations(manifest)


def test_item11_rejects_lvs_paired_with_another_leafs_erc(tree):
    check, _ = tree
    manifest = manifest_for(check)
    first, second = manifest["evidence"]["11.analog"][:2]
    first[1], second[1] = second[1], first[1]
    assert not check.check_native_citations(manifest)


def test_previous_record_cannot_supply_current_lvs(tree, capsys):
    check, root = tree
    manifest = manifest_for(check)
    cite = manifest["evidence"]["4.analog"][0]
    path = Path(cite["file"])
    (root / path.parents[2] / "records" / "29990101-later.md").touch()
    assert not check.check_native_citations(manifest)
    assert "not the latest record" in capsys.readouterr().err


def _leaf_records(root: Path, leaf: str) -> Path:
    return root / f"flow/analog-layout-{leaf}/records"


def _track_scans(monkeypatch, directories: set[Path], extra: list[Path] | None = None) -> list[Path]:
    """Record each glob of a watched directory. On repeat visits, yield any
    extra paths to simulate a record appended after the first listing."""
    real_glob = Path.glob
    scanned = []

    def glob_(self, pattern="*", *args, **kwargs):
        if self not in directories:
            return real_glob(self, pattern, *args, **kwargs)
        scanned.append(self)
        found = real_glob(self, pattern, *args, **kwargs)
        if extra is not None and scanned.count(self) > 1:
            found = [*found, *extra]
        return found

    monkeypatch.setattr(Path, "glob", glob_)
    return scanned


def test_one_gate_run_scans_each_leaf_records_directory_once(tree, monkeypatch):
    """Items 3, 4 and 11 cite four envelopes per leaf and bind each to the
    leaf's latest record out of one listing: a passing run_rehash_checks globs
    each of the five records directories once."""
    check, root = tree
    directories = {_leaf_records(root, leaf) for leaf in check.NATIVE_LEAVES}
    cites = [
        c for row in check.NATIVE_CITATIONS for c in native_citations(manifest_for(check), row)
    ]
    assert len(cites) == 4 * len(check.NATIVE_LEAVES)
    scanned = _track_scans(monkeypatch, directories)
    assert check.run_rehash_checks(manifest_for(check))
    assert sorted(scanned) == sorted(directories)


def test_a_leaf_without_a_record_is_listed_once_and_fails_every_citing_row(tree, monkeypatch, capsys):
    """The empty listing is the run's observation of that leaf like any other:
    each of its four citations fails its own row's latest-record check against
    one glob of the empty directory."""
    check, root = tree
    records = _leaf_records(root, "differential_driver")
    for record in records.glob("2*.md"):
        record.unlink()
    directories = {_leaf_records(root, leaf) for leaf in check.NATIVE_LEAVES}
    scanned = _track_scans(monkeypatch, directories)
    assert not check.check_native_citations(manifest_for(check))
    assert sorted(scanned) == sorted(directories)
    captured = capsys.readouterr()
    assert captured.err.count("is not the latest record of differential_driver ([])") == 4
    for row in check.NATIVE_CITATIONS:
        assert f"ok   {row}:" not in captured.out


def test_a_second_gate_run_sees_a_leaf_record_minted_since_the_first(tree, capsys):
    """Nothing of the listing is kept between invocations: a record minted
    under a leaf after one passing run is the latest one for the next, and
    every row citing that leaf reports its citations against it."""
    check, root = tree
    manifest = manifest_for(check)
    assert check.check_native_citations(manifest)
    (_leaf_records(root, "differential_driver") / "29990101-later.md").touch()
    capsys.readouterr()
    assert not check.check_native_citations(manifest)
    captured = capsys.readouterr()
    finding = "is not the latest record of differential_driver (['29990101-later'])"
    assert captured.err.count(finding) == 4
    for row in check.NATIVE_CITATIONS:
        assert f"ok   {row}:" not in captured.out


def test_a_record_appended_mid_run_does_not_split_the_rows_judging_a_leaf(tree, monkeypatch, capsys):
    """A record that appears under a leaf after the run's first listing of it
    is the next run's to judge: within this one, item 3's verdict on the leaf
    is items 4 and 11's too, instead of passing a record they report as not
    the latest."""
    check, root = tree
    records = _leaf_records(root, "differential_driver")
    scanned = _track_scans(monkeypatch, {records}, extra=[records / "29990101-later.md"])
    assert check.check_native_citations(manifest_for(check))
    assert scanned == [records]
    captured = capsys.readouterr()
    for row in check.NATIVE_CITATIONS:
        assert f"ok   {row}:" in captured.out


def _analog_lvs_citation(check, manifest, row, leaf="differential_driver"):
    """The LVS citation of `leaf` under an analog row (item 11's pairs flattened)."""
    return next(
        c for c in native_citations(manifest, row)
        if f"/analog-layout-{leaf}/" in c["file"] and Path(c["file"]).name in check.LVS_ENGINES
    )


def _lvs_reference(check, root, cite):
    return check._repo_rel(json.loads((root / cite["file"]).read_text())["reference"])


def test_each_native_report_and_lvs_reference_is_opened_once(tree, monkeypatch):
    """A valid run reads each of the 15 distinct envelopes once, though items 4
    and 11 share the five LVS reports, hashes each of the five LVS reference
    netlists once, and reads each of the five leaf GDS streams once, though the
    DRC, LVS and ERC reports of a leaf are all judged against it."""
    check, root = tree
    manifest = manifest_for(check)
    cites = {key: native_citations(manifest, key) for key in check.NATIVE_CITATIONS}
    reports = {root / c["file"] for row in cites.values() for c in row}
    references = {
        root / _lvs_reference(check, root, c)
        for c in cites["11.analog"]
        if Path(c["file"]).name in check.LVS_ENGINES
    }
    streams = {root / f"layout/analog/{leaf}/{leaf}.gds" for leaf in check.NATIVE_LEAVES}
    assert (len(reports), len(references), len(streams)) == (15, 5, 5)
    opened = _track_opens(monkeypatch, reports | references | streams)
    assert check.check_native_citations(manifest)
    assert sorted(opened) == sorted(reports | references | streams)


def test_each_native_report_input_pin_is_read_once(tree, monkeypatch):
    check, root = tree
    manifest = manifest_for(check)
    reports = {
        cite["file"]
        for row in check.NATIVE_CITATIONS
        for cite in native_citations(manifest, row)
    }
    snapshots = {(root / rel).read_text(): rel for rel in reports}
    loads = json.loads
    lookups = []

    class CountedInput(dict):
        def __init__(self, fields, report):
            super().__init__(fields)
            self.report = report

        def __getitem__(self, key):
            if key == "content_hash":
                lookups.append(self.report)
            return super().__getitem__(key)

        def get(self, key, default=None):
            return self[key] if key in self else default

    def count_pin_lookups(data):
        envelope = loads(data)
        if data in snapshots:
            provenance = envelope["provenance"]
            provenance["input"] = CountedInput(provenance["input"], snapshots[data])
        return envelope

    monkeypatch.setattr(check.json, "loads", count_pin_lookups)
    assert check.check_native_citations(manifest)
    assert sorted(lookups) == sorted(reports)


@pytest.mark.parametrize("row", ["4.analog", "11.analog"])
def test_an_incorrect_lvs_pin_under_either_native_analog_row_fails(tree, capsys, row):
    """Each row's content_hash is compared on its own to the one pin the shared
    LVS report records; a wrong pin under one row is that row's finding alone."""
    check, root = tree
    manifest = manifest_for(check)
    cite = _analog_lvs_citation(check, manifest, row)
    other = "11.analog" if row == "4.analog" else "4.analog"
    assert cite["file"] == _analog_lvs_citation(check, manifest, other)["file"]
    pinned = json.loads((root / cite["file"]).read_text())["provenance"]["input"]["content_hash"]
    stale = "sha256:" + "0" * 64
    cite["content_hash"] = stale
    assert not check.check_native_citations(manifest)
    err = capsys.readouterr().err
    assert f"{row}: manifest pins {stale} but {cite['file']} records {pinned}" in err
    assert f"{other}: manifest pins" not in err


def test_a_stale_shared_lvs_input_fails_each_citing_item_with_one_finding(tree, capsys):
    """The one LVS report is verified once, so its stale reference netlist is one
    finding, and it fails under both items that cite it: neither prints its ok
    line, while item 3's DRC citations still pass."""
    check, root = tree
    cite = _analog_lvs_citation(check, manifest_for(check), "4.analog", "se_receiver_dm")
    reference = _lvs_reference(check, root, cite)
    with (root / reference).open("a") as handle:
        handle.write("* mutated\n")
    assert not check.check_native_citations(manifest_for(check))
    captured = capsys.readouterr()
    assert captured.err.count(f"reference netlist {reference} changed since the envelope was produced") == 1
    for row in ("4.analog", "11.analog"):
        assert f"ok   {row}:" not in captured.out
    assert "ok   3.analog:" in captured.out


# Each committed leaf GDS is a member of the item 2 analog inventory and the
# layout input of its leaf's DRC, LVS and ERC reports. Within one gate
# invocation check_inventory_members and check_native_citations share one
# observed digest per stream (issue #663); each still compares it against its
# own recorded hash and reports its own finding. Every digest goes through
# Path.open (sha256_file), so that is where these tests count.

_ITEM2_ANALOG_OK = "ok   signoff/inventory/item-2-analog-layout.json: 10 inventoried files re-hash"
_ANALOG_ROWS_OK = {row: f"ok   {row}:" for row in ("3.analog", "4.analog", "11.analog")}


def _leaf_gds(root: Path, leaf: str) -> Path:
    return root / f"layout/analog/{leaf}/{leaf}.gds"


def _flip_last_byte(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[-1] ^= 0x01
    path.write_bytes(bytes(data))


def _leaf_stale_findings(rel: str) -> tuple[str, str]:
    """The inventory's and each native report's own stale finding for `rel`."""
    return (
        f"inventoried file {rel} changed since the inventory was taken (stale)",
        f"its layout {rel} changed since the envelope was produced",
    )


@pytest.mark.parametrize("leaf", ["differential_driver", "se_receiver_dp"])
def test_a_stale_leaf_gds_fails_the_inventory_and_every_native_report_of_its_leaf(tree, capsys, leaf):
    """A stream that no longer hashes as committed is stale to the inventory
    and to its leaf's DRC, LVS and ERC reports alike, each on its own
    comparison against its own recorded hash; the other leaves still pass."""
    check, root = tree
    rel = _leaf_gds(root, leaf).relative_to(root).as_posix()
    inventory_stale, native_stale = _leaf_stale_findings(rel)
    _flip_last_byte(root / rel)
    assert not check.run_rehash_checks(manifest_for(check))
    captured = capsys.readouterr()
    assert inventory_stale in captured.err
    assert captured.err.count(native_stale) == 3
    assert _ITEM2_ANALOG_OK not in captured.out
    for ok_line in _ANALOG_ROWS_OK.values():
        assert ok_line not in captured.out
    for other in check.NATIVE_LEAVES:
        if other != leaf:
            assert f"{other}.gds" not in captured.err


def test_a_second_gate_run_sees_a_leaf_gds_edited_since_the_first(tree, capsys):
    """Nothing of the digests is kept between invocations: a stream edited
    after one passing run is re-read by the next, and the inventory and each
    of the leaf's DRC, LVS and ERC reports report it stale."""
    check, root = tree
    leaf = "differential_driver"
    gds = _leaf_gds(root, leaf)
    rel = gds.relative_to(root).as_posix()
    inventory_stale, native_stale = _leaf_stale_findings(rel)
    manifest = manifest_for(check)
    assert check.run_rehash_checks(manifest)
    with gds.open("ab") as handle:
        handle.write(b"\x00")
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest)
    captured = capsys.readouterr()
    assert inventory_stale in captured.err
    assert captured.err.count(native_stale) == 3
    assert _ITEM2_ANALOG_OK not in captured.out
    for ok_line in _ANALOG_ROWS_OK.values():
        assert ok_line not in captured.out


def test_the_inventory_and_the_native_reports_judge_one_observation_of_a_leaf_gds(tree, monkeypatch, capsys):
    """A stream that changes under the gate is judged on one version of its
    bytes: a second open would see the committed stream again, but the
    inventory's read is the one every native report of the leaf compares its
    recorded hash to, so the stale observation is diagnosed by all four rather
    than by the inventory alone -- and the stream is opened once."""
    check, root = tree
    leaf = "differential_driver"
    gds = _leaf_gds(root, leaf)
    rel = gds.relative_to(root).as_posix()
    inventory_stale, native_stale = _leaf_stale_findings(rel)
    committed = gds.read_bytes()
    _flip_last_byte(gds)
    opened = _track_opens(monkeypatch, {gds}, replacement=committed)
    assert not check.run_rehash_checks(manifest_for(check))
    captured = capsys.readouterr()
    assert inventory_stale in captured.err
    assert captured.err.count(native_stale) == 3
    assert _ITEM2_ANALOG_OK not in captured.out
    for ok_line in _ANALOG_ROWS_OK.values():
        assert ok_line not in captured.out
    assert opened == [gds]


@pytest.mark.parametrize("caller", ["inventory", "native"])
def test_a_shared_leaf_gds_digest_is_judged_against_each_callers_own_pin(tree, monkeypatch, capsys, caller):
    """What the checks share is the observation, never a verdict: the stream
    is opened once, and the check whose own record names another hash for it
    fails alone on that comparison while the others pass on the same digest."""
    check, root = tree
    leaf = "differential_driver"
    gds = _leaf_gds(root, leaf)
    rel = gds.relative_to(root).as_posix()
    inventory_stale, native_stale = _leaf_stale_findings(rel)
    stale = "sha256:" + "0" * 64
    if caller == "inventory":
        inventory_path = root / check.ANCHORED["2.analog"][0]
        inventory = json.loads(inventory_path.read_text())
        next(m for m in check._members(inventory) if m["path"] == rel)["sha256"] = stale
        inventory_path.write_text(json.dumps(inventory))
    else:
        report = next(
            c["file"]
            for c in native_citations(manifest_for(check), "3.analog")
            if f"/analog-layout-{leaf}/" in c["file"]
        )
        envelope_path = root / report
        envelope = json.loads(envelope_path.read_text())
        envelope["provenance"]["input"]["content_hash"] = stale
        envelope_path.write_text(json.dumps(envelope))
    opened = _track_opens(monkeypatch, {gds})
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest_for(check))
    captured = capsys.readouterr()
    assert opened == [gds]
    if caller == "inventory":
        assert inventory_stale in captured.err
        assert native_stale not in captured.err
        for ok_line in _ANALOG_ROWS_OK.values():
            assert ok_line in captured.out
    else:
        assert f"{native_stale} (recorded {stale})" in captured.err
        assert inventory_stale not in captured.err
        assert _ITEM2_ANALOG_OK in captured.out


def test_a_standalone_inventory_or_native_check_observes_the_root_it_is_given(tree, capsys):
    """Called outside run_rehash_checks, each check takes its own observation
    and keeps nothing for its next call: a stream edited between two
    standalone calls is stale in the second, to the inventory and to the
    native reports alike."""
    check, root = tree
    leaf = "differential_driver"
    gds = _leaf_gds(root, leaf)
    rel = gds.relative_to(root).as_posix()
    inventory_stale, native_stale = _leaf_stale_findings(rel)
    manifest = manifest_for(check)
    assert check.check_inventory_members()
    assert check.check_native_citations(manifest)
    with gds.open("ab") as handle:
        handle.write(b"\x00")
    capsys.readouterr()
    assert not check.check_inventory_members()
    assert not check.check_native_citations(manifest)
    err = capsys.readouterr().err
    assert inventory_stale in err
    assert native_stale in err


# --- item 2 digital: the routed usb_utmi_top stream attestation (issue #207)


def _item2_envelope(root: Path, check) -> dict:
    return json.loads((root / check.ITEM2_DIGITAL[1]).read_text())


def _write_item2_envelope(root: Path, check, envelope: dict) -> None:
    (root / check.ITEM2_DIGITAL[1]).write_text(json.dumps(envelope))


def _item2_members(check) -> list[str]:
    envelope = json.loads((REAL_ROOT / check.ITEM2_DIGITAL[1]).read_text())
    return [member["path"]["path"] for member in envelope["provenance"]["input"]["paths"]]


def test_item2_digital_passes_on_the_real_tree(tree):
    """The digital partition of item 2 cites the stream attestation: the
    routed usb_utmi_top GDS and what it was built from (netlist, request),
    bound by hash under one set digest the manifest pins. The driver's source
    is deliberately not a member (issue #964)."""
    check, root = tree
    members = _item2_members(check)
    assert check.ITEM2_DIGITAL_STREAM in members
    assert {
        "design/netlist/usb_utmi_top.v",
        "flow/request-par-usb_utmi_top.json",
    } <= set(members)
    assert "flow/run_physical_utmi_top.py" not in members
    assert not any("utmi_stub" in path for path in members)
    assert manifest_for(check)["evidence"]["2.digital"]["file"] == check.ITEM2_DIGITAL[1]
    assert check.check_item2_digital(manifest_for(check))
    # The attestation is klt's, not hand-rolled: the generic re-hash leaves it
    # to check_item2_digital and the ANCHORED rewrite never touches it.
    assert "2.digital" not in check.ANCHORED
    assert check.check_evidence_envelopes(manifest_for(check))


@pytest.mark.parametrize(
    "mutated",
    [
        "layout/usb_utmi_top.gds",  # the stream
        "design/netlist/usb_utmi_top.v",  # what it was routed from
        "flow/request-par-usb_utmi_top.json",  # the P&R request
    ],
)
def test_a_one_byte_change_to_a_bound_item2_input_fails_the_gate(tree, mutated, capsys):
    check, root = tree
    path = root / mutated
    data = bytearray(path.read_bytes())
    data[-1] ^= 0x01
    path.write_bytes(bytes(data))
    assert not check.check_item2_digital(manifest_for(check))
    assert f"bound input {mutated} changed since the stream was attested" in capsys.readouterr().err
    # The stub's stream is not a stand-in for the real top.
    assert not (root / "layout/utmi_stub.gds").exists()


def test_the_item2_attestation_carries_the_regeneration_claim(tree):
    """The claim the grader grades: the generator is the committed command,
    naming the bound inputs it reads, and its hash is the set digest both the envelope and the
    manifest pin (the --attest 2 contract when inputs are declared)."""
    check, root = tree
    envelope = _item2_envelope(root, check)
    claim = envelope["provenance"]["regeneration"]
    assert claim["generator"] == check.ITEM2_DIGITAL_GENERATOR
    assert claim["generator"].startswith(
        "PDK=sky130A python3 flow/run_physical_utmi_top.py --corners ss_n40C_1v60 --no-record  # "
    )
    for member in envelope["provenance"]["input"]["paths"]:
        if member["role"] != "stream":
            assert member["path"]["path"] in claim["generator"]
    pin = envelope["provenance"]["input"]["content_hash"]
    assert claim["regenerated_hash"] == pin
    assert manifest_for(check)["evidence"]["2.digital"]["content_hash"] == pin
    assert check._set_digest(
        {
            m["path"]["path"]: m["content_hash"]
            for m in envelope["provenance"]["input"]["paths"]
        }
    ) == pin
    stream = next(m for m in envelope["provenance"]["input"]["paths"] if m["role"] == "stream")
    assert stream["path"]["path"] == "layout/usb_utmi_top.gds"
    assert stream["content_hash"] in envelope["attestation"]["description"]
    assert envelope["attestation"]["producer"] == "klt signoff --attest"
    assert envelope["attestation"]["check_count"] == len(envelope["attestation"]["checks"])


@pytest.mark.parametrize(
    "edit",
    [
        "no_claim",  # the envelope no longer says the stream regenerates
        "claim_names_no_bound_input",  # a generator naming nothing pinned
        "claim_other_command",  # names a bound input, but another script
        "claim_hash",  # stale_artifact: not the bytes the envelope binds
        "manifest_pin",  # the manifest pins something else
        "inventory",  # the attested inventory moved
        "newer_record",  # a later run replaced the stream
        "no_record",
    ],
)
def test_an_item2_attestation_that_disagrees_with_the_tree_fails(tree, capsys, edit):
    check, root = tree
    assert check.check_item2_digital(manifest_for(check))
    capsys.readouterr()
    manifest = manifest_for(check)
    envelope = _item2_envelope(root, check)
    # Only physical records write the stream: the same directory also holds
    # the synthesis-only and postlayout-verification records of the nominal
    # corner, which sort after the physical ones and are not producing runs
    # for item 2.
    records = sorted(
        p
        for p in (root / check.ITEM2_RECORDS).glob(f"*-{check.ITEM2_LAYOUT_OF_RECORD_CORNER}.md")
        if check._record_meta(p).get("record_kind") == check.ITEM2_RECORD_KIND
    )
    if edit == "no_claim":
        del envelope["provenance"]["regeneration"]
        _write_item2_envelope(root, check, envelope)
    elif edit == "claim_names_no_bound_input":
        envelope["provenance"]["regeneration"]["generator"] = "python3 tools/other_gen.py"
        _write_item2_envelope(root, check, envelope)
    elif edit == "claim_other_command":
        envelope["provenance"]["regeneration"]["generator"] = (
            "python3 tools/other_gen.py design/netlist/usb_utmi_top.v"
        )
        _write_item2_envelope(root, check, envelope)
    elif edit == "claim_hash":
        envelope["provenance"]["regeneration"]["regenerated_hash"] = "sha256:" + "0" * 64
        _write_item2_envelope(root, check, envelope)
    elif edit == "manifest_pin":
        manifest["evidence"]["2.digital"]["content_hash"] = "sha256:" + "0" * 64
    elif edit == "inventory":
        with (root / check.ITEM2_DIGITAL[0]).open("a") as handle:
            handle.write(" ")
    elif edit == "newer_record":
        meta = check._record_meta(records[-1])
        for artifact in meta["provenance"]["artifacts"]:
            if artifact["path"] == check.ITEM2_DIGITAL_STREAM:
                artifact["content_hash"] = "sha256:" + "0" * 64
        later = records[-1].with_name(f"29990101-000000-0000000-{check.ITEM2_LAYOUT_OF_RECORD_CORNER}.md")
        later.write_text(
            "<!-- record-meta\n"
            + json.dumps(meta, indent=2)
            + "\n-->\n"
        )
    else:
        for record in records:
            record.unlink()
    assert not check.check_item2_digital(manifest)
    err = capsys.readouterr().err
    assert check.ITEM2_DIGITAL[1] in err
    if edit == "newer_record":
        assert "is not the stream 29990101-000000-0000000-ss_n40C_1v60 wrote" in err
    elif edit == "claim_names_no_bound_input":
        assert "names no bound input" in err
    elif edit == "claim_other_command":
        assert "is not the committed command" in err
    elif edit == "claim_hash":
        assert "not what the re-run produced" in err
    elif edit == "no_claim":
        assert "carries no regeneration claim" in err


def test_item2_digital_ignores_synthesis_only_records_for_the_stream_binding(tree):
    """Only a physical record writes layout/usb_utmi_top.gds: a later
    synthesis-only record of the nominal corner is not a newer producing run,
    so the stream stays bound to the latest physical record of the
    layout-of-record corner."""
    check, root = tree
    records = sorted(
        (root / check.ITEM2_RECORDS).glob(f"*-{check.ITEM7_NOMINAL_CORNER}.md")
    )
    synthesis = next(
        p for p in records
        if check._record_meta(p).get("record_kind") == "synthesis-only"
    )
    later = synthesis.with_name(f"29990101-000000-0000000-{check.ITEM7_NOMINAL_CORNER}.md")
    later.write_text(synthesis.read_text())
    assert check.check_item2_digital(manifest_for(check))


@needs_pinned_klt
def test_grader_grades_the_item2_digital_attestation_met(tree):
    """The shape CI depends on: the pinned grader re-hashes the bound set,
    grades the regeneration claim and renders the digital row met with the
    claim echoed; the analog row keeps its own inventory citation."""
    check, root = tree
    report = grade(root)
    rows = {i["partition"]: i for i in report["items"] if i["tier"] == "T1" and i["id"] == 2}
    assert rows["digital"]["status"] == "met", rows["digital"]
    binding = rows["digital"]["citation"]["artifact_binding"]
    assert binding["input_verified"] is True
    assert len(binding["members"]) == 3
    assert all(m["status"] == "verified" for m in binding["members"])
    assert binding["regeneration"]["executed_by_klt"] is False
    assert binding["regeneration"]["regenerated_hash"] == binding["content_hash"]
    assert rows["analog"]["status"] == "met"


@needs_pinned_klt
def test_grader_renders_item2_digital_stale_when_a_bound_input_moves(tree):
    """Editing a declared input while the stream stays byte-identical is
    stale_evidence for the digital row alone."""
    check, root = tree
    with (root / "flow/request-par-usb_utmi_top.json").open("a") as handle:
        handle.write(" ")
    rows = {i["partition"]: i for i in grade(root)["items"] if i["tier"] == "T1" and i["id"] == 2}
    assert rows["digital"]["status"] == "unmet"
    assert rows["digital"]["reason"] == "stale_evidence"
    assert rows["analog"]["reason"] != "stale_evidence"


def grade(root: Path) -> dict:
    proc = subprocess.run(
        ["klt", "signoff", "--manifest", "signoff/block-manifest.json", "--format", "json"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert proc.returncode in (0, 3), proc.stderr
    return json.loads(proc.stdout)


# --- --pins-only: the grader-free half of the gate


@pytest.mark.parametrize(
    ("caller", "expected_modes"),
    [
        ("run_rehash_checks", ["r", "rb"]),  # item 10 also hashes the pin file
        ("check_attested", ["r"]),
        ("check_item2_digital", ["r"]),
        ("check_item7_digital", ["r"]),
    ],
)
def test_repair_hints_read_the_grader_version_once(tree, monkeypatch, caller, expected_modes):
    check, _ = tree
    modes = []
    _track_opens(monkeypatch, {check.TOOLCHAIN}, modes=modes)
    assert getattr(check, caller)(manifest_for(check))
    assert sorted(modes) == expected_modes


@pytest.mark.parametrize(
    ("argv", "pin_readable"),
    [([], True), (["--regen"], True), (["--pins-only"], True), (["--pins-only"], False)],
    ids=["default", "regen", "pins-only", "pins-only-unreadable-pin"],
)
def test_one_cli_run_reads_the_grader_version_once(
    tree, monkeypatch, tmp_path_factory, capsys, argv, pin_readable
):
    """Through main(), with a stale pin so repair hints are printed: the pin
    is parsed once, every hint names what that read returned (the fallback
    when it is unreadable), and item 10 still hashes the file itself."""
    check, _ = tree
    if "--pins-only" not in argv:
        _pinned_klt_on_path(check, monkeypatch, tmp_path_factory)
    expected = check.pinned_grader_version()
    manifest = manifest_for(check)
    manifest["evidence"][check.ITEM7_DIGITAL_KEY]["file"] = "stale-report.json"
    check.MANIFEST.write_text(json.dumps(manifest))
    if not pin_readable:
        check.TOOLCHAIN.write_text("{")
        expected = "<klt.package_version in signoff/toolchain.json>"
    modes = []
    _track_opens(monkeypatch, {check.TOOLCHAIN}, modes=modes)

    assert check.main(argv) == 1

    # --regen also hashes the pin file when it re-pins the item-10 inventory.
    assert sorted(modes) == ["r", "rb"] + ["rb"] * ("--regen" in argv)
    err = capsys.readouterr().err
    assert f"With klt {expected} on PATH after re-running" in err
    if "--pins-only" in argv:
        assert f"klayout-tools[functional-verification]=={expected}" in err


def test_rehash_repair_hint_uses_the_current_grader_pin(tree, capsys):
    check, _ = tree
    manifest = manifest_for(check)
    manifest["evidence"][check.ITEM7_DIGITAL_KEY]["file"] = "stale-report.json"
    pin = json.loads(check.TOOLCHAIN.read_text())
    pin["klt"]["package_version"] = "9.9.9"
    for contents, expected in [
        ("{", "<klt.package_version in signoff/toolchain.json>"),
        (json.dumps(pin), "9.9.9"),
    ]:
        check.TOOLCHAIN.write_text(contents)
        assert not check.run_rehash_checks(manifest)
        assert (
            f"     With klt {expected} on PATH after re-running "
            "flow/postlayout_verify_utmi_top.py, cite the new record's "
            'functional-verification-report.json under "7.digital" with content_hash set to '
            "its provenance.input.content_hash, then python3 signoff/check.py --regen"
        ) in capsys.readouterr().err.splitlines()


def test_pins_only_passes_without_klt_on_path(tree, monkeypatch, capsys):
    """--pins-only is genuinely toolchain-free: with nothing findable on
    PATH it must still run the re-hash checks and pass a fresh tree, i.e.
    it must not trip the main() klt-on-PATH guard."""
    check, _ = tree
    monkeypatch.setattr(check.shutil, "which", lambda name: None)
    assert check.main(["--pins-only"]) == 0
    assert "pins-only" in capsys.readouterr().out


def test_pins_only_fails_on_a_mutated_pinned_member_and_prints_the_recipe(
    tree, capsys
):
    """One appended byte to README.md reds --pins-only, names the stale
    member and prints the grader-free refresh recipe -- no second lookup.
    The hint defers the PATH rules to the README recipe (their single
    home), so the venv-bin PATH form it must not resurrect is pinned
    absent here. The hint's uv pip install line is the README recipe's
    line with $VER filled in -- the coupling whose loss was the #348
    drift (issue #379)."""
    check, root = tree
    with (root / "README.md").open("a") as handle:
        handle.write("\n")
    assert check.main(["--pins-only"]) == 1
    err = capsys.readouterr().err
    assert "README.md" in err
    assert "How to re-run the grading" in err
    assert "uv venv /tmp/signoff-grader" in err
    assert "--regen" in err
    assert 'PATH="/tmp/signoff-grader/bin:$PATH"' not in err
    install_line = next(
        line.strip()
        for line in err.splitlines()
        if line.strip().startswith("uv pip install")
    )
    readme = (REAL_ROOT / "signoff" / "README.md").read_text()
    assert install_line.replace(check.pinned_grader_version(), "$VER") in readme


_STATUS_ROW = re.compile(r"^\| (\d+) — [^|]*\((analog|digital|both)\) \|")


def _status_row(item: str, partition: str) -> str:
    """The one status-table row of ``item`` for ``partition``."""
    rows = []
    for line in (REAL_ROOT / "signoff" / "README.md").read_text().splitlines():
        match = _STATUS_ROW.match(line)
        if match and match.group(1, 2) == (item, partition):
            rows.append(line)
    assert len(rows) == 1, (item, partition, rows)
    return rows[0]


@pytest.mark.parametrize(
    ("item", "partition", "citation", "digest_of"),
    [
        pytest.param(
            "8",
            "both",
            r"pinning that file \(sha256 `([^`]*)`\)",
            lambda check: check.load_manifest()["evidence"]["8"]["content_hash"],
            id="item-8-the-manifest-pin",
        ),
        pytest.param(
            "2",
            "digital",
            r"the GDS \(`sha256:([^`]*)`\)",
            lambda check: check.sha256_file(REAL_ROOT / "layout/usb_utmi_top.gds"),
            id="item-2-the-attested-stream",
        ),
        pytest.param(
            "11",
            "analog",
            r"`differential_driver\.gds` \(`sha256:([^`]*)`\)",
            lambda check: check.sha256_file(
                REAL_ROOT / "layout/analog/differential_driver/differential_driver.gds"
            ),
            id="item-11-the-driver-gds",
        ),
        pytest.param(
            "11",
            "analog",
            r"`erc-supply-spec\.json` \(`sha256:([^`]*)`\)",
            lambda check: check.sha256_file(
                REAL_ROOT
                / "layout/analog/differential_driver/erc-supply-spec.json"
            ),
            id="item-11-the-erc-supply-spec",
        ),
    ],
)
def test_the_readme_abbreviates_the_hash_the_tree_holds(
    item, partition, citation, digest_of
):
    """Every abbreviated sha256 the status table restates in prose is a
    prefix of what the tree holds: the manifest pin for item 8, the file's
    own hash for the rest. No gate reads these tokens -- check.py compares
    pins against envelopes, never against this sentence -- so one rots
    silently each time its file is re-pinned (issue #881: the item 8 token,
    three times running). ``citation`` matches the artifact's own citation in
    its item's row and captures the complete token, so two hashes trading
    places or an extra leading digit fails, and so does a row reworded to
    drop the citation. Deliberately not guarded: the superseded stream and
    the open_pdks revision the item 2 row names, commit SHAs, and the full
    klt deck hash -- none restates a file the tree holds."""
    check = _load_check()
    expected = digest_of(check).removeprefix("sha256:")[:8] + "…"
    row = _status_row(item, partition)
    tokens = re.findall(citation, row)
    assert tokens and set(tokens) == {expected}, (
        f"row {item} ({partition}) cites {tokens} at {citation!r}, not {expected}"
    )


def test_pins_only_is_not_readme_special_cased(tree, capsys):
    """Any pinned member moving fails the mode, not just README.md (here:
    signoff/toolchain.json, an item-10 inventory member)."""
    check, root = tree
    with (root / "signoff" / "toolchain.json").open("a") as handle:
        handle.write("\n")
    assert check.main(["--pins-only"]) == 1
    assert "signoff/toolchain.json" in capsys.readouterr().err


def test_pins_only_and_regen_are_mutually_exclusive(tree, capsys):
    """--pins-only --regen must exit non-zero with an explicit error, never
    silently preferring one flag."""
    check, _ = tree
    with pytest.raises(SystemExit) as excinfo:
        check.main(["--pins-only", "--regen"])
    assert excinfo.value.code != 0
    assert "mutually exclusive" in capsys.readouterr().err


# --- the pinned grader is a prerequisite for grading and --regen (issue #545)


def _klt_stub(bindir: Path, identity: dict, log: Path, report: dict | None = None) -> None:
    """An executable `klt` in `bindir` that appends every command it receives
    to `log`, answers `version --format json` with `identity`, answers
    `signoff --manifest` with `report` when one is given, and refuses
    everything else."""
    stub = _mk(bindir / "klt")
    stub.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        f"with open({str(log)!r}, 'a') as handle:\n"
        "    handle.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "if sys.argv[1:] == ['version', '--format', 'json']:\n"
        f"    print(json.dumps({identity!r}))\n"
        "    sys.exit(0)\n"
        f"if {report is not None!r} and sys.argv[1:3] == ['signoff', '--manifest']:\n"
        f"    print(json.dumps({report!r}))\n"
        "    sys.exit(0)\n"
        "sys.exit(2)\n"
    )
    stub.chmod(0o755)


def _pinned_klt_on_path(check, monkeypatch, tmp_path_factory) -> None:
    """Put a `klt` stub on PATH that passes the identity check and answers
    `signoff --manifest` with a fixed report."""
    bindir = tmp_path_factory.mktemp("klt-stub")
    _klt_stub(
        bindir,
        {
            "package_version": check.pinned_grader()[0],
            "git_tag": check.pinned_grader()[1],
            "is_release": True,
        },
        bindir / "commands.log",
        report={"tier": "T1", "t1_item_count": 1, "t1_met_count": 1},
    )
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}")


def _tree_bytes(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@pytest.mark.parametrize("mode", [[], ["--regen"]], ids=["default", "regen"])
def test_a_rejected_grader_stops_the_gate_before_any_regen_or_grading(
    tree, monkeypatch, tmp_path_factory, capsys, mode
):
    """A klt on PATH whose build identity is not the pinned wheel's (here the
    dangerous case: the same version number, a non-release build) makes
    main() exit 1 having sent klt nothing but the identity command. No pin
    is refreshed, nothing is graded, signoff-report.json is left as committed
    and the re-hash checks do not run either. The stale README.md makes a
    premature --regen observable even if the grader were never called:
    refresh_anchored would re-hash it into the item-10 inventory."""
    check, root = tree
    bindir = tmp_path_factory.mktemp("klt-stub")
    log = bindir / "commands.log"
    _klt_stub(
        bindir,
        {
            "package_version": check.pinned_grader()[0],
            "git_tag": None,
            "is_release": False,
        },
        log,
    )
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}")
    with (root / "README.md").open("a") as handle:
        handle.write("\n")
    before = _tree_bytes(root)

    assert check.main(mode) == 1

    err = capsys.readouterr().err
    assert "the klt on PATH is not the pinned grading build" in err
    after = _tree_bytes(root)
    assert after == before, sorted(
        name for name in after.keys() | before.keys() if after.get(name) != before.get(name)
    )
    assert [json.loads(line) for line in log.read_text().splitlines()] == [
        ["version", "--format", "json"]
    ]
    assert "changed since the inventory was taken" not in err
    assert "no longer matches" not in err


# --- the grader-dependent tests run only under the pinned wheel (issue #706) ---
#
# Every test in this file that runs the real `klt` carries
# `needs_pinned_klt`, the module-level marker near the top. The marker asks
# the gate's own identity probe, `probe_grader`, and skips with
# the gate's reason, so those tests run under exactly the builds
# `python3 signoff/check.py` grades with. The presence-only gate it replaced
# ran them under any klt at all: a host's newer dev build graded the item-2
# analog row unmet and failed a test whose committed row grades met under
# the pin.


def _klt_identity(check, build: str) -> dict:
    """The `version --format json` identity of a named klt build: the pinned
    released wheel, a host's newer dev build, or the same version number
    built from git -- the klayout-tools#2216 case, which a version-only
    comparison lets through and the gate rejects on build identity."""
    if build == "pinned-wheel":
        return {
            "package_version": check.pinned_grader()[0],
            "git_tag": check.pinned_grader()[1],
            "is_release": True,
        }
    if build == "newer-dev-build":
        return {"package_version": "0.10.6.dev4+g9919349350d2", "git_tag": None, "is_release": False}
    assert build == "same-version-snapshot"
    return {"package_version": check.pinned_grader()[0], "git_tag": None, "is_release": False}


def _klt_with_identity(monkeypatch, tmp_path_factory, identity: dict) -> None:
    """A `klt` stub first on PATH that answers `version --format json` with
    `identity` and refuses everything else."""
    bindir = tmp_path_factory.mktemp("klt-stub")
    _klt_stub(bindir, identity, bindir / "commands.log")
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}")


def _klt_answering(
    bindir: Path, stdout: str = "", exit_code: int = 0, stderr: str = ""
) -> None:
    """A `klt` in `bindir` that writes `stdout` and `stderr` and exits with
    `exit_code`, whatever it is asked."""
    stub = _mk(bindir / "klt")
    stub.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        f"sys.stdout.write({stdout!r})\n"
        f"sys.stderr.write({stderr!r})\n"
        f"sys.exit({exit_code})\n"
    )
    stub.chmod(0o755)


@pytest.fixture()
def grader_pin(tmp_path, monkeypatch):
    """The committed grader pin under a throwaway root, for the identity
    tests alone.

    probe_grader reads the pin from TOOLCHAIN and judges the klt on PATH;
    it opens nothing else in the tree, so these tests need neither the
    manifest nor the inventories. Each test gets its own copy of the pin:
    the tag-change and malformed-pin tests overwrite theirs.
    """
    check = _load_check()
    pin = _mk(tmp_path / PIN_FILE)
    shutil.copy(REAL_ROOT / PIN_FILE, pin)
    monkeypatch.setattr(check, "TOOLCHAIN", pin)
    return check, tmp_path


@pytest.mark.parametrize(
    "build", ["pinned-wheel", "newer-dev-build", "same-version-snapshot"]
)
def test_the_klt_marker_skips_exactly_the_builds_the_gate_rejects(
    grader_pin, monkeypatch, tmp_path_factory, capsys, build
):
    """The marker and the gate judge PATH with one probe, so the
    grader-dependent tests run under exactly the klt the gate grades with:
    the pinned wheel passes the gate and runs them; any other build fails
    the gate and skips them, with the gate's own reason on one line, naming
    the build found and the pin wanted."""
    check, _ = grader_pin
    identity = _klt_identity(check, build)
    _klt_with_identity(monkeypatch, tmp_path_factory, identity)

    reason = _pinned_klt_skip_reason(check)

    gate_ok = check.check_toolchain_pin() is not None
    err = capsys.readouterr().err
    assert gate_ok is (build == "pinned-wheel")
    assert (reason is None) is gate_ok
    if gate_ok:
        assert err == ""
        return
    assert reason == " ".join(err.removeprefix("FAIL ").split())
    assert identity["package_version"] in reason
    assert check.pinned_grader()[0] in reason
    assert check.pinned_grader()[1] in reason


def test_the_gate_prints_the_identity_it_verified_from_one_pin_read(
    grader_pin, monkeypatch, tmp_path_factory, capsys
):
    """The success line names the version and tag the probe compared: the pin
    file is read once, so a change to it after the comparison cannot change
    what the gate says it accepted."""
    check, _ = grader_pin
    identity = _klt_identity(check, "pinned-wheel")
    _klt_with_identity(monkeypatch, tmp_path_factory, identity)
    read_pin = check.pinned_grader
    reads = []

    def counted_read():
        reads.append(None)
        return read_pin()

    monkeypatch.setattr(check, "pinned_grader", counted_read)

    assert check.check_toolchain_pin()

    assert len(reads) == 1
    assert capsys.readouterr().out == (
        "ok   grader is the pinned released wheel "
        f"(klt {identity['package_version']}, {identity['git_tag']})\n"
    )


def test_the_gate_holds_the_grader_to_the_tag_the_pin_file_records(
    grader_pin, monkeypatch, tmp_path_factory, capsys
):
    """The expected identity comes from signoff/toolchain.json alone: the
    build the gate accepted is rejected once the file's release tag moves."""
    check, root = grader_pin
    _klt_with_identity(monkeypatch, tmp_path_factory, _klt_identity(check, "pinned-wheel"))
    assert check.check_toolchain_pin()

    path = root / "signoff" / "toolchain.json"
    document = json.loads(path.read_text())
    document["klt"]["release"]["git_tag"] = "v9.9.9"
    path.write_text(json.dumps(document))

    assert not check.check_toolchain_pin()
    assert "git_tag v9.9.9" in capsys.readouterr().err


@pytest.mark.parametrize(
    "klt",
    [
        {"package_version": "0.10.0"},
        {"package_version": "0.10.0", "release": {"git_tag": None}},
        {"package_version": "", "release": {"git_tag": "v0.10.0"}},
        None,
    ],
    ids=["no-release", "null-tag", "empty-version", "null-klt"],
)
def test_an_incomplete_grading_pin_fails_the_gate(grader_pin, capsys, klt):
    """A pin file that does not state both the version and the tag is a
    reported failure, never a traceback or a pin that matches anything."""
    check, root = grader_pin
    (root / "signoff" / "toolchain.json").write_bytes(_pin_document(klt))

    assert not check.check_toolchain_pin()
    assert "toolchain.json: unreadable grading pin" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("answer", "words"),
    [
        (None, "klt is not on PATH"),
        (("", 7, "boom"), "klt version exited 7: boom"),
        (("klt 0.10.0", 0, ""), "klt version produced output that is not valid JSON"),
        (("[]", 0, ""), "klt version produced output that is not a JSON object"),
    ],
    ids=["absent", "exits-nonzero", "not-json", "not-an-object"],
)
def test_the_klt_marker_skips_rather_than_errors_on_an_unusable_klt(
    grader_pin, monkeypatch, tmp_path, capsys, answer, words
):
    """No klt at all, or one that cannot say what it is, skips the
    grader-dependent tests with a clear reason and never raises: the marker
    is judged when this module is imported, so an exception there would be
    a collection error. The gate fails the same PATH with the same words.
    An absent klt still names the pin to install."""
    check, _ = grader_pin
    bindir = _mk(tmp_path / "klt-stub" / "klt").parent
    if answer is not None:
        _klt_answering(bindir, *answer)
    monkeypatch.setenv("PATH", str(bindir))

    reason = _pinned_klt_skip_reason(check)

    assert reason is not None and words in reason
    assert "\n" not in reason
    if answer is None:
        assert check.pinned_grader()[0] in reason
    assert not check.check_toolchain_pin()
    assert reason == " ".join(capsys.readouterr().err.removeprefix("FAIL ").split())


# --- --regen saves the manifest once (issue #616) ------------------------------
#
# The three refresh helpers update the manifest main() already loaded and
# never touch the file: only main() saves it, once, after the whole refresh
# sequence. Every read_text and write_text goes through Path.open, so that is
# where these tests count the wrapper's manifest opens, by mode.


def _track_manifest_opens(monkeypatch, manifest: Path) -> list[str]:
    """Every open of ``manifest`` from here on, as its open mode."""
    real_open = Path.open
    opens = []

    def open_(self, mode="r", *args, **kwargs):
        if self == manifest:
            opens.append(mode)
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_)
    return opens


def _regen_through_the_cli(check, monkeypatch, tmp_path_factory) -> int:
    """main(["--regen"]) under a klt stub that passes the identity check,
    asserting the wrapper read the manifest once and wrote it once."""
    _pinned_klt_on_path(check, monkeypatch, tmp_path_factory)
    opens = _track_manifest_opens(monkeypatch, check.MANIFEST)
    rc = check.main(["--regen"])
    assert opens == ["r", "w"]
    return rc


def test_regen_leaves_a_fresh_manifest_byte_identical(tree, monkeypatch, tmp_path_factory):
    """On a tree whose pins are all current, --regen re-derives the same
    manifest: the committed bytes come back unchanged through the one save."""
    check, root = tree
    committed = check.MANIFEST.read_bytes()

    assert _regen_through_the_cli(check, monkeypatch, tmp_path_factory) == 0

    with open(check.MANIFEST, "rb") as handle:
        assert handle.read() == committed


def test_regen_repairs_a_stale_item5_pin(tree, monkeypatch, tmp_path_factory):
    """A stale regenerable pin reaches disk through the one save: the re-hash
    checks fail on the committed manifest and pass on the saved one, which
    re-pins the citation to the input hash its report records."""
    check, root = tree
    cite = _edit_item5_citation(root, content_hash="sha256:" + "c" * 64)
    assert not check.run_rehash_checks(_manifest(root))

    assert _regen_through_the_cli(check, monkeypatch, tmp_path_factory) == 0

    assert _item5_cites(root)[0]["content_hash"] == _input_pin(root, cite)
    assert check.run_rehash_checks(_manifest(root))


def test_regen_repairs_a_stale_item8_pin(tree, monkeypatch, tmp_path_factory):
    """A moved characterization report re-pins item 8 in the envelope and
    the manifest alike."""
    check, root = tree
    with (root / "docs" / "characterization.md").open("a") as handle:
        handle.write("\n")
    assert not check.run_rehash_checks(_manifest(root))

    assert _regen_through_the_cli(check, monkeypatch, tmp_path_factory) == 0

    expected = check.sha256_file(root / "docs" / "characterization.md")
    assert _manifest(root)["evidence"]["8"]["content_hash"] == expected
    envelope = json.loads((root / check.CHARACTERIZATION_ENVELOPE).read_text())
    assert envelope["provenance"]["input"]["content_hash"] == expected
    assert check.run_rehash_checks(_manifest(root))


def test_regen_repairs_a_stale_anchored_pin(tree, monkeypatch, tmp_path_factory):
    """A moved inventoried file re-hashes its inventory and re-pins the
    envelope the manifest cites for it. Both pins are the digest of the bytes
    written. The inventories whose members did not move are not rewritten --
    original bytes, formatting and all -- and both their pins are the digest
    of those as committed."""
    check, root = tree
    with (root / "README.md").open("a") as handle:
        handle.write("\n")
    assert not check.run_rehash_checks(_manifest(root))
    committed = {item: (root / entry[0]).read_bytes() for item, entry in check.ANCHORED.items()}

    assert _regen_through_the_cli(check, monkeypatch, tmp_path_factory) == 0

    manifest = _manifest(root)
    for item, (name, envelope_rel, _claim) in check.ANCHORED.items():
        with open(root / name, "rb") as handle:
            on_disk = handle.read()
        pin = "sha256:" + hashlib.sha256(on_disk).hexdigest()
        assert manifest["evidence"][item]["content_hash"] == pin
        envelope = json.loads((root / envelope_rel).read_text())
        assert envelope["provenance"]["input"]["content_hash"] == pin
        if item == "10":
            assert on_disk != committed[item]
            readme = next(
                m for m in check._members(json.loads(on_disk)) if m["path"] == "README.md"
            )
            assert readme["sha256"] == check.sha256_file(root / "README.md")
        else:
            assert on_disk == committed[item]
    assert check.run_rehash_checks(manifest)


@pytest.mark.parametrize("later", ["refresh_anchored", "refresh_item6"])
def test_a_later_refresh_that_raises_leaves_the_manifest_unsaved(
    tree, monkeypatch, tmp_path_factory, later
):
    """No refresh publishes its own copy of the manifest. The item-8 refresh
    has already re-derived a new pin in memory when a later refresh raises:
    the committed manifest stays byte-for-byte as it was -- still carrying
    the stale item-8 pin -- and was never opened for writing."""
    check, root = tree
    _pinned_klt_on_path(check, monkeypatch, tmp_path_factory)
    with (root / "docs" / "characterization.md").open("a") as handle:
        handle.write("\n")
    committed = check.MANIFEST.read_bytes()
    assert json.loads(committed)["evidence"]["8"]["content_hash"] != check.sha256_file(
        root / "docs" / "characterization.md"
    )

    def raise_(manifest):
        raise RuntimeError(f"{later} failed")

    monkeypatch.setattr(check, later, raise_)
    opens = _track_manifest_opens(monkeypatch, check.MANIFEST)

    with pytest.raises(RuntimeError, match=f"{later} failed"):
        check.main(["--regen"])

    with open(check.MANIFEST, "rb") as handle:
        assert handle.read() == committed
    assert opens == ["r"]


# --- the refresh pins the bytes it re-hashed from (issue #676) ----------------
#
# refresh_anchored reads each inventory once: its members are re-hashed from
# that read, and the pin it publishes to the envelope and the manifest alike
# is the digest of those same bytes -- as read when no member moved, as
# written when one did. The verification that follows the manifest save reads
# the finished files afresh (_read_anchored_inventories), so a file replaced
# after the refresh is reported against the pin rather than matched by it.


def test_the_refresh_reads_each_inventory_once_and_rewrites_only_the_one_that_moved(
    tree, monkeypatch, capsys
):
    """A moved member costs no second read: each inventory is read once, the
    one whose member moved is then written once, and the other two are not
    written at all. The note names the one inventory whose member moved, and
    only that one."""
    check, root = tree
    with (root / "README.md").open("a") as handle:
        handle.write("\n")
    inventories = _anchored_inventories(check, root)
    moved = inventories[check.ANCHORED["10"][0]]
    modes: list[str] = []
    opened = _track_opens(monkeypatch, set(inventories.values()), modes=modes)

    check.refresh_anchored(manifest_for(check))

    by_path: dict[Path, list[str]] = {}
    for path, mode in zip(opened, modes, strict=True):
        by_path.setdefault(path, []).append(mode)
    assert by_path == {
        inventories[check.ANCHORED["2.analog"][0]]: ["rb"],
        inventories[check.ANCHORED["9"][0]]: ["rb"],
        moved: ["rb", "wb"],
    }
    notes = [
        line
        for line in capsys.readouterr().err.splitlines()
        if line.startswith("note ") and ": re-hashed " in line
    ]
    assert notes == [f"note {check.ANCHORED['10'][0]}: re-hashed README.md."]


def test_regen_pins_an_inventory_no_member_of_which_moved_by_the_bytes_as_they_lie(
    tree, monkeypatch, tmp_path_factory
):
    """No member moved, so the refresh rewrites nothing: an inventory whose
    formatting was changed is pinned by the bytes as they lie -- not by a
    re-serialisation of its content -- and is left exactly as it lies."""
    check, root = tree
    name, envelope_rel, _claim = check.ANCHORED["2.analog"]
    inventory = json.loads((root / name).read_text())
    reformatted = (json.dumps(inventory, indent=4) + "\n").encode()
    (root / name).write_bytes(reformatted)
    assert not check.run_rehash_checks(_manifest(root))

    assert _regen_through_the_cli(check, monkeypatch, tmp_path_factory) == 0

    with open(root / name, "rb") as handle:
        assert handle.read() == reformatted
    pin = "sha256:" + hashlib.sha256(reformatted).hexdigest()
    assert _manifest(root)["evidence"]["2.analog"]["content_hash"] == pin
    envelope = json.loads((root / envelope_rel).read_text())
    assert envelope["provenance"]["input"]["content_hash"] == pin
    assert check.run_rehash_checks(_manifest(root))


def test_an_inventory_replaced_between_the_refresh_and_the_verification_is_reported(
    tree, monkeypatch, tmp_path_factory, capsys
):
    """The verification judges the finished files on its own read. An item 9
    inventory replaced after the refresh's one read -- here one testbench
    fewer -- is pinned by neither: the refresh derived its pin from the
    original bytes, so the envelope check reports the replacement against
    it. Reopened for the pin, the refresh would have published the
    replacement's hash and the verification would have passed on it."""
    check, root = tree
    name, envelope_rel, _claim = check.ANCHORED["9"]
    with open(root / name, "rb") as handle:
        original = handle.read()
    replacement = _item9_inventory_without(root / name, "smoke-inverter")
    replaced = (json.dumps(replacement, indent=2) + "\n").encode()
    assert replaced != original
    opened = _track_opens(monkeypatch, {root / name}, replaced)

    assert _regen_through_the_cli(check, monkeypatch, tmp_path_factory) == 1

    assert opened == [root / name, root / name]
    pin = "sha256:" + hashlib.sha256(original).hexdigest()
    assert _manifest(root)["evidence"]["9"]["content_hash"] == pin
    envelope = json.loads((root / envelope_rel).read_text())
    assert envelope["provenance"]["input"]["content_hash"] == pin
    assert f"{envelope_rel}: pinned {pin} but {name} now hashes to" in capsys.readouterr().err


# --- Digital items 3, 4 and 11 (issue #118) --------------------------------


def test_digital_native_citations_pass_on_the_real_tree(tree):
    check, _ = tree
    manifest = manifest_for(check)
    assert set(check.DIGITAL_CITATIONS) <= set(manifest["evidence"])
    assert "5.digital" not in manifest["evidence"]
    assert check.check_digital_native(manifest)


@pytest.mark.parametrize(
    "mutated",
    [
        "layout/usb_utmi_top.gds",  # DRC and ERC input
        "layout/usb_utmi_top.extracted.spice",  # LVS layout netlist
        "layout/usb_utmi_top.asbuilt.v",  # LVS reference
        "design/netlist/usb_utmi_top.v",  # place-and-route input
    ],
)
def test_digital_citation_goes_stale_when_a_cited_input_moves(tree, mutated, capsys):
    """Matching manifest and envelope hashes are not enough: the artifact behind
    them is re-hashed, and restoring it makes the gate pass again."""
    check, root = tree
    path = root / mutated
    original = path.read_bytes()
    path.write_bytes(original + b"\n")
    assert not check.check_digital_native(manifest_for(check))
    assert f"input {mutated} changed since the envelope was produced" in capsys.readouterr().err
    path.write_bytes(original)
    assert check.check_digital_native(manifest_for(check))


def test_digital_citation_fails_on_a_missing_input(tree, capsys):
    check, root = tree
    (root / "layout/usb_utmi_top.extracted.spice").unlink()
    assert not check.check_digital_native(manifest_for(check))
    assert "input layout/usb_utmi_top.extracted.spice does not exist" in capsys.readouterr().err


def test_digital_citation_must_be_the_latest_records_own_envelope(tree, capsys):
    check, root = tree
    rel = check._cited_files(manifest_for(check)["evidence"]["3.digital"])[0]
    with (root / rel).open("a") as handle:
        handle.write("\n")
    assert not check.check_digital_native(manifest_for(check))
    assert "is not the envelope" in capsys.readouterr().err


def test_digital_rows_are_isolated_from_analog_rows(tree, capsys):
    check, _ = tree
    manifest = manifest_for(check)
    analog = manifest["evidence"]["3.analog"][0]
    manifest["evidence"]["3.digital"] = dict(analog)
    assert not check.check_digital_native(manifest)
    assert "analog leaf" in capsys.readouterr().err
    manifest = manifest_for(check)
    manifest["evidence"]["3.analog"][0] = dict(manifest["evidence"]["3.digital"])
    assert not check.check_digital_native(manifest)
    assert "digital-partition artifact" in capsys.readouterr().err


def test_item5_digital_cannot_be_cited_while_timing_is_ineligible(tree, capsys):
    check, _ = tree
    manifest = manifest_for(check)
    manifest["evidence"]["5.digital"] = {"file": "flow/utmi-top/records/x", "content_hash": "sha256:0"}
    assert not check.check_digital_native(manifest)
    assert "item_5_eligible" in capsys.readouterr().err


# Items 4 and 11 cite one LVS report. Each row's path and pin are judged on
# their own, and the shared envelope -- and each netlist it was computed from
# -- is opened once however many rows cite it (_track_opens counts them).


def _lvs_citation(manifest, key):
    """The LVS citation under a digital row: item 4's dict, item 11's list member."""
    cited = manifest["evidence"][key]
    return cited if key == "4.digital" else next(c for c in cited if c["file"].endswith("/lvs-report.json"))


def _other_row(key):
    return "11.digital" if key == "4.digital" else "4.digital"


@pytest.mark.parametrize("key", ["4.digital", "11.digital"])
def test_an_incorrect_lvs_path_under_either_citing_row_fails(tree, capsys, key):
    """Each row must name the canonical LVS report itself; a wrong path under
    one row is that row's finding alone, and the other row's stays valid."""
    check, _ = tree
    manifest = manifest_for(check)
    rel = _lvs_citation(manifest, _other_row(key))["file"]
    _lvs_citation(manifest, key)["file"] = "flow/utmi-top/artifacts/29990101-000000-0000000/lvs-report.json"
    assert not check.check_digital_native(manifest)
    err = capsys.readouterr().err
    assert f"{key}: must cite {rel}" in err
    assert f"{_other_row(key)}: must cite" not in err


@pytest.mark.parametrize("key", ["4.digital", "11.digital"])
def test_an_incorrect_lvs_pin_under_either_citing_row_fails(tree, capsys, key):
    """Each row's content_hash is compared to what the shared envelope records;
    a wrong pin under one row is that row's finding alone."""
    check, _ = tree
    manifest = manifest_for(check)
    cite = _lvs_citation(manifest, key)
    pinned = json.loads((check.REPO_ROOT / cite["file"]).read_text())["provenance"]["input"]["content_hash"]
    stale = "sha256:" + "0" * 64
    cite["content_hash"] = stale
    assert not check.check_digital_native(manifest)
    err = capsys.readouterr().err
    assert f"{key}: manifest pins {stale} but {cite['file']} records {pinned}" in err
    assert f"{_other_row(key)}: manifest pins" not in err


def test_the_shared_lvs_envelope_and_its_inputs_are_each_opened_once(tree, monkeypatch):
    """A valid run reads the LVS envelope once -- the digest compared to the
    record and the JSON decoded come off one buffer -- and hashes each of its
    two netlists once, though both items 4 and 11 cite it."""
    check, root = tree
    lvs = manifest_for(check)["evidence"]["4.digital"]["file"]
    watched = {root / lvs, root / check.DIGITAL_EXTRACTED, root / check.DIGITAL_ASBUILT}
    opened = _track_opens(monkeypatch, watched)
    assert check.check_digital_native(manifest_for(check))
    assert sorted(opened) == sorted(watched)


@pytest.mark.parametrize(
    "mutated",
    [
        "layout/usb_utmi_top.extracted.spice",  # LVS layout netlist
        "layout/usb_utmi_top.asbuilt.v",  # LVS reference
    ],
)
def test_a_stale_lvs_input_is_reported_once_for_both_citing_rows(tree, mutated, capsys):
    """The one LVS report is verified once, so its stale input is one finding,
    not the same finding again under each citing row."""
    check, root = tree
    path = root / mutated
    path.write_bytes(path.read_bytes() + b"\n")
    assert not check.check_digital_native(manifest_for(check))
    err = capsys.readouterr().err
    assert err.count(f"input {mutated} changed since the envelope was produced") == 1


def test_item11_analog_rejects_modified_erc_supply_spec(tree, capsys):
    check, root = tree
    spec = root / "layout/analog/differential_driver/erc-supply-spec.json"
    spec.write_text(spec.read_text() + " ")
    assert not check.check_native_citations(manifest_for(check))
    assert "erc-supply-spec.json changed" in capsys.readouterr().err


def _driver_erc_envelope_path(check, root):
    return root / next(
        cite["file"]
        for cite in native_citations(manifest_for(check), "11.analog")
        if "/analog-layout-differential_driver/" in cite["file"]
        and cite["file"].endswith("/erc-supply-report.json")
    )


@pytest.mark.parametrize(
    "deck",
    [
        None,
        {"name": "gf180mcu", "content_hash": "sha256:" + "a" * 64},
        {"name": "sky130", "content_hash": "sha256:" + "0" * 64},
    ],
)
def test_item11_analog_rejects_erc_envelope_from_a_non_sky130_deck(tree, capsys, deck):
    check, root = tree
    path = _driver_erc_envelope_path(check, root)
    envelope = json.loads(path.read_text())
    envelope["provenance"]["deck"] = deck
    path.write_text(json.dumps(envelope))
    assert not check.check_native_citations(manifest_for(check))
    assert "not the pinned SKY130 deck" in capsys.readouterr().err


@needs_pinned_klt
def test_item11_analog_driver_control_gf180mcu_deck_earns_no_credit(tree, capsys):
    """A real klt run with the wrong PDK family decides isolation and is clean,
    so only the deck identity gate keeps it from earning item 11."""
    check, root = tree
    proc = subprocess.run(
        [
            "klt", "erc",
            "layout/analog/differential_driver/differential_driver.gds",
            "layout/analog/differential_driver/erc-supply-spec.json",
            "--top", "differential_driver",
            "--deck", "gf180mcu", "--pdk", "sky130", "--format", "json",
        ],
        check=False, cwd=root, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    scratch = json.loads(proc.stdout)
    assert scratch["erc_finding_count"] == 0
    assert "erc.supply_short.substrate" in scratch["erc_coverage"]["checked"]
    _driver_erc_envelope_path(check, root).write_text(proc.stdout)
    assert not check.check_native_citations(manifest_for(check))
    assert "not the pinned SKY130 deck" in capsys.readouterr().err


@needs_pinned_klt
def test_grader_grades_the_digital_rows_met_and_leaves_item5_and_unresolved_analog_alone(tree):
    _check, root = tree
    report = grade(root)
    rows = {(i["id"], i["partition"]): i for i in report["items"] if i["tier"] == "T1"}
    for item in (3, 4, 11):
        assert rows[(item, "digital")]["status"] == "met", rows[(item, "digital")]
    assert rows[(7, "digital")]["status"] == "met", rows[(7, "digital")]
    assert rows[(11, "analog")]["status"] == "met", rows[(11, "analog")]
    assert rows[(11, "analog")]["members_covered"] == 5
    assert rows[(11, "analog")]["members_total"] == 5
    for citation in rows[(11, "analog")]["citations"]:
        pd = citation["power_delivery"]
        assert pd["substrate_continuity"] == {"checked": True, "by_assertion": False}
        assert pd["power_connectivity_status"] == "unchecked"
    assert rows[(5, "digital")]["status"] == "unmet"
    assert rows[(5, "analog")]["status"] == "unmet"
    assert rows[(6, "analog")]["status"] == "unmet"
    assert rows[(7, "analog")]["status"] == "unmet"
    assert report["tier"] is None


@needs_pinned_klt
@pytest.mark.parametrize(
    "extra_args",
    [
        [],
        ["--deck", "asap7"],
    ],
)
def test_item11_analog_driver_control_missing_or_non_isolating_deck_earns_no_credit(tree, extra_args):
    check, root = tree
    proc = subprocess.run(
        [
            "klt",
            "erc",
            "layout/analog/differential_driver/differential_driver.gds",
            "layout/analog/differential_driver/erc-supply-spec.json",
            "--top",
            "differential_driver",
            *extra_args,
            "--pdk",
            "sky130",
            "--format",
            "json",
        ],
        check=False,
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    scratch = json.loads(proc.stdout)
    assert {n["name"]: n["matched_islands"] for n in scratch["nets"]} == {"VDD": 1, "VSS": 1}
    assert scratch["erc_finding_count"] == 0
    assert "erc.supply_short.substrate" not in scratch["erc_coverage"]["checked"]
    assert any(
        entry.get("id") == "erc.supply_short"
        and entry.get("reason") == "substrate_isolation_undecidable"
        for entry in scratch["erc_coverage"]["inapplicable"]
    )
    driver_erc = next(
        cite["file"]
        for cite in native_citations(manifest_for(check), "11.analog")
        if "/analog-layout-differential_driver/" in cite["file"]
        and cite["file"].endswith("/erc-supply-report.json")
    )
    (root / driver_erc).write_text(proc.stdout)
    report = grade(root)
    row = next(
        i for i in report["items"] if i["tier"] == "T1" and i["id"] == 11 and i["partition"] == "analog"
    )
    assert row["status"] == "unmet"
    assert row["reason"] == "substrate_isolation_undecidable"
    assert driver_erc in row["detail"]["failed_citations"]


# --- item 7 digital: the SDF-annotated post-layout regression (issue #209) ---
#
# The cited envelope is the `klt functional-verification` report of the
# postlayout-verification record's cited run. The grader compares the manifest
# pin to the report's recorded provenance.input.content_hash (the design-sources
# digest) and reads status, the counts and environment.sdf.annotated; it opens
# none of the files behind the report. check_item7_digital re-hashes the chain
# offline: the simulated netlist, the annotated SDF, the SPEF the SDF was
# written from, and the DEF and GDS the sessions consumed -- each bound to the
# layout the latest physical record wrote.


def _item7_envelope_rel(check) -> str:
    return manifest_for(check)["evidence"][check.ITEM7_DIGITAL_KEY]["file"]


def _write_item7_envelope(root: Path, rel: str, envelope: dict, check) -> None:
    """Edit the cited envelope and re-list it in the record, isolating the condition under test."""
    (root / rel).write_text(json.dumps(envelope))
    record = root / check.ITEM7_RECORDS / f"{Path(rel).parent.name}.md"
    meta = check._record_meta(record)
    for artifact in meta["provenance"]["artifacts"]:
        if artifact["path"] == rel:
            artifact["content_hash"] = check.sha256_file(root / rel)
    _write_record(record, meta)
    manifest = manifest_for(check)
    manifest["evidence"][check.ITEM7_DIGITAL_KEY]["content_hash"] = (envelope.get("provenance") or {}).get(
        "input", {}
    ).get("content_hash")
    (root / "signoff" / "block-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def _write_record(record: Path, meta: dict) -> None:
    """Rewrite a record's `<!-- record-meta -->` block from an edited `meta`."""
    text = record.read_text()
    start = text.index("<!-- record-meta") + len("<!-- record-meta")
    end = text.index("-->", start)
    record.write_text(text[:start] + "\n" + json.dumps(meta, indent=2) + "\n" + text[end:])


def test_item7_digital_passes_on_the_real_tree(tree):
    """The digital partition of item 7 cites the cited run of the latest
    postlayout-verification record: a passing, SDF-annotated regression whose
    every input re-hashes against the committed layout artifacts."""
    check, root = tree
    manifest = manifest_for(check)
    rel = _item7_envelope_rel(check)
    assert manifest["evidence"][check.ITEM7_DIGITAL_KEY]["file"].startswith(f"{check.DIGITAL_DIR}/")
    assert rel.endswith("/" + check.ITEM7_ENVELOPE)
    envelope = json.loads((root / rel).read_text())
    assert envelope["status"] == "pass" and envelope["failed_count"] == 0
    assert envelope["environment"]["sdf"]["annotated"] is True
    assert manifest["evidence"][check.ITEM7_DIGITAL_KEY]["content_hash"] == (
        envelope["provenance"]["input"]["content_hash"]
    )
    assert manifest["evidence"][check.ITEM7_DIGITAL_KEY]["content_hash"] != check.sha256_file(root / rel)
    assert check.check_item7_digital(manifest)
    assert "7.digital" not in check.ANCHORED
    assert check.check_evidence_envelopes(manifest)
    assert check.check_digital_native(manifest)


def test_item7_digital_is_bound_to_the_physical_record_that_wrote_the_layout(tree):
    check, root = tree
    records = check._latest_digital_records(root)
    latest, meta = records[check.ITEM7_RECORD_KIND]
    physical, wrote = records[check.ITEM2_RECORD_KIND]
    assert meta["design"]["netlist"]["physical_record"] == physical
    inputs = {e["path"]: e["content_hash"] for e in meta["provenance"]["inputs"]}
    artifacts = {e["path"]: e["content_hash"] for e in wrote["provenance"]["artifacts"]}
    for rel in (check.DIGITAL_STREAM, "layout/usb_utmi_top.def", check.DIGITAL_ASBUILT):
        assert inputs[rel] == artifacts[rel] == check.sha256_file(root / rel)


@pytest.mark.parametrize(
    "mutated, expected",
    [
        ("layout/usb_utmi_top.sdf", "layout/usb_utmi_top.sdf changed since the cited run annotated it"),
        ("layout/usb_utmi_top.spef", "layout/usb_utmi_top.spef is not the SPEF the SDF-producing session read"),
        ("layout/usb_utmi_top.asbuilt.v", "simulated a netlist that is not the committed"),
        ("layout/usb_utmi_top.def", "SDF-producing session did not read the committed routed DEF"),
        ("layout/usb_utmi_top.gds", "parasitics were not extracted from the committed routed GDS"),
    ],
)
def test_item7_digital_goes_stale_when_a_file_behind_the_report_moves(tree, mutated, expected, capsys):
    check, root = tree
    path = root / mutated
    original = path.read_bytes()
    path.write_bytes(original + b"\n")
    assert not check.check_item7_digital(manifest_for(check))
    assert expected in capsys.readouterr().err
    path.write_bytes(original)
    assert check.check_item7_digital(manifest_for(check))


@pytest.mark.parametrize(
    "edit, expected",
    [
        ("unannotated", "not a passing SDF-annotated regression"),
        ("failing", "not a passing SDF-annotated regression"),
        ("file_hash_pin", "the grader compares the recorded design-sources digest"),
        ("other_pin", "the grader compares the recorded design-sources digest"),
        ("not_the_annotated_sdf", "must agree on the annotated SDF"),
    ],
)
def test_an_item7_report_that_disagrees_with_its_own_record_fails(tree, capsys, edit, expected):
    check, root = tree
    rel = _item7_envelope_rel(check)
    envelope = json.loads((root / rel).read_text())
    if edit == "unannotated":
        envelope["environment"]["sdf"]["annotated"] = False
    elif edit == "failing":
        envelope["status"] = "fail"
        envelope["failed_count"] = 1
    elif edit == "not_the_annotated_sdf":
        envelope["provenance"]["sdf_sha256"] = "0" * 64
    if edit in ("unannotated", "failing", "not_the_annotated_sdf"):
        _write_item7_envelope(root, rel, envelope, check)
    else:
        manifest = manifest_for(check)
        manifest["evidence"][check.ITEM7_DIGITAL_KEY]["content_hash"] = (
            check.sha256_file(root / rel) if edit == "file_hash_pin" else "sha256:" + "0" * 64
        )
        (root / "signoff" / "block-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    capsys.readouterr()
    assert not check.check_item7_digital(manifest_for(check))
    assert expected in capsys.readouterr().err


@pytest.mark.parametrize("damage", [
    "filtered", "duplicate", "wrong-name", "wrong-module", "skipped-row", "counts", "no-rows",
])
def test_item7_checks_the_archived_rows_of_the_unfiltered_request(tree, capsys, damage):
    check, root = tree
    rel = _item7_envelope_rel(check)
    report = json.loads((root / rel).read_text())
    rows = report["tests"]
    if damage == "filtered":
        name = "test_txready_is_exactly_one_utmi_cycle_per_byte"
        selected = next(row for row in rows if row["name"] == name)
        report.update(tests=[selected], passed_count=1, test_count=1)
    elif damage == "duplicate":
        rows[0] = rows[1]
    elif damage == "wrong-name":
        rows[0]["name"] = "test_unrelated"
    elif damage == "wrong-module":
        report["testbench"] = "test_usb_utmi_top_cdc_depth"
    elif damage == "skipped-row":
        rows[0]["status"] = "skipped"
    elif damage == "counts":
        report.update(passed_count=1, test_count=1)
    else:
        del report["tests"]

    # Rehash the edited report. The original whole-module request still matches
    # provenance.request_sha256, and all the other citation pins remain valid.
    _write_item7_envelope(root, rel, report, check)
    assert not check.check_item7_digital(manifest_for(check))
    assert "complete" in capsys.readouterr().err


@pytest.mark.parametrize("testbench", [
    {"module": "test_usb_utmi_top", "testcase": ["test_one"]},
    {"module": "test_usb_utmi_top"},
    {"module": "test_usb_utmi_top_cdc_depth", "testcase": None},
])
def test_item7_requires_the_entire_port_module(tree, capsys, testbench):
    check, root = tree
    rel = _item7_envelope_rel(check)
    request_rel = str(Path(rel).with_name(check.ITEM7_FV_REQUEST))
    request = json.loads((root / request_rel).read_text())
    request["testbench"] = testbench
    (root / request_rel).write_text(json.dumps(request))
    record = root / check.ITEM7_RECORDS / f"{Path(rel).parent.name}.md"
    meta = check._record_meta(record)
    row = next(a for a in meta["provenance"]["artifacts"] if a["path"] == request_rel)
    row["content_hash"] = check.sha256_file(root / request_rel)
    _write_record(record, meta)
    assert not check.check_item7_digital(manifest_for(check))
    err = capsys.readouterr().err
    assert "must run the whole test_usb_utmi_top module with testcase null" in err
    assert "does not match the regression's provenance.request_sha256" in err


def test_an_edited_item7_envelope_the_record_does_not_list_fails(tree, capsys):
    check, root = tree
    rel = _item7_envelope_rel(check)
    with (root / rel).open("a") as handle:
        handle.write("\n")
    assert not check.check_item7_digital(manifest_for(check))
    assert "is not the envelope the record lists" in capsys.readouterr().err


@pytest.mark.parametrize("row", [None, "a string", ["a", "list"], 0])
def test_an_item7_record_with_a_non_object_row_before_its_report_fails_on_a_diagnostic(tree, capsys, row):
    """The path and the expected digest of a report come off one traversal of
    the record's artifact list, so a row that is not an object ahead of the
    report fails the record with a diagnostic instead of a second lookup
    raising out of the gate."""
    check, root = tree
    rel = _item7_envelope_rel(check)
    record = root / check.ITEM7_RECORDS / f"{Path(rel).parent.name}.md"
    meta = check._record_meta(record)
    meta["provenance"]["artifacts"].insert(0, row)
    _write_record(record, meta)
    assert not check.check_item7_digital(manifest_for(check))
    err = capsys.readouterr().err
    assert f"{check.ITEM7_DIGITAL_KEY}: provenance.artifacts[0] is not an object ({row!r})" in err


@pytest.mark.parametrize("digest", ["sha256:" + "0" * 64, None])
def test_an_item7_report_row_listed_first_binds_the_digest_a_later_row_would_pass(tree, capsys, digest):
    """The first row naming the report is the one the file is held to: a
    duplicate ahead of the genuine row with a wrong or missing digest is
    rejected, and the diagnostic names that first row's digest."""
    check, root = tree
    rel = _item7_envelope_rel(check)
    record = root / check.ITEM7_RECORDS / f"{Path(rel).parent.name}.md"
    meta = check._record_meta(record)
    duplicate = {"path": rel} if digest is None else {"path": rel, "content_hash": digest}
    meta["provenance"]["artifacts"].insert(0, duplicate)
    _write_record(record, meta)
    capsys.readouterr()
    assert not check.check_item7_digital(manifest_for(check))
    assert f"is not the envelope the record lists ({digest})" in capsys.readouterr().err


# _item7_envelope opens each committed report once and takes both the digest it
# verifies and the JSON it returns off that one buffer. Every open in check.py
# -- read_text, read_bytes, sha256_file -- goes through Path.open, so that is
# where these tests count and swap.


def test_an_item7_envelope_is_judged_on_the_bytes_it_hashed(tree, monkeypatch, capsys):
    """A report replaced after the gate's first open must not reach the check:
    the status and counts are read off the same bytes that matched the record's
    digest, never off whatever a second open returns."""
    check, root = tree
    rel = _item7_envelope_rel(check)
    committed = json.loads((root / rel).read_text())
    replaced = dict(committed, status="fail", failed_count=1, passed_count=999)
    real_open = Path.open
    opened = []

    def open_(self, mode="r", *args, **kwargs):
        if self == root / rel:
            opened.append(self)
            if len(opened) > 1 and mode in ("r", "rb"):
                payload = json.dumps(replaced).encode()
                return io.BytesIO(payload) if "b" in mode else io.TextIOWrapper(io.BytesIO(payload))
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_)
    assert check.check_item7_digital(manifest_for(check))
    out = capsys.readouterr().out
    assert f"{committed['passed_count']}/{committed['test_count']} passed" in out
    assert "999" not in out


@pytest.mark.parametrize(
    "edit, basis",
    [
        ("file_hash_pin", "the report file's own sha256"),
        ("other_pin", "something else"),
    ],
)
def test_an_item7_bad_pin_is_diagnosed_without_reopening_the_report(tree, monkeypatch, capsys, edit, basis):
    """The bad-pin diagnostic takes the report's own sha256 from the digest the
    one read verified, so the cited report is never reopened for it: one that
    becomes unreadable after validation still gets the gate's explanation
    instead of an exception out of the gate."""
    check, root = tree
    rel = _item7_envelope_rel(check)
    manifest = manifest_for(check)
    manifest["evidence"][check.ITEM7_DIGITAL_KEY]["content_hash"] = (
        check.sha256_file(root / rel) if edit == "file_hash_pin" else "sha256:" + "0" * 64
    )
    (root / "signoff" / "block-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    real_open = Path.open
    opened = []

    def open_(self, mode="r", *args, **kwargs):
        if self == root / rel:
            opened.append(self)
            if len(opened) > 1 and mode in ("r", "rb"):
                raise FileNotFoundError(f"{rel}: vanished after the gate verified it")
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_)
    assert not check.check_item7_digital(manifest_for(check))
    err = capsys.readouterr().err
    assert "the grader compares the recorded design-sources digest" in err
    assert f"({basis})" in err
    assert opened == [root / rel]


def test_item7_rejects_a_first_report_row_at_another_path(tree, monkeypatch, capsys):
    """Even a byte-identical report from another run cannot stand in for the citation."""
    check, root = tree
    manifest = manifest_for(check)
    rel = manifest["evidence"][check.ITEM7_DIGITAL_KEY]["file"]
    record = root / check.ITEM7_RECORDS / f"{Path(rel).parent.name}.md"
    meta = check._record_meta(record)
    other = f"{check.DIGITAL_DIR}/other-run/{check.ITEM7_ENVELOPE}"
    shutil.copyfile(root / rel, _mk(root / other))
    meta["provenance"]["artifacts"].insert(
        0, {"path": other, "content_hash": check.sha256_file(root / other)}
    )
    _write_record(record, meta)

    opened = _track_opens(monkeypatch, {root / rel, root / other})
    assert not check.check_item7_digital(manifest)
    err = capsys.readouterr().err
    assert f"the record lists {other} but the manifest cites {rel}" in err
    assert opened == []


@pytest.mark.parametrize(
    "damage, expected",
    [
        ("missing", "is missing"),
        pytest.param(
            "mode_0", "unreadable", marks=pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-0 file")
        ),
        ("malformed", "unreadable"),
        ("utf8_bom", "unreadable"),
    ],
)
def test_an_item7_envelope_that_cannot_be_read_fails_on_its_diagnostic(tree, damage, expected):
    """The one read supplies the digest and the JSON alike, so an envelope that
    is missing, unreadable or malformed fails on its existing diagnostic
    instead of raising out of the gate."""
    check, root = tree
    rel = _item7_envelope_rel(check)
    _latest, meta = check._latest_digital_records(root)[check.ITEM7_RECORD_KIND]
    path = root / rel
    if damage == "missing":
        path.unlink()
    elif damage == "mode_0":
        path.chmod(0)
    else:
        path.write_bytes(b"\xef\xbb\xbf{}" if damage == "utf8_bom" else b"{")
        for artifact in meta["provenance"]["artifacts"]:
            if artifact["path"] == rel:
                artifact["content_hash"] = check.sha256_file(path)
    bad = []
    assert check._item7_envelope(root, meta, check.ITEM7_ENVELOPE, bad) is None
    assert len(bad) == 1 and expected in bad[0]


@pytest.mark.parametrize("edit", ["newer_record", "no_record", "other_file", "older_sibling_edited"])
def test_item7_digital_must_cite_the_latest_records_own_cited_run(tree, capsys, monkeypatch, edit):
    check, root = tree
    manifest = manifest_for(check)
    rel = _item7_envelope_rel(check)
    records = sorted(
        p for p in (root / check.ITEM7_RECORDS).glob(f"*-{check.ITEM7_NOMINAL_CORNER}.md")
        if check._record_meta(p).get("record_kind") == check.ITEM7_RECORD_KIND
    )
    if edit == "newer_record":
        record = records[-1]
        later = record.with_name(f"29990101-000000-0000000-{check.ITEM7_NOMINAL_CORNER}.md")
        later.write_text(record.read_text().replace(record.stem, later.stem))
        assert not check.check_item7_digital(manifest)
        assert "must cite flow/utmi-top/artifacts/29990101-000000-0000000" in capsys.readouterr().err
    elif edit == "no_record":
        for record in records:
            record.unlink()
        remaining = set((root / check.ITEM7_RECORDS).glob(f"*-{check.ITEM7_NOMINAL_CORNER}.md"))
        opened = _track_opens(monkeypatch, remaining)
        assert not check.check_item7_digital(manifest)
        assert f"no {check.ITEM7_RECORD_KIND} record" in capsys.readouterr().err
        assert sorted(opened) == sorted(remaining)
    elif edit == "other_file":
        manifest["evidence"][check.ITEM7_DIGITAL_KEY]["file"] = rel.replace(
            check.ITEM7_ENVELOPE, check.ITEM7_FV_REQUEST
        )
        assert not check.check_item7_digital(manifest)
        assert f"must cite {rel}" in capsys.readouterr().err
    else:
        sibling = (root / rel).with_name(check.ITEM7_STA_ENVELOPE)
        with sibling.open("a") as handle:
            handle.write("\n")
        assert not check.check_item7_digital(manifest)
        assert "is not the envelope the record lists" in capsys.readouterr().err


def test_item7_digital_uncited_is_an_honest_statement_not_rot(tree):
    check, _ = tree
    manifest = manifest_for(check)
    del manifest["evidence"][check.ITEM7_DIGITAL_KEY]
    assert check.check_item7_digital(manifest)


def test_item7_digital_rehash_is_in_the_pins_only_loop(tree):
    check, root = tree
    assert check.run_rehash_checks(manifest_for(check))
    with (root / check.ITEM7_SDF).open("a") as handle:
        handle.write("\n")
    assert not check.run_rehash_checks(manifest_for(check))


# The nominal UTMI records are selected in one scan per gate invocation and
# the selection is shared by item 2, the native digital citations and item 7
# (issue #624). Every read of a record's metadata goes through Path.open, so
# that is where these tests count.


def _nominal_records(check, root: Path) -> set[Path]:
    """Every record a gate run's scan may read: the layout-of-record corner's
    (physical) and the nominal corner's (synthesis-only, post-layout)."""
    return set((root / check.ITEM2_RECORDS).glob(f"*-{check.ITEM2_LAYOUT_OF_RECORD_CORNER}.md")) | set(
        (root / check.ITEM2_RECORDS).glob(f"*-{check.ITEM7_NOMINAL_CORNER}.md")
    )


def _mint_record(check, root: Path, stem: str, meta: dict, corner: str | None = None) -> str:
    """Write a record with `stem` as its filename stem, under the corner its kind is read from."""
    name = f"{stem}-{corner or check.ITEM2_LAYOUT_OF_RECORD_CORNER}"
    (root / check.ITEM2_RECORDS / f"{name}.md").write_text(
        "<!-- record-meta\n" + json.dumps(meta, indent=2) + "\n-->\n"
    )
    return name


def test_one_gate_run_stops_reading_records_after_finding_all_three_kinds(tree, monkeypatch):
    """Item 2, the native digital citations and item 7 share a single scan."""
    check, root = tree
    directory = root / check.ITEM2_RECORDS
    selected = check._latest_digital_records(root)
    assert set(selected) == {check.ITEM2_RECORD_KIND, "synthesis-only", check.ITEM7_RECORD_KIND}
    physical = selected[check.ITEM2_RECORD_KIND][1]
    older = _mint_record(check, root, "19000101-000000-0000000", physical)
    third_corner = _mint_record(
        check, root, "29990101-000000-0000000", physical, corner="ff_n40C_1v95"
    )
    opened = _track_opens(monkeypatch, set(directory.glob("*.md")))
    assert check.run_rehash_checks(manifest_for(check))
    assert (directory / f"{older}.md") not in opened
    assert (directory / f"{third_corner}.md") not in opened
    assert len(opened) == len(set(opened))
    assert {stem for stem, _ in selected.values()} <= {path.stem for path in opened}
    assert check._latest_digital_records(root) == selected


def test_a_second_gate_run_sees_a_nominal_record_minted_since_the_first(tree, capsys):
    """Nothing of the scan is kept between invocations: a physical and a
    post-layout record minted after one passing run are what the next run
    selects, and each digital check binds to the new producing run."""
    check, root = tree
    manifest = manifest_for(check)
    assert check.run_rehash_checks(manifest)
    before = check._latest_digital_records(root)
    # A re-run of the physical flow minted a record whose stream is not the
    # attested one; a re-run of the post-layout flow minted one nothing cites.
    physical = before[check.ITEM2_RECORD_KIND][1]
    for artifact in physical["provenance"]["artifacts"]:
        if artifact["path"] == check.ITEM2_DIGITAL_STREAM:
            artifact["content_hash"] = "sha256:" + "0" * 64
    minted = {
        check.ITEM2_RECORD_KIND: _mint_record(check, root, "29990101-000000-0000000", physical),
        check.ITEM7_RECORD_KIND: _mint_record(
            check, root, "29990102-000000-0000000", before[check.ITEM7_RECORD_KIND][1],
            corner=check.ITEM7_NOMINAL_CORNER,
        ),
    }
    after = check._latest_digital_records(root)
    assert {kind: stem for kind, (stem, _meta) in after.items()} == {
        kind: stem for kind, (stem, _meta) in before.items()
    } | minted
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest)
    err = capsys.readouterr().err
    assert f"is not the stream {minted[check.ITEM2_RECORD_KIND]} wrote" in err
    assert f"must cite {check.DIGITAL_DIR}/{minted[check.ITEM2_RECORD_KIND]}/" in err
    assert f"must cite {check.DIGITAL_DIR}/{minted[check.ITEM7_RECORD_KIND]}/{check.ITEM7_ENVELOPE}" in err


def test_the_digital_checks_judge_the_scan_they_are_handed(tree, monkeypatch, capsys):
    """The three checks consume the shared scan rather than re-reading the
    records: handed an empty one, each opens no record and reports its own
    missing-record diagnostic."""
    check, root = tree
    opened = _track_opens(monkeypatch, _nominal_records(check, root))
    manifest = manifest_for(check)
    assert not check.check_item2_digital(manifest, records={})
    assert not check.check_digital_native(manifest, records={})
    assert not check.check_item7_digital(manifest, records={})
    assert opened == []
    err = capsys.readouterr().err
    missing = f"no {check.ITEM2_RECORD_KIND} record of {check.ITEM2_LAYOUT_OF_RECORD_CORNER} under {check.ITEM2_RECORDS}"
    assert f"{missing} names a producing run" in err
    assert f"digital citations: {missing}" in err
    assert (
        f"{check.ITEM7_DIGITAL_KEY}: no {check.ITEM7_RECORD_KIND} record of "
        f"{check.ITEM7_NOMINAL_CORNER} under {check.ITEM7_RECORDS}" in err
    )


def test_a_standalone_digital_check_scans_the_root_it_is_given(tree, monkeypatch):
    """Called outside run_rehash_checks, each check scans the root it is
    given and binds to that root's latest standing records."""
    check, root = tree
    monkeypatch.setattr(check, "REPO_ROOT", root / "no-such-tree")
    manifest = manifest_for(check)
    assert check.check_item2_digital(manifest, root)
    assert check.check_digital_native(manifest, root)
    assert check.check_item7_digital(manifest, root)


@pytest.mark.parametrize("kind", ["physical", "postlayout-verification"])
@pytest.mark.parametrize(
    "damage",
    [
        pytest.param(
            "mode_0", marks=pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-0 file")
        ),
        "malformed",
    ],
)
def test_the_scan_skips_a_latest_record_it_cannot_read_or_parse(tree, kind, damage):
    """The one scan keeps the per-kind selector's skip: a record whose metadata
    is unreadable or not JSON is passed over, so its kind falls back to the
    next record and the other kind's selection is untouched."""
    check, root = tree
    before = check._latest_digital_records(root)
    latest, meta = before[kind]
    older = _mint_record(check, root, "19000101-000000-0000000", meta, corner=meta["corner"])
    path = root / check.ITEM2_RECORDS / f"{latest}.md"
    if damage == "mode_0":
        path.chmod(0)
    else:
        path.write_text("<!-- record-meta\n{\n-->\n")
    after = check._latest_digital_records(root)
    other = check.ITEM7_RECORD_KIND if kind == check.ITEM2_RECORD_KIND else check.ITEM2_RECORD_KIND
    assert after[other] == before[other]
    assert after[kind][0] == older


def test_the_scan_reads_the_physical_record_from_the_layout_of_record_corner(tree):
    """Decision record 0017: two corners, two jobs. The physical record is the
    ss_n40C_1v60 build's (the committed stream); the synthesis-only and
    post-layout records stay at tt_025C_1v80, the synthesis and SDF delay corner."""
    check, root = tree
    records = check._latest_digital_records(root)
    assert check.ITEM2_LAYOUT_OF_RECORD_CORNER == "ss_n40C_1v60"
    assert check.ITEM7_NOMINAL_CORNER == "tt_025C_1v80"
    for kind, corner in (
        (check.ITEM2_RECORD_KIND, "ss_n40C_1v60"),
        (check.ITEM7_RECORD_KIND, "tt_025C_1v80"),
        ("synthesis-only", "tt_025C_1v80"),
    ):
        latest, meta = records[kind]
        assert meta["corner"] == corner and latest.endswith(f"-{corner}"), kind
    physical = records[check.ITEM2_RECORD_KIND][1]
    assert physical["corner"] == check.ITEM2_LAYOUT_OF_RECORD_CORNER
    assert check.ITEM2_DIGITAL_STREAM in {a["path"] for a in physical["provenance"]["artifacts"]}
    # A later physical record of the nominal corner is not a producing run:
    # that corner's build is not the layout of record.
    nominal_physical = {**physical, "corner": check.ITEM7_NOMINAL_CORNER}
    _mint_record(
        check, root, "29990101-000000-0000000", nominal_physical, corner=check.ITEM7_NOMINAL_CORNER
    )
    # The required corner must agree in both the filename and the metadata.
    _mint_record(check, root, "29990102-000000-0000000", physical, corner=check.ITEM7_NOMINAL_CORNER)
    _mint_record(check, root, "29990103-000000-0000000", nominal_physical)
    assert check._latest_digital_records(root)[check.ITEM2_RECORD_KIND][0] == (
        records[check.ITEM2_RECORD_KIND][0]
    )
    # The post-layout record names the layout-of-record record as its producing run.
    postlayout = records[check.ITEM7_RECORD_KIND][1]
    assert postlayout["design"]["netlist"]["physical_record"] == records[check.ITEM2_RECORD_KIND][0]
    assert postlayout["design"]["layout_of_record"] == {
        "corner": "ss_n40C_1v60",
        "decision_record": "spec/decision-records/0017-utmi-top-layout-of-record.md",
        "delay_corner": "tt_025C_1v80",
    }


def test_the_scan_ignores_a_record_of_no_string_kind(tree):
    """A later record whose record_kind is not a string can match no
    consumer's kind: the scan neither raises on it nor selects it."""
    check, root = tree
    before = check._latest_digital_records(root)
    meta = dict(before[check.ITEM2_RECORD_KIND][1], record_kind=[check.ITEM2_RECORD_KIND])
    _mint_record(check, root, "29990101-000000-0000000", meta)
    assert check._latest_digital_records(root) == before


# The latest physical record's artifact rows are projected once per gate
# invocation -- keyed by exact path, a repeated path keeping its last-listed
# digest -- and item 2, the native digital citations and item 7 all consult
# that one lookup (issue #762). The projection is a traversal of rows the
# scan already parsed, so these tests count the traversal itself.


class _CountedRows(list):
    """A record's artifact rows, counting how many times they are traversed."""

    def __init__(self, rows):
        super().__init__(rows)
        self.traversals = 0

    def __iter__(self):
        self.traversals += 1
        return super().__iter__()


def _physical_record(check, root: Path) -> tuple[str, Path]:
    """The latest physical record of the layout-of-record corner: its stem and its file."""
    latest, _meta = check._latest_digital_records(root)[check.ITEM2_RECORD_KIND]
    return latest, root / check.ITEM2_RECORDS / f"{latest}.md"


def _edit_physical_record(check, root: Path, edit) -> str:
    """Rewrite the latest physical record with ``edit`` applied to its artifact
    rows; the record's stem."""
    latest, meta = check._latest_digital_records(root)[check.ITEM2_RECORD_KIND]
    edit(meta["provenance"]["artifacts"])
    _write_record(root / check.ITEM2_RECORDS / f"{latest}.md", meta)
    return latest


def test_one_gate_run_projects_the_physical_artifacts_once(tree, monkeypatch):
    """Item 2, the native digital citations and item 7 consult one projection
    of the latest physical record's artifact rows: a passing run_rehash_checks
    traverses that list once, not once per consumer."""
    check, root = tree
    records = check._latest_digital_records(root)
    meta = records[check.ITEM2_RECORD_KIND][1]
    rows = _CountedRows(meta["provenance"]["artifacts"])
    meta["provenance"]["artifacts"] = rows
    monkeypatch.setattr(check, "_latest_digital_records", lambda _root: records)
    assert check.run_rehash_checks(manifest_for(check))
    assert rows.traversals == 1


def test_a_second_gate_run_observes_a_physical_record_replaced_since_the_first(tree, capsys):
    """Nothing of the lookup is kept between invocations: a physical record
    rewritten after one passing run -- the same run, other digests for the
    stream and for a cited envelope -- is what the next run projects, and
    each check fails on its own comparison against it."""
    check, root = tree
    manifest = manifest_for(check)
    assert check.run_rehash_checks(manifest)
    latest, _path = _physical_record(check, root)
    stale = "sha256:" + "0" * 64
    drc = manifest["evidence"]["3.digital"]["file"]

    def restale(rows):
        for row in rows:
            if row["path"] in (check.ITEM2_DIGITAL_STREAM, drc):
                row["content_hash"] = stale

    _edit_physical_record(check, root, restale)
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest)
    err = capsys.readouterr().err
    assert f"is not the stream {latest} wrote (recorded {stale})" in err
    assert f"{drc} is not the envelope {latest} wrote (record lists {stale})" in err
    assert f"{check.ITEM2_DIGITAL_STREAM} is not the file {latest} wrote" in err


def test_the_physical_artifact_lookup_keeps_exact_paths_and_the_last_listed_digest(tree):
    """The lookup is keyed by each row's exact path -- a same-named file
    under another directory is its own key -- a path listed twice keeps its
    last row's digest, a row that records none reads as None, and a scan that
    selected no physical record projects nothing."""
    check, _root = tree
    drc = f"{check.DIGITAL_DIR}/20000101-000000-0000000-tt_025C_1v80/drc-report.json"
    stale = "sha256:" + "0" * 64
    genuine = "sha256:" + "1" * 64
    meta = {
        "provenance": {
            "artifacts": [
                {"path": drc, "content_hash": stale},
                {"path": "elsewhere/drc-report.json", "content_hash": genuine},
                {"path": check.ITEM2_DIGITAL_STREAM, "content_hash": stale},
                {"path": "layout/usb_utmi_top.def"},
                {"path": check.ITEM2_DIGITAL_STREAM, "content_hash": genuine},
            ]
        }
    }
    records = {check.ITEM2_RECORD_KIND: ("20000101-000000-0000000-tt_025C_1v80", meta)}
    assert check._physical_artifacts(records) == {
        drc: stale,
        "elsewhere/drc-report.json": genuine,
        check.ITEM2_DIGITAL_STREAM: genuine,
        "layout/usb_utmi_top.def": None,
    }
    assert check._physical_artifacts({}) is None


@pytest.mark.parametrize(
    "row, suffix",
    [
        pytest.param(None, " is not an object (None)", id="row-null"),
        pytest.param("a string", " is not an object ('a string')", id="row-string"),
        pytest.param(["a", "list"], " is not an object (['a', 'list'])", id="row-list"),
        pytest.param(0, " is not an object (0)", id="row-number"),
        pytest.param({"path": []}, ".path is not a string ([])", id="path-empty-list"),
        pytest.param({"path": {}}, ".path is not a string ({})", id="path-empty-object"),
        pytest.param({"path": ["a"]}, ".path is not a string (['a'])", id="path-list"),
        pytest.param({"path": {"k": 1}}, ".path is not a string ({'k': 1})", id="path-object"),
        pytest.param({"path": 7}, ".path is not a string (7)", id="path-number"),
    ],
)
@pytest.mark.parametrize("through_the_gate", [True, False], ids=["gate_run", "standalone"])
def test_a_malformed_physical_artifact_row_fails_every_digital_check_on_a_diagnostic(
    tree, capsys, row, suffix, through_the_gate
):
    """A row that is not an object, or whose `path` is not a string (an array
    or object is unhashable), cannot be looked up, so the record cannot be
    read for any file the run wrote: item 2, the native citations and item 7
    each fail on that one diagnostic in their own words, naming the record and
    the field, through the gate's shared lookup and through a standalone
    call's own projection alike. The gate completes -- item 2 and the native
    citations used to raise out of it -- and the checks that bind no producing
    run still pass."""
    check, root = tree
    manifest = manifest_for(check)
    latest, path = _physical_record(check, root)
    meta = check._record_meta(path)
    index = len(meta["provenance"]["artifacts"])
    meta["provenance"]["artifacts"].append(row)
    _write_record(path, meta)
    if through_the_gate:
        assert not check.run_rehash_checks(manifest)
    else:
        records = check._latest_digital_records(root)
        assert not check.check_item2_digital(manifest, records=records)
        assert not check.check_digital_native(manifest, records=records)
        assert not check.check_item7_digital(manifest, records=records)
    captured = capsys.readouterr()
    diagnostic = f"physical record {latest}: provenance.artifacts[{index}]{suffix}"
    assert f"{check.ITEM2_DIGITAL[1]}: {diagnostic}" in captured.err
    assert f"digital citations: {diagnostic}" in captured.err
    assert f"{check.ITEM7_DIGITAL_KEY}: {diagnostic}" in captured.err
    if through_the_gate:
        assert "ok   3.analog:" in captured.out


@pytest.mark.parametrize(
    "where, passes",
    [
        pytest.param("appended", False, id="stale-row-listed-last"),
        pytest.param("prepended", True, id="stale-row-listed-first"),
    ],
)
def test_a_repeated_physical_artifact_path_is_held_to_its_last_listed_digest(tree, capsys, where, passes):
    """A path the record lists twice is looked up by its last row: a stale
    duplicate of the stream's row after the genuine one is the digest item 2
    and item 7 compare and reject, and the same duplicate ahead of it is
    superseded, so the gate passes."""
    check, root = tree
    manifest = manifest_for(check)
    latest, _path = _physical_record(check, root)
    stale = "sha256:" + "0" * 64

    def duplicate(rows):
        again = dict(next(r for r in rows if r["path"] == check.ITEM2_DIGITAL_STREAM), content_hash=stale)
        if where == "appended":
            rows.append(again)
        else:
            rows.insert(0, again)

    _edit_physical_record(check, root, duplicate)
    assert check.run_rehash_checks(manifest) is passes
    err = capsys.readouterr().err
    if passes:
        assert "FAIL" not in err
    else:
        assert f"is not the stream {latest} wrote (recorded {stale})" in err
        assert f"{check.ITEM2_DIGITAL_STREAM} is not the file {latest} wrote" in err


def test_a_physical_artifact_row_is_looked_up_by_its_exact_path(tree, capsys):
    """A cited envelope is found by the exact path the record lists, never
    by its basename: with the record naming the DRC envelope under another
    run's directory, the lookup has no entry for the cited path and the
    native citations reject the envelope, though the row carries the digest
    the committed file hashes to."""
    check, root = tree
    manifest = manifest_for(check)
    drc = manifest["evidence"]["3.digital"]["file"]
    latest, path = _physical_record(check, root)
    listed = next(r for r in check._record_meta(path)["provenance"]["artifacts"] if r["path"] == drc)
    assert listed["content_hash"] == check.sha256_file(root / drc)
    moved = f"{check.DIGITAL_DIR}/29990101-000000-0000000-tt_025C_1v80/drc-report.json"

    def move(rows):
        next(r for r in rows if r["path"] == drc)["path"] = moved

    _edit_physical_record(check, root, move)
    capsys.readouterr()
    assert not check.check_digital_native(manifest)
    assert f"{drc} is not the envelope {latest} wrote (record lists None)" in capsys.readouterr().err


# The routed GDS, the as-built netlist and the synthesis netlist are each
# bound by more than one digital check: item 2 attests them as the stream and
# its inputs, the native DRC / LVS / ERC / P&R envelopes record them, and the
# item 7 chain re-hashes the as-built netlist and the GDS. Within one gate
# invocation those three checks share one observed digest per artifact
# (issue #639); each still compares it against its own recorded pin and
# reports its own finding. Every digest goes through Path.open (sha256_file),
# so that is where these tests count.

_DIGITAL_CHECK_OK = {
    "item 2": "ok   signoff/evidence/item-2-digital-layout.json:",
    "native digital citations": "ok   digital items 3, 4, 11:",
    "item 7": "ok   7.digital:",
}


def _shared_digital_artifacts(check, root: Path) -> set[Path]:
    """The three committed artifacts more than one digital check re-hashes."""
    return {root / rel for rel in (check.DIGITAL_STREAM, check.DIGITAL_ASBUILT, check.DIGITAL_NETLIST)}


def test_a_shared_digest_is_judged_against_each_callers_own_pin(tree, monkeypatch, capsys):
    """What the checks share is the observation, never a verdict: the GDS is
    opened once, and a check whose own envelope records another hash for it
    fails alone on that comparison while the other two pass on the same
    digest."""
    check, root = tree
    envelope_path = root / check.ITEM2_DIGITAL[1]
    envelope = json.loads(envelope_path.read_text())
    for member in envelope["provenance"]["input"]["paths"]:
        if member["path"]["path"] == check.ITEM2_DIGITAL_STREAM:
            member["content_hash"] = "sha256:" + "0" * 64
    envelope_path.write_text(json.dumps(envelope))
    opened = _track_opens(monkeypatch, {root / check.DIGITAL_STREAM})
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest_for(check))
    captured = capsys.readouterr()
    assert opened == [root / check.DIGITAL_STREAM]
    assert "bound input layout/usb_utmi_top.gds changed since the stream was attested" in captured.err
    assert "its input layout/usb_utmi_top.gds changed" not in captured.err
    assert "parasitics were not extracted" not in captured.err
    assert _DIGITAL_CHECK_OK["native digital citations"] in captured.out
    assert _DIGITAL_CHECK_OK["item 7"] in captured.out


def test_a_standalone_digital_check_observes_the_root_it_is_given(tree, monkeypatch, capsys):
    """Called outside run_rehash_checks, each check takes its own observation
    from the root it is given and keeps nothing for its next call: an artifact
    edited between two standalone calls is stale in the second, in every check
    that binds it."""
    check, root = tree
    monkeypatch.setattr(check, "REPO_ROOT", root / "no-such-tree")
    manifest = manifest_for(check)
    probes = (check.check_item2_digital, check.check_digital_native, check.check_item7_digital)
    for probe in probes:
        assert probe(manifest, root)
    with (root / check.DIGITAL_STREAM).open("a") as handle:
        handle.write("\n")
    capsys.readouterr()
    for probe in probes:
        assert not probe(manifest, root)
    err = capsys.readouterr().err
    assert "bound input layout/usb_utmi_top.gds changed since the stream was attested" in err
    assert "its input layout/usb_utmi_top.gds changed since the envelope was produced" in err
    assert "the parasitics were not extracted from the committed routed GDS" in err


# --- one read of the spec per gate run (issue #648) ---------------------------
#
# The item-6 digital statement, the item-6 analog statistical rows and the
# item-5 analog row set each record the spec markdown as their source and
# re-hash it against their own recorded pin. Within one gate invocation the
# three share one observed digest of each source they name, resolved against
# the caller's root; each still compares it against its own recorded pin and
# reports its own finding. Every digest goes through Path.open (sha256_file),
# so that is where these tests count.

_SPEC_SOURCE = "spec/usb2-phy.md"
_ROWS_FILES = ["ITEM6_SPEC", "ITEM6_ANALOG_SPEC", "ITEM5_ANALOG_SPEC"]


def _rows_probes(check) -> list[tuple[str, object]]:
    """The three row checks, each with the rows file it binds to its source."""
    return [
        (check.ITEM6_SPEC, check.check_item6_binding),
        (check.ITEM6_ANALOG_SPEC, check.check_item6_analog),
        (check.ITEM5_ANALOG_SPEC, check.check_item5_analog),
    ]


def _record_another_pin(check, root: Path, rows_file: str, **source) -> None:
    """Rewrite a rows file's recorded source (``file`` and/or ``content_hash``)."""
    path = root / getattr(check, rows_file)
    rows = json.loads(path.read_text())
    rows["source"].update(source)
    path.write_text(json.dumps(rows))


@pytest.mark.parametrize("alias", ["spec/../spec/usb2-phy.md", "spec/linked.md"])
def test_rows_using_spec_path_aliases_share_the_first_read(tree, monkeypatch, capsys, alias):
    check, root = tree
    source = root / _SPEC_SOURCE
    if alias == "spec/linked.md":
        (root / alias).symlink_to(source)
    _record_another_pin(check, root, "ITEM5_ANALOG_SPEC", file=alias)
    opened = _track_opens(monkeypatch, {source, root / alias}, replacement=b"edited spec\n")

    ok = check.run_rehash_checks(manifest_for(check))
    assert len(opened) == 1
    assert ok
    assert f"ok   {check.ITEM5_ANALOG_SPEC}: bound to {alias};" in capsys.readouterr().out


def test_a_second_gate_run_sees_the_spec_edited_since_the_first(tree, capsys):
    """Nothing of the digest is kept between invocations: a spec edited after
    one passing run is re-read by the next, and every rows file reports the
    mismatch against its own recorded pin."""
    check, root = tree
    manifest = manifest_for(check)
    assert check.run_rehash_checks(manifest)
    with (root / _SPEC_SOURCE).open("a") as handle:
        handle.write("\nA new row.\n")
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest)
    captured = capsys.readouterr()
    for rows_file in _ROWS_FILES:
        rel = getattr(check, rows_file)
        recorded = json.loads((root / rel).read_text())["source"]["content_hash"]
        assert f"FAIL {rel}: records {recorded} for {_SPEC_SOURCE} but it now hashes to" in captured.err
        assert f"ok   {rel}:" not in captured.out


@pytest.mark.parametrize("rows_file", _ROWS_FILES)
def test_a_shared_spec_digest_is_judged_against_each_rows_files_own_pin(tree, monkeypatch, capsys, rows_file):
    """What the three share is the observation, never a verdict: the spec is
    opened once, and a rows file whose own record names another hash for it
    fails alone on that comparison while the other two pass on the same
    digest."""
    check, root = tree
    rel = getattr(check, rows_file)
    _record_another_pin(check, root, rows_file, content_hash="sha256:" + "0" * 64)
    source = root / _SPEC_SOURCE
    opened = _track_opens(monkeypatch, {source})
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest_for(check))
    captured = capsys.readouterr()
    assert opened == [source]
    assert f"FAIL {rel}: records sha256:{'0' * 64} for {_SPEC_SOURCE} but it now hashes to" in captured.err
    for other in _ROWS_FILES:
        if other != rows_file:
            assert f"FAIL {getattr(check, other)}:" not in captured.err
            assert f"ok   {getattr(check, other)}: bound to {_SPEC_SOURCE};" in captured.out


def test_rows_files_naming_different_sources_are_judged_separately(tree, capsys):
    """Reuse is per source, not per run: a rows file recording another
    document is judged against that document alone, so editing the spec
    markdown moves only the rows files that record it."""
    check, root = tree
    other_source = "spec/other.md"
    shutil.copy(root / _SPEC_SOURCE, _mk(root / other_source))
    _record_another_pin(
        check, root, "ITEM5_ANALOG_SPEC", file=other_source, content_hash=check.sha256_file(root / other_source)
    )
    with (root / _SPEC_SOURCE).open("a") as handle:
        handle.write("\nA new row.\n")
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest_for(check))
    captured = capsys.readouterr()
    for rows_file in ("ITEM6_SPEC", "ITEM6_ANALOG_SPEC"):
        rel = getattr(check, rows_file)
        assert f"FAIL {rel}: records" in captured.err
        assert f"ok   {rel}:" not in captured.out
    assert f"FAIL {check.ITEM5_ANALOG_SPEC}:" not in captured.err
    assert f"ok   {check.ITEM5_ANALOG_SPEC}: bound to {other_source};" in captured.out


@pytest.mark.parametrize("rows_file", _ROWS_FILES)
def test_a_rows_file_whose_source_is_missing_fails_on_its_own(tree, capsys, rows_file):
    """A rows file naming a source that is not in the tree reports that and is
    judged against nothing -- never against another rows file's observation
    of the spec -- while the other two still pass."""
    check, root = tree
    rel = getattr(check, rows_file)
    _record_another_pin(check, root, rows_file, file="spec/nowhere.md")
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest_for(check))
    captured = capsys.readouterr()
    assert f"FAIL {rel}: source 'spec/nowhere.md' does not exist" in captured.err
    for other in _ROWS_FILES:
        if other != rows_file:
            assert f"FAIL {getattr(check, other)}:" not in captured.err
            assert f"ok   {getattr(check, other)}: bound to {_SPEC_SOURCE};" in captured.out


def test_a_standalone_rows_check_observes_the_root_it_is_given(tree, monkeypatch, capsys):
    """Called outside run_rehash_checks, each row check takes its own
    observation from the root it is given and keeps nothing for its next
    call: a spec edited between two standalone calls is stale in the second,
    for every rows file."""
    check, root = tree
    monkeypatch.setattr(check, "REPO_ROOT", root / "no-such-tree")
    manifest = manifest_for(check)
    probes = _rows_probes(check)
    for _rel, probe in probes:
        assert probe(manifest, root)
    with (root / _SPEC_SOURCE).open("a") as handle:
        handle.write("\n")
    capsys.readouterr()
    for _rel, probe in probes:
        assert not probe(manifest, root)
    err = capsys.readouterr().err
    for rel, _probe in probes:
        assert f"FAIL {rel}: records" in err


# --- one read of each attested netlist per gate run (issue #670) ----------------
#
# Item 1 attests the synthesis netlist (1.digital) and the five SPICE reference
# netlists (1.analog) as derived files. The item 2 stream attestation and the
# native digital citations bind the synthesis netlist too, and the native analog
# LVS reports bind each reference netlist. Within one gate invocation item 1
# and the native analog citations share the digital checks' memo of observed
# digests (issue #639), so each netlist is read once per invocation and every
# check still compares that observation against its own recorded pin. Every
# digest goes through Path.open (sha256_file), so that is where these tests
# count.

_SYNTHESIS_NETLIST = "design/netlist/usb_utmi_top.v"
_DRIVER_REFERENCE = "design/netlist/differential_driver.spice"

_NETLIST_CHECK_OK = {
    **_DIGITAL_CHECK_OK,
    "item 1 digital": "ok   signoff/evidence/item-1-digital-sources.json:",
    "item 1 analog": "ok   signoff/evidence/item-1-analog-sources.json:",
    "3.analog": "ok   3.analog:",
    "4.analog": "ok   4.analog:",
    "11.analog": "ok   11.analog:",
}


def _shared_netlists(check) -> set[str]:
    """The six netlists item 1 attests and a later check re-hashes: the
    synthesis netlist, bound by the item 2 attestation and the native digital
    citations too, and each leaf's SPICE reference netlist, bound by its LVS
    reports too."""
    return {_SYNTHESIS_NETLIST} | {f"design/netlist/{leaf}.spice" for leaf in check.NATIVE_LEAVES}


def test_one_gate_run_hashes_each_shared_evidence_file_once(tree, monkeypatch):
    """A passing run_rehash_checks opens each file that more than one check
    re-hashes exactly once across the whole gate:

    - the five leaf GDS streams: the item 2 analog inventory takes the
      observation, and the leaf's DRC, LVS and ERC reports compare their own
      recorded hashes to it (issue #663);
    - the routed GDS, the as-built netlist and the synthesis netlist: item 1,
      item 2, the native digital citations and item 7 take one observation per
      artifact, not one per envelope or attestation that binds it (issues
      #639, #670);
    - the spec markdown all three rows files record as their source: item 6
      digital, item 6 analog and item 5 analog take one observation, so no run
      can judge two versions of the spec (issue #648);
    - the synthesis netlist and the five SPICE reference netlists: item 1 takes
      the observation, and the digital checks and the native analog LVS reports
      compare it against their own recorded pins (issue #670)."""
    check, root = tree
    streams = {_leaf_gds(root, leaf) for leaf in check.NATIVE_LEAVES}
    assert len(streams) == 5
    source = root / _SPEC_SOURCE
    for rows_file in _ROWS_FILES:
        assert json.loads((root / getattr(check, rows_file)).read_text())["source"]["file"] == _SPEC_SOURCE
    netlists = {root / rel for rel in _shared_netlists(check)}
    assert len(netlists) == 6
    watched = streams | _shared_digital_artifacts(check, root) | {source} | netlists
    opened = _track_opens(monkeypatch, watched)
    assert check.run_rehash_checks(manifest_for(check))
    assert sorted(opened) == sorted(watched)


def test_a_stale_first_read_of_a_reference_netlist_fails_item1_and_native_lvs(tree, monkeypatch, capsys):
    """The reference netlist is read once, by item 1, and native LVS judges
    that same observation: a netlist replaced between the two reads -- here
    stale on disk for the first read and the committed bytes served on every
    read after it -- is stale under item 1 and under items 4 and 11 alike,
    while item 3's DRC citations, which bind no netlist, still pass."""
    check, root = tree
    path = root / _DRIVER_REFERENCE
    committed = path.read_bytes()
    path.write_bytes(committed + b"\n* stale first read\n")
    opened = _track_opens(monkeypatch, {path}, committed)
    assert not check.run_rehash_checks(manifest_for(check))
    captured = capsys.readouterr()
    assert opened == [path]
    assert f"attested file {_DRIVER_REFERENCE} changed since it was attested" in captured.err
    assert f"its reference netlist {_DRIVER_REFERENCE} changed since the envelope was produced" in captured.err
    for row in ("4.analog", "11.analog"):
        assert _NETLIST_CHECK_OK[row] not in captured.out
    assert _NETLIST_CHECK_OK["3.analog"] in captured.out


@pytest.mark.parametrize(
    "mutated, stale",
    [
        pytest.param(
            "layout/usb_utmi_top.gds",
            {
                "item 2": "bound input layout/usb_utmi_top.gds changed since the stream was attested",
                "native digital citations": "its input layout/usb_utmi_top.gds changed since the envelope was produced",
                "item 7": "the parasitics were not extracted from the committed routed GDS",
            },
            id="routed-gds",
        ),
        pytest.param(
            "layout/usb_utmi_top.asbuilt.v",
            {
                "native digital citations": "its input layout/usb_utmi_top.asbuilt.v changed since the envelope was produced",
                "item 7": "simulated a netlist that is not the committed layout/usb_utmi_top.asbuilt.v",
            },
            id="asbuilt-netlist",
        ),
        pytest.param(
            _SYNTHESIS_NETLIST,
            {
                "item 1 digital": f"attested file {_SYNTHESIS_NETLIST} changed since it was attested",
                "item 2": f"bound input {_SYNTHESIS_NETLIST} changed since the stream was attested",
                "native digital citations": f"its input {_SYNTHESIS_NETLIST} changed since the envelope was produced",
            },
            id="synthesis-netlist",
        ),
        pytest.param(
            _DRIVER_REFERENCE,
            {
                "item 1 analog": f"attested file {_DRIVER_REFERENCE} changed since it was attested",
                "4.analog": f"its reference netlist {_DRIVER_REFERENCE} changed since the envelope was produced",
                "11.analog": f"its reference netlist {_DRIVER_REFERENCE} changed since the envelope was produced",
            },
            id="reference-netlist",
        ),
    ],
)
def test_a_second_gate_run_sees_an_artifact_edited_since_the_first(tree, mutated, stale, capsys):
    """Nothing of the digests is kept between invocations: an artifact edited
    after one passing run is re-read by the next, every check that binds it
    reports it stale on its own comparison, and the checks it does not bind
    still pass."""
    check, root = tree
    manifest = manifest_for(check)
    assert check.run_rehash_checks(manifest)
    with (root / mutated).open("a") as handle:
        handle.write("\n")
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest)
    captured = capsys.readouterr()
    for name, ok_line in _NETLIST_CHECK_OK.items():
        if name in stale:
            assert stale[name] in captured.err
            assert ok_line not in captured.out
        else:
            assert ok_line in captured.out


@pytest.mark.parametrize(
    "edit, alone, failing",
    [
        pytest.param(
            "item1",
            f"attested file {_SYNTHESIS_NETLIST} changed since it was attested",
            {"item 1 digital"},
            id="item-1-records-another-synthesis-hash",
        ),
        pytest.param(
            "lvs",
            f"its reference netlist {_DRIVER_REFERENCE} changed since the envelope was produced",
            {"4.analog", "11.analog"},
            id="lvs-records-another-reference-hash",
        ),
    ],
)
def test_a_shared_netlist_digest_is_judged_against_each_callers_own_pin(tree, monkeypatch, capsys, edit, alone, failing):
    """What the checks share is the observation, never a verdict: the netlist
    is opened once, and the check whose own envelope records another hash for
    it fails alone on that comparison while the rest pass on the same digest.
    Item 1's set digest is still taken from what was observed: the item 1
    binding and manifest pin hold, and only its member comparison fails."""
    check, root = tree
    watched = {_SYNTHESIS_NETLIST, _DRIVER_REFERENCE}
    if edit == "item1":
        envelope_path = root / check.ATTESTED["1.digital"][1]
        envelope = json.loads(envelope_path.read_text())
        recorded = next(
            c for c in envelope["attestation"]["checks"] if c.get("path") == _SYNTHESIS_NETLIST
        )
        assert recorded["content_hash"] == next(
            m["content_hash"]
            for m in envelope["provenance"]["input"]["paths"]
            if m["path"]["path"] == _SYNTHESIS_NETLIST
        )
        recorded["content_hash"] = "sha256:" + "0" * 64
        envelope_path.write_text(json.dumps(envelope))
    else:
        cite = _analog_lvs_citation(check, manifest_for(check), "4.analog")
        envelope_path = root / cite["file"]
        envelope = json.loads(envelope_path.read_text())
        envelope["environment"]["reference_sha256"] = "0" * 64
        envelope_path.write_text(json.dumps(envelope))
    opened = _track_opens(monkeypatch, {root / rel for rel in watched})
    capsys.readouterr()
    assert not check.run_rehash_checks(manifest_for(check))
    captured = capsys.readouterr()
    assert len(opened) == 2
    assert alone in captured.err
    assert "must pin the attested input set" not in captured.err
    assert "must bind every file and" not in captured.err
    for name, ok_line in _NETLIST_CHECK_OK.items():
        if name in failing:
            assert ok_line not in captured.out
        else:
            assert ok_line in captured.out


def test_standalone_item1_and_native_checks_each_observe_the_netlist_themselves(tree, monkeypatch, capsys):
    """Called outside run_rehash_checks, check_attested and
    check_native_citations each take their own observation and keep nothing for
    their next call: one after the other they read the reference netlist twice,
    and a netlist edited between two standalone calls is stale in the second,
    in both checks."""
    check, root = tree
    path = root / _DRIVER_REFERENCE
    opened = _track_opens(monkeypatch, {path})
    probes = (check.check_attested, check.check_native_citations)
    for probe in probes:
        assert probe(manifest_for(check))
    assert opened == [path, path]
    with path.open("a") as handle:
        handle.write("\n")
    capsys.readouterr()
    for probe in probes:
        assert not probe(manifest_for(check))
    err = capsys.readouterr().err
    assert f"attested file {_DRIVER_REFERENCE} changed since it was attested" in err
    assert f"its reference netlist {_DRIVER_REFERENCE} changed since the envelope was produced" in err


@needs_pinned_klt
def test_grader_grades_item7_digital_met_and_refuses_an_unannotated_run(tree):
    """The shape CI depends on: the pinned grader reads the cited report and
    renders the digital row met on environment.sdf.annotated; the same report
    with the annotation removed is the pre-layout run, not_post_layout."""
    check, root = tree
    report = grade(root)
    row = next(i for i in report["items"] if i["tier"] == "T1" and i["id"] == 7 and i["partition"] == "digital")
    assert row["status"] == "met", row
    citation = row["citation"]
    assert citation["kind"] == "functional-verification" and citation["check_status"] == "pass"
    assert citation["content_hash"] == manifest_for(check)["evidence"][check.ITEM7_DIGITAL_KEY]["content_hash"]
    rel = _item7_envelope_rel(check)
    envelope = json.loads((root / rel).read_text())
    unannotated = dict(envelope)
    unannotated["environment"] = dict(envelope["environment"], sdf=None)
    _write_item7_envelope(root, rel, unannotated, check)
    row = next(i for i in grade(root)["items"] if i["tier"] == "T1" and i["id"] == 7 and i["partition"] == "digital")
    assert row["status"] == "unmet"
    assert row["reason"] == "not_post_layout"


def test_a_json_null_item6_statement_is_read_once_and_fails_the_gate(tree, monkeypatch, capsys):
    """A statement that parses to JSON null is a shared validation error, not
    a request for either check to read the file itself."""
    check, root = tree
    statement = root / check.ITEM6_STATEMENT
    statement.write_text("null")
    opened = _track_opens(monkeypatch, {statement})
    assert not check.run_rehash_checks(manifest_for(check))
    assert opened == [statement]
    assert "must be a JSON object" in capsys.readouterr().err


def test_a_captured_item6_statement_is_scanned_when_the_listing_omits_it(tree, capsys):
    """A statement the caller captured still gets the generic freshness check
    when the evidence directory listing does not show it."""
    check, root = tree
    sourceless = _statement_versions(check, root)["sourceless-generic"]
    (root / check.ITEM6_STATEMENT).unlink()
    assert not check.check_evidence_envelopes(manifest_for(check), statement=sourceless)
    assert _SOURCELESS in capsys.readouterr().err


# --- the drift diagnostic walks the projection (issue #797) --------------------
#
# check_drift compares the committed report with what the tree grades to on
# `projection` and names what moved. The names it walks are the projection's
# own top-level keys: while it kept a six-name tuple in step with the
# projection, a field added to the projection alone failed the gate with the
# general mismatch and no field named.

_MET_ANALOG = ("T1", 1, "analog")
_UNMET_ANALOG = ("T1", 5, "analog")
_NAMED_FIELD = re.compile(r"^     ~ (\w+): committed (.*) -> now (.*)$")


@pytest.fixture()
def drift(tmp_path, monkeypatch):
    """The report of record under a throwaway root, for check_drift alone.

    check_drift reads the committed side from REPORT and is handed the side
    the tree grades to now, so these tests need neither the manifest nor the
    grader: the real committed report is the committed side, and a test
    edits a copy for the other.
    """
    check = _load_check()
    committed = json.loads(
        (REAL_ROOT / "signoff" / "signoff-report.json").read_text()
    )
    report = _mk(tmp_path / "signoff" / "signoff-report.json")
    report.write_text(json.dumps(committed))
    monkeypatch.setattr(check, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(check, "REPORT", report)
    return check, committed


def _now(committed: dict, **fields) -> dict:
    """The committed report as the tree grades to it now: a deep copy with
    the named top-level fields replaced."""
    return dict(copy.deepcopy(committed), **fields)


def _moved(was):
    """A value of the same shape as ``was`` that differs from it."""
    if was is None:
        return "moved"
    return was + 1 if isinstance(was, int) else f"{was} moved"


def _key(row: dict) -> tuple:
    """The key check_drift gives a row."""
    return row["tier"], row["id"], row["partition"]


def _row(committed: dict, key: tuple) -> dict:
    """The committed row at ``key``."""
    return next(r for r in committed["items"] if _key(r) == key)


def _verdict(row: dict) -> str:
    return f"{row['status']}/{row['reason']}"


def _rows_edited(committed: dict, key: tuple, **fields) -> list[dict]:
    """The committed rows with the row at ``key`` updated."""
    return [
        dict(copy.deepcopy(r), **fields) if _key(r) == key else copy.deepcopy(r)
        for r in committed["items"]
    ]


def _cited_differently(committed: dict) -> dict:
    """The committed report with every row's citation and grading build
    replaced: what a grader release that only adds citation detail renders."""
    now = copy.deepcopy(committed)
    for row in now["items"]:
        row["citation"] = {"content_hash": "sha256:" + "0" * 64}
        row["graded_by_build"] = "another-build"
    return now


def _named_fields(captured) -> dict[str, tuple[str, str]]:
    """The top-level fields the drift diagnostic named, each with the
    committed and the current value it printed. A row is keyed by a tuple,
    which never matches ``\\w+``."""
    return {
        m.group(1): (m.group(2), m.group(3))
        for m in map(_NAMED_FIELD.match, captured.err.splitlines())
        if m
    }


def test_an_unchanged_report_matches_what_the_tree_grades_to(drift, capsys):
    check, committed = drift
    assert check.check_drift(copy.deepcopy(committed))
    captured = capsys.readouterr()
    assert captured.out == (
        "ok   signoff/signoff-report.json matches what the current tree grades to\n"
    )
    assert captured.err == ""


@pytest.mark.parametrize(
    "field", ["block", "kind", "tier", "t1_item_count", "t1_met_count", "source_doc"]
)
def test_each_projected_top_level_field_that_moved_is_named_with_both_values(
    drift, capsys, field
):
    """One projected top-level field moving fails the comparison and names
    that field and nothing else, with the committed and the current value."""
    check, committed = drift
    was, now = committed[field], _moved(committed[field])
    assert not check.check_drift(_now(committed, **{field: now}))
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no longer matches what the current tree grades to" in captured.err
    assert _named_fields(captured) == {field: (repr(was), repr(now))}


def test_a_field_added_to_the_projection_is_named_without_a_second_list(
    drift, monkeypatch, capsys
):
    """A maintainer adds a top-level field to `projection` alone and it
    moves: the gate fails and names the field with both values, as it does
    the six the projection has carried all along (issue #797)."""
    check, committed = drift
    project = check.projection

    def projection(report: dict) -> dict:
        return dict(
            project(report),
            t1_not_applicable_count=report.get("t1_not_applicable_count"),
        )

    monkeypatch.setattr(check, "projection", projection)
    was = committed["t1_not_applicable_count"]
    assert not check.check_drift(_now(committed, t1_not_applicable_count=was + 1))
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no longer matches what the current tree grades to" in captured.err
    assert _named_fields(captured) == {
        "t1_not_applicable_count": (repr(was), repr(was + 1))
    }


@pytest.mark.parametrize(
    ("key", "fields"),
    [
        pytest.param(
            _MET_ANALOG, {"status": "unmet", "reason": "no_evidence"}, id="status"
        ),
        pytest.param(_UNMET_ANALOG, {"reason": "no_evidence"}, id="reason"),
    ],
)
def test_a_row_whose_verdict_moved_is_named_with_both_verdicts_and_no_field(
    drift, capsys, key, fields
):
    check, committed = drift
    old = _row(committed, key)
    edited = dict(old, **fields)
    now = _now(committed, items=_rows_edited(committed, key, **fields))
    assert not check.check_drift(now)
    captured = capsys.readouterr()
    assert captured.out == ""
    moved = f"     ~ {key}: committed {_verdict(old)} -> now {_verdict(edited)}"
    assert f"{moved}\n" in captured.err
    assert _named_fields(captured) == {}


def test_an_added_row_is_named_and_no_top_level_field_is(drift, capsys):
    check, committed = drift
    added = dict(copy.deepcopy(_row(committed, _MET_ANALOG)), partition="extra")
    assert not check.check_drift(_now(committed, items=committed["items"] + [added]))
    captured = capsys.readouterr()
    assert captured.out == ""
    key = _key(added)
    line = f"     + new checklist row {key}: {added['status']} ({added['reason']})"
    assert f"{line}\n" in captured.err
    assert _named_fields(captured) == {}


def test_a_removed_row_is_named_and_no_top_level_field_is(drift, capsys):
    check, committed = drift
    kept = [copy.deepcopy(r) for r in committed["items"] if _key(r) != _MET_ANALOG]
    assert not check.check_drift(_now(committed, items=kept))
    captured = capsys.readouterr()
    assert captured.out == ""
    line = f"     - checklist row {_MET_ANALOG} no longer rendered"
    assert f"{line}\n" in captured.err
    assert _named_fields(captured) == {}


def test_a_reordered_report_still_fails_without_naming_a_top_level_field(
    drift, capsys
):
    check, committed = drift
    reordered = list(reversed(committed["items"]))
    assert not check.check_drift(_now(committed, items=reordered))
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no longer matches what the current tree grades to" in captured.err
    assert _named_fields(captured) == {}


@pytest.mark.parametrize(
    "leave_out",
    [
        pytest.param(
            lambda committed: dict(committed, schema_version=2), id="schema-version"
        ),
        pytest.param(lambda committed: dict(committed, build={}), id="grader-build"),
        pytest.param(_cited_differently, id="row-citations"),
    ],
)
def test_what_the_projection_leaves_out_is_not_drift(drift, capsys, leave_out):
    """The projection decides what counts as drift: a change it leaves out
    still matches."""
    check, committed = drift
    assert check.check_drift(leave_out(copy.deepcopy(committed)))
    captured = capsys.readouterr()
    assert "matches what the current tree grades to" in captured.out
    assert captured.err == ""


def test_the_rows_are_named_first_then_the_fields_in_projection_order(
    drift, capsys
):
    """With a row and several fields moved at once, the row line comes
    first, then one line per moved field in the projection's own order, then
    the refresh recipe."""
    check, committed = drift
    moved = ("tier", "t1_met_count", "source_doc")
    rows = _rows_edited(committed, _MET_ANALOG, status="unmet", reason="no_evidence")
    fields = {field: _moved(committed[field]) for field in moved}
    assert not check.check_drift(_now(committed, items=rows, **fields))
    captured = capsys.readouterr()
    lines = captured.err.splitlines()
    was = _verdict(_row(committed, _MET_ANALOG))
    assert lines[0].startswith("FAIL signoff/signoff-report.json no longer matches")
    assert lines[1 : 2 + len(moved)] == [
        f"     ~ {_MET_ANALOG}: committed {was} -> now unmet/no_evidence"
    ] + [
        f"     ~ {field}: committed {committed[field]!r} -> now {fields[field]!r}"
        for field in moved
    ]
    assert lines[-2].strip() == "python3 signoff/check.py --regen"


def test_the_gate_names_each_projected_field_the_grader_moved(
    tree, monkeypatch, tmp_path_factory, capsys
):
    """Through main(): the grader answers a report that moved in every
    projected top-level field and lost every row, and the gate exits 1 with
    one line per field, each carrying the committed and the graded value."""
    check, root = tree
    committed = json.loads(check.REPORT.read_text())
    fields = [field for field in check.projection(committed) if field != "items"]
    graded = dict({field: _moved(committed[field]) for field in fields}, items=[])
    bindir = tmp_path_factory.mktemp("klt-stub")
    _klt_stub(
        bindir,
        {
            "package_version": check.pinned_grader()[0],
            "git_tag": check.pinned_grader()[1],
            "is_release": True,
        },
        bindir / "commands.log",
        report=graded,
    )
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}")

    assert check.main([]) == 1

    captured = capsys.readouterr()
    assert "no longer matches what the current tree grades to" in captured.err
    assert _named_fields(captured) == {
        field: (repr(committed[field]), repr(graded[field])) for field in fields
    }


# --- the signoff job installs the grader its pin records (issue #815) ---
#
# The `signoff` job of .github/workflows/ci.yml names no grader version of
# its own: its install step builds the pip requirement from
# `klt.package_version` in signoff/toolchain.json, and a missing or
# malformed pin stops the step before pip runs. The workflow is an item-10
# inventory member, so these tests run the step's script as the committed
# workflow spells it -- read from the file, never a copy kept beside it --
# the way GitHub Actions runs a `run:` step, with `python3 -m pip` recorded
# rather than run.

WORKFLOW = REAL_ROOT / ".github" / "workflows" / "ci.yml"
INSTALL_STEP = "Install the pinned grading klt (klayout-tools)"
PIN_FILE = "signoff/toolchain.json"


def _workflow_steps() -> dict[str, dict[str, list[str]]]:
    """Each job's steps as name -> the step's own lines, with the step's
    eight-space indentation removed. Reads the layout this workflow is
    written in -- a job key at two spaces, a step's `- name:` at six, its
    keys at eight -- and nothing else: a step written any other way is not
    found, and the tests below fail on that rather than guess."""
    jobs: dict[str, dict[str, list[str]]] = {}
    job = step = None
    for line in WORKFLOW.read_text().splitlines():
        if re.match(r"  \S+:$", line):
            job = line.strip().removesuffix(":")
            jobs[job] = {}
            step = None
        elif line.startswith("      - name: "):
            step = line.removeprefix("      - name: ")
            jobs[job][step] = []
        elif step is not None and line.startswith("        "):
            jobs[job][step].append(line[8:])
        elif line.strip():
            step = None
    return jobs


def _run_script(lines: list[str]) -> str | None:
    """A step's `run` script from its lines: the command of a one-line
    `run:`, the text of a `run: |` block, or None for a step without one."""
    for index, line in enumerate(lines):
        if line == "run: |":
            return "\n".join(inner[2:] for inner in lines[index + 1 :]) + "\n"
        if line.startswith("run: "):
            return line.removeprefix("run: ")
    return None


def _signoff_run_scripts() -> dict[str, str | None]:
    """The signoff job's steps as name -> `run` script."""
    steps = _workflow_steps().get("signoff")
    assert steps is not None, "the signoff job"
    return {name: _run_script(lines) for name, lines in steps.items()}


def _run_install_step(
    root: Path, tmp_path: Path
) -> tuple[subprocess.CompletedProcess, list[list[str]]]:
    """Run the install step's script as GitHub Actions runs a `run:` step:
    `bash --noprofile --norc -eo pipefail` on a script file, from ``root``.
    A ``python3`` first on PATH records every ``python3 -m`` call to a log
    and exits 0, and hands anything else to the real interpreter, so the
    pin reader runs for real and nothing is installed. Returns the process
    and the recorded ``python3 -m`` argv lists."""
    bindir = _mk(tmp_path / "stub" / "python3").parent
    log = bindir / "python3-m.log"
    stub = _mk(bindir / "python3")
    stub.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "-m" ]; then printf "%s\\n" "$*" >> "{log}"; exit 0; fi\n'
        f'exec "{sys.executable}" "$@"\n'
    )
    stub.chmod(0o755)
    script = tmp_path / "install-step.sh"
    script.write_text(_signoff_run_scripts()[INSTALL_STEP])
    proc = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", str(script)],
        cwd=root,
        capture_output=True,
        text=True,
        env=dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}"),
    )
    calls = [line.split() for line in log.read_text().splitlines()] if log.is_file() else []
    return proc, calls


def _pin_document(klt: object = {"package_version": "0.10.0"}) -> bytes:
    """A pin file whose `klt` node is ``klt``, as UTF-8 bytes."""
    return json.dumps({"schema_version": 1, "klt": klt}).encode("utf-8")


def test_the_signoff_job_installs_the_grader_its_pin_records(tmp_path):
    """Against the committed pin, the install step hands pip exactly one
    requirement: `klayout-tools==` plus `klt.package_version`, the
    requirement the workflow used to spell as a literal of its own. No step of the job spells a
    `klayout-tools==<version>` literal, so the pin file is the job's only
    source of the grader version and a re-pin edits the workflow not at
    all."""
    (tmp_path / "signoff").mkdir()
    shutil.copy(REAL_ROOT / PIN_FILE, tmp_path / PIN_FILE)

    proc, calls = _run_install_step(tmp_path, tmp_path)

    assert proc.returncode == 0, proc.stderr
    pin = json.loads((REAL_ROOT / PIN_FILE).read_text())["klt"]["package_version"]
    assert calls == [["-m", "pip", "install", f"klayout-tools=={pin}"]]
    scripts = _signoff_run_scripts()
    assert scripts[INSTALL_STEP] is not None
    assert [
        name
        for name, script in scripts.items()
        if script and re.search(r"klayout-tools==[0-9]", script)
    ] == []


@pytest.mark.parametrize(
    "document",
    [
        pytest.param(None, id="missing"),
        pytest.param(b"", id="empty"),
        pytest.param(b'{"klt": ', id="truncated-json"),
        pytest.param(b"\xef\xbb\xbf" + _pin_document(), id="utf8-bom"),
        pytest.param(b"[]", id="not-an-object"),
        pytest.param(b'{"schema_version": 1}', id="no-klt"),
        pytest.param(_pin_document(klt=None), id="klt-null"),
        pytest.param(_pin_document(klt=[]), id="klt-list"),
        pytest.param(_pin_document(klt={}), id="no-package-version"),
        pytest.param(_pin_document(klt={"package_version": None}), id="version-null"),
        pytest.param(_pin_document(klt={"package_version": 0.1}), id="version-number"),
        pytest.param(_pin_document(klt={"package_version": ["0.10.0"]}), id="version-list"),
        pytest.param(_pin_document(klt={"package_version": ""}), id="version-empty"),
        pytest.param(_pin_document(klt={"package_version": " 0.10.0"}), id="version-padded"),
        pytest.param(_pin_document(klt={"package_version": "0.10.0\n"}), id="version-newline"),
        pytest.param(_pin_document(klt={"package_version": "latest"}), id="version-word"),
        pytest.param(_pin_document(klt={"package_version": "v0.10.0"}), id="version-git-tag"),
        pytest.param(
            _pin_document(klt={"package_version": "0.10.0 --index-url https://example.invalid"}),
            id="version-carrying-a-pip-option",
        ),
        pytest.param(
            _pin_document(klt={"package_version": "klayout-tools==0.10.0"}),
            id="version-already-a-requirement",
        ),
    ],
)
def test_a_missing_or_malformed_pin_fails_the_install_step_before_pip(
    tmp_path, document
):
    """With no readable `klt.package_version` -- the file absent, not JSON,
    not an object, without the key, or holding anything but a plain dotted
    release version -- the install step exits non-zero, names the pin file
    on stderr and prints no requirement, and never reaches pip: the failed
    read is the step's last command (errexit, the default for a `run:`
    step), so nothing is installed from a pin nobody can read."""
    pin = _mk(tmp_path / PIN_FILE)
    if document is not None:
        pin.write_bytes(document)

    proc, calls = _run_install_step(tmp_path, tmp_path)

    assert proc.returncode != 0
    assert calls == []
    assert PIN_FILE in proc.stderr
    assert proc.stdout == ""
