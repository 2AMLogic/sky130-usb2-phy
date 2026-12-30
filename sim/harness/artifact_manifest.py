"""Toolchain-free checks for `manifests/artifacts/*.manifest.json` (stdlib + git only).

A manifest is what `klt artifact put --manifest` writes: `{"schema_version": 1, "entries": [...]}`,
one entry per stored object, naming it by sha256. The entry shape mirrors klt's own
(`klayout_tools.artifact_store.entry_problems`) so a manifest this lint accepts is one
`klt artifact verify` can read; it is re-implemented here because CI must not need klt.

Checks: schema, `artifact:<key>` URIs only (no bucket / endpoint / presigned URL may be written
to the repo), and that no stored object's bytes are also committed. "Also committed" means a
tracked file under the entry's run directory (name = `<bench>/<run-id>/<file>`) with the entry's file
name, or whose sha256 equals the entry's and whose path runs through that run directory. A byte-identical
frozen copy of a source file (e.g. the run's tb.json next to the committed testbench) is not a
duplicate; the same bytes under that run's own evidence path are.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .integrity import read_text_bytes, sha256_file

SCHEMA_VERSION = 1
KINDS = ("evidence", "transcript", "log", "pdk")
REQUIRED = ("sha256", "size", "kind", "producer", "uri")
OPTIONAL = ("name", "media_type")
PRODUCER = ("tool", "version", "loom.repo", "commit")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
URI_RE = re.compile(r"^artifact:([^/\s]\S*)$")
FORBIDDEN_RE = re.compile(r"s3://|arn:aws:|https?://|X-Amz-", re.IGNORECASE)


def entry_problems(entry) -> list[str]:
    if not isinstance(entry, dict):
        return ["entry is not an object"]
    out = []
    missing = [f for f in REQUIRED if f not in entry]
    extra = sorted(set(entry) - set(REQUIRED) - set(OPTIONAL))
    if missing:
        out.append(f"missing {', '.join(missing)}")
    if extra:
        out.append(f"unknown field(s) {', '.join(extra)}")
    sha = entry.get("sha256")
    if not isinstance(sha, str) or not SHA_RE.match(sha):
        out.append("sha256 must be 64 lowercase hex digits")
    size = entry.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size < 1:
        out.append("size must be a positive integer")
    if entry.get("kind") not in KINDS:
        out.append(f"kind must be one of {', '.join(KINDS)}")
    prod = entry.get("producer")
    if not isinstance(prod, dict) or set(prod) != set(PRODUCER):
        out.append(f"producer must carry exactly {', '.join(PRODUCER)}")
    uri = entry.get("uri")
    m = URI_RE.match(uri) if isinstance(uri, str) else None
    if m is None:
        out.append(f"uri {uri!r} is not artifact:<key> (only the logical artifact: scheme may be committed)")
    elif m.group(1).rsplit("/", 1)[-1] != sha:
        out.append("uri key does not end in the entry's sha256")
    for f in OPTIONAL:
        if f in entry and not isinstance(entry[f], str):
            out.append(f"{f} must be a string")
    return out


def load_manifest_bytes(raw: bytes, label: str) -> tuple[dict | None, list[str]]:
    """`(manifest, problems)` for a manifest's bytes `raw`, named `label` in its diagnostics;
    manifest is None when the bytes cannot be used at all. The bytes are decoded as
    `Path.read_text()` decodes the file (locale encoding, universal newlines)."""
    try:
        text = read_text_bytes(raw)
        data = json.loads(text)
    except (OSError, ValueError) as exc:
        return None, [f"{label}: unreadable manifest JSON ({exc})"]
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION \
            or not isinstance(data.get("entries"), list) or set(data) != {"schema_version", "entries"}:
        return None, [f"{label}: not {{schema_version: {SCHEMA_VERSION}, entries: [...]}}"]
    problems = []
    if FORBIDDEN_RE.search(text):
        problems.append(f"{label}: names a storage location or URL (s3://, arn:aws:, http, presigned query)")
    if not data["entries"]:
        problems.append(f"{label}: no entries")
    seen = set()
    for i, e in enumerate(data["entries"]):
        problems += [f"{label}: entry {i}: {p}" for p in entry_problems(e)]
        if isinstance(e, dict):
            key = (e.get("sha256"), e.get("name"))
            if key in seen:
                problems.append(f"{label}: entry {i}: duplicate sha256+name")
            seen.add(key)
    return data, problems


def read_manifest(path: Path) -> tuple[bytes | None, dict | None, list[str]]:
    """`(raw, manifest, problems)` for the manifest file at `path`, from one read: `raw` is its
    bytes and `(manifest, problems)` what `load_manifest_bytes` makes of them, so a caller that
    publishes `raw` publishes what `manifest` was validated from. `raw` is None when the file
    cannot be read; `manifest` is None when the bytes cannot be used at all."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return None, None, [f"{path.name}: unreadable manifest JSON ({exc})"]
    data, problems = load_manifest_bytes(raw, path.name)
    return raw, data, problems


def tracked_files(repo: Path) -> tuple[list[str] | None, str]:
    r = subprocess.run(["git", "-C", str(repo), "ls-files", "-z"], capture_output=True, text=True)
    if r.returncode != 0:
        return None, r.stderr.strip()
    return [p for p in r.stdout.split("\0") if p], ""


def tracked_parts(tracked: list[str]) -> list[tuple[str, list[str], str, str]]:
    """`(rel, dirs, base, stem)` per tracked path outside `manifests/`, in Git's order: what a
    duplicate scan needs of a path, split once per repository check rather than once per manifest
    (`check_repo` prepares one list for all of its manifests)."""
    return [(rel, rel.split("/")[:-1], rel.rsplit("/", 1)[-1], Path(rel).stem)
            for rel in tracked if not rel.startswith("manifests/")]


def run_index(split: list[tuple[str, list[str], str, str]]) -> dict[str, list[int]]:
    """Positions in `split` by each directory component and filename stem, the two ways a path can
    fall in a run's scope; built once per repository check, like the split itself."""
    index: dict[str, list[int]] = {}
    for pos, (_, dirs, _, stem) in enumerate(split):
        for key in {*dirs, stem}:
            index.setdefault(key, []).append(pos)
    return index


def duplicate_problems(repo: Path, manifest: dict, label: str,
                       split: list[tuple[str, list[str], str, str]],
                       index: dict[str, list[int]]) -> list[str]:
    """Stored objects whose bytes are also committed (see the module docstring for the match rule),
    among the tracked paths `tracked_parts` split and `run_index` indexed."""
    entries = []
    for e in manifest["entries"]:
        if not (isinstance(e, dict) and isinstance(e.get("sha256"), str)):
            continue
        parts = (e.get("name") or "").split("/")
        entries.append((e, parts[-2] if len(parts) >= 3 else None, parts[-1]))
    run_dirs = {rd for _, rd, _ in entries if rd is not None}
    has_unscoped = any(rd is None for _, rd, _ in entries)
    problems = []
    # An unscoped entry matches anywhere; otherwise only paths under some entry's run ID can match,
    # each visited once and in Git's order.
    candidates = split if has_unscoped else [
        split[pos] for pos in sorted({pos for rd in run_dirs for pos in index.get(rd, ())})]
    for rel, dirs, base, stem in candidates:
        scoped = [(e, rd, eb) for e, rd, eb in entries if rd is None or rd in dirs or stem == rd]
        for e, rd, eb in scoped:
            if rd and rd in dirs and base == eb:
                problems.append(f"{label}: stored object {e['name']} is also committed at {rel}")
        sizes = {e["size"] for e, _, _ in scoped if isinstance(e.get("size"), int)}
        if not sizes:
            continue
        path = repo / rel
        if not path.is_file():
            continue
        fsize = path.stat().st_size
        if fsize not in sizes:
            continue
        digest = sha256_file(path)
        for e, rd, eb in scoped:
            if isinstance(e.get("size"), int) and e["size"] == fsize and e["sha256"] == digest:
                problems.append(f"{label}: stored object {e.get('name') or e['sha256']} "
                                f"(sha256 {digest[:12]}...) has its bytes committed at {rel}")
    return problems


def committed_duplicates(repo: Path, manifest: dict, label: str, tracked: list[str]) -> list[str]:
    """`duplicate_problems` over raw tracked paths: one manifest checked on its own."""
    split = tracked_parts(tracked)
    return duplicate_problems(repo, manifest, label, split, run_index(split))


def manifest_paths(repo: Path) -> list[Path]:
    mdir = repo / "manifests" / "artifacts"
    return sorted(mdir.glob("*.manifest.json")) if mdir.is_dir() else []


def check_manifests(repo: Path, paths: list[Path]) -> list[str]:
    """Check the supplied paths in order, then check valid manifests for committed duplicates."""
    problems: list[str] = []
    loaded = []
    for p in paths:
        _, data, errs = read_manifest(p)
        problems += errs
        if data is not None and not errs:
            loaded.append((p, data))
    if loaded:
        tracked, err = tracked_files(repo)
        if tracked is None:
            return problems + [f"cannot list tracked files to check for committed duplicates ({err})"]
        split = tracked_parts(tracked)
        index = run_index(split)
        for p, data in loaded:
            problems += duplicate_problems(repo, data, p.name, split, index)
    return problems


def check_repo(repo: Path) -> list[str]:
    """All manifests under `repo/manifests/artifacts/`: schema, artifact: URIs, no committed duplicates."""
    return check_manifests(repo, manifest_paths(repo))
