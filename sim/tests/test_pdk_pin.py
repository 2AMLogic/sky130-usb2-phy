"""Toolchain-free tests for the open_pdks pin (#151): PDK search order, revision check, known pins.

Fake PDK trees in tmp dirs stand in for the installed ones; nothing needs klt, ngspice or a real PDK.
"""

import dataclasses
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import run_corners
from conftest import track_opens
from harness import integrity, matrix as mx, pdk_pin, runner

SIM = Path(__file__).resolve().parents[1]
NEW = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
OLD = "c6d73a35f524070e85faff4a6a9eef49553ebc2b"
LEGACY = mx.load()
LIB_SHA = LEGACY.pdk["lib_sha256"]


def fake_tree(root: Path, commit: str | None) -> Path:
    """A minimal `<root>/sky130A` with a library and (optionally) a SOURCES revision."""
    pdk = root / "sky130A"
    (pdk / "libs.tech" / "ngspice").mkdir(parents=True)
    (pdk / "libs.tech" / "ngspice" / "sky130.lib.spice").write_text("* lib\n")
    if commit is not None:
        (pdk / "SOURCES").write_text(f"open_pdks {commit}\n")
    return pdk


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.delenv("PDK_ROOT", raising=False)
    return h


def test_both_pin_files_name_the_ciel_revision():
    pins = json.loads((SIM / "pdk-pins.json").read_text())
    assert pdk_pin.pinned_open_pdks_commit() == NEW
    assert pins["current"]["open_pdks_commit"] == NEW
    assert LEGACY.pdk["open_pdks_commit"] == NEW == mx.load_by_id(mx.RESISTOR_SETS_ID).pdk["open_pdks_commit"]
    assert LEGACY.pdk["lib_sha256"] == pins["current"]["lib_sha256"]


def test_ciel_is_searched_and_volare_is_not(home):
    fake_tree(home / ".volare", OLD)
    assert pdk_pin.search_tree("sky130A", pdk_pin.ngspice_tree) is None
    ciel = fake_tree(home / ".ciel", NEW)
    _, tree = pdk_pin.search_tree("sky130A", pdk_pin.ngspice_tree)
    assert tree == ciel


def test_ciel_wins_over_a_stray_volare_tree(home):
    fake_tree(home / ".volare", OLD)
    ciel = fake_tree(home / ".ciel", NEW)
    _, tree = pdk_pin.search_tree("sky130A", pdk_pin.ngspice_tree)
    assert tree == ciel


def test_explicit_pdk_root_is_searched_first_and_still_checked(home, tmp_path, monkeypatch):
    fake_tree(home / ".ciel", NEW)
    stale = tmp_path / "stale"
    fake_tree(stale, OLD)
    monkeypatch.setenv("PDK_ROOT", str(stale))
    _, tree = pdk_pin.search_tree("sky130A", pdk_pin.ngspice_tree)
    assert tree == stale / "sky130A"
    with pytest.raises(runner.RunError) as exc:
        runner.check_env(LEGACY)
    assert OLD in str(exc.value) and NEW in str(exc.value)


def test_missing_sources_is_unknown_not_a_match(home):
    pdk = fake_tree(home / ".ciel", None)
    assert pdk_pin.open_pdks_commit(pdk) == "unknown"
    with pytest.raises(runner.RunError) as exc:
        runner.check_env(LEGACY)
    assert "unknown" in str(exc.value) and NEW in str(exc.value)


def test_matching_revision_passes_the_revision_check(home):
    fake_tree(home / ".ciel", NEW)
    # the fake library has no corner sections, so check_env stops at the section check, after
    # the revision check has already accepted the tree
    with pytest.raises(runner.RunError) as exc:
        runner.check_env(LEGACY)
    assert "no .lib section" in str(exc.value)


def approved_library(matrix: mx.Matrix = LEGACY, newline: str = "\n", without=()) -> bytes:
    """The library bytes check_env's approved map expects: one `.lib` section per matrix section
    (minus `without`), each loading exactly the approved includes."""
    lines = []
    for s in sorted(matrix.process):
        if s not in without:
            lines += [f".lib {s}", *[f".include {t}" for t in runner.expected_includes(s)], ".endl"]
    return newline.join(lines + [""]).encode()


def write_approved_sections(lib: Path, matrix: mx.Matrix = LEGACY) -> None:
    """Give the fake library the exact `.lib` sections check_env's approved map expects."""
    lib.write_bytes(approved_library(matrix))


def test_check_env_success_returns_the_pinned_commit(home):
    pdk = fake_tree(home / ".ciel", NEW)
    write_approved_sections(pdk / "libs.tech" / "ngspice" / "sky130.lib.spice")
    env = runner.check_env(LEGACY)
    # the regression this test exists for: check_env dropped the shared helper's revision
    # binding and raised NameError here on every successful call
    assert env["open_pdks_commit"] == NEW
    assert env["path"] == str(pdk)
    assert set(env["sections_present"]) == set(LEGACY.process)
    assert set(env["sections"]) == set(LEGACY.process)


@pytest.mark.parametrize("matrix_id", [mx.LEGACY_ID, mx.RESISTOR_SETS_ID])
def test_check_env_opens_the_library_once(home, monkeypatch, matrix_id):
    """One open of the model library per PVT preflight, whatever the matrix size (#413, #796): the
    missing-section check, the approved-include comparison and the `lib_sha256` digest all judge
    the bytes of a single open, where this was one text read for the mapping plus a second open
    for the digest."""
    matrix = mx.load_by_id(matrix_id)
    pdk = fake_tree(home / ".ciel", NEW)
    lib = pdk / "libs.tech" / "ngspice" / "sky130.lib.spice"
    write_approved_sections(lib, matrix)
    digest = hashlib.sha256(lib.read_bytes()).hexdigest()
    opened = track_opens(monkeypatch, {lib})
    env = runner.check_env(matrix)
    assert opened == [lib]
    assert env["lib_sha256"] == digest


def test_library_replaced_after_its_first_open_is_checked_as_first_read(home, monkeypatch):
    """The library is swapped on disk after its first open: a CRLF original whose `tt` section
    loads the approved includes, then a replacement that loads another corner file and hashes
    differently. The mapping check and the digest both judge the first read -- the digest is the
    original's, CRLF bytes and all -- and the replacement is never opened."""
    pdk = fake_tree(home / ".ciel", NEW)
    lib = pdk / "libs.tech" / "ngspice" / "sky130.lib.spice"
    original = approved_library(newline="\r\n")
    lib.write_bytes(original)
    replacement = original.replace(b"corners/tt.spice", b"corners/zz.spice") + b"* replaced\n"
    opened = track_opens(monkeypatch, {lib}, replacement)
    env = runner.check_env(LEGACY)
    assert opened == [lib]
    assert env["lib_sha256"] == hashlib.sha256(original).hexdigest()
    assert env["sections"]["tt"]["includes"] == runner.expected_includes("tt")


@pytest.mark.parametrize("matrix_id", [mx.LEGACY_ID, mx.RESISTOR_SETS_ID])
def test_check_env_output_names_the_fields_it_always_did(home, capsys, matrix_id):
    """`--check-env` prints the six fields it printed before #796, the digest over the file's bytes."""
    matrix = mx.load_by_id(matrix_id)
    pdk = fake_tree(home / ".ciel", NEW)
    lib = pdk / "libs.tech" / "ngspice" / "sky130.lib.spice"
    write_approved_sections(lib, matrix)
    assert run_corners.main(["--check-env", "--matrix", matrix_id]) == 0
    ev, bad = runner.section_evidence(runner.lib_section_includes_bytes(lib.read_bytes()), matrix.process)
    assert bad == []
    want = {"path": str(pdk), "lib": str(lib), "lib_sha256": hashlib.sha256(lib.read_bytes()).hexdigest(),
            "open_pdks_commit": NEW, "sections_present": list(matrix.process), "sections": ev}
    assert capsys.readouterr().out == "".join(f"{k}: {v}\n" for k, v in want.items())


def test_check_env_refusals_name_what_is_wrong_with_the_library(home):
    pdk = fake_tree(home / ".ciel", NEW)
    lib = pdk / "libs.tech" / "ngspice" / "sky130.lib.spice"
    lib.write_bytes(approved_library().replace(b"corners/ss.spice", b"corners/zz.spice"))
    with pytest.raises(runner.RunError, match=r"approved one: ss: library includes \['corners/zz.spice'"):
        runner.check_env(LEGACY)
    lib.write_bytes(approved_library(without={"ss"}))
    with pytest.raises(runner.RunError, match=r"has no \.lib section\(s\) \['ss'\]"):
        runner.check_env(LEGACY)
    lib.unlink()
    with pytest.raises(runner.RunError, match="model library missing"):
        runner.check_env(LEGACY)


@pytest.mark.parametrize("matrix_id", [mx.LEGACY_ID, mx.RESISTOR_SETS_ID])
def test_verified_pdk_holds_the_digest_the_preflight_measured_to_the_matrix_pin(home, matrix_id):
    """The identity both runners record (#2113), from the real preflight of a fake tree. A matrix
    pinning the installed library's digest is verified as its own PDK name and relative library
    path, the tree's revision and the measured digest. With one comment added to the library the
    preflight still reports it -- `--check-env` stays a diagnostic -- and `verified_pdk` refuses
    it, naming the revision and the digest measured."""
    committed = mx.load_by_id(matrix_id)
    lib = fake_tree(home / ".ciel", NEW) / "libs.tech" / "ngspice" / "sky130.lib.spice"
    write_approved_sections(lib, committed)
    pinned = hashlib.sha256(lib.read_bytes()).hexdigest()
    matrix = dataclasses.replace(committed, pdk={**committed.pdk, "lib_sha256": pinned})
    assert runner.verified_pdk(matrix, runner.check_env(matrix)) == {
        "name": "sky130A", "open_pdks_commit": NEW, "lib_sha256": pinned,
        "lib": "libs.tech/ngspice/sky130.lib.spice"}
    lib.write_bytes(lib.read_bytes() + b"\n* scratch test comment\n")
    edited = hashlib.sha256(lib.read_bytes()).hexdigest()
    env = runner.check_env(matrix)
    assert env["lib_sha256"] == edited != pinned
    with pytest.raises(runner.RunError) as exc:
        runner.verified_pdk(matrix, env)
    assert str(exc.value) == ("installed PDK differs from the pin in sim/corners.json "
                              f"(open_pdks {NEW}, lib sha {edited})")


@pytest.mark.parametrize("raw, want", [
    ((b'.lib tt\r\n.include "corners/tt.spice"\r\n.include r+c/res_typical__cap_typical.spice\r\n'
      b".endl tt\r\n.lib e\r\n.endl\r\n"),
     {"tt": ["corners/tt.spice", "r+c/res_typical__cap_typical.spice"], "e": []}),
    (b".LIB tt\r.INCLUDE corners/tt.spice\r.ENDL", {"tt": ["corners/tt.spice"]}),
], ids=["crlf", "lone-cr-and-upper-case"])
def test_section_mapping_is_parsed_from_the_bytes_read_text_would_decode(tmp_path, raw, want):
    """Captured bytes use the same universal newlines as `Path.read_text`."""
    lib = tmp_path / "sky130.lib.spice"
    lib.write_bytes(raw)
    assert integrity.read_text_bytes(raw, errors="replace") == lib.read_text(errors="replace")
    assert runner.lib_section_includes_bytes(raw) == want


def test_section_mapping_preserves_the_locale_decoded_section_name(tmp_path):
    raw = b".include outside.spice\n.lib t\xfft\n.include x.spice\n.endl\n.include after.spice"
    lib = tmp_path / "sky130.lib.spice"
    lib.write_bytes(raw)
    decoded = lib.read_text(errors="replace")
    _, section = decoded.splitlines()[1].split()
    assert section != "tt"
    assert integrity.read_text_bytes(raw, errors="replace") == decoded
    assert runner.lib_section_includes_bytes(raw) == {section: ["x.spice"]}


def test_known_pins_by_record_date():
    cur = {"open_pdks_commit": NEW, "lib_sha256": LIB_SHA}
    old = {"open_pdks_commit": OLD, "lib_sha256": LIB_SHA}
    read = mx.pin_reader()
    assert mx.pin_problem(cur, "20261020-000000-abcdef0", read) is None
    assert mx.pin_problem(cur, "20260915-000000-abcdef0", read) is None
    assert mx.pin_problem(old, "20261010-072418-0d51889", read) is None
    assert "retired" in mx.pin_problem(old, "20261020-000000-abcdef0", read)
    # a mixed identity (one field from each pin) or an unknown one is rejected
    assert mx.pin_problem({"open_pdks_commit": NEW, "lib_sha256": "0" * 64}, "20261020-000000-abcdef0", read)
    assert mx.pin_problem({"open_pdks_commit": "deadbeef", "lib_sha256": LIB_SHA}, "20261010-072418-0d51889", read)


# ---- the shared pinned-PDK module (`pdk_pin`) and the netlist-export shim over it

SHIM = SIM.parent / "sim" / "harness" / "pdk_pin.py"


def add_xschemrc(pdk: Path) -> Path:
    rc = pdk / "libs.tech" / "xschem" / "xschemrc"
    rc.parent.mkdir(parents=True)
    rc.write_text("# xschemrc\n")
    return rc


def run_shim(env_overrides: dict[str, str]) -> subprocess.CompletedProcess:
    """Run the shim with the ambient PDK_ROOT scrubbed, then `env_overrides` applied."""
    env = {k: v for k, v in os.environ.items() if k != "PDK_ROOT"}
    env.update(env_overrides)
    return subprocess.run([sys.executable, str(SHIM)], capture_output=True, text=True, env=env)


def test_xschem_marker_accepts_only_a_tree_with_the_rcfile(home):
    pdk = fake_tree(home / ".ciel", NEW)
    assert pdk_pin.xschem_rcfile(pdk) is None
    rc = add_xschemrc(pdk)
    assert pdk_pin.xschem_rcfile(pdk) == rc


def test_netlist_shim_prints_the_pinned_xschemrc(home):
    rc = add_xschemrc(fake_tree(home / ".ciel", NEW))
    out = run_shim({"HOME": str(home)})
    assert out.returncode == 0
    assert out.stdout.strip() == str(rc)


def test_netlist_shim_refuses_a_stale_pdk_root_naming_both_revisions(home, tmp_path):
    stale = tmp_path / "stale"
    add_xschemrc(fake_tree(stale, OLD))
    out = run_shim({"HOME": str(home), "PDK_ROOT": str(stale)})
    assert out.returncode != 0
    assert OLD in out.stderr and NEW in out.stderr


def test_netlist_shim_fails_when_no_tree_exists(home):
    out = run_shim({"HOME": str(home)})
    assert out.returncode != 0
    assert "sky130A not found" in out.stderr


# ---- one read of the pin file per lint invocation (#759) -----------------------------------------


def test_a_shared_reader_reads_the_file_once_for_every_rule(monkeypatch):
    """`pin_problem` through one `pin_reader` judges every rule -- the current pin, a retired pin
    within and after its cutoff, a mixed identity and an unknown one -- and reads
    `sim/pdk-pins.json` once for all of them."""
    cur = {"open_pdks_commit": NEW, "lib_sha256": LIB_SHA}
    old = {"open_pdks_commit": OLD, "lib_sha256": LIB_SHA}
    cases = [(cur, "20261020-000000-abcdef0"), (old, "20261010-072418-0d51889"), (old, "20261020-000000-abcdef0"),
             ({"open_pdks_commit": NEW, "lib_sha256": "0" * 64}, "20261020-000000-abcdef0"),
             ({"open_pdks_commit": "deadbeef", "lib_sha256": LIB_SHA}, "20261010-072418-0d51889")]
    opened = track_opens(monkeypatch, {mx.PDK_PINS_JSON})
    read = mx.pin_reader()
    assert opened == []
    shared = [mx.pin_problem(pdk, rid, read) for pdk, rid in cases]
    assert opened == [mx.PDK_PINS_JSON]
    assert [v is None for v in shared] == [True, True, False, False, False]
    assert "was retired" in shared[2] and all("matches no pin" in v for v in shared[3:])


def test_a_later_reader_reads_the_file_anew(monkeypatch):
    """The parsed document lives one reader. A pin file replaced after a reader's first read
    cannot reach the records that reader judges, and a new reader -- a later lint invocation --
    reads the file again and judges by the replacement."""
    cur = {"open_pdks_commit": NEW, "lib_sha256": LIB_SHA}
    rid = "20261020-000000-abcdef0"
    pins = json.loads(mx.PDK_PINS_JSON.read_text())
    pins["current"]["open_pdks_commit"], pins["retired"] = "0" * 40, []
    opened = track_opens(monkeypatch, {mx.PDK_PINS_JSON}, json.dumps(pins).encode())
    first = mx.pin_reader()
    assert mx.pin_problem(cur, rid, first) is None
    assert mx.pin_problem(cur, rid, first) is None
    assert opened == [mx.PDK_PINS_JSON]
    assert "matches no pin" in mx.pin_problem(cur, rid, mx.pin_reader())
    assert opened == [mx.PDK_PINS_JSON, mx.PDK_PINS_JSON]
