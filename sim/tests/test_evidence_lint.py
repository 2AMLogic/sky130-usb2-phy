"""Lint tests in temporary git fixtures (no klt/PDK; nothing is submitted)."""

import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from conftest import track_opens
from harness import evidence_lint as lint

SIM = Path(__file__).resolve().parents[1]
EXP = SIM / "smoke-inverter"
PASS_RID = next(
    p.stem for p in sorted((EXP / "records").glob("*.md")) if "- **Status**: PASS" in p.read_text()
)
DIGEST_FINDING = f"{PASS_RID}: evidence.json sha256 does not match the one cited in the record's Links"


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    """A git repo whose base commit holds the committed smoke experiment."""
    r = tmp_path / "repo"
    (r / "sim").mkdir(parents=True)
    shutil.copy(SIM / "corners.json", r / "sim/corners.json")
    shutil.copytree(EXP, r / "sim/smoke-inverter", ignore=shutil.ignore_patterns("__pycache__"))
    git(r, "init", "-q", "-b", "main")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "base")
    git(r, "branch", "base")
    return r


def problems(repo, append_only=True):
    out = lint.lint_all(repo / "sim")
    if append_only:
        out += lint.check_append_only(repo, "base")
    return out


def test_committed_records_pass_the_lint():
    assert lint.lint_all(SIM) == []


def test_clean_tree_and_new_record_are_accepted(repo):
    assert problems(repo) == []
    # Appending a rerun: a new record id; prior evidence stays byte-identical.
    new = "20261010-000000-abcdef0"
    e = repo / "sim/smoke-inverter"
    shutil.copy(e / f"netlist-snapshots/{PASS_RID}.spice", e / f"netlist-snapshots/{new}.spice")
    shutil.copytree(e / f"corners/{PASS_RID}", e / f"corners/{new}")
    rec = (e / f"records/{PASS_RID}.md").read_text().replace(PASS_RID, new)
    m = json.loads((e / f"corners/{new}/evidence.json").read_text())
    m["record_id"] = new
    mp = e / f"corners/{new}/evidence.json"
    mp.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    rec = re.sub(r"evidence\.json sha256 `[0-9a-f]{64}`", f"evidence.json sha256 `{lint.sha256_file(mp)}`", rec)
    (e / f"records/{new}.md").write_text(rec)
    assert problems(repo) == []


def test_edited_record_fails_append_only(repo):
    p = repo / f"sim/smoke-inverter/records/{PASS_RID}.md"
    p.write_text(p.read_text() + "\nedited\n")
    assert any("append-only" in x and "modified" in x for x in problems(repo))


@pytest.mark.parametrize("rel", [
    f"netlist-snapshots/{PASS_RID}.spice",
    f"corners/{PASS_RID}/ss_-40c_3.60v.log",
    f"corners/{PASS_RID}/report.json",
])
def test_edited_or_deleted_evidence_fails(repo, rel):
    p = repo / "sim/smoke-inverter" / rel
    p.write_bytes(p.read_bytes() + b"x")
    assert any("append-only" in x for x in problems(repo))
    git(repo, "checkout", "--", str(p))
    p.unlink()
    assert any("append-only" in x and "deleted" in x for x in problems(repo))


def test_rename_fails(repo):
    e = repo / "sim/smoke-inverter"
    (e / f"corners/{PASS_RID}/ss_-40c_3.60v.log").rename(e / f"corners/{PASS_RID}/renamed.log")
    git(repo, "add", "-A")
    assert any("append-only" in x for x in problems(repo))


def test_unavailable_base_history_fails(repo):
    assert any("not available" in x for x in lint.check_append_only(repo, "origin/nope"))
    assert any("no base ref" in x for x in lint.check_append_only(repo, ""))


def test_missing_referenced_evidence_fails(repo):
    (repo / f"sim/smoke-inverter/corners/{PASS_RID}/tt_27c_3.30v.log").unlink()
    assert any("missing" in x for x in problems(repo, append_only=False))


def test_hash_mismatch_fails(repo):
    p = repo / f"sim/smoke-inverter/corners/{PASS_RID}/tt_27c_3.30v.log"
    p.write_text("tampered\n")
    assert any("sha256 mismatch" in x for x in problems(repo, append_only=False))


def test_pass_record_with_dropped_corner_fails(repo):
    """Even a self-consistent rewrite (hashes fixed up) cannot claim 45 with 44."""
    cdir = repo / f"sim/smoke-inverter/corners/{PASS_RID}"
    rep = json.loads((cdir / "report.json").read_text())
    rep["corners"].pop()
    (cdir / "report.json").write_text(json.dumps(rep, indent=2) + "\n")
    m = json.loads((cdir / "evidence.json").read_text())
    m["files"]["report.json"] = lint.sha256_file(cdir / "report.json")
    (cdir / "evidence.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    rec = repo / f"sim/smoke-inverter/records/{PASS_RID}.md"
    rec.write_text(re.sub(r"evidence\.json sha256 `[0-9a-f]{64}`",
                          f"evidence.json sha256 `{lint.sha256_file(cdir / 'evidence.json')}`", rec.read_text()))
    assert any("missing from report" in x for x in problems(repo, append_only=False))


# ---- one read per committed manifest (#641) -----------------------------------------------------

def manifests(sim=SIM):
    """Every committed `corners/` and `campaigns/` evidence manifest the analog lint opens."""
    return set(sim.glob("*/corners/*/evidence.json")) | set(sim.glob("*/campaigns/*/evidence.json"))


def not_sha(digest):
    """A well-formed sha256 that is not `digest`."""
    return ("0" if digest[0] != "0" else "1") + digest[1:]


def recite(repo, digest):
    """Point the PASS record's Links citation at `digest`."""
    rec = repo / f"sim/smoke-inverter/records/{PASS_RID}.md"
    rec.write_text(re.sub(r"evidence\.json sha256 `[0-9a-f]{64}`", f"evidence.json sha256 `{digest}`",
                          rec.read_text()))


def read_text_json(path):
    """`json.loads(path.read_text())`: the text decoding the manifest parse must keep, or the
    `unreadable JSON` finding it raises."""
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        return f"{PASS_RID}: unreadable JSON {path.name} ({exc})"


@pytest.fixture
def committed(repo):
    """`(cdir, manifest path, cited sha256)`: the committed PASS record's evidence directory."""
    cdir = repo / f"sim/smoke-inverter/corners/{PASS_RID}"
    mp = cdir / "evidence.json"
    return cdir, mp, lint.sha256_file(mp)


def test_each_committed_manifest_is_read_once(monkeypatch):
    """`lint_all` opens each committed evidence manifest exactly once, where hashing it against the
    record's citation and then parsing it through the path-based loader took two."""
    opened = track_opens(monkeypatch, manifests())
    assert lint.lint_all(SIM) == []
    assert Counter(opened) == Counter(manifests())


@pytest.mark.parametrize("cite, findings", [
    ("matching", []),
    ("absent", []),
    ("wrong", [DIGEST_FINDING]),
])
def test_the_manifest_is_read_once_whatever_the_citation(committed, monkeypatch, cite, findings):
    """Matching, absent and wrong Links citations alike: one open of evidence.json serves both the
    digest and the parse, and a wrong digest still hands the usable manifest to the member checks."""
    cdir, mp, cited = committed
    want = json.loads(mp.read_text())
    opened = track_opens(monkeypatch, {mp})
    cited = {"matching": cited, "absent": None}.get(cite, not_sha(cited))
    assert lint.check_evidence_dir(cdir, PASS_RID, cited) == (findings, want)
    assert opened == [mp]


def test_a_manifest_replaced_after_the_first_read_cannot_supply_the_manifest(committed, monkeypatch):
    """The digest and the parsed manifest come from the same read. Hashed from one read and parsed
    from another, a manifest replaced in between was accepted under the cited digest and its
    record checked against the replacement's file map."""
    cdir, mp, cited = committed
    want = json.loads(mp.read_text())
    replaced = json.dumps({**want, "files": {}}).encode()
    opened = track_opens(monkeypatch, {mp}, replaced)
    assert lint.check_evidence_dir(cdir, PASS_RID, cited) == ([], want)
    assert opened == [mp]


def test_a_wrong_citation_still_checks_the_members_against_the_usable_manifest(committed, monkeypatch):
    cdir, mp, cited = committed
    want = json.loads(mp.read_text())
    (cdir / "tt_27c_3.30v.log").unlink()
    opened = track_opens(monkeypatch, {mp})
    assert lint.check_evidence_dir(cdir, PASS_RID, not_sha(cited)) == (
        [DIGEST_FINDING, f"{PASS_RID}: referenced evidence tt_27c_3.30v.log is missing"], want)
    assert opened == [mp]


def test_the_cited_digest_is_over_the_bytes_on_disk_not_the_decoded_text(committed, monkeypatch):
    """A manifest committed with CRLF line endings: the digest is of the raw bytes, while the
    manifest is parsed from the text `read_text()` gives, with LF only -- both from one read."""
    cdir, mp, _ = committed
    lf = mp.read_bytes()
    crlf = lf.replace(b"\n", b"\r\n")
    mp.write_bytes(crlf)
    assert mp.read_text() == lf.decode()
    want = json.loads(mp.read_text())
    opened = track_opens(monkeypatch, {mp})
    assert lint.check_evidence_dir(cdir, PASS_RID, lint.sha256_bytes(crlf)) == ([], want)
    assert lint.check_evidence_dir(cdir, PASS_RID, lint.sha256_bytes(lf)) == ([DIGEST_FINDING], want)
    assert opened == [mp, mp]


@pytest.mark.parametrize("variant", ["crlf", "malformed", "not-text"])
def test_the_manifest_is_parsed_as_read_text_decodes_it(committed, variant):
    """The bytes hashed are the bytes parsed, decoded as `Path.read_text()` decodes a file (locale
    encoding, universal newlines): CRLF parses to the same object, and what `read_text()` cannot
    decode or `json.loads` cannot parse is the `unreadable JSON` finding, as before."""
    cdir, mp, _ = committed
    lf = mp.read_bytes()
    raw = {"crlf": lf.replace(b"\n", b"\r\n"), "malformed": b'{"record_id": ', "not-text": lf + b"\xff"}[variant]
    mp.write_bytes(raw)
    want = read_text_json(mp)
    want = ([], want) if isinstance(want, dict) else ([want], None)
    assert lint.check_evidence_dir(cdir, PASS_RID, lint.sha256_bytes(raw)) == want


def test_a_missing_manifest_still_fails(committed, monkeypatch):
    cdir, mp, _ = committed
    mp.unlink()
    opened = track_opens(monkeypatch, {mp})
    assert lint.check_evidence_dir(cdir, PASS_RID, "0" * 64) == (
        [f"{PASS_RID}: {cdir.name}/evidence.json missing"], None)
    assert opened == []


@pytest.mark.parametrize("cite", ["cited", "absent"])
def test_an_unreadable_manifest_still_fails_the_lint(committed, repo, monkeypatch, cite):
    """`is_file()` passes but the bytes are not to be had: no digest can be taken, so the manifest
    is reported unreadable and the lint fails -- it does not raise."""
    cdir, mp, cited = committed
    real_open = Path.open

    def denied(self, mode="r", *args, **kwargs):
        if self == mp:
            raise PermissionError(13, "Permission denied", str(self))
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", denied)
    unreadable = f"{PASS_RID}: unreadable JSON evidence.json ("
    found, m = lint.check_evidence_dir(cdir, PASS_RID, cited if cite == "cited" else None)
    assert m is None and len(found) == 1 and found[0].startswith(unreadable)
    assert any(p.startswith(f"{EXP.name}: {unreadable}") for p in problems(repo, append_only=False))


def test_a_wrong_citation_fails_the_record_lint_reading_the_manifest_once(committed, repo, monkeypatch):
    """Corner caller: the digest finding is the record's only problem -- the manifest is still
    parsed, so its status and frozen matrix are checked -- and the PASS verdict is not re-derived."""
    _, mp, cited = committed
    recite(repo, not_sha(cited))
    opened = track_opens(monkeypatch, {mp})
    assert problems(repo, append_only=False) == [f"{EXP.name}: {DIGEST_FINDING}"]
    assert opened == [mp]


def test_the_corner_caller_checks_on_past_a_digest_finding(committed, repo):
    """A digest finding does not stop the corner caller's status check."""
    _, mp, _ = committed
    m = json.loads(mp.read_text())
    m["status"] = "FAIL"
    mp.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    assert problems(repo, append_only=False) == [
        f"{EXP.name}: {DIGEST_FINDING}", f"{EXP.name}: {PASS_RID}: record Status PASS != evidence.json status FAIL"]
