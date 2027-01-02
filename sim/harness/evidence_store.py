"""Fleet artifact store for new sim evidence: bytes go to the store, git keeps a manifest.

`klt artifact put` is the only client. The broker URL comes from `$KLT_ARTIFACT_BROKER` and is
never put in argv, printed or written to the repo. There is no fallback: if the store is not
usable the run fails closed, before anything is simulated, and nothing is committed.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import urlsplit

from . import matrix as mx
from .integrity import sha256_bytes

KLT = "klt"
BROKER_ENV = "KLT_ARTIFACT_BROKER"
MANIFEST_SUBDIR = Path("manifests") / "artifacts"


class StoreUnavailable(RuntimeError):
    """The artifact store cannot be used; nothing was committed."""


def _manifest_filename(bench: str, rid: str) -> str:
    return f"{bench}-{rid}.manifest.json"


def manifest_path(bench: str, rid: str) -> Path:
    return mx.SIM_DIR.parent / MANIFEST_SUBDIR / _manifest_filename(bench, rid)


def manifest_rel(bench: str, rid: str) -> str:
    return f"{MANIFEST_SUBDIR.as_posix()}/{_manifest_filename(bench, rid)}"


def manifest_citation(bench: str, rid: str, manifest_sha: str) -> str:
    return f"{manifest_rel(bench, rid)} (manifest sha256 `{manifest_sha}`)"


def write_new(path: Path, data: bytes | str) -> Path:
    """Publish `data` at `path` only if nothing is there yet: the one write every evidence file takes.

    The file is created exclusively (`xb` for bytes, `x` for text), so the test for an existing
    file and its creation are one step: a publisher that lost a race to another run with the
    same id gets FileExistsError naming the occupied path, and the bytes already there are left
    as they were. A check made before the upload cannot give that, because the other run may
    publish while this one uploads. Text is encoded as `Path.write_text` encodes it. Returns `path`.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb" if isinstance(data, bytes) else "x") as stream:
            stream.write(data)
    except FileExistsError as exc:
        raise FileExistsError(f"{path} exists; evidence is append-only") from exc
    return path


def preflight() -> None:
    """Fail closed unless a put can plausibly succeed. Stores nothing."""
    broker = os.environ.get(BROKER_ENV, "").strip()
    if not broker:
        raise StoreUnavailable(f"${BROKER_ENV} is not set: recorded sim evidence goes to the artifact store "
                               "and there is no fallback that commits bytes")
    if shutil.which(KLT) is None:
        raise StoreUnavailable("klt not found on PATH (need `klt artifact put`; see sim/README.md)")
    try:
        r = subprocess.run([KLT, "artifact", "put", "--help"], capture_output=True, text=True)
    except OSError as exc:
        raise StoreUnavailable(f"cannot run klt: {exc}") from exc
    if r.returncode != 0 or "--name-prefix" not in r.stdout:
        raise StoreUnavailable("this klt has no `artifact put --name-prefix`; install klayout-tools 0.10.1 or later")
    parts = urlsplit(broker)
    host = parts.hostname
    if not host or parts.scheme not in ("http", "https"):
        raise StoreUnavailable(f"${BROKER_ENV} is not an http(s) URL")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
        socket.create_connection((host, port), timeout=5).close()
    except (OSError, ValueError) as exc:
        raise StoreUnavailable(f"artifact broker unreachable ({type(exc).__name__})") from exc


def put_files(paths: list[Path], prefix: str, root: Path, manifest: Path) -> None:
    """Store every path with one `klt artifact put`, which names each `<prefix>/<its path under root>`.

    One klt process per run, not one per file. klt writes `manifest` once, after the last upload
    succeeded, so a failed call leaves none behind and the same call can be made again: an object
    the store already holds is not sent twice. klt names a file by its real path, so a symlink is
    not stored under its own name: klt refuses the call when the link's target is another of
    `paths` or lies outside `root`.
    """
    cmd = [KLT, "artifact", "put", "--manifest", str(manifest), "--name-prefix", prefix,
           "--name-root", str(root), *map(str, paths)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(mx.REPO_ROOT))
    except OSError as exc:
        raise StoreUnavailable(f"klt artifact put failed to start: {exc}") from exc
    if r.returncode != 0:
        raise StoreUnavailable(f"klt artifact put failed (exit {r.returncode}): "
                               f"{(r.stderr or r.stdout).strip()[-400:]}")


def store_files(bench: str, rid: str, stage: Path, members: Iterable[str]) -> tuple[list[dict], str | None]:
    """Put the selected `stage/<member>` files as `<bench>/<rid>/<member>` in one klt call, then publish
    the manifest. Returns the `{name,size,sha256}` rows (under those qualified names) and the published
    manifest's sha256. klt writes its scratch manifest beside `stage`, the staging directory, as
    `<rid>.manifest.json`.

    Zero-byte files are not storable (a manifest entry needs size >= 1) and are listed with
    size 0 and the empty-input digest instead. The committed manifest appears only after the
    put succeeded; on failure the staged files stay where they are and klt has written no scratch
    manifest, so the run can be stored again. The manifest klt wrote is read once, after the put:
    the rows, the published bytes and the digest are all taken from that read, so the scratch
    file cannot change between its validation and its publication. Its entries must be the
    uploaded files, one each: an entry under any other name (a file that was not staged, a staged
    empty one, or none) or an uploaded file without an entry raises StoreUnavailable and nothing is
    published, so no row is for a file this call did not upload. With every input empty klt is
    not called and there is no manifest: nothing is published, the rows are the size-0 ones and
    the digest is None.

    The check for an existing manifest before the put only saves a wasted upload. The manifest is
    published with `write_new`, so one that another run with the same id published during the put
    is kept and this run fails closed naming it.
    """
    from . import artifact_manifest as am

    files = {f"{bench}/{rid}/{member}": stage / member for member in members}
    tmp_manifest = stage.parent / f"{rid}.manifest.json"
    final = manifest_path(bench, rid)
    if final.exists() or tmp_manifest.exists():
        raise StoreUnavailable(f"{final.name} already exists; manifests are append-only")
    rows = []
    for name in sorted(files):
        if files[name].stat().st_size == 0:
            rows.append({"name": name, "size": 0, "sha256": sha256_bytes(b"")})
            del files[name]
    # `files` is now the upload list by name: each manifest entry takes its own file out of it.
    if files:
        put_files([files[name] for name in sorted(files)], f"{bench}/{rid}", stage, tmp_manifest)
    msha = None
    if tmp_manifest.is_file():
        raw, data, problems = am.read_manifest(tmp_manifest)
        if problems or data is None:
            raise StoreUnavailable("klt wrote an unusable manifest: " + "; ".join(problems[:3]))
        for i, e in enumerate(data["entries"]):
            name = e.get("name")
            if name not in files:
                raise StoreUnavailable(f"manifest entry {i} is named {name!r}, which this run did not upload")
            rows.append({"name": name, "size": e["size"], "sha256": e["sha256"]})
            del files[name]
        if files:
            raise StoreUnavailable(f"manifest lacks entries for {list(files)[:3]}")
        try:
            write_new(final, raw)
        except FileExistsError as exc:
            raise StoreUnavailable(str(exc)) from exc
        msha = sha256_bytes(raw)
    return sorted(rows, key=lambda r: r["name"]), msha


def store_run(bench: str, rid: str, stage: Path, payload: dict[str, bytes], manifest: dict) -> tuple[str, list[dict]]:
    """The sequence every recorded run shares: seal `evidence.json`, stage, upload, publish.

    `payload` is the run's raw output by member name and `manifest` its evidence metadata,
    completed in place with `files` (each member's sha256) and staged with the payload as
    `evidence.json` under `stage`. Everything is uploaded as `<bench>/<rid>/<name>` and the
    store manifest published (`store_files`). Returns the published manifest's sha256 (the digest
    `store_files` took over the bytes it validated, never a re-read of the published path) and
    the store rows: what the record cites. Nothing is published unless the put succeeded; on
    failure the staged files stay under `stage`.
    """
    manifest["files"] = {n: sha256_bytes(d) for n, d in sorted(payload.items())}
    files = {**payload, "evidence.json": (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()}
    stage.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (stage / name).write_bytes(data)
    rows, msha = store_files(bench, rid, stage, files.keys())
    if msha is None:
        raise StoreUnavailable("klt wrote no manifest for the uploaded objects: nothing was published")
    return msha, rows


def stored_table(rows: list[dict]) -> list[str]:
    lines = ["## Stored evidence", "", "| name | size | sha256 |", "|---|---|---|"]
    lines += [f"| `{r['name']}` | {r['size']} | `{r['sha256']}` |" for r in rows]
    return lines


def stored_record_section(bench: str, rid: str, rows: list[dict]) -> list[str]:
    """The stored-evidence block of a PVT or Monte Carlo record: blank line, table, retrieval commands."""
    return ["", *stored_table(rows), "",
            f"Fetch with `klt artifact get`; check with `klt artifact verify {manifest_rel(bench, rid)}`."]
