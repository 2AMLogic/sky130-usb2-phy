"""Toolchain-free checks for `manifests/artifacts/*.manifest.json` (stdlib + git only).

A manifest is what `klt artifact put --manifest` writes: `{"schema_version": 1, "entries": [...]}`,
one entry per stored object, naming it by sha256. The entry shape mirrors klt's own
(`klayout_tools.artifact_store.entry_problems`) so a manifest this lint accepts is one
`klt artifact verify` can read; it is re-implemented here because CI must not need klt.

Checks: schema, `artifact:<key>` URIs only (no bucket / endpoint / presigned URL may be written
to the repo), that every entry of `<bench>-<run-id>.manifest.json` has a unique name `<bench>/<run-id>/<path>`
for that one run, and that no stored object's bytes are also committed. `<path>` may be nested, as
a post-layout run's per-corner files are; the run ID is always the second part of the name. "Also
committed" means a tracked file under a directory named `<run-id>` that has an entry's file name,
or a tracked file under such a directory, or itself named `<run-id>.<ext>`, whose sha256 equals an
entry's. A byte-identical frozen copy of a source file (e.g. the run's tb.json next to the
committed testbench) is not a duplicate; the same bytes under that run's own evidence path are.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path, PurePosixPath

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
    seen_names: set[str] = set()
    for i, e in enumerate(data["entries"]):
        problems += [f"{label}: entry {i}: {p}" for p in entry_problems(e)]
        if isinstance(e, dict) and isinstance(name := e.get("name"), str):
            if name in seen_names:
                problems.append(f"{label}: entry {i}: duplicate name {name!r}")
            seen_names.add(name)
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


def paths_by_run(tracked: list[str]) -> dict[str, list[PurePosixPath]]:
    """The tracked paths, in Git's order, by each directory component and by filename stem: the two
    ways a path can belong to a run. Built once per repository check."""
    index: dict[str, list[PurePosixPath]] = {}
    for path in map(PurePosixPath, tracked):
        for key in {*path.parts[:-1], path.stem}:
            index.setdefault(key, []).append(path)
    return index


def manifest_run(entries: list[dict], label: str) -> tuple[str, list[str]]:
    """`(run id, problems)` for the entries of `<bench>-<run-id>.manifest.json`: each must be named
    `<bench>/<run-id>/<path>`, as `evidence_store.store_files` names it, and all for the same run.
    `<path>` may be nested. A hyphenated file name splits into bench and run ID in more than one
    place, so one name fitting the file name does not settle the run for the others."""
    run, problems = "", []
    for i, e in enumerate(entries):
        bench, _, rest = (e.get("name") or "").partition("/")
        this, _, member = rest.partition("/")
        if not (bench and this and member) or f"{bench}-{this}.manifest.json" != label:
            problems.append(f"{label}: entry {i}: name {e.get('name')!r} is not <bench>/<run-id>/<path> "
                            "for the run this manifest is named after")
        elif this != (run := run or this):
            problems.append(f"{label}: entry {i}: name {e['name']!r} is for run {this!r}, "
                            f"but an earlier entry is for run {run!r}")
    return run, problems


def _duplicate_problems(repo: Path, entries: list[dict], label: str, paths: list[PurePosixPath],
                        run: str) -> list[str]:
    """Stored objects that are also committed (see the module docstring for the match rule), among
    `paths`, the tracked paths `paths_by_run` holds for `run`. `entries` must have come through
    `load_manifest_bytes` and `manifest_run` with no problems; they are not re-validated here.
    A path is reported once per way it matches, against the first entry it matches."""
    by_base = {e["name"].rsplit("/", 1)[-1]: e["name"] for e in reversed(entries)}
    by_sha = {e["sha256"]: e["name"] for e in reversed(entries)}
    problems = []
    for path in paths:
        if run in path.parts[:-1] and path.name in by_base:
            problems.append(f"{label}: stored object {by_base[path.name]} is also committed at {path}")
        if (repo / path).is_file() and (digest := sha256_file(repo / path)) in by_sha:
            problems.append(f"{label}: stored object {by_sha[digest]} "
                            f"(sha256 {digest[:12]}...) has its bytes committed at {path}")
    return problems


def manifest_paths(repo: Path) -> list[Path]:
    mdir = repo / "manifests" / "artifacts"
    return sorted(mdir.glob("*.manifest.json")) if mdir.is_dir() else []


def check_manifests(repo: Path, paths: list[Path]) -> list[str]:
    """Check the supplied paths in order, then check valid manifests for committed duplicates."""
    problems: list[str] = []
    loaded = []
    for p in paths:
        _, data, errs = read_manifest(p)
        if data is not None and not errs:
            run, errs = manifest_run(data["entries"], p.name)
            if not errs:
                loaded.append((p.name, data["entries"], run))
        problems += errs
    if loaded:
        tracked, err = tracked_files(repo)
        if tracked is None:
            return problems + [f"cannot list tracked files to check for committed duplicates ({err})"]
        index = paths_by_run(tracked)
        for label, entries, run in loaded:
            problems += _duplicate_problems(repo, entries, label, index.get(run, []), run)
    return problems
