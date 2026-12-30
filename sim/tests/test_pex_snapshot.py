"""The pex bench's netlist snapshot: one shared composition, gate-safe bytes, append-only.

The convention (sim/README.md): a deck with in-deck `.include` lines is frozen with each
included file inlined behind a `* ---- included: <path> ----` banner (harness `snapshot_body`),
so the snapshot reproduces the simulated circuit and is never byte-identical to the deck
staged into the artifact store -- the manifest check flags a bare-deck snapshot on every
re-run, and the frozen netlist omits the included device cards (issue #315). The writer is the one
shared leaf runner (`harness.pex_runner.write_snapshot`, driven by every leaf pex entry
point's `Bench`; issue #425). The manifest cases stage real bench files in a temporary Git
repository and run the same check as CI.
"""

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from harness import pex_runner, runner

SIM = Path(__file__).resolve().parents[1]
BENCH = "diff-receiver-pex"
TESTBENCH = SIM / BENCH / "testbench"
DECK = TESTBENCH / "diff_receiver_pex_tb.spice"
SHIM = TESTBENCH / "differential_receiver_pex_dut.spice"
RID = "20261201-120000-abcdef1"  # synthetic: never collides with a committed run id


def load_bench():
    """The diff-receiver entry point's `Bench` (its run.py shares the name `run` with
    three sibling benches, so it is loaded by path)."""
    spec = importlib.util.spec_from_file_location("diff_receiver_pex_run", SIM / BENCH / "run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.BENCH


CFG = load_bench()


def x_cards(data: bytes) -> int:
    """Device/instance cards in a netlist (lines whose first token is X, case-insensitive)."""
    return sum(1 for line in data.decode().splitlines() if line.lstrip().lower().startswith("x"))


def manifest_entry(data: bytes) -> dict:
    sha = hashlib.sha256(data).hexdigest()
    return {"sha256": sha, "size": len(data), "kind": "evidence",
            "producer": {"tool": "klt", "version": "test", "loom.repo": "o/r", "commit": None},
            "uri": f"artifact:evidence/o__r/{sha}",
            "name": f"{BENCH}/{RID}/diff_receiver_pex_tb.spice"}


def check_snapshot(tmp_path: Path, snapshot: bytes) -> subprocess.CompletedProcess[str]:
    """Check a staged snapshot alongside the source deck whose bytes the manifest records."""
    exp = tmp_path / "sim" / BENCH
    (exp / "testbench").mkdir(parents=True)
    (exp / "netlist-snapshots").mkdir(parents=True)
    for f in (DECK, SHIM, TESTBENCH / "tb.json"):
        (exp / "testbench" / f.name).write_bytes(f.read_bytes())
    (exp / "netlist-snapshots" / f"{RID}.spice").write_bytes(snapshot)
    mdir = tmp_path / "manifests" / "artifacts"
    mdir.mkdir(parents=True)
    mp = mdir / f"{BENCH}-{RID}.manifest.json"
    mp.write_text(json.dumps({"schema_version": 1, "entries": [manifest_entry(DECK.read_bytes())]},
                             indent=2) + "\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return subprocess.run([sys.executable, SIM.parent / "scripts/check_artifact_manifests.py", tmp_path],
                          capture_output=True, text=True)


def composed(repo: Path = pex_runner.REPO) -> bytes:
    """What the shared runner freezes for this bench in the repo rooted at `repo`: the
    deck at its bench path, then each in-deck include inlined behind its banner."""
    return runner.snapshot_body(CFG.tb(repo).parent, DECK.name, [SHIM.name])


def test_snapshot_body_reproduces_the_sibling_snapshot_byte_for_byte():
    """The harness's own frozen snapshot must be what the shared helper emits: the refactor
    that extracted it must not have moved a byte (the four committed sensitivity records
    re-derive their snapshot sha256 against the klt envelope on every lint)."""
    tb = json.loads((SIM / "diff-receiver-sensitivity/testbench/tb.json").read_text())
    body = runner.snapshot_body(SIM / "diff-receiver-sensitivity/testbench", tb["netlist"], tb["include"])
    committed = (SIM / "diff-receiver-sensitivity/netlist-snapshots/"
                 "20261020-172719-ca4a45a.spice").read_bytes()
    assert body == committed


def test_pex_snapshot_freezes_the_circuit_not_the_bare_deck():
    assert json.loads(CFG.tb().read_text())["netlist"] == DECK.name
    assert pex_runner.deck_includes(DECK.read_text()) == [SHIM.name]
    body = composed()
    deck, shim = DECK.read_bytes(), SHIM.read_bytes()
    assert b".subckt differential_receiver" in body
    assert x_cards(deck) == 3 and x_cards(shim) == 11
    assert x_cards(body) == x_cards(deck) + x_cards(shim) == 14
    assert body != deck and hashlib.sha256(body).hexdigest() != hashlib.sha256(deck).hexdigest()
    assert b"\n* ---- included: differential_receiver_pex_dut.spice ----\n" in body


def test_manifest_check_accepts_a_helper_written_snapshot(tmp_path):
    body = runner.snapshot_body(DECK.parent, DECK.name, pex_runner.deck_includes(DECK.read_text()))
    result = check_snapshot(tmp_path, body)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.splitlines() == ["artifact manifests (1): OK"]


def test_bare_deck_snapshot_retriggers_the_gate(tmp_path):
    result = check_snapshot(tmp_path, DECK.read_bytes())
    assert result.returncode == 1, result.stdout + result.stderr
    diagnostic, summary = result.stdout.splitlines()
    assert diagnostic.endswith(f"has its bytes committed at sim/{BENCH}/netlist-snapshots/{RID}.spice")
    assert summary == "artifact manifests (1): FAILED"


def test_deck_without_include_freezes_the_deck_bytes_unchanged(tmp_path):
    deck = tmp_path / "plain.spice"
    deck.write_bytes(b"* plain deck, no includes\nv1 a 0 dc 1\n")
    assert runner.snapshot_body(tmp_path, deck.name, []) == deck.read_bytes()


def test_deck_with_multiple_includes_inlines_each_in_order(tmp_path):
    (tmp_path / "a.spice").write_bytes(b"* a\n")
    (tmp_path / "b.spice").write_bytes(b"* b\n")
    deck = tmp_path / "deck.spice"
    deck.write_bytes(b'* deck\n.include "a.spice"\n.INC b.spice\n')
    body = runner.snapshot_body(tmp_path, deck.name, pex_runner.deck_includes(deck.read_text()))
    assert body == (b'* deck\n.include "a.spice"\n.INC b.spice\n'
                    b"\n* ---- included: a.spice ----\n* a\n"
                    b"\n* ---- included: b.spice ----\n* b\n")
