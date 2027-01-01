"""Shared integrity helpers for the evidence lints and the harness: hashing, tolerant JSON
load, finite-number test, and the record-header check common to every append-only record."""

from __future__ import annotations

import hashlib
import io
import json
import locale
import math
import os
import re
from pathlib import Path

RECORD_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{7,40}$")
FIELD_RE = re.compile(r"^- \*\*(?P<k>[^*]+)\*\*:\s*(?P<v>.*)$")
NO_SUPERSESSION_RE = re.compile(r"^\(?\s*(none|n/?a)\b", re.IGNORECASE)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def prefixed_sha256_bytes(data: bytes) -> str:
    """`sha256:<hex>` of bytes already in hand, the form the flow records and signoff write."""
    return "sha256:" + sha256_bytes(data)


def prefixed_sha256_file(path: Path) -> str:
    """`sha256:<hex>` of a file, streamed, in `prefixed_sha256_bytes`'s form."""
    return "sha256:" + sha256_file(path)


def read_text_bytes(raw: bytes, errors: str = "strict") -> str:
    """`Path.read_text()` without the file read: `raw` is decoded as `read_text()` decodes a file
    (locale encoding, universal newlines), with `errors` as `read_text(errors=...)` passes it."""
    with io.TextIOWrapper(io.BytesIO(raw), errors=errors) as fh:
        return fh.read()


def write_text_bytes(text: str) -> bytes:
    """The bytes `Path.write_text(text)` writes, without the file write: native newlines and the
    locale encoding."""
    return text.replace("\n", os.linesep).encode(locale.getpreferredencoding(False))


def finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def load_json_bytes(raw: bytes, name: str, problems: list[str], what: str):
    """The JSON in `raw`, decoded as `read_text_bytes` decodes it, or None with an `unreadable JSON`
    finding for `name` on `problems`."""
    try:
        return json.loads(read_text_bytes(raw))
    except (OSError, ValueError) as exc:
        problems.append(f"{what}: unreadable JSON {name} ({exc})")
        return None


def parse_fields(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        m = FIELD_RE.match(line)
        if m:
            out[m.group("k").strip()] = m.group("v").strip()
    return out


def check_record_header(rec: Path, records_dir: Path, required_fields: tuple[str, ...]):
    """Validate a record's id, required fields, Record ID == filename, Status and Supersedes.

    Returns `(fields, text, problems)`: `text` is the record's Markdown as read for `fields`, so a
    caller's stored-evidence check sees the table of the same version of the record as the header.
    `fields` and `text` are None when the filename is not a record id or the path is not a file,
    such as a directory or a dangling symlink (nothing is read and nothing further can be
    checked)."""
    rid = rec.stem
    if not RECORD_ID_RE.match(rid):
        return None, None, [f"{rec.name}: not a <YYYYMMDD>-<HHMMSS>-<sha> record id"]
    if not rec.is_file():
        return None, None, [f"{rec.name}: not a file"]
    problems: list[str] = []
    text = rec.read_text()
    fields = parse_fields(text)
    for f in required_fields:
        if not fields.get(f):
            problems.append(f"{rid}: required field {f!r} missing or empty")
    if fields.get("Record ID") != rid:
        problems.append(f"{rid}: Record ID field {fields.get('Record ID')!r} != filename")
    if fields.get("Status") not in ("PASS", "FAIL"):
        problems.append(f"{rid}: Status must be PASS or FAIL")
    sup = fields.get("Supersedes", "")
    if sup and not NO_SUPERSESSION_RE.match(sup):
        ref = re.search(r"\d{8}-\d{6}-[0-9a-f]{7,40}", sup)
        if not ref or not (records_dir / f"{ref.group(0)}.md").is_file():
            problems.append(f"{rid}: Supersedes names a record that does not exist")
    return fields, text, problems
