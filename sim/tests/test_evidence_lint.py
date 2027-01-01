"""Lint tests on scratch copies of committed evidence, in a temporary git repository only
where history is checked (no klt/PDK; nothing is submitted)."""

import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from conftest import copy_committed_record, reseal_committed_record, track_calls, track_opens
from harness import append_only as ao
from harness import evidence_lint as lint
from harness import evidence_store as es
from harness import matrix as mx
from harness import mismatch_lint
from harness.integrity import check_record_header, parse_fields, sha256_bytes, sha256_file

SIM = Path(__file__).resolve().parents[1]
EXP = SIM / "smoke-inverter"
EXP225 = SIM / "diff-receiver-sensitivity"  # committed PASS and FAIL records on the 225-point matrix
PASS_RID = next(
    p.stem for p in sorted((EXP / "records").glob("*.md")) if "- **Status**: PASS" in p.read_text()
)
DIGEST_FINDING = f"{PASS_RID}: evidence.json sha256 does not match the one cited in the record's Links"


def frozen_record(exp, status, matrix_id):
    """The id of the first committed `status` record of `exp` whose frozen matrix is `matrix_id`."""
    for cj in sorted((exp / "corners").glob("*/corners.json")):
        rec = exp / "records" / f"{cj.parent.name}.md"
        if f"- **Status**: {status}" in rec.read_text() and \
                (json.loads(cj.read_text()).get("matrix_id") or mx.LEGACY_ID) == matrix_id:
            return cj.parent.name


FAIL_RID = frozen_record(EXP, "FAIL", mx.LEGACY_ID)
PASS225_RID = frozen_record(EXP225, "PASS", mx.RESISTOR_SETS_ID)
FAIL225_RID = frozen_record(EXP225, "FAIL", mx.RESISTOR_SETS_ID)

#: A committed PASS and a FAIL record on each approved matrix.
RECORDS = [(EXP, PASS_RID, "PASS"), (EXP, FAIL_RID, "FAIL"),
           (EXP225, PASS225_RID, "PASS"), (EXP225, FAIL225_RID, "FAIL")]
RECORD_IDS = ["pass45", "fail45", "pass225", "fail225"]


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    """A scratch tree holding the committed smoke experiment: files only, not a git repo."""
    r = tmp_path / "repo"
    (r / "sim").mkdir(parents=True)
    shutil.copy(SIM / "corners.json", r / "sim/corners.json")
    shutil.copytree(EXP, r / "sim/smoke-inverter", ignore=shutil.ignore_patterns("__pycache__"))
    return r


@pytest.fixture
def git_repo(repo):
    """`repo` as a git repo whose base commit (branch `base`) holds the committed smoke
    experiment, for the tests that check history."""
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    git(repo, "branch", "base")
    return repo


def problems(git_repo):
    """The content lint and the append-only check against `base`, combined."""
    return lint.lint_all(git_repo / "sim") + lint.check_append_only(git_repo, "base")


def test_clean_tree_and_new_record_are_accepted(git_repo):
    assert problems(git_repo) == []
    # Appending a rerun: a new record id; prior evidence stays byte-identical.
    new = "20261010-000000-abcdef0"
    e = git_repo / "sim/smoke-inverter"
    shutil.copy(e / f"netlist-snapshots/{PASS_RID}.spice", e / f"netlist-snapshots/{new}.spice")
    shutil.copytree(e / f"corners/{PASS_RID}", e / f"corners/{new}")
    rec = (e / f"records/{PASS_RID}.md").read_text().replace(PASS_RID, new)
    m = json.loads((e / f"corners/{new}/evidence.json").read_text())
    m["record_id"] = new
    mp = e / f"corners/{new}/evidence.json"
    mp.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    rec = re.sub(r"evidence\.json sha256 `[0-9a-f]{64}`", f"evidence.json sha256 `{sha256_file(mp)}`", rec)
    (e / f"records/{new}.md").write_text(rec)
    assert problems(git_repo) == []


def test_edited_record_fails_append_only(git_repo):
    p = git_repo / f"sim/smoke-inverter/records/{PASS_RID}.md"
    p.write_text(p.read_text() + "\nedited\n")
    assert any("append-only" in x and "modified" in x for x in problems(git_repo))


@pytest.mark.parametrize("rel", [
    f"netlist-snapshots/{PASS_RID}.spice",
    f"corners/{PASS_RID}/ss_-40c_3.60v.log",
    f"corners/{PASS_RID}/report.json",
])
def test_edited_or_deleted_evidence_fails(git_repo, rel):
    p = git_repo / "sim/smoke-inverter" / rel
    p.write_bytes(p.read_bytes() + b"x")
    assert any("append-only" in x for x in problems(git_repo))
    git(git_repo, "checkout", "--", str(p))
    p.unlink()
    assert any("append-only" in x and "deleted" in x for x in problems(git_repo))


def test_rename_fails(git_repo):
    e = git_repo / "sim/smoke-inverter"
    (e / f"corners/{PASS_RID}/ss_-40c_3.60v.log").rename(e / f"corners/{PASS_RID}/renamed.log")
    git(git_repo, "add", "-A")
    assert any("append-only" in x for x in problems(git_repo))


def test_unavailable_base_history_fails(git_repo):
    assert any("not available" in x for x in lint.check_append_only(git_repo, "origin/nope"))
    assert any("no base ref" in x for x in lint.check_append_only(git_repo, ""))


# ---- one MANIFEST.sha256 grammar for both evidence lints (#689) ---------------------------------

#: Comments, blank and whitespace-only lines, padded and tab-separated entries, a
#: malformed row (a bare digest), a padded malformed row (three fields) and a
#: repeated filename.
MANIFEST_TEXT = (
    "# Append-only record manifest. One line per record: <sha256>  <filename>.\n"
    "\n"
    "  sha256:aaa   first.md  \n"
    "sha256:bbb\tsecond.md\n"
    "sha256:ccc\n"
    "   \n"
    "  # an indented comment\n"
    "  sha256:ddd third.md trailing-field\n"
    "sha256:eee first.md\n"
)


def test_the_shared_manifest_parser_keeps_the_entries_and_locates_the_malformed_rows():
    """The one grammar both lints read a flow `MANIFEST.sha256` with (issue #689): two
    whitespace-separated fields are an entry and the last one for a name wins; every other
    non-comment line is malformed, reported at its 1-based line number and verbatim."""
    parsed = ao.parse_manifest_text(MANIFEST_TEXT)
    assert parsed.entries == {"first.md": "sha256:eee", "second.md": "sha256:bbb"}
    assert parsed.malformed == (
        (5, "sha256:ccc"),
        (8, "  sha256:ddd third.md trailing-field"),
    )


def test_missing_referenced_evidence_fails(repo):
    (repo / f"sim/smoke-inverter/corners/{PASS_RID}/tt_27c_3.30v.log").unlink()
    assert any("missing" in x for x in lint.lint_all(repo / "sim"))


def test_hash_mismatch_fails(repo):
    p = repo / f"sim/smoke-inverter/corners/{PASS_RID}/tt_27c_3.30v.log"
    p.write_text("tampered\n")
    assert any("sha256 mismatch" in x for x in lint.lint_all(repo / "sim"))


def test_pass_record_with_dropped_corner_fails(repo):
    """Even a self-consistent rewrite (hashes fixed up) cannot claim 45 with 44."""
    exp = repo / "sim" / EXP.name
    cdir = exp / "corners" / PASS_RID
    rep = json.loads((cdir / "report.json").read_text())
    rep["corners"].pop()
    (cdir / "report.json").write_text(json.dumps(rep, indent=2) + "\n")
    m = json.loads((cdir / "evidence.json").read_text())
    reseal_committed_record(exp, PASS_RID, m, ("report.json",))
    assert any("missing from report" in x for x in lint.lint_all(repo / "sim"))


# ---- one read per committed manifest (#641) -----------------------------------------------------

def manifests():
    """Every committed `corners/` and `campaigns/` evidence manifest the analog lint opens."""
    return set(SIM.glob("*/corners/*/evidence.json")) | set(SIM.glob("*/campaigns/*/evidence.json"))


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
    return cdir, mp, sha256_file(mp)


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
    assert lint.check_evidence_dir(cdir, PASS_RID, cited) == (findings, want, {})
    assert opened == [mp]


def test_a_manifest_replaced_after_the_first_read_cannot_supply_the_manifest(committed, monkeypatch):
    """The digest and the parsed manifest come from the same read. Hashed from one read and parsed
    from another, a manifest replaced in between was accepted under the cited digest and its
    record checked against the replacement's file map."""
    cdir, mp, cited = committed
    want = json.loads(mp.read_text())
    replaced = json.dumps({**want, "files": {}}).encode()
    opened = track_opens(monkeypatch, {mp}, replaced)
    assert lint.check_evidence_dir(cdir, PASS_RID, cited) == ([], want, {})
    assert opened == [mp]


def test_a_wrong_citation_still_checks_the_members_against_the_usable_manifest(committed, monkeypatch):
    cdir, mp, cited = committed
    want = json.loads(mp.read_text())
    (cdir / "tt_27c_3.30v.log").unlink()
    opened = track_opens(monkeypatch, {mp})
    assert lint.check_evidence_dir(cdir, PASS_RID, not_sha(cited)) == (
        [DIGEST_FINDING, f"{PASS_RID}: referenced evidence tt_27c_3.30v.log is missing"], want, {})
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
    assert lint.check_evidence_dir(cdir, PASS_RID, sha256_bytes(crlf)) == ([], want, {})
    assert lint.check_evidence_dir(cdir, PASS_RID, sha256_bytes(lf)) == ([DIGEST_FINDING], want, {})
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
    want = ([], want, {}) if isinstance(want, dict) else ([want], None, {})
    assert lint.check_evidence_dir(cdir, PASS_RID, sha256_bytes(raw)) == want


def test_a_caller_naming_members_gets_back_the_bytes_they_were_hashed_from(committed, monkeypatch):
    """`keep` names the members a caller wants the bytes of: each is read once, its digest taken
    over the bytes handed back, so a caller's own check of that file judges the bytes the file map
    verified -- not a file replaced since, which a second read would hand it. Members `keep` does
    not name are hashed and dropped; without `keep` nothing is handed back."""
    cdir, mp, _ = committed
    report = cdir / "report.json"
    raw = report.read_bytes()
    want = json.loads(mp.read_text())
    opened = track_opens(monkeypatch, {mp, report})
    assert lint.check_evidence_dir(cdir, PASS_RID, None, keep=lambda name: name == report.name) == (
        [], want, {report.name: raw})
    assert lint.check_evidence_dir(cdir, PASS_RID, None) == ([], want, {})
    assert opened == [mp, report, mp, report]


def test_a_missing_manifest_still_fails(committed, monkeypatch):
    cdir, mp, _ = committed
    mp.unlink()
    opened = track_opens(monkeypatch, {mp})
    assert lint.check_evidence_dir(cdir, PASS_RID, "0" * 64) == (
        [f"{PASS_RID}: {cdir.name}/evidence.json missing"], None, {})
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
    found, m, _ = lint.check_evidence_dir(cdir, PASS_RID, cited if cite == "cited" else None)
    assert m is None and len(found) == 1 and found[0].startswith(unreadable)
    assert any(p.startswith(f"{EXP.name}: {unreadable}") for p in lint.lint_all(repo / "sim"))


def test_a_wrong_citation_fails_the_record_lint_reading_the_manifest_once(committed, repo, monkeypatch):
    """Corner caller: the digest finding is the record's only problem -- the manifest is still
    parsed, so its status and frozen matrix are checked -- and the PASS verdict is not re-derived."""
    _, mp, cited = committed
    recite(repo, not_sha(cited))
    opened = track_opens(monkeypatch, {mp})
    assert lint.lint_all(repo / "sim") == [f"{EXP.name}: {DIGEST_FINDING}"]
    assert opened == [mp]


def test_missing_citation_precedes_directory_findings(committed, repo):
    _, mp, _ = committed
    recite(repo, "")
    mp.unlink()
    assert lint.lint_all(repo / "sim") == [
        f"{EXP.name}: {PASS_RID}: Links must cite the evidence.json sha256",
        f"{EXP.name}: {PASS_RID}: {PASS_RID}/evidence.json missing",
    ]


def test_the_corner_caller_checks_on_past_a_digest_finding(committed, repo):
    """A digest finding does not stop the corner caller's status check."""
    _, mp, _ = committed
    m = json.loads(mp.read_text())
    m["status"] = "FAIL"
    mp.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    assert lint.lint_all(repo / "sim") == [
        f"{EXP.name}: {DIGEST_FINDING}", f"{EXP.name}: {PASS_RID}: record Status PASS != evidence.json status FAIL"]


# ---- one read per record (#723) -------------------------------------------------------------------

RECORD_TEXT = ("# x -- 20261114-130000-abc1234\n\n- **Record ID**: 20261114-130000-abc1234\n- **Status**: PASS\n\n"
               "| name | size | sha256 |\n|---|---|---|\n")


def test_the_header_check_hands_back_the_text_it_parsed(tmp_path, monkeypatch):
    """`check_record_header` returns the Markdown it parsed the fields from, read once, and a file
    whose name is not a record id is reported without being read."""
    records = tmp_path / "records"
    records.mkdir()
    rec = records / "20261114-130000-abc1234.md"
    rec.write_text(RECORD_TEXT)
    readme = records / "README.md"
    readme.write_text("not a record\n")
    opened = track_opens(monkeypatch, {rec, readme})
    fields = {"Record ID": "20261114-130000-abc1234", "Status": "PASS"}
    assert check_record_header(rec, records, ("Record ID",)) == (fields, RECORD_TEXT, [])
    assert check_record_header(readme, records, ("Record ID",)) == (
        None, None, ["README.md: not a <YYYYMMDD>-<HHMMSS>-<sha> record id"])
    assert opened == [rec]


# ---- one read per committed corner JSON input (#665, #745) -----------------------------------------

#: The JSON members the corner caller judges itself: the frozen matrix of every record and the
#: testbench, request and report a PASS verdict is re-derived from.
INPUT_NAMES = ("corners.json", "tb.json", "request.json", "report.json")
PASS_RECORDS = [r for r in RECORDS if r[2] == "PASS"]
PASS_IDS = ["pass45", "pass225"]


def corner_inputs(sim=SIM):
    """Every committed `corners/<rid>/` JSON the corner caller judges itself."""
    return set(sim.glob("*/corners/*/corners.json")) | {
        p for name in INPUT_NAMES[1:] for p in sim.glob(f"*/corners/*/{name}")}


def raised(call):
    """`str()` of what `call()` raises, as the lint reports it."""
    with pytest.raises((OSError, ValueError)) as e:
        call()
    return str(e.value)


def add_records(repo, exp):
    """Give `repo` the committed records a case on `exp` lints. smoke-inverter's 45-point pair is
    already there. The 225-point PASS and FAIL records join it only when `exp` is their
    experiment: a smoke case lints the smoke tree alone, so a damaged receiver file cannot fail
    it. A receiver case keeps both experiments, and the lint visits the receiver first: a
    receiver finding that stopped the lint would leave the smoke inputs unread."""
    if exp == EXP225:
        dst = repo / "sim" / EXP225.name
        shutil.copytree(EXP225 / "testbench", dst / "testbench")
        for rid in (PASS225_RID, FAIL225_RID):
            copy_committed_record(EXP225, dst, rid)


def reseal(repo, exp, rid, edit, members):
    """Apply `edit(cdir, manifest)` to a record's evidence, then re-seal it (the hashes of the
    `members` the edit rewrote, and the Links citation), so only the semantic checks can notice.
    Every other member keeps its committed hash: damage beside the edit still fails the file map."""
    scratch_exp = repo / "sim" / exp.name
    cdir = scratch_exp / "corners" / rid
    m = json.loads((cdir / "evidence.json").read_text())
    edit(cdir, m)
    reseal_committed_record(scratch_exp, rid, m, members)


def rewrite_matrix(cdir, edit):
    """Rewrite the frozen `corners.json` with `edit(data)` applied."""
    d = json.loads((cdir / "corners.json").read_text())
    edit(d)
    (cdir / "corners.json").write_text(json.dumps(d, indent=2, sort_keys=True) + "\n")


def test_reseal_keeps_the_committed_hash_of_a_member_the_edit_left_alone(repo):
    log = repo / "sim" / EXP.name / "corners" / PASS_RID / "tt_27c_3.30v.log"
    log.write_bytes(log.read_bytes() + b"x")
    reseal(repo, EXP, PASS_RID, lambda cdir, m: None, ())
    assert lint.lint_all(repo / "sim") == [
        f"{EXP.name}: {PASS_RID}: {log.name} sha256 mismatch (evidence was altered)"]


def test_missing_manifest_matrix_id_uses_its_own_default(repo, monkeypatch):
    add_records(repo, EXP225)
    reseal(repo, EXP225, PASS225_RID, lambda cdir, m: m.pop("matrix_id"), ())
    calls = track_calls(monkeypatch, lint.rs, "resolve_tb")
    assert lint.lint_experiment(repo / "sim" / EXP225.name) == [
        f"{PASS225_RID}: testbench/manifest matrix id {mx.RESISTOR_SETS_ID!r}/{mx.LEGACY_ID!r} "
        f"!= corners.json {mx.RESISTOR_SETS_ID!r}"
    ]
    assert len(calls) == 1


def _narrow(d):  # a self-declared matrix: one section fewer, its own point count consistent
    d["process"].pop()
    d["expected_points"] = len(d["process"]) * len(d["temperature_c"]) * len(d["supply_v"])


def _miscount(d):  # the approved axes under a point count one short of what they expand to
    d["expected_points"] -= 1


def _off_pin(d):  # a PDK identity matching neither the current nor a retired pin
    d["pdk"]["open_pdks_commit"], d["pdk"]["lib_sha256"] = "0" * 40, "0" * 64


def _drop(cdir, m):
    (cdir / "corners.json").unlink()
    del m["files"]["corners.json"]


def _replace_with_directory(cdir, m):
    _drop(cdir, m)
    (cdir / "corners.json").mkdir()


MATRIX = ("corners.json",)
VARIANTS = {  # what is wrong with the record's frozen corners.json, and the members that edit rewrites
    "missing": (_drop, ()),
    "directory": (_replace_with_directory, ()),
    "unlisted": (lambda cdir, m: m["files"].pop("corners.json"), ()),  # on disk, but the file map does not name it
    "malformed": (lambda cdir, m: (cdir / "corners.json").write_text("{"), MATRIX),
    "unapproved": (lambda cdir, m: rewrite_matrix(cdir, _narrow), MATRIX),
    "miscounted": (lambda cdir, m: rewrite_matrix(cdir, _miscount), MATRIX),
    "pin-mismatched": (lambda cdir, m: rewrite_matrix(cdir, _off_pin), MATRIX),
}
NOT_APPROVED = "frozen corners.json is not an approved matrix"
UNREADABLE = "PASS record lacks readable corners/tb/request/report evidence"
OFF_PIN = (f"frozen corners.json: PDK identity open_pdks {'0' * 40} / lib sha {'0' * 64} "
           "matches no pin in sim/pdk-pins.json")


@pytest.mark.parametrize("variant", sorted(VARIANTS))
@pytest.mark.parametrize("exp, rid, status", RECORDS, ids=RECORD_IDS)
def test_frozen_matrix_findings_are_preserved_with_one_parse(repo, monkeypatch, exp, rid, status, variant):
    """Frozen matrices keep their findings on the PASS and FAIL paths for both approved matrices.
    A missing matrix is only a PASS record's problem. An unlisted matrix -- a directory, or a file
    the file map does not name -- triggers the member finding and is not parsed: the map verified
    no bytes of it. The finding for a missing or malformed matrix is expected to quote the loader's
    error, so that error is first held to the one the missing file or the JSON parser raises on its
    own: loader and lint could otherwise agree on a wrong message."""
    add_records(repo, exp)
    reseal(repo, exp, rid, *VARIANTS[variant])
    matrix_path = repo / "sim" / exp.name / "corners" / rid / "corners.json"
    if variant == "pin-mismatched":
        want = [f"{rid}: {OFF_PIN}"]
        if status == "PASS" and exp is EXP225:
            want.append(f"{rid}: evidence PDK identity differs from the pin in corners.json")
    elif variant in ("directory", "unlisted"):
        want = [f"{rid}: unreferenced file corners.json in evidence directory"]
    else:
        err = raised(lambda: mx.load(matrix_path))
        if variant == "missing":
            assert err == raised(matrix_path.read_text)
        elif variant == "malformed":
            assert err == raised(lambda: json.loads("{"))
        want = [] if status == "FAIL" else [f"{rid}: {UNREADABLE} ({err})"]
        if variant != "missing":
            want.insert(0, f"{rid}: {NOT_APPROVED} ({err})")
    inputs = corner_inputs(repo / "sim")
    opened = track_opens(monkeypatch, inputs)
    assert lint.lint_all(repo / "sim") == [f"{exp.name}: {w}" for w in want]
    expect = {p for p in inputs if p.is_file()}
    if variant == "unlisted":
        expect.discard(matrix_path)  # not in the file map: the member check never opens it
    assert Counter(opened) == Counter(expect)


def _tampered(cdir, name):  # altered after sealing: only the member digest notices
    p = cdir / name
    p.write_bytes(p.read_bytes() + b"x")


def _malformed(cdir, m, name):  # resealed, but not JSON
    (cdir / name).write_text("{")


def _absent(cdir, m, name):  # resealed without it: neither listed nor on disk
    (cdir / name).unlink()
    del m["files"][name]


#: Every input tampered, and every one but the matrix resealed malformed or missing: a matrix
#: resealed either way is the `malformed` or `missing` tree of the frozen-matrix cases above.
PASS_INPUT_CASES = [(name, variant) for name in INPUT_NAMES for variant in ("tampered", "malformed", "missing")
                    if name != "corners.json" or variant == "tampered"]


@pytest.mark.parametrize("name, variant", PASS_INPUT_CASES)
@pytest.mark.parametrize("exp, rid, status", PASS_RECORDS, ids=PASS_IDS)
def test_pass_input_findings_are_preserved_with_one_read(repo, monkeypatch, exp, rid, status, name, variant):
    """A PASS record's four JSON inputs keep their findings. A tampered input is the member digest's
    finding alone -- nothing is re-derived from an evidence directory that failed its file map, but
    a matrix still is parsed and reported as not approved. A resealed malformed or missing testbench,
    request or report is still unreadable to the re-derivation."""
    add_records(repo, exp)
    cdir = repo / "sim" / exp.name / "corners" / rid
    path = cdir / name
    if variant == "tampered":
        _tampered(cdir, name)
        want = [f"{rid}: {name} sha256 mismatch (evidence was altered)"]
        if name == "corners.json":  # the bytes the digest rejected are the ones parsed
            want.append(f"{rid}: {NOT_APPROVED} ({raised(lambda: mx.load(path))})")
    elif variant == "malformed":
        reseal(repo, exp, rid, lambda cdir, m: _malformed(cdir, m, name), (name,))
        want = [f"{rid}: {UNREADABLE} ({raised(lambda: json.loads('{'))})"]
    else:
        reseal(repo, exp, rid, lambda cdir, m: _absent(cdir, m, name), ())
        want = [f"{rid}: {UNREADABLE} ({raised(lambda: path.read_text())})"]
    inputs = corner_inputs(repo / "sim")
    opened = track_opens(monkeypatch, inputs)
    assert lint.lint_all(repo / "sim") == [f"{exp.name}: {w}" for w in want]
    assert Counter(opened) == Counter(p for p in inputs if p.is_file())


REPLACEMENTS = {  # what a second read of a PASS record's input could hand back instead
    "corners.json": _narrow,
    "tb.json": lambda d: d["measure"].update(vzz_absent={"spice": "v(vzz_absent)"}),  # asks for what was never measured
    "request.json": lambda d: d.update(backend="local"),  # a run that never went to the batch fleet
    "report.json": lambda d: d["corners"].pop(),  # a corner short of the matrix
}


@pytest.mark.parametrize("exp, rid, status", PASS_RECORDS, ids=PASS_IDS)
def test_an_input_replaced_after_its_member_read_cannot_supply_the_pass_verdicts_input(
        repo, monkeypatch, exp, rid, status):
    """The file map and the checks that judge its members grade the same read. Read twice, an input
    replaced in between passed its digest check and was then judged on the replacement's contents
    -- a narrowed matrix failing the pin check, a local-backend request failing the re-derivation;
    read once, the replacement is never read. All four inputs of the PASS record change after their
    own first read, in one lint of the records as committed: it finds nothing and opens every input
    once, the FAIL record's included."""
    add_records(repo, exp)
    for name, replace in REPLACEMENTS.items():
        path = repo / "sim" / exp.name / "corners" / rid / name
        d = json.loads(path.read_text())
        replace(d)
        # One watcher per path: a shared one counts opens across its paths, and would hand the
        # second input its replacement on that input's first read.
        track_opens(monkeypatch, {path}, json.dumps(d, indent=2, sort_keys=True).encode())
    inputs = corner_inputs(repo / "sim")
    opened = track_opens(monkeypatch, inputs)  # installed last, so it sees the reads the others serve
    assert lint.lint_all(repo / "sim") == []
    assert Counter(opened) == Counter(inputs)


# ---- one read of the PDK pin file per lint (#759) ------------------------------------------------


def pin_records():
    """`(corner record ids, Monte Carlo record ids)`: the committed records the lint judges
    against a pin -- every frozen corner matrix and every committed Monte Carlo manifest."""
    return ({p.parent.name for p in SIM.glob("*/corners/*/corners.json")},
            {p.parent.name for p in SIM.glob("*/campaigns/*/evidence.json")})


def repinned(commit):
    """The committed pin document with `commit` as its only pin, as file bytes: a valid document
    that no committed record's PDK identity matches."""
    pins = json.loads(mx.PDK_PINS_JSON.read_text())
    pins["current"]["open_pdks_commit"] = commit
    pins["retired"] = []
    return json.dumps(pins, indent=2).encode()


NO_PIN = "matches no pin in sim/pdk-pins.json"


def test_the_cli_judges_one_run_by_one_read_and_the_next_run_by_a_new_one(monkeypatch, capsys):
    """`main` reads the pin file once per invocation, and every committed record of both families
    takes that read's decision. The file changes after its first read: read once per record, the
    first record passed and the other 52 were judged by the replacement and failed their pin
    checks; read once, the run passes and never sees the replacement. The next invocation in the
    same process opens the file anew and judges every committed record by the new document."""
    corner, campaigns = pin_records()
    assert len(corner | campaigns) > 1
    opened = track_opens(monkeypatch, {mx.PDK_PINS_JSON}, repinned("0" * 40))
    code = lint.main(["--no-append-only"])
    assert opened == [mx.PDK_PINS_JSON]
    assert code == 0 and "analog evidence lint: OK" in capsys.readouterr().out
    assert lint.main(["--no-append-only"]) == 1
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("FAIL ")]
    assert all(NO_PIN in line for line in lines) and len(lines) == len(corner | campaigns)
    assert {re.search(r"\d{8}-\d{6}-[0-9a-f]+", line)[0] for line in lines} == corner | campaigns
    assert opened == [mx.PDK_PINS_JSON, mx.PDK_PINS_JSON]


# ---- stored campaign summaries are checked in every experiment (#806) ------------------------------

#: What an experiment's `testbench/` holds: the corner pass visits the first, the Monte Carlo
#: pass the second, and neither pass the third. No record exists, so the file is never read.
TESTBENCH = {"corner": "tb.json", "monte-carlo": "mc.json", "neither": "tb-static.json"}
CAMPAIGN, LATER = "20261216-232644-c6efd11-static", "20261217-000000-abcdef0-sq"
DISCOVERY = "20261121-000805-cd85ff5"  # the superseded se-receiver-dp-pex run, kept without a record
#: One committed run of each `diff-driver-pex` variant: a record, a snapshot and a stored summary.
DRIVER_RUNS = ("20261121-013701-e0b9d95-static", "20261121-015751-e0b9d95-sq")


def store_campaign(tmp_path, monkeypatch, config, rid=CAMPAIGN):
    """`(sim, summary, manifest)` after `run_store_evidence.py` stores a staged directory holding
    a nested and an empty member, with `klt artifact put` the conftest stub. The experiment's
    `testbench/` holds only the file `config` names. The summary is the one the CLI writes,
    `sim/x-pex/campaigns/<rid>.md`: no `records/<rid>.md` exists and no prose names it."""
    bench = "x-pex"
    sim = tmp_path / "sim"
    (sim / bench / "testbench").mkdir(parents=True, exist_ok=True)
    (sim / bench / "testbench" / TESTBENCH[config]).write_text("{}")
    shutil.copy(SIM / "corners.json", sim / "corners.json")
    staged = tmp_path / "work" / "camp" / rid
    (staged / "klt-pex").mkdir(parents=True)
    (staged / "klt-pex" / "run.log").write_bytes(b"ngspice log\n")
    (staged / "klt-stderr.txt").write_bytes(b"")
    monkeypatch.setattr(mx, "SIM_DIR", sim)
    import run_store_evidence

    assert run_store_evidence.main([bench, str(staged)]) == 0
    return sim, sim / bench / "campaigns" / f"{rid}.md", es.manifest_path(bench, rid)


def zeros_digest(text):
    return re.sub(r"manifest sha256 `[0-9a-f]{64}`", f"manifest sha256 `{'0' * 64}`", text)


def drop_row(text, name):
    return "".join(line for line in text.splitlines(keepends=True) if not line.startswith(f"| `{name}` |"))


def drop_first_row(text):
    lines = text.splitlines(keepends=True)
    del lines[next(i for i, line in enumerate(lines) if line.startswith("| `"))]
    return "".join(lines)


def skew_row(text, name):
    return re.sub(rf"(\| `{re.escape(name)}` \| \d+ \| `)[0-9a-f]{{64}}", lambda m: m[1] + "0" * 64, text)


RUN_LOG = f"x-pex/{CAMPAIGN}/klt-pex/run.log"
DAMAGE = {  # the edit applied to a valid summary, and the findings it must raise, in order
    "wrong-digest": (zeros_digest, ["manifest sha256 does not match the one cited"]),
    "missing-row": (lambda text: drop_row(text, RUN_LOG),
                    [f"Stored evidence table lacks manifest object(s) ['{RUN_LOG}']"]),
    "mismatched-row": (lambda text: skew_row(text, RUN_LOG),
                       [f"Stored evidence table lacks manifest object(s) ['{RUN_LOG}']",
                        f"Stored evidence table lists object(s) not in the manifest ['{RUN_LOG}']"]),
}


def committed_tree(tmp_path, experiment, *rids):
    """`sim` of a fresh scratch tree holding `corners.json`, the committed `experiment`'s
    testbench (which decides the lint passes that visit it) and the runs `rids` alone: each
    one's campaign summary and the store manifest it cites, plus the record and netlist snapshot
    of a run that has a same-id record. The files are named from the run id, never found by
    reading Markdown: an example citation in a README is not a manifest to copy."""
    exp = Path("sim") / experiment
    shutil.copytree(SIM / experiment / "testbench", tmp_path / exp / "testbench")
    shutil.copy(SIM / "corners.json", tmp_path / "sim" / "corners.json")
    for rid in rids:
        rels = [exp / "campaigns" / f"{rid}.md", Path(es.manifest_rel(experiment, rid))]
        if (SIM / experiment / "records" / f"{rid}.md").is_file():
            rels += [exp / "records" / f"{rid}.md", exp / "netlist-snapshots" / f"{rid}.spice"]
        for rel in rels:
            (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(SIM.parent / rel, tmp_path / rel)
    return tmp_path / "sim"


@pytest.mark.parametrize("config", sorted(TESTBENCH))
def test_a_standalone_summary_passes_and_is_checked_once_in_every_experiment(tmp_path, monkeypatch, config):
    """A valid summary needs no same-id record and no prose reference, and the combined lint
    checks it once whatever its experiment's testbench holds: the corner pass reads nothing of
    it, the Monte Carlo pass leaves it to the shared check, and an experiment with neither file
    is visited by that check alone. The summary and its cited manifest are each read once."""
    sim, summary, mpath = store_campaign(tmp_path, monkeypatch, config)
    assert not (sim / "x-pex/records").exists()
    opened = track_opens(monkeypatch, {summary, mpath})
    assert lint.lint_all(sim) == []
    assert Counter(opened) == Counter({summary, mpath})


@pytest.mark.parametrize("damage", sorted(DAMAGE))
@pytest.mark.parametrize("config", sorted(TESTBENCH))
def test_a_damaged_summary_fails_the_combined_lint_by_its_own_path(tmp_path, monkeypatch, config, damage):
    """Outside Monte Carlo: a wrong citation digest and a missing or a mismatched Stored evidence
    row each fail the combined lint, naming the summary. `mismatch_lint` used to read a summary
    only under an experiment with `mc.json`, so every other experiment's passed unchecked."""
    sim, summary, _ = store_campaign(tmp_path, monkeypatch, config)
    edit, findings = DAMAGE[damage]
    summary.write_text(edit(summary.read_text()))
    assert lint.lint_all(sim) == [f"x-pex: campaigns/{summary.name}: {f}" for f in findings]


def test_each_damaged_summary_is_reported_separately_by_its_path(tmp_path, monkeypatch):
    sim, first, _ = store_campaign(tmp_path, monkeypatch, "neither")
    _, second, _ = store_campaign(tmp_path, monkeypatch, "neither", rid=LATER)
    first.write_text(zeros_digest(first.read_text()))
    second.write_text(drop_row(second.read_text(), f"x-pex/{LATER}/klt-pex/run.log"))
    assert lint.lint_all(sim) == [
        f"x-pex: campaigns/{first.name}: manifest sha256 does not match the one cited",
        (f"x-pex: campaigns/{second.name}: Stored evidence table lacks manifest object(s) "
         f"['x-pex/{LATER}/klt-pex/run.log']")]


def test_the_cli_fails_on_a_damaged_summary_of_an_experiment_no_pass_visits(tmp_path, monkeypatch, capsys):
    """The issue's reproduction, `diff-driver-pex`'s shape: the summary passed
    `sim/check_records.py --no-append-only` with exit 0 and `analog evidence lint: OK`."""
    sim, summary, _ = store_campaign(tmp_path, monkeypatch, "neither")
    capsys.readouterr()  # the store CLI's own line
    run = lint.lint_all
    monkeypatch.setattr(lint, "lint_all", lambda: run(sim))
    assert lint.main(["--no-append-only"]) == 0
    assert capsys.readouterr().out.splitlines() == ["analog evidence lint: OK"]
    summary.write_text(zeros_digest(summary.read_text()))
    assert lint.main(["--no-append-only"]) == 1
    assert capsys.readouterr().out.splitlines() == [
        f"FAIL x-pex: campaigns/{summary.name}: manifest sha256 does not match the one cited",
        "analog evidence lint: FAILED"]


@pytest.mark.parametrize("fault", ["invalid-utf8", "permission-denied"])
def test_cli_reports_unreadable_summary_and_later_digest_error(tmp_path, monkeypatch, capsys, fault):
    sim = committed_tree(tmp_path, "diff-driver-pex", *DRIVER_RUNS)
    first, later = (sim / "diff-driver-pex" / "campaigns" / f"{rid}.md" for rid in DRIVER_RUNS)
    later.write_text(zeros_digest(later.read_text()))
    if fault == "invalid-utf8":
        first.write_bytes(first.read_bytes() + b"\xff")
    else:
        read_text = Path.read_text

        def deny_first(path, *args, **kwargs):
            if path == first:
                raise PermissionError("permission denied")
            return read_text(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", deny_first)

    lint_all = lint.lint_all
    monkeypatch.setattr(lint, "lint_all", lambda: lint_all(sim))
    assert lint.main(["--no-append-only"]) == 1
    unreadable, digest, status = capsys.readouterr().out.splitlines()
    assert unreadable.startswith(f"FAIL diff-driver-pex: campaigns/{first.name}: unreadable campaign summary")
    assert digest == f"FAIL diff-driver-pex: campaigns/{later.name}: manifest sha256 does not match the one cited"
    assert status == "analog evidence lint: FAILED"


@pytest.mark.parametrize("damage", ["wrong-digest", "missing-row"])
@pytest.mark.parametrize("experiment, name", [
    ("diff-driver-pex", "20261216-232644-c6efd11-static"),  # neither testbench file
    ("se-receiver-dp-pex", DISCOVERY),  # a summary no record cites
], ids=["diff-driver-pex", "discovery-run"])
def test_the_committed_summaries_of_the_reproduction_now_fail_once_damaged(tmp_path, experiment, name, damage):
    """A valid copy of either committed summary passes on its own. Its citation digest zeroed, or
    its first Stored evidence row removed, is exactly one finding naming the summary."""
    sim = committed_tree(tmp_path, experiment, name)
    summary = sim / experiment / "campaigns" / f"{name}.md"
    first = lint.STORED_ROW_RE.findall(summary.read_text())[0][0]
    assert lint.lint_all(sim) == []
    summary.write_text({"wrong-digest": zeros_digest, "missing-row": drop_first_row}[damage](summary.read_text()))
    want = ("manifest sha256 does not match the one cited" if damage == "wrong-digest"
            else f"Stored evidence table lacks manifest object(s) ['{first}']")
    assert lint.lint_all(sim) == [f"{experiment}: campaigns/{name}.md: {want}"]


# ---- a snapshot needs a record in every experiment (#2032) ----------------------------------------

UNCITED = "no summary record cites it"
#: `TESTBENCH`, plus an experiment holding both formats: each pass's predicate, every combination.
SNAPSHOT_CONFIGS = {**{config: (name,) for config, name in TESTBENCH.items()}, "both": ("tb.json", "mc.json")}


def snapshot_tree(tmp_path, config, *rids):
    """`(sim, exp)`: a scratch experiment `x-pex` whose `testbench/` holds the files `config`
    names and whose `netlist-snapshots/` holds one deck per run id. Nothing else: no record, no
    campaign summary, the state a runner leaves when its store step never ran."""
    sim = tmp_path / "sim"
    exp = sim / "x-pex"
    for sub in ("testbench", "netlist-snapshots"):
        (exp / sub).mkdir(parents=True)
    for name in SNAPSHOT_CONFIGS[config]:
        (exp / "testbench" / name).write_text("{}")
    shutil.copy(SIM / "corners.json", sim / "corners.json")
    for rid in rids:
        (exp / "netlist-snapshots" / f"{rid}.spice").write_text("* frozen deck\n")
    return sim, exp


def test_a_driver_snapshot_without_its_record_fails_the_combined_lint(tmp_path):
    """`diff-driver-pex` names its testbenches `tb-static.json` and `tb-sq.json`, so neither
    record pass visits it. Its records count by filename despite their suffixed ids. Removing
    them leaves one finding per snapshot in name order, even with both campaign summaries
    present. A directory or dangling symlink at a record's path cannot clear that finding."""
    sim = committed_tree(tmp_path, "diff-driver-pex", *DRIVER_RUNS)
    exp = sim / "diff-driver-pex"
    records = [exp / "records" / f"{rid}.md" for rid in DRIVER_RUNS]
    assert all(check_record_header(rec, rec.parent, lint.REQUIRED_FIELDS)[0] is None for rec in records)
    assert lint.lint_all(sim) == []
    for rec in records:
        rec.unlink()
    assert sorted(p.name for p in (exp / "campaigns").iterdir()) == sorted(f"{rid}.md" for rid in DRIVER_RUNS)
    expected = [
        f"diff-driver-pex: netlist-snapshots/{rid}.spice: {UNCITED}" for rid in sorted(DRIVER_RUNS)]
    assert lint.lint_all(sim) == expected

    static, sq = records
    static.mkdir()
    (static / "note.txt").write_text("placeholder")
    sq.symlink_to("missing.md")
    assert lint.lint_all(sim) == expected


@pytest.mark.parametrize("rid", DRIVER_RUNS, ids=["static", "sq"])
def test_the_cli_fails_on_one_driver_snapshot_whose_record_is_gone(tmp_path, monkeypatch, capsys, rid):
    """The reproduction: with one variant's record missing, `sim/check_records.py
    --no-append-only` printed `analog evidence lint: OK` and exited 0."""
    sim = committed_tree(tmp_path, "diff-driver-pex", *DRIVER_RUNS)
    run = lint.lint_all
    monkeypatch.setattr(lint, "lint_all", lambda: run(sim))
    assert lint.main(["--no-append-only"]) == 0
    assert capsys.readouterr().out.splitlines() == ["analog evidence lint: OK"]
    (sim / "diff-driver-pex" / "records" / f"{rid}.md").unlink()
    assert lint.main(["--no-append-only"]) == 1
    assert capsys.readouterr().out.splitlines() == [
        f"FAIL diff-driver-pex: netlist-snapshots/{rid}.spice: {UNCITED}", "analog evidence lint: FAILED"]


@pytest.mark.parametrize("config", sorted(SNAPSHOT_CONFIGS))
def test_a_snapshot_without_a_record_is_reported_once_whatever_the_testbench(tmp_path, config):
    """The combined lint reports a snapshot no record file names exactly once, in name order,
    whichever testbench files its experiment holds -- a corner one, a Monte Carlo one, both, or
    neither. The direct interfaces keep what each owns: the corner lint reports snapshots, the
    Monte Carlo lint only `campaigns/`."""
    sim, exp = snapshot_tree(tmp_path, config, LATER, CAMPAIGN)
    findings = [f"netlist-snapshots/{rid}.spice: {UNCITED}" for rid in (CAMPAIGN, LATER)]
    assert lint.lint_all(sim) == [f"x-pex: {f}" for f in findings]
    assert lint.lint_experiment(exp) == findings
    assert mismatch_lint.lint_experiment(exp) == []


@pytest.mark.parametrize("config", sorted(SNAPSHOT_CONFIGS))
def test_a_record_file_cites_its_snapshot_even_when_no_header_check_accepts_it(tmp_path, monkeypatch, config):
    """A record cites the snapshot of its own stem by its file name. A pass that visits the
    experiment rejects the suffixed id as its own finding, and the snapshot is still cited; with
    neither testbench file (the driver's shape) there is no such finding. No pass opens the file,
    and the other snapshot stays uncited."""
    sim, exp = snapshot_tree(tmp_path, config, CAMPAIGN, LATER)
    (exp / "records").mkdir()
    record = exp / "records" / f"{CAMPAIGN}.md"
    record.write_text("- **Status**: REFUSED before submission\n")
    rejected = f"x-pex: {record.name}: not a <YYYYMMDD>-<HHMMSS>-<sha> record id"
    opened = track_opens(monkeypatch, {record})
    assert lint.lint_all(sim) == [
        *([rejected] if "tb.json" in SNAPSHOT_CONFIGS[config] else []),
        f"x-pex: netlist-snapshots/{LATER}.spice: {UNCITED}",
        *([rejected] if "mc.json" in SNAPSHOT_CONFIGS[config] else [])]
    assert opened == []


def test_record_files_lists_the_markdown_under_records_in_name_order(tmp_path):
    """Both lints get every Markdown path, sorted, and the stems of those that are files,
    regardless of contents: a directory or dangling symlink is theirs to reject and cites nothing."""
    assert lint.record_files(tmp_path) == ([], set())
    records = tmp_path / "records"
    records.mkdir()
    (records / "dir.md").mkdir()
    (records / "dangling.md").symlink_to("missing.md")
    for name in (f"{LATER}.md", "README.md", f"{CAMPAIGN}.md", f"{CAMPAIGN}.txt"):
        (records / name).write_bytes(b"\xff")
    assert lint.record_files(tmp_path) == (
        [records / name for name in (f"{CAMPAIGN}.md", f"{LATER}.md", "README.md", "dangling.md", "dir.md")],
        {CAMPAIGN, LATER, "README"})


@pytest.mark.parametrize("kind", ["directory", "dangling-symlink"])
@pytest.mark.parametrize("config", ["corner", "monte-carlo"])
def test_a_records_entry_that_is_not_a_file_fails_the_lint(tmp_path, config, kind):
    """Nothing but the header check looks at a `records/*.md` entry whose stem no snapshot or
    evidence directory shares, so a directory or dangling symlink there is a finding of its own in
    either record lint. Passed over, it would land, and the append-only rule would keep it."""
    sim, exp = snapshot_tree(tmp_path, config)
    records = exp / "records"
    records.mkdir()
    for name in (f"{DISCOVERY}.md", "notes.md"):
        if kind == "directory":
            (records / name).mkdir()
            (records / name / "note.txt").write_text("placeholder")
        else:
            (records / name).symlink_to("missing.md")
    findings = [f"{DISCOVERY}.md: not a file", "notes.md: not a <YYYYMMDD>-<HHMMSS>-<sha> record id"]
    module = {"corner": lint, "monte-carlo": mismatch_lint}[config]
    assert module.lint_experiment(exp) == findings
    assert lint.lint_all(sim) == [f"x-pex: {f}" for f in findings]


@pytest.mark.parametrize("module", [lint, mismatch_lint], ids=["corner", "monte-carlo"])
def test_each_direct_lint_discovers_its_records_through_the_shared_helper(tmp_path, monkeypatch, module):
    """Either `lint_experiment` takes its records from one `record_files` call. A file its header
    check rejects is that one finding and still cites the entries of its stem: a snapshot, a
    corner directory, a legacy campaign directory."""
    exp = tmp_path / "sim" / "x"
    (exp / "records").mkdir(parents=True)
    (exp / "records" / "notes.md").write_text("")
    (exp / "netlist-snapshots").mkdir()
    (exp / "netlist-snapshots" / "notes.spice").write_text("")
    for sub in ("corners", "campaigns"):
        (exp / sub / "notes").mkdir(parents=True)
    calls = track_calls(monkeypatch, lint, "record_files")
    assert module.lint_experiment(exp) == ["notes.md: not a <YYYYMMDD>-<HHMMSS>-<sha> record id"]
    assert calls == [(exp,)]


# ---- the committed tree, linted once ------------------------------------------------------------


def test_the_committed_tree_passes_the_lint_reading_each_input_once(monkeypatch):
    """One `lint_all` over the committed evidence, observed for everything the tree can show:

    - it returns no findings;
    - each evidence manifest, corner JSON input the corner caller judges, campaign summary, Monte
      Carlo deck, simulator report and campaign JSON, and `sim/pdk-pins.json`, is opened exactly
      once, whichever checks take its contents;
    - each campaign summary and each corner or Monte Carlo record's Links field has its store
      manifest citation resolved, occurrence by occurrence, and each distinct cited store
      manifest is opened exactly once however many of them cite it;
    - no record Markdown is opened twice;
    - every `campaigns/*.md` is handed to `check_stored_summary` exactly once, in path order, the
      superseded discovery run (which no record cites) included.
    """
    inputs = corner_inputs()
    assert {p.name for p in inputs} == set(INPUT_NAMES)
    assert {json.loads((p.parent / "corners.json").read_text())["schema"] for p in inputs} == {mx.SCHEMA, mx.SCHEMA_V2}
    assert {parse_fields((p.parents[2] / "records" / f"{p.parent.name}.md").read_text())["Status"]
            for p in inputs} == {"PASS", "FAIL"}
    corner, campaigns = pin_records()
    assert corner and campaigns
    summaries = sorted(SIM.glob("*/campaigns/*.md"))
    discovery = SIM / f"se-receiver-dp-pex/campaigns/{DISCOVERY}.md"
    assert discovery in summaries and not (discovery.parents[1] / "records" / discovery.name).exists()
    decks = set(SIM.glob("*/campaigns/*/*.spice"))
    reports = set(SIM.glob("*/campaigns/*/*.report.json"))
    campaign_jsons = set(SIM.glob("*/campaigns/*/*.json"))  # the reports and Monte Carlo manifests too
    assert decks and reports and campaign_jsons
    records = set(SIM.glob("*/records/*.md"))
    repo = SIM.parent
    texts = [p.read_text() for p in summaries]
    texts += [parse_fields(p.read_text()).get("Links", "") for p in records
              if any((p.parents[1] / "testbench" / n).is_file() for n in ("tb.json", "mc.json"))]
    cited = [repo / c[0] for c in map(lint.manifest_cite, texts) if c]
    assert len(set(cited)) < len(cited)  # the committed tree does cite a path twice
    store = set((repo / "manifests/artifacts").glob("*.manifest.json"))
    once = (manifests() | inputs | {mx.PDK_PINS_JSON} | set(summaries) | decks | reports | campaign_jsons
            | set(cited))

    resolved = track_calls(monkeypatch, lint, "load_cited_manifest")
    checked = track_calls(monkeypatch, lint, "check_stored_summary")
    opened = track_opens(monkeypatch, once | records | store)
    assert lint.lint_all(SIM) == []
    assert Counter(args[2] / args[0][0] for args in resolved) == Counter(cited)
    assert Counter(p for p in opened if p not in records) == Counter(once)
    read_records = [p for p in opened if p in records]
    assert read_records and len(read_records) == len(set(read_records))
    assert [args[1] for args in checked if args[1].startswith("campaigns/")] == [
        f"campaigns/{p.name}" for p in summaries]


def test_the_three_passes_share_one_listing_of_sim(tmp_path, monkeypatch):
    """`lint_all` lists `sim/` once. Each pass keeps its own predicate and name order: an
    experiment with both testbench formats is visited by both, a campaigns-only one by the
    summary check alone. An experiment with snapshots and no corner testbench has them checked
    where the corner pass would have visited it; one with a corner testbench leaves its
    snapshots to that pass."""
    sim = tmp_path / "sim"
    sim.mkdir()
    shutil.copy(SIM / "corners.json", sim / "corners.json")
    for slug in ("b-dual", "a-dual"):
        for name in ("tb.json", "mc.json"):
            (sim / slug / "testbench").mkdir(parents=True, exist_ok=True)
            (sim / slug / "testbench" / name).write_text("{}")
    for slug in ("c-campaigns", "b-dual", "a-dual"):
        (sim / slug / "campaigns").mkdir(parents=True, exist_ok=True)
        (sim / slug / "campaigns" / "s.md").write_text("")
    for slug in ("ab-snapshots", "a-dual"):  # the second is the stubbed corner lint's to report
        (sim / slug / "netlist-snapshots").mkdir(parents=True)
        (sim / slug / "netlist-snapshots" / "s.spice").write_text("")
    monkeypatch.setattr(lint, "lint_experiment", lambda exp, *readers: ["corner"])
    monkeypatch.setattr(mismatch_lint, "lint_experiment", lambda exp, *readers: ["mc"])
    monkeypatch.setattr(lint, "check_stored_summary", lambda *args: ["summary"])
    listed = []
    iterdir = Path.iterdir

    def counting(path):
        listed.append(path)
        return iterdir(path)

    monkeypatch.setattr(Path, "iterdir", counting)
    assert lint.lint_all(sim) == [
        "a-dual: corner", "ab-snapshots: netlist-snapshots/s.spice: no summary record cites it", "b-dual: corner",
        "a-dual: summary", "b-dual: summary", "c-campaigns: summary",
        "a-dual: mc", "b-dual: mc"]
    assert listed.count(sim) == 1


def test_uncited_entries_skips_only_regular_markdown_in_campaigns(tmp_path):
    for sub in ("corners", "campaigns"):
        d = tmp_path / sub
        (d / "dir.md").mkdir(parents=True)
        (d / "file.md").write_text("")
        (d / "cited.log").write_text("")
    finding = "no summary record cites it"
    assert lint.uncited_entries(tmp_path / "corners", {"cited"}) == [
        f"corners/dir.md: {finding}", f"corners/file.md: {finding}"]
    assert lint.uncited_entries(tmp_path / "campaigns", {"cited"}) == [f"campaigns/dir.md: {finding}"]
    assert lint.uncited_entries(tmp_path / "netlist-snapshots", set()) == []
