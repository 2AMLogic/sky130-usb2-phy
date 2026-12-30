"""Tests for `flow/check_records.py`.

Issue #11's acceptance criterion 5 requires the lint to *demonstrably* fail on
each of its three stated conditions, not merely claim it does. Each test below
builds a valid record, breaks exactly one thing, and asserts that the lint
fails with a finding tagged by the check that owns that condition:

  1. missing required field           -> `required-field`
  2. edited / deleted existing record -> `append-only`
  3. corner subset, no justification  -> `corner-matrix`

The remaining tests cover the rules the convention needs in order to mean
anything (freshness, the timing gate, DRC deck pinning) and the pure timing
classifier in `run_flow.py`.

Pure standard library plus pytest. No `klt`, no PDK, no network.
"""

from __future__ import annotations

import copy
import errno
import functools
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import textwrap
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import pytest

FLOW_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FLOW_DIR.parent
sys.path.insert(0, str(FLOW_DIR))

import check_records  # noqa: E402
import run_flow  # noqa: E402
from record_projections import RECORD_META_CLOSE, RECORD_META_OPEN, clock_domain_coverage  # noqa: E402
from run_flow import read_record_meta as read_meta  # noqa: E402


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def real_record_paths() -> list[Path]:
    return sorted((FLOW_DIR / "smoke-utmi_stub" / "records").glob("*.md"))


# The post-layout verification templates (issue #209) belong to the `utmi-top`
# experiment's request table, so every sandbox that lints that experiment
# carries them.
POSTLAYOUT_REQUESTS = (
    "request-extract-parasitics-usb_utmi_top.json",
    "request-sta-sdf-usb_utmi_top.json",
)


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    """A self-contained copy of flow/ that a test may corrupt freely.

    Seeded from the real committed evidence, so a test that breaks one field is
    breaking a record that would otherwise pass -- the fixture cannot silently
    drift into "vacuously failing for an unrelated reason".
    """
    dest = tmp_path / "flow"
    dest.mkdir()
    for name in (
        "corners.json",
        "drc-deck-coverage.json",
        "request-synth-utmi_stub.json",
        "request-par-utmi_stub.json",
        "request-sta-utmi_stub.json",
        "request-extract-utmi_stub.json",
        "request-lvs-utmi_stub.json",
        "request-drc-utmi_stub.json",
    ):
        shutil.copy2(FLOW_DIR / name, dest / name)
    shutil.copytree(
        FLOW_DIR / "smoke-utmi_stub" / "records", dest / "smoke-utmi_stub" / "records"
    )
    return dest


def run_lint(sandbox: Path, *extra: str) -> tuple[int, check_records.Findings]:
    """Invoke the lint in-process so findings can be inspected by check name."""
    findings = check_records.Findings()
    argv = ["--flow-dir", str(sandbox), "--no-git", *extra]
    code = check_records.main(argv, findings=findings)
    return code, findings


def checks_in(findings: check_records.Findings) -> set[str]:
    return {check for check, _ in findings.items}


def standing_record(sandbox: Path) -> Path:
    """A record no other record supersedes.

    Freshness is only asked of records that still stand: a superseded record is
    frozen evidence of what the flow reported against an earlier revision of
    its own committed inputs, and is deliberately exempt. A freshness test must
    therefore corrupt a standing record, not just the oldest one on disk.
    """
    records = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))
    superseded = check_records.superseded_record_ids([read_meta(p) for p in records])
    standing = [p for p in records if p.stem not in superseded]
    assert standing, "fixture has no standing (un-superseded) record to corrupt"
    return standing[0]


def first_record(sandbox: Path) -> Path:
    """The oldest record that supersedes nothing.

    Overwriting a record's whole metadata block also erases its `supersedes`,
    so the record it replaced stands again and is judged for freshness against
    today's templates. A test that wants the overwritten block's finding alone
    has to overwrite one that replaced nothing.
    """
    records = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))
    first = [p for p in records if not read_meta(p).get("supersedes")]
    assert first, "fixture has no record that supersedes nothing"
    return first[0]


def record_text(path: Path, meta: dict | str) -> str:
    """Replace the metadata with an indented object or a verbatim JSON payload."""
    text = path.read_text(encoding="utf-8")
    start = text.index(RECORD_META_OPEN) + len(RECORD_META_OPEN)
    end = text.index(RECORD_META_CLOSE, start)
    payload = meta if isinstance(meta, str) else json.dumps(meta, indent=2)
    return text[:start] + "\n" + payload + "\n" + text[end:]


def write_meta(path: Path, meta: dict | str) -> None:
    path.write_text(record_text(path, meta), encoding="utf-8")


def run_cli(flow_dir: Path) -> subprocess.CompletedProcess[str]:
    """Run the lint as a subprocess: its real exit code, report and stderr."""
    return subprocess.run(
        [sys.executable, str(FLOW_DIR / "check_records.py"), "--flow-dir", str(flow_dir), "--no-git"],
        capture_output=True,
        text=True,
        check=False,
    )


def edit_and_lint(
    sandbox: Path, path: Path, meta: dict
) -> tuple[int, check_records.Findings]:
    """Write a record's edited metadata, re-stamp its manifest, and lint.

    The single-record mutation most tests make: `write_meta`, a
    `rebuild_manifest` of the record's own directory -- so the append-only
    check stays quiet about the edit and only the condition under test fires
    -- then `run_lint`. Returns the lint's exit code and findings.

    A test that *wants* the stale manifest seen (the append-only controls) or
    that edits several records before one rebuild calls the raw helpers instead.
    """
    write_meta(path, meta)
    run_flow.rebuild_manifest(path.parent)
    return run_lint(sandbox)


def count_opens(monkeypatch: pytest.MonkeyPatch, *targets: Path) -> list[Path]:
    """Log every read open of each path in `targets`, in order; all else is left alone."""
    real_open = Path.open
    opens: list[Path] = []

    def counting_open(self: Path, *args, **kwargs):
        mode = args[0] if args else kwargs.get("mode", "r")
        if self in targets and not any(flag in mode for flag in "wax+"):
            opens.append(self)
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", counting_open)
    return opens


def serve_file(monkeypatch: pytest.MonkeyPatch, target: Path, data: bytes | None) -> list[str]:
    """Make every open of `target` read `data`; return the modes it was opened in.

    `None` is a file that is gone: opening it raises `FileNotFoundError`, as
    it would if the path were not there.
    """
    real_open = Path.open
    opens: list[str] = []

    def serving_open(self: Path, *args, **kwargs):
        if self != target:
            return real_open(self, *args, **kwargs)
        mode = args[0] if args else kwargs.get("mode", "r")
        opens.append(mode)
        if data is None:
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(self))
        return io.BytesIO(data) if "b" in mode else io.TextIOWrapper(io.BytesIO(data), encoding="utf-8")

    monkeypatch.setattr(Path, "open", serving_open)
    return opens


# --------------------------------------------------------------------------
# Baseline: the committed evidence is clean
# --------------------------------------------------------------------------
def test_committed_records_exist():
    assert real_record_paths(), "no committed evidence records to lint"


def test_committed_records_pass_the_lint():
    code, findings = run_lint(FLOW_DIR)
    assert code == 0, f"the committed evidence does not lint clean: {findings.items}"


def test_utmi_record_lint_runs_without_importing_flow_drivers():
    probe = textwrap.dedent("""\
        import runpy
        import sys

        try:
            runpy.run_path("flow/check_records.py", run_name="__main__")
        finally:
            watched = {"postlayout_verify_utmi_top", "run_flow", "pdk_pin", "check_records"}
            print(sorted(watched.intersection(sys.modules)))
    """)
    result = subprocess.run(
        [sys.executable, "-c", probe, "--experiment", "utmi-top", "--no-git"],
        cwd=REPO_ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.splitlines()[-1] == "[]"


def test_sandbox_baseline_is_clean(sandbox: Path):
    code, findings = run_lint(sandbox)
    assert code == 0, f"the fixture is not clean before corruption: {findings.items}"


# --------------------------------------------------------------------------
# Condition 1 -- a record missing a required field
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "dotted",
    [
        "corner",
        "git_revision",
        "timing.worst_slack_ns",
        "timing.total_negative_slack_ns",
        "stages.drc.deck.content_hash",
        "stages.lvs.engine",
        "provenance.inputs",
        "tool_gaps",
    ],
)
def test_missing_required_field_fails(sandbox: Path, dotted: str):
    records = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))
    target = records[0]
    meta = read_meta(target)

    node = meta
    *parents, leaf = dotted.split(".")
    for part in parents:
        node = node[part]
    del node[leaf]

    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "required-field" in checks_in(findings), findings.items
    assert any(dotted in message for _, message in findings.items), findings.items


def test_null_in_a_non_nullable_required_field_fails(sandbox: Path):
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    meta["stages"]["drc"]["deck"]["known_coverage_gaps"] = None
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "required-field" in checks_in(findings), findings.items


# --------------------------------------------------------------------------
# Condition 2 -- an edited or deleted existing record
# --------------------------------------------------------------------------
def test_edited_record_fails(sandbox: Path):
    """Edit a record in place WITHOUT re-stamping the manifest."""
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    text = target.read_text(encoding="utf-8")
    target.write_text(text + "\n<!-- quietly appended after the fact -->\n", encoding="utf-8")

    code, findings = run_lint(sandbox)
    assert code == 1
    assert "append-only" in checks_in(findings), findings.items
    assert any("edited in place" in message for _, message in findings.items), findings.items


def test_deleted_record_fails(sandbox: Path):
    records = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))
    records[0].unlink()

    code, findings = run_lint(sandbox)
    assert code == 1
    assert "append-only" in checks_in(findings), findings.items
    assert any("is not on disk" in message for _, message in findings.items), findings.items


def test_unregistered_new_record_fails(sandbox: Path):
    """A record added without a manifest line is unverifiable, so it is rejected."""
    records_dir = sandbox / "smoke-utmi_stub" / "records"
    source = sorted(records_dir.glob("*.md"))[0]
    meta = read_meta(source)
    meta["record_id"] = "20990101-000000-deadbee-tt_025C_1v80"
    clone = records_dir / f"{meta['record_id']}.md"
    shutil.copy2(source, clone)
    write_meta(clone, meta)

    code, findings = run_lint(sandbox)
    assert code == 1
    assert "append-only" in checks_in(findings), findings.items
    assert any(
        "absent from MANIFEST.sha256" in message for _, message in findings.items
    ), findings.items


@pytest.mark.parametrize(
    "junk", ["sha256:only-one-field", "sha256:abc a-name.md trailing-field"]
)
def test_a_malformed_manifest_row_is_reported_at_its_line(sandbox: Path, junk: str):
    """Layer 1 reads the manifest with the grammar it shares with layer 2 (issue #689) and
    keeps its own diagnostics: a row that is not `<digest> <name>` is a finding at its own
    line number, and the readable rows are still verified around it."""
    records_dir = sandbox / "smoke-utmi_stub" / "records"
    victim = sorted(records_dir.glob("*.md"))[0]
    victim.write_text(
        victim.read_text(encoding="utf-8") + "\n<!-- quietly appended after the fact -->\n",
        encoding="utf-8",
    )
    manifest = records_dir / "MANIFEST.sha256"
    lines = manifest.read_text(encoding="utf-8").splitlines()
    lines.insert(3, junk)  # the row just above `victim`'s own entry
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")

    code, findings = run_lint(sandbox)
    assert code == 1
    stamped = next(line.split()[0] for line in lines if line.endswith(victim.name))
    assert [message for check, message in findings.items if check == "append-only"] == [
        f"MANIFEST.sha256:4: malformed entry {junk!r}",
        f"{victim.name} has been edited in place (manifest {stamped}, on disk "
        f"{sha256_bytes(victim.read_bytes())}) -- a correction mints a new record that names "
        "the old one in `supersedes`",
    ]


def test_a_missing_manifest_is_a_finding_and_not_a_clean_exit(sandbox: Path):
    """No manifest leaves the records unverifiable: said so, and red (not skipped)."""
    (sandbox / "smoke-utmi_stub" / "records" / "MANIFEST.sha256").unlink()

    code, findings = run_lint(sandbox)
    assert code == 1
    assert any(
        check == "append-only" and message == "MANIFEST.sha256 is missing -- records cannot be verified"
        for check, message in findings.items
    ), findings.items


# --------------------------------------------------------------------------
# Condition 2 -- one read per record serves both the manifest and the parser
# --------------------------------------------------------------------------
def test_record_is_read_once_for_manifest_and_metadata(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """The manifest digest and the parsed metadata come from the same read.

    The target is rewritten on disk right after its first open, so a second
    open would hand the linter bytes that fail both checks: the scan must open
    it once and derive both results from those first bytes.
    """
    target = standing_record(sandbox)
    rewritten = target.read_bytes().replace(b"<!-- record-meta", b"<!-- record-meta-gone")
    real_open = Path.open
    opens: list[Path] = []

    def open_then_rewrite(self: Path, *args, **kwargs):
        handle = real_open(self, *args, **kwargs)
        if self == target:
            opens.append(self)
            if len(opens) == 1:
                replacement = target.with_name(target.name + ".rewritten")
                replacement.write_bytes(rewritten)
                os.replace(replacement, target)
        return handle

    monkeypatch.setattr(Path, "open", open_then_rewrite)
    code, findings = run_lint(sandbox)
    assert len(opens) == 1, "the scan opened the record more than once"
    assert code == 0, findings.items


def test_a_record_is_parsed_as_what_read_text_gives_and_hashed_as_its_bytes(tmp_path: Path):
    """One read yields universal-newline text for the parser and a raw-byte digest."""
    data = b'<!-- record-meta\r\n{"record_id": "x"}\r\n-->\rlone cr\rcrlf\n'
    path = tmp_path / "crlf.md"
    path.write_bytes(data)
    reads = check_records.FileReads()

    text = reads.text(path)

    assert text == path.read_text(encoding="utf-8") == (
        '<!-- record-meta\n{"record_id": "x"}\n-->\nlone cr\ncrlf\n'
    )
    assert check_records.extract_record_meta(text, path, check_records.Findings()) == {
        "record_id": "x"
    }
    assert reads.digest(path) == sha256_bytes(data)


# --------------------------------------------------------------------------
# Condition 2, layer 2 -- the base-ref comparison (issue #276)
#
# Layer 1 (MANIFEST.sha256) cannot stop an edit that also re-stamps the
# manifest, because both are writable from the branch under review. Layer 2
# compares against a base ref, which is not. These tests pin the two
# properties that layer 2's shared implementation
# (`sim/harness/append_only.py`) exists to guarantee, and that the deleted
# flow-local copy got wrong in both directions:
#
#   * it compares against merge-base(base_ref, HEAD), so a branch merely
#     *behind* the base ref is not accused of deleting what it has not merged;
#   * an unresolvable base ref FAILS -- a shallow clone must not be able to
#     retire the check while still reporting a clean exit.
#
# Each builds a throwaway git repo, so none of them touches this one.
# --------------------------------------------------------------------------
def git_repo_with_two_evidence_commits(tmp_path: Path) -> tuple[Path, Path]:
    """A repo whose `main` has two evidence commits, with HEAD cut at the first.

    Returns `(repo, records_dir)`. The working tree is the *earlier* commit, so
    it is legitimately behind `main` by one record -- the exact shape that the
    base-ref-tip comparison used to misreport as a deletion.
    """
    if shutil.which("git") is None:
        pytest.skip("git is not available")

    repo = tmp_path / "repo"
    records_dir = repo / "flow" / "smoke-utmi_stub" / "records"
    records_dir.mkdir(parents=True)
    for name in ("corners.json", "drc-deck-coverage.json"):
        shutil.copy2(FLOW_DIR / name, repo / "flow" / name)

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

    first, second = real_record_paths()[:2]
    shutil.copy2(first, records_dir / first.name)
    run_flow.rebuild_manifest(records_dir)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "test")
    git("add", "-A")
    git("commit", "-qm", "seed: one record")

    shutil.copy2(second, records_dir / second.name)
    run_flow.rebuild_manifest(records_dir)
    git("add", "-A")
    git("commit", "-qm", "evidence: a second record lands on main")

    # Cut the working tree back to the first commit: behind main by one record.
    git("checkout", "-q", "-b", "behind", "HEAD~1")
    assert not (records_dir / second.name).exists(), "fixture is not actually behind main"
    return repo, records_dir


def base_ref_findings(repo: Path, base_ref: str) -> check_records.Findings:
    findings = check_records.Findings()
    check_records.check_append_only_base_ref(
        repo / "flow", ["smoke-utmi_stub"], base_ref, findings, reads=check_records.FileReads(), repo_root=repo
    )
    return findings


def test_a_tree_behind_the_base_ref_is_not_a_deletion(tmp_path: Path):
    """The false positive this layer used to produce: being behind != deleting.

    Nothing was removed here -- a record simply landed on `main` after this
    branch point -- so layer 2 must be silent. The old base-ref-*tip* walk
    reported it as a deleted record plus a removed manifest line.
    """
    repo, _ = git_repo_with_two_evidence_commits(tmp_path)
    findings = base_ref_findings(repo, "main")
    assert not findings.items, f"a tree merely behind the base ref was flagged: {findings.items}"


def test_edited_record_on_a_branch_behind_the_base_ref_still_fails(tmp_path: Path):
    """The merge-base fix must not become a hole of its own.

    The record is edited *and* its manifest line re-stamped, so layer 1 is
    satisfied; the branch is also behind `main`, so this is the case where a
    merge-base comparison could plausibly look the other way. It must not.
    """
    repo, records_dir = git_repo_with_two_evidence_commits(tmp_path)
    victim = sorted(records_dir.glob("*.md"))[0]
    victim.write_text(
        victim.read_text(encoding="utf-8") + "\n<!-- rewritten history -->\n", encoding="utf-8"
    )
    run_flow.rebuild_manifest(records_dir)

    findings = base_ref_findings(repo, "main")
    assert findings, "an edited committed record was not caught on a branch behind the base ref"
    messages = [message for _, message in findings.items]
    assert {check for check, _ in findings.items} == {"append-only"}, findings.items
    assert any(victim.name in m and "was modified" in m for m in messages), messages
    assert any("was rewritten" in m for m in messages), messages


def test_deleted_record_on_a_branch_behind_the_base_ref_still_fails(tmp_path: Path):
    repo, records_dir = git_repo_with_two_evidence_commits(tmp_path)
    victim = sorted(records_dir.glob("*.md"))[0]
    victim.unlink()
    run_flow.rebuild_manifest(records_dir)

    findings = base_ref_findings(repo, "main")
    messages = [message for _, message in findings.items]
    assert any(victim.name in m and "was deleted" in m for m in messages), messages


def test_manifest_line_removal_is_caught(tmp_path: Path):
    """`flow/`'s stronger-than-`sim/` assertion: manifest lines are append-only.

    The record blob itself is untouched, so only the manifest comparison can
    see this. It is the piece of layer 2 that must survive sharing the
    implementation with the analog lint, which has no manifest of its own.
    """
    repo, records_dir = git_repo_with_two_evidence_commits(tmp_path)
    manifest = records_dir / "MANIFEST.sha256"
    kept = sorted(records_dir.glob("*.md"))[0]
    manifest.write_text("# test manifest\n", encoding="utf-8")

    findings = base_ref_findings(repo, "main")
    messages = [message for _, message in findings.items]
    assert any(kept.name in m and "was removed" in m for m in messages), messages


#: A manifest row that is neither a comment nor `<digest> <name>`: layer 1 reports it;
#: layer 2 reads past it for the entries the manifest does declare.
JUNK_ROW = "sha256:not-a-digest a-name.md trailing-field"


@pytest.mark.parametrize("where, base_ref", [("historical", "topic"), ("live", "main")])
def test_a_malformed_manifest_row_does_not_retire_the_historical_comparison(
    tmp_path: Path, where: str, base_ref: str
):
    """Both layers read the manifest through one parser and keep their own policies (issue
    #689). A malformed row is layer 1's to report; layer 2 still compares the valid entries
    around it, whether the row sits in the committed (historical) manifest or only in the
    working tree's. The valid entry this branch removed is a finding; the one it kept is not."""
    repo, records_dir = git_repo_with_two_evidence_commits(tmp_path)

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

    git("checkout", "-q", "-b", "topic", "main")  # both records, so two manifest entries
    kept, removed = sorted(records_dir.glob("*.md"))
    manifest = records_dir / "MANIFEST.sha256"
    if where == "historical":
        manifest.write_text(
            manifest.read_text(encoding="utf-8") + JUNK_ROW + "\n", encoding="utf-8"
        )
        git("commit", "-qam", "manifest: a malformed row is committed")
    live = [
        line
        for line in manifest.read_text(encoding="utf-8").splitlines()
        if removed.name not in line
    ]
    if where == "live":
        live.append(JUNK_ROW)
    manifest.write_text("\n".join(live) + "\n", encoding="utf-8")

    findings = base_ref_findings(repo, base_ref)
    assert [message for _, message in findings.items] == [
        f"flow/smoke-utmi_stub/records/MANIFEST.sha256: entry for {removed.name} present at "
        f"merge-base({base_ref}, HEAD) was removed -- manifest lines are appended, never deleted"
    ], f"the malformed row in the {where} manifest retired the comparison: {findings.items}"


def test_unresolvable_base_ref_fails_rather_than_skipping(tmp_path: Path):
    """Fail-closed: the half of this that used to evaporate into a clean exit."""
    repo, _ = git_repo_with_two_evidence_commits(tmp_path)

    findings = base_ref_findings(repo, "origin/nope")
    messages = [message for _, message in findings.items]
    assert any("not available in this checkout" in m for m in messages), messages
    assert any("cannot be skipped" in m for m in messages), messages

    findings = base_ref_findings(repo, "")
    assert any("no base ref" in m for _, m in findings.items), findings.items


def test_unresolvable_base_ref_is_reported_once_not_per_assertion(tmp_path: Path):
    """One cause, one finding -- the report must stay readable (and countable)."""
    repo, _ = git_repo_with_two_evidence_commits(tmp_path)
    findings = check_records.Findings()
    check_records.check_append_only_base_ref(
        repo / "flow",
        ["smoke-utmi_stub", "another-experiment", "a-third"],
        "origin/nope",
        findings,
        reads=check_records.FileReads(),
        repo_root=repo,
    )
    assert len(findings.items) == 1, findings.items


def test_a_flow_dir_outside_the_repo_is_a_finding_not_a_silent_pass(tmp_path: Path):
    """The same posture one level up: if the comparison cannot run, say so."""
    repo, _ = git_repo_with_two_evidence_commits(tmp_path)
    outside = tmp_path / "elsewhere" / "flow"
    outside.mkdir(parents=True)

    findings = check_records.Findings()
    status = check_records.check_append_only_base_ref(
        outside, ["smoke-utmi_stub"], "main", findings, reads=check_records.FileReads(), repo_root=repo
    )
    assert "not run" in status
    assert any("--no-git" in message for _, message in findings.items), findings.items


# --------------------------------------------------------------------------
# Condition 2 -- the live manifest is read once per lint (issue #726)
#
# Both layers of the append-only rule read the working tree's `MANIFEST.sha256`:
# layer 2 compares the merge base's entries against it, layer 1 reports its
# malformed rows and verifies its entries against the record digests. Both
# take the parse from the lint's one read of the file, so a manifest rewritten
# on disk mid-lint cannot satisfy one layer and betray the other.
# --------------------------------------------------------------------------
MANIFEST_REL = "flow/smoke-utmi_stub/records/MANIFEST.sha256"
REMOVED = (
    "present at merge-base(main, HEAD) was removed -- manifest lines are appended, "
    "never deleted"
)
MISSING = "MANIFEST.sha256 is missing -- records cannot be verified"


@pytest.fixture
def git_sandbox(phys_sandbox: Path) -> Path:
    """`phys_sandbox` committed to a throwaway git repo, on a branch at `main`'s tip.

    The repo root is the sandbox's parent, so the flow dir is `<root>/flow` and
    merge-base(`main`, HEAD) is the tip itself: layer 2 compares the working
    tree's two experiments against exactly what was committed.
    """
    if shutil.which("git") is None:
        pytest.skip("git is not available")
    repo = phys_sandbox.parent

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "test")
    git("add", "-A")
    git("commit", "-qm", "evidence: the committed stub and top records")
    git("checkout", "-q", "-b", "topic")
    return phys_sandbox


def run_git_lint(
    monkeypatch: pytest.MonkeyPatch, flow_dir: Path, *extra: str
) -> tuple[int, check_records.Findings]:
    """`main` over a sandbox committed to a git repo, layer 2 against that repo.

    `main` leaves `repo_root` at its default -- this repo -- so the forwarder
    names the sandbox's own. Everything else `main` hands down passes through
    untouched.
    """
    monkeypatch.setattr(
        check_records,
        "check_append_only_base_ref",
        functools.partial(
            check_records.check_append_only_base_ref, repo_root=flow_dir.resolve().parent
        ),
    )
    findings = check_records.Findings()
    code = check_records.main(["--flow-dir", str(flow_dir), *extra], findings=findings)
    return code, findings


def track_manifest_opens(
    monkeypatch: pytest.MonkeyPatch, after_first_open: dict[Path, bytes | None]
) -> list[Path]:
    """Log every read of each named manifest; after the first, swap in `after_first_open[path]`.

    A later read of the same manifest would get those bytes, so a layer that
    read the manifest for itself would be judged by bytes the first layer never
    saw. `None` tracks a manifest and leaves it alone. Returns the reads, one
    entry each, in order.
    """
    real_open = Path.open
    opens: list[Path] = []

    def open_then_swap(self: Path, *args, **kwargs):
        mode = args[0] if args else kwargs.get("mode", "r")
        if self not in after_first_open or any(flag in mode for flag in "wax+"):
            return real_open(self, *args, **kwargs)
        first = self not in opens
        opens.append(self)
        handle = real_open(self, *args, **kwargs)
        if first and after_first_open[self] is not None:
            swapped = self.with_name(self.name + ".swapped")
            swapped.write_bytes(after_first_open[self])
            os.replace(swapped, self)
        return handle

    monkeypatch.setattr(Path, "open", open_then_swap)
    return opens


def stub_manifest(sandbox: Path) -> Path:
    return sandbox / "smoke-utmi_stub" / "records" / "MANIFEST.sha256"


@pytest.fixture
def manifest_parses(monkeypatch: pytest.MonkeyPatch) -> Counter[str]:
    """Count calls to the shared parser by the manifest text it receives."""
    counts: Counter[str] = Counter()
    parse = check_records.ao.parse_manifest_text

    def counted_parse(text: str):
        counts[text] += 1
        return parse(text)

    monkeypatch.setattr(check_records.ao, "parse_manifest_text", counted_parse)
    return counts


def test_git_sandbox_is_clean_against_its_own_base(git_sandbox: Path, monkeypatch):
    """The fixture is a consistent committed tree: layer 2 is silent before any edit."""
    code, findings = run_git_lint(monkeypatch, git_sandbox, "--base-ref", "main")
    assert code == 0, findings.items


@pytest.mark.parametrize("history", ["removed", "rewritten"])
def test_live_manifest_is_read_once_per_lint(
    git_sandbox: Path, monkeypatch: pytest.MonkeyPatch, history: str, manifest_parses: Counter[str]
):
    """Both layers report from one read and one parse of each live manifest.

    The working tree's manifest has lost or rewritten an entry the merge base
    has, and gained a malformed row. Right after the lint's first read the
    committed manifest is put back, so a layer 1 that read for itself would
    have nothing to report: layer 2's history finding and layer 1's row and
    digest findings must all come from the first read.
    """
    manifest = stub_manifest(git_sandbox)
    victim = sorted(manifest.parent.glob("*.md"))[0]
    committed = manifest.read_bytes()
    lines = committed.decode("utf-8").splitlines()
    lines.insert(3, JUNK_ROW)
    at = next(i for i, line in enumerate(lines) if line.endswith(victim.name))
    stamped, on_disk = lines[at].split()[0], sha256_bytes(victim.read_bytes())
    assert stamped == on_disk, "fixture: the committed manifest must verify before the edit"
    restamped = sha256_bytes(b"rewritten")
    if history == "removed":
        del lines[at]
    else:
        lines[at] = f"{restamped}  {victim.name}"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")

    top = git_sandbox / "utmi-top" / "records" / "MANIFEST.sha256"
    top_committed = top.read_bytes()
    # Distinguish the second live manifest from its historical blob in the parser counts.
    top.write_bytes(b"# working tree\n" + top_committed)
    manifests = [manifest, top]
    live_texts = [path.read_text(encoding="utf-8") for path in manifests]
    base_texts = [blob.decode("utf-8") for blob in (committed, top_committed)]
    opens = track_manifest_opens(monkeypatch, {manifest: committed, top: top_committed})

    code, findings = run_git_lint(monkeypatch, git_sandbox, "--base-ref", "main")

    assert opens == manifests, f"the lint read a manifest {opens.count(manifest)} time(s)"
    assert manifest_parses == Counter(live_texts + base_texts)
    assert code == 1
    layer2, layer1 = {
        "removed": (
            f"{MANIFEST_REL}: entry for {victim.name} {REMOVED}",
            f"{victim.name} is on disk but absent from MANIFEST.sha256 -- "
            "every record must be registered when it is added",
        ),
        "rewritten": (
            f"{MANIFEST_REL}: entry for {victim.name} was rewritten ({stamped} -> {restamped}) "
            "-- a correction mints a new record",
            f"{victim.name} has been edited in place (manifest {restamped}, on disk {on_disk}) "
            "-- a correction mints a new record that names the old one in `supersedes`",
        ),
    }[history]
    assert findings.items == [
        ("append-only", layer2),
        ("append-only", f"MANIFEST.sha256:4: malformed entry {JUNK_ROW!r}"),
        ("append-only", layer1),
    ], findings.items


def test_each_live_manifest_is_read_once_in_the_disk_only_lint(
    phys_sandbox: Path, monkeypatch: pytest.MonkeyPatch, manifest_parses: Counter[str]
):
    """With `--no-git`, layer 1 reads and parses each live manifest once."""
    manifests = sorted(phys_sandbox.glob("*/records/MANIFEST.sha256"))
    assert len(manifests) == 2, "the sandbox must carry two experiments for this to mean anything"
    live_texts = [path.read_text(encoding="utf-8") for path in manifests]
    opens = track_manifest_opens(monkeypatch, dict.fromkeys(manifests, b""))

    code, findings = run_lint(phys_sandbox)

    assert code == 0, findings.items
    assert opens == manifests, f"a manifest was read {len(opens) - len(manifests)} extra time(s)"
    assert manifest_parses == Counter(live_texts)


def test_each_lint_reads_the_live_manifest_for_itself(
    git_sandbox: Path, monkeypatch: pytest.MonkeyPatch, manifest_parses: Counter[str]
):
    """The shared parse lives one lint: the next lint in the same process reads again."""
    manifest = stub_manifest(git_sandbox)
    committed = manifest.read_bytes()
    committed_texts = [
        path.read_text(encoding="utf-8") for path in git_sandbox.glob("*/records/MANIFEST.sha256")
    ]
    row = len(committed.decode("utf-8").splitlines()) + 1
    manifest.write_bytes(committed + JUNK_ROW.encode("utf-8") + b"\n")
    opens = track_manifest_opens(monkeypatch, {manifest: None})

    code, findings = run_git_lint(monkeypatch, git_sandbox, "--base-ref", "main")
    assert code == 1
    assert findings.items == [
        ("append-only", f"MANIFEST.sha256:{row}: malformed entry {JUNK_ROW!r}")
    ], findings.items
    assert opens == [manifest]

    manifest.write_bytes(committed)
    manifest_parses.clear()
    code, findings = run_git_lint(monkeypatch, git_sandbox, "--base-ref", "main")

    assert code == 0, findings.items
    assert opens == [manifest, manifest]
    # The restored working tree matches the base, so each text is parsed twice.
    assert manifest_parses == Counter(committed_texts * 2)


@pytest.mark.parametrize("manifest_state", ["absent", "symlink-loop"])
@pytest.mark.parametrize("use_git", [True, False], ids=["base-ref", "no-git"])
def test_missing_live_manifest_diagnostics(
    git_sandbox: Path, monkeypatch: pytest.MonkeyPatch, manifest_state: str, use_git: bool
):
    """Both modes report a missing manifest. Git also reports each historical entry."""
    manifest = stub_manifest(git_sandbox)
    entries = sorted(
        line.split()[1]
        for line in manifest.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    )
    manifest.unlink()
    if manifest_state == "symlink-loop":
        manifest.symlink_to(manifest.name)
    opens = track_manifest_opens(monkeypatch, {manifest: None})

    expected = []
    if use_git:
        code, findings = run_git_lint(monkeypatch, git_sandbox, "--base-ref", "main")
        expected = [f"{MANIFEST_REL}: entry for {name} {REMOVED}" for name in entries]
    else:
        code, findings = run_lint(git_sandbox)

    assert code == 1
    assert len(opens) <= 1, "a missing manifest, too, is attempted at most once"
    assert findings_msg(findings, "append-only") == expected + [MISSING], findings.items


def test_a_records_dir_that_became_a_file_still_reports_both_layers(
    git_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """`records/` replaced by a regular file: reading the manifest raises
    NotADirectoryError, which is a missing manifest, not a crash -- the merge-base
    removals and the records-directory finding both reach the report."""
    records = git_sandbox / "smoke-utmi_stub" / "records"
    manifest = stub_manifest(git_sandbox)
    entries = sorted(
        line.split()[1]
        for line in manifest.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    )
    shutil.rmtree(records)
    records.write_text("not a directory\n", encoding="utf-8")

    code, findings = run_git_lint(
        monkeypatch, git_sandbox, "--base-ref", "main", "--experiment", "smoke-utmi_stub"
    )

    assert code == 1
    messages = [msg for _, msg in findings.items]
    for name in entries:
        assert f"{MANIFEST_REL}: entry for {name} {REMOVED}" in messages
    assert any("was deleted (D) relative to main" in msg for msg in messages), messages
    assert any(
        msg.endswith("smoke-utmi_stub/records does not exist -- there is no evidence to lint")
        for msg in messages
    ), messages


def track_linted_experiments(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Log every experiment `main` hands to `lint_experiment`, in order."""
    real_lint = check_records.lint_experiment
    linted: list[str] = []

    def tracking_lint(flow_dir, experiment, *args, **kwargs):
        linted.append(experiment)
        return real_lint(flow_dir, experiment, *args, **kwargs)

    monkeypatch.setattr(check_records, "lint_experiment", tracking_lint)
    return linted


def test_a_records_dir_that_appears_after_its_failed_check_stops_the_lint(
    git_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """One observation decides whether an experiment could be linted: the scan's.

    `records/` answers absent to the scan's check and present to any later one.
    The lint must stop at the missing-directory finding, not go on to scan the
    next experiment as though the first had been judged (issue #812).
    """
    stub_records = git_sandbox.resolve() / "smoke-utmi_stub" / "records"
    real_is_dir = Path.is_dir
    answers: list[bool] = []

    def absent_at_its_first_check(self: Path) -> bool:
        present = real_is_dir(self)
        if self == stub_records:
            answers.append(present)
            return present and len(answers) > 1
        return present

    monkeypatch.setattr(Path, "is_dir", absent_at_its_first_check)
    linted = track_linted_experiments(monkeypatch)

    code, findings = run_git_lint(
        monkeypatch,
        git_sandbox,
        "--base-ref",
        "main",
        "--experiment",
        "smoke-utmi_stub",
        "--experiment",
        "utmi-top",
    )

    assert code == 1
    assert findings_msg(findings, "records") == [
        f"{stub_records} does not exist -- there is no evidence to lint"
    ]
    assert linted == ["smoke-utmi_stub"], "the experiment after the missing one was scanned"
    assert answers and all(answers), answers


def test_an_existing_empty_records_dir_is_scanned_and_reported_as_empty(
    phys_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """An empty `records/` is a directory the scan found nothing in, not one it
    could not open: the lint goes on, and the finding reaches the regular report
    (issue #812)."""
    records = phys_sandbox.resolve() / "smoke-utmi_stub" / "records"
    shutil.rmtree(records)
    records.mkdir()
    linted = track_linted_experiments(monkeypatch)

    code, findings = run_lint(
        phys_sandbox, "--experiment", "smoke-utmi_stub", "--experiment", "utmi-top"
    )

    assert code == 1
    assert findings_msg(findings, "records") == [f"{records} contains no records"]
    assert linted == ["smoke-utmi_stub", "utmi-top"]


def test_an_unresolvable_base_ref_is_a_finding_and_the_disk_check_still_runs(
    git_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """The merge-base failure keeps its shape through `main`: one finding, layer 1
    still runs, and the manifest is still read once."""
    manifest = stub_manifest(git_sandbox)
    committed = manifest.read_bytes()
    row = len(committed.decode("utf-8").splitlines()) + 1
    manifest.write_bytes(committed + JUNK_ROW.encode("utf-8") + b"\n")
    opens = track_manifest_opens(monkeypatch, {manifest: None})

    code, findings = run_git_lint(monkeypatch, git_sandbox, "--base-ref", "origin/nope")

    assert code == 1
    assert findings.items == [
        (
            "append-only",
            "base ref 'origin/nope' is not available in this checkout (fetch full history); "
            "the required check cannot be skipped",
        ),
        ("append-only", f"MANIFEST.sha256:{row}: malformed entry {JUNK_ROW!r}"),
    ], findings.items
    assert opens == [manifest]


# --------------------------------------------------------------------------
# Condition 3 -- a corner subset with no stated justification
# --------------------------------------------------------------------------
def test_corner_subset_without_justification_fails(sandbox: Path):
    records_dir = sandbox / "smoke-utmi_stub" / "records"
    committed = json.loads((sandbox / "corners.json").read_text())["committed"]
    subset = committed[:3]

    for record in sorted(records_dir.glob("*.md")):
        meta = read_meta(record)
        if meta["corner"] not in subset:
            record.unlink()
            continue
        meta["corner_matrix"]["run"] = subset
        meta["corner_matrix"]["subset_justification"] = None
        write_meta(record, meta)
    run_flow.rebuild_manifest(records_dir)

    code, findings = run_lint(sandbox)
    assert code == 1
    assert "corner-matrix" in checks_in(findings), findings.items
    assert any(
        "subset_justification is empty" in message for _, message in findings.items
    ), findings.items


def test_corner_subset_with_justification_passes(sandbox: Path):
    records_dir = sandbox / "smoke-utmi_stub" / "records"
    committed = json.loads((sandbox / "corners.json").read_text())["committed"]
    subset = committed[:3]

    for record in sorted(records_dir.glob("*.md")):
        meta = read_meta(record)
        if meta["corner"] not in subset:
            record.unlink()
            continue
        meta["corner_matrix"]["run"] = subset
        meta["corner_matrix"]["subset_justification"] = (
            "Bisecting a P&R regression; only the three corners that reproduce it "
            "were rebuilt. Not signoff evidence."
        )
        write_meta(record, meta)
    run_flow.rebuild_manifest(records_dir)

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items


def test_corner_matrix_disagreeing_with_corners_json_fails(sandbox: Path):
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    meta["corner_matrix"]["committed"] = ["tt_025C_1v80"]
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "corner-matrix" in checks_in(findings), findings.items


# --------------------------------------------------------------------------
# Freshness
#
# Rule 4 is asked of every standing record of an experiment that can still be
# re-run. `smoke-utmi_stub` cannot be: its driver was retired in #1013, the
# experiment is in `check_records.FROZEN_EXPERIMENTS`, and its records stand as
# minted. The `utmi-top` records in `synth_sandbox` are the live contrast.
# --------------------------------------------------------------------------
def test_the_freeze_names_the_retired_drivers_experiment_and_nothing_else():
    """An exemption from rule 4 is widened only by editing this, in review."""
    assert check_records.FROZEN_EXPERIMENTS == frozenset({"smoke-utmi_stub"})
    assert (FLOW_DIR / "smoke-utmi_stub" / "records").is_dir()


def test_a_standing_stub_record_with_a_stale_input_hash_is_not_asked_freshness(sandbox: Path):
    target = standing_record(sandbox)
    meta = read_meta(target)
    assert meta["experiment"] == "smoke-utmi_stub"
    assert meta["provenance"]["inputs"], "record carries no provenance inputs"
    meta["provenance"]["inputs"][0]["content_hash"] = "sha256:" + "0" * 64
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 0, findings.items


def test_a_standing_stub_record_citing_a_vanished_file_is_not_asked_freshness(sandbox: Path):
    target = standing_record(sandbox)
    meta = read_meta(target)
    meta["provenance"]["inputs"].append(
        {"path": "rtl/does_not_exist.v", "content_hash": "sha256:" + "1" * 64}
    )
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 0, findings.items


def test_a_standing_stub_record_with_a_malformed_input_entry_is_not_asked_freshness(sandbox: Path):
    target = standing_record(sandbox)
    meta = read_meta(target)
    meta["provenance"]["inputs"].append({"path": "rtl/usb_rx_cdc.v"})
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 0, findings.items


def test_a_frozen_records_citations_are_never_read(sandbox: Path, monkeypatch: pytest.MonkeyPatch):
    """The freeze acts before any read: nothing is opened on a frozen record's account."""
    cited = [
        FLOW_DIR / e["path"].removeprefix("flow/")
        for e in read_meta(standing_record(sandbox))["provenance"]["inputs"]
        if e["path"].startswith("flow/")
    ]
    assert cited, "the stub record cites no flow document"
    opens = count_opens(monkeypatch, *cited)

    assert run_lint(sandbox)[0] == 0

    assert opens == []


def test_a_standing_record_of_a_live_experiment_goes_stale_on_a_changed_input(synth_sandbox: Path):
    def stale(meta):
        meta["provenance"]["inputs"][0]["content_hash"] = "sha256:" + "0" * 64

    findings = mutate_synth(synth_sandbox, stale)
    assert any("is stale" in message for message in findings_msg(findings, "freshness")), findings.items


def test_a_standing_record_of_a_live_experiment_citing_a_vanished_file_fails(synth_sandbox: Path):
    def vanished(meta):
        meta["provenance"]["inputs"].append(
            {"path": "rtl/does_not_exist.v", "content_hash": "sha256:" + "1" * 64}
        )

    findings = mutate_synth(synth_sandbox, vanished)
    assert any(
        "rtl/does_not_exist.v no longer exists" in message
        for message in findings_msg(findings, "freshness")
    ), findings.items


def test_a_standing_record_of_a_live_experiment_with_a_malformed_input_entry_fails(
    synth_sandbox: Path,
):
    def malformed(meta):
        meta["provenance"]["inputs"].append({"path": "rtl/usb_rx_cdc.v"})

    findings = mutate_synth(synth_sandbox, malformed)
    assert any(
        "must carry `path` and `content_hash`" in message
        for message in findings_msg(findings, "freshness")
    ), findings.items


def test_superseded_record_is_exempt_from_freshness(synth_sandbox: Path):
    """A superseded record of a live experiment is not retro-failed when an input changes.

    A re-run after a deliberate request change mints a new record naming the
    old one in `supersedes`. The superseded record is append-only evidence of
    what the flow reported *before* that change, so freshness must skip it.
    The freeze is no stand-in for this: the record's experiment is live.
    """
    target = superseded_synth_record(synth_sandbox)
    assert read_meta(target)["experiment"] not in check_records.FROZEN_EXPERIMENTS
    meta = read_meta(target)
    assert meta["provenance"]["inputs"], "record carries no provenance inputs"
    meta["provenance"]["inputs"][0]["content_hash"] = "sha256:" + "0" * 64
    _, findings = edit_and_lint(synth_sandbox, target, meta)
    assert findings.items == []


# --------------------------------------------------------------------------
# The power/ground half of LVS (issue #59)
# --------------------------------------------------------------------------
def pdn_record(sandbox: Path) -> Path:
    """A standing record whose place-and-route run generated a real PDN."""
    records = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))
    superseded = check_records.superseded_record_ids([read_meta(p) for p in records])
    for path in records:
        if path.stem in superseded:
            continue
        meta = read_meta(path)
        if (meta.get("stages", {}).get("place_and_route", {}).get("power") or {}).get("pdn"):
            return path
    raise AssertionError("fixture has no standing record that reports a generated PDN")


def test_power_connectivity_mismatch_fails(sandbox: Path):
    target = pdn_record(sandbox)
    meta = read_meta(target)
    meta["stages"]["lvs"]["power_connectivity"].update(
        {"status": "mismatch", "finding_count": 3}
    )
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "power-connectivity" in checks_in(findings), findings.items


def test_pdn_record_without_power_verdict_fails(sandbox: Path):
    """A signal-only LVS `match` may never stand in for a power verdict."""
    target = pdn_record(sandbox)
    meta = read_meta(target)
    del meta["stages"]["lvs"]["power_connectivity"]
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "power-connectivity" in checks_in(findings), findings.items


def test_unverified_power_connectivity_must_carry_a_note(sandbox: Path):
    target = pdn_record(sandbox)
    meta = read_meta(target)
    meta["stages"]["lvs"]["power_connectivity"].update(
        {"status": "unreported", "note": "   "}
    )
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "power-connectivity" in checks_in(findings), findings.items


def test_standing_record_missing_power_echo_fails(sandbox: Path):
    """A standing record with no `power` echo at all must not escape the gate.

    `stages.place_and_route.power.pdn` is deliberately absent from
    `REQUIRED_FIELDS` so records that predate the `power` block are not
    retro-failed (issue #59's follow-up, issue #67). But that exemption must
    be scoped to records some other record `supersedes` -- a *standing*
    record that simply omits the echo cannot say whether it generated a PDN,
    and must fail rather than take the same silent-skip path a genuine
    pre-`power`-block vintage record takes.
    """
    target = pdn_record(sandbox)
    meta = read_meta(target)
    del meta["stages"]["place_and_route"]["power"]
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "power-connectivity" in checks_in(findings), findings.items


def test_standing_record_with_null_power_echo_reports_malformed_echo(sandbox: Path):
    target = pdn_record(sandbox)
    meta = read_meta(target)
    meta["stages"]["place_and_route"]["power"] = None

    code, findings = edit_and_lint(sandbox, target, meta)

    assert code == 1
    assert findings.items == [
        ("power-connectivity", f"{target.name}: stages.place_and_route.power must be an object")
    ]


@pytest.mark.parametrize("null_echo", [False, True], ids=["missing", "null"])
def test_superseded_record_with_missing_or_null_power_echo_stays_exempt(
    sandbox: Path, null_echo: bool,
):
    """A superseded record keeps the power check's vintage exemption.

    Committed evidence includes superseded records from before
    `request-par-utmi_stub.json` grew its `power` block. A recorded null also
    stays exempt when the tool omitted the echo.
    """
    records = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))
    metas = {p.stem: read_meta(p) for p in records}
    superseded_ids = check_records.superseded_record_ids(list(metas.values()))
    target = next(
        (p for p in records if p.stem in superseded_ids
         and "power" not in metas[p.stem].get("stages", {}).get("place_and_route", {})),
        None,
    )
    assert target is not None, (
        "fixture has no superseded record that already lacks `power` -- "
        "this test needs one to demonstrate the exemption without fabricating it"
    )

    if null_echo:
        meta = metas[target.stem]
        meta["stages"]["place_and_route"]["power"] = None
        code, findings = edit_and_lint(sandbox, target, meta)
    else:
        code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    assert "power-connectivity" not in checks_in(findings), findings.items


def test_par_request_must_declare_a_power_block(sandbox: Path):
    """Without `power`, `klt place-and-route` emits no PDN at all (issue #59)."""
    request = sandbox / "request-par-utmi_stub.json"
    doc = json.loads(request.read_text(encoding="utf-8"))
    del doc["power"]
    request.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

    code, findings = run_lint(sandbox)
    assert code == 1
    assert "request" in checks_in(findings), findings.items
    assert any(
        "power.straps" in message for _, message in findings.items
    ), findings.items


def test_lvs_request_must_declare_expected_supply_nets(sandbox: Path):
    """Without `expected_nets` the power check is only self-consistency.

    Every instance agreeing on the *wrong* net passes a relative check --
    which is how the pre-#59 evidence corresponded `VGND` to `TXREADY` and
    still reported `match`.
    """
    request = sandbox / "request-lvs-utmi_stub.json"
    doc = json.loads(request.read_text(encoding="utf-8"))
    del doc["options"]["power_connectivity"]["expected_nets"]
    request.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

    code, findings = run_lint(sandbox)
    assert code == 1
    assert "request" in checks_in(findings), findings.items
    assert any(
        "options.power_connectivity.expected_nets" in message
        for _, message in findings.items
    ), findings.items


def test_unresolved_expected_power_pin_fails(sandbox: Path):
    """A declared pin the check never resolved is not a clean verdict.

    `klt lvs` emits no finding for it, so without gating on
    `unchecked_expected_pins` it reads exactly like a pin that was checked and
    found correct (klayout-tools#1978).
    """
    target = pdn_record(sandbox)
    meta = read_meta(target)
    meta["stages"]["lvs"]["power_connectivity"]["unchecked_expected_pins"] = ["VPWR"]
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "power-connectivity" in checks_in(findings), findings.items


# --------------------------------------------------------------------------
# The timing gate
# --------------------------------------------------------------------------
def test_negative_wns_without_waiver_fails(sandbox: Path):
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    meta["timing"].update(
        {
            "worst_slack_ns": -0.42,
            "total_negative_slack_ns": -7.9,
            "verdict": "fail",
            "waiver": None,
            "note": "Negative setup WNS at this corner.",
        }
    )
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "timing-gate" in checks_in(findings), findings.items


@pytest.mark.parametrize("verdict", ["pass", "fail", "unconstrained", "waived"])
def test_a_non_null_waiver_is_refused_under_any_verdict(sandbox: Path, verdict):
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    meta["timing"].update(
        {
            "verdict": verdict,
            "waiver": {"reason": "known", "author": "test", "date": "2026-09-15"},
        }
    )
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    messages = [m for check, m in findings.items if check == "timing-gate"]
    assert any("timing.waiver must be null" in m for m in messages), findings.items


def test_driver_and_lint_share_the_timing_rules(sandbox: Path):
    """One rule for both entry points: what the driver refuses, the lint rejects.

    A non-negative WNS over a negative TNS is not a pass, in
    `run_flow.evaluate_timing` and in a record that claims otherwise.
    """
    diagnostic = "TNS is negative (-0.25)"
    verdict, note = run_flow.evaluate_timing(0.0, -0.25)
    assert verdict == "fail", note
    assert diagnostic in note
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    meta["timing"].update(
        {
            "worst_slack_ns": 0.0,
            "total_negative_slack_ns": -0.25,
            "verdict": "pass",
            "waiver": None,
            "note": note,
        }
    )
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    messages = [m for check, m in findings.items if check == "timing-gate"]
    assert any(diagnostic in m for m in messages), findings.items


def test_calling_the_unconstrained_sentinel_a_pass_fails(sandbox: Path):
    """The trap this gate exists for: 1e+39 is positive, and is not a margin."""
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    assert check_records.is_sentinel(meta["timing"]["worst_slack_ns"])
    meta["timing"]["verdict"] = "pass"
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "timing-gate" in checks_in(findings), findings.items
    assert any(
        "has not closed timing" in message or "false claim" in message
        for _, message in findings.items
    ), findings.items


def test_unconstrained_verdict_requires_a_note(sandbox: Path):
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    meta["timing"]["note"] = "   "
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "timing-gate" in checks_in(findings), findings.items


# --------------------------------------------------------------------------
# DRC deck pinning
# --------------------------------------------------------------------------
def test_deck_hash_drift_fails(sandbox: Path):
    """A deck upgrade invalidates the committed gap enumeration, loudly."""
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    meta["stages"]["drc"]["deck"]["content_hash"] = "sha256:" + "f" * 64
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "drc-deck" in checks_in(findings), findings.items


def test_dropping_a_coverage_gap_from_a_record_fails(sandbox: Path):
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    meta["stages"]["drc"]["deck"]["known_coverage_gaps"] = meta["stages"]["drc"]["deck"][
        "known_coverage_gaps"
    ][:2]
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "drc-deck" in checks_in(findings), findings.items
    assert any("omits gap" in message for _, message in findings.items), findings.items


def test_clean_verdict_with_violations_fails(sandbox: Path):
    target = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))[0]
    meta = read_meta(target)
    meta["stages"]["drc"]["violation_count"] = 3
    code, findings = edit_and_lint(sandbox, target, meta)
    assert code == 1
    assert "drc-deck" in checks_in(findings), findings.items


# --------------------------------------------------------------------------
# Committed request documents
# --------------------------------------------------------------------------
def test_malformed_request_document_fails(sandbox: Path):
    (sandbox / "request-drc-utmi_stub.json").write_text("{not json", encoding="utf-8")
    code, findings = run_lint(sandbox)
    assert code == 1
    assert "request" in checks_in(findings), findings.items


def test_request_missing_a_required_field_fails(sandbox: Path):
    path = sandbox / "request-par-utmi_stub.json"
    doc = json.loads(path.read_text())
    del doc["seed"]
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")

    code, findings = run_lint(sandbox)
    assert code == 1
    assert "request" in checks_in(findings), findings.items


def test_request_naming_an_uncommitted_corner_fails(sandbox: Path):
    path = sandbox / "request-sta-utmi_stub.json"
    doc = json.loads(path.read_text())
    doc["pdk"]["corner"] = "ss_n40C_1v28"
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")

    code, findings = run_lint(sandbox)
    assert code == 1
    assert "request" in checks_in(findings), findings.items


def test_corner_matrix_check_covers_every_schema_request():
    expected = [
        "request-synth-utmi_stub.json",
        "request-par-utmi_stub.json",
        "request-sta-utmi_stub.json",
        "request-synth-usb_utmi_top.json",
        "request-par-usb_utmi_top.json",
        "request-sta-usb_utmi_top.json",
        "request-sta-clk_144-usb_utmi_top.json",
        "request-sta-clk_utmi-usb_utmi_top.json",
        "request-sta-cdc-usb_utmi_top.json",
        "request-sta-sdf-usb_utmi_top.json",
    ]
    assert check_records.corner_request_names() == expected


def test_corner_matrix_check_picks_up_new_schema_entry_without_second_registration(
    sandbox: Path, monkeypatch
):
    name = "request-sta-new-usb_utmi_top.json"
    monkeypatch.setitem(
        check_records.EXPERIMENT_REQUEST_REQUIREMENTS["utmi-top"], name, ("schema", "pdk.corner")
    )
    (sandbox / name).write_text(
        json.dumps({"schema": "x", "pdk": {"corner": "ss_n40C_1v28"}}), encoding="utf-8"
    )
    findings = check_records.Findings()
    corners = json.loads((sandbox / "corners.json").read_text())
    documents = check_records.load_requests(
        sandbox, check_records.corner_request_names(), check_records.FileReads()
    )
    check_records.check_corner_requests_agree(documents, corners, findings)
    assert any(name in msg for _, msg in findings.items), findings.items


def test_corner_matrix_check_covers_real_top_request_in_smoke_only_run(sandbox: Path):
    name = "request-sta-usb_utmi_top.json"
    doc = json.loads((FLOW_DIR / name).read_text())
    doc["pdk"]["corner"] = "ss_n40C_1v28"
    (sandbox / name).write_text(json.dumps(doc), encoding="utf-8")
    code, findings = run_lint(sandbox, "--experiment", "smoke-utmi_stub")
    assert code == 1
    assert any(name in msg and "corner" in msg for _, msg in findings.items), findings.items


def count_request_opens(monkeypatch, flow_dir: Path) -> list[str]:
    """Wrap `Path.open` so a test sees every successful open of a template under `flow_dir`.

    A sandbox's records cite the repository's own templates, which are read
    where they live, so opens of any other directory are not counted.
    Install it after `serve_flow_documents`, so it wraps that server and the
    opens it answers from memory are counted too.
    """
    root = flow_dir.resolve()
    opened: list[str] = []
    real_open = Path.open

    def counting_open(self: Path, *args, **kwargs):
        handle = real_open(self, *args, **kwargs)
        if self.parent == root and self.name.startswith("request-"):
            opened.append(self.name)
        return handle

    monkeypatch.setattr(Path, "open", counting_open)
    return opened


def test_each_request_document_is_read_once_per_lint(sandbox: Path, monkeypatch):
    """The schema pass and the corner pass read one parsed object, not two.

    Three stub templates are named by both smoke's schema table and the
    corner list, so each used to be decoded twice; the real-top STA template
    is copied in so the corner-only path is covered too. Every present
    request is opened, and so decoded, exactly once.
    """
    name = "request-sta-usb_utmi_top.json"
    shutil.copy2(FLOW_DIR / name, sandbox / name)
    opened = count_request_opens(monkeypatch, sandbox)

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    present = sorted(p.name for p in sandbox.glob("request-*.json"))
    assert len(present) == 7
    assert sorted(opened) == present, opened


@pytest.mark.parametrize(
    "text, expected",
    [
        ("[]", "top level must be a JSON object"),
        ("null", "top level must be a JSON object"),
        ('{"pdk": null}', "missing required field `pdk.corner`"),
        ('{"pdk": []}', "missing required field `pdk.corner`"),
    ],
)
def test_malformed_active_request_is_a_finding_not_a_crash(
    sandbox: Path, text: str, expected: str
):
    """The corner pass judges the same object the schema pass judged.

    A request whose root or `pdk` block is not an object used to pass the
    schema pass -- which recorded its findings -- and then abort the lint
    with an uncaught `AttributeError` before any of them was printed.
    """
    name = "request-sta-utmi_stub.json"
    (sandbox / name).write_text(text, encoding="utf-8")

    code, findings = run_lint(sandbox)
    assert code == 1
    assert any(
        check == "request" and name in msg and expected in msg
        for check, msg in findings.items
    ), findings.items


def test_request_whose_corner_is_not_a_string_is_a_finding_not_a_crash(sandbox: Path):
    """`pdk.corner` is looked up in a set of names; an unhashable value there
    used to raise `TypeError` from the corner pass instead of being reported."""
    name = "request-sta-utmi_stub.json"
    doc = json.loads((sandbox / name).read_text(encoding="utf-8"))
    doc["pdk"]["corner"] = ["tt_025C_1v80"]
    (sandbox / name).write_text(json.dumps(doc, indent=2), encoding="utf-8")

    code, findings = run_lint(sandbox)
    assert code == 1
    assert any(
        check == "request" and name in msg and "committed matrix" in msg
        for check, msg in findings.items
    ), findings.items


@pytest.mark.parametrize("text", ["[]", "null", '{"pdk": null}', '{"pdk": []}', "{not json"])
def test_malformed_inactive_template_does_not_break_a_scoped_lint(sandbox: Path, text: str):
    """Shape is the owning experiment's schema pass to judge.

    In a smoke-only run the real-top templates are read for the corner and
    library comparison alone; one with nothing to compare is skipped, the
    same as one that is not valid JSON, rather than taking the lint down.
    """
    name = "request-sta-usb_utmi_top.json"
    (sandbox / name).write_text(text, encoding="utf-8")

    code, findings = run_lint(sandbox, "--experiment", "smoke-utmi_stub")
    assert code == 0, findings.items


def test_unvalidated_stray_request_file_fails(sandbox: Path):
    (sandbox / "request-mystery-stage.json").write_text("{}", encoding="utf-8")
    code, findings = run_lint(sandbox)
    assert code == 1
    assert "request" in checks_in(findings), findings.items


# --------------------------------------------------------------------------
# The pure timing classifier in run_flow.py
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "wns,tns,expected",
    [
        (1.5, 0.0, "pass"),
        (0.0, 0.0, "pass"),
        (-0.001, -0.001, "fail"),
        (-2.0, -40.0, "fail"),
        (1e39, 0.0, "unconstrained"),
        (None, None, "fail"),
        # the gate needs WNS >= 0 AND TNS >= 0
        (0.0, -0.25, "fail"),
        (0.5, -3.0, "fail"),
    ],
)
def test_evaluate_timing(wns, tns, expected):
    verdict, note = run_flow.evaluate_timing(wns, tns)
    assert verdict == expected
    assert note.strip()


def test_sentinel_detection_boundaries():
    assert check_records.is_sentinel(1e39)
    assert check_records.is_sentinel(-1e39)
    assert not check_records.is_sentinel(1e29)
    assert not check_records.is_sentinel(0)
    assert not check_records.is_sentinel(-3.2)
    assert not check_records.is_sentinel("1e39")


# --------------------------------------------------------------------------
# Record shape invariants that are easy to regress
# --------------------------------------------------------------------------
def test_every_committed_record_declares_it_anchors_no_design_claim():
    for record in real_record_paths():
        meta = read_meta(record)
        assert meta["design"]["anchors_design_claim"] is False, record.name


def test_one_record_per_committed_corner():
    committed = json.loads((FLOW_DIR / "corners.json").read_text())["committed"]
    corners = {read_meta(r)["corner"] for r in real_record_paths()}
    assert set(committed) <= corners, f"no record for {set(committed) - corners}"


def test_record_ids_are_unique():
    ids = [read_meta(r)["record_id"] for r in real_record_paths()]
    assert len(ids) == len(set(ids))


def test_record_meta_round_trips_as_json():
    for record in real_record_paths():
        meta = read_meta(record)
        assert json.loads(json.dumps(meta)) == copy.deepcopy(meta)


# --------------------------------------------------------------------------
# Issue #692: a record-meta block whose JSON root is not an object
#
# `[]`, `null`, a string, a number and a boolean all parse, so without a
# root-shape guard at the decode site they flowed into the record checks,
# which index into them -- and the lint died with a traceback after the
# earlier passes had already recorded their findings, before the report
# printed. `null` was worse: it took the `meta is None` skip and the record
# passed unexamined. Each shape must be a `record-meta` finding like any
# other malformed block.
# --------------------------------------------------------------------------
NON_OBJECT_ROOTS = [
    ("[]", "list"),
    ("null", "NoneType"),
    ('"text"', "str"),
    ("1", "int"),
    ("true", "bool"),
]
ROOT_SHAPES = ["array", "null", "string", "number", "boolean"]


@pytest.mark.parametrize(("payload", "python_type"), NON_OBJECT_ROOTS, ids=ROOT_SHAPES)
def test_record_meta_root_that_is_not_an_object_is_a_finding(
    sandbox: Path, payload: str, python_type: str
):
    """One `record-meta` finding naming the record, and nothing else: the
    manifest is re-stamped so the append-only check stays quiet and a
    stray finding from another check -- or a crash inside one -- shows."""
    target = first_record(sandbox)
    write_meta(target, payload)
    run_flow.rebuild_manifest(target.parent)

    code, findings = run_lint(sandbox)

    assert code == 1
    assert findings.items == [
        ("record-meta", f"{target.name}: record-meta must be a JSON object, not {python_type}")
    ]


@pytest.mark.parametrize(("payload", "python_type"), NON_OBJECT_ROOTS, ids=ROOT_SHAPES)
def test_record_meta_root_that_is_not_an_object_exits_1_without_a_traceback(
    sandbox: Path, payload: str, python_type: str
):
    """The CLI: exit 1 for the finding, the report on stdout, nothing on stderr."""
    target = first_record(sandbox)
    write_meta(target, payload)
    run_flow.rebuild_manifest(target.parent)

    result = run_cli(sandbox)

    assert result.returncode == 1, result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    assert "FAIL -- 1 finding(s):" in result.stdout, result.stdout
    expected = f"[record-meta]  {target.name}: record-meta must be a JSON object, not {python_type}"
    assert expected in result.stdout, result.stdout


@pytest.mark.parametrize(("content", "finding"), [
    ("no block at all\n", "no `<!-- record-meta ... -->` block"),
    ("<!-- record-meta\n{}\n", "unterminated `<!-- record-meta` block"),
    ("<!-- record-meta\n[]\n-->\n", "record-meta must be a JSON object, not list"),
    ("<!-- record-meta\nnull\n-->\n", "record-meta must be a JSON object, not NoneType"),
], ids=["no-block", "unterminated", "array", "null"])
def test_malformed_record_meta_is_one_finding_and_none(tmp_path: Path, content: str, finding: str):
    """Each malformed shape is reported once, at the decode site, and nothing is returned."""
    path = tmp_path / "cited.md"
    findings = check_records.Findings()

    assert check_records.extract_record_meta(content, path, findings) is None
    assert findings.items == [("record-meta", f"{path.name}: {finding}")]


def test_invalid_json_record_meta_keeps_its_finding(tmp_path: Path):
    path = tmp_path / "cited.md"
    findings = check_records.Findings()

    assert check_records.extract_record_meta("<!-- record-meta\n{not json}\n-->\n", path, findings) is None
    [(check, message)] = findings.items
    assert check == "record-meta"
    assert message.startswith(f"{path.name}: record-meta is not valid JSON: ")


def test_empty_object_record_meta_stays_on_the_field_validation_path(sandbox: Path):
    """`{}` is a well-formed root: the field checks own it, not the root-shape guard."""
    target = standing_record(sandbox)
    code, findings = edit_and_lint(sandbox, target, {})

    assert code == 1
    assert "record-meta" not in checks_in(findings), findings.items
    assert "required-field" in checks_in(findings), findings.items


# --------------------------------------------------------------------------
# Issue #701: a scalar record-meta field of the wrong JSON type
#
# #692 guards the block's root, and the nested-container pass of #693 is
# deliberately not extended to leaf types. The scalar leaves between them
# reached the checks unchecked: `record_kind` was hashed by a set-membership
# test (`check_required_fields`) and, when truthy, by the duplicate-tip key
# (`find_chain_anomalies`, which runs before the per-record loop);
# `corner_matrix.committed` was sorted. A list or an object in either place
# killed the lint with a traceback before the report printed. Each is now one
# finding naming the record and the field, and the rest of the report still
# prints.
# --------------------------------------------------------------------------
WRONG_TYPED_KINDS = [
    ([], "empty-list"),
    ({}, "empty-object"),
    (["physical"], "list"),
    ({"kind": "physical"}, "object"),
    (5, "number"),
    (True, "boolean"),
    (None, "null"),
]


def findings_naming(findings: check_records.Findings, field: str) -> list[tuple[str, str]]:
    """The findings whose message names `field`. A record that stays in play can
    draw cascade findings from other checks; the one under test is isolated by
    the field it names."""
    return [item for item in findings.items if field in item[1]]


@pytest.mark.parametrize(
    "value", [v for v, _ in WRONG_TYPED_KINDS], ids=[i for _, i in WRONG_TYPED_KINDS]
)
def test_record_kind_that_is_not_a_string_is_one_finding(sandbox: Path, value):
    target = standing_record(sandbox)
    meta = read_meta(target)
    assert "record_kind" not in meta, "fixture record is expected to be a full-flow one"
    meta["record_kind"] = value

    code, findings = edit_and_lint(sandbox, target, meta)

    assert code == 1
    assert findings_naming(findings, "record_kind") == [
        ("required-field", f"{target.name}: record_kind must be a string, got {value!r}")
    ]


@pytest.mark.parametrize(
    "value", [[], {}, ["physical"]], ids=["empty-list", "empty-object", "list"]
)
def test_wrong_typed_record_kind_on_a_physical_record_exits_1_without_a_traceback(
    phys_sandbox: Path, value
):
    """The issue's reproduction: `record_kind` broken on a committed `physical`
    record. `[]` and `{}` reached the set-membership hash; a truthy value
    reached `find_chain_anomalies` first. Exit 1, the report on stdout, the
    finding in it, nothing on stderr."""
    target = layout_of_record_physical_record(phys_sandbox)
    meta = read_meta(target)
    assert meta["record_kind"] == "physical"
    meta["record_kind"] = value

    write_meta(target, meta)
    run_flow.rebuild_manifest(target.parent)
    result = run_cli(phys_sandbox)

    assert result.returncode == 1, result.stderr
    assert result.stderr == "", result.stderr
    assert "FAIL -- " in result.stdout, result.stdout
    expected = f"[required-field]  {target.name}: record_kind must be a string, got {value!r}"
    assert expected in result.stdout, result.stdout


def test_an_unknown_string_record_kind_keeps_its_own_finding(sandbox: Path):
    """A string that is not a valid kind is the other way to be wrong: it keeps
    the `is not one of` diagnostic, so the two findings stay distinguishable."""
    target = standing_record(sandbox)
    meta = read_meta(target)
    meta["record_kind"] = "bogus"

    code, findings = edit_and_lint(sandbox, target, meta)

    assert code == 1
    assert findings_naming(findings, "record_kind") == [
        (
            "required-field",
            f"{target.name}: record_kind 'bogus' is not one of "
            f"{sorted(check_records.VALID_RECORD_KINDS)} (omit it for a full-flow record)",
        )
    ]


def test_find_chain_anomalies_buckets_a_non_string_record_kind_with_an_absent_one(
    tmp_path: Path,
):
    """The duplicate-tip key must hash. A truthy `record_kind` used to reach it
    as-is and raise; `check_required_fields` is the check that reports it."""
    sha, corner = "beef202", "tt_025C_1v80"
    wrong_kind = {
        "record_id": f"20261201-000000-{sha}-{corner}",
        "supersedes": None,
        "record_kind": ["physical"],
    }
    full_flow = {"record_id": f"20261201-000930-{sha}-{corner}", "supersedes": None}

    messages = check_records.find_chain_anomalies(
        [(tmp_path / "a.md", wrong_kind), (tmp_path / "b.md", full_flow)], set()
    )

    assert len(messages) == 1, messages
    assert "kind" not in messages[0], messages[0]


WRONG_TYPED_COMMITTED = [
    ([1, "x"], "mixed"),
    ([{}, {}], "objects"),
    ([1, 2], "numbers"),
]


@pytest.mark.parametrize(
    "value", [v for v, _ in WRONG_TYPED_COMMITTED], ids=[i for _, i in WRONG_TYPED_COMMITTED]
)
def test_corner_matrix_committed_with_non_string_elements_is_one_finding(
    sandbox: Path, value
):
    """`declared` is compared to `corners.json` by sorting it, so the
    comparison is skipped and the shape reported instead."""
    target = standing_record(sandbox)
    meta = read_meta(target)
    assert all(isinstance(corner, str) for corner in meta["corner_matrix"]["committed"])
    meta["corner_matrix"]["committed"] = value

    code, findings = edit_and_lint(sandbox, target, meta)

    assert code == 1
    assert findings.items == [
        ("corner-matrix", f"{target.name}: corner_matrix.committed must be a list of strings, got {value!r}")
    ]


@pytest.mark.parametrize("value", [[1, "x"], [{}, {}]], ids=["mixed", "objects"])
def test_corner_matrix_committed_with_non_string_elements_exits_1_without_a_traceback(
    sandbox: Path, value
):
    """The CLI: the issue's reproduction on the committed full-flow record."""
    target = standing_record(sandbox)
    meta = read_meta(target)
    meta["corner_matrix"]["committed"] = value

    write_meta(target, meta)
    run_flow.rebuild_manifest(target.parent)
    result = run_cli(sandbox)

    assert result.returncode == 1, result.stderr
    assert result.stderr == "", result.stderr
    assert "FAIL -- " in result.stdout, result.stdout
    expected = f"[corner-matrix]  {target.name}: corner_matrix.committed must be a list of strings, got {value!r}"
    assert expected in result.stdout, result.stdout


# --------------------------------------------------------------------------
# Issue #66: the supply-to-signal correspondence artifact must stay disclosed
# --------------------------------------------------------------------------
def test_every_standing_stub_record_discloses_the_correspondence_artifact():
    """A record carrying a `power_connectivity` verdict says, beside it, that
    `net_correspondence` is not a power statement.

    The power verdict is only trustworthy to a reader who knows that, so every
    record that carries one must say so in the same breath. The stub's
    renderer went with its driver (#1013) and its records are frozen, so what
    a reader gets is the committed text: each standing record must carry the
    disclosure in it. The records minted before #66 do not, and stay as they
    were. The real top's live renderer is held to the same rule in
    `test_run_physical_utmi_top.py`.
    """
    records = real_record_paths()
    superseded = check_records.superseded_record_ids([read_meta(p) for p in records])
    disclosed = 0
    for record in records:
        if record.stem in superseded:
            continue
        meta = read_meta(record)
        if "power_connectivity" not in (meta.get("stages", {}).get("lvs") or {}):
            continue  # predates the verdict entirely; nothing to disclose beside
        _, _, power_section = record.read_text(encoding="utf-8").partition(
            "### Power/ground connectivity"
        )
        assert power_section, record.name
        assert "net_correspondence" in power_section, record.name
        assert "2136" in power_section, record.name
        disclosed += 1
    assert disclosed, "no standing record carries a power_connectivity verdict"


# --------------------------------------------------------------------------
# Synthesis-only records (experiment `utmi-top`, issue #104)
# --------------------------------------------------------------------------
@pytest.fixture
def synth_sandbox(sandbox: Path) -> Path:
    """The `sandbox` plus the `utmi-top` experiment's synthesis-only records.

    The physical records that live beside them (issue #117) cite artifacts
    and layout copies under the real repo root, which this sandbox does not
    carry; they get their own `phys_sandbox`. The manifest is filtered to the
    copied records so layer 1 of the append-only check stays consistent.
    """
    shutil.copy2(
        FLOW_DIR / "request-synth-usb_utmi_top.json", sandbox / "request-synth-usb_utmi_top.json"
    )
    for stage in ("par", "sta", "extract", "lvs", "drc"):
        name = f"request-{stage}-usb_utmi_top.json"
        shutil.copy2(FLOW_DIR / name, sandbox / name)
    for name in (
        "request-sta-clk_144-usb_utmi_top.json",
        "request-sta-clk_utmi-usb_utmi_top.json",
        "request-sta-cdc-usb_utmi_top.json",
        *POSTLAYOUT_REQUESTS,
    ):
        shutil.copy2(FLOW_DIR / name, sandbox / name)
    copy_current_records(sandbox, "utmi-top", kinds={"synthesis-only"})
    return sandbox


def current_records(metas: dict[str, dict], generations: int = 1) -> set[str]:
    """The ids in `metas` that stand, the `generations` each supersedes, and what they cite.

    `metas` maps record id to metadata. Every re-mint supersedes a whole
    generation, so the count this returns does not grow with the history
    behind it. A cited record stays however old it is: the lint fails a
    post-layout record without its physical record, and a physical record
    without its synthesis record. An analog record's `design.netlist` is the
    path of its netlist, so it cites nothing.
    """
    keep: set[str] = set()
    front = set(metas) - check_records.superseded_record_ids(list(metas.values()))
    for _ in range(generations + 1):
        keep |= front
        front = {metas[rid].get("supersedes") for rid in front} & set(metas)
    # In this order, and re-read per pass: a physical record kept only by a
    # post-layout citation still needs its own synthesis record.
    for citation in ("physical_record", "synthesis_record"):
        netlists = [(metas[rid].get("design") or {}).get("netlist") for rid in keep]
        cited = {netlist.get(citation) for netlist in netlists if isinstance(netlist, dict)}
        keep |= cited & set(metas)
    # A cited record can be older than the generations kept above. Keep what
    # supersedes it too, or it would read as standing in the sandbox.
    while True:
        newer = {rid for rid, meta in metas.items() if meta.get("supersedes") in keep} - keep
        if not newer:
            return keep
        keep |= newer


def test_current_records_follows_a_citation_of_a_citation():
    """A post-layout tip cites an old physical record, which cites an old synthesis record."""
    def record(supersedes=None, **netlist):
        return {"supersedes": supersedes, "design": {"netlist": netlist}}

    metas = {
        "synth-old": record(),
        "synth-mid": record("synth-old"),
        "synth-tip": record("synth-mid"),
        "phys-old": record(synthesis_record="synth-old"),
        "phys-mid": record("phys-old", synthesis_record="synth-mid"),
        "phys-tip": record("phys-mid", synthesis_record="synth-tip"),
        "post-tip": record(physical_record="phys-old"),
    }

    assert current_records(metas) == set(metas)


def test_current_records_keeps_what_supersedes_a_cited_record():
    """Synthesis can be re-minted more often than the physical records citing it."""
    def record(supersedes=None, **netlist):
        return {"supersedes": supersedes, "design": {"netlist": netlist}}

    metas = {
        "synth-1": record(),
        "synth-2": record("synth-1"),
        "synth-3": record("synth-2"),
        "synth-4": record("synth-3"),
        "phys-old": record(synthesis_record="synth-1"),
        "phys-tip": record("phys-old", synthesis_record="synth-4"),
    }

    assert current_records(metas) == set(metas)


def copy_current_records(sandbox: Path, experiment: str, kinds: set[str]) -> None:
    """Copy `experiment`'s `current_records` of the given `kinds` with their manifest lines.

    Older generations stay behind: every lint of a sandbox would read them,
    and `test_committed_records_pass_the_lint` already covers all of them.
    """
    records_src = FLOW_DIR / experiment / "records"
    records = sandbox / experiment / "records"
    records.mkdir(parents=True)
    metas = {path.stem: read_meta(path) for path in records_src.glob("*.md")}
    current = current_records(
        {rid: meta for rid, meta in metas.items() if meta.get("record_kind") in kinds}
    )
    names = sorted(f"{rid}.md" for rid in current)
    retained = tuple(f"  {name}" for name in names)
    for name in names:
        shutil.copy2(records_src / name, records / name)
    manifest = [
        line for line in (records_src / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines()
        if line.startswith("#") or not line.strip() or line.endswith(retained)
    ]
    (records / "MANIFEST.sha256").write_text("\n".join(manifest) + "\n", encoding="utf-8")


def synth_record(sandbox: Path) -> Path:
    records = sorted(
        p for p in (sandbox / "utmi-top" / "records").glob("*.md")
        if read_meta(p).get("record_kind") == "synthesis-only"
    )
    assert records, "the utmi-top experiment has no committed record"
    return records[-1]


def superseded_synth_record(sandbox: Path) -> Path:
    """A record another record supersedes.

    Rule 8e's hash check exempts exactly one artifact of a superseded
    record -- the netlist: a superseded record is frozen evidence of what
    an earlier revision produced, so its netlist hash may drift from the
    file on disk without being a finding. A supersession test must
    therefore corrupt a superseded record; mutating the standing record
    would leave the exemption unexercised.
    """
    records = sorted((sandbox / "utmi-top" / "records").glob("*.md"))
    superseded_ids = check_records.superseded_record_ids([read_meta(p) for p in records])
    superseded = [p for p in records if p.stem in superseded_ids]
    assert superseded, "fixture has no superseded utmi-top record to corrupt"
    return superseded[0]


def mutate_synth(sandbox: Path, mutate, record=None) -> check_records.Findings:
    path = synth_record(sandbox) if record is None else record
    meta = read_meta(path)
    mutate(meta)
    _, findings = edit_and_lint(sandbox, path, meta)
    return findings


def test_committed_synthesis_only_record_passes(synth_sandbox: Path):
    code, findings = run_lint(synth_sandbox)
    assert code == 0, findings.items
    assert read_meta(synth_record(synth_sandbox))["record_kind"] == "synthesis-only"


def test_committed_synthesis_record_anchors_a_design_claim_and_hashes_every_rtl_source():
    meta = read_meta(synth_record(FLOW_DIR))
    assert meta["design"]["anchors_design_claim"] is True
    hashed = {e["path"] for e in meta["provenance"]["inputs"]}
    for src in sorted((REPO_ROOT / "rtl").glob("usb_*.v")):
        assert src.relative_to(REPO_ROOT).as_posix() in hashed


def test_committed_synthesis_record_pins_shared_tx_sampler():
    inputs = read_meta(synth_record(FLOW_DIR))["provenance"]["inputs"]
    sampler = "verification/monitors.py"
    sampler_hash = check_records.sha256_file(REPO_ROOT / sampler)
    assert {"path": sampler, "content_hash": sampler_hash} in inputs


def test_synthesis_only_record_missing_a_field_fails(synth_sandbox: Path):
    findings = mutate_synth(
        synth_sandbox, lambda m: m["stages"]["synthesize"].pop("flip_flop_count")
    )
    assert "required-field" in checks_in(findings)


def test_full_flow_record_cannot_borrow_the_synthesis_only_field_set(sandbox: Path):
    path = standing_record(sandbox)
    meta = read_meta(path)
    meta["record_kind"] = "synthesis-only"
    _, findings = edit_and_lint(sandbox, path, meta)
    assert "required-field" in checks_in(findings) or "synthesis-only" in checks_in(findings)


def test_unknown_record_kind_fails(synth_sandbox: Path):
    findings = mutate_synth(synth_sandbox, lambda m: m.update(record_kind="partial"))
    assert "required-field" in checks_in(findings)


@pytest.mark.parametrize("stage", ["place_and_route", "sta", "extract", "lvs", "drc"])
def test_synthesis_only_record_claiming_a_downstream_result_fails(synth_sandbox: Path, stage):
    def claim(meta):
        meta["stages"][stage] = {"status": "ok"}

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, claim))


def test_not_run_stage_carrying_result_fields_fails(synth_sandbox: Path):
    def smuggle(meta):
        meta["stages"]["drc"]["violation_count"] = 0

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, smuggle))


def test_omitting_a_not_run_declaration_fails(synth_sandbox: Path):
    findings = mutate_synth(synth_sandbox, lambda m: m["stages"].pop("lvs"))
    assert "synthesis-only" in checks_in(findings)


def test_not_run_without_a_reason_fails(synth_sandbox: Path):
    findings = mutate_synth(
        synth_sandbox, lambda m: m["stages"]["sta"].update(reason="  ")
    )
    assert "synthesis-only" in checks_in(findings)


def test_unconstrained_timing_sentinel_is_not_a_stand_in_for_not_run(synth_sandbox: Path):
    def fake(meta):
        meta["timing"] = {"verdict": "unconstrained", "worst_slack_ns": 1e39}

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, fake))


def test_falsely_passing_gate_level_result_fails(synth_sandbox: Path):
    def lie(meta):
        meta["stages"]["gate_level_functional_verification"]["status"] = "pass"

    gl = read_meta(synth_record(synth_sandbox))["stages"]["gate_level_functional_verification"]
    if gl["failed_count"] == 0:
        pytest.skip("committed gate-level run has no failures to hide")
    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, lie))


def test_gate_level_failures_must_be_named(synth_sandbox: Path):
    gl = read_meta(synth_record(synth_sandbox))["stages"]["gate_level_functional_verification"]
    if gl["failed_count"] == 0:
        pytest.skip("committed gate-level run has no failures")

    def drop(meta):
        meta["stages"]["gate_level_functional_verification"]["failing_tests"] = []

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, drop))


def test_unhashed_source_fails(synth_sandbox: Path):
    def drop(meta):
        meta["provenance"]["inputs"] = [
            e for e in meta["provenance"]["inputs"] if e["path"] != "rtl/usb_rx_cdc.v"
        ]

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, drop))


def test_source_list_missing_an_rtl_file_fails(synth_sandbox: Path):
    def drop(meta):
        meta["design"]["sources"].remove("rtl/usb_rx_cdc.v")

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, drop))


def test_stub_source_in_the_real_top_record_fails(synth_sandbox: Path):
    def leak(meta):
        meta["design"]["sources"].append("rtl/utmi_stub.v")

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, leak))


def test_changed_input_hash_fails(synth_sandbox: Path):
    def stale(meta):
        meta["provenance"]["inputs"][0]["content_hash"] = "sha256:" + "0" * 64

    assert "freshness" in checks_in(mutate_synth(synth_sandbox, stale))


def test_changed_artifact_hash_fails(synth_sandbox: Path):
    def stale(meta):
        meta["provenance"]["artifacts"][0]["content_hash"] = "sha256:" + "0" * 64

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, stale))


def test_malformed_artifact_entry_fails(synth_sandbox: Path):
    def malformed(meta):
        meta["provenance"]["artifacts"].append({"path": "design/netlist/usb_utmi_top.v"})

    findings = mutate_synth(synth_sandbox, malformed)
    assert "synthesis-only" in checks_in(findings)
    assert any(
        "must carry `path` and `content_hash`" in message for _, message in findings.items
    ), findings.items


def test_vanished_artifact_fails(synth_sandbox: Path):
    def vanish(meta):
        meta["provenance"]["artifacts"].append(
            {"path": "design/netlist/vanished.v", "content_hash": "sha256:" + "2" * 64}
        )

    findings = mutate_synth(synth_sandbox, vanish)
    assert "synthesis-only" in checks_in(findings)
    assert any("no longer exists" in message for _, message in findings.items), findings.items


def test_superseded_record_netlist_hash_drift_is_exempt(synth_sandbox: Path):
    record = superseded_synth_record(synth_sandbox)

    def stale(meta):
        netlist_path = meta["stages"]["synthesize"]["netlist"]["path"]
        for entry in meta["provenance"]["artifacts"]:
            if entry["path"] == netlist_path:
                entry["content_hash"] = "sha256:" + "0" * 64
                return

    assert "synthesis-only" not in checks_in(mutate_synth(synth_sandbox, stale, record))


def test_superseded_record_non_netlist_artifact_hash_drift_still_fails(synth_sandbox: Path):
    record = superseded_synth_record(synth_sandbox)

    def stale(meta):
        netlist_path = meta["stages"]["synthesize"]["netlist"]["path"]
        for entry in meta["provenance"]["artifacts"]:
            if entry["path"] != netlist_path:
                entry["content_hash"] = "sha256:" + "0" * 64
                return

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, stale, record))


def test_missing_synthesis_envelope_artifact_fails(synth_sandbox: Path):
    def drop(meta):
        meta["provenance"]["artifacts"] = [
            a
            for a in meta["provenance"]["artifacts"]
            if not a["path"].endswith("synthesize-report.json")
        ]

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, drop))


def test_netlist_hash_drift_fails(synth_sandbox: Path):
    def drift(meta):
        meta["stages"]["synthesize"]["netlist"]["sha256"] = "0" * 64

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, drift))


def standing_synth_findings(
    synth_sandbox: Path, mutate=None, reads: check_records.FileReads | None = None
) -> check_records.Findings:
    """Rule 8 run alone on the standing synthesis-only record.

    A whole-experiment lint also re-hashes the netlist for every superseded
    record's exempt artifact pin (rule 8e still reads the file it exempts), so
    a count of reads within the standing check must invoke rule 8 on that one
    record. `mutate` edits the record's metadata in memory before the check;
    `reads` is the lint's file reads, a fresh one unless a test supplies it.
    """
    records = sorted((synth_sandbox / "utmi-top" / "records").glob("*.md"))
    superseded = check_records.superseded_record_ids([read_meta(p) for p in records])
    path = synth_record(synth_sandbox)
    assert path.stem not in superseded, "the newest synthesis-only record must stand"
    meta = read_meta(path)
    if mutate is not None:
        mutate(meta)
    findings = check_records.Findings()
    check_records.check_synthesis_only(
        meta, path, findings, superseded, reads=reads or check_records.FileReads()
    )
    return findings


def standing_netlist(synth_sandbox: Path) -> dict:
    return read_meta(synth_record(synth_sandbox))["stages"]["synthesize"]["netlist"]


def test_standing_synthesis_check_reads_the_netlist_once(
    synth_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """Rules 8b and 8e each compare their pin against one read of the netlist.

    The runner writes `design/netlist/usb_utmi_top.v` into both
    `stages.synthesize.netlist` and `provenance.artifacts`; read twice, a
    file replaced mid-lint could satisfy one pin and fail the other.
    """
    target = check_records.REPO_ROOT / standing_netlist(synth_sandbox)["path"]
    opens = count_opens(monkeypatch, target)

    findings = standing_synth_findings(synth_sandbox)

    assert findings.items == []
    assert opens == [target], "the standing synthesis check read the netlist more than once"


def test_one_read_of_the_netlist_judges_both_pins(
    synth_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A shared read is one verdict: the bytes the lint read fail 8b and 8e alike."""
    path = standing_netlist(synth_sandbox)["path"]
    replaced = b"module other(); endmodule\n"
    serve_file(monkeypatch, check_records.REPO_ROOT / path, replaced)

    messages = findings_msg(standing_synth_findings(synth_sandbox), "synthesis-only")

    assert len(messages) == 2, messages
    assert f"netlist {path} no longer matches the recorded sha256" in messages[0]
    assert f"provenance artifact {path} has changed since this record was written (recorded " in messages[1]
    assert f", now {sha256_bytes(replaced)}){STALE_TAIL}" in messages[1]


def test_a_netlist_that_is_gone_is_reported_by_both_rules(
    synth_sandbox: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """Sharing one read must not hide a netlist that is not there: rule 8b says
    it does not exist, and rule 8e's pin on the same path says the artifact is gone."""
    path = standing_netlist(synth_sandbox)["path"]
    # Work on a copy under a throwaway root: the committed netlist must survive.
    root = tmp_path / "root"
    (root / path).parent.mkdir(parents=True)
    monkeypatch.setattr(check_records, "REPO_ROOT", root)
    opens = count_opens(monkeypatch, root / path)

    messages = findings_msg(standing_synth_findings(synth_sandbox), "synthesis-only")

    assert opens == []
    assert any(f"netlist {path} does not exist" in m for m in messages), messages
    assert any(f"provenance artifact {path} no longer exists" in m for m in messages), messages


def test_each_netlist_pin_is_compared_independently(synth_sandbox: Path):
    """A shared digest is not a shared verdict: each pin still stands alone."""

    def corrupt_result_pin(meta: dict):
        meta["stages"]["synthesize"]["netlist"]["sha256"] = "0" * 64

    def corrupt_provenance_pin(meta: dict):
        netlist_path = meta["stages"]["synthesize"]["netlist"]["path"]
        for entry in meta["provenance"]["artifacts"]:
            if entry["path"] == netlist_path:
                entry["content_hash"] = "sha256:" + "0" * 64

    for corrupt, drift in (
        (corrupt_result_pin, "no longer matches the recorded sha256"),
        (corrupt_provenance_pin, "has changed since this record was written"),
    ):
        messages = findings_msg(standing_synth_findings(synth_sandbox, corrupt), "synthesis-only")
        assert len(messages) == 1 and drift in messages[0], (corrupt.__name__, messages)


def test_artifact_citing_another_path_is_hashed_on_its_own(synth_sandbox: Path):
    """Only the exact netlist path shares 8b's digest; any other path is read."""
    source = read_meta(synth_record(synth_sandbox))["design"]["sources"][0]

    def cite_a_source_as_the_netlist(meta: dict):
        netlist_path = meta["stages"]["synthesize"]["netlist"]["path"]
        digest = next(
            a["content_hash"] for a in meta["provenance"]["artifacts"] if a["path"] == netlist_path
        )
        meta["provenance"]["artifacts"].append({"path": source, "content_hash": digest})

    messages = findings_msg(
        standing_synth_findings(synth_sandbox, cite_a_source_as_the_netlist), "synthesis-only"
    )
    assert len(messages) == 1, messages
    assert f"provenance artifact {source} has changed since this record was written" in messages[0]


def test_non_reproducible_netlist_without_normalisation_fails(synth_sandbox: Path):
    def diverge(meta):
        meta["stages"]["synthesize"]["reproduction"]["byte_identical"] = False

    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, diverge))


def test_undisclosed_structural_finding_fails(synth_sandbox: Path):
    def hide(meta):
        meta["stages"]["synthesize"]["comb_loop_finding"] = ""

    structural = read_meta(synth_record(synth_sandbox))["stages"]["synthesize"]["structural"]
    if not structural.get("has_critical"):
        pytest.skip("committed synthesis reported no structural finding")
    assert "synthesis-only" in checks_in(mutate_synth(synth_sandbox, hide))


def test_synthesis_only_corner_subset_requires_justification(synth_sandbox: Path):
    findings = mutate_synth(
        synth_sandbox, lambda m: m["corner_matrix"].update(subset_justification=None)
    )
    assert "corner-matrix" in checks_in(findings)


def test_synthesis_request_missing_a_field_fails(synth_sandbox: Path):
    path = synth_sandbox / "request-synth-usb_utmi_top.json"
    doc = json.loads(path.read_text())
    del doc["hdl_toplevel"]
    path.write_text(json.dumps(doc))
    _, findings = run_lint(synth_sandbox)
    assert "request" in checks_in(findings)


def test_utmi_top_experiment_requires_its_request(synth_sandbox: Path):
    (synth_sandbox / "request-synth-usb_utmi_top.json").unlink()
    _, findings = run_lint(synth_sandbox)
    assert "request" in checks_in(findings)


# --------------------------------------------------------------------------
# The real top's P&R clock declaration (issues #863 and #557)
# --------------------------------------------------------------------------
PAR_TOP_REQUEST = "request-par-usb_utmi_top.json"
GATING_STA_REQUEST = "request-sta-usb_utmi_top.json"
SCALAR_CLOCK_PAIR = {"clock_port": "clk_144", "clock_period_ns": 6.944}
CLOCK_KEYS = ("clock_port", "clock_period_ns", "clocks", "clock_groups")


def gating_sta_clocks(sandbox: Path) -> dict:
    """The list form, exactly as the sandbox's gating STA template declares it."""
    constraints = json.loads((sandbox / GATING_STA_REQUEST).read_text(encoding="utf-8"))[
        "constraints"
    ]
    return {key: copy.deepcopy(constraints[key]) for key in ("clocks", "clock_groups")}


def rewrite_request(sandbox: Path, name: str, mutate) -> None:
    path = sandbox / name
    doc = json.loads(path.read_text(encoding="utf-8"))
    mutate(doc)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def par_top_findings(sandbox: Path) -> tuple[int, list[str]]:
    """Lint, and return the exit code with the `request` findings naming the P&R template."""
    code, findings = run_lint(sandbox)
    return code, [
        message
        for check, message in findings.items
        if check == "request" and message.startswith(f"{PAR_TOP_REQUEST}:")
    ]


def lint_par_top_clocks(sandbox: Path, **clock_fields) -> tuple[int, list[str]]:
    """Replace the P&R template's clock declaration with `clock_fields` and lint.

    Only the four clock keys are touched, so whatever else `constraints`
    carries stays as committed and the test isolates the declaration's form.
    """

    def mutate(doc: dict) -> None:
        constraints = doc.setdefault("constraints", {})
        for key in CLOCK_KEYS:
            constraints.pop(key, None)
        constraints.update(copy.deepcopy(clock_fields))

    rewrite_request(sandbox, PAR_TOP_REQUEST, mutate)
    return par_top_findings(sandbox)


def test_committed_par_top_request_declares_both_clock_domains(synth_sandbox: Path):
    """The committed template is the list form, and the lint accepts it as is (issue #557)."""
    constraints = json.loads((synth_sandbox / PAR_TOP_REQUEST).read_text(encoding="utf-8"))[
        "constraints"
    ]
    assert constraints == gating_sta_clocks(synth_sandbox)
    assert [clock["port"] for clock in constraints["clocks"]] == ["clk_144", "clk_utmi"]

    code, messages = par_top_findings(synth_sandbox)
    assert code == 0, messages
    assert not messages


def assert_refused_as_one_clock(messages: list[str], *carried: str) -> None:
    """One finding: the scalar form, the fields carried, and the form to use instead."""
    assert len(messages) == 1, messages
    assert "scalar form" in messages[0]
    for key in carried:
        assert f"`constraints.{key}`" in messages[0]
    for key in ("clocks", "clock_groups"):
        assert f"`constraints.{key}`" in messages[0]
    assert GATING_STA_REQUEST in messages[0]


def test_par_top_request_in_the_scalar_form_fails(synth_sandbox: Path):
    """A one-clock request cannot come back: `clk_utmi` would get no clock tree (issue #557)."""
    code, messages = lint_par_top_clocks(synth_sandbox, **SCALAR_CLOCK_PAIR)
    assert code == 1
    assert_refused_as_one_clock(messages, "clock_port", "clock_period_ns")


def test_par_top_request_in_the_scalar_form_fails_whichever_clock_it_names(synth_sandbox: Path):
    """The form is what leaves a domain without a tree, not which domain it names."""
    code, messages = lint_par_top_clocks(
        synth_sandbox, clock_port="clk_utmi", clock_period_ns=33.333
    )
    assert code == 1
    assert_refused_as_one_clock(messages, "clock_port", "clock_period_ns")


def test_par_top_request_in_the_gating_sta_templates_list_form_passes(synth_sandbox: Path):
    """The two-clock request #557 needs: `clocks` and `clock_groups`, no scalar pair."""
    clocks = gating_sta_clocks(synth_sandbox)
    assert {clock["port"] for clock in clocks["clocks"]} == {"clk_144", "clk_utmi"}

    code, messages = lint_par_top_clocks(synth_sandbox, **clocks)
    assert code == 0, messages
    assert not messages


@pytest.mark.parametrize(
    "scalar_keys, list_keys",
    [
        (("clock_port", "clock_period_ns"), ("clocks", "clock_groups")),
        (("clock_port", "clock_period_ns"), ("clocks",)),
        (("clock_port", "clock_period_ns"), ("clock_groups",)),
        (("clock_port",), ("clocks", "clock_groups")),
        (("clock_period_ns",), ("clocks", "clock_groups")),
    ],
)
def test_par_top_request_carrying_both_clock_forms_fails(
    synth_sandbox: Path, scalar_keys: tuple[str, ...], list_keys: tuple[str, ...]
):
    """`klt place-and-route` refuses a request that mixes the two forms.

    Any field of one beside any field of the other counts: the list is
    exclusive with each scalar field, and `clock_groups` needs `clocks`.
    """
    listed = gating_sta_clocks(synth_sandbox)
    fields = {key: SCALAR_CLOCK_PAIR[key] for key in scalar_keys}
    fields.update({key: listed[key] for key in list_keys})

    code, messages = lint_par_top_clocks(synth_sandbox, **fields)
    assert code == 1
    assert len(messages) == 1, messages
    assert "both forms" in messages[0]
    for key in (*scalar_keys, *list_keys):
        assert f"`constraints.{key}`" in messages[0]


@pytest.mark.parametrize("constraints", [{}, {"input_delay_ns": 0}, None, [], "clk_144"])
def test_par_top_request_declaring_no_clock_fails(synth_sandbox: Path, constraints):
    """With no clock field at all, klt runs the request unconstrained."""
    rewrite_request(
        synth_sandbox, PAR_TOP_REQUEST, lambda doc: doc.update(constraints=constraints)
    )
    code, messages = par_top_findings(synth_sandbox)
    assert code == 1
    assert len(messages) == 1, messages
    assert "declares no clock" in messages[0]


def test_par_top_request_without_a_constraints_block_fails(synth_sandbox: Path):
    rewrite_request(synth_sandbox, PAR_TOP_REQUEST, lambda doc: doc.pop("constraints"))
    code, messages = par_top_findings(synth_sandbox)
    assert code == 1
    assert len(messages) == 1, messages
    assert "declares no clock" in messages[0]


@pytest.mark.parametrize("present", ["clock_port", "clock_period_ns"])
def test_par_top_request_with_half_the_scalar_pair_fails(synth_sandbox: Path, present: str):
    """Half a scalar pair is refused as the scalar form, once, not completed field by field."""
    code, messages = lint_par_top_clocks(synth_sandbox, **{present: SCALAR_CLOCK_PAIR[present]})
    assert code == 1
    assert_refused_as_one_clock(messages, present)


def test_par_top_request_with_an_empty_scalar_clock_fails(synth_sandbox: Path):
    code, messages = lint_par_top_clocks(synth_sandbox, clock_port=" ", clock_period_ns=6.944)
    assert code == 1
    assert_refused_as_one_clock(messages, "clock_port", "clock_period_ns")


def test_par_top_list_form_that_omits_clk_utmi_fails(synth_sandbox: Path):
    """One clock in the list form is still a one-clock request."""
    code, messages = lint_par_top_clocks(
        synth_sandbox,
        clocks=[{"port": "clk_144", "period_ns": 6.944}],
        clock_groups=[["clk_144"]],
    )
    assert code == 1
    assert len(messages) == 2, messages
    for field in ("`constraints.clocks`", "`constraints.clock_groups`"):
        assert any(field in m and GATING_STA_REQUEST in m for m in messages), messages


def test_par_top_list_form_that_omits_clock_groups_fails(synth_sandbox: Path):
    """Without the groups the crossing is timed as if the clocks were synchronous."""
    code, messages = lint_par_top_clocks(
        synth_sandbox, clocks=gating_sta_clocks(synth_sandbox)["clocks"]
    )
    assert code == 1
    assert messages == [f"{PAR_TOP_REQUEST}: missing required field `constraints.clock_groups`"]


def test_par_top_list_form_that_omits_clocks_fails(synth_sandbox: Path):
    code, messages = lint_par_top_clocks(
        synth_sandbox, clock_groups=gating_sta_clocks(synth_sandbox)["clock_groups"]
    )
    assert code == 1
    assert messages == [f"{PAR_TOP_REQUEST}: missing required field `constraints.clocks`"]


def test_par_top_list_form_with_a_null_clock_list_is_reported_once(synth_sandbox: Path):
    """An empty field is named as empty, not a second time as a mismatch."""
    code, messages = lint_par_top_clocks(
        synth_sandbox, clocks=None, clock_groups=gating_sta_clocks(synth_sandbox)["clock_groups"]
    )
    assert code == 1
    assert messages == [f"{PAR_TOP_REQUEST}: field `constraints.clocks` is empty"]


def retime_clk_utmi(clocks: dict) -> None:
    clocks["clocks"][1]["period_ns"] = 33.0


def reorder_clocks(clocks: dict) -> None:
    clocks["clocks"].reverse()


def add_a_third_clock(clocks: dict) -> None:
    clocks["clocks"].append({"port": "clk_480", "period_ns": 2.083})


def merge_the_groups(clocks: dict) -> None:
    clocks["clock_groups"] = [["clk_144", "clk_utmi"]]


@pytest.mark.parametrize(
    "mutate, field",
    [
        (retime_clk_utmi, "clocks"),
        (reorder_clocks, "clocks"),
        (add_a_third_clock, "clocks"),
        (merge_the_groups, "clock_groups"),
    ],
)
def test_par_top_list_form_that_differs_from_the_gating_sta_template_fails(
    synth_sandbox: Path, mutate, field: str
):
    """Place-and-route and timing analysis may not declare different domains."""
    clocks = gating_sta_clocks(synth_sandbox)
    mutate(clocks)

    code, messages = lint_par_top_clocks(synth_sandbox, **clocks)
    assert code == 1
    assert len(messages) == 1, messages
    assert f"`constraints.{field}`" in messages[0]
    assert GATING_STA_REQUEST in messages[0]


def test_gating_sta_template_moving_away_from_the_par_list_form_fails(synth_sandbox: Path):
    """The comparison binds both templates: editing the STA side alone is caught too."""
    code, messages = lint_par_top_clocks(synth_sandbox, **gating_sta_clocks(synth_sandbox))
    assert code == 0, messages

    rewrite_request(
        synth_sandbox,
        GATING_STA_REQUEST,
        lambda doc: doc["constraints"].update(clock_groups=[["clk_utmi"], ["clk_144"]]),
    )
    code, messages = par_top_findings(synth_sandbox)
    assert code == 1
    assert len(messages) == 1, messages
    assert "`constraints.clock_groups`" in messages[0]
    assert GATING_STA_REQUEST in messages[0]


@pytest.mark.parametrize("text", ["{not json", "[]", "null", '{"constraints": []}'])
def test_par_top_list_form_with_no_gating_sta_declaration_to_match_fails(
    synth_sandbox: Path, text: str
):
    """A list form that cannot be compared is not a pass, and not a crash."""
    clocks = gating_sta_clocks(synth_sandbox)
    (synth_sandbox / GATING_STA_REQUEST).write_text(text, encoding="utf-8")

    code, messages = lint_par_top_clocks(synth_sandbox, **clocks)
    assert code == 1
    assert len(messages) == 2, messages
    for field in ("`constraints.clocks`", "`constraints.clock_groups`"):
        assert any(field in m and GATING_STA_REQUEST in m for m in messages), messages


def test_par_top_scalar_form_is_refused_without_reading_the_gating_sta_template(
    synth_sandbox: Path,
):
    """Only the list form is compared; a broken STA template is its own finding."""
    (synth_sandbox / GATING_STA_REQUEST).write_text("{not json", encoding="utf-8")

    code, messages = lint_par_top_clocks(synth_sandbox, **SCALAR_CLOCK_PAIR)
    assert code == 1
    assert_refused_as_one_clock(messages, "clock_port", "clock_period_ns")


def test_par_top_request_keeps_every_inherited_field_but_the_clock_pair():
    """The PDN fields the inheritance was written for (issue #59) stay required."""
    scalar_pair = ("constraints.clock_port", "constraints.clock_period_ns")
    stub = check_records.REQUEST_REQUIREMENTS["request-par-utmi_stub.json"]
    top = check_records.EXPERIMENT_REQUEST_REQUIREMENTS["utmi-top"][PAR_TOP_REQUEST]

    assert set(scalar_pair) <= set(stub)
    assert top == tuple(field for field in stub if field not in scalar_pair)
    assert {"power.power_net", "power.ground_net", "power.straps"} <= set(top)


def test_par_top_request_must_still_declare_a_power_block(synth_sandbox: Path):
    clocks = gating_sta_clocks(synth_sandbox)
    rewrite_request(synth_sandbox, PAR_TOP_REQUEST, lambda doc: doc.pop("power"))

    code, messages = lint_par_top_clocks(synth_sandbox, **clocks)
    assert code == 1
    assert [m for m in messages if "`power." in m] == [
        f"{PAR_TOP_REQUEST}: missing required field `power.{field}`"
        for field in ("power_net", "ground_net", "straps")
    ]


def test_stub_par_request_is_still_held_to_the_scalar_pair(synth_sandbox: Path):
    """The list form is the real top's alone: the stub has one clock domain."""
    clocks = gating_sta_clocks(synth_sandbox)

    def to_list_form(doc: dict) -> None:
        doc["constraints"] = clocks

    rewrite_request(synth_sandbox, "request-par-utmi_stub.json", to_list_form)
    code, findings = run_lint(synth_sandbox)
    assert code == 1
    messages = [message for check, message in findings.items if check == "request"]
    assert messages == [
        "request-par-utmi_stub.json: missing required field `constraints.clock_port`",
        "request-par-utmi_stub.json: missing required field `constraints.clock_period_ns`",
    ]


def test_stub_experiment_manifest_is_untouched_by_the_new_experiment():
    """The stub's append-only evidence must verify exactly as committed."""
    records = FLOW_DIR / "smoke-utmi_stub" / "records"
    digests = {p.name: check_records.sha256_file(p) for p in sorted(records.glob("*.md"))}
    findings = check_records.Findings()
    check_records.check_append_only_manifest(records, digests, findings, reads=check_records.FileReads())
    assert not findings.items


# --------------------------------------------------------------------------
# Analog layout records (experiment `analog-layout-differential_receiver`, issue #167)
# --------------------------------------------------------------------------
ANALOG_EXPERIMENT = "analog-layout-differential_receiver"


@pytest.fixture
def analog_sandbox(sandbox: Path) -> Path:
    """The `sandbox` plus the current analog layout records of the receiver experiment."""
    copy_current_records(sandbox, ANALOG_EXPERIMENT, kinds={check_records.RECORD_KIND_ANALOG_LAYOUT})
    return sandbox


def mutate_analog(sandbox: Path, mutate) -> check_records.Findings:
    path = sorted((sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))[-1]
    meta = read_meta(path)
    mutate(meta)
    _, findings = edit_and_lint(sandbox, path, meta)
    return findings


def test_committed_analog_layout_record_passes(analog_sandbox: Path):
    code, findings = run_lint(analog_sandbox)
    assert code == 0, findings.items


@pytest.mark.parametrize(
    "dotted",
    ["block", "reproducibility.gds_sha256", "stages.lvs.counts", "stages.erc.ties_checked"],
)
def test_analog_record_missing_a_field_fails(analog_sandbox: Path, dotted: str):
    def drop(meta):
        node = meta
        *head, last = dotted.split(".")
        for part in head:
            node = node[part]
        del node[last]

    assert "required-field" in checks_in(mutate_analog(analog_sandbox, drop))


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m["stages"]["drc_curated"].update(status="violations", violation_count=3),
        lambda m: m["stages"]["drc_curated"]["coverage"].update(deck_scope=[]),
        lambda m: m["stages"]["drc_native"].update(expected_rule_categories=1),
        lambda m: m["stages"]["lvs"].update(status="mismatch"),
        lambda m: m["stages"]["lvs"]["counts"]["devices"].update(matched=1),
        lambda m: m["stages"]["lvs"].update(mismatch_count=2),
        lambda m: m["stages"]["lvs"].update(body_verification_note=""),
        lambda m: m["stages"]["erc"]["supply_islands"].update(VSS=2),
        lambda m: m["stages"]["erc"].update(ties_checked=[]),
        lambda m: m["stages"]["erc"].update(ties_skipped=[{"id": "erc.missing_tie:[\"x\"]"}]),
        lambda m: m["design"].update(anchors_design_claim=True),
        lambda m: m["reproducibility"].update(regenerated_identical=False),
        lambda m: m["provenance"]["pdk"].update(open_pdks_commit="0" * 40),
        lambda m: m["provenance"]["artifacts"].pop(),
        lambda m: m.update(tool_gaps=[]) or m.update(tool_gaps="none"),
    ],
)
def test_analog_record_that_overstates_fails(analog_sandbox: Path, mutate):
    assert "analog-layout" in checks_in(mutate_analog(analog_sandbox, mutate))


def test_analog_record_with_changed_gds_goes_stale(analog_sandbox: Path):
    def corrupt(meta):
        meta["provenance"]["inputs"][0]["content_hash"] = "sha256:" + "0" * 64

    assert "freshness" in checks_in(mutate_analog(analog_sandbox, corrupt))


def test_analog_malformed_artifact_entry_fails(analog_sandbox: Path):
    def malformed(meta):
        meta["provenance"]["artifacts"].append(
            {"path": "flow/analog-layout-differential_receiver/artifacts/gone.json"}
        )

    findings = mutate_analog(analog_sandbox, malformed)
    assert "analog-layout" in checks_in(findings)
    assert any(
        "must carry `path` and `content_hash`" in message for _, message in findings.items
    ), findings.items


def test_analog_vanished_artifact_fails(analog_sandbox: Path):
    def vanish(meta):
        meta["provenance"]["artifacts"].append(
            {
                "path": "flow/analog-layout-differential_receiver/artifacts/gone.json",
                "content_hash": "sha256:" + "2" * 64,
            }
        )

    findings = mutate_analog(analog_sandbox, vanish)
    assert "analog-layout" in checks_in(findings)
    assert any("no longer exists" in message for _, message in findings.items), findings.items


def test_analog_curated_artifact_is_required_for_a_curated_run(analog_sandbox):
    report = "lvs-curated-report.json"

    def drop(meta):
        artifacts = meta["provenance"]["artifacts"]
        artifacts.remove(next(entry for entry in artifacts if Path(entry["path"]).name == report))

    findings = mutate_analog(analog_sandbox, drop)
    assert any(report in message for _, message in findings.items)


def test_analog_curated_run_does_not_require_a_baseline_report(analog_sandbox):
    """Records minted since #955 carry only the graded comparison."""

    def drop(meta):
        meta["stages"].pop("lvs_baseline", None)
        meta["provenance"]["artifacts"] = [
            entry
            for entry in meta["provenance"]["artifacts"]
            if Path(entry["path"]).name != "lvs-curated-baseline-report.json"
        ]

    findings = mutate_analog(analog_sandbox, drop)
    assert not any("omits report" in message for _, message in findings.items), findings.items


def test_changed_analog_artifact_hash_fails(analog_sandbox: Path):
    def stale(meta):
        meta["provenance"]["artifacts"][0]["content_hash"] = "sha256:" + "0" * 64

    findings = mutate_analog(analog_sandbox, stale)
    assert "analog-layout" in checks_in(findings)
    assert any("is stale" in message for _, message in findings.items), findings.items


def test_analog_record_id_must_end_in_its_block(analog_sandbox: Path):
    assert "record-id" in checks_in(
        mutate_analog(analog_sandbox, lambda m: m.update(block="differential_driver"))
    )


def test_analog_curated_lvs_power_must_match_the_frozen_report(analog_sandbox: Path):
    path = newest_analog_record(analog_sandbox)
    meta = read_meta(path)
    power = meta["stages"]["lvs_curated"]["power_connectivity"]
    expected = power.copy()
    power["status"] = "match"

    code, findings = edit_and_lint(analog_sandbox, path, meta)

    assert code == 1
    assert findings_msg(findings, "analog-layout") == [
        f"{path.name}: stages.lvs_curated.power_connectivity is {power!r} "
        f"but lvs-curated-report.json says {expected!r}"
    ]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m["stages"]["lvs_curated"].pop("supply_net_correspondence"),
        lambda m: m["stages"]["lvs_curated"].update(supply_net_correspondence=None),
        lambda m: m["stages"]["lvs_curated"].update(supply_net_correspondence=[]),
        lambda m: m["stages"]["lvs_curated"]["supply_net_correspondence"].reverse(),
        lambda m: m["stages"]["lvs_curated"]["supply_net_correspondence"][0].update(pin=False),
        lambda m: m["stages"]["lvs_curated"]["supply_net_correspondence"][0].update(reference="VSS"),
        lambda m: m["stages"]["lvs_curated"]["supply_net_correspondence"].pop(0),
        lambda m: m["stages"]["lvs_curated"]["supply_net_correspondence"].append(
            {"layout": "VPU", "reference": "VPU", "pin": True}
        ),
    ],
)
def test_analog_curated_lvs_supply_correspondence_diagnostic_names_both_sides(
    analog_sandbox: Path, mutate
):
    """A missing or changed correspondence is reported as the one diagnostic:
    the recorded rows, then the rows the frozen curated LVS report projects to
    (which are the committed record's own rows, since it lints clean)."""
    path = sorted((analog_sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))[-1]
    meta = read_meta(path)
    expected = copy.deepcopy(meta["stages"]["lvs_curated"]["supply_net_correspondence"])
    assert len(expected) == 2
    mutate(meta)
    recorded = meta["stages"]["lvs_curated"].get("supply_net_correspondence")

    findings = mutate_analog(analog_sandbox, mutate)

    assert findings_msg(findings, "analog-layout") == [
        f"{path.name}: stages.lvs_curated.supply_net_correspondence is "
        f"{recorded!r}, expected {expected!r}"
    ]


def test_analog_lint_takes_its_expected_correspondence_from_the_shared_projection(
    analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """The lint projects the frozen curated LVS report it read itself, with the
    record's own ERC supply names, through the one shared projection the writer
    records with (issue #748)."""
    path = sorted((analog_sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))[-1]
    meta = read_meta(path)
    recorded = copy.deepcopy(meta["stages"]["lvs_curated"]["supply_net_correspondence"])
    frozen_path = check_records.REPO_ROOT / check_records.artifact_entry(
        meta, "lvs-curated-report.json"
    )["path"]
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    projected = [{"layout": "VDD", "reference": "VSS", "pin": False}]
    calls: list[tuple[dict, object]] = []

    def spy(report: dict, supply_nets):
        calls.append((report, supply_nets))
        return projected

    monkeypatch.setattr(check_records, "supply_net_correspondence", spy)
    findings = check_records.Findings()
    check_records.check_analog_layout(meta, path, findings, reads=check_records.FileReads())

    assert calls == [(frozen, set(meta["stages"]["erc"]["supply_islands"]))]
    assert findings_msg(findings, "analog-layout") == [
        f"{path.name}: stages.lvs_curated.supply_net_correspondence is "
        f"{recorded!r}, expected {projected!r}"
    ]


SKIPPED_TIE = {"id": "erc.missing_tie:[\"psub_vss\"]", "reason": "degenerate_tap_declaration", "count": 1}
SKIPPED_OTHER = {"id": "erc.floating_gate:[\"gate7\"]", "reason": "missing_tie_in_related_check", "count": 1}


@pytest.mark.parametrize(
    ("key", "recorded"),
    [
        ("erc_status", "clean_partial"),
        ("erc_finding_count", 1),
        ("spec_sha256", "sha256:" + "0" * 64),
        ("deck", None),
        ("supply_islands", {"VDD": 1}),
        ("ties_checked", ["erc.missing_tie:[\"nwell_vdd\"]"]),
        ("ties_skipped", [SKIPPED_TIE]),
        ("supply_short_checked", ["erc.supply_short"]),
        ("supply_short_inapplicable", [{"id": "erc.supply_short", "reason": "substrate_isolation_undecidable"}]),
        ("checked_by_assertion", ["erc.supply_short.substrate"]),
        ("substrate_bodies", []),
    ],
)
def test_analog_erc_fields_must_match_the_frozen_envelope(analog_sandbox: Path, key, recorded):
    """Every one of the eleven ERC fields the record shares with the writer is
    judged against the frozen report (issue #1053), each as the one diagnostic
    naming the recorded value and what the envelope says."""
    path = sorted((analog_sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))[-1]
    expected = copy.deepcopy(read_meta(path)["stages"]["erc"][key])
    assert expected != recorded

    findings = mutate_analog(analog_sandbox, lambda m: m["stages"]["erc"].update({key: recorded}))

    assert findings_msg(findings, "analog-layout").count(
        f"{path.name}: stages.erc.{key} is {recorded!r} but erc-supply-report.json says {expected!r}"
    ) == 1, findings.items


def test_analog_lint_takes_its_expected_erc_fields_from_the_shared_projection(
    analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """The lint projects the frozen ERC report it read itself through the one
    projection the writer records with (issue #1053)."""
    path = sorted((analog_sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))[-1]
    meta = read_meta(path)
    frozen_path = check_records.REPO_ROOT / check_records.artifact_entry(
        meta, "erc-supply-report.json"
    )["path"]
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    projected = dict(check_records.analog_erc_fields(frozen), erc_status="clean_partial")
    calls: list[dict] = []

    def spy(report: dict):
        calls.append(report)
        return dict(projected)

    monkeypatch.setattr(check_records, "analog_erc_fields", spy)
    findings = check_records.Findings()
    check_records.check_analog_layout(meta, path, findings, reads=check_records.FileReads())

    assert calls == [frozen]
    assert findings_msg(findings, "analog-layout") == [
        f"{path.name}: stages.erc.erc_status is 'clean' but erc-supply-report.json says 'clean_partial'"
    ]


@pytest.fixture
def lint_edited_erc(analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch):
    """Lint the newest analog record against an edited frozen ERC report.

    `edit` takes the committed envelope and returns its replacement, which is
    served at the cited path with the in-memory citation re-hashed to match, so
    provenance and verdict both read it through the lint's own reader.
    """

    def lint(edit):
        path = newest_analog_record(analog_sandbox)
        meta = read_meta(path)
        entry = check_records.artifact_entry(meta, "erc-supply-report.json")
        report = check_records.REPO_ROOT / entry["path"]
        data = json.dumps(edit(json.loads(report.read_text(encoding="utf-8")))).encode("utf-8")
        entry["content_hash"] = sha256_bytes(data)
        opens = serve_file(monkeypatch, report, data)
        findings = check_records.Findings()
        check_records.check_analog_layout(meta, path, findings, reads=check_records.FileReads())
        assert opens, "the lint never read the edited ERC report"
        assert not any("has changed since this record" in msg for _, msg in findings.items), findings.items
        return path, findings

    return lint


@pytest.mark.parametrize(
    ("skipped", "said"),
    [([SKIPPED_OTHER], None), ([SKIPPED_OTHER, SKIPPED_TIE], [SKIPPED_TIE])],
    ids=["unrelated-row", "skipped-tie"],
)
def test_analog_lint_reads_a_skipped_tie_by_its_rule_id(lint_edited_erc, skipped, said):
    """A frozen report carrying an unrelated skipped row whose reason mentions
    a tie lints clean, where the lint's search for the word counted it as a
    skipped tie; a real one is the record's mismatch (issue #1053)."""

    def skip_rows(report: dict) -> dict:
        report["erc_coverage"]["skipped"] = skipped
        return report

    path, findings = lint_edited_erc(skip_rows)

    assert findings_msg(findings, "analog-layout") == (
        []
        if said is None
        else [f"{path.name}: stages.erc.ties_skipped is [] but erc-supply-report.json says {said!r}"]
    )


@pytest.mark.parametrize(
    "erc_copy",
    [{}, {"erc_status": None, "erc_finding_count": None, "nets": None, "erc_coverage": None, "provenance": None}],
    ids=["empty", "null-sections"],
)
def test_analog_malformed_frozen_erc_report_is_a_finding_not_a_crash(lint_edited_erc, erc_copy):
    """A frozen report that is not an ERC envelope is reported against the
    record -- its missing substrate-isolation verdict first -- never raised
    (issue #1053)."""
    path, findings = lint_edited_erc(lambda _: erc_copy)

    messages = findings_msg(findings, "analog-layout")
    assert (
        f"{path.name}: frozen erc-supply-report.json did not decide substrate isolation "
        "(checked=[], inapplicable=[])"
    ) in messages
    assert (
        f"{path.name}: frozen erc-supply-report.json is not clean "
        "(erc_status=None, findings=None)"
    ) in messages
    assert (
        f"{path.name}: stages.erc.erc_status is 'clean' but erc-supply-report.json says None"
    ) in messages


@pytest.mark.parametrize(
    "mutate,expected",
    [
        (
            lambda m: m["stages"]["erc"]["deck"].update(name="gf180mcu"),
            "not the pinned SKY130 deck",
        ),
        (
            lambda m: m["stages"]["erc"]["deck"].update(content_hash="sha256:" + "0" * 64),
            "not the pinned SKY130 deck",
        ),
        (
            lambda m: m["stages"]["erc"]["isolation_layers"]["layers"].pop("dnwell"),
            "stages.erc.isolation_layers must record measured dnwell and nwell geometry",
        ),
        (
            lambda m: m["stages"]["erc"]["isolation_layers"].update(layers={"dnwell": None, "nwell": None}),
            "layers.dnwell must record layer",
        ),
        (
            lambda m: m["stages"]["erc"]["isolation_layers"]["layers"]["nwell"].update(layer="0/0"),
            "layers.nwell must record layer",
        ),
        (
            lambda m: m["stages"]["erc"]["isolation_layers"]["layers"]["nwell"].update(shape_count=-5),
            "nwell.shape_count must be a nonnegative integer",
        ),
        (
            lambda m: m["stages"]["erc"]["isolation_layers"]["layers"]["dnwell"].update(merged_polygons=-1),
            "dnwell.merged_polygons must be a nonnegative integer",
        ),
        (
            lambda m: m["stages"]["erc"]["isolation_layers"]["layers"]["nwell"].update(area_um2=-1),
            "nwell.area_um2 must be a nonnegative number",
        ),
        (
            lambda m: m["stages"]["erc"]["isolation_layers"]["layers"]["nwell"].pop("area_um2"),
            "nwell.area_um2 must be a nonnegative number",
        ),
        (lambda m: m["stages"].pop("lvs_curated"), "stages.lvs_curated is missing"),
    ],
)
def test_analog_substrate_isolation_record_requirements(analog_sandbox: Path, mutate, expected):
    findings = mutate_analog(analog_sandbox, mutate)
    assert any(expected in msg for msg in findings_msg(findings, "analog-layout")), findings.items


def test_analog_zero_isolation_layer_measurements_are_valid(analog_sandbox: Path):
    def mutate(m):
        m["stages"]["erc"]["isolation_layers"]["layers"]["dnwell"].update(
            shape_count=0, merged_polygons=0, area_um2=0.0
        )

    findings = mutate_analog(analog_sandbox, mutate)
    assert not any("isolation_layers" in msg for _, msg in findings.items), findings.items


def test_analog_undecidable_frozen_erc_envelope_fails_lint(lint_edited_erc):
    def undecide(report: dict) -> dict:
        report["provenance"]["deck"] = None
        report["provenance"].pop("substrate_bodies", None)
        report["erc_coverage"]["checked"] = [
            c for c in report["erc_coverage"]["checked"] if not c.startswith("erc.supply_short")
        ]
        report["erc_coverage"]["inapplicable"] = [
            {"id": "erc.supply_short", "reason": "substrate_isolation_undecidable", "missing": ["--deck"]}
        ]
        return report

    _, findings = lint_edited_erc(undecide)
    assert "analog-layout" in checks_in(findings)
    assert any("did not decide substrate isolation" in msg for _, msg in findings.items), findings.items


@pytest.mark.parametrize(("report", "dotted", "edited"), [
    ("erc-supply-report.json", ("stages", "erc", "erc_status"), "second read"),
    ("lvs-curated-report.json", ("stages", "lvs_curated", "power_connectivity"), {
        "status": "match", "reason": None}),
])
def test_analog_report_is_read_once_for_provenance_and_verdict(
    analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch, report, dotted, edited
):
    """One open per compared analog report: its provenance digest and the JSON
    the post-cutoff comparison uses come from the same bytes (issue #699).

    A second open would serve a report agreeing with the edited record, so the
    lint flags the disagreement only if the comparison reuses the bytes the
    digest was taken from.
    """
    path = sorted((analog_sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))[-1]
    meta = read_meta(path)
    target = check_records.REPO_ROOT / check_records.artifact_entry(meta, report)["path"]
    agreeing = json.loads(target.read_text(encoding="utf-8"))
    agreeing[dotted[-1]] = edited
    node = meta
    for part in dotted[:-1]:
        node = node[part]
    node[dotted[-1]] = edited
    real_open = Path.open
    opens: list[Path] = []

    def open_then_agree(self: Path, *args, **kwargs):
        if self != target:
            return real_open(self, *args, **kwargs)
        opens.append(self)
        if len(opens) == 1:
            return real_open(self, *args, **kwargs)
        data = json.dumps(agreeing).encode("utf-8")
        if "b" in (args[0] if args else kwargs.get("mode", "r")):
            return io.BytesIO(data)
        return io.TextIOWrapper(io.BytesIO(data), encoding="utf-8")

    monkeypatch.setattr(Path, "open", open_then_agree)
    findings = check_records.Findings()
    check_records.check_analog_layout(meta, path, findings, reads=check_records.FileReads())
    messages = findings_msg(findings, "analog-layout")
    assert len(opens) == 1, f"the lint opened {report} {len(opens)} time(s)"
    assert not any("has changed since this record" in msg for msg in messages), messages
    assert any(".".join(dotted) in msg and report in msg for msg in messages), messages


# --------------------------------------------------------------------------
# Rules 4 and 9f -- the PDK pin file is read once per lint (issue #714)
#
# Every analog layout record cites `sim/pdk-pins.json`, which rule 4 hashes
# and rule 9f parses. The lint reads it once, on demand, and both rules take
# that read, so a pin file replaced mid-lint cannot satisfy one check and
# betray the other -- and a lint that cites it nowhere never opens it.
# --------------------------------------------------------------------------
PIN_REL = "sim/pdk-pins.json"  # the path every analog record cites
ANALOG_EXPERIMENTS = ("analog-layout-differential_driver", "analog-layout-differential_receiver")
STALE_TAIL = " -- the record is stale; re-run the flow and mint a new record"


@pytest.fixture
def multi_analog_sandbox(sandbox: Path) -> Path:
    """The `sandbox` plus the current analog layout records of two experiments."""
    for experiment in ANALOG_EXPERIMENTS:
        copy_current_records(sandbox, experiment, kinds={check_records.RECORD_KIND_ANALOG_LAYOUT})
    return sandbox


def analog_record_names(sandbox: Path, standing: bool) -> set[str]:
    """File names of the analog records under `sandbox` that stand, or that are superseded."""
    names: set[str] = set()
    for records_dir in sorted(sandbox.glob("analog-layout-*/records")):
        paths = sorted(records_dir.glob("*.md"))
        superseded = check_records.superseded_record_ids([read_meta(p) for p in paths])
        names.update(p.name for p in paths if (p.stem not in superseded) == standing)
    return names


def pin_document(current: str, retired: list[dict] = ()) -> bytes:
    """A pin document accepting `current` and each of `retired`, as file bytes."""
    return json.dumps(
        {"current": {"open_pdks_commit": current}, "retired": list(retired)}
    ).encode("utf-8")


def serve_one_file(
    monkeypatch: pytest.MonkeyPatch, target: Path, served: dict[str, bytes | None]
) -> list[str]:
    """Make every open of `target` read `served["now"]`; return the opens.

    Each open's mode is appended, so a test can assert how many there were.
    `None` in `served["now"]` is a file that is gone: opening it raises
    `FileNotFoundError`, as it would if the path were not there. If provided,
    `served["after_first_open"]` becomes the file's state after its first open
    -- bytes a one-read lint never asks for. Changing `served["now"]` between
    two lints gives each lint its own file.
    """
    real_open = Path.open
    opens: list[str] = []

    def serving_open(self: Path, *args, **kwargs):
        if self != target:
            return real_open(self, *args, **kwargs)
        mode = args[0] if args else kwargs.get("mode", "r")
        opens.append(mode)
        data = served["now"]
        if len(opens) == 1 and "after_first_open" in served:
            served["now"] = served["after_first_open"]
        if data is None:
            raise FileNotFoundError(f"{self} is gone")
        if "b" in mode:
            return io.BytesIO(data)
        return io.TextIOWrapper(io.BytesIO(data), encoding="utf-8")

    monkeypatch.setattr(Path, "open", serving_open)
    return opens


def serve_pdk_pins(
    monkeypatch: pytest.MonkeyPatch, served: dict[str, bytes | None]
) -> list[str]:
    """`serve_one_file` for the PDK pin file, `sim/pdk-pins.json`."""
    return serve_one_file(monkeypatch, check_records.ANALOG_PDK_PINS, served)


@pytest.mark.parametrize("file_removed", [False, True], ids=["replaced", "removed"])
def test_pdk_pin_file_is_read_and_parsed_once_per_lint(
    multi_analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch, file_removed: bool
):
    """One open and one parse of `sim/pdk-pins.json` serve every record.

    The one open serves a pin file whose current commit is nobody's, where
    a later open would find the file gone or the committed bytes. A record
    is flagged only if the freshness digest and the revision verdict both come
    from the first read -- and the superseded records, exempt from freshness,
    still get the date-sensitive revision check.
    """
    first_bytes = pin_document("0" * 40)
    replacement = None if file_removed else check_records.ANALOG_PDK_PINS.read_bytes()
    opens = serve_pdk_pins(monkeypatch, {"now": first_bytes, "after_first_open": replacement})
    pin_text = first_bytes.decode("utf-8")
    loads = json.loads
    parses = 0

    def count_pin_parses(text, *args, **kwargs):
        nonlocal parses
        if text == pin_text:
            parses += 1
        return loads(text, *args, **kwargs)

    monkeypatch.setattr(json, "loads", count_pin_parses)

    code, findings = run_lint(multi_analog_sandbox)

    assert code == 1
    assert opens == ["rb"], f"the lint opened the pin file {len(opens)} time(s)"
    assert parses == 1
    standing = analog_record_names(multi_analog_sandbox, standing=True)
    superseded = analog_record_names(multi_analog_sandbox, standing=False)
    assert standing and superseded, "the fixture must hold standing and superseded records"
    revisions = [m for tag, m in findings.items if "is not a pin" in m]
    stale = findings_msg(findings, "freshness")
    assert {m.split(":")[0] for m in revisions} == superseded | standing
    assert {m.split(":")[0] for m in stale} == standing
    first_read = sha256_bytes(first_bytes)
    assert all(
        f"provenance input {PIN_REL} has changed since this record was written (recorded " in m
        and f", now {first_read}){STALE_TAIL}" in m
        for m in stale
    ), stale
    assert len(findings.items) == len(revisions) + len(stale), findings.items


def test_each_lint_reads_the_pdk_pin_file_for_itself(
    multi_analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """The read lives one lint: the next lint in the same process reads again.

    Nothing may survive on the module between `main` calls, or one lint's pin
    document would judge every later one.
    """
    real = check_records.ANALOG_PDK_PINS.read_bytes()
    served = {"now": pin_document("0" * 40)}
    opens = serve_pdk_pins(monkeypatch, served)

    assert run_lint(multi_analog_sandbox)[0] == 1
    served["now"] = real
    code, findings = run_lint(multi_analog_sandbox)

    assert code == 0, findings.items
    assert opens == ["rb", "rb"]


def test_digital_only_lint_never_opens_the_pdk_pin_file(sandbox: Path, monkeypatch):
    """On demand means absent: no analog record, no citation, no open."""
    opens = serve_pdk_pins(monkeypatch, {"now": pin_document("0" * 40)})
    assert not any(
        PIN_REL in p.read_text(encoding="utf-8") for p in sandbox.rglob("*.md")
    ), "the sandbox must not cite the pin file for this test to mean anything"

    code, findings = run_lint(sandbox)

    assert code == 0, findings.items
    assert opens == []


def test_missing_pdk_pin_file_fails_standing_records_only(
    analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A gone pin file is still reported -- by rule 4, for standing records.

    Rule 9f has nothing to judge by and stays quiet; a superseded record keeps
    its freshness exemption. A record behind the first must not find the
    committed file in place of the one the lint saw gone.
    """
    opens = serve_pdk_pins(
        monkeypatch, {"now": None, "after_first_open": check_records.ANALOG_PDK_PINS.read_bytes()}
    )

    code, findings = run_lint(analog_sandbox)

    assert code == 1
    assert opens == ["rb"], "a missing file, too, is attempted at most once"
    assert findings_msg(findings, "analog-layout") == []
    stale = findings_msg(findings, "freshness")
    assert {m.split(":")[0] for m in stale} == analog_record_names(analog_sandbox, standing=True)
    assert all(f"provenance input {PIN_REL} no longer exists -- " in m for m in stale), stale
    assert len(findings.items) == len(stale), findings.items


def test_changed_pdk_pin_digest_fails_freshness_and_not_the_revision_verdict(
    analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A shared read is not a shared verdict: rule 4 judges the bytes, 9f the document.

    Re-indented, the pin document still accepts every record's commit while
    its digest matches none: a standing record goes stale, a superseded one
    keeps its exemption, and neither is a revision finding.
    """
    path = sorted((analog_sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))[-1]
    meta = read_meta(path)
    real = check_records.ANALOG_PDK_PINS.read_bytes()
    reindented = json.dumps(json.loads(real), indent=4).encode("utf-8")
    serve_file(monkeypatch, check_records.ANALOG_PDK_PINS, reindented)
    reads = check_records.FileReads()
    recorded = next(e["content_hash"] for e in meta["provenance"]["inputs"] if e["path"] == PIN_REL)
    assert reads.digest(check_records.ANALOG_PDK_PINS) != recorded
    assert reads.json(check_records.ANALOG_PDK_PINS) == json.loads(real)

    def verdicts(superseded: set[str]) -> list[tuple[str, str]]:
        findings = check_records.Findings()
        check_records.check_freshness(meta, path, findings, superseded, reads=reads)
        check_records.check_analog_layout(meta, path, findings, reads=reads)
        return findings.items

    assert verdicts(set()) == [(
        "freshness",
        f"{path.name}: provenance input {PIN_REL} has changed since this record was written "
        f"(recorded {recorded}, now {sha256_bytes(reindented)}){STALE_TAIL}",
    )]
    assert verdicts({meta["record_id"]}) == []


def test_retired_pdk_pin_is_accepted_only_through_its_records_through(
    analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """Rule 9f keeps the pin dates: a retired commit passes through its last day only."""
    path = sorted((analog_sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))[-1]
    meta = read_meta(path)
    day = date.fromisoformat(meta["record_id"][:8])
    through, after = ((day + timedelta(days=n)).strftime("%Y%m%d") for n in (0, 1))
    retired = "c" * 40
    serve_file(
        monkeypatch,
        check_records.ANALOG_PDK_PINS,
        pin_document("0" * 40, [{"open_pdks_commit": retired, "records_through": through}]),
    )
    reads = check_records.FileReads()

    def revision_findings(commit: str, day_: str) -> list[str]:
        edited = copy.deepcopy(meta)
        edited["record_id"] = day_ + meta["record_id"][8:]
        edited["provenance"]["pdk"]["open_pdks_commit"] = commit
        findings = check_records.Findings()
        check_records.check_analog_layout(edited, path, findings, reads=reads)
        return [m for m in findings_msg(findings, "analog-layout") if "is not a pin" in m]

    refused = [
        f"{path.name}: provenance.pdk.open_pdks_commit {retired} is not a pin {PIN_REL} accepts "
        "for this record's date (the decks and models must match the pinned PDK)"
    ]
    assert revision_findings(retired, through) == []
    assert revision_findings(retired, after) == refused
    assert revision_findings("0" * 40, after) == []


@pytest.mark.parametrize("data", [b"{not json", b"[]", b"null", b'"current"', b"\xff"])
def test_pdk_pin_file_that_is_not_a_json_object_is_a_finding_not_a_crash(
    analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch, data: bytes
):
    """The revision check cannot judge by a document that is not an object.

    The lint used to crash on such a file; it now reports, per record, the
    commit it could not check.
    """
    path = sorted((analog_sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))[-1]
    meta = read_meta(path)
    serve_file(monkeypatch, check_records.ANALOG_PDK_PINS, data)

    findings = check_records.Findings()
    check_records.check_analog_layout(meta, path, findings, reads=check_records.FileReads())

    commit = meta["provenance"]["pdk"]["open_pdks_commit"]
    assert findings_msg(findings, "analog-layout") == [
        f"{path.name}: {PIN_REL} is not a JSON object, so provenance.pdk.open_pdks_commit "
        f"{commit} cannot be checked against a pin"
    ]


@pytest.mark.parametrize("data", [pin_document("0" * 40), b"\xff"], ids=["json", "invalid-utf8"])
def test_equivalent_pin_citations_in_a_digital_record_share_one_read(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch, data: bytes
):
    """Freshness uses the digest for equivalent paths even if decoding fails."""
    path = standing_record(sandbox)
    meta = read_meta(path)
    recorded = sha256_bytes(check_records.ANALOG_PDK_PINS.read_bytes())
    serve_file(monkeypatch, check_records.ANALOG_PDK_PINS, data)
    inputs = meta["provenance"]["inputs"]
    citations = (PIN_REL, "./sim/pdk-pins.json", "sim//pdk-pins.json")
    inputs.extend({"path": rel, "content_hash": recorded} for rel in citations)
    findings = check_records.Findings()

    check_records.check_freshness(meta, path, findings, superseded=set(), reads=check_records.FileReads())

    assert sha256_bytes(data) != recorded
    digest = sha256_bytes(data)
    assert findings_msg(findings, "freshness") == [
        f"{path.name}: provenance input {rel} has changed since this record was written "
        f"(recorded {recorded}, now {digest}){STALE_TAIL}"
        for rel in citations
    ]


@pytest.fixture
def unfrozen_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    """Have the lint ask rule 4 of the `smoke-utmi_stub` records for one test.

    In production that experiment is frozen (`check_records.FROZEN_EXPERIMENTS`,
    #1013: its driver is retired) and the lint never sends its records to
    rule 4. It is still the compact fixture for the rule-4 read-sharing tests
    below: every one of its records cites the six stub templates,
    `corners.json` and the coverage document, so a test can serve a document
    and watch every citation be judged by that one read. Those tests lift the
    freeze and corrupt the sandbox; the mechanics they pin are the same for
    any record the lint does ask. What the lint does with the freeze in place
    is pinned in the Freshness section.
    """
    monkeypatch.setattr(check_records, "FROZEN_EXPERIMENTS", frozenset())


# --------------------------------------------------------------------------
# Condition 3, rules 4 and 6 -- the corner matrix and the DRC deck coverage
# document are read once per lint (issue #761)
#
# The records cite `flow/corners.json` in `provenance.inputs`; the full-flow
# and physical ones also cite `flow/drc-deck-coverage.json`. Rule 4
# hashes each citation; the corner matrix rule and rule 6 judge by the
# documents `main` parsed at startup. All three take the lint's one read of
# each, so a document replaced mid-lint cannot be applied as one version and
# attested to as another. A citation of the loaded document uses its digest,
# and a citation of a separate file is read for what it is.
# --------------------------------------------------------------------------
FLOW_DOCUMENTS = ("flow/corners.json", "flow/drc-deck-coverage.json")
each_flow_document = pytest.mark.parametrize("rel", FLOW_DOCUMENTS, ids=lambda rel: Path(rel).name)


def records_citing(flow_dir: Path, rel: str) -> list[str]:
    """File names of the records under `flow_dir` that rule 4 asks about `rel`.

    The standing records of every experiment that is not frozen: rule 4 skips
    a superseded record, and `lint_experiment` keeps a `FROZEN_EXPERIMENTS`
    experiment from it entirely. Only records whose `provenance.inputs` cite
    `rel` are named, once per citation: rule 4 reports one finding per
    citation, so a caller comparing against them needs no second count.
    """
    names: list[str] = []
    for records_dir in sorted(flow_dir.glob("*/records")):
        if records_dir.parent.name in check_records.FROZEN_EXPERIMENTS:
            continue
        paths = sorted(records_dir.glob("*.md"))
        metas = [read_meta(p) for p in paths]
        superseded = check_records.superseded_record_ids(metas)
        for path, meta in zip(paths, metas):
            if path.stem in superseded:
                continue
            inputs = meta["provenance"]["inputs"]
            names += [path.name for e in inputs if isinstance(e, dict) and e.get("path") == rel]
    return names


def serve_flow_documents(
    monkeypatch: pytest.MonkeyPatch,
    served: dict[Path, bytes],
    after_first_open: dict[Path, bytes] | None = None,
) -> list[Path]:
    """Make every open of each document in `served` read those bytes; return the opens.

    Each open is appended to the returned list in order, so a test can assert
    how many there were. `served[path]` is looked up on every open, so a test
    may change it between two lints and give each its own file. A path in
    `after_first_open` reads `served[path]` on its first open and those bytes
    from its second open on.
    """
    real_open = Path.open
    later = after_first_open or {}
    opens: list[Path] = []

    def serving_open(self: Path, *args, **kwargs):
        mode = args[0] if args else kwargs.get("mode", "r")
        if self not in served or any(flag in mode for flag in "wax+"):
            return real_open(self, *args, **kwargs)
        opens.append(self)
        data = served[self]
        if self in later and opens.count(self) == 1:
            served[self] = later[self]
        if "b" in mode:
            return io.BytesIO(data)
        return io.TextIOWrapper(io.BytesIO(data), encoding="utf-8")

    monkeypatch.setattr(Path, "open", serving_open)
    return opens


@each_flow_document
def test_flow_document_is_read_once_per_lint(monkeypatch: pytest.MonkeyPatch, rel: str):
    """One open of the document serves rules 3, 4 and 6 for every record.

    The one open serves the committed JSON with a newline appended: another
    file, the same document, so the rules that judge by it stay quiet. From
    the second open on the committed bytes are back, so a rule 4 that read for
    itself would find every pin intact: a standing record goes stale only
    because the lint compares against the bytes it parsed, and a superseded
    record keeps its freshness exemption.
    """
    document = FLOW_DIR / Path(rel).name
    committed = document.read_bytes()
    served = {document: committed + b"\n"}
    opens = serve_flow_documents(monkeypatch, served, {document: committed})
    standing = records_citing(FLOW_DIR, rel)
    assert len(standing) > 1, "fixture: several standing records must cite the document"

    code, findings = run_lint(FLOW_DIR)

    assert code == 1
    assert opens == [document], f"the lint opened {rel} {len(opens)} time(s)"
    stale = findings_msg(findings, "freshness")
    assert {m.split(":")[0] for m in stale} == set(standing)
    assert all(
        f"provenance input {rel} has changed since this record was written (recorded " in m
        and f", now {sha256_bytes(committed + b'\n')}){STALE_TAIL}" in m
        for m in stale
    ), stale
    assert len(findings.items) == len(stale), findings.items


@each_flow_document
def test_each_lint_reads_the_flow_document_for_itself(monkeypatch: pytest.MonkeyPatch, rel: str):
    """The read lives one lint: the next lint in the same process reads again.

    Nothing may survive on the module between `main` calls, or one lint's
    document would go on judging -- and hashing for -- every later one.
    """
    document = FLOW_DIR / Path(rel).name
    committed = document.read_bytes()
    served = {document: committed + b"\n"}
    opens = serve_flow_documents(monkeypatch, served)

    assert run_lint(FLOW_DIR)[0] == 1
    served[document] = committed
    code, findings = run_lint(FLOW_DIR)

    assert code == 0, findings.items
    assert opens == [document, document]


@each_flow_document
@pytest.mark.parametrize("citation_kind", ["alternate-flow-dir", "parent-component"])
def test_citations_of_the_loaded_flow_document_use_its_first_read(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch, rel: str, citation_kind: str, unfrozen_stub: None
):
    repo_root = sandbox.parent
    monkeypatch.setattr(check_records, "REPO_ROOT", repo_root)
    for name in ("rtl", "layout", "verification"):
        (repo_root / name).symlink_to(REPO_ROOT / name, target_is_directory=True)
    artifacts = Path("smoke-utmi_stub/artifacts")
    (sandbox / artifacts).symlink_to(FLOW_DIR / artifacts, target_is_directory=True)

    name = Path(rel).name
    if citation_kind == "alternate-flow-dir":
        flow_dir = repo_root / "alternate-flow"
        shutil.copytree(sandbox, flow_dir, symlinks=True)
        citation = f"{flow_dir.name}/{name}"
    else:
        flow_dir = sandbox
        (flow_dir / "tests").mkdir()
        citation = f"flow/tests/../{name}"

    document = flow_dir / name
    committed = document.read_bytes()
    first_read = committed + b"\n"
    recorded = sha256_bytes(committed)
    record = standing_record(flow_dir)
    meta = read_meta(record)
    entry = next(e for e in meta["provenance"]["inputs"] if e["path"] == rel)
    assert entry["content_hash"] == recorded
    entry["path"] = citation
    write_meta(record, meta)
    run_flow.rebuild_manifest(record.parent)

    served = {document: first_read}
    if repo_root / citation != document:
        served[repo_root / citation] = committed
    opens = serve_flow_documents(monkeypatch, served, {document: committed})

    code, findings = run_lint(flow_dir)

    expected = (
        f"{record.name}: provenance input {citation} has changed since this record was written "
        f"(recorded {recorded}, now {sha256_bytes(first_read)}){STALE_TAIL}"
    )
    assert code == 1, findings.items
    expected_records = {record.name}
    if flow_dir == sandbox:
        expected_records.update(records_citing(flow_dir, rel))
    stale = findings_msg(findings, "freshness")
    assert expected in stale
    assert {message.split(":")[0] for message in stale} == expected_records
    assert len(findings.items) == len(stale)
    assert opens == [document]


@each_flow_document
def test_flow_document_citation_through_a_non_directory_is_missing(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch, rel: str
):
    """`corners.json/../corners.json` resolves to the loaded document but names no file."""
    monkeypatch.setattr(check_records, "REPO_ROOT", sandbox.parent)
    name = Path(rel).name
    reads = check_records.FileReads()
    document = reads.digest(sandbox / name)
    assert document is not None, "fixture: the lint must have the document loaded"
    citation = f"flow/{name}/../{name}"
    meta = {"provenance": {"inputs": [{"path": citation, "content_hash": document}]}}
    record = standing_record(sandbox)
    findings = check_records.Findings()

    check_records.check_freshness(meta, record, findings, reads=reads)

    assert findings.items == [
        ("freshness", f"{record.name}: provenance input {citation} no longer exists -- "
         "the record cites a file that is gone")
    ]


@each_flow_document
def test_an_alternate_flow_dir_never_vouches_for_a_citation_of_the_repo_document(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch, rel: str, unfrozen_stub: None
):
    """Under an alternate `--flow-dir` a citation names the repo's file, and only that file.

    The sandbox's document is the committed JSON re-indented: the same rules,
    another digest. Its records cite the repo's document by its committed
    digest and must not go stale because the lint loaded a different file of
    that name -- nor escape: when the repo's file no longer hashes to the
    pin, the finding names that file's digest.
    """
    document = FLOW_DIR / Path(rel).name
    committed = document.read_bytes()
    reindented = json.dumps(json.loads(committed), indent=4).encode("utf-8")
    (sandbox / document.name).write_bytes(reindented)
    served = {document: committed}
    serve_flow_documents(monkeypatch, served)
    standing = records_citing(sandbox, rel)
    assert standing, "fixture: a standing record must cite the document"
    assert sha256_bytes(reindented) != sha256_bytes(committed)

    code, findings = run_lint(sandbox)

    assert code == 0, findings.items

    served[document] = committed + b"\n"
    code, findings = run_lint(sandbox)

    assert code == 1
    stale = findings_msg(findings, "freshness")
    assert {m.split(":")[0] for m in stale} == set(standing)
    assert all(
        f"provenance input {rel} has changed since this record was written (recorded " in m
        and f", now {sha256_bytes(committed + b'\n')}){STALE_TAIL}" in m
        for m in stale
    ), stale
    assert len(findings.items) == len(stale), findings.items


# --------------------------------------------------------------------------
# Rules 4 and 7 -- the request templates are read once per lint (issue #781)
#
# The digital records cite their stage's `flow/request-*.json` template in
# `provenance.inputs`. Rule 7 and the corner pass decode every template at
# startup, and rule 4 used to open and hash it again for each standing record
# citing it, so a template replaced in between was validated as one file and
# attested as another. Rule 7 and rule 4 now take the lint's one read of each
# template, as the corner matrix and DRC coverage rules do of theirs.
# --------------------------------------------------------------------------
REQUEST_TEMPLATES = tuple(sorted(p.name for p in FLOW_DIR.glob("request-*.json")))
# One template the corner pass also judges, and one it does not. Both are the
# real top's: a standing record must cite the template for it to go stale, and
# the stub's are cited by frozen records only.
REQUEST_LIFETIME_TEMPLATES = ("request-sta-usb_utmi_top.json", "request-extract-usb_utmi_top.json")
# The retired stub driver's templates: committed, rule-7 validated, and cited
# by frozen records only.
STUB_REQUEST_TEMPLATES = frozenset(
    name for name in REQUEST_TEMPLATES if name.endswith("-utmi_stub.json")
)
assert STUB_REQUEST_TEMPLATES, "the stub request templates are gone from flow/"


def sandbox_as_repo_root(sandbox: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Make the sandbox's parent stand in for the repository root.

    A record cites its inputs relative to `REPO_ROOT`, so with `REPO_ROOT` at
    the sandbox's parent its `flow/<template>` citation names the sandbox's
    copy -- the file the lint loads. The rest of what a smoke record cites is
    linked in from the real repository.
    """
    repo_root = sandbox.parent
    monkeypatch.setattr(check_records, "REPO_ROOT", repo_root)
    for name in ("rtl", "layout", "verification"):
        (repo_root / name).symlink_to(REPO_ROOT / name, target_is_directory=True)
    artifacts = Path("smoke-utmi_stub/artifacts")
    (sandbox / artifacts).symlink_to(FLOW_DIR / artifacts, target_is_directory=True)
    return repo_root


def test_request_templates_are_read_once_per_lint(monkeypatch: pytest.MonkeyPatch):
    """One open of each request serves rules 4 and 7 and the corner pass for every record.

    The one open serves the committed JSON with a newline appended: the same
    document, so the schema and PDK checks stay quiet, and from a second open
    on the committed bytes would be back, with every pin intact. A standing
    record goes stale only because the lint compares its citation against the
    bytes it decoded. Each template has its own digest, so one lint judges all
    of them.

    Rule 7 still loads every committed template, the stub's among them; only
    a record the lint asks freshness of can go stale on one, and the stub's
    templates are cited by its frozen records alone.
    """
    documents = [FLOW_DIR / name for name in REQUEST_TEMPLATES]
    committed = {document: document.read_bytes() for document in documents}
    served = {document: data + b"\n" for document, data in committed.items()}
    opens = serve_flow_documents(monkeypatch, served, committed)

    code, findings = run_lint(FLOW_DIR)

    assert code == 1
    assert sorted(opens) == documents, "a template was not opened exactly once"
    stale = findings_msg(findings, "freshness")
    expected = 0
    for document, data in committed.items():
        rel = f"flow/{document.name}"
        citations = records_citing(FLOW_DIR, rel)
        if document.name in STUB_REQUEST_TEMPLATES:
            assert citations == [], f"a frozen record is asked freshness of {rel}"
            continue
        assert citations, f"fixture: a standing record must cite {rel}"
        expected += len(citations)
        of_template = [
            m
            for m in stale
            if f"provenance input {rel} has changed since this record was written (recorded " in m
            and f", now {sha256_bytes(data + b'\n')}){STALE_TAIL}" in m
        ]
        assert sorted(m.split(":")[0] for m in of_template) == sorted(citations), (rel, stale)
    assert expected, "fixture: no live record cites a template"
    assert len(findings.items) == len(stale) == expected, findings.items


@pytest.mark.parametrize("name", REQUEST_LIFETIME_TEMPLATES)
def test_each_lint_reads_the_request_template_for_itself(
    monkeypatch: pytest.MonkeyPatch, name: str
):
    """The read lives one lint: the next lint in the same process reads again.

    Nothing may survive on the module between `main` calls, or one lint's
    request would go on judging -- and hashing for -- every later one.
    """
    document = FLOW_DIR / name
    committed = document.read_bytes()
    served = {document: committed + b"\n"}
    opens = serve_flow_documents(monkeypatch, served)

    assert run_lint(FLOW_DIR)[0] == 1
    served[document] = committed
    code, findings = run_lint(FLOW_DIR)

    assert code == 0, findings.items
    assert opens == [document, document]


def test_an_alternate_flow_dir_never_vouches_for_a_citation_of_the_repo_request(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch, unfrozen_stub: None
):
    """Under an alternate `--flow-dir` a citation names the repo's template, and only that file.

    The sandbox's template is the committed JSON re-indented: the same
    document, another digest. Its records cite the repo's template by its
    committed digest and must not go stale because the lint loaded a
    different file of that name -- nor escape: when the repo's file no
    longer hashes to the pin, the finding names that file's digest.
    """
    rel = "flow/request-sta-utmi_stub.json"
    document = FLOW_DIR / Path(rel).name
    committed = document.read_bytes()
    reindented = json.dumps(json.loads(committed), indent=4).encode("utf-8")
    (sandbox / document.name).write_bytes(reindented)
    served = {document: committed}
    serve_flow_documents(monkeypatch, served)
    citations = records_citing(sandbox, rel)
    assert citations, "fixture: a standing record must cite the template"
    assert sha256_bytes(reindented) != sha256_bytes(committed)

    code, findings = run_lint(sandbox)

    assert code == 0, findings.items

    served[document] = committed + b"\n"
    code, findings = run_lint(sandbox)

    assert code == 1
    stale = findings_msg(findings, "freshness")
    assert sorted(m.split(":")[0] for m in stale) == sorted(citations)
    assert all(
        f"provenance input {rel} has changed since this record was written (recorded " in m
        and f", now {sha256_bytes(committed + b'\n')}){STALE_TAIL}" in m
        for m in stale
    ), stale
    assert len(findings.items) == len(stale), findings.items


@pytest.mark.parametrize("symlink_at", ["load-path", "citation"])
def test_request_citations_use_the_first_read_through_symlinks(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch, symlink_at: str, unfrozen_stub: None
):
    """Every citation gets the bytes read for schema validation through either spelling."""
    repo_root = sandbox_as_repo_root(sandbox, monkeypatch)
    name = "request-sta-utmi_stub.json"
    document = sandbox / name
    citation = f"flow/{name}"

    if symlink_at == "load-path":
        flow_dir = repo_root / "alternate-flow"
        shutil.copytree(sandbox, flow_dir, symlinks=True)
        alias = flow_dir / name
        alias.unlink()
        alias.symlink_to(document)
    else:
        flow_dir = sandbox
        alias = sandbox / "sta-template.json"
        alias.symlink_to(document.name)
        records_dir = flow_dir / "smoke-utmi_stub" / "records"
        for record in records_dir.glob("*.md"):
            meta = read_meta(record)
            for entry in meta["provenance"]["inputs"]:
                if entry["path"] == citation:
                    entry["path"] = f"flow/{alias.name}"
            write_meta(record, meta)
        run_flow.rebuild_manifest(records_dir)
        citation = f"flow/{alias.name}"

    citations = records_citing(flow_dir, citation)
    assert len(citations) > 1, "fixture: several standing records must cite the template"
    committed = document.read_bytes()
    first_read = committed + b"\n"
    document.write_bytes(first_read)
    replacement = repo_root / "committed-request.json"
    replacement.write_bytes(committed)
    real_open = Path.open
    opens: list[Path] = []

    def open_then_restore(self: Path, *args, **kwargs):
        handle = real_open(self, *args, **kwargs)
        if self in (document, alias):
            opens.append(self)
            if len(opens) == 1:
                os.replace(replacement, document)
        return handle

    monkeypatch.setattr(Path, "open", open_then_restore)
    code, findings = run_lint(flow_dir)

    assert (code, len(opens)) == (1, 1), (opens, findings.items)
    expected = [
        (
            "freshness",
            f"{record}: provenance input {citation} has changed since this record was written "
            f"(recorded {sha256_bytes(committed)}, now {sha256_bytes(first_read)}){STALE_TAIL}",
        )
        for record in citations
    ]
    assert sorted(findings.items) == sorted(expected)


def test_a_loaded_request_answers_every_citation_that_names_its_file(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """Rule 4 answers a citation from the loaded request's bytes only when it names that file.

    The plain path, a redundant `..` and a leading `.` all name the sandbox's
    template, which the lint loaded with a newline appended: each goes stale
    against those bytes, once read. Another flow document, a same-named file
    somewhere else and a path that does not resolve are read or looked for on
    their own, and a non-string is nobody's to hash.
    """
    monkeypatch.setattr(check_records, "REPO_ROOT", sandbox.parent)
    name = "request-sta-utmi_stub.json"
    (sandbox / "tests").mkdir()
    document = sandbox / name
    committed = document.read_bytes()
    document.write_bytes(committed + b"\n")
    elsewhere = sandbox.parent / "layout" / name
    elsewhere.parent.mkdir()
    another_file = b"{}\n"
    elsewhere.write_bytes(another_file)
    opens = count_opens(monkeypatch, document, elsewhere)
    reads = check_records.FileReads()
    check_records.load_requests(sandbox.resolve(), [name], reads)
    vouched = [f"flow/{name}", f"flow/tests/../{name}", f"./flow/{name}"]
    entries = [{"path": rel, "content_hash": sha256_bytes(committed)} for rel in vouched] + [
        {"path": "flow/corners.json", "content_hash": sha256_bytes((sandbox / "corners.json").read_bytes())},
        {"path": f"layout/{name}", "content_hash": "sha256:" + "0" * 64},
        {"path": f"flow/missing/{name}", "content_hash": "sha256:" + "0" * 64},
        {"path": 7, "content_hash": "sha256:" + "0" * 64},
    ]
    meta = {"provenance": {"inputs": entries}}
    record = sandbox / "record.md"
    findings = check_records.Findings()

    check_records.check_freshness(meta, record, findings, reads=reads)

    assert findings.items == [
        *[
            (
                "freshness",
                f"{record.name}: provenance input {rel} has changed since this record was written "
                f"(recorded {sha256_bytes(committed)}, now {sha256_bytes(committed + b'\n')}){STALE_TAIL}",
            )
            for rel in vouched
        ],
        (
            "freshness",
            f"{record.name}: provenance input layout/{name} has changed since this record was written "
            f"(recorded {'sha256:' + '0' * 64}, now {sha256_bytes(another_file)}){STALE_TAIL}",
        ),
        (
            "freshness",
            f"{record.name}: provenance input flow/missing/{name} no longer exists -- "
            "the record cites a file that is gone",
        ),
    ], findings.items
    assert sorted(opens) == [document, elsewhere]


def test_a_missing_active_request_is_reported_by_both_rules(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch, unfrozen_stub: None
):
    """A template the lint cannot load still fails every standing record citing it.

    Rule 7 says the request is missing; rule 4, with no digest to compare,
    goes on saying each citation's file is gone rather than passing silently.
    """
    name = "request-sta-utmi_stub.json"
    rel = f"flow/{name}"
    sandbox_as_repo_root(sandbox, monkeypatch)
    citations = records_citing(sandbox, rel)
    assert citations, "fixture: a standing record must cite the template"
    (sandbox / name).unlink()

    code, findings = run_lint(sandbox)

    assert code == 1
    assert findings_msg(findings, "request") == [
        f"{name} is missing -- every stage must be committed data"
    ]
    assert findings_msg(findings, "freshness") == [
        f"{record}: provenance input {rel} no longer exists -- "
        "the record cites a file that is gone"
        for record in citations
    ]
    assert len(findings.items) == len(citations) + 1, findings.items


def test_a_malformed_active_request_stales_its_citations_by_the_bytes_rejected(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch, unfrozen_stub: None
):
    """Rule 7 rejects some bytes; rule 4 hashes those same bytes.

    The template's first open serves bytes that are not JSON and later opens
    would serve the committed ones. Rule 7 reports the parse error, and every
    standing citation goes stale against the digest of the rejected bytes --
    where a second read would have found them clean against the committed file.
    """
    name = "request-sta-utmi_stub.json"
    rel = f"flow/{name}"
    sandbox_as_repo_root(sandbox, monkeypatch)
    citations = records_citing(sandbox, rel)
    assert citations, "fixture: a standing record must cite the template"
    document = sandbox.resolve() / name
    committed = document.read_bytes()
    malformed = b"{not json"
    document.write_bytes(malformed)
    served = {document: malformed}
    opens = serve_flow_documents(monkeypatch, served, {document: committed})

    code, findings = run_lint(sandbox)

    assert code == 1
    assert opens == [document]
    with pytest.raises(json.JSONDecodeError) as rejected:
        json.loads(malformed)
    assert findings_msg(findings, "request") == [f"{name}: not valid JSON: {rejected.value}"]
    stale = findings_msg(findings, "freshness")
    assert sorted(m.split(":")[0] for m in stale) == sorted(citations)
    assert all(
        f"provenance input {rel} has changed since this record was written (recorded " in m
        and f", now {sha256_bytes(malformed)}){STALE_TAIL}" in m
        for m in stale
    ), stale
    assert len(findings.items) == len(stale) + 1, findings.items


@pytest.mark.parametrize("kind", ["missing", "malformed"])
def test_an_unusable_active_request_fails_the_cli(sandbox: Path, kind: str):
    """The entry point CI runs reports an unusable active template and exits 1.

    The records cite the repository's own templates, intact here, so the
    report holds rule 7's diagnostic alone -- printed, with no traceback.
    """
    name = "request-drc-utmi_stub.json"
    path = sandbox / name
    if kind == "missing":
        path.unlink()
    else:
        path.write_text("{not json", encoding="utf-8")
    diagnostic = {
        "missing": f"{name} is missing -- every stage must be committed data",
        "malformed": f"{name}: not valid JSON: ",
    }[kind]

    completed = run_cli(sandbox)

    assert completed.returncode == 1
    assert "FAIL -- 1 finding(s):" in completed.stdout
    assert diagnostic in completed.stdout, completed.stdout
    assert completed.stderr == "", completed.stderr


@pytest.mark.parametrize("link_target", [
    "sta.json/",
    # This STA template sorts before the smoke request, so it is already cached.
    "corners.json/../request-sta-clk_144-usb_utmi_top.json",
])
def test_unusable_request_symlink_fails_the_cli(sandbox: Path, link_target: str):
    request = sandbox / "request-sta-utmi_stub.json"
    request.rename(sandbox / Path(link_target).name)
    request.symlink_to(link_target)

    completed = run_cli(sandbox)

    assert completed.returncode == 1, completed.stdout
    assert "FAIL -- 1 finding(s):" in completed.stdout
    assert f"[request]  {request.name}: cannot read request" in completed.stdout
    assert completed.stderr == "", completed.stderr


# --------------------------------------------------------------------------
# The one-read rule -- `FileReads` (issue #947)
#
# Every file the lint reads goes through one `FileReads` per invocation. The
# first ask for a path settles it for the whole run -- its bytes, its digest,
# its JSON, or that it named no file -- and every spelling of the file shares
# that read. It gives up #790's per-record re-check: a path repointed or a
# file changed while the lint runs is judged as the first read saw it, and
# the next lint is what sees the change. These tests state the rule on one
# file; `test_no_file_is_read_twice_in_one_lint` shows the lint keeps it
# across the committed tree.
# --------------------------------------------------------------------------
def spellings_of_one_file(tmp_path: Path) -> dict[str, Path]:
    """`<tmp_path>/document.json` under three spellings: its own, through a real `..`, through a symlink."""
    (tmp_path / "tests").mkdir()
    document = tmp_path / "document.json"
    document.write_bytes(b'{"read": "on disk"}\n')
    (tmp_path / "alias.json").symlink_to(document.name)
    return {
        "load-path": document,
        "parent-component": tmp_path / "tests" / ".." / "document.json",
        "symlink": tmp_path / "alias.json",
    }


SPELLINGS = ("load-path", "parent-component", "symlink")


@pytest.mark.parametrize("first", SPELLINGS)
@pytest.mark.parametrize("then", ["load-path", "parent-component", "symlink"])
def test_every_spelling_of_a_file_shares_its_first_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first: str, then: str
):
    """Whichever spelling asks first reads the file once; every other gets that read."""
    paths = spellings_of_one_file(tmp_path)
    document = paths["load-path"]
    opens = count_opens(monkeypatch, *paths.values())
    reads = check_records.FileReads()

    digest = reads.digest(paths[first])
    document.write_bytes(b'{"read": "edited"}\n')

    assert digest == sha256_bytes(b'{"read": "on disk"}\n')
    assert reads.digest(paths[then]) == digest
    assert reads.json(paths[then]) == {"read": "on disk"}
    assert len(opens) == 1, f"the lint opened the file {len(opens)} time(s)"


def test_a_spelling_that_names_no_file_is_missing_even_when_it_resolves_to_a_read_file(
    tmp_path: Path,
):
    """`document.json/../document.json` collapses to the document, but cannot be opened."""
    document = spellings_of_one_file(tmp_path)["load-path"]
    through = tmp_path / "document.json" / ".." / "document.json"
    assert through.resolve() == document.resolve()
    reads = check_records.FileReads()
    assert reads.digest(document) is not None

    assert reads.digest(through) is None
    assert reads.text(through) is None
    with pytest.raises(NotADirectoryError):
        reads.json(through)
    assert reads.digest(document) == sha256_bytes(document.read_bytes())


def test_a_file_changed_after_its_first_read_is_judged_by_that_read(tmp_path: Path):
    """The first read decides for the whole run: an edit in between is not seen."""
    document = spellings_of_one_file(tmp_path)["load-path"]
    reads = check_records.FileReads()
    before = reads.digest(document)

    document.write_bytes(b'{"read": "edited"}\n')

    assert before == sha256_bytes(b'{"read": "on disk"}\n')
    assert reads.digest(document) == before
    assert reads.json(document) == {"read": "on disk"}
    assert check_records.FileReads().digest(document) == sha256_bytes(
        b'{"read": "edited"}\n'
    ), "the next lint reads the file again"


def test_a_gone_file_is_looked_for_once_and_stays_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A missing file is one observation per run: no check asks again, and the next run asks."""
    document = spellings_of_one_file(tmp_path)["load-path"]
    opens = serve_file(monkeypatch, document, None)  # there to `stat`, gone to every open
    never_there = tmp_path / "never-there.json"
    reads = check_records.FileReads()

    for target in (never_there, document):
        assert reads.digest(target) is None
        assert reads.text(target) is None
        with pytest.raises(FileNotFoundError):
            reads.json(target)
        with pytest.raises(FileNotFoundError):
            reads.json(target)
    assert opens == ["rb"], f"the lint attempted the file {len(opens)} time(s)"

    check_records.FileReads().digest(never_there)
    assert opens == ["rb"], "a path that names nothing is not opened"
    check_records.FileReads().digest(document)
    assert opens == ["rb", "rb"], "a new run looks for the file again"


@pytest.mark.parametrize("unusable", ["non-directory-component", "symlink-loop"])
def test_an_unusable_path_keeps_its_own_error(tmp_path: Path, unusable: str):
    """Rule 7 tells a missing request from one it cannot read by the error the OS gave."""
    path = tmp_path / "request.json"
    if unusable == "non-directory-component":
        (tmp_path / "sta.json").write_text("{}\n", encoding="utf-8")
        path.symlink_to("sta.json/")
        expected = NotADirectoryError
    else:
        path.symlink_to(path.name)
        expected = OSError
    reads = check_records.FileReads()

    assert reads.digest(path) is None
    with pytest.raises(expected) as refused:
        reads.json(path)

    assert not isinstance(refused.value, FileNotFoundError)
    if unusable == "symlink-loop":
        assert refused.value.errno == errno.ELOOP
    with pytest.raises(FileNotFoundError):
        check_records.FileReads().json(tmp_path / "missing.json")


def test_a_citation_repointed_mid_lint_is_judged_by_the_first_read(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A read lives one lint (issue #947, giving up #790): the next lint sees the new file.

    The first record cites a link to the corner matrix and answers to that
    read's digest. The link is then pointed at the deck coverage, whose intact
    hash the second record cites: within the lint the citation is still held
    to the matrix; a new lint hashes the file it now names and passes.
    """
    monkeypatch.setattr(check_records, "REPO_ROOT", sandbox.parent)
    (sandbox / "link.json").symlink_to("corners.json")
    citation = "flow/link.json"
    reads = check_records.FileReads()
    corners = reads.digest(sandbox / "corners.json")
    coverage = sha256_bytes((sandbox / "drc-deck-coverage.json").read_bytes())
    assert corners != coverage

    def freshness(content_hash: str, reads: check_records.FileReads) -> list[tuple[str, str]]:
        meta = {"provenance": {"inputs": [{"path": citation, "content_hash": content_hash}]}}
        findings = check_records.Findings()
        check_records.check_freshness(meta, sandbox / "record.md", findings, reads=reads)
        return findings.items

    recorded = "sha256:" + "0" * 64
    assert freshness(recorded, reads) == [(
        "freshness",
        f"record.md: provenance input {citation} has changed since this record was written "
        f"(recorded {recorded}, now {corners}){STALE_TAIL}",
    )]

    (sandbox / "link.json").unlink()
    (sandbox / "link.json").symlink_to("drc-deck-coverage.json")

    assert freshness(coverage, reads) == [(
        "freshness",
        f"record.md: provenance input {citation} has changed since this record was written "
        f"(recorded {coverage}, now {corners}){STALE_TAIL}",
    )]
    assert freshness(coverage, check_records.FileReads()) == []


def test_a_file_unlinked_after_its_first_read_is_still_judged_by_that_read(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A loaded document answers its citations by the read, even once it is gone from disk."""
    monkeypatch.setattr(check_records, "REPO_ROOT", sandbox.parent)
    citation = "flow/corners.json"
    reads = check_records.FileReads()
    corners = reads.digest(sandbox / "corners.json")
    (sandbox / "corners.json").unlink()
    recorded = "sha256:" + "0" * 64
    meta = {"provenance": {"inputs": [{"path": citation, "content_hash": recorded}]}}
    findings = check_records.Findings()

    check_records.check_freshness(meta, sandbox / "record.md", findings, reads=reads)

    assert findings.items == [(
        "freshness",
        f"record.md: provenance input {citation} has changed since this record was written "
        f"(recorded {recorded}, now {corners}){STALE_TAIL}",
    )]


def count_resolutions(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Every `Path.resolve` call from here on, in order."""
    real_resolve = Path.resolve
    resolved: list[Path] = []

    def counting_resolve(self: Path, *args, **kwargs):
        resolved.append(self)
        return real_resolve(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", counting_resolve)
    return resolved


def test_the_lint_resolves_no_path_twice_in_one_run(monkeypatch: pytest.MonkeyPatch):
    """Across the committed tree, the lint asks the filesystem to resolve a path at most once."""
    resolved = count_resolutions(monkeypatch)

    assert run_lint(FLOW_DIR)[0] == 0

    assert len(resolved) > 1000
    assert len(set(resolved)) == len(resolved)


@pytest.fixture
def opens_under_repo(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every file the process reads under the repository root from here on."""
    opened: list[str] = []
    real_open = Path.open

    def recording_open(self: Path, *args, **kwargs):
        mode = args[0] if args else kwargs.get("mode", "r")
        if self.is_relative_to(REPO_ROOT) and not any(flag in mode for flag in "wax+"):
            opened.append(str(self))
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", recording_open)
    return opened


def test_no_file_is_read_twice_in_one_lint(opens_under_repo: list[str]):
    """One lint opens every file under the repo at most once (issue #947).

    Records, manifests, flow documents, request templates, the PDK pin file,
    every RTL source, netlist, layout file, report and deck: whichever rule
    asks first reads it, and every later rule -- and every later record --
    judges those bytes. This is the one-read rule the shared files each had a
    class of their own for, held for every file.
    """
    assert run_lint(FLOW_DIR)[0] == 0

    reads = opens_under_repo
    assert len(reads) > 1000
    repeated = {path: n for path, n in Counter(reads).items() if n > 1}
    assert repeated == {}, f"files opened more than once: {repeated}"


def test_each_lint_reads_the_tree_again(opens_under_repo: list[str]):
    """The reads live one lint: the next lint in the same process opens the files again."""
    assert run_lint(FLOW_DIR)[0] == 0
    first = len(opens_under_repo)

    assert run_lint(FLOW_DIR)[0] == 0

    assert first > 1000
    assert len(opens_under_repo) == 2 * first


# --------------------------------------------------------------------------
# The RTL source listing is taken once per lint (issue #771)
#
# Three digital record checks judge a record's `design.sources` against the
# `rtl/usb_*.v` files in the tree: rule 8d requires every one of them to be
# named and hashed, and rule 10a and the post-layout identity check require
# exactly those, in order. The lint's `FileReads` lists the directory once, on
# demand, and all three checks take that listing, so every digital record is
# judged by the same tree -- a source that appears or vanishes while the lint
# runs cannot be required of one record and waived for the next -- and a lint
# that judges no digital record never scans the directory.
# --------------------------------------------------------------------------
RTL_DIR = check_records.REPO_ROOT / "rtl"
RTL_GLOB = "usb_*.v"
ADDED_SOURCE = "rtl/usb_added.v"
# (record kind, the check name that kind's source finding is reported under)
DIGITAL_RECORDS = (
    ("synthesis-only", "synthesis-only"),
    ("physical", "physical"),
    ("postlayout-verification", "postlayout"),
)


def digital_record_names(sandbox: Path) -> dict[str, set[str]]:
    """File names of the digital records under `sandbox`, by check name."""
    checks = dict(DIGITAL_RECORDS)
    names: dict[str, set[str]] = {check: set() for check in checks.values()}
    for path in sorted(sandbox.glob("*/records/*.md")):
        check = checks.get(read_meta(path).get("record_kind"))
        if check is not None:
            names[check].add(path.name)
    return names


def committed_rtl_sources() -> list[Path]:
    return sorted(RTL_DIR.glob(RTL_GLOB))


def tree_with_an_added_source() -> list[Path]:
    """The committed tree's listing plus a source that is not on disk."""
    return [*committed_rtl_sources(), RTL_DIR / Path(ADDED_SOURCE).name]


def serve_rtl_sources(
    monkeypatch: pytest.MonkeyPatch, served: dict[str, list[Path]]
) -> list[str]:
    """Make every glob of `rtl/usb_*.v` list `served["now"]`; return the globs.

    Each glob is appended to the returned list in order, so a test can assert
    how many there were. `served["now"]` is looked up on every glob, so a test
    may change it between two lints and give each its own tree. If provided,
    `served["after_first_glob"]` becomes the listing from its second glob on
    -- a listing a one-pass lint never asks for.
    """
    real_glob = Path.glob
    globs: list[str] = []

    def serving_glob(self: Path, pattern: str, *args, **kwargs):
        if self != RTL_DIR or pattern != RTL_GLOB:
            return real_glob(self, pattern, *args, **kwargs)
        globs.append(pattern)
        listing = served["now"]
        if len(globs) == 1 and "after_first_glob" in served:
            served["now"] = served["after_first_glob"]
        return iter(listing)

    monkeypatch.setattr(Path, "glob", serving_glob)
    return globs


def test_rtl_sources_are_listed_once_per_lint(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """One listing of `rtl/usb_*.v` serves rules 8d, 10a and the post-layout check.

    The one listing names a source that is not on disk. From the second
    listing on the committed tree is back, so a check that listed the
    directory for itself would find nothing to report: every digital record,
    of all three kinds, is flagged against the first listing alone, each by
    its own check's diagnostic.
    """
    globs = serve_rtl_sources(
        monkeypatch,
        {"now": tree_with_an_added_source(), "after_first_glob": committed_rtl_sources()},
    )
    expected = digital_record_names(postlayout_sandbox)
    assert all(expected.values()), "fixture: every digital kind must be under the sandbox"

    code, findings = run_lint(postlayout_sandbox)

    assert code == 1
    assert globs == [RTL_GLOB], f"the lint listed {RTL_DIR} {len(globs)} time(s)"
    assert all(ADDED_SOURCE in message for _, message in findings.items), findings.items
    flagged: dict[str, set[str]] = {}
    for check, message in findings.items:
        flagged.setdefault(check, set()).add(message.split(":")[0])
    assert flagged == expected
    assert len(findings.items) == sum(len(names) for names in expected.values())


def test_each_lint_lists_the_rtl_sources_for_itself(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """The listing lives one lint: the next lint in the same process lists again.

    A source appears in the tree between two lints. The first saw the committed
    tree and was clean; the second must judge every digital record by the tree
    as it lists it now, whichever check asks first. Nothing may survive on the
    module between `main` calls, or one lint's listing would go on judging
    every later one.
    """
    committed, grown = committed_rtl_sources(), tree_with_an_added_source()
    served = {"now": committed}
    globs = serve_rtl_sources(monkeypatch, served)

    assert run_lint(postlayout_sandbox)[0] == 0
    served["now"] = grown
    code, findings = run_lint(postlayout_sandbox)

    assert code == 1
    assert len(findings.items) == sum(
        len(names) for names in digital_record_names(postlayout_sandbox).values()
    )
    assert all(ADDED_SOURCE in message for _, message in findings.items), findings.items
    assert globs == [RTL_GLOB, RTL_GLOB]


def test_lint_without_a_digital_record_never_lists_the_rtl_sources(
    multi_analog_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """On demand means absent: no digital record to judge, no listing."""
    globs = serve_rtl_sources(monkeypatch, {"now": committed_rtl_sources()})
    assert not any(digital_record_names(multi_analog_sandbox).values())

    code, findings = run_lint(multi_analog_sandbox)

    assert code == 0, findings.items
    assert globs == []


def call_digital_check(kind: str, record: Path, findings: check_records.Findings) -> None:
    """Run the check that owns `kind` on `record`, as the suite calls it directly."""
    meta = read_meta(record)
    reads = check_records.FileReads()
    if kind == "synthesis-only":
        check_records.check_synthesis_only(meta, record, findings, superseded=set(), reads=reads)
    elif kind == "physical":
        check_records.check_physical(meta, record, findings, reads=reads)
    else:
        by_filename = {p.name: read_meta(p) for p in record.parent.glob("*.md")}
        check_records.check_postlayout(
            meta, record, findings, by_filename=by_filename, reads=reads
        )


@pytest.mark.parametrize("kind", [kind for kind, _ in DIGITAL_RECORDS])
def test_a_digital_check_called_on_its_own_lists_the_rtl_sources_for_itself(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch, kind: str
):
    """A check called directly, with file reads of its own, still judges by the tree.

    The suite's direct calls give each check a fresh `FileReads`, which lists
    the directory for itself, once per call.
    """
    records = sorted((postlayout_sandbox / "utmi-top" / "records").glob("*.md"))
    record = [p for p in records if read_meta(p).get("record_kind") == kind][-1]
    globs = serve_rtl_sources(monkeypatch, {"now": tree_with_an_added_source()})
    findings = check_records.Findings()

    call_digital_check(kind, record, findings)

    assert globs == [RTL_GLOB]
    about_the_added_source = [
        (check, message) for check, message in findings.items if ADDED_SOURCE in message
    ]
    assert [check for check, _ in about_the_added_source] == [dict(DIGITAL_RECORDS)[kind]]


# --------------------------------------------------------------------------
# Rule 4 -- each cited file is read once per lint, whatever it is (issues #829, #947)
#
# The digital records cite every `rtl/usb_*.v` source in `provenance.inputs`.
# Rule 4 used to open and hash each cited source again for every standing
# record, so a source edited while the lint ran was judged against one
# content by the first record citing it and another by the next. A file now
# has one read per lint, and rule 4 compares every citation against it.
# --------------------------------------------------------------------------
HASHED_SOURCE = "rtl/usb_utmi_top.v"
EDITED_SOURCE = b"module usb_edited(); endmodule\n"  # a source as edited on disk
EDITED_DIGEST = sha256_bytes(EDITED_SOURCE)


def records_citing_in(records_dir: Path, rel: str, standing: bool) -> list[Path]:
    """The records under `records_dir` citing `rel` that stand, or that are superseded."""
    paths = sorted(records_dir.glob("*.md"))
    superseded = check_records.superseded_record_ids([read_meta(p) for p in paths])
    return [
        p
        for p in paths
        if (p.stem not in superseded) == standing
        and any(
            isinstance(e, dict) and e.get("path") == rel
            for e in read_meta(p)["provenance"]["inputs"]
        )
    ]


def committed_source_digest() -> str:
    return sha256_bytes((check_records.REPO_ROOT / HASHED_SOURCE).read_bytes())


def test_each_rtl_source_is_read_once_per_lint(monkeypatch: pytest.MonkeyPatch):
    """Rule 4 reads each `rtl/usb_*.v` source once, however many records cite it.

    Every standing digital record cites every source, so read per citation a
    source cost one open per such record: on the committed evidence of the
    issue, seven reads of each of the twelve sources, 84 per lint.
    """
    sources = [RTL_DIR / Path(rel).name for rel in check_records.FileReads().rtl_sources()]
    citations = [
        name
        for source in sources
        for name in records_citing(FLOW_DIR, source.relative_to(check_records.REPO_ROOT).as_posix())
    ]
    assert len(citations) > len(sources), (
        "fixture: the standing records must cite the sources more than once"
    )
    opens = count_opens(monkeypatch, *sources)

    code, findings = run_lint(FLOW_DIR)

    assert code == 0, findings.items
    assert sorted(opens) == sorted(sources), f"the lint read {len(opens)} time(s)"


def test_one_read_of_an_edited_rtl_source_judges_every_citation(monkeypatch: pytest.MonkeyPatch):
    """One read of `rtl/usb_utmi_top.v` serves rule 4 for every record citing it.

    The source is edited on disk: each standing record is flagged because its
    own citation is compared against that one read, and each by its own
    finding. A superseded record keeps its freshness exemption.
    """
    citations = records_citing(FLOW_DIR, HASHED_SOURCE)
    assert len(citations) > 1, "fixture: several standing records must cite the source"
    opens = serve_file(monkeypatch, check_records.REPO_ROOT / HASHED_SOURCE, EDITED_SOURCE)

    code, findings = run_lint(FLOW_DIR)

    assert code == 1
    assert opens == ["rb"], f"the lint read the source {len(opens)} time(s)"
    stale = findings_msg(findings, "freshness")
    assert sorted(m.split(":")[0] for m in stale) == sorted(citations), stale
    assert all(
        f"provenance input {HASHED_SOURCE} has changed since this record was written (recorded "
        in message
        and f", now {EDITED_DIGEST}){STALE_TAIL}" in message
        for message in stale
    ), stale
    assert len(findings.items) == len(stale), findings.items


def test_rtl_source_missing_on_first_open_stays_missing_for_all_citations(
    monkeypatch: pytest.MonkeyPatch,
):
    source = check_records.REPO_ROOT / HASHED_SOURCE
    citations = records_citing(FLOW_DIR, HASHED_SOURCE)
    assert len(citations) > 1
    real_open = Path.open
    attempts = []

    def open_after_disappearance(path: Path, *args, **kwargs):
        if path == source:
            attempts.append(path)
            if len(attempts) == 1:
                raise FileNotFoundError(path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_after_disappearance)

    code, findings = run_lint(FLOW_DIR)

    assert code == 1
    assert attempts == [source]
    assert sorted(findings.items) == [
        (
            "freshness",
            f"{name}: provenance input {HASHED_SOURCE} no longer exists -- "
            "the record cites a file that is gone",
        )
        for name in sorted(citations)
    ]


def test_each_lint_reads_the_rtl_sources_for_itself(monkeypatch: pytest.MonkeyPatch):
    """The reads live one lint: the next lint in the same process reads again.

    A source is edited between two lints. The first read the committed bytes
    and was clean; the second must judge every citation by the source as it
    reads it now. Nothing may survive on the module between `main` calls, or
    one lint's reads would go on vouching for every later one.
    """
    citations = records_citing(FLOW_DIR, HASHED_SOURCE)
    source = check_records.REPO_ROOT / HASHED_SOURCE
    served = {"now": source.read_bytes()}
    opens = serve_one_file(monkeypatch, source, served)

    assert run_lint(FLOW_DIR)[0] == 0
    served["now"] = EDITED_SOURCE
    code, findings = run_lint(FLOW_DIR)

    assert code == 1
    stale = findings_msg(findings, "freshness")
    assert sorted(m.split(":")[0] for m in stale) == sorted(citations)
    assert all(f", now {EDITED_DIGEST}){STALE_TAIL}" in m for m in stale), stale
    assert len(findings.items) == len(stale), findings.items
    assert opens == ["rb", "rb"]


def test_a_shared_source_digest_is_not_a_shared_verdict(postlayout_sandbox: Path):
    """Each citation is compared against its own record's pin.

    The source is untouched, so a record whose pin still matches it stays
    clean whatever has happened to another record's: corrupting one pin fails
    that record alone, whichever record it is. One read of the source is not
    one verdict for all.
    """
    records = postlayout_sandbox / "utmi-top" / "records"
    citing = records_citing_in(records, HASHED_SOURCE, standing=True)
    assert len(citing) > 1, "fixture: several standing records must cite the source"
    now = committed_source_digest()
    flagged: set[str] = set()

    for record in citing:
        meta = read_meta(record)
        pin = next(e for e in meta["provenance"]["inputs"] if e["path"] == HASHED_SOURCE)
        pin["content_hash"] = EDITED_DIGEST
        code, findings = edit_and_lint(postlayout_sandbox, record, meta)
        flagged.add(record.name)

        assert code == 1
        assert sorted(m.split(":")[0] for m in findings_msg(findings, "freshness")) == sorted(
            flagged
        ), record.name
        assert (
            "freshness",
            f"{record.name}: provenance input {HASHED_SOURCE} has changed since this record was "
            f"written (recorded {EDITED_DIGEST}, now {now}){STALE_TAIL}",
        ) in findings.items, (record.name, findings.items)
        assert len(findings.items) == len(flagged), (record.name, findings.items)


def test_a_superseded_records_citations_neither_read_nor_stock_a_source(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A superseded record returns before any read; the first standing citation reads.

    The same file reads are handed a superseded record's citations and then a
    standing record's. The first reads nothing -- a superseded record is
    exempt from freshness, so nothing may be read on its account -- and the
    standing record's citations are each served by one read.
    """
    records = postlayout_sandbox / "utmi-top" / "records"
    retired = records_citing_in(records, HASHED_SOURCE, standing=False)
    standing = records_citing_in(records, HASHED_SOURCE, standing=True)
    assert retired and len(standing) > 1, "fixture: both kinds of record must cite the source"
    superseded = check_records.superseded_record_ids([read_meta(p) for p in records.glob("*.md")])
    reads = check_records.FileReads()
    sources = [check_records.REPO_ROOT / rel for rel in reads.rtl_sources()]
    opens = count_opens(monkeypatch, *sources)
    findings = check_records.Findings()

    check_records.check_freshness(
        read_meta(retired[0]), retired[0], findings, superseded, reads=reads
    )

    assert findings.items == [] and opens == [], (findings.items, opens)

    check_records.check_freshness(
        read_meta(standing[0]), standing[0], findings, superseded, reads=reads
    )

    assert findings.items == [], findings.items
    assert sorted(opens) == sorted(sources), opens


def test_rule_4_called_on_its_own_reads_each_cited_source_once_per_run(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A record citing one source twice, under two spellings, is served by a single read.

    The same file reads serve a second call without reading again; a new one
    reads the source again rather than trust the first call's.
    """
    records = postlayout_sandbox / "utmi-top" / "records"
    record = records_citing_in(records, HASHED_SOURCE, standing=True)[0]
    meta = read_meta(record)
    pin = next(e for e in meta["provenance"]["inputs"] if e["path"] == HASHED_SOURCE)
    meta["provenance"]["inputs"].append(
        {"path": f"rtl//{Path(HASHED_SOURCE).name}", "content_hash": pin["content_hash"]}
    )
    source = check_records.REPO_ROOT / HASHED_SOURCE
    opens = count_opens(monkeypatch, source)
    findings = check_records.Findings()
    reads = check_records.FileReads()

    check_records.check_freshness(meta, record, findings, superseded=set(), reads=reads)
    assert opens == [source], opens
    check_records.check_freshness(meta, record, findings, superseded=set(), reads=reads)
    assert opens == [source], opens
    check_records.check_freshness(
        meta, record, findings, superseded=set(), reads=check_records.FileReads()
    )

    assert findings.items == [], findings.items
    assert opens == [source, source], opens


def test_rule_4_reads_each_cited_file_once_whatever_its_shape(monkeypatch: pytest.MonkeyPatch):
    """Every spelling of a cited file shares one read, and a path naming none is found missing.

    The listing is never asked for any of it: what a citation names is decided
    by the file it opens onto, not by the `rtl/usb_*.v` shape.
    """
    reads = check_records.FileReads()
    globs = serve_rtl_sources(monkeypatch, {"now": committed_rtl_sources()})
    source = check_records.REPO_ROOT / HASHED_SOURCE
    netlist = check_records.REPO_ROOT / "design" / "netlist" / Path(HASHED_SOURCE).name
    stub = check_records.REPO_ROOT / "rtl" / "utmi_stub.v"
    spellings = (
        HASHED_SOURCE,
        f"rtl//{Path(HASHED_SOURCE).name}",
        f"./{HASHED_SOURCE}",
        str(source),
    )
    elsewhere = (netlist.relative_to(check_records.REPO_ROOT).as_posix(), "rtl/utmi_stub.v")
    absent = "rtl/usb_not_in_the_tree.v"
    entries = [
        {"path": rel, "content_hash": sha256_bytes((check_records.REPO_ROOT / rel).read_bytes())}
        for rel in (*spellings, *elsewhere)
    ] + [{"path": absent, "content_hash": "sha256:" + "0" * 64}]
    opens = count_opens(monkeypatch, source, netlist, stub)
    record = Path("record.md")
    findings = check_records.Findings()

    check_records.check_freshness(
        {"provenance": {"inputs": entries}}, record, findings, reads=reads
    )

    assert findings.items == [(
        "freshness",
        f"{record.name}: provenance input {absent} no longer exists -- the record cites a file that is gone",
    )]
    assert sorted(opens) == sorted([source, netlist, stub]), opens
    assert globs == []


# --------------------------------------------------------------------------
# Rule 8f -- a superseding record must disclose a netlist-hash delta
#
# `lint_experiment` pairs each record with its `supersedes` target and, when
# the two `stages.synthesize.netlist.sha256` values differ, holds the newer
# record to a `stages.synthesize.netlist_delta` disclosure (issue #387,
# decision record 0009). The sandbox records are full-flow records without a
# netlist hash, so each test synthesizes a supersession pair by cloning an
# otherwise-valid record -- a test corrupts only the disclosure it is testing.
# The cutoff is NOT retroactive: `20261117-051541-1378c0e-tt_025C_1v80` and
# every id before it stays green with no disclosure, because records are
# append-only and cannot be retrofitted.
# --------------------------------------------------------------------------
KLT_OLD, KLT_NEW = "0.9.1", "0.9.3.dev291+g9ddf73155117"
SHA_A, SHA_B = "a" * 64, "b" * 64


def complete_disclosure() -> dict:
    return {
        "prior_klt_version": KLT_OLD,
        "new_klt_version": KLT_NEW,
        "structural_equivalence": (
            "klt's synthesizer updated its cell mapping; same RTL sources, same "
            "port list, gate-level FV re-run and passing."
        ),
    }


def synth_netlist_record(
    sandbox: Path,
    stem: str,
    supersedes: str | None,
    netlist_sha: str,
    klt_version: str,
    disclosure: dict | None = None,
    corner: str | None = None,
) -> str:
    """Clone a sandbox record into one carrying a netlist hash; return its id.

    Cloned from a standing record with a PDN echo (`pdn_record`), not from the
    fixture's first record: a Rule 8f record is standing by construction, and a
    standing record must carry the `stages.place_and_route.power` echo (issue
    #67), which the older fixture records legitimately omit only because they
    are superseded.
    """
    records_dir = sandbox / "smoke-utmi_stub" / "records"
    source = pdn_record(sandbox)
    meta = read_meta(source)
    meta["corner"] = corner or meta["corner"]
    record_id = f"{stem}-{meta['corner']}"
    meta["record_id"] = record_id
    meta["supersedes"] = supersedes
    meta["provenance"]["klt_version"] = klt_version
    meta["stages"]["synthesize"]["netlist"] = {
        "path": "design/netlist/usb_utmi_top.v",
        "sha256": netlist_sha,
    }
    meta["stages"]["synthesize"].pop("netlist_delta", None)
    if disclosure is not None:
        meta["stages"]["synthesize"]["netlist_delta"] = disclosure
    clone = records_dir / f"{record_id}.md"
    shutil.copy2(source, clone)
    write_meta(clone, meta)
    run_flow.rebuild_manifest(records_dir)
    return record_id


def netlist_delta_pair(
    sandbox: Path, *, prior_stem: str, new_stem: str, disclosure: dict | None = None
) -> tuple[str, str]:
    """A supersession pair whose netlist bytes differ; returns (prior, new) ids."""
    prior_id = synth_netlist_record(sandbox, prior_stem, None, SHA_A, KLT_OLD)
    new_id = synth_netlist_record(
        sandbox, new_stem, prior_id, SHA_B, KLT_NEW, disclosure=disclosure
    )
    return prior_id, new_id


def test_netlist_delta_without_disclosure_fails(sandbox: Path):
    netlist_delta_pair(
        sandbox, prior_stem="20261001-000000-cafe001", new_stem="20261201-000000-cafe002"
    )

    code, findings = run_lint(sandbox)
    assert code == 1
    assert "synthesis-only" in checks_in(findings), findings.items
    assert any("netlist_delta" in message for _, message in findings.items), findings.items


def test_netlist_delta_with_complete_disclosure_passes(sandbox: Path):
    netlist_delta_pair(
        sandbox,
        prior_stem="20261001-000000-cafe001",
        new_stem="20261201-000000-cafe002",
        disclosure=complete_disclosure(),
    )

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items


def test_netlist_delta_empty_disclosure_fails(sandbox: Path):
    netlist_delta_pair(
        sandbox,
        prior_stem="20261001-000000-cafe001",
        new_stem="20261201-000000-cafe002",
        disclosure={
            "prior_klt_version": "   ",
            "new_klt_version": "\t",
            "structural_equivalence": "",
        },
    )

    code, findings = run_lint(sandbox)
    assert code == 1
    assert any(
        "prior_klt_version is empty" in message for _, message in findings.items
    ), findings.items
    assert any(
        "new_klt_version is empty" in message for _, message in findings.items
    ), findings.items
    assert any(
        "structural_equivalence is" in message for _, message in findings.items
    ), findings.items


def test_netlist_delta_version_mismatch_fails(sandbox: Path):
    """A disclosure naming versions the records do not carry is a misstatement."""
    netlist_delta_pair(
        sandbox,
        prior_stem="20261001-000000-cafe001",
        new_stem="20261201-000000-cafe002",
        disclosure={
            "prior_klt_version": "9.9.9",
            "new_klt_version": "8.8.8",
            "structural_equivalence": "same structure, re-minted under a newer klt",
        },
    )

    code, findings = run_lint(sandbox)
    assert code == 1
    assert any(
        "prior_klt_version '9.9.9' disagrees" in message for _, message in findings.items
    ), findings.items
    assert any(
        "new_klt_version '8.8.8' disagrees" in message for _, message in findings.items
    ), findings.items


def test_same_netlist_hash_needs_no_disclosure(sandbox: Path):
    prior_id = synth_netlist_record(
        sandbox, "20261001-000000-cafe001", None, SHA_A, KLT_OLD
    )
    synth_netlist_record(
        sandbox, "20261201-000000-cafe002", prior_id, SHA_A, KLT_NEW
    )

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items


def test_precutoff_hash_change_is_exempt(sandbox: Path):
    """The committed pre-rule hash changes stay green: append-only, not retrofitted."""
    netlist_delta_pair(
        sandbox, prior_stem="20260101-000000-cafe001", new_stem="20260201-000000-cafe002"
    )

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items


def test_cutoff_record_itself_is_exempt(sandbox: Path):
    """The cutoff id (`20261117-051541-1378c0e`, PR #285's record) stays green."""
    prior_id = synth_netlist_record(
        sandbox, "20261001-000000-cafe001", None, SHA_A, KLT_OLD,
        corner="tt_025C_1v80",
    )
    cutoff_id = synth_netlist_record(
        sandbox, "20261117-051541-1378c0e", prior_id, SHA_B, KLT_NEW,
        corner="tt_025C_1v80",
    )
    assert cutoff_id == check_records.NETLIST_DELTA_DISCLOSURE_CUTOFF

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items


def test_absent_supersedes_target_does_not_crash(sandbox: Path):
    """A target outside the directory is not this rule's finding (and not a crash)."""
    synth_netlist_record(
        sandbox,
        "20261201-000000-cafe002",
        "20250101-000000-aaaaaaa-tt_025C_1v80",
        SHA_B,
        KLT_NEW,
    )

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items


def test_pure_helper_reports_directly(tmp_path: Path):
    """The pairwise check drives standalone, without a full lint run."""
    findings = check_records.Findings()
    prior = tmp_path / "20261201-000000-cafe001.md"
    new = tmp_path / "20261202-000000-cafe002.md"
    metas = [
        (
            prior,
            {
                "record_id": "20261201-000000-cafe001",
                "supersedes": None,
                "provenance": {"klt_version": KLT_OLD},
                "stages": {"synthesize": {"netlist": {"sha256": SHA_A}}},
            },
        ),
        (
            new,
            {
                "record_id": "20261202-000000-cafe002",
                "supersedes": "20261201-000000-cafe001",
                "provenance": {"klt_version": KLT_NEW},
                "stages": {"synthesize": {"netlist": {"sha256": SHA_B}}},
            },
        ),
    ]

    by_id = check_records.record_metadata_by_id(metas)

    check_records.check_netlist_delta_disclosure(metas, by_id, findings)
    assert findings, "a bare hash change with no disclosure must be a finding"

    metas[1][1]["stages"]["synthesize"]["netlist_delta"] = complete_disclosure()
    clean = check_records.Findings()
    check_records.check_netlist_delta_disclosure(metas, by_id, clean)
    assert not clean, clean.items


# --------------------------------------------------------------------------
# One record-ID lookup per experiment serves every cross-record check
# (issue #672)
#
# `lint_experiment` parses an experiment's records once and indexes them by
# `record_id` from that same pass; the netlist-delta, supersession-kind
# and physical-to-synthesis checks all receive that lookup rather than each
# rebuilding it from the list they were handed.
# --------------------------------------------------------------------------
def test_record_lookup_is_built_once_per_experiment(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    real_by_id = check_records.record_metadata_by_id
    real_lint = check_records.lint_experiment
    linted: list[str] = []
    builds: list[str] = []
    active = {"experiment": None}

    def counting_by_id(parsed):
        builds.append(active["experiment"])
        return real_by_id(parsed)

    def tracking_lint(flow_dir, experiment, committed, coverage, findings, **kwargs):
        active["experiment"] = experiment
        linted.append(experiment)
        return real_lint(flow_dir, experiment, committed, coverage, findings, **kwargs)

    monkeypatch.setattr(check_records, "record_metadata_by_id", counting_by_id)
    monkeypatch.setattr(check_records, "lint_experiment", tracking_lint)
    code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    assert linted, "the sandbox linted no experiment"
    assert builds == linted, "each experiment must build the lookup exactly once"


# --------------------------------------------------------------------------
# Chain anomalies -- forked supersede chains and duplicate same-sha tips
# (issue #442)
#
# A double `run_checks.py --record` pass (found via #438) leaves one parent
# with two successors, each of which gains its own standing tip at the same
# git sha. The records are append-only and cannot be rewritten, so both
# shapes stay green; the lint warns instead, and a warning never changes the
# exit code. Like the Rule 8f tests above, each test clones an
# otherwise-valid standing record and corrupts only the `record_id` /
# `supersedes` graph.
# --------------------------------------------------------------------------
def chain_record(
    sandbox: Path, stem: str, supersedes: str | None, corner: str = "tt_025C_1v80"
) -> str:
    """Clone a standing sandbox record under a fresh id; return the new id.

    The cloning recipe of `synth_netlist_record` minus the netlist fields: a
    chain test mints only the `record_id` / `supersedes` edge under test, so
    the clone must pass every other rule as-is.
    """
    records_dir = sandbox / "smoke-utmi_stub" / "records"
    source = pdn_record(sandbox)
    meta = read_meta(source)
    meta["corner"] = corner
    record_id = f"{stem}-{corner}"
    meta["record_id"] = record_id
    meta["supersedes"] = supersedes
    clone = records_dir / f"{record_id}.md"
    shutil.copy2(source, clone)
    write_meta(clone, meta)
    run_flow.rebuild_manifest(records_dir)
    return record_id


def chain_warnings(findings: check_records.Findings) -> list[str]:
    return [message for check, message in findings.warnings if check == "chain"]


def test_forked_supersedes_chain_warns(sandbox: Path):
    parent = chain_record(sandbox, "20261201-000000-aaa1111", None)
    chain_record(sandbox, "20261202-000000-bbb2222", parent)
    chain_record(sandbox, "20261203-000000-ccc3333", parent)

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    assert not findings.items, findings.items
    assert any(
        f"forked at {parent}" in message for message in chain_warnings(findings)
    ), findings.warnings
    assert any(
        "bbb2222" in message and "ccc3333" in message
        for message in chain_warnings(findings)
    ), findings.warnings


def test_duplicate_same_sha_same_corner_tips_warn(sandbox: Path):
    chain_record(sandbox, "20261201-000000-beef202", None)
    chain_record(sandbox, "20261201-000930-beef202", None)

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    assert not findings.items, findings.items
    assert any(
        "share git sha beef202" in message and "tt_025C_1v80" in message
        for message in chain_warnings(findings)
    ), findings.warnings


def test_distinct_corners_at_one_sha_do_not_warn(sandbox: Path):
    """One digital mint pass legitimately records every corner at one sha."""
    chain_record(sandbox, "20261201-000000-cafe404", None, corner="tt_025C_1v80")
    chain_record(sandbox, "20261201-000930-cafe404", None, corner="ff_n40C_1v95")

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    assert not findings.warnings, findings.warnings


def test_linear_supersedes_chain_does_not_warn(sandbox: Path):
    first = chain_record(sandbox, "20261201-000000-aaa1111", None)
    second = chain_record(sandbox, "20261202-000000-bbb2222", first)
    chain_record(sandbox, "20261203-000000-ccc3333", second)

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    assert not findings.warnings, findings.warnings


def test_same_sha_re_mint_chain_does_not_warn(sandbox: Path):
    """A record repaired at an unmoved HEAD supersedes its own sha: one tip."""
    first = chain_record(sandbox, "20261201-000000-aaa1111", None)
    chain_record(sandbox, "20261201-000930-aaa1111", first)

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    assert not findings.warnings, findings.warnings


def test_chain_anomalies_warn_but_never_fail(sandbox: Path):
    """The exact #438 shape: fork + duplicate tips, still exit 0."""
    parent = chain_record(sandbox, "20261201-000000-aaa1111", None)
    chain_record(sandbox, "20261202-000000-bbb2222", parent)
    chain_record(sandbox, "20261203-000000-bbb2222", parent)

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    assert not findings.items, findings.items
    messages = chain_warnings(findings)
    assert any("forked" in message for message in messages), findings.warnings
    assert any(
        "share git sha bbb2222" in message for message in messages
    ), findings.warnings


def test_single_absent_supersedes_target_does_not_warn(sandbox: Path):
    chain_record(
        sandbox, "20261201-000000-bbb2222", "20250101-000000-aaaaaaa-tt_025C_1v80"
    )

    code, findings = run_lint(sandbox)
    assert code == 0, findings.items
    assert not findings.warnings, findings.warnings


def test_find_chain_anomalies_is_pure_over_parsed_metas(tmp_path: Path):
    def record(record_id: str, supersedes: str | None) -> tuple[Path, dict]:
        path = tmp_path / f"{record_id}.md"
        return (path, {"record_id": record_id, "supersedes": supersedes})

    def anomalies(records: list[tuple[Path, dict]]) -> list[str]:
        superseded = check_records.superseded_record_ids([meta for _, meta in records])
        return check_records.find_chain_anomalies(records, superseded)

    parent = "20261201-000000-aaa1111-tt_025C_1v80"
    forked = [
        record(parent, None),
        record("20261202-000000-bbb2222-tt_025C_1v80", parent),
        record("20261203-000000-ccc3333-tt_025C_1v80", parent),
        record("20261204-000000-ddddddd-tt_025C_1v80", "   "),
        record("20261205-000000-eeeeeee-tt_025C_1v80", None),
    ]
    messages = anomalies(forked)
    assert len(messages) == 1, messages
    assert parent in messages[0], messages
    assert "bbb2222" in messages[0] and "ccc3333" in messages[0]

    dupes = [
        record("20261201-000000-beef202-tt_025C_1v80", None),
        record("20261201-000930-beef202-tt_025C_1v80", None),
        record("20261201-001000-beef202-ff_n40C_1v95", None),
    ]
    messages = anomalies(dupes)
    assert len(messages) == 1, messages
    assert "beef202" in messages[0] and "tt_025C_1v80" in messages[0]
    assert "ff_n40C_1v95" not in messages[0]

    first = "20261201-000000-aaa1111-tt_025C_1v80"
    second = "20261202-000000-bbb2222-tt_025C_1v80"
    linear = [
        record(first, None),
        record(second, first),
        record("20261203-000000-ccc3333-tt_025C_1v80", second),
    ]
    assert anomalies(linear) == []


# --------------------------------------------------------------------------
# Physical records of the real top (experiment `utmi-top`, issue #117)
# --------------------------------------------------------------------------
UTMI_TOP_REQUESTS = (
    "request-synth-usb_utmi_top.json",
    "request-par-usb_utmi_top.json",
    "request-sta-usb_utmi_top.json",
    "request-sta-clk_144-usb_utmi_top.json",
    "request-sta-clk_utmi-usb_utmi_top.json",
    "request-sta-cdc-usb_utmi_top.json",
    "request-extract-usb_utmi_top.json",
    "request-lvs-usb_utmi_top.json",
    "request-drc-usb_utmi_top.json",
    *POSTLAYOUT_REQUESTS,
)


def utmi_top_sandbox(sandbox: Path, kinds: set[str]) -> Path:
    """The `sandbox` plus the `utmi-top` requests and the `current_records` of `kinds`."""
    for name in UTMI_TOP_REQUESTS:
        shutil.copy2(FLOW_DIR / name, sandbox / name)
    copy_current_records(sandbox, "utmi-top", kinds=kinds)
    return sandbox


@pytest.fixture
def phys_sandbox(sandbox: Path) -> Path:
    """The `sandbox` plus the `utmi-top` synthesis-only and physical records and requests.

    A physical record cites envelopes and `layout/` copies under the real repo
    root, and the lint reads them from there (`check_hashed_entries`,
    `load_report`), so the sandbox carries the records and their manifest
    only; a test that wants a different envelope edits the RECORD, which is
    exactly the fabrication the lint must catch.
    """
    return utmi_top_sandbox(sandbox, kinds={"synthesis-only", "physical"})


def physical_records(sandbox: Path) -> list[Path]:
    return sorted(
        p for p in (sandbox / "utmi-top" / "records").glob("*.md")
        if read_meta(p).get("record_kind") == "physical"
    )


def layout_of_record_physical_record(sandbox: Path) -> Path:
    """The newest committed physical record of the layout-of-record corner: the
    one that cites the `layout/` copies and carries the ERC read (decision record 0017)."""
    for p in reversed(physical_records(sandbox)):
        if read_meta(p)["corner"] == check_records.LAYOUT_OF_RECORD_CORNER:
            return p
    raise AssertionError("no committed physical record for the layout-of-record corner")


def mutate_phys(sandbox: Path, mutate, record: Path | None = None) -> check_records.Findings:
    path = layout_of_record_physical_record(sandbox) if record is None else record
    meta = read_meta(path)
    mutate(meta)
    _, findings = edit_and_lint(sandbox, path, meta)
    return findings


def test_committed_physical_records_pass_the_lint(phys_sandbox: Path):
    code, findings = run_lint(phys_sandbox)
    assert code == 0, findings.items
    records = physical_records(phys_sandbox)
    metas = [read_meta(p) for p in records]
    superseded = check_records.superseded_record_ids(metas)
    assert sorted(m["corner"] for m in metas if m["record_id"] not in superseded) == sorted(
        json.loads((FLOW_DIR / "corners.json").read_text())["committed"]
    )


@pytest.mark.parametrize(("kind", "shared", "per_run", "check"), [
    ("physical", "usb_utmi_top.gds", "drc-report.json", check_records.check_physical),
    ("postlayout-verification", "usb_utmi_top.sdf", "sta-sdf-report.json", check_records.check_postlayout),
])
@pytest.mark.parametrize("superseded", [False, True])
def test_only_superseded_shared_outputs_can_change(kind, shared, per_run, check, superseded):
    corner = (check_records.LAYOUT_OF_RECORD_CORNER if kind == "physical"
              else check_records.NOMINAL_CORNER)
    records = (FLOW_DIR / "utmi-top" / "records").glob(f"*-{corner}.md")
    path = max(p for p in records if read_meta(p).get("record_kind") == kind)
    meta = read_meta(path)
    for filename in (shared, per_run):
        check_records.artifact_entry(meta, filename)["content_hash"] = "sha256:" + "0" * 64

    findings = check_records.Findings()
    lookup = (
        {"by_filename": {p.name: read_meta(p) for p in path.parent.glob("*.md")}}
        if check is check_records.check_postlayout
        else {}
    )
    check(meta, path, findings, is_superseded=superseded, reads=check_records.FileReads(), **lookup)
    mismatches = [msg for _, msg in findings.items if "has changed since this record" in msg]
    assert any(per_run in msg for msg in mismatches)
    assert any(shared in msg for msg in mismatches) == (not superseded)


def test_physical_record_anchors_the_real_design_and_its_synthesis_record(phys_sandbox: Path):
    meta = read_meta(layout_of_record_physical_record(phys_sandbox))
    assert meta["design"]["anchors_design_claim"] is True
    assert meta["design"]["hdl_toplevel"] == "usb_utmi_top"
    assert meta["design"]["netlist"]["path"] == "design/netlist/usb_utmi_top.v"
    synthesis = read_meta(phys_sandbox / "utmi-top" / "records" / f"{meta['design']['netlist']['synthesis_record']}.md")
    assert synthesis["record_kind"] == "synthesis-only"
    assert synthesis["stages"]["synthesize"]["netlist"]["sha256"].removeprefix("sha256:") == (
        meta["design"]["netlist"]["sha256"].removeprefix("sha256:"))
    assert meta["stages"]["erc"]["ran"] is True
    assert meta["timing"]["coverage"]["clocks_applied"] == [
        {"port": "clk_144", "period_ns": 6.944}, {"port": "clk_utmi", "period_ns": 33.333}]
    assert meta["corner"] == check_records.LAYOUT_OF_RECORD_CORNER == "ss_n40C_1v60"
    for p in physical_records(phys_sandbox):
        m = read_meta(p)
        if m["corner"] not in (check_records.LAYOUT_OF_RECORD_CORNER, check_records.NOMINAL_CORNER):
            assert m["stages"]["erc"]["ran"] is False and m["stages"]["erc"]["reason"]


@pytest.mark.parametrize(
    "dotted",
    [
        "timing.hold_verdict",
        "timing.coverage.clocks_applied",
        "timing.coverage.constraint_completeness",
        "timing.coverage.corner_eligible",
        "timing.coverage.item_5_eligible",
        "stages.place_and_route.power",
        "stages.sta.timing_status",
        "stages.sta_clk_utmi.worst_slack_ns",
        "stages.sta_cdc.worst_slack_ns",
        "stages.lvs.supply_to_signal_pairings",
        "stages.erc.status",
        "provenance.klt_version_by_stage",
    ],
)
def test_physical_record_missing_a_field_fails(phys_sandbox: Path, dotted: str):
    def drop(meta: dict):
        node, parts = meta, dotted.split(".")
        for part in parts[:-1]:
            node = node[part]
        del node[parts[-1]]

    assert "required-field" in checks_in(mutate_phys(phys_sandbox, drop))


def test_physical_record_declining_the_design_claim_fails(phys_sandbox: Path):
    findings = mutate_phys(phys_sandbox, lambda m: m["design"].__setitem__("anchors_design_claim", False))
    assert "physical" in checks_in(findings)
    assert any("anchors_design_claim" in msg for _, msg in findings.items if _ == "physical")


def test_physical_record_for_another_design_fails(phys_sandbox: Path):
    def other(meta: dict):
        meta["design"]["hdl_toplevel"] = "utmi_stub"
        meta["design"]["sources"] = ["rtl/utmi_stub.v"]

    findings = mutate_phys(phys_sandbox, other)
    assert any("hdl_toplevel" in msg for msg in findings_msg(findings, "physical"))
    assert any("design identity" in msg for msg in findings_msg(findings, "physical"))


def findings_msg(findings: check_records.Findings, check: str) -> list[str]:
    return [msg for tag, msg in findings.items if tag == check]


def test_physical_timing_number_differing_from_the_envelope_fails(phys_sandbox: Path):
    for dotted, value in (
        (("timing", "worst_slack_ns"), 99.0),
        (("timing", "worst_hold_slack_ns"), 99.0),
        (("timing", "coverage", "timing_status"), "unconstrained"),
        (("timing", "coverage", "constraint_completeness"), {
            "status": "complete", "unconstrained_endpoints": 0, "unclocked_registers": 0,
            "unconstrained_endpoint_sample": [], "unclocked_register_sample": []}),
    ):
        def set_value(meta: dict, dotted=dotted, value=value):
            node = meta
            for part in dotted[:-1]:
                node = node[part]
            node[dotted[-1]] = value

        assert findings_msg(mutate_phys(phys_sandbox, set_value), "physical"), dotted


def second_open_serves(monkeypatch: pytest.MonkeyPatch, target: Path, agreeing: dict | str) -> list[Path]:
    """Make every open of `target` after the first serve `agreeing`.

    A dict is served as JSON and a string as the UTF-8 text it is, which is
    what an SDF is. Returns the list of opens of `target` seen so far, so a
    test can assert how many there were. Any other path opens normally.
    """
    real_open = Path.open
    opens: list[Path] = []
    data = (json.dumps(agreeing) if isinstance(agreeing, dict) else agreeing).encode("utf-8")

    def open_then_agree(self: Path, *args, **kwargs):
        if self != target:
            return real_open(self, *args, **kwargs)
        opens.append(self)
        if len(opens) == 1:
            return real_open(self, *args, **kwargs)
        if "b" in (args[0] if args else kwargs.get("mode", "r")):
            return io.BytesIO(data)
        return io.TextIOWrapper(io.BytesIO(data), encoding="utf-8")

    monkeypatch.setattr(Path, "open", open_then_agree)
    return opens


@pytest.mark.parametrize(("report", "dotted", "edited"), [
    ("sta-report.json", ("timing", "worst_slack_ns"), 99.0),
    ("place-and-route-report.json", ("stages", "place_and_route", "status"), "second read"),
    ("lvs-report.json", ("stages", "lvs", "status"), "second read"),
    ("drc-report.json", ("stages", "drc", "status"), "second read"),
    ("erc-supply-report-usb_utmi_top.json", ("stages", "erc", "erc_status"), "second read"),
])
def test_physical_report_is_read_once_for_provenance_and_verdict(
    phys_sandbox: Path, monkeypatch: pytest.MonkeyPatch, report, dotted, edited
):
    """One open per compared report: its provenance digest and the JSON the
    verdict comparison uses come from the same bytes (issue #652).

    A second open would serve a report agreeing with the edited record, so the
    lint flags the disagreement only if the comparison reuses the bytes the
    digest was taken from.
    """
    path = layout_of_record_physical_record(phys_sandbox)
    meta = read_meta(path)
    target = check_records.REPO_ROOT / check_records.artifact_entry(meta, report)["path"]
    agreeing = json.loads(target.read_text(encoding="utf-8"))
    agreeing[dotted[-1]] = edited
    node = meta
    for part in dotted[:-1]:
        node = node[part]
    node[dotted[-1]] = edited
    opens = second_open_serves(monkeypatch, target, agreeing)
    findings = check_records.Findings()
    check_records.check_physical(meta, path, findings, reads=check_records.FileReads())
    messages = findings_msg(findings, "physical")
    assert len(opens) == 1, f"the lint opened {report} {len(opens)} time(s)"
    assert not any("has changed since this record" in msg for msg in messages), messages
    assert any(".".join(dotted) in msg and report in msg for msg in messages), messages


@pytest.mark.parametrize("leading", ["committed", "agreeing"])
def test_physical_same_basename_citations_use_the_first_path(
    phys_sandbox: Path, monkeypatch: pytest.MonkeyPatch, leading: str
):
    """Two rows ending in one report name: the first cited path is the report (issue #755).

    Each compared report is resolved to one citation per record, and that one
    path serves both the provenance digest and the verdict comparison. So
    whichever row comes first is the report -- opened once -- and the row
    behind it, a different file that agrees with the edited record, is never
    parsed. The row behind is still hashed: a wrong hash on it is its own
    finding.
    """
    path = layout_of_record_physical_record(phys_sandbox)
    meta = read_meta(path)
    committed = check_records.artifact_entry(meta, "sta-report.json")
    real = check_records.REPO_ROOT / committed["path"]
    agreeing = json.loads(real.read_text(encoding="utf-8"))
    agreeing["worst_slack_ns"] = 99.0
    meta["timing"]["worst_slack_ns"] = 99.0
    data = json.dumps(agreeing).encode("utf-8")
    other = check_records.REPO_ROOT / "layout/other-run/sta-report.json"
    behind = {
        "path": other.relative_to(check_records.REPO_ROOT).as_posix(),
        "content_hash": sha256_bytes(data),
    }
    rows = {"committed": [committed, behind], "agreeing": [behind, committed]}[leading]
    artifacts = meta["provenance"]["artifacts"]
    at = artifacts.index(committed)
    artifacts[at : at + 1] = rows
    opens: dict[Path, int] = {real: 0, other: 0}
    real_open = Path.open

    def serve(self: Path, *args, **kwargs):
        if self == other:
            opens[self] += 1
            return io.BytesIO(data)
        if self == real:
            opens[self] += 1
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", serve)
    # `other` is not on disk: to the lint it is there, holding the agreeing bytes.
    real_stat = Path.stat
    monkeypatch.setattr(
        Path, "stat", lambda self, *args, **kwargs: real_stat(real if self == other else self, *args, **kwargs)
    )
    findings = check_records.Findings()
    check_records.check_physical(meta, path, findings, reads=check_records.FileReads())
    messages = findings_msg(findings, "physical")
    assert opens == {real: 1, other: 1}, f"the lint opened {opens}"
    assert not any("has changed since this record" in msg for msg in messages), messages
    assert any("timing.worst_slack_ns" in msg for msg in messages) == (leading == "committed"), messages

    trailing = rows[1]
    original = trailing["content_hash"]
    trailing["content_hash"] = "sha256:" + "0" * 64
    findings = check_records.Findings()
    check_records.check_physical(meta, path, findings, reads=check_records.FileReads())
    assert [msg for msg in findings_msg(findings, "physical") if "has changed since this record" in msg] == [
        f"{path.name}: provenance artifact {trailing['path']} has changed since this record was "
        f"written (recorded {trailing['content_hash']}, now {original}) -- "
        "the record is stale; re-run the flow and mint a new record"
    ]


def test_report_reader_follows_the_selected_citation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """`cited_report_paths` picks each report's first citation and `load_report` follows it (issue #755).

    The reader reads that selected path, never the record's other citation of
    the name, and a report that is not cited, gone or not JSON is no report.
    """
    for rel in ("second/sta-report.json", "first/sta-report.json", "first/drc-report.json"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(json.dumps({"row": Path(rel).parent.name}), encoding="utf-8")
    (tmp_path / "first/drc-report.json").write_text("not json", encoding="utf-8")
    traversals = []

    class CountedList(list):
        def __iter__(self):
            traversals.append(None)
            return super().__iter__()

    meta = {
        "provenance": {
            "artifacts": CountedList(
                {"path": rel, "content_hash": "sha256:" + "1" * 64}
                for rel in (
                    "sta-report.json",
                    "second/sta-report.json",
                    "first/sta-report.json",
                    "first/sta-clk_144-report.json",
                    "first/drc-report.json",
                    "first/lvs-report.json",
                )
            )
        }
    }
    monkeypatch.setattr(check_records, "REPO_ROOT", tmp_path)
    fresh = check_records.FileReads

    cited = check_records.cited_report_paths(meta)

    assert len(traversals) == 1
    assert list(cited) == [name for name in check_records.PHYSICAL_REPORTS if name in cited]
    assert cited == {
        "sta-report.json": "second/sta-report.json",
        "lvs-report.json": "first/lvs-report.json",
        "drc-report.json": "first/drc-report.json",
    }
    assert check_records.load_report(cited, "sta-report.json", fresh()) == {"row": "second"}
    assert check_records.load_report(cited, "drc-report.json", fresh()) is None
    assert check_records.load_report(cited, "lvs-report.json", fresh()) is None
    assert check_records.load_report(cited, "place-and-route-report.json", fresh()) is None

    serve_file(monkeypatch, tmp_path / "second/sta-report.json", b"not json")
    assert check_records.load_report(cited, "sta-report.json", fresh()) is None

    vanish(monkeypatch, tmp_path / "second/sta-report.json")
    assert check_records.load_report(cited, "sta-report.json", fresh()) is None


@pytest.mark.parametrize("superseded", [False, True])
def test_superseded_layout_of_record_record_skips_only_the_replaced_erc_report(superseded):
    """A superseded layout-of-record record's replaced ERC report is neither
    flagged nor compared; its own pinned reports still are (issue #652)."""
    records = (FLOW_DIR / "utmi-top" / "records").glob(
        f"*-{check_records.LAYOUT_OF_RECORD_CORNER}.md")
    path = max(p for p in records if read_meta(p).get("record_kind") == "physical")
    meta = read_meta(path)
    erc = Path(check_records.PHYSICAL_ERC_REPORT).name
    check_records.artifact_entry(meta, erc)["content_hash"] = "sha256:" + "0" * 64
    meta["stages"]["erc"]["erc_status"] = "edited"
    meta["stages"]["drc"]["violation_count"] = "edited"

    findings = check_records.Findings()
    check_records.check_physical(meta, path, findings, is_superseded=superseded, reads=check_records.FileReads())
    messages = findings_msg(findings, "physical")
    assert any("has changed since this record" in msg and erc in msg for msg in messages) == (
        not superseded)
    assert any("stages.erc.erc_status is" in msg for msg in messages) == (not superseded)
    assert any("stages.drc.violation_count differs from drc-report.json" in msg for msg in messages)


def test_physical_antenna_verdicts_are_the_report_s_own_count(
    phys_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """`stages.erc.antenna.verdicts` is the report's `antenna_summary.gates`, never a
    re-count of `gates[]` (issue #954).

    The committed report is written with `--omit-antenna-tables`: `gates[]`
    keeps only the rows that did not pass, so the per-verdict tally cannot be
    re-derived from it. The record must quote klt's own count, and a report
    that carries none is a finding in its own right: two missing values must
    never compare equal.
    """
    erc = Path(check_records.PHYSICAL_ERC_REPORT).name
    path = layout_of_record_physical_record(phys_sandbox)
    meta = read_meta(path)
    report = check_records.REPO_ROOT / check_records.artifact_entry(meta, erc)["path"]
    committed = json.loads(report.read_text(encoding="utf-8"))
    counts = committed["antenna_summary"]["gates"]
    assert committed["antenna_tables_omitted"] is True
    assert sum(counts.values()) == committed["gate_count"] > len(committed["gates"])
    assert meta["stages"]["erc"]["antenna"]["verdicts"] == counts

    edited = copy.deepcopy(meta)
    verdicts = edited["stages"]["erc"]["antenna"]["verdicts"]
    verdicts["pass_partial"] += 1
    findings = check_records.Findings()
    check_records.check_physical(edited, path, findings, reads=check_records.FileReads())
    assert any(
        "stages.erc.antenna.verdicts is" in msg and erc in msg and "antenna_summary.gates" in msg
        for msg in findings_msg(findings, "physical")
    ), findings_msg(findings, "physical")

    # A report without the summary -- the full-table form, or one klt wrote
    # without the flag -- is rehashed as this record's own, so the hash pass
    # is silent and the missing count is the finding.
    full = {k: v for k, v in committed.items() if k != "antenna_summary"}
    data = json.dumps(full).encode("utf-8")
    meta["provenance"]["artifacts"] = [
        {**e, "content_hash": sha256_bytes(data)} if e["path"].endswith("/" + erc) else e
        for e in meta["provenance"]["artifacts"]
    ]
    serve_file(monkeypatch, report, data)
    findings = check_records.Findings()
    check_records.check_physical(meta, path, findings, reads=check_records.FileReads())
    messages = findings_msg(findings, "physical")
    assert not any("has changed since this record" in msg for msg in messages), messages
    assert any("carries no antenna_summary.gates" in msg for msg in messages), messages
    assert not any("stages.erc.antenna.verdicts is" in msg for msg in messages), messages


@pytest.mark.parametrize(("report", "dotted"), [
    ("extract-parasitics-report.json", ("stages", "parasitics_extract", "status")),
    ("sta-sdf-report.json", ("stages", "sta_sdf", "status")),
    ("functional-verification-report.json", ("stages", "functional_verification", "status")),
    ("functional-verification-full-suite-report.json", ("stages", "functional_verification_full_suite", "status")),
])
def test_postlayout_envelope_is_read_once_for_provenance_and_verdict(
    monkeypatch: pytest.MonkeyPatch, report, dotted
):
    """Every citation and the verdict use the first envelope read (issue #686).

    A second open would serve an envelope agreeing with the edited record, so
    the lint flags the disagreement only if the comparison reuses the bytes the
    digest was taken from.
    """
    records = (FLOW_DIR / "utmi-top" / "records").glob(f"*-{check_records.NOMINAL_CORNER}.md")
    path = max(p for p in records if read_meta(p).get("record_kind") == "postlayout-verification")
    meta = read_meta(path)
    entry = check_records.artifact_entry(meta, report)
    wrong_hash = "sha256:" + "0" * 64
    meta["provenance"]["artifacts"].extend([entry.copy(), {**entry, "content_hash": wrong_hash}])
    target = check_records.REPO_ROOT / entry["path"]
    agreeing = json.loads(target.read_text(encoding="utf-8"))
    agreeing[dotted[-1]] = edited = "second read"
    node = meta
    for part in dotted[:-1]:
        node = node[part]
    node[dotted[-1]] = edited
    opens = second_open_serves(monkeypatch, target, agreeing)
    findings = check_records.Findings()
    by_filename = {p.name: read_meta(p) for p in path.parent.glob("*.md")}
    check_records.check_postlayout(meta, path, findings, by_filename=by_filename, reads=check_records.FileReads())
    messages = findings_msg(findings, "postlayout")
    assert len(opens) == 1, f"the lint opened {report} {len(opens)} time(s)"
    mismatches = [msg for msg in messages if "has changed since this record" in msg]
    assert len(mismatches) == 1, mismatches
    assert entry["path"] in mismatches[0]
    assert f"recorded {wrong_hash}, now {entry['content_hash']}" in mismatches[0]
    assert any(".".join(dotted) in msg and f"is {edited!r}" in msg for msg in messages), messages


@pytest.mark.parametrize(("report", "unreadable"), [
    ("extract-parasitics-report.json", "extract-parasitics-report.json is missing or unreadable"),
    ("sta-sdf-report.json", "sta-sdf-report.json is missing or unreadable"),
    ("functional-verification-report.json",
     "the stages.functional_verification envelope is missing or unreadable"),
    ("functional-verification-full-suite-report.json",
     "the stages.functional_verification_full_suite envelope is missing or unreadable"),
])
def test_postlayout_unreadable_envelope_is_still_a_finding(
    monkeypatch: pytest.MonkeyPatch, report, unreadable
):
    """An envelope whose digested bytes are not JSON is reported as unreadable,
    not as a hash mismatch and not as a crash (issue #686)."""
    records = (FLOW_DIR / "utmi-top" / "records").glob(f"*-{check_records.NOMINAL_CORNER}.md")
    path = max(p for p in records if read_meta(p).get("record_kind") == "postlayout-verification")
    meta = read_meta(path)
    entry = check_records.artifact_entry(meta, report)
    target = check_records.REPO_ROOT / entry["path"]
    entry["content_hash"] = sha256_bytes(b"not json")
    real_open = Path.open

    def serve_unreadable(self: Path, *args, **kwargs):
        if self != target:
            return real_open(self, *args, **kwargs)
        return io.BytesIO(b"not json")

    monkeypatch.setattr(Path, "open", serve_unreadable)
    findings = check_records.Findings()
    by_filename = {p.name: read_meta(p) for p in path.parent.glob("*.md")}
    check_records.check_postlayout(meta, path, findings, by_filename=by_filename, reads=check_records.FileReads())
    messages = findings_msg(findings, "postlayout")
    assert f"{path.name}: {unreadable}" in messages, messages
    assert not any("has changed since this record" in msg for msg in messages), messages


def current_postlayout_record() -> tuple[Path, dict]:
    """The standing nominal-corner post-layout record of the committed experiment."""
    records = (FLOW_DIR / "utmi-top" / "records").glob(f"*-{check_records.NOMINAL_CORNER}.md")
    path = max(p for p in records if read_meta(p).get("record_kind") == "postlayout-verification")
    return path, read_meta(path)


def test_postlayout_coverage_inputs_are_decoded_once_per_lint(monkeypatch: pytest.MonkeyPatch):
    """Every post-layout record's coverage shares one decode of each input."""
    path, meta = current_postlayout_record()
    by_filename = {p.name: read_meta(p) for p in path.parent.glob("*.md")}
    reads = check_records.FileReads()
    inputs = {
        reads._find(check_records.REPO_ROOT / rel).data: rel
        for rel in (ASBUILT_NETLIST, check_records.POSTLAYOUT_LAYOUT_OUTPUTS[1])
    }
    real_text = check_records._Read.text
    decoded: list[str] = []

    def counting_text(self):
        if self.data in inputs:
            decoded.append(inputs[self.data])
        return real_text(self)

    monkeypatch.setattr(check_records._Read, "text", counting_text)

    for _ in range(2):
        check_records.check_postlayout(
            meta, path, check_records.Findings(), by_filename=by_filename, reads=reads
        )

    assert sorted(decoded) == sorted(inputs.values())


def test_postlayout_sdf_is_read_once_for_provenance_and_coverage(monkeypatch: pytest.MonkeyPatch):
    """The SDF's provenance digest and the clock coverage come from one read (issue #703).

    A second open would serve an SDF agreeing with the edited record, so the
    lint flags the disagreement only if the coverage is re-derived from the
    bytes the digest was taken from.
    """
    path, meta = current_postlayout_record()
    entry = check_records.artifact_entry(meta, "usb_utmi_top.sdf")
    wrong_hash = "sha256:" + "0" * 64
    meta["provenance"]["artifacts"].extend([entry.copy(), {**entry, "content_hash": wrong_hash}])
    target = check_records.REPO_ROOT / entry["path"]
    coverage = meta["stages"]["functional_verification"]["clock_domain_coverage"]
    unannotated = coverage["unannotated_instances"]
    assert unannotated, "the committed SDF names every instance; nothing for a replacement to add"
    # An SDF that also names the instances the committed one leaves out (the
    # constant-binds, which carry no timing arc) agrees with a record counting them.
    agreeing = target.read_text(encoding="utf-8") + "".join(
        f"(CELL (INSTANCE \\{u['instance'].replace('/', '\\/')}))\n" for u in unannotated
    )
    annotated = coverage["annotated_instances"]
    coverage["annotated_instances"] += len(unannotated)
    opens = second_open_serves(monkeypatch, target, agreeing)
    findings = check_records.Findings()
    by_filename = {p.name: read_meta(p) for p in path.parent.glob("*.md")}
    check_records.check_postlayout(meta, path, findings, by_filename=by_filename, reads=check_records.FileReads())
    messages = findings_msg(findings, "postlayout")
    assert len(opens) == 1, f"the lint opened {entry['path']} {len(opens)} time(s)"
    assert [msg for msg in messages if "has changed since this record" in msg] == [
        (
            f"{path.name}: provenance artifact {entry['path']} has changed since this record was "
            f"written (recorded {wrong_hash}, now {entry['content_hash']}) -- the record is stale; "
            "re-run the flow and mint a new record"
        )
    ]
    assert [msg for msg in messages if "clock_domain_coverage" in msg] == [
        (
            f"{path.name}: clock_domain_coverage instance counts are "
            f"{coverage['annotated_instances']}/{coverage['instances']} but the committed files give "
            f"{annotated}/{coverage['instances']}"
        )
    ]


def test_postlayout_missing_sdf_keeps_both_diagnostics(monkeypatch: pytest.MonkeyPatch):
    """A gone SDF is still a vanished artifact and a coverage that cannot be re-derived."""
    path, meta = current_postlayout_record()
    target = check_records.REPO_ROOT / "layout/usb_utmi_top.sdf"
    looks = vanish(monkeypatch, target)
    findings = check_records.Findings()
    by_filename = {p.name: read_meta(p) for p in path.parent.glob("*.md")}
    check_records.check_postlayout(meta, path, findings, by_filename=by_filename, reads=check_records.FileReads())
    messages = findings_msg(findings, "postlayout")
    assert looks == [target], f"the lint looked for the SDF {len(looks)} time(s)"
    assert (
        f"{path.name}: provenance artifact layout/usb_utmi_top.sdf no longer exists -- "
        "the record cites a file that is gone"
    ) in messages, messages
    assert (
        f"{path.name}: cannot re-derive clock_domain_coverage -- layout/usb_utmi_top.asbuilt.v "
        "or layout/usb_utmi_top.sdf is missing"
    ) in messages, messages


def test_postlayout_stale_sdf_fails_a_standing_record_on_hash_and_coverage(monkeypatch: pytest.MonkeyPatch):
    """A standing record's replaced SDF is a stale artifact, and the coverage
    re-derives from those same replaced bytes (not from what the record says)."""
    path, meta = current_postlayout_record()
    entry = check_records.artifact_entry(meta, "usb_utmi_top.sdf")
    target = check_records.REPO_ROOT / entry["path"]
    stale = "(DELAYFILE)\n"
    real_open = Path.open

    def serve_stale(self: Path, *args, **kwargs):
        if self != target:
            return real_open(self, *args, **kwargs)
        data = io.BytesIO(stale.encode("utf-8"))
        if "b" in (args[0] if args else kwargs.get("mode", "r")):
            return data
        return io.TextIOWrapper(data, encoding="utf-8")

    monkeypatch.setattr(Path, "open", serve_stale)
    findings = check_records.Findings()
    by_filename = {p.name: read_meta(p) for p in path.parent.glob("*.md")}
    check_records.check_postlayout(meta, path, findings, by_filename=by_filename, reads=check_records.FileReads())
    messages = findings_msg(findings, "postlayout")
    coverage = meta["stages"]["functional_verification"]["clock_domain_coverage"]
    netlist = (check_records.REPO_ROOT / "layout/usb_utmi_top.asbuilt.v").read_text(encoding="utf-8")
    derived = clock_domain_coverage(netlist, stale)
    assert (
        f"{path.name}: provenance artifact layout/usb_utmi_top.sdf has changed since this record "
        f"was written (recorded {entry['content_hash']}, now {sha256_bytes(stale.encode('utf-8'))}) "
        "-- the record is stale; re-run the flow and mint a new record"
    ) in messages, messages
    assert (
        f"{path.name}: clock_domain_coverage.clock_domains is {coverage['clock_domains']} but the "
        f"committed netlist and SDF give {derived['clock_domains']}"
    ) in messages, messages
    assert (
        f"{path.name}: clock_domain_coverage instance counts are "
        f"{coverage['annotated_instances']}/{coverage['instances']} but the committed files give "
        f"{derived['annotated_instances']}/{derived['instances']}"
    ) in messages, messages


ASBUILT_NETLIST = "layout/usb_utmi_top.asbuilt.v"
REPLACEMENT_NETLIST = "module usb_utmi_top ();\nendmodule\n"
ZERO_COVERAGE = {
    "clock_domains": {
        port: {"registers": 0, "annotated_registers": 0} for port in check_records.PHYSICAL_CLOCK_DOMAINS
    },
    "annotated_instances": 0,
    "instances": 0,
}


def findings_about(findings: check_records.Findings, path: Path) -> list[tuple[str, str]]:
    """Every finding the lint reported on `path`, each with its check name."""
    return [(tag, msg) for tag, msg in findings.items if msg.startswith(f"{path.name}: ")]


def coverage_disagreements(path: Path, coverage: dict, derived: dict) -> list[tuple[str, str]]:
    """The two findings for a record whose `clock_domain_coverage` is `coverage`
    where the committed netlist and SDF give `derived`."""
    return [
        (
            "postlayout",
            (
                f"{path.name}: clock_domain_coverage.clock_domains is {coverage['clock_domains']} but "
                f"the committed netlist and SDF give {derived['clock_domains']}"
            ),
        ),
        (
            "postlayout",
            (
                f"{path.name}: clock_domain_coverage instance counts are "
                f"{coverage['annotated_instances']}/{coverage['instances']} but the committed files give "
                f"{derived['annotated_instances']}/{derived['instances']}"
            ),
        ),
    ]


def vanish(monkeypatch: pytest.MonkeyPatch, *targets: Path) -> list[Path]:
    """Make each path in `targets` look gone, and fail the test if the lint opens one.

    Every `stat` of a target raises `FileNotFoundError`, as it would for a path
    that names no file; each is appended to the returned list, so a test can
    assert how many times the lint looked.
    """
    real_stat, real_open = Path.stat, Path.open
    looks: list[Path] = []

    def stat_gone(self: Path, *args, **kwargs):
        if self in targets:
            looks.append(self)
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(self))
        return real_stat(self, *args, **kwargs)

    def open_refused(self: Path, *args, **kwargs):
        assert self not in targets, f"the lint opened {self}"
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat_gone)
    monkeypatch.setattr(Path, "open", open_refused)
    return looks


def test_postlayout_netlist_is_read_once_for_freshness_and_coverage(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """The netlist's freshness digest and the clock coverage come from one read (issue #709).

    A second open would serve a netlist agreeing with the edited record, so the
    lint flags the disagreement only if the coverage is re-derived from the
    bytes the provenance digest was taken from.
    """
    current, meta = current_postlayout_record()
    path = postlayout_sandbox / "utmi-top" / "records" / current.name
    target = check_records.REPO_ROOT / ASBUILT_NETLIST
    sdf = (check_records.REPO_ROOT / "layout/usb_utmi_top.sdf").read_text(encoding="utf-8")
    agreeing = clock_domain_coverage(REPLACEMENT_NETLIST, sdf)
    committed = clock_domain_coverage(target.read_text(encoding="utf-8"), sdf)
    coverage = meta["stages"]["functional_verification"]["clock_domain_coverage"]
    for key in ("clock_domains", "annotated_instances", "instances"):
        coverage[key] = agreeing[key]

    opens = count_opens(monkeypatch, target)
    _, findings = edit_and_lint(postlayout_sandbox, path, meta)

    assert opens == [target], f"the lint opened the netlist {len(opens)} time(s)"
    reported = findings_about(findings, path)
    assert not any("has changed since this record" in msg for _, msg in reported), reported
    assert [f for f in reported if "clock_domain_coverage" in f[1]] == coverage_disagreements(
        path, agreeing, committed
    )


def test_postlayout_missing_netlist_keeps_both_diagnostics(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A gone netlist is still a vanished input and a coverage that cannot be re-derived."""
    current, _ = current_postlayout_record()
    target = check_records.REPO_ROOT / ASBUILT_NETLIST
    looks = vanish(monkeypatch, target)

    code, findings = run_lint(postlayout_sandbox, "--experiment", "utmi-top")

    assert code == 1
    assert looks == [target], f"the lint looked for the netlist {len(looks)} time(s)"
    reported = findings_about(findings, current)
    assert (
        "freshness",
        (
            f"{current.name}: provenance input {ASBUILT_NETLIST} no longer exists -- "
            "the record cites a file that is gone"
        ),
    ) in reported, reported
    assert (
        "postlayout",
        (
            f"{current.name}: cannot re-derive clock_domain_coverage -- {ASBUILT_NETLIST} or "
            "layout/usb_utmi_top.sdf is missing"
        ),
    ) in reported, reported


def test_postlayout_stale_netlist_fails_a_standing_record_on_freshness_and_coverage(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A standing record's replaced netlist is a stale input, and the coverage
    re-derives from those same replaced bytes (not from what the record says)."""
    current, meta = current_postlayout_record()
    entry = next(e for e in meta["provenance"]["inputs"] if e["path"] == ASBUILT_NETLIST)
    target = check_records.REPO_ROOT / ASBUILT_NETLIST
    real_open = Path.open

    def serve_replacement(self: Path, *args, **kwargs):
        if self != target:
            return real_open(self, *args, **kwargs)
        data = io.BytesIO(REPLACEMENT_NETLIST.encode("utf-8"))
        if "b" in (args[0] if args else kwargs.get("mode", "r")):
            return data
        return io.TextIOWrapper(data, encoding="utf-8")

    monkeypatch.setattr(Path, "open", serve_replacement)
    code, findings = run_lint(postlayout_sandbox, "--experiment", "utmi-top")
    derived = clock_domain_coverage(
        REPLACEMENT_NETLIST,
        (check_records.REPO_ROOT / "layout/usb_utmi_top.sdf").read_text(encoding="utf-8"),
    )
    coverage = meta["stages"]["functional_verification"]["clock_domain_coverage"]

    assert code == 1
    reported = findings_about(findings, current)
    assert (
        "freshness",
        (
            f"{current.name}: provenance input {ASBUILT_NETLIST} has changed since this record was "
            f"written (recorded {entry['content_hash']}, now "
            f"{sha256_bytes(REPLACEMENT_NETLIST.encode('utf-8'))}) -- the record is stale; re-run the "
            "flow and mint a new record"
        ),
    ) in reported, reported
    assert [f for f in reported if "clock_domain_coverage" in f[1]] == coverage_disagreements(
        current, coverage, derived
    )


@pytest.mark.parametrize(
    "replaced", ["sdf", "netlist", None], ids=["replaced-sdf", "replaced-netlist", "intact"]
)
def test_superseded_postlayout_record_with_replaced_layout_inputs_skips_coverage(
    monkeypatch: pytest.MonkeyPatch, replaced
):
    """The supersession guard stands (issue #716).

    Treated as superseded, the current record's replaced SDF or netlist is
    neither flagged nor re-derived: its freshness reads nothing at all, and
    its coverage is re-derived only while the netlist on disk still hashes to
    the record's pin. With its layout inputs intact, it is -- from the
    netlist's one read.
    """
    path, meta = current_postlayout_record()
    coverage = meta["stages"]["functional_verification"]["clock_domain_coverage"]
    expected = coverage_disagreements(path, ZERO_COVERAGE, dict(coverage))
    coverage.update(ZERO_COVERAGE)
    netlist_path = check_records.REPO_ROOT / ASBUILT_NETLIST
    served = {
        "sdf": {check_records.REPO_ROOT / "layout/usb_utmi_top.sdf": "(DELAYFILE)\n"},
        "netlist": {netlist_path: REPLACEMENT_NETLIST},
        None: {},
    }[replaced]
    for served_path, text in served.items():
        serve_file(monkeypatch, served_path, text.encode("utf-8"))
    opens = count_opens(monkeypatch, netlist_path)
    reads = check_records.FileReads()
    findings = check_records.Findings()

    check_records.check_freshness(meta, path, findings, {meta["record_id"]}, reads=reads)

    assert findings.items == [] and opens == [], "a superseded record's freshness reads nothing"

    by_filename = {p.name: read_meta(p) for p in path.parent.glob("*.md")}
    check_records.check_postlayout(
        meta, path, findings, by_filename=by_filename, reads=reads, is_superseded=True
    )

    reported = findings_about(findings, path)
    assert not any("has changed since this record" in msg for _, msg in reported), reported
    assert opens == [netlist_path], opens
    if replaced is None:
        assert [f for f in reported if "clock_domain_coverage" in f[1]] == expected, reported
    else:
        assert not [f for f in reported if "clock_domain_coverage" in f[1]], reported


def test_postlayout_coverage_falls_back_to_the_netlist_when_the_record_does_not_cite_it(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A record that cites no netlist input still has its coverage re-derived
    from the netlist on disk."""
    current, meta = current_postlayout_record()
    path = postlayout_sandbox / "utmi-top" / "records" / current.name
    meta["provenance"]["inputs"] = [
        entry for entry in meta["provenance"]["inputs"] if entry["path"] != ASBUILT_NETLIST
    ]
    coverage = meta["stages"]["functional_verification"]["clock_domain_coverage"]
    expected = coverage_disagreements(path, ZERO_COVERAGE, dict(coverage))
    coverage.update(ZERO_COVERAGE)
    target = check_records.REPO_ROOT / ASBUILT_NETLIST
    opens = count_opens(monkeypatch, target)

    _, findings = edit_and_lint(postlayout_sandbox, path, meta)

    assert opens == [target], f"the lint opened the netlist {opens}"
    reported = findings_about(findings, path)
    assert [f for f in reported if "clock_domain_coverage" in f[1]] == expected, reported


@pytest.mark.parametrize(
    "rel", [ASBUILT_NETLIST, check_records.POSTLAYOUT_LAYOUT_OUTPUTS[1]], ids=["netlist", "sdf"]
)
def test_postlayout_coverage_needs_neither_input_on_disk_once_it_has_their_bytes(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch, rel: str
):
    """An input deleted between its digest and the coverage pass is not missing.

    The bytes the freshness or the artifact digest was taken from are the
    ones the coverage decodes, so the coverage asks the filesystem for
    neither input again (issue #813). The input is gone from the filesystem's
    point of view from the lint's first open of it on. The record claims a
    coverage the committed files do not give, and the lint reports that
    against the bytes it read rather than a coverage it cannot re-derive.
    """
    current, meta = current_postlayout_record()
    path = postlayout_sandbox / "utmi-top" / "records" / current.name
    target = check_records.REPO_ROOT / rel
    coverage = meta["stages"]["functional_verification"]["clock_domain_coverage"]
    expected = coverage_disagreements(path, ZERO_COVERAGE, dict(coverage))
    coverage.update(ZERO_COVERAGE)
    opens = count_opens(monkeypatch, target)
    real_stat = Path.stat

    def gone_after_its_first_open(self: Path, *args, **kwargs):
        if self == target and opens:
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(self))
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", gone_after_its_first_open)

    _, findings = edit_and_lint(postlayout_sandbox, path, meta)

    assert opens == [target], f"the lint opened {rel} {opens}"
    reported = findings_about(findings, path)
    assert [f for f in reported if "clock_domain_coverage" in f[1]] == expected, reported


# --------------------------------------------------------------------------
# The committed SPEF is hashed once per lint (issue #828)
#
# Every post-layout record of the real top cites the same committed
# `layout/usb_utmi_top.spef` as an artifact, and the artifact hash loop only
# digests it: no check parses it, unlike the SDF and the envelopes above.
# The lint reads the file once, on a record's first valid citation of it,
# and every record's artifact hash loop compares that digest -- or that the
# file is missing -- with its own pin. A missing file is still reported by
# every record that cites it, and a superseded record's mismatch is still
# exempt.
# --------------------------------------------------------------------------
SPEF_REL = check_records.POSTLAYOUT_LAYOUT_OUTPUTS[0]
SPEF_PATH = check_records.REPO_ROOT / SPEF_REL
REBUILT_SPEF = b"*SPEF rebuilt while the lint was not looking\n"


def postlayout_chain(sandbox: Path) -> tuple[list[tuple[Path, dict]], list[tuple[Path, dict]]]:
    """The post-layout records under `sandbox`'s `utmi-top` experiment, oldest first:
    `(standing, superseded)`, each with its metadata."""
    parsed = [
        (path, read_meta(path))
        for path in sorted((sandbox / "utmi-top" / "records").glob("*.md"))
    ]
    records = [
        (path, meta)
        for path, meta in parsed
        if meta.get("record_kind") == "postlayout-verification"
    ]
    superseded = check_records.superseded_record_ids([meta for _, meta in records])
    return (
        [(path, meta) for path, meta in records if meta["record_id"] not in superseded],
        [(path, meta) for path, meta in records if meta["record_id"] in superseded],
    )


def spef_pin(meta: dict) -> str:
    """The hash a record pins its committed SPEF artifact at."""
    return check_records.artifact_entry(meta, Path(SPEF_REL).name)["content_hash"]


def stale_spef(name: str, recorded: str, data: bytes) -> tuple[str, str]:
    """The artifact finding for record `name` once the SPEF hashes to `data`."""
    return (
        "postlayout",
        f"{name}: provenance artifact {SPEF_REL} has changed since this record was written "
        f"(recorded {recorded}, now {sha256_bytes(data)}) -- the record is stale; re-run the "
        "flow and mint a new record",
    )


def gone_spef(name: str) -> tuple[str, str]:
    """The artifact finding for record `name` once the SPEF is missing."""
    return (
        "postlayout",
        f"{name}: provenance artifact {SPEF_REL} no longer exists -- the record cites a file "
        "that is gone",
    )


def postlayout_lookup(path: Path) -> dict[str, dict]:
    """The experiment's records by filename, as `lint_experiment` hands them to the check."""
    return {p.name: read_meta(p) for p in path.parent.glob("*.md")}


def test_postlayout_spef_is_hashed_once_per_lint(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """One open of the committed SPEF serves every post-layout record's artifact check.

    The one open serves a rebuilt SPEF; a second would serve the committed
    file again. So a lint that hashed the file once per record would open it
    once per record and flag nothing, and the lint flags exactly the standing
    records only if every record's pin is compared with the first read. The
    superseded records keep their mismatch exemption, and the extraction and
    STA comparisons, which judge each record's own pins, report nothing.
    """
    standing, superseded = postlayout_chain(postlayout_sandbox)
    assert standing and superseded, "fixture: the chain must hold both kinds of record"
    served = {"now": REBUILT_SPEF, "after_first_open": SPEF_PATH.read_bytes()}
    opens = serve_one_file(monkeypatch, SPEF_PATH, served)

    code, findings = run_lint(postlayout_sandbox)

    assert code == 1
    assert opens == ["rb"], f"the lint opened the SPEF {len(opens)} time(s)"
    assert findings.items == [
        stale_spef(path.name, spef_pin(meta), REBUILT_SPEF) for path, meta in standing
    ], findings.items


def test_each_lint_hashes_the_spef_for_itself(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """The observation lives one lint: the next lint in the same process reads again.

    The SPEF is rebuilt between two lints. The first read the committed file
    and was clean; the second must judge the standing record by the file as
    it reads it now. Nothing may survive on the module between `main` calls,
    or one lint's digest would go on judging every later one.
    """
    served = {"now": SPEF_PATH.read_bytes()}
    opens = serve_one_file(monkeypatch, SPEF_PATH, served)

    assert run_lint(postlayout_sandbox)[0] == 0
    served["now"] = REBUILT_SPEF
    code, findings = run_lint(postlayout_sandbox)

    assert code == 1
    assert opens == ["rb", "rb"], f"the lint opened the SPEF {len(opens)} time(s)"
    (current, meta), *rest = postlayout_chain(postlayout_sandbox)[0]
    assert not rest, "fixture: one standing post-layout record"
    assert findings.items == [stale_spef(current.name, spef_pin(meta), REBUILT_SPEF)], (
        findings.items
    )


def test_missing_spef_is_reported_by_every_record_that_cites_it(
    postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """A gone SPEF is still reported -- by every record citing it, standing or superseded.

    The file is missing at the lint's one look for it; from a second look on
    it would be back, so a record behind the first must not ask again. Each
    gets the diagnostic the hash loop gave before the digest was shared.
    """
    standing, superseded = postlayout_chain(postlayout_sandbox)
    assert standing and superseded, "fixture: the chain must hold both kinds of record"
    # The file is there on disk; to the lint it is gone from its first look on.
    looks = vanish(monkeypatch, SPEF_PATH)

    code, findings = run_lint(postlayout_sandbox)

    assert code == 1
    assert looks == [SPEF_PATH], f"the lint looked for the SPEF {len(looks)} time(s)"
    assert findings.items == [
        gone_spef(path.name) for path, _ in sorted(standing + superseded)
    ], findings.items


def test_lint_without_a_postlayout_record_never_opens_the_spef(
    phys_sandbox: Path, monkeypatch: pytest.MonkeyPatch
):
    """On demand means absent: no post-layout record, no citation, no open."""
    opens = serve_one_file(monkeypatch, SPEF_PATH, {"now": REBUILT_SPEF})
    assert postlayout_chain(phys_sandbox) == ([], [])

    code, findings = run_lint(phys_sandbox)

    assert code == 0, findings.items
    assert opens == []


@pytest.mark.parametrize("citation", ["omitted", "unhashed"])
def test_a_postlayout_record_that_cites_no_spef_does_not_open_it(
    monkeypatch: pytest.MonkeyPatch, citation: str
):
    """The file is read for a record's valid artifact citation, not for the lack of one.

    The standing record's SPEF row is dropped, or left without the hash the
    hash loop needs: each is its own finding, and neither makes the lint read
    a file the record does not cite.
    """
    path, meta = current_postlayout_record()
    entry = check_records.artifact_entry(meta, Path(SPEF_REL).name)
    if citation == "omitted":
        meta["provenance"]["artifacts"].remove(entry)
        expected = (
            f"{path.name}: the record must cite ['{SPEF_REL}'] -- the SPEF and SDF are the "
            "evidence the lint re-hashes against the envelopes"
        )
    else:
        del entry["content_hash"]
        expected = (
            f"{path.name}: provenance.artifacts entry must carry `path` and `content_hash`: "
            f"{entry!r}"
        )
    opens = serve_one_file(monkeypatch, SPEF_PATH, {"now": REBUILT_SPEF})
    findings = check_records.Findings()

    check_records.check_postlayout(meta, path, findings, by_filename=postlayout_lookup(path), reads=check_records.FileReads())

    assert expected in findings_msg(findings, "postlayout"), findings.items
    assert opens == []


def test_a_postlayout_check_called_on_its_own_hashes_the_spef_for_itself(
    monkeypatch: pytest.MonkeyPatch,
):
    """A check called directly, with file reads of its own, still judges the file on disk.

    The suite's direct calls give the check a fresh `FileReads`, which reads
    the file for itself, once per call.
    """
    path, meta = current_postlayout_record()
    opens = serve_one_file(monkeypatch, SPEF_PATH, {"now": REBUILT_SPEF})
    findings = [check_records.Findings() for _ in range(2)]

    for found in findings:
        check_records.check_postlayout(meta, path, found, by_filename=postlayout_lookup(path), reads=check_records.FileReads())

    assert opens == ["rb", "rb"], f"the check opened the SPEF {len(opens)} time(s)"
    expected = [stale_spef(path.name, spef_pin(meta), REBUILT_SPEF)]
    assert [found.items for found in findings] == [expected, expected], findings


def test_a_lint_of_another_tree_judges_that_trees_spef(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """Every cited path is read under the `REPO_ROOT` the lint runs with.

    A lint of another tree -- the mint tests repoint `REPO_ROOT` at one --
    must judge that tree's SPEF, never the one under the checkout the module
    was imported from.
    """
    path, meta = current_postlayout_record()
    checkout_spef = SPEF_PATH
    monkeypatch.setattr(check_records, "REPO_ROOT", tmp_path)
    (tmp_path / SPEF_REL).parent.mkdir(parents=True)
    (tmp_path / SPEF_REL).write_bytes(REBUILT_SPEF)
    checkout_opens = count_opens(monkeypatch, checkout_spef)
    tree_opens = count_opens(monkeypatch, tmp_path / SPEF_REL)
    findings = check_records.Findings()

    check_records.check_postlayout(
        meta, path, findings, by_filename=postlayout_lookup(path), reads=check_records.FileReads()
    )

    assert stale_spef(path.name, spef_pin(meta), REBUILT_SPEF) in findings.items, findings.items
    assert tree_opens == [tmp_path / SPEF_REL]
    assert checkout_opens == []


def test_physical_falsely_passing_unconstrained_timing_fails(phys_sandbox: Path):
    def fake_pass(meta: dict):
        meta["timing"]["worst_slack_ns"] = 1e39
        meta["timing"]["total_negative_slack_ns"] = 0.0
        meta["timing"]["verdict"] = "pass"

    checks = checks_in(mutate_phys(phys_sandbox, fake_pass))
    assert "timing-gate" in checks and "physical" in checks


def test_physical_record_dropping_a_clock_domain_fails(phys_sandbox: Path):
    def one_clock(meta: dict):
        meta["timing"]["coverage"]["clocks_applied"] = [{"port": "clk_144", "period_ns": 6.944}]

    assert any("clk_utmi" in msg for msg in findings_msg(mutate_phys(phys_sandbox, one_clock), "physical"))


def test_physical_corner_eligibility_names_the_clock_audits_missing_domains(phys_sandbox: Path):
    """One list for both findings: the corner verdict reuses the clock audit's
    missing domains instead of reading the rows again (issue #818)."""
    path = layout_of_record_physical_record(phys_sandbox)
    timing = read_meta(path)["timing"]
    if (
        timing["verdict"] != "pass" or timing["hold_verdict"] != "pass"
        or timing["coverage"]["timing_status"] != "constrained"
    ):
        pytest.skip("the committed nominal corner does not reach the clock-coverage condition")

    def one_clock_and_a_claim(meta: dict):
        meta["timing"]["coverage"]["clocks_applied"] = [{"port": "clk_144", "period_ns": 6.944}]
        meta["timing"]["coverage"]["corner_eligible"] = True

    messages = findings_msg(mutate_phys(phys_sandbox, one_clock_and_a_claim), "physical")
    audit = f"{path.name}: STA did not constrain clock domain(s) ['clk_utmi']"
    assert f"{audit} -- every register in each declared domain must be timed before the corner reads as covered" in messages, messages
    assert (
        f"{path.name}: timing.coverage.corner_eligible is true but STA did not constrain clock "
        "domain(s) ['clk_utmi'] -- a sentinel, a coverage gap or a negative margin cannot become success"
    ) in messages, messages


def test_physical_item5_eligibility_cannot_be_asserted(phys_sandbox: Path):
    assert any(
        "corner_eligible" in msg
        for msg in findings_msg(mutate_phys(phys_sandbox, lambda m: m["timing"]["coverage"].__setitem__("corner_eligible", True)), "physical")
    )
    assert any(
        "item_5_eligible" in msg
        for msg in findings_msg(mutate_phys(phys_sandbox, lambda m: m["timing"]["coverage"].__setitem__("item_5_eligible", True)), "physical")
    )


@pytest.mark.parametrize("declared_run", [
    1, None, "tt_025C_1v80", {"tt_025C_1v80": True}, ["tt_025C_1v80", 1],
])
def test_item5_malformed_run_matrix_reports_both_findings(phys_sandbox: Path, declared_run):
    path = layout_of_record_physical_record(phys_sandbox)
    # The coverage finding needs a run with fewer members than committed
    # corners. The nominal record stands alone in its run only when the other
    # corners were not re-minted with it (a six-corner re-run gives it five
    # siblings), so take the siblings out rather than rely on history.
    run = read_meta(path)["record_id"].rsplit("-", 1)[0]
    for sibling in physical_records(phys_sandbox):
        if sibling != path and read_meta(sibling)["record_id"].rsplit("-", 1)[0] == run:
            sibling.unlink()
    meta = read_meta(path)
    meta["corner_matrix"]["run"] = declared_run
    meta["timing"]["coverage"]["item_5_eligible"] = True

    code, findings = edit_and_lint(phys_sandbox, path, meta)
    assert code == 1
    prefix = f"{path.name}: item_5_eligible is true but "
    messages = [
        msg.removeprefix(prefix)
        for msg in findings_msg(findings, "physical")
        if msg.startswith(prefix)
    ]
    assert any("1 record(s) for 6 committed corner(s)" in msg for msg in messages), messages
    assert f"corner_matrix.run must be a list of strings, got {declared_run!r}" in messages


@pytest.mark.parametrize("record_id", [
    ["tt_025C_1v80"], {"corner": "tt_025C_1v80"}, [], {},
])
def test_item5_array_or_object_record_id_fails_lint(phys_sandbox: Path, record_id):
    path = layout_of_record_physical_record(phys_sandbox)
    meta = read_meta(path)
    meta["record_id"] = record_id
    meta["timing"]["coverage"]["item_5_eligible"] = True

    code, findings = edit_and_lint(phys_sandbox, path, meta)
    assert code == 1
    assert f"{path.name}: record_id must be a string, got {record_id!r}" in findings_msg(findings, "record-id")
    assert any(
        f"{path.name}: item_5_eligible is true but record_id {record_id!r} is not a string" in msg
        for msg in findings_msg(findings, "physical")
    )


def test_check_physical_leaves_the_item5_claim_to_the_run_rule(phys_sandbox: Path):
    """One owner: `check_physical` audits the corner, `check_physical_item5` judges the run claim."""
    path = layout_of_record_physical_record(phys_sandbox)
    meta = read_meta(path)
    meta["timing"]["coverage"]["item_5_eligible"] = True

    findings = check_records.Findings()
    check_records.check_physical(meta, path, findings, reads=check_records.FileReads())
    assert not any("item_5_eligible" in msg for msg in findings_msg(findings, "physical"))


def test_physical_record_understating_a_complete_corner_fails(phys_sandbox: Path):
    """A pass on both verdicts with complete coverage must say it is eligible."""
    def complete(meta: dict):
        cov = meta["timing"]["coverage"]
        cov["constraint_completeness"] = {
            "status": "complete", "unconstrained_endpoints": 0, "unclocked_registers": 0,
            "unconstrained_endpoint_sample": [], "unclocked_register_sample": []}
        cov["corner_eligible"] = False
        cov["item_5_eligible"] = False

    meta = read_meta(layout_of_record_physical_record(phys_sandbox))
    if meta["timing"]["verdict"] != "pass" or meta["timing"]["hold_verdict"] != "pass":
        pytest.skip("the committed nominal corner does not pass both verdicts")
    assert any("understates" in msg for msg in findings_msg(mutate_phys(phys_sandbox, complete), "physical"))


def test_physical_hold_verdict_must_match_the_numbers(phys_sandbox: Path):
    meta = read_meta(layout_of_record_physical_record(phys_sandbox))
    if meta["timing"]["hold_verdict"] != "pass":
        pytest.skip("the committed nominal record does not pass hold")
    assert any(
        "state the real verdict" in msg
        for msg in findings_msg(mutate_phys(phys_sandbox, lambda m: m["timing"].__setitem__("hold_verdict", "fail")), "physical")
    )


def test_physical_lvs_pairings_cannot_be_asserted(phys_sandbox: Path):
    def invent(meta: dict):
        meta["stages"]["lvs"]["supply_to_signal_pairings"] = [
            {"layout": "VGND", "reference": "TXREADY", "pin": True}]

    assert any("supply_to_signal_pairings" in msg for msg in findings_msg(mutate_phys(phys_sandbox, invent), "physical"))


def test_physical_waiver_is_refused(phys_sandbox: Path):
    def waive(meta: dict):
        meta["timing"]["waiver"] = {"reason": "r", "author": "a", "date": "2026-12-08"}
        meta["timing"]["verdict"] = "waived"

    messages = findings_msg(mutate_phys(phys_sandbox, waive), "timing-gate")
    assert any("timing.waiver must be null" in msg for msg in messages), messages


def test_physical_record_omitting_an_envelope_fails(phys_sandbox: Path):
    def drop(meta: dict):
        meta["provenance"]["artifacts"] = [
            a for a in meta["provenance"]["artifacts"] if not a["path"].endswith("/sta-cdc-report.json")
        ]

    assert any("sta-cdc-report.json" in msg for msg in findings_msg(mutate_phys(phys_sandbox, drop), "physical"))


def test_physical_record_of_another_corner_cannot_cite_layout_artifacts(phys_sandbox: Path):
    """Decision record 0017: only the layout-of-record corner's record (the
    nominal corner's, before it) carries the committed stream and the ERC read."""
    both = (check_records.LAYOUT_OF_RECORD_CORNER, check_records.NOMINAL_CORNER)
    other = next(p for p in physical_records(phys_sandbox) if read_meta(p)["corner"] not in both)
    gds = next(a for a in read_meta(layout_of_record_physical_record(phys_sandbox))["provenance"]["artifacts"]
               if a["path"].endswith("/usb_utmi_top.gds"))

    def borrow(m: dict):
        m["provenance"]["artifacts"].append(gds)

    messages = findings_msg(mutate_phys(phys_sandbox, borrow, other), "physical")
    assert any("only the layout-of-record" in msg for msg in messages), messages
    assert any("must cite" in msg and "layout/usb_utmi_top.def" in msg for msg in messages), messages
    assert any("must carry the ERC supply read" in msg for msg in findings_msg(
        mutate_phys(phys_sandbox, lambda m: m["stages"]["erc"].__setitem__("ran", False)), "physical"))


def test_physical_erc_block_must_quote_the_report(phys_sandbox: Path):
    def wrong(meta: dict):
        meta["stages"]["erc"]["erc_status"] = "violations"
        meta["stages"]["erc"]["supply_islands"] = {"VPWR": 2, "VGND": 1}
        meta["stages"]["erc"]["input_content_hash"] = "sha256:not-the-gds"

    messages = findings_msg(mutate_phys(phys_sandbox, wrong), "physical")
    assert sum("erc_status" in m for m in messages) == 1
    assert sum("supply_islands" in m for m in messages) == 1
    assert sum("input_content_hash" in m for m in messages) == 1


def test_physical_superseding_a_synthesis_record_fails(phys_sandbox: Path):
    synthesis = read_meta(layout_of_record_physical_record(phys_sandbox))["design"]["netlist"]["synthesis_record"]
    findings = mutate_phys(phys_sandbox, lambda m: m.__setitem__("supersedes", synthesis))
    assert any("supersession stays within one record kind" in msg for msg in findings_msg(findings, "physical"))

    synth_path = phys_sandbox / "utmi-top" / "records" / f"{synthesis}.md"
    physical_id = read_meta(layout_of_record_physical_record(phys_sandbox))["record_id"]
    findings = mutate_phys(phys_sandbox, lambda m: m.__setitem__("supersedes", physical_id), synth_path)
    assert any("supersession stays within one record kind" in msg for msg in findings_msg(findings, "required-field"))


def test_physical_netlist_must_be_the_one_the_synthesis_record_pinned(phys_sandbox: Path):
    def foreign(meta: dict):
        meta["design"]["netlist"]["sha256"] = "sha256:deadbeef"
        for entry in meta["provenance"]["inputs"]:
            if entry["path"] == "design/netlist/usb_utmi_top.v":
                entry["content_hash"] = "sha256:deadbeef"

    assert any("pinned" in msg for msg in findings_msg(mutate_phys(phys_sandbox, foreign), "physical"))
    assert any(
        "names no record" in msg
        for msg in findings_msg(mutate_phys(phys_sandbox, lambda m: m["design"]["netlist"].__setitem__("synthesis_record", None)), "physical")
    )


def test_item5_needs_every_corner_of_the_run(tmp_path: Path):
    committed = ["a", "b", "c"]
    def record(corner: str, corner_eligible: bool, item5: bool, run=None) -> tuple[Path, dict]:
        meta = {"record_kind": "physical", "record_id": f"20261208-000000-abc0000-{corner}",
                "corner_matrix": {"run": run or committed},
                "timing": {"coverage": {"corner_eligible": corner_eligible, "item_5_eligible": item5}}}
        return tmp_path / f"{corner}.md", meta

    findings = check_records.Findings()
    check_records.check_physical_item5([record("a", True, True), record("b", True, False), record("c", True, False)],
                                       committed, findings)
    assert not findings.items
    findings = check_records.Findings()
    check_records.check_physical_item5([record("a", False, True), record("b", True, False), record("c", True, False)],
                                       committed, findings)
    assert any("abc0000-a" in msg and "is not corner-eligible" in msg for _, msg in findings.items)
    findings = check_records.Findings()
    check_records.check_physical_item5([record("a", True, True), record("b", True, False)],
                                       committed, findings)
    assert any("2 record(s) for 3 committed" in msg for _, msg in findings.items)


def test_item5_claim_on_a_complete_run_with_an_incomplete_declared_matrix_fails(tmp_path: Path):
    """Six records on disk do not make a run the committed matrix if the record says otherwise."""
    committed = ["a", "b", "c"]
    def record(corner: str, item5: bool) -> tuple[Path, dict]:
        meta = {"record_kind": "physical", "record_id": f"20261208-000000-abc0000-{corner}",
                "corner_matrix": {"run": ["a", "b"]},
                "timing": {"coverage": {"corner_eligible": True, "item_5_eligible": item5}}}
        return tmp_path / f"{corner}.md", meta

    findings = check_records.Findings()
    check_records.check_physical_item5(
        [record("a", True), record("b", False), record("c", False)], committed, findings)
    assert len(findings.items) == 1, findings.items
    assert findings.items[0][1] == (
        "a.md: item_5_eligible is true but corner_matrix.run declares ['a', 'b'], "
        "not the committed matrix ['a', 'b', 'c']")


def test_item5_claim_on_a_record_without_a_string_id_fails(tmp_path: Path):
    """A record that cannot be grouped with a run cannot have its claim checked against siblings."""
    def record(record_id, item5: bool) -> tuple[Path, dict]:
        meta = {"record_kind": "physical", "record_id": record_id,
                "corner_matrix": {"run": ["a", "b", "c"]},
                "timing": {"coverage": {"corner_eligible": True, "item_5_eligible": item5}}}
        return tmp_path / f"{record_id}.md", meta

    findings = check_records.Findings()
    check_records.check_physical_item5(
        [record(20261208, True), record(None, True)], ["a", "b", "c"], findings)
    assert len(findings.items) == 2, findings.items
    assert all("item_5_eligible" in msg and "record_id" in msg for _, msg in findings.items)
    findings = check_records.Findings()
    check_records.check_physical_item5([record(20261208, False)], ["a", "b", "c"], findings)
    assert not findings.items


def test_a_failed_physical_corner_is_evidence_not_a_finding(tmp_path: Path):
    failed = {"record_kind": "physical", "timing": {"verdict": "fail", "worst_slack_ns": -1.15,
                                                     "total_negative_slack_ns": -13.9, "waiver": None}}
    findings = check_records.Findings()
    check_records.check_timing_gate(failed, tmp_path / "r.md", findings)
    assert not findings.items
    failed.pop("record_kind")
    check_records.check_timing_gate(failed, tmp_path / "r.md", findings)
    assert "timing-gate" in checks_in(findings)


def test_synthesis_and_physical_tips_of_one_corner_do_not_fork():
    def record(record_id: str, kind) -> tuple[Path, dict]:
        return Path(f"{record_id}.md"), {"record_id": record_id, "record_kind": kind, "supersedes": None}

    assert check_records.find_chain_anomalies([
        record("20261208-000000-abc0000-tt_025C_1v80", "synthesis-only"),
        record("20261208-000000-abc0000-tt_025C_1v80", "physical"),
    ], set()) == []
    assert len(check_records.find_chain_anomalies([
        record("20261208-000000-abc0000-tt_025C_1v80", "physical"),
        record("20261208-000001-abc0000-tt_025C_1v80", "physical"),
    ], set())) == 1


# --------------------------------------------------------------------------
# Issue #710: a scalar record-meta leaf of the wrong JSON type
#
# #692 guards the block's root and #701 two named scalars; the nested blocks
# are #693's. Every other scalar leaf reached the checks unchecked, where five
# patterns -- a path join, a numeric comparison, a set-membership test, a dict
# key and a sort -- raised on a wrong-typed value before the report printed.
# Each site is now a finding naming the record and its dotted path, and the
# rest of the report still prints.
# --------------------------------------------------------------------------
WRONG_JSON_TYPES = {
    "array": [],
    "object": {},
    "number": 1,
    "boolean": True,
    "null": None,
    "string": "x",
}
TESTCASE_EXCLUDED = "stages.functional_verification.testcase_selection.excluded"
SLACKS = "timing.worst_slack_ns and .total_negative_slack_ns must both be numbers"


def must_be(dotted: str, expected: str) -> str:
    """`<dotted> must be <expected>, got <value>`: a finding naming the leaf and its type."""
    return f"{dotted} must be {expected}, got {{v}}"


def not_one_of(dotted: str, valid: set[str]) -> str:
    """A set-membership finding, which already quotes the value it refused."""
    return f"{dotted} {{v}} is not one of {sorted(valid)}"


def unhashed(dotted: str) -> str:
    return f"{dotted} {{v}} is not in provenance.inputs (unhashed input)"


def not_a_string_element(block: str, index: int) -> str:
    """The shared shape pass's finding for one malformed string-array element: the
    block's path, then the offending element's own full path."""
    return f"{block} must be an array of strings, but element(s) at {block}[{index}] are not strings"


def set_leaf(meta: dict, dotted: str, value) -> None:
    """Replace the leaf that `a.b[2].c` names in `meta` with `value`, in place."""
    tokens: list = []
    for part in dotted.split("."):
        name, bracket, index = part.partition("[")
        tokens.append(name)
        if bracket:
            tokens.append(int(index.rstrip("]")))
    node = meta
    for token in tokens[:-1]:
        node = node[token]
    node[tokens[-1]] = value


def newest_analog_record(sandbox: Path) -> Path:
    return max((sandbox / ANALOG_EXPERIMENT / "records").glob("*.md"))


def newest_postlayout_record(sandbox: Path) -> Path:
    records = sandbox / "utmi-top" / "records"
    return records / max(postlayout_citations(records))


def leaf_site(
    fixture: str, pick, dotted: str, types: str, check: str, template: str
) -> list[pytest.ParameterSet]:
    """One param per wrong type (space-separated `WRONG_JSON_TYPES` names) at one
    measured crash site. The id names the sandbox, the leaf and the type;
    `template` carries `{v}` for the value's repr."""
    return [
        pytest.param(
            fixture, pick, dotted, WRONG_JSON_TYPES[wrong], check, template,
            id=f"{fixture}-{dotted}={wrong}",
        )
        for wrong in types.split()
    ]


SCALAR_SITES = [
    # A path join: the shared hash loop, so every record kind has a row.
    *leaf_site("sandbox", standing_record, "provenance.inputs[0].path", "array object number null",
          "provenance", must_be("provenance.inputs[0].path", "a string")),
    *leaf_site("sandbox", standing_record, "provenance.artifacts[0].path", "array",
          "provenance", must_be("provenance.artifacts[0].path", "a string")),
    *leaf_site("synth_sandbox", synth_record, "provenance.inputs[0].path", "array",
          "provenance", must_be("provenance.inputs[0].path", "a string")),
    # A superseded record's inputs are never re-hashed, so the hash loop is
    # not reached to say it.
    *leaf_site("synth_sandbox", superseded_synth_record, "provenance.inputs[0].path", "array",
          "provenance", must_be("provenance.inputs[0].path", "a string")),
    *leaf_site("analog_sandbox", newest_analog_record, "provenance.inputs[0].path", "array",
          "provenance", must_be("provenance.inputs[0].path", "a string")),
    *leaf_site("phys_sandbox", layout_of_record_physical_record, "provenance.artifacts[0].path", "object",
          "provenance", must_be("provenance.artifacts[0].path", "a string")),
    *leaf_site("postlayout_sandbox", newest_postlayout_record, "provenance.inputs[0].path", "array",
          "provenance", must_be("provenance.inputs[0].path", "a string")),
    # A numeric comparison: `pass_problem` asked by `physical_eligibility_problem`.
    *leaf_site("phys_sandbox", layout_of_record_physical_record, "timing.worst_slack_ns", "array null object string",
          "timing-gate", SLACKS),
    *leaf_site("phys_sandbox", layout_of_record_physical_record, "timing.total_negative_slack_ns", "array null object string",
          "timing-gate", SLACKS),
    # A set-membership test.
    *leaf_site("sandbox", standing_record, "timing.verdict", "array object", "timing-gate",
          not_one_of("timing.verdict", check_records.VALID_TIMING_VERDICTS)),
    *leaf_site("analog_sandbox", newest_analog_record, "stages.lvs.power_connectivity.status", "array object",
          "analog-layout", not_one_of("stages.lvs.power_connectivity.status", check_records.VALID_ANALOG_POWER_STATUSES)),
    *leaf_site("analog_sandbox", newest_analog_record, "stages.lvs_curated.power_connectivity.status", "array object",
          "analog-layout", not_one_of("stages.lvs_curated.power_connectivity.status", check_records.VALID_ANALOG_POWER_STATUSES)),
    *leaf_site("sandbox", standing_record, "stages.lvs.power_connectivity.status", "array object",
          "power-connectivity", not_one_of("stages.lvs.power_connectivity.status", check_records.VALID_POWER_CONNECTIVITY_STATUSES)),
    *leaf_site("phys_sandbox", layout_of_record_physical_record, "stages.lvs.power_connectivity.status", "array",
          "power-connectivity", not_one_of("stages.lvs.power_connectivity.status", check_records.VALID_POWER_CONNECTIVITY_STATUSES)),
    # A list member the shared shape pass drops whole before the set test reads
    # it, naming the element by its full path.
    *leaf_site("synth_sandbox", synth_record, "design.sources[0]", "array object",
          "record-shape", not_a_string_element("design.sources", 0)),
    *leaf_site("phys_sandbox", layout_of_record_physical_record, "design.sources[0]", "array object",
          "record-shape", not_a_string_element("design.sources", 0)),
    # A dict key.
    *leaf_site("analog_sandbox", newest_analog_record, "design.netlist", "array object", "analog-layout", unhashed("design.netlist")),
    *leaf_site("analog_sandbox", newest_analog_record, "design.gds", "array object", "analog-layout", unhashed("design.gds")),
    *leaf_site("analog_sandbox", newest_analog_record, "design.generator", "array object", "analog-layout", unhashed("design.generator")),
    *leaf_site("phys_sandbox", layout_of_record_physical_record, "timing.coverage.clocks_applied[0].port", "array object",
          "physical", must_be("timing.coverage.clocks_applied[0].port", "a string")),
    *leaf_site("postlayout_sandbox", newest_postlayout_record, TESTCASE_EXCLUDED + "[0].name", "array object",
          "postlayout", must_be(TESTCASE_EXCLUDED + "[0].name", "a string")),
    *leaf_site("sandbox", standing_record, "stages.drc.deck.known_coverage_gaps[0].id", "array object",
          "drc-deck", must_be("stages.drc.deck.known_coverage_gaps[0].id", "a string")),
    # A sort: the name hashes, but does not order against the strings beside it.
    *leaf_site("postlayout_sandbox", newest_postlayout_record, TESTCASE_EXCLUDED + "[0].name", "number boolean null",
          "postlayout", must_be(TESTCASE_EXCLUDED + "[0].name", "a string")),
    # An attribute (`str.removeprefix`).
    *leaf_site("postlayout_sandbox", newest_postlayout_record, "design.netlist.sha256", "number boolean",
          "postlayout", must_be("design.netlist.sha256", "a string")),
]


@pytest.mark.parametrize(("fixture", "pick", "dotted", "value", "check", "template"), SCALAR_SITES)
def test_wrong_typed_scalar_leaf_is_a_finding_naming_the_path(
    request: pytest.FixtureRequest, fixture: str, pick, dotted: str, value, check: str, template: str
):
    """The issue's sites, one leaf at a time: a finding under the check that
    reads the leaf, naming the record and the dotted path; never a traceback."""
    flow_dir: Path = request.getfixturevalue(fixture)
    record = pick(flow_dir)
    meta = read_meta(record)
    set_leaf(meta, dotted, value)

    code, findings = edit_and_lint(flow_dir, record, meta)

    assert code == 1
    expected = f"{record.name}: " + template.replace("{v}", repr(value))
    assert (check, expected) in findings.items, findings.items


CLI_SITES = [
    next(p for p in SCALAR_SITES if p.id == wanted)
    for wanted in (
        "sandbox-provenance.inputs[0].path=array",
        "phys_sandbox-timing.worst_slack_ns=string",
        "analog_sandbox-stages.lvs.power_connectivity.status=array",
        f"postlayout_sandbox-{TESTCASE_EXCLUDED}[0].name=number",
        "postlayout_sandbox-design.netlist.sha256=boolean",
        "phys_sandbox-design.sources[0]=array",
    )
]


@pytest.mark.parametrize(("fixture", "pick", "dotted", "value", "check", "template"), CLI_SITES)
def test_wrong_typed_scalar_leaf_exits_1_with_the_report_and_no_traceback(
    request: pytest.FixtureRequest, fixture: str, pick, dotted: str, value, check: str, template: str
):
    """The CLI: exit 1 for the finding, the whole report on stdout, nothing on stderr."""
    flow_dir: Path = request.getfixturevalue(fixture)
    record = pick(flow_dir)
    meta = read_meta(record)
    set_leaf(meta, dotted, value)

    write_meta(record, meta)
    run_flow.rebuild_manifest(record.parent)
    result = run_cli(flow_dir)

    assert result.returncode == 1, result.stderr
    assert result.stderr == "", result.stderr
    assert "FAIL -- " in result.stdout, result.stdout
    expected = f"{record.name}: " + template.replace("{v}", repr(value))
    assert f"[{check}" in result.stdout and expected in result.stdout, result.stdout
    # The rest of the report still prints: every experiment was linted.
    assert f"append-only  : {record.parent.parent.name}:" in result.stdout, result.stdout


def test_findings_from_the_rest_of_the_run_still_print_after_a_wrong_typed_leaf(sandbox: Path):
    """One wrong-typed leaf neither hides the other records' findings nor the report."""
    records = sorted((sandbox / "smoke-utmi_stub" / "records").glob("*.md"))
    target = standing_record(sandbox)
    other = next(p for p in records if p != target)
    meta = read_meta(target)
    meta["timing"]["verdict"] = []
    write_meta(target, meta)
    write_meta(other, {k: v for k, v in read_meta(other).items() if k != "tool_gaps"})
    run_flow.rebuild_manifest(target.parent)

    result = run_cli(sandbox)

    assert result.returncode == 1, result.stderr
    assert result.stderr == "", result.stderr
    assert "FAIL -- " in result.stdout, result.stdout
    verdict = (
        f"{target.name}: timing.verdict [] is not one of "
        f"{sorted(check_records.VALID_TIMING_VERDICTS)}"
    )
    assert "[timing-gate" in result.stdout and verdict in result.stdout, result.stdout
    assert f"[required-field]  {other.name}: missing required field `tool_gaps`" in result.stdout


@pytest.mark.parametrize(
    "value", [[], {}, True, 1.0, 2], ids=["array", "object", "boolean", "float", "multiple-islands"]
)
def test_supply_island_count_finding_names_the_net(analog_sandbox: Path, value):
    path = newest_analog_record(analog_sandbox)
    meta = read_meta(path)
    islands = meta["stages"]["erc"]["supply_islands"]
    net = min(islands)
    islands[net] = value
    write_meta(path, meta)
    run_flow.rebuild_manifest(path.parent)

    result = run_cli(analog_sandbox)

    assert result.returncode == 1, result.stderr
    assert result.stderr == "", result.stderr
    assert "FAIL -- " in result.stdout, result.stdout
    expected = f"{path.name}: stages.erc.supply_islands.{net} must be the integer 1, got {value!r}"
    assert expected in result.stdout, result.stdout


def test_clock_port_finding_uses_original_index(phys_sandbox: Path):
    path = layout_of_record_physical_record(phys_sandbox)
    meta = read_meta(path)
    clocks = meta["timing"]["coverage"]["clocks_applied"]
    clocks.insert(0, None)
    clocks[1]["port"] = []
    write_meta(path, meta)
    run_flow.rebuild_manifest(path.parent)

    result = run_cli(phys_sandbox)

    assert result.returncode == 1, result.stderr
    assert result.stderr == "", result.stderr
    assert "FAIL -- " in result.stdout, result.stdout
    field = f"{path.name}: timing.coverage.clocks_applied"
    assert f"{field}[1].port must be a string, got []" in result.stdout, result.stdout
    assert f"{field}[0].port" not in result.stdout, result.stdout


def test_cited_physical_record_with_a_wrong_typed_artifact_path_fails_its_citations_quietly(
    postlayout_sandbox: Path,
):
    """`check_postlayout` keys the cited record's artifacts by `path` too. The
    cited record's own finding names the entry; each citing record gets its
    failed-citation finding, and nothing raises."""
    records = postlayout_sandbox / "utmi-top" / "records"
    physical_id, affected = newest_cited_physical_record(records)
    cited = records / f"{physical_id}.md"
    meta = read_meta(cited)
    gds_entry = check_records.artifact_entry(meta, "usb_utmi_top.gds")
    index = meta["provenance"]["artifacts"].index(gds_entry)
    gds_entry["path"] = []
    write_meta(cited, meta)
    run_flow.rebuild_manifest(records)

    code, findings = run_lint(postlayout_sandbox, "--experiment", "utmi-top")

    assert code == 1
    assert ("provenance", f"{cited.name}: provenance.artifacts[{index}].path must be a string, got []") in findings.items, findings.items
    for name in affected:
        assert any(
            check == "postlayout"
            and message.startswith(
                f"{name}: layout/usb_utmi_top.gds hashes to "
                f"{read_meta(records / name)['design']['layout']['gds']['sha256']} "
                f"but physical record {physical_id} wrote None"
            )
            for check, message in findings.items
        ), (name, findings.items)


def test_pass_problem_refuses_a_wrong_typed_slack_instead_of_raising():
    """The rule is total: every caller gets the answer, not a traceback."""
    assert check_records.pass_problem([], 0) == "WNS and TNS must both be numbers"
    assert check_records.pass_problem(0.1, None) == "WNS and TNS must both be numbers"
    assert check_records.pass_problem(0, 0) is None
    no_clocks = {"timing": {"verdict": "pass", "worst_slack_ns": [], "total_negative_slack_ns": 0}}
    assert check_records.physical_eligibility_problem(
        no_clocks, sorted(check_records.PHYSICAL_CLOCK_DOMAINS)
    ) == "the setup verdict is not a constrained pass"


def test_eligibility_problem_keeps_its_order_and_quotes_the_audited_clock_list():
    """The clock audit's missing-domain list is the helper's only clock input,
    and it is reported after setup, hold and timing status, as before (issue #818)."""
    def timing(**broken) -> dict:
        fields = {
            "verdict": "pass", "worst_slack_ns": 4.0, "total_negative_slack_ns": 0,
            "hold_verdict": "pass", "worst_hold_slack_ns": 0.02, "total_negative_hold_slack_ns": 0,
            "coverage": {
                "timing_status": "constrained",
                "constraint_completeness": {
                    "status": "complete", "unconstrained_endpoints": 0, "unclocked_registers": 0},
            },
        }
        return {"timing": {**fields, **broken}}

    problem = check_records.physical_eligibility_problem
    meta = timing(verdict="fail", hold_verdict="fail")
    meta["timing"]["coverage"]["timing_status"] = "unconstrained"
    assert problem(meta, ["clk_utmi"]) == "the setup verdict is not a constrained pass"
    meta["timing"]["verdict"] = "pass"
    assert problem(meta, ["clk_utmi"]) == "the hold verdict is not a non-negative measurement"
    meta["timing"]["hold_verdict"] = "pass"
    assert problem(meta, ["clk_utmi"]) == "timing_status is 'unconstrained', not 'constrained'"
    meta["timing"]["coverage"]["timing_status"] = "constrained"
    assert problem(meta, ["clk_utmi"]) == "STA did not constrain clock domain(s) ['clk_utmi']"
    assert problem(meta, ["clk_144", "clk_utmi"]) == "STA did not constrain clock domain(s) ['clk_144', 'clk_utmi']"
    assert problem(meta, []) is None
    meta["timing"]["coverage"]["clocks_applied"] = [{"port": "clk_144"}, {"port": "clk_utmi"}]
    assert problem(meta, ["clk_utmi"]) == "STA did not constrain clock domain(s) ['clk_utmi']"


def test_hashes_by_path_leaves_out_every_path_that_is_not_a_string():
    entries = [
        {"path": "a", "content_hash": "sha256:1"},
        {"path": [], "content_hash": "sha256:2"},
        {"path": None},
        {"content_hash": "sha256:3"},
        "junk",
    ]
    assert check_records.hashes_by_path(entries) == {"a": "sha256:1"}
    assert check_records.hashes_by_path(None) == {}


# --------------------------------------------------------------------------
# Post-layout citations of the physical record (issue #696)
#
# `check_postlayout` resolves `design.netlist.physical_record` from the
# records the scan parsed for the experiment being linted, keyed by filename.
# It opens no second copy of the cited file, so a lint of an alternate flow
# directory whose cited record is malformed fails every record that cites it
# even while the checkout's own copy stays valid.
# --------------------------------------------------------------------------
@pytest.fixture
def postlayout_sandbox(sandbox: Path) -> Path:
    """The `sandbox` plus the `utmi-top` requests and `current_records` of every kind.

    The post-layout records cite the physical records beside them and, like
    those, envelopes and `layout/` copies under the real repo root, which the
    lint reads from there; the sandbox carries the records and their manifest
    only.
    """
    return utmi_top_sandbox(sandbox, kinds={"synthesis-only", "physical", "postlayout-verification"})


def postlayout_citations(records: Path) -> dict[str, str]:
    """Each post-layout record in `records`, by filename, and the physical record it cites."""
    return {
        p.name: read_meta(p)["design"]["netlist"]["physical_record"]
        for p in sorted(records.glob("*.md"))
        if read_meta(p).get("record_kind") == "postlayout-verification"
    }


def newest_cited_physical_record(records: Path) -> tuple[str, list[str]]:
    """The newest physical record any post-layout record cites, and the records citing it."""
    citations = postlayout_citations(records)
    physical_id = max(citations.values())
    affected = [name for name, cited in citations.items() if cited == physical_id]
    assert affected, citations
    return physical_id, affected


def failed_citation(name: str, physical_id: str) -> str:
    return (
        f"{name}: design.netlist.physical_record {physical_id!r} is not a committed physical record -- "
        "the post-layout verification must name the run that produced the layout"
    )


def test_committed_postlayout_records_pass_the_lint(postlayout_sandbox: Path):
    code, findings = run_lint(postlayout_sandbox)
    assert code == 0, findings.items


@pytest.mark.parametrize(("content", "diagnostic"), [
    ("no record-meta block at all\n", "no `<!-- record-meta ... -->` block"),
    ("<!-- record-meta\n{\"record_kind\": \"physical\"}\n", "unterminated `<!-- record-meta` block"),
    ("<!-- record-meta\n{not json}\n-->\n", "record-meta is not valid JSON"),
    ("<!-- record-meta\n[]\n-->\n", "record-meta must be a JSON object, not list"),
], ids=["no-block", "unterminated", "invalid-json", "not-an-object"])
def test_a_cited_physical_record_the_scan_cannot_parse_fails_every_record_that_cites_it(
    postlayout_sandbox: Path, content: str, diagnostic: str
):
    """The citation is resolved from the records the scan linted, never from the checkout.

    The sandbox is an alternate `--flow-dir`; the checkout's copy of the cited
    record stays valid, which is what a read of that copy would have found. The scan
    reports the cited record's own format error and, on each post-layout record
    naming it, the failed citation.
    """
    records = postlayout_sandbox / "utmi-top" / "records"
    physical_id, affected = newest_cited_physical_record(records)
    cited = records / f"{physical_id}.md"
    cited.write_text(content, encoding="utf-8")
    assert read_meta(FLOW_DIR / "utmi-top" / "records" / cited.name)["record_kind"] == "physical"

    code, findings = run_lint(postlayout_sandbox, "--experiment", "utmi-top")
    assert code == 1
    assert any(
        tag == "record-meta" and msg.startswith(f"{cited.name}: {diagnostic}")
        for tag, msg in findings.items
    ), findings.items
    assert sorted(findings_msg(findings, "postlayout")) == sorted(
        failed_citation(name, physical_id) for name in affected
    ), findings.items


def test_a_cited_physical_record_absent_from_the_linted_directory_fails_its_citations(
    postlayout_sandbox: Path,
):
    """A cited record missing from the linted directory is a failed citation, not a reason to look elsewhere."""
    records = postlayout_sandbox / "utmi-top" / "records"
    physical_id, affected = newest_cited_physical_record(records)
    (records / f"{physical_id}.md").unlink()

    code, findings = run_lint(postlayout_sandbox, "--experiment", "utmi-top")
    assert code == 1
    assert any(
        tag == "append-only" and msg.startswith(f"{physical_id}.md is listed in MANIFEST.sha256 but is not on disk")
        for tag, msg in findings.items
    ), findings.items
    assert sorted(findings_msg(findings, "postlayout")) == sorted(
        failed_citation(name, physical_id) for name in affected
    ), findings.items


def test_a_cited_physical_record_that_wrote_another_layout_fails_its_citations(
    postlayout_sandbox: Path,
):
    """The artifact-hash comparison reads the cited record the scan linted, not the checkout's copy."""
    records = postlayout_sandbox / "utmi-top" / "records"
    physical_id, affected = newest_cited_physical_record(records)
    recorded = {name: read_meta(records / name)["design"]["layout"]["gds"]["sha256"] for name in affected}
    bogus = "sha256:" + "0" * 64
    cited = records / f"{physical_id}.md"
    meta = read_meta(cited)
    check_records.artifact_entry(meta, "usb_utmi_top.gds")["content_hash"] = bogus
    write_meta(cited, meta)
    run_flow.rebuild_manifest(records)
    checkout_copy = read_meta(FLOW_DIR / "utmi-top" / "records" / cited.name)
    assert check_records.artifact_entry(checkout_copy, "usb_utmi_top.gds")["content_hash"] in recorded.values()

    code, findings = run_lint(postlayout_sandbox, "--experiment", "utmi-top")
    assert code == 1
    assert sorted(findings_msg(findings, "postlayout")) == sorted(
        f"{name}: layout/usb_utmi_top.gds hashes to {recorded[name]} but physical record {physical_id} "
        f"wrote {bogus} -- this run verified a layout that record did not produce"
        for name in affected
    ), findings.items


@pytest.mark.parametrize("pick", [
    lambda records: next(
        p.stem for p in sorted(records.glob("*.md")) if read_meta(p).get("record_kind") == "synthesis-only"
    ),
    lambda records: "20990101-000000-deadbee-tt_025C_1v80",
], ids=["synthesis-only-record", "no-such-record"])
def test_a_postlayout_record_citing_anything_but_a_physical_record_fails(
    postlayout_sandbox: Path, pick
):
    """The lookup keeps the physical-kind check: a committed record of another kind is no citation."""
    records = postlayout_sandbox / "utmi-top" / "records"
    path = records / max(postlayout_citations(records))
    meta = read_meta(path)
    cited = pick(records)
    meta["design"]["netlist"]["physical_record"] = cited

    code, findings = edit_and_lint(postlayout_sandbox, path, meta)
    assert code == 1
    assert findings_msg(findings, "postlayout") == [failed_citation(path.name, cited)]


def test_a_postlayout_record_misquoting_the_dropped_counts_fails(postlayout_sandbox: Path):
    records = postlayout_sandbox / "utmi-top" / "records"
    path = records / max(postlayout_citations(records))
    meta = read_meta(path)
    dropped = meta["stages"]["functional_verification"]["sdf"]["dropped"]
    dropped[min(dropped)] += 1

    code, findings = edit_and_lint(postlayout_sandbox, path, meta)
    assert code == 1
    assert findings_msg(findings, "postlayout") == [
        f"{path.name}: stages.functional_verification.sdf.dropped does not quote "
        "the envelope's dropped classes and counts"
    ]


# --------------------------------------------------------------------------
# Issue #693: a nested record-meta block of the wrong shape
#
# The decode site guards the block's root (issue #692); the blocks inside it
# reach the record checks unguarded, so a `provenance` of `[]` killed the
# lint with a traceback before the report printed. One shape pass over the
# decoded metadata now reports every such block by its dotted path and hands
# the checks an absent one instead: exit 1, the whole report, no traceback.
# --------------------------------------------------------------------------
SYNTH = check_records.RECORD_KIND_SYNTH_ONLY
ANALOG = check_records.RECORD_KIND_ANALOG_LAYOUT
PHYSICAL = check_records.RECORD_KIND_PHYSICAL
POSTLAYOUT = check_records.RECORD_KIND_POSTLAYOUT


def newest_record(flow_dir: Path, kind: str | None) -> Path:
    """The newest committed record of `kind` under a flow dir (`None`: a full-flow record)."""
    records = sorted(
        p for p in flow_dir.glob("*/records/*.md") if read_meta(p).get("record_kind") == kind
    )
    assert records, f"no {kind or 'full-flow'} record under {flow_dir}"
    return records[-1]


def block_at(container, parts: list[str], label: str) -> tuple[dict, str | int, str]:
    """`(holder, key, label)`: the first place a table path lands in `container`.

    The tests' own reading of the path grammar -- `name` for a key of an
    object, `name[]` for the object elements of an array, `name{}` for the
    values of an object -- written out separately so a test does not lean on
    the lint's walker to find what that walker might have missed.
    """
    first, *rest = parts
    name = first.rstrip("[]{}")
    step = first[len(name):]
    if step == "[]":
        index = next(i for i, e in enumerate(container[name]) if isinstance(e, dict))
        if not rest:
            return container[name], index, f"{label}{name}[{index}]"
        return block_at(container[name][index], rest, f"{label}{name}[{index}].")
    if step == "{}":
        key = next(iter(container[name]))
        if not rest:
            return container[name], key, f"{label}{name}.{key}"
        return block_at(container[name][key], rest, f"{label}{name}.{key}.")
    if not rest:
        return container, name, f"{label}{name}"
    return block_at(container[name], rest, f"{label}{name}.")


@pytest.fixture(scope="session")
def current_utmi_top(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A flow directory holding only the `utmi-top` `current_records` of every kind.

    One copy serves the whole session, so a test must not write to it.
    """
    flow_dir = tmp_path_factory.mktemp("current-utmi-top")
    copy_current_records(flow_dir, "utmi-top", kinds={SYNTH, PHYSICAL, POSTLAYOUT})
    return flow_dir


def lint_with_record(
    monkeypatch, current_utmi_top: Path, record: Path, meta: dict
) -> check_records.Findings:
    """Lint `record`'s experiment through `lint_experiment` with `meta` in place of its block.

    The other records are the committed ones, intact: `utmi-top`'s come from
    the `current_utmi_top` copy, any other experiment's from the repo. Only
    this record's text is swapped, in memory, so nothing is written and the
    append-only layer (which sees the edited bytes) is not what is under test.
    """
    experiment = record.parent.parent.name
    flow_dir = current_utmi_top if experiment == "utmi-top" else FLOW_DIR
    linted = flow_dir / experiment / "records" / record.name
    serve_file(monkeypatch, linted, record_text(record, meta).encode("utf-8"))
    reads = check_records.FileReads()
    committed = reads.json(FLOW_DIR / "corners.json").get("committed", [])
    coverage = reads.json(FLOW_DIR / "drc-deck-coverage.json")
    findings = check_records.Findings()
    check_records.lint_experiment(
        flow_dir, experiment, committed, coverage, findings, reads=reads
    )
    return findings


def shape_findings(findings: check_records.Findings, record: Path) -> list[str]:
    """The `record-shape` messages a lint produced for `record`."""
    return [
        message
        for tag, message in findings.items
        if tag == "record-shape" and message.startswith(f"{record.name}: ")
    ]


def json_name(value) -> str:
    """The JSON name of a wrong shape, as the finding spells it."""
    names = {type(None): "null", bool: "a boolean", int: "a number", str: "a string", dict: "an object"}
    return names.get(type(value), "an array")


def shape_message(record: str, label: str, expected: str, value) -> str:
    """The one finding a wrong-shaped block produces, spelled as the lint spells it."""
    if expected == check_records.STRING_ARRAY and isinstance(value, list):
        bad = [f"{label}[{i}]" for i, item in enumerate(value) if not isinstance(item, str)]
        return f"{record}: {label} must be {expected}, but element(s) at {', '.join(bad)} are not strings"
    return f"{record}: {label} must be {expected}, not {json_name(value)}"


# --------------------------------------------------------------------------
# The acceptance shape: exit 1, a finding naming the file and the dotted
# path, the rest of the report, never a traceback.
# --------------------------------------------------------------------------
NON_OBJECT_PROVENANCE = [
    ([], "an array"),
    ("x", "a string"),
    (1, "a number"),
    (True, "a boolean"),
    (None, "null"),
]
NON_OBJECT_IDS = ["array", "string", "number", "boolean", "null"]


@pytest.mark.parametrize(("provenance", "actual"), NON_OBJECT_PROVENANCE, ids=NON_OBJECT_IDS)
def test_wrong_shaped_nested_block_is_a_finding_naming_the_path(sandbox: Path, provenance, actual: str):
    """The issue's reproduction: `provenance` wrong-shaped on a standing record."""
    target = standing_record(sandbox)
    meta = read_meta(target)
    meta["provenance"] = provenance

    code, findings = edit_and_lint(sandbox, target, meta)

    assert code == 1
    expected = f"{target.name}: provenance must be an object, not {actual}"
    assert ("record-shape", expected) in findings.items
    assert not any(check == "record-meta" for check, _ in findings.items), findings.items


def test_wrong_shaped_nested_block_exits_1_with_the_report_and_no_traceback(sandbox: Path):
    """The CLI: exit 1 for the finding, the report on stdout, nothing on stderr."""
    target = standing_record(sandbox)
    meta = read_meta(target)
    meta["provenance"] = []
    edit_and_lint(sandbox, target, meta)

    result = subprocess.run(
        [
            sys.executable,
            str(FLOW_DIR / "check_records.py"),
            "--flow-dir",
            str(sandbox),
            "--no-git",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1, result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    assert "FAIL --" in result.stdout, result.stdout
    finding = f"{target.name}: provenance must be an object, not an array"
    assert "[record-shape" in result.stdout and finding in result.stdout
    # The rest of the report still prints: every other record was linted too.
    assert "append-only  : smoke-utmi_stub:" in result.stdout, result.stdout


def site(kind: str | None, dotted: str, value, expected: str, check: str) -> pytest.ParameterSet:
    """One measured crash site; the id names the check that raised on it."""
    tail = dotted.rsplit(".", 1)[-1]
    who = f"{check}[{kind or 'full-flow'}]"
    return pytest.param(kind, dotted, value, expected, check, id=f"{who}.{tail}={json_name(value)}")


# One (record kind, dotted path, wrong shape, expected shape) per crash site
# the issue measured, tagged with the check that raised on it. A synthesis
# record's blocks are read by the physical records citing it, so those cases
# lint `utmi-top` with every kind present.
FV = "stages.functional_verification"
MEASURED_SITES = [
    site(None, "provenance", [], "an object", "check_freshness"),
    site(SYNTH, "provenance", "x", "an object", "check_synthesis_only"),
    site(ANALOG, "provenance", 1, "an object", "check_analog_layout"),
    site(PHYSICAL, "provenance", True, "an object", "check_physical"),
    site(POSTLAYOUT, "provenance", None, "an object", "check_postlayout"),
    site(
        POSTLAYOUT, f"{FV}.clock_domain_coverage.clock_domains.clk_144", [], "an object", "check_postlayout"
    ),
    site(SYNTH, "stages", True, "an object", "check_physical_synthesis_tie"),
    site(SYNTH, "stages.synthesize", 1, "an object", "check_physical_synthesis_tie"),
    site(SYNTH, "stages.synthesize.netlist", "x", "an object", "check_physical_synthesis_tie"),
    site(PHYSICAL, "design", "x", "an object", "check_physical_synthesis_tie"),
    site(PHYSICAL, "design.netlist", 1, "an object", "check_physical_synthesis_tie"),
    site(PHYSICAL, "design.sources", 1, "an array of strings", "check_physical"),
    site(PHYSICAL, "provenance.artifacts", 1, "an array", "artifact_entry"),
    site(PHYSICAL, "timing", "x", "an object", "check_physical_item5"),
    site(PHYSICAL, "timing.coverage", 1, "an object", "check_physical_item5"),
    site(PHYSICAL, "timing.coverage.clocks_applied", 1, "an array", "check_physical"),
    site(PHYSICAL, "timing.coverage.constraint_completeness", "x", "an object", "check_physical"),
    site(PHYSICAL, "stages.place_and_route.power", "x", "an object", "check_physical"),
    site(PHYSICAL, "stages.lvs.warnings_only_mismatches", 1, "an array", "check_physical"),
    site(PHYSICAL, "stages.drc.deck", "x", "an object", "check_physical"),
    site(ANALOG, "stages.erc.supply_islands", "x", "an object", "_check_analog_curated_lvs_supply"),
    site(POSTLAYOUT, "design.layout.gds", 1, "an object", "check_postlayout"),
    site(POSTLAYOUT, "stages.parasitics_extract", True, "an object", "check_postlayout"),
    site(POSTLAYOUT, "stages.parasitics_extract.deck", "x", "an object", "check_postlayout"),
    site(POSTLAYOUT, "stages.sta_sdf", "x", "an object", "check_postlayout"),
    site(POSTLAYOUT, "stages.sta_sdf.spef", 1, "an object", "check_postlayout"),
    site(POSTLAYOUT, "stages.sta_sdf.sdf", True, "an object", "check_postlayout"),
    site(POSTLAYOUT, "stages.sta_sdf.spef_annotation", "x", "an object", "check_postlayout"),
    site(POSTLAYOUT, "stages.sta_sdf.constraint_completeness", 1, "an object", "check_postlayout"),
    site(POSTLAYOUT, FV, "x", "an object", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}.sdf", 1, "an object", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}.sdf.file", True, "an object", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}.design_under_test", "x", "an object", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}.testcase_selection", 1, "an object", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}.testcase_selection.excluded", 1, "an array", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}.testcase_selection.excluded[].reads", 1, "an array", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}_full_suite", 1, "an object", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}_full_suite.sdf.file", "x", "an object", "check_postlayout"),
    site(POSTLAYOUT, "claims", "x", "an object", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}.clock_domain_coverage", "x", "an object", "check_postlayout"),
    site(POSTLAYOUT, f"{FV}.clock_domain_coverage.clock_domains", 1, "an object", "check_postlayout"),
]


@pytest.mark.parametrize(("kind", "dotted", "value", "expected", "check"), MEASURED_SITES)
def test_every_measured_site_is_a_finding_not_a_crash(
    monkeypatch, current_utmi_top: Path, kind, dotted: str, value, expected: str, check: str
):
    """Each crash site the issue measured, through the lint with the other records intact.

    `lint_experiment` is the real sequence, so the cross-record checks that
    read a sibling's blocks (the physical/synthesis tie, the item-5 run rule)
    see the mutation too. Before the fix every one of these raised.
    """
    record = newest_record(FLOW_DIR, kind)
    meta = read_meta(record)
    holder, key, label = block_at(meta, dotted.split("."), "")
    assert isinstance(holder[key], (dict, list)), (dotted, holder[key])  # a block, to wrong-shape
    holder[key] = value

    findings = lint_with_record(monkeypatch, current_utmi_top, record, meta)

    expected_message = shape_message(record.name, label, expected, value)
    assert shape_findings(findings, record) == [expected_message], (check, dotted, findings.items)


def test_a_cited_record_with_a_wrong_shaped_block_is_read_as_absent_not_a_crash(
    monkeypatch, current_utmi_top: Path
):
    """A citation resolves the cited record from the scan's parsed metadata.

    `by_filename` is built after the shape pass, so a post-layout record
    citing a physical record whose `provenance.artifacts` is wrong-shaped
    reads the same absent block the physical record's own checks do, and the
    wrong shape is reported once, on the cited record.
    """
    citing = newest_record(FLOW_DIR, POSTLAYOUT)
    physical_id = read_meta(citing)["design"]["netlist"]["physical_record"]
    cited = FLOW_DIR / "utmi-top" / "records" / f"{physical_id}.md"
    meta = read_meta(cited)
    meta["provenance"]["artifacts"] = 1

    findings = lint_with_record(monkeypatch, current_utmi_top, cited, meta)

    assert shape_findings(findings, cited) == [
        f"{cited.name}: provenance.artifacts must be an array, not a number"
    ]
    assert any(
        tag == "postlayout" and message.startswith(f"{citing.name}: ") and "wrote None" in message
        for tag, message in findings.items
    ), findings.items


# --------------------------------------------------------------------------
# The pass itself: every table path, every wrong shape
# --------------------------------------------------------------------------
WRONG_SHAPES = {
    check_records.OBJECT: [[], "x", 1, True, None],
    check_records.ARRAY: [{}, "x", 1, True, None],
    check_records.STRING_ARRAY: [{}, "x", 1, True, None, [1], [[]]],
}
RIGHT_SHAPE = {
    check_records.OBJECT: {},
    check_records.ARRAY: [],
    check_records.STRING_ARRAY: ["rtl/usb_utmi_top.v"],
}


def well_shaped(dotted: str, terminal):
    """A metadata tree with every segment of `dotted` well shaped, ending in `terminal`.

    Returns the tree, the container holding the terminal, its key or index,
    and the label the lint gives it. A `name[]` segment gets one object
    element and a `name{}` segment two values, of which `first` is the
    terminal, so a test can watch the sibling survive.
    """
    meta: dict = {}
    if dotted in check_records.META_SHAPE_ONLY_FOR:
        meta["record_kind"] = check_records.META_SHAPE_ONLY_FOR[dotted]
    node = meta
    label = ""
    parts = dotted.split(".")
    for i, part in enumerate(parts):
        name = part.rstrip("[]{}")
        step = part[len(name):]
        last = i == len(parts) - 1
        if step == "[]":
            node[name] = [terminal if last else {}]
            label, holder, key, node = f"{label}{name}[0]", node[name], 0, node[name][0]
        elif step == "{}":
            node[name] = {"first": terminal if last else {}}
            if last:
                node[name]["second"] = RIGHT_SHAPE[check_records.META_SHAPES[dotted]]
            label = f"{label}{name}.first"
            holder, key, node = node[name], "first", node[name]["first"]
        else:
            node[name] = terminal if last else {}
            label, holder, key, node = f"{label}{name}", node, name, node[name]
        if not last:
            label += "."
    return meta, holder, key, label


def short(dotted: str) -> str:
    return dotted.replace("stages.functional_verification", "fv")


@pytest.mark.parametrize("dotted", sorted(check_records.META_SHAPES), ids=short)
def test_every_wrong_shape_at_a_table_path_is_one_finding_and_dropped(dotted: str):
    """Table-driven over `META_SHAPES`, so a new entry is covered as it is added."""
    shape = check_records.META_SHAPES[dotted]
    for value in WRONG_SHAPES[shape]:
        meta, holder, key, label = well_shaped(dotted, value)
        findings = check_records.Findings()

        check_records.check_meta_shapes(meta, Path("r.md"), findings)

        expected = shape_message("r.md", label, shape, value)
        assert findings.items == [("record-shape", expected)], (dotted, value, findings.items)
        if isinstance(holder, dict) and "second" in holder:
            assert holder == {"second": RIGHT_SHAPE[shape]}, holder  # the sibling survives
        else:
            assert key not in holder, (dotted, holder)  # dropped: the checks see an absent block


@pytest.mark.parametrize("dotted", sorted(check_records.META_SHAPES), ids=short)
def test_a_well_shaped_table_path_is_left_alone(dotted: str):
    shape = check_records.META_SHAPES[dotted]
    meta, _, _, _ = well_shaped(dotted, RIGHT_SHAPE[shape])
    before = copy.deepcopy(meta)
    findings = check_records.Findings()

    check_records.check_meta_shapes(meta, Path("r.md"), findings)

    assert findings.items == [] and meta == before, dotted


def test_a_wrong_shaped_parent_is_reported_once_under_its_own_name():
    """Its children are not reported again: the walk ends at the dropped parent."""
    findings = check_records.Findings()
    meta = {"stages": "x", "timing": {"coverage": 1, "verdict": "pass"}}

    check_records.check_meta_shapes(meta, Path("r.md"), findings)

    assert findings.items == [
        ("record-shape", "r.md: stages must be an object, not a string"),
        ("record-shape", "r.md: timing.coverage must be an object, not a number"),
    ]
    assert meta == {"timing": {"verdict": "pass"}}  # `timing` itself is well shaped and stays


def test_the_pass_leaves_the_committed_evidence_untouched():
    """Valid records stay on their existing validation path: nothing reported, nothing dropped."""
    for experiment in sorted(p for p in FLOW_DIR.iterdir() if (p / "records").is_dir()):
        for path in sorted((experiment / "records").glob("*.md")):
            meta = read_meta(path)
            before = copy.deepcopy(meta)
            findings = check_records.Findings()

            check_records.check_meta_shapes(meta, path, findings)

            assert findings.items == [] and meta == before, path.name


def nested(dotted: str, value) -> dict:
    """`{"a": {"b": value}}` for a plain-segment path `"a.b"`."""
    meta: dict = {}
    node = meta
    *head, last = dotted.split(".")
    for part in head:
        node = node.setdefault(part, {})
    node[last] = value
    return meta


@pytest.mark.parametrize(("kind", "dotted", "value"), [
    (ANALOG, "design.netlist", "design/netlist/se_receiver_dp.spice"),
    (SYNTH, "timing", None),
], ids=["analog-netlist-is-a-path", "synthesis-timing-is-its-own-check"])
def test_a_kind_that_gives_a_table_path_another_meaning_is_not_reported(kind, dotted, value):
    """An analog-layout record names its netlist by path; a synthesis-only record's
    `timing` is `check_synthesis_only`'s to guard (absent, `null`, or an object)."""
    meta = {"record_kind": kind, **nested(dotted, value)}
    findings = check_records.Findings()

    check_records.check_meta_shapes(meta, Path("r.md"), findings)

    assert findings.items == []
    assert meta == {"record_kind": kind, **nested(dotted, value)}


@pytest.mark.parametrize(("kind", "dotted"), [
    (SYNTH, "design.netlist"),
    (PHYSICAL, "timing"),
    (ANALOG, "timing"),
], ids=["synthesis-netlist", "physical-timing", "analog-timing"])
def test_the_exemption_is_the_kind_s_not_the_path_s(kind, dotted):
    meta = {"record_kind": kind, **nested(dotted, None)}
    holder, key, _ = block_at(meta, dotted.split("."), "")
    findings = check_records.Findings()

    check_records.check_meta_shapes(meta, Path("r.md"), findings)

    assert findings.items == [("record-shape", f"r.md: {dotted} must be an object, not null")]
    assert key not in holder  # dropped like any other wrong-shaped block


# --------------------------------------------------------------------------
# One DEF, six verdicts (decision record 0017, issue #902)
# --------------------------------------------------------------------------
def standing_physical_records(phys_sandbox: Path) -> list[Path]:
    records = physical_records(phys_sandbox)
    superseded = check_records.superseded_record_ids([read_meta(p) for p in records])
    return [p for p in records if p.stem not in superseded]


def test_every_standing_physical_record_timed_the_committed_def(phys_sandbox: Path):
    """The six verdicts are about one layout: each standing record's gating STA
    envelope hashed layout/usb_utmi_top.def, and the record says so."""
    committed = check_records.sha256_file(check_records.REPO_ROOT / "layout" / "usb_utmi_top.def")
    standing = standing_physical_records(phys_sandbox)
    assert {read_meta(p)["corner"] for p in standing} == set(
        json.loads((FLOW_DIR / "corners.json").read_text())["committed"])
    for path in standing:
        meta = read_meta(path)
        sta = check_records.load_report(
            check_records.cited_report_paths(meta), "sta-report.json", check_records.FileReads()
        )
        assert (sta["provenance"]["input"]["content_hash"]) == committed, path.name
        assert meta["timing"]["timed_def"]["sha256"] == committed, path.name
        assert meta["timing"]["timed_def"]["path"] == check_records.PHYSICAL_DEF
        assert meta["stages"]["sta"]["input_content_hash"] == committed
        assert meta["design"]["layout_of_record"]["corner"] == check_records.LAYOUT_OF_RECORD_CORNER
    of_record = read_meta(layout_of_record_physical_record(phys_sandbox))
    assert of_record["corner"] == check_records.LAYOUT_OF_RECORD_CORNER
    assert of_record["stages"]["erc"]["ran"] is True
    assert of_record["timing"]["timed_def"]["layout_of_record"] is True


def test_a_standing_record_whose_gating_sta_read_another_def_fails(phys_sandbox: Path, monkeypatch):
    """Negative control: the envelope is what decides. A standing record whose
    sta-report.json hashed another DEF is a finding; a superseded record's is
    not -- it is never held to the committed DEF -- while one that names its
    timed DEF (decision record 0017) is held to its own envelope."""
    records = physical_records(phys_sandbox)
    superseded = check_records.superseded_record_ids([read_meta(p) for p in records])
    code, findings = run_lint(phys_sandbox)
    assert code == 0 and not findings_msg(findings, "physical")
    # Five superseded records timed other DEFs (each its own corner's rebuild):
    # none is held to the committed one.
    committed = check_records.sha256_file(check_records.REPO_ROOT / "layout" / "usb_utmi_top.def")
    frozen = [p for p in records if p.stem in superseded]
    timed_other = [
        p for p in frozen
        if check_records.load_report(
            check_records.cited_report_paths(read_meta(p)), "sta-report.json", check_records.FileReads()
        )["provenance"]["input"]["content_hash"] != committed
    ]
    assert len(timed_other) >= 5, [p.name for p in frozen]
    real = check_records.load_report
    other_def = "sha256:" + "0" * 64

    def read_another_def(cited, name, reads):
        report = real(cited, name, reads)
        if name == "sta-report.json" and report is not None:
            report = {**report, "provenance": {"input": {"content_hash": other_def}}}
        return report

    monkeypatch.setattr(check_records, "load_report", read_another_def)
    code, findings = run_lint(phys_sandbox)
    assert code == 1
    messages = findings_msg(findings, "physical")
    standing = [p for p in records if p.stem not in superseded]
    for path in standing:
        assert any(
            m.startswith(f"{path.name}: the gating STA read a DEF hashing '{other_def}', not the committed")
            for m in messages), path.name
        assert any(
            m.startswith(f"{path.name}: timing.timed_def.sha256 is") and other_def in m
            for m in messages), path.name
    # No superseded record is held to the committed DEF. Those that name a
    # timed DEF are held to their own envelope: once a decision-record-0017
    # run is itself superseded, they carry the block and read as forged here
    # alongside the standing ones (#1000).
    frozen_names = {p.name for p in frozen}
    assert not [
        m for m in messages
        if m.split(":")[0] in frozen_names and ", not the committed" in m
    ]
    frozen_naming_a_def = {
        p.name for p in frozen
        if isinstance((read_meta(p).get("timing") or {}).get("timed_def"), dict)
    }
    assert frozen_naming_a_def == {
        m.split(":")[0] for m in messages
        if m.split(":")[0] in frozen_names and "timing.timed_def.sha256 is" in m
    }


def test_a_record_naming_a_def_its_envelope_did_not_hash_fails(phys_sandbox: Path):
    def edited(meta: dict):
        meta["timing"]["timed_def"]["sha256"] = "sha256:" + "0" * 64
        meta["timing"]["timed_def"]["corner"] = "tt_025C_1v80"

    messages = findings_msg(mutate_phys(phys_sandbox, edited), "physical")
    assert any("timing.timed_def.sha256 is" in m and "the record must name the DEF its gating STA read" in m
               for m in messages), messages
    assert any("timing.timed_def must name layout/usb_utmi_top.def of the ss_n40C_1v60 build" in m
               for m in messages), messages


def test_postlayout_cited_suite_comparison_findings(postlayout_sandbox: Path, monkeypatch: pytest.MonkeyPatch):
    """An invalid exclusion, a failure left in the suite and a repeated cited test are each found."""
    records = postlayout_sandbox / "utmi-top" / "records"
    path = records / max(postlayout_citations(records))
    meta = read_meta(path)
    excluded = meta["stages"]["functional_verification"]["testcase_selection"]["excluded"]
    invalid, dropped = excluded[0], excluded.pop(1)
    invalid["reads"] = ["no_such_register_144"]
    load_report = check_records.load_report

    def with_a_repeated_cited_test(cited, name, reads):
        envelope = load_report(cited, name, reads)
        if name == check_records.POSTLAYOUT_ENVELOPES[3]:
            envelope = {**envelope, "tests": [*envelope["tests"], envelope["tests"][0]]}
        return envelope

    monkeypatch.setattr(check_records, "load_report", with_a_repeated_cited_test)
    code, findings = edit_and_lint(postlayout_sandbox, path, meta)
    assert code == 1
    messages = "\n".join(findings_msg(findings, "postlayout"))
    assert (
        f"excluded test {invalid['name']} did not fail on the full-suite run with "
        "AttributeError on one of ['no_such_register_144'] "
    ) in messages
    assert f"test(s) ['{dropped['name']}'] failed on the full-suite run but are not excluded" in messages
    assert "the cited run's tests are not exactly the full suite minus the excluded tests" in messages
