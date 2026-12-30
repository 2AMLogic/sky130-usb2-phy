#!/usr/bin/env python3
"""Re-grade this block against the klayout-tools T1 checklist, and fail on rot.

    python3 signoff/check.py              # the gate CI runs
    python3 signoff/check.py --regen      # rewrite signoff/signoff-report.json
    python3 signoff/check.py --pins-only  # the re-hash checks only, no klt

`signoff/block-manifest.json` is this block's machine-readable T1 claim and
`signoff/signoff-report.json` is the verdict `klt signoff --manifest` rendered
against it at commit time. Neither is worth anything if nobody re-runs it: a
manifest citation is a claim about *that* evidence file against *that* input
revision, and the moment either moves without the claim moving with it, the
committed verdict is a statement about a tree that no longer exists.

This script is what stops that. Seven distinct checks, because `klt signoff`
alone cannot cover all of them:

1. **The grader is the pinned released wheel.** `klt` on PATH must be the
   PyPI registry wheel of klayout-tools recorded in `signoff/toolchain.json`
   (checked by version string AND by the build identity `klt version
   --format json` reports: `git_tag`/`is_release`). Under the same version
   number, a git snapshot or a full-repo install can grade differently --
   observed live for 0.5.0 (klayout-tools#2216) -- and the committed report
   is only byte-reproducible with the distribution it was graded with. A
   rejected grader stops the gate here, before any pin is refreshed or any
   grading runs; `--pins-only` is the grader-free diagnostic.
2. **Hand-rolled evidence is self-consistent.** A generic evidence envelope
   (`"kind": "generic"`) is written by hand, and so is the `content_hash`
   inside it. `klt signoff` compares the manifest's pin against *the
   envelope's own recorded hash* -- it never opens the underlying artifact,
   so two hand-written hashes agreeing with each other proves nothing. This
   re-hashes the file the envelope's `source` names and requires it to match.
3. **Artifact-anchored inventories are fresh.** Items 9 and 10 are cited
   through an artifact-anchored generic envelope (klayout-tools#2718): the
   envelope declares `"t1_item"` and pins ONE audited artifact
   (`provenance.input`), here a committed inventory under
   `signoff/inventory/`. The grader re-hashes that inventory, but not the
   files the inventory lists, so this check re-hashes every listed member
   too. Mutating an inventoried file fails the gate until the inventory is
   refreshed (`--regen`), which moves the inventory hash and with it the
   envelope and manifest pins. Both item 1 partitions are cited through a
   `klt signoff --attest` envelope instead; `check_attested` re-hashes the
   files that envelope recorded (re-attest to refresh it).
4. **The spec-bound row files are bound to the spec.** The grader hashes
   the rows files and statements but never opens `spec/usb2-phy.md`; this
   re-hashes the markdown against each recorded source (the item-6 digital
   statement, the item-6 analog statistical rows, the item-5 analog row set).
5. **The grader itself runs clean.** Exit 0 (`tier: "T1"`) or 3 (`tier: null`,
   at least one item unmet) are both fine -- an all-`unmet` report is a
   correct result. Exit 1/2 mean the manifest is malformed,
   which is a real failure.
6. **The committed report still matches the rendered one.** Compared on a
   normalized projection (per-item `status`/`reason`, counts, tier, source
   doc), so a `klt` release that merely adds a field does not trip it -- but
   a citation going stale, a check starting to fail, or the T1 checklist
   itself growing an item all do.

Native citations (`klt drc`/`lvs`/`erc` envelopes for the analog leaves, items
3, 4 and 11) are re-hashed by `check_native_citations`: `klt` through 0.8.0
does not open the artifact behind a *native* envelope either (`input_verified`
arrives upstream in klayout-tools#2196), so the leaf GDS and the LVS reference
netlist are re-hashed here against what each envelope recorded.

`--pins-only` runs exactly the re-hash half of the gate -- the eight checks
above that need nothing but the stdlib -- and skips the grader-dependent
steps (toolchain pin, `klt signoff`, stale/drift comparison). It exists
because those re-hash checks are the ones a routine edit stales: it answers
"did I just stale a pin?" in seconds, with no pinned wheel provisioned,
instead of that question waiting for the heavyweight `signoff` CI job.

Pure stdlib; no PDK, no simulator, no Icarus. Only `klt` on PATH -- and
`--pins-only` runs without even that (see below).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SIGNOFF_DIR = REPO_ROOT / "signoff"
MANIFEST = SIGNOFF_DIR / "block-manifest.json"
REPORT = SIGNOFF_DIR / "signoff-report.json"
TOOLCHAIN = SIGNOFF_DIR / "toolchain.json"
EVIDENCE_DIR = SIGNOFF_DIR / "evidence"

# The single artifact the item-8 generic envelope wraps today. Keep in one
# place: --regen re-derives both pins (the envelope's and the manifest's)
# from this file's current hash, exactly like gf180-sram's regenerate.sh.
CHARACTERIZATION_SOURCE = "docs/characterization.md"
CHARACTERIZATION_ENVELOPE = "signoff/evidence/characterization-report.json"

# Artifact-anchored citations (klayout-tools#2718): T1 item -> (inventory,
# envelope, what the envelope attests). The inventory is the single audited
# artifact the envelope pins; its members are re-hashed by
# check_inventory_members. Item 1 (digital and analog) and item 2 (digital)
# are not here: their envelopes are produced by `klt signoff --attest` (see
# ATTESTED and ITEM2_DIGITAL), not rewritten by --regen.
ANCHORED = {
    "2.analog": (
        "signoff/inventory/item-2-analog-layout.json",
        "signoff/evidence/item-2-analog-layout.json",
        "the five analog leaf GDS streams under layout/analog/ and the "
        "generator of each are committed, with the pinned stream hashes",
    ),
    "9": (
        "signoff/inventory/item-9-testbenches.json",
        "signoff/evidence/item-9-testbenches.json",
        "every cocotb suite in verification/ and every analog testbench under "
        "sim/*/testbench/ is committed, with its cold-start invocation and the "
        "pinned PDK revision",
    ),
    "10": (
        "signoff/inventory/item-10-hygiene.json",
        "signoff/evidence/item-10-hygiene.json",
        "README.md, LICENSE and the CI workflow are committed, and the CI "
        "commands that keep the harness and evidence formats valid are named",
    ),
}
# Item 6 (digital): a bound `not_applicable` statement (klayout-tools#2865).
# The grader cannot parse spec/usb2-phy.md, so the ratified digital rows live
# in ITEM6_SPEC (machine-readable) with the markdown's content hash recorded
# in its `source`; check_item6_binding re-hashes the markdown against it.
ITEM6_KEY = "6.digital"
ITEM6_SPEC = "signoff/spec/digital-rows.json"
ITEM6_STATEMENT = "signoff/evidence/item-6-digital-not-applicable.json"
# Item 6 (analog): the statistical rows are declared under `spec_rows."6.analog"`
# and each committed `klt yield` report is cited against its rows. The grader
# never opens spec/usb2-phy.md, so ITEM6_ANALOG_SPEC records the markdown's
# hash exactly as ITEM6_SPEC does; the manifest's row set must equal its ids.
ITEM6_ANALOG_KEY = "6.analog"
ITEM6_ANALOG_SPEC = "signoff/spec/analog-statistical-rows.json"
# Item 5 (analog): the full analog-partition row set of section 6 is declared
# under `spec_rows."5.analog"` (evidenced rows bare, uncovered rows with a
# `gap` reason) and the 45-point `klt sim` corner reports are cited against
# the rows they measured. ITEM5_ANALOG_SPEC records the markdown's hash
# exactly as the item-6 files do; the manifest's row set must equal its ids.
# A citation is store-pinned (issue #458): the limit-carrying report is
# committed under signoff/evidence/ as the verdict the grader reads, bound
# byte-for-byte to its stored entry through the committed store manifest, and
# pinned to the input hash the report itself records (item5_corner_pin).
ITEM5_ANALOG_KEY = "5.analog"
ITEM5_ANALOG_SPEC = "signoff/spec/analog-rows.json"

# Store-pinned item-6 citations (issue #331, klayout-tools#5963): the
# driver-matching and pull-up campaigns' bytes live in the fleet artifact
# store (manifests/artifacts/README.md). The small `klt yield` report is
# committed as the verdict the grader reads; the large Monte Carlo samples
# document stays in the store and is pinned through the committed store
# manifest's recorded sha256, so the grade is a pure function of the tree.
STORE_MANIFEST_DIR = "manifests/artifacts"

# Citations produced by the pinned `klt signoff --attest 1`:
# manifest key -> (inventory, envelope). The inventory carries
# no per-file hashes; the envelope's `present` checks record them, so
# check_attested re-hashes against those. --regen does not rewrite these --
# re-run the attest command in signoff/README.md and commit the envelope.
ATTESTED = {
    "1.digital": (
        "signoff/inventory/item-1-digital-sources.json",
        "signoff/evidence/item-1-digital-sources.json",
    ),
    "1.analog": (
        "signoff/inventory/item-1-analog-sources.json",
        "signoff/evidence/item-1-analog-sources.json",
    ),
}

# Item 2 (digital): the routed usb_utmi_top stream, attested from the stream
# itself by `klt signoff --attest 2 --input` (klayout-tools#4188) with the
# place-and-route flow's inputs declared in the inventory (#5724) and a
# regeneration claim (#2887). The envelope binds the whole input set -- the
# stream and each declared input, role-tagged -- by a set digest, and the
# grader both re-hashes that set and grades the claim against the digest.
# check_item2_digital re-hashes the set grader-free and binds the stream to
# the latest physical record of the layout-of-record corner, the run that
# wrote it (decision record 0017: the ss_n40C_1v60 build; before it, the
# nominal corner's).
# --regen does not rewrite this envelope either: re-attest (signoff/README.md).
ITEM2_DIGITAL_KEY = "2.digital"
ITEM2_DIGITAL = (
    "signoff/inventory/item-2-digital-layout.json",
    "signoff/evidence/item-2-digital-layout.json",
)
ITEM2_DIGITAL_STREAM = "layout/usb_utmi_top.gds"
# The one committed regeneration command. The driver's source is not a bound
# input (issue #964); the trailing shell comment is how the claim names the
# bound inputs that the command reads.
ITEM2_DIGITAL_GENERATOR = (
    "PDK=sky130A python3 flow/run_physical_utmi_top.py --corners ss_n40C_1v60 --no-record"
    "  # reads design/netlist/usb_utmi_top.v flow/request-par-usb_utmi_top.json"
)
ITEM2_RECORDS = "flow/utmi-top/records"
ITEM2_LAYOUT_OF_RECORD_CORNER = "ss_n40C_1v60"
ITEM2_RECORD_KIND = "physical"

# `klt signoff --manifest` exit codes that mean "the grader ran": 0 is
# tier T1, 3 is "ran fine, at least one item unmet". Anything else is a
# malformed manifest / usage error.
RAN_CLEAN = (0, 3)

def fail(msg: str) -> None:
    print(f"FAIL {msg}", file=sys.stderr)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def pinned_grader() -> tuple[str, str]:
    """The pinned grading build as (package version, release tag).

    signoff/toolchain.json is the only record of it; the `signoff` CI job
    installs from the same file. Raises OSError, ValueError, KeyError or
    TypeError when the file does not state both.
    """
    klt = json.loads(TOOLCHAIN.read_text())["klt"]
    pin = (klt["package_version"], klt["release"]["git_tag"])
    if not all(isinstance(value, str) and value for value in pin):
        raise ValueError(f"package_version and git_tag must be non-empty strings, got {pin!r}")
    return pin


def pinned_grader_version() -> str:
    """The pinned version for the refresh hints. Where the pin is unreadable
    the hint names the field to look at; the gate itself fails on that file
    in ``grader_identity_problem``."""
    try:
        return pinned_grader()[0]
    except (OSError, ValueError, KeyError, TypeError):
        return "<klt.package_version in signoff/toolchain.json>"


def grader_identity_problem() -> str | None:
    """Why the ``klt`` on PATH is not the pinned released registry wheel, or
    None when it is.

    The one definition of "the pinned grading build". ``check_toolchain_pin``
    (the gate) fails on the reason and the signoff tests' shared skip marker
    skips on it, so those tests run under exactly the builds the gate grades
    with and neither can drift from the other. Which builds are a problem is
    decided here alone; what a problem means is each caller's decision.
    """
    if not TOOLCHAIN.is_file():
        return "signoff/toolchain.json is missing -- no grading-build pin recorded"
    try:
        version, git_tag = pinned_grader()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return f"{TOOLCHAIN.name}: unreadable grading pin ({exc})"
    if shutil.which("klt") is None:
        return (
            "klt is not on PATH (the pinned grading build is the released "
            f"wheel {version}, git_tag {git_tag})"
        )
    try:
        proc = subprocess.run(
            ["klt", "version", "--format", "json"],
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        return f"klt version could not run: {exc}"
    if proc.returncode != 0:
        return f"klt version exited {proc.returncode}:\n{proc.stderr.strip()}"
    try:
        identity = json.loads(proc.stdout)
    except ValueError as exc:
        return f"klt version produced output that is not valid JSON: {exc}"
    if not isinstance(identity, dict):
        return f"klt version produced output that is not a JSON object: {proc.stdout.strip()}"
    got = (
        identity.get("package_version"),
        identity.get("git_tag"),
        bool(identity.get("is_release")),
    )
    want = (version, git_tag, True)
    if got != want:
        return (
            "the klt on PATH is not the pinned grading build.\n"
            f"     wanted: released wheel {want[0]} (git_tag {want[1]}, "
            "is_release true)\n"
            f"     found : version {got[0]!r}, git_tag {got[1]!r}, "
            f"is_release {got[2]}\n"
            "     A same-version git snapshot or full-repo install grades "
            "differently from the\n"
            "     registry wheel (klayout-tools#2216): the committed report "
            "is only comparable\n"
            "     when graded with the distribution it was committed from. "
            "Install the pin:\n"
            f"       pip install klayout-tools=={version}"
        )
    return None


def check_toolchain_pin() -> bool:
    """The grading klt must be the pinned released registry wheel."""
    problem = grader_identity_problem()
    if problem is not None:
        fail(problem)
        return False
    version, git_tag = pinned_grader()
    print(f"ok   grader is the pinned released wheel (klt {version}, {git_tag})")
    return True


def load_manifest() -> dict | None:
    try:
        manifest = json.loads(MANIFEST.read_text())
    except (OSError, ValueError) as exc:
        fail(f"{MANIFEST.relative_to(REPO_ROOT)}: unreadable ({exc})")
        return None
    if not isinstance(manifest.get("evidence"), dict):
        fail(f"{MANIFEST.relative_to(REPO_ROOT)}: no evidence map")
        return None
    return manifest


def save_manifest(manifest: dict) -> None:
    """Write ``manifest`` back: the one place a refresh reaches the file."""
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")


def _read_anchored_inventories(root: Path | None = None) -> dict[str, bytes | OSError]:
    """Each anchored inventory's bytes, read once per gate invocation.

    Every inventory ``ANCHORED`` names is judged twice in a run: the generic
    envelope check hashes it against the envelope's and the manifest's pins,
    and check_inventory_members parses it and re-hashes what it lists. Both
    take the same bytes from here (issue #657), so the members that are
    verified are the ones the pinned version of the inventory lists -- read
    twice, an inventory replaced between the reads could pass its pin on the
    committed bytes and have a different member list re-hashed. An inventory
    that cannot be read is kept as its OSError, for each check to report in
    its own words. Nothing is kept between invocations, so an inventory
    replaced since the last run is read anew by the next.
    """
    root = root or REPO_ROOT
    observed: dict[str, bytes | OSError] = {}
    for name in [v[0] for v in ANCHORED.values()]:
        try:
            observed[name] = (root / name).read_bytes()
        except OSError as exc:
            observed[name] = exc
    return observed


def _check_generic_envelope(
    rel: Path,
    envelope: dict,
    manifest_pins: dict[str, str | None],
    inventories: dict[str, bytes | OSError],
    *,
    anchored_inventory: str | None,
) -> bool:
    """One parsed hand-rolled generic envelope's pinned hash matches its source.

    The anchored envelope's identity selects its inventory. Its source must
    name that inventory, and its digest comes from the bytes
    check_inventory_members parses. Other generic envelopes hash their source
    where it lies.
    """
    source = envelope.get("source")
    pinned = (envelope.get("provenance") or {}).get("input", {}).get(
        "content_hash"
    )
    if not source:
        fail(
            f"{rel}: a generic envelope must name the artifact it wraps in "
            '"source", so its freshness can be re-derived'
        )
        return False
    if not pinned:
        fail(
            f"{rel}: no provenance.input.content_hash -- an unpinned generic "
            "envelope's freshness cannot be verified at all"
        )
        return False
    if anchored_inventory is not None:
        if source != anchored_inventory:
            try:
                matches = isinstance(source, str) and (REPO_ROOT / source).samefile(
                    REPO_ROOT / anchored_inventory
                )
            except (OSError, ValueError):
                matches = False
            if not matches:
                fail(
                    f"{rel}: an anchored envelope must name its inventory "
                    f'{anchored_inventory!r} in "source", got {source!r}'
                )
                return False
        observed = inventories[anchored_inventory]
        if isinstance(observed, FileNotFoundError):
            fail(f"{rel}: source {source!r} does not exist")
            return False
        if isinstance(observed, OSError):
            fail(f"{rel}: source {source!r} is unreadable ({observed})")
            return False
        actual = "sha256:" + hashlib.sha256(observed).hexdigest()
    elif not (REPO_ROOT / source).is_file():
        fail(f"{rel}: source {source!r} does not exist")
        return False
    else:
        actual = sha256_file(REPO_ROOT / source)
    if actual != pinned:
        fail(
            f"{rel}: pinned {pinned} but {source} now hashes to {actual}.\n"
            f"     {source} changed since this characterization claim was "
            "made. Re-read it, update the envelope's summary\n"
            "     if the disclosed result moved, then re-pin the hash "
            "(python3 signoff/check.py --regen) and update\n"
            "     signoff/README.md's claimed verdict to match."
        )
        return False
    pin_in_manifest = manifest_pins.get(str(rel))
    if pin_in_manifest is not None and pin_in_manifest != pinned:
        fail(
            f"{rel}: the manifest pins {pin_in_manifest} but the envelope "
            f"records {pinned} -- the citation renders stale_evidence"
        )
        return False
    print(f"ok   {rel}: pinned hash matches {source}")
    return True


def _check_anchored_envelope(
    item_id: str, envelope: dict, envelope_rel: str, manifest: dict
) -> bool:
    """One parsed anchored envelope declares its item and binds its inventory."""
    inventory = ANCHORED[item_id][0]
    ok = True
    bound = ((envelope.get("provenance") or {}).get("input") or {}).get("path")
    bound = bound.get("path") if isinstance(bound, dict) else bound
    if envelope.get("t1_item") != int(item_id.split(".")[0]) or bound != inventory:
        fail(
            f"{envelope_rel}: must declare t1_item {item_id} and bind "
            f"provenance.input.path {inventory!r}"
        )
        ok = False
    if str((manifest["evidence"].get(item_id) or {}).get("file")) != envelope_rel:
        fail(f"signoff/block-manifest.json: item {item_id} must cite {envelope_rel}")
        ok = False
    return ok


def check_evidence_envelopes(
    manifest: dict,
    inventories: dict[str, bytes | OSError] | None = None,
    statement: dict | OSError | ValueError | None = None,
) -> bool:
    """Every generic envelope is fresh and every anchored envelope binds.

    Each envelope is read and parsed once, and both of its checks run on
    that one object: the generic check compares the pinned hash with the
    wrapped artifact and the manifest pin, and the anchored check verifies
    the item number, the inventory binding and the citation path. Reopened
    for the second check, an envelope replaced between the two reads could
    pass both while neither version passed the gate on its own.

    The anchored envelopes are required: each is read whether or not the
    evidence directory has it to discover. An anchored envelope's wrapped
    inventory is judged on ``inventories``, a gate run's one read of each
    (``_read_anchored_inventories``), which check_inventory_members parse
    too; a standalone call reads them itself. Every other generic envelope
    hashes its own source where it lies.

    The item-6 digital statement is discovered here like any other evidence
    JSON, for whether it declares itself generic, and its rows are judged by
    check_item6_binding. ``statement`` is a gate run's one parse of it
    (``_read_item6_statement``), judged by both so the rows held to the rows
    file are the ones this scan looked at; a standalone call reads it itself.
    One that could not be read or parsed is kept as its error, reported here
    in this check's words.
    """
    inventories = inventories if inventories is not None else _read_anchored_inventories()
    ok = True
    # The manifest's pin for a generic citation must equal the wrapped
    # artifact's hash, because that is what the envelope records in
    # provenance.input.content_hash and what the grader compares the
    # manifest pin against.
    manifest_pins: dict[str, str | None] = {}
    for item_id, entry in manifest["evidence"].items():
        if isinstance(entry, dict) and entry.get("file"):
            manifest_pins[str(entry["file"])] = entry.get("content_hash")
    # check_attested and check_item2_digital verify the whole input set and
    # the manifest pin of the envelope `klt signoff --attest` produced.
    attested = {envelope for _, envelope in ATTESTED.values()} | {ITEM2_DIGITAL[1]}
    anchored = {entry[1]: item_id for item_id, entry in ANCHORED.items()}
    paths = {REPO_ROOT / rel for rel in anchored}
    if EVIDENCE_DIR.is_dir():
        paths.update(EVIDENCE_DIR.glob("*.json"))
    if isinstance(statement, dict):
        # A statement captured by the caller is scanned whether or not the
        # directory listing still shows it, so the row check never judges a
        # statement the freshness check skipped.
        paths.add(REPO_ROOT / ITEM6_STATEMENT)
    for path in sorted(paths):
        rel = path.relative_to(REPO_ROOT)
        envelope_rel = str(rel)
        if envelope_rel in attested:
            continue
        if envelope_rel == ITEM6_STATEMENT and statement is not None:
            envelope = statement
        else:
            try:
                envelope = json.loads(path.read_text())
            except (OSError, ValueError) as exc:
                envelope = exc
        if isinstance(envelope, (OSError, ValueError)):
            fail(f"{rel}: unreadable ({envelope})")
            ok = False
            continue
        item_id = anchored.get(envelope_rel)
        if isinstance(envelope, dict) and envelope.get("kind") == "generic":
            inventory = ANCHORED[item_id][0] if item_id is not None else None
            ok = _check_generic_envelope(
                rel, envelope, manifest_pins, inventories, anchored_inventory=inventory
            ) and ok
        if item_id is not None:
            ok = _check_anchored_envelope(item_id, envelope, envelope_rel, manifest) and ok
    return ok


def _members(node):
    """Every {"path", "sha256"} member recorded anywhere in an inventory."""
    if isinstance(node, dict):
        if "path" in node and "sha256" in node:
            yield node
        for value in node.values():
            yield from _members(value)
    elif isinstance(node, list):
        for value in node:
            yield from _members(value)


def check_inventory_members(
    inventories: dict[str, bytes | OSError] | None = None,
    digests: dict[Path, str] | None = None,
) -> bool:
    """Every file an inventory lists still hashes to what it recorded.

    Each inventory arrives as the bytes ``_read_anchored_inventories`` read
    once per gate run -- the bytes the generic envelope check hashed against
    its pins -- and is parsed from them here, so the members re-hashed are
    the ones the pinned inventory lists.

    The item 9 inventory is parsed once, here: its members are re-hashed and
    check_item9_complete proves those same members cover every testbench,
    whether or not a member's hash failed, so a stale member and a missing
    testbench are both reported. The leaf GDS streams are hashed through
    ``digests``, a gate run's shared memo of observed digests: they are the
    layout input of the native analog citations too, so the first check to
    open one records what it read and the other judges that same observation
    against its own recorded hash (issue #663). Every other member is hashed
    here alone. A standalone call reads the inventories and hashes the
    members afresh.
    """
    inventories = inventories if inventories is not None else _read_anchored_inventories()
    digests = digests if digests is not None else {}
    ok = True
    for name, observed in inventories.items():
        if isinstance(observed, OSError):
            fail(f"{name}: unreadable ({observed})")
            ok = False
            continue
        try:
            inventory = json.loads(observed.decode("utf-8"))
        except ValueError as exc:
            fail(f"{name}: unreadable ({exc})")
            ok = False
            continue
        members = list(_members(inventory))
        bad = False
        for member in members:
            member_path = REPO_ROOT / member["path"]
            if not member_path.is_file():
                fail(f"{name}: inventoried file {member['path']} does not exist")
                bad = True
            elif (
                _digest(member_path, digests)
                if member["path"] in ANALOG_LEAF_GDS
                else sha256_file(member_path)
            ) != member["sha256"]:
                fail(
                    f"{name}: inventoried file {member['path']} changed since "
                    "the inventory was taken (stale).\n"
                    "     Re-read the change, then refresh the pins "
                    "(python3 signoff/check.py --regen) and update "
                    "signoff/README.md if a claim moved."
                )
                bad = True
        if bad:
            ok = False
        else:
            print(f"ok   {name}: {len(members)} inventoried files re-hash")
        if name == ANCHORED["9"][0]:
            ok = check_item9_complete(members, REPO_ROOT) and ok
    return ok


def check_attested(
    manifest: dict, digests: dict[Path, str] | None = None
) -> bool:
    """Re-hash item 1's sources, derived files and inventory without running its PDK checks.

    Each inventory is read once: the source and derived-file roles its
    envelope's present checks are held to come off the same bytes whose
    sha256 joins the attested input set, so the roles are judged on the
    inventory the set digest pins. `digests` is a gate run's shared memo of
    observed digests (issue #670): the synthesis netlist is also bound by the
    item 2 attestation and the native digital citations, and each SPICE
    reference netlist by its leaf's LVS reports, so the first check to open
    one records what it read and the rest compare that same observation
    against their own recorded pins. Each attested file is still compared to
    its own present-check hash here, the set digest is still taken over what
    this run observed, and a standalone call observes its own.
    """
    ok = True
    digests = digests if digests is not None else {}
    for key, (inventory_rel, envelope_rel) in ATTESTED.items():
        try:
            inventory_bytes = (REPO_ROOT / inventory_rel).read_bytes()
            inventory = json.loads(inventory_bytes.decode("utf-8"))
            envelope = json.loads((REPO_ROOT / envelope_rel).read_text())
        except (OSError, ValueError) as exc:
            fail(f"{inventory_rel} / {envelope_rel}: unreadable ({exc})")
            ok = False
            continue
        refresh = (
            f"     With klt {pinned_grader_version()} on PATH, re-attest: klt signoff --attest 1 "
            f"--inventory {inventory_rel} -o {envelope_rel}"
        )
        bad = False
        attestation = envelope.get("attestation") or {}
        if (
            envelope.get("kind") != "generic"
            or envelope.get("t1_item") != 1
            or envelope.get("source") != inventory_rel
            or envelope.get("status") != "pass"
            or not attestation.get("check_count")
        ):
            fail(f"{envelope_rel}: not a passing --attest envelope")
            bad = True
        present = [
            c for c in attestation.get("checks", []) if c.get("check") == "present"
        ]
        roles = dict.fromkeys(inventory.get("sources", []), "source")
        roles.update(
            {entry["path"]: "derived" for entry in inventory.get("derived", [])}
        )
        recorded_roles = {c.get("path"): c.get("role") for c in present}
        if recorded_roles != roles or len(present) != len(roles):
            fail(
                f"{envelope_rel}: present checks differ from the files in {inventory_rel}.\n{refresh}"
            )
            bad = True
        member_hashes = {
            inventory_rel: "sha256:" + hashlib.sha256(inventory_bytes).hexdigest()
        }
        recorded = {c.get("path"): c.get("content_hash") for c in present}
        for rel in roles:
            path = REPO_ROOT / rel
            if not path.is_file():
                fail(f"{envelope_rel}: attested file {rel} does not exist")
                bad = True
                continue
            member_hashes[rel] = _digest(path, digests)
            if member_hashes[rel] != recorded.get(rel):
                fail(
                    f"{envelope_rel}: attested file {rel} changed since it was attested.\n{refresh}"
                )
                bad = True
        binding = (envelope.get("provenance") or {}).get("input") or {}
        paths = binding.get("paths")
        if (
            not isinstance(paths, list)
            or len(paths) != len(member_hashes)
            or not all(
                {"path": {"path": rel, "scope": "repo"}, "content_hash": digest}
                in paths
                for rel, digest in member_hashes.items()
            )
        ):
            fail(
                f"{envelope_rel}: provenance.input.paths must bind every file and {inventory_rel}.\n{refresh}"
            )
            bad = True
        pin = _set_digest(member_hashes)
        citation = manifest["evidence"].get(key)
        if (
            binding.get("content_hash") != pin
            or not isinstance(citation, dict)
            or citation.get("file") != envelope_rel
            or citation.get("content_hash") != pin
        ):
            fail(
                f"{key}: {envelope_rel} and its manifest citation must pin the attested input set ({pin})."
            )
            bad = True
        for check in attestation.get("checks", []):
            if check.get("check") == "command" and not check.get("passed"):
                fail(f"{envelope_rel}: freshness command {check.get('argv')} failed")
                bad = True
        if not bad:
            print(f"ok   {envelope_rel}: {len(present)} attested files re-hash")
        ok = ok and not bad
    return ok


# Native-envelope citations (klt drc / lvs / erc output) for the analog
# partition: manifest key -> what the cited envelope kind must record. Each
# key cites one envelope per analog leaf (the leaves are the partition), taken
# from that leaf's latest flow/analog-layout-<leaf>/artifacts/<record>/.
# Item 11 cites the leaf's ERC supply report AND its LVS report.
NATIVE_LEAVES = (
    "differential_driver",
    "differential_receiver",
    "dplus_pullup",
    "se_receiver_dm",
    "se_receiver_dp",
)
LVS_ENGINES = {"lvs-report.json": "klayout-runset", "lvs-curated-report.json": "klayout"}
ERC_DECK = {
    "name": "sky130",
    "content_hash": "sha256:325e3e3961a67f0ea98be5aa5157fff686d63cad5943c2c18bcc8ac5d0f2f1fc",
}

NATIVE_ROLES = {
    "drc-report.json": "drc",
    "erc-supply-report.json": "erc",
    **dict.fromkeys(LVS_ENGINES, "lvs"),
}
NATIVE_CITATIONS = {
    "3.analog": {"drc"},
    "4.analog": {"lvs"},
    "11.analog": {"erc", "lvs"},
}
# The five committed leaf GDS streams: members of the item 2 analog inventory
# and the layout input of every native report of their leaf. Within one gate
# invocation both checks share one observed digest of each (issue #663).
ANALOG_LEAF_GDS = frozenset(
    f"layout/analog/{leaf}/{leaf}.gds" for leaf in NATIVE_LEAVES
)


def _repo_rel(path: str | dict) -> str | None:
    """Repo-relative form of a path a native envelope recorded.

    Curated LVS records a scoped path. Older envelopes and runset LVS can
    record the producer's absolute path, with a stable layout/ or design/ suffix.
    """
    if isinstance(path, dict):
        if path.get("scope") != "repo":
            return None
        path = path.get("path")
    if not isinstance(path, str) or not path or ".." in Path(path).parts:
        return None
    if not Path(path).is_absolute():
        return path
    match = re.search(r"/((?:layout|design)/.+)$", path)
    return match.group(1) if match else None


def _native_inputs(envelope: dict, name: str) -> list[tuple[str, str | None, str]]:
    """(repo path, hash the envelope recorded, role) of each input artifact."""
    prov_hash = ((envelope.get("provenance") or {}).get("input") or {}).get(
        "content_hash"
    )
    if name in LVS_ENGINES:
        env = envelope.get("environment") or {}
        return [
            (
                _repo_rel(envelope.get("layout", "")) or "",
                "sha256:" + str(env.get("layout_sha256")),
                "layout",
            ),
            (
                _repo_rel(envelope.get("reference", "")) or "",
                "sha256:" + str(env.get("reference_sha256")),
                "reference netlist",
            ),
        ]
    layout = envelope.get("file") or {}
    if name == "erc-supply-report.json":
        spec_hash = ((envelope.get("provenance") or {}).get("spec") or {}).get(
            "content_hash"
        )
        return [
            (_repo_rel(layout) or "", prov_hash, "layout"),
            (_repo_rel(envelope.get("spec") or "") or "", spec_hash, "supply spec"),
        ]
    return [(_repo_rel(layout) or "", prov_hash, "layout")]


def _native_citations(key: str, cited: list) -> list[dict]:
    """Unpack item 11's per-leaf pairs before the per-envelope role and pin checks."""
    if key != "11.analog":
        if not all(isinstance(cite, dict) for cite in cited):
            raise ValueError(f"{key}: expected a flat list of envelopes")
        return cited

    parts = []
    for pair in cited:
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or not all(isinstance(c, dict) for c in pair)
        ):
            raise ValueError(f"{key}: expected an ERC/LVS pair for each leaf")
        records = {Path(str(cite.get("file", ""))).parent for cite in pair}
        if len(records) != 1:
            raise ValueError(
                f"{key}: the ERC and LVS reports in a pair must come from the same leaf record"
            )
        parts.extend(pair)
    return parts


def _verify_native_report(
    rel: str, leaf: str, name: str, digests: dict[Path, str]
) -> tuple[bool, str | None] | None:
    """Open one cited envelope, check what it records and re-hash its inputs.

    Returns (clean, pinned), `pinned` being the input content hash the envelope
    records for each citing item to compare its own pin against, or None when
    the envelope could not be read (already reported). Items 4 and 11 cite each
    leaf's one LVS report: a caller verifies a report path once per run and
    reuses the result for its other citation, so the two citations cannot see
    different versions of it and a stale input is one finding. `digests` is the
    run's observed sha256 of each shared input: the DRC, LVS and ERC reports of
    a leaf share one read of the stream, and an LVS reference netlist shares
    the read item 1's attestation took of it (issue #670), each still comparing
    its own recorded hash to it. A supply spec is hashed per report.
    """
    try:
        envelope = json.loads((REPO_ROOT / rel).read_text())
    except (OSError, ValueError) as exc:
        fail(f"{rel}: unreadable ({exc})")
        return None
    clean = True
    if name in LVS_ENGINES and envelope.get("engine") != LVS_ENGINES[name]:
        fail(f"{rel}: expected LVS engine {LVS_ENGINES[name]}")
        clean = False
    if name == "erc-supply-report.json":
        deck = (envelope.get("provenance") or {}).get("deck")
        if not isinstance(deck, dict) or {k: deck.get(k) for k in ERC_DECK} != ERC_DECK:
            fail(
                f"{rel}: provenance.deck is {deck!r}, not the pinned SKY130 "
                f"deck {ERC_DECK!r}; its isolation verdict earns no credit"
            )
            clean = False
    for src, recorded, role in _native_inputs(envelope, name):
        src_path = REPO_ROOT / src
        leaf_gds = role == "layout" and src == f"layout/analog/{leaf}/{leaf}.gds"
        shared = leaf_gds or role == "reference netlist"
        if role == "layout" and not leaf_gds:
            fail(f"{rel}: expected the committed layout of {leaf}, got {src!r}")
            clean = False
        if role == "supply spec" and src != f"layout/analog/{leaf}/erc-supply-spec.json":
            fail(f"{rel}: expected the committed supply spec of {leaf}, got {src!r}")
            clean = False
        if not src or not src_path.is_file():
            fail(f"{rel}: {role} {src!r} does not exist")
            clean = False
        elif (_digest(src_path, digests) if shared else sha256_file(src_path)) != recorded:
            fail(
                f"{rel}: its {role} {src} changed since the envelope was "
                f"produced (recorded {recorded}); the citation is stale.\n"
                "     Re-run the leaf's checks and commit a new flow/ record "
                "(records are append-only), then cite it."
            )
            clean = False
    return clean, ((envelope.get("provenance") or {}).get("input") or {}).get("content_hash")


def _latest_leaf_record(leaf: str, latest: dict[str, str | None]) -> str | None:
    """The greatest `2*.md` stem under a leaf's records dir, listed once per run.

    ``latest`` is one invocation's memo of each analog leaf's current record
    (issue #662): items 3, 4 and 11 all cite every leaf, so the first validated
    citation of a leaf lists its records and every citation of that leaf is
    compared against the same observation. A leaf with no record is memoized
    as None like any other result. The filename glob and lexical order still
    decide which record is current; nothing is kept between invocations, so a
    record minted since the last run is seen by the next.
    """
    if leaf not in latest:
        latest[leaf] = max(
            (p.stem for p in (REPO_ROOT / f"flow/analog-layout-{leaf}/records").glob("2*.md")),
            default=None,
        )
    return latest[leaf]


def check_native_citations(manifest: dict, digests: dict[Path, str] | None = None) -> bool:
    """Every cited native envelope's input artifacts still hash as recorded.

    `klt signoff` (through 0.8.0) compares the manifest pin to the envelope's
    own recorded hash and never opens the layout or reference netlist behind a
    native envelope, so this re-hashes them: the leaf GDS (all three envelope
    kinds) and the LVS reference netlist. It also requires the citation to name
    each analog leaf exactly once, for the leaf's latest record. Items 4 and 11
    cite each leaf's one LVS report: each report path is opened and verified
    once per run (`_verify_native_report`), its failure fails every item that
    cites it, and each citation compares its own pin to the one hash recorded.
    Each leaf GDS is hashed once per run and its digest shared by the DRC, LVS
    and ERC reports of that leaf and the item 2 analog inventory, so they
    all judge one version of the stream (issue #663). Each LVS report also
    shares its reference netlist digest with item 1's attestation (issue #670).
    Each leaf's latest record is likewise listed once per run
    (`_latest_leaf_record`) and shared by every citation of the leaf, so items
    3, 4 and 11 all judge the same record current. A standalone call reads
    the streams and reference netlists and lists the records afresh.
    """
    ok = True
    selected_lvs = {"4.analog": set(), "11.analog": set()}
    reports: dict[str, tuple[bool, str | None] | None] = {}
    digests = digests if digests is not None else {}
    latest: dict[str, str | None] = {}
    for key, required in NATIVE_CITATIONS.items():
        cited = manifest["evidence"].get(key)
        if not isinstance(cited, list):
            fail(f"signoff/block-manifest.json: {key} must cite a list of envelopes")
            ok = False
            continue
        try:
            cited = _native_citations(key, cited)
        except ValueError as exc:
            fail(str(exc))
            ok = False
            continue
        by_leaf: dict[str, set[str]] = {leaf: set() for leaf in NATIVE_LEAVES}
        bad = False
        for cite in cited:
            rel = str(cite.get("file", ""))
            match = re.fullmatch(
                r"flow/analog-layout-([a-z_]+)/artifacts/([^/]+)/([^/]+)", rel
            )
            if not match or match[1] not in by_leaf or NATIVE_ROLES.get(match[3]) not in required:
                fail(f"{key}: {rel!r} is not a cited leaf envelope of {sorted(required)}")
                bad = True
                continue
            leaf, record, name = match.groups()
            role = NATIVE_ROLES[name]
            if role in by_leaf[leaf]:
                fail(f"{key}: leaf {leaf} cites more than one {role} report")
                bad = True
            by_leaf[leaf].add(role)
            if role == "lvs":
                selected_lvs[key].add(rel)
            current = _latest_leaf_record(leaf, latest)
            if record != current:
                fail(
                    f"{key}: {rel} is not the latest record of {leaf} "
                    f"({[] if current is None else [current]})"
                )
                bad = True
            if rel not in reports:
                reports[rel] = _verify_native_report(rel, leaf, name, digests)
            result = reports[rel]
            if result is None:
                bad = True
                continue
            clean, pinned = result
            if not clean:
                bad = True
            if cite.get("content_hash") != pinned:
                fail(f"{key}: manifest pins {cite.get('content_hash')} but {rel} records {pinned}")
                bad = True
        for leaf, got in by_leaf.items():
            if got != required:
                fail(f"{key}: leaf {leaf} cites {sorted(got)}, wants {sorted(required)}")
                bad = True
        if not bad:
            print(f"ok   {key}: {len(cited)} native envelopes re-hash their inputs")
        ok = ok and not bad
    if selected_lvs["4.analog"] != selected_lvs["11.analog"]:
        different = sorted(selected_lvs["4.analog"] ^ selected_lvs["11.analog"])
        fail(f"4.analog and 11.analog must cite the same LVS report for each leaf: {different}")
        ok = False
    return ok


def expected_item9_files(root: Path) -> set[str]:
    """Every testbench file the item 9 claim says the inventory lists."""
    found = set()
    for pattern in ("verification/test_*.py", "verification/request-*.json"):
        found.update(str(p.relative_to(root)) for p in root.glob(pattern))
    for path in root.glob("sim/*/testbench/*"):
        if path.is_file():
            found.add(str(path.relative_to(root)))
    return found


def check_item9_complete(members: list[dict], root: Path | None = None) -> bool:
    """Item 9 claims *every* suite is inventoried: a new one must fail the gate.

    ``members`` are the item 9 inventory's entries as check_inventory_members
    parsed and re-hashed them -- the one read of that file -- so the list
    proven complete is the list whose hashes were checked.
    """
    root = root or REPO_ROOT
    name = ANCHORED["9"][0]
    listed = {member["path"] for member in members}
    missing = sorted(expected_item9_files(root) - listed)
    for path in missing:
        fail(
            f"{name}: {path} is a testbench file but is not inventoried.\n"
            "     Add it to the inventory (with its cold-start invocation), then "
            "refresh the pins (python3 signoff/check.py --regen)."
        )
    if not missing:
        print(f"ok   {name}: every verification/ and sim/*/testbench/ file is inventoried")
    return not missing


def _record_meta(path: Path) -> dict:
    """The JSON block of a flow record's `<!-- record-meta ... -->` header."""
    text = path.read_text(encoding="utf-8")
    start = text.index("<!-- record-meta") + len("<!-- record-meta")
    return json.loads(text[start : text.index("-->", start)])


def _set_digest(members: dict[str, str]) -> str:
    """The pin `klt signoff` takes for a repo-local input set.

    klt hashes the UTF-8 sha256sum lines in path order. Both callers build
    their set and take the pin from here: check_attested for item 1 (the
    inventory, each source and each derived file) and check_item2_digital for
    item 2 (the stream and its declared inputs).
    """
    lines = "".join(
        f"{digest.removeprefix('sha256:')}  {rel}\n"
        for rel, digest in sorted(members.items())
    )
    return "sha256:" + hashlib.sha256(lines.encode()).hexdigest()


def _digest(path: Path, digests: dict[Path, str]) -> str:
    """`sha256_file(path)` as observed once per gate run.

    ``digests`` is one invocation's memo of the files more than one re-hash
    check opens. The committed artifacts the digital checks bind (issue #639)
    -- the routed GDS, the as-built netlist and the synthesis netlist are
    each bound by more than one of item 2, the native digital citations and
    item 7 -- and the specification sources the rows files record (issue
    #648), which the item-6 digital, item-6 analog and item-5 analog row
    checks each compare against their own recorded pin. Item 1 also attests
    the synthesis netlist and each SPICE reference netlist used by its leaf's
    native LVS report (issue #670). The five analog leaf GDS streams
    (issues #644, #663) are members of the item 2 analog inventory
    and the layout input of each leaf's DRC, LVS and ERC reports, all of which
    compare their own recorded hash to the one observation. The first check
    to open a path records what it read and the rest compare that same
    observation against their own recorded pins, so a file edited between
    two checks cannot be judged as two versions in one run. Only the digest
    is shared; every pin comparison and diagnostic stays with its caller.
    """
    if path not in digests:
        digests[path] = sha256_file(path)
    return digests[path]


def check_item2_digital(
    manifest: dict,
    root: Path | None = None,
    records: dict[str, tuple[str, dict]] | None = None,
    digests: dict[Path, str] | None = None,
    wrote: dict[str, str | None] | ValueError | None = None,
) -> bool:
    """The item-2 digital stream attestation still binds the tree.

    The cited envelope is produced by `klt signoff --attest 2 --input
    layout/usb_utmi_top.gds` with the flow's inputs declared: it binds the
    stream and every declared input (the gate-level netlist and the P&R
    request) by hash under one set digest, and claims a regeneration. The
    driver's source is not bound: editing it owes no re-run (issue #964).
    This re-hashes every bound member against what the envelope recorded and
    requires the set digest to be what both the envelope and the manifest pin
    -- the grader-free form of what `klt signoff` re-hashes at grading time.

    Two bindings the grader cannot make are checked here. The claim's
    `generator` must name a bound input and be the committed command
    (`ITEM2_DIGITAL_GENERATOR`). And the
    stream must be the one the latest physical record of the layout-of-record corner
    wrote (`provenance.artifacts`): the flow record is the append-only
    evidence of the producing run, so a re-run that minted a new record and
    replaced layout/usb_utmi_top.gds fails here until the stream is
    re-attested from a fresh regeneration. `records` is a gate run's shared
    `_latest_digital_records` scan; a standalone call scans `root` itself.
    `digests` is a gate run's shared memo of artifact digests; a standalone
    call observes its own. `wrote` is the same run's one projection of that
    scan's physical record (``_physical_artifacts``); a standalone call
    projects the record itself.
    """
    root = root or REPO_ROOT
    records = records if records is not None else _latest_digital_records(root)
    digests = digests if digests is not None else {}
    wrote = wrote if wrote is not None else _physical_artifacts(records)
    inventory_rel, envelope_rel = ITEM2_DIGITAL
    refresh = (
        f"     With klt {pinned_grader_version()} on PATH, re-attest after re-running "
        f"the generator (signoff/README.md, \"Refresh the item 2 digital attestation\"):\n"
        f"       klt signoff --attest 2 --input {ITEM2_DIGITAL_STREAM} "
        f"--inventory {inventory_rel} --generator <command> "
        "--regenerated-hash <set digest> -o " + envelope_rel
    )
    try:
        envelope = json.loads((root / envelope_rel).read_text())
    except (OSError, ValueError) as exc:
        fail(f"{envelope_rel}: unreadable ({exc})")
        return False
    provenance = envelope.get("provenance") or {}
    binding = provenance.get("input") or {}
    attestation = envelope.get("attestation") or {}
    claim = provenance.get("regeneration") or {}
    members = binding.get("paths")
    generator = claim.get("generator")
    bad = False
    if (
        envelope.get("kind") != "generic"
        or envelope.get("t1_item") != 2
        or envelope.get("status") != "pass"
        or envelope.get("source") != ITEM2_DIGITAL_STREAM
        or attestation.get("producer") != "klt signoff --attest"
        or not attestation.get("check_count")
        or not isinstance(members, list)
        or not members
        or not isinstance(binding.get("content_hash"), str)
    ):
        fail(f"{envelope_rel}: not a passing item-2 stream attestation\n{refresh}")
        return False
    for check in attestation.get("checks", []):
        if not check.get("passed"):
            fail(f"{envelope_rel}: attestation check {check.get('check')} did not pass")
            bad = True
    bound: dict[str, str] = {}
    streams: list[str] = []
    for member in members:
        rel = _repo_rel(member.get("path"))
        path = root / rel if rel else None
        if path is None or not path.is_file():
            fail(f"{envelope_rel}: bound input {member.get('path')!r} does not exist")
            bad = True
            continue
        actual = _digest(path, digests)
        bound[rel] = actual
        if actual != member.get("content_hash"):
            fail(
                f"{envelope_rel}: bound input {rel} changed since the stream was "
                f"attested (recorded {member.get('content_hash')}).\n{refresh}"
            )
            bad = True
        if member.get("role") == "stream":
            streams.append(rel)
    pin = _set_digest(bound)
    citation = manifest["evidence"].get(ITEM2_DIGITAL_KEY)
    if (
        binding.get("content_hash") != pin
        or not isinstance(citation, dict)
        or citation.get("file") != envelope_rel
        or citation.get("content_hash") != pin
    ):
        fail(
            f"{ITEM2_DIGITAL_KEY}: {envelope_rel} and its manifest citation must pin "
            f"the attested input set ({pin}).\n{refresh}"
        )
        bad = True
    if streams != [ITEM2_DIGITAL_STREAM]:
        fail(
            f"{envelope_rel}: must bind exactly one stream, "
            f"{ITEM2_DIGITAL_STREAM} (got {streams})"
        )
        bad = True
    pinned_inventory = attestation.get("inventory") or {}
    inventory_path = root / (_repo_rel(pinned_inventory.get("path")) or "")
    if (
        _repo_rel(pinned_inventory.get("path")) != inventory_rel
        or not inventory_path.is_file()
        or sha256_file(inventory_path) != pinned_inventory.get("content_hash")
    ):
        fail(f"{envelope_rel}: must bind {inventory_rel} at its current hash.\n{refresh}")
        bad = True
    if not isinstance(generator, str) or not generator.strip():
        fail(f"{envelope_rel}: carries no regeneration claim.\n{refresh}")
        bad = True
    elif not any(rel in generator for rel in bound if rel != ITEM2_DIGITAL_STREAM):
        fail(
            f"{envelope_rel}: the regeneration claim names no bound input -- the "
            f"generator {generator!r} does not say what the stream is built from"
        )
        bad = True
    elif generator != ITEM2_DIGITAL_GENERATOR:
        fail(
            f"{envelope_rel}: the regeneration claim {generator!r} is not the "
            f"committed command {ITEM2_DIGITAL_GENERATOR!r}"
        )
        bad = True
    if claim and claim.get("regenerated_hash") != binding.get("content_hash"):
        # What the grader renders stale_artifact: the claimed regeneration is
        # not the bytes the envelope binds.
        fail(
            f"{envelope_rel}: the regeneration claim hashes to "
            f"{claim.get('regenerated_hash')} but the bound set is "
            f"{binding.get('content_hash')}: the stream is not what the re-run "
            "produced. Regenerate, commit, then re-attest."
        )
        bad = True
    stream_hash = bound.get(ITEM2_DIGITAL_STREAM)
    found = records.get(ITEM2_RECORD_KIND)
    if found is None:
        fail(
            f"{envelope_rel}: no {ITEM2_RECORD_KIND} record of "
            f"{ITEM2_LAYOUT_OF_RECORD_CORNER} under {ITEM2_RECORDS} names a producing run"
        )
        bad = True
    else:
        latest, _meta = found
        if isinstance(wrote, ValueError):
            fail(f"{envelope_rel}: {wrote}")
            bad = True
        elif wrote.get(ITEM2_DIGITAL_STREAM) != stream_hash:
            fail(
                f"{envelope_rel}: {ITEM2_DIGITAL_STREAM} is not the stream "
                f"{latest} wrote (recorded {wrote.get(ITEM2_DIGITAL_STREAM)}). "
                "A new run replaces the stream; re-attest from a fresh regeneration."
            )
            bad = True
    if not bad:
        print(
            f"ok   {envelope_rel}: {len(bound)} attested inputs re-hash; the stream "
            f"is {latest}'s and regenerates by {generator}"
        )
    return not bad

# Digital physical citations (items 3, 4, 11; issue #118). Each cites the real
# usb_utmi_top flow's own native envelope, from the latest `physical` record of
# the layout-of-record corner (DRC, LVS, ERC and the routed stream are
# corner-independent; the record names the run that wrote them). The grader reads these envelopes'
# recorded hashes but opens none of the artifacts behind them (`input_verified`
# is null for drc/lvs), so check_digital_native re-hashes each committed input.
DIGITAL_DIR = "flow/utmi-top/artifacts"
DIGITAL_STREAM = ITEM2_DIGITAL_STREAM
DIGITAL_EXTRACTED = "layout/usb_utmi_top.extracted.spice"
DIGITAL_ASBUILT = "layout/usb_utmi_top.asbuilt.v"
DIGITAL_NETLIST = "design/netlist/usb_utmi_top.v"
DIGITAL_ERC = "layout/erc-supply-report-usb_utmi_top.json"
DIGITAL_KINDS = {
    "drc": "drc-report.json",
    "lvs": "lvs-report.json",
    "par": "place-and-route-report.json",
}
DIGITAL_CITATIONS = {
    "3.digital": ("drc",),
    "4.digital": ("lvs",),
    "11.digital": ("erc", "lvs", "par"),
}


def _digital_recorded_inputs(kind: str, envelope: dict) -> list[tuple[str, str | None]]:
    """(committed repo path, hash the envelope recorded) for each input artifact."""
    pinned = ((envelope.get("provenance") or {}).get("input") or {}).get("content_hash")
    if kind in ("drc", "erc"):
        return [(DIGITAL_STREAM, pinned)]
    if kind == "par":
        return [(DIGITAL_NETLIST, pinned)]
    env = envelope.get("environment") or {}
    return [
        (DIGITAL_EXTRACTED, "sha256:" + str(env.get("layout_sha256"))),
        (DIGITAL_ASBUILT, "sha256:" + str(env.get("reference_sha256"))),
    ]


def _cited_files(cited) -> list[str]:
    """Every `file` named by a manifest entry (object, list, or item 11's nested lists)."""
    if isinstance(cited, dict):
        return [str(cited.get("file", ""))]
    if isinstance(cited, list):
        return [f for part in cited for f in _cited_files(part)]
    return []


def check_digital_native(
    manifest: dict,
    root: Path | None = None,
    records: dict[str, tuple[str, dict]] | None = None,
    digests: dict[Path, str] | None = None,
    wrote: dict[str, str | None] | ValueError | None = None,
) -> bool:
    """The digital item 3, 4 and 11 citations still bind the committed tree.

    Each cited envelope must be the real top's own (never the stub's, never an
    analog leaf's), must come from the latest `physical` record of the
    layout-of-record corner, must be byte-identical to the artifact that record lists, and the
    committed layout/netlist artifacts it was computed from must still hash as
    it recorded -- matching manifest and envelope hashes alone prove nothing
    about the artifact behind them. Items 4 and 11 must cite one LVS report;
    each cited envelope kind is verified once however many rows cite it. The
    envelope is read into one buffer: its digest is compared to the record's
    and the JSON every citation's pin is compared to is decoded off the same
    bytes. Item 5 (digital) may be cited only when the record's corner set is
    eligible. `records` is a gate run's shared `_latest_digital_records` scan;
    a standalone call scans `root` itself. `digests` is a gate run's shared
    memo of artifact digests; a standalone call observes its own. `wrote` is
    the same run's one projection of that scan's physical record
    (``_physical_artifacts``); a standalone call projects the record itself.
    """
    root = root or REPO_ROOT
    records = records if records is not None else _latest_digital_records(root)
    digests = digests if digests is not None else {}
    wrote = wrote if wrote is not None else _physical_artifacts(records)
    evidence = manifest["evidence"]
    bad = False
    found = records.get(ITEM2_RECORD_KIND)
    if found is None:
        fail(
            f"digital citations: no {ITEM2_RECORD_KIND} record of "
            f"{ITEM2_LAYOUT_OF_RECORD_CORNER} under {ITEM2_RECORDS}"
        )
        return False
    if isinstance(wrote, ValueError):
        fail(f"digital citations: {wrote}")
        return False
    latest, meta = found
    expected = {kind: f"{DIGITAL_DIR}/{latest}/{name}" for kind, name in DIGITAL_KINDS.items()}
    expected["erc"] = DIGITAL_ERC
    citations: dict[str, list[tuple[str, dict]]] = {}
    for key, kinds in DIGITAL_CITATIONS.items():
        cited = evidence.get(key)
        if isinstance(cited, dict):
            cited = [cited]
        if (
            not isinstance(cited, list)
            or len(cited) != len(kinds)
            or not all(isinstance(c, dict) for c in cited)
        ):
            fail(f"{key}: must cite exactly the {len(kinds)} native envelope(s) {list(kinds)}")
            bad = True
            continue
        by_file = {c.get("file"): c for c in cited}
        for kind in kinds:
            rel = expected[kind]
            cite = by_file.get(rel)
            if cite is None:
                fail(
                    f"{key}: must cite {rel} (the {kind} envelope of the latest "
                    f"{ITEM2_LAYOUT_OF_RECORD_CORNER} physical record {latest}); cited {sorted(map(str, by_file))}"
                )
                bad = True
                continue
            citations.setdefault(kind, []).append((key, cite))
    for kind, cites in citations.items():
        rel = expected[kind]
        try:
            data = (root / rel).read_bytes()
        except OSError as exc:
            fail(f"{rel}: unreadable ({exc})")
            bad = True
            continue
        if wrote.get(rel) != "sha256:" + hashlib.sha256(data).hexdigest():
            fail(
                f"{rel} is not the envelope {latest} wrote (record lists "
                f"{wrote.get(rel)}); cite the latest record's own output"
            )
            bad = True
            continue
        try:
            envelope = json.loads(data.decode("utf-8"))
        except ValueError as exc:
            fail(f"{rel}: unreadable ({exc})")
            bad = True
            continue
        pinned = ((envelope.get("provenance") or {}).get("input") or {}).get("content_hash")
        for key, cite in cites:
            if cite.get("content_hash") != pinned:
                fail(f"{key}: manifest pins {cite.get('content_hash')} but {rel} records {pinned}")
                bad = True
        for src, want in _digital_recorded_inputs(kind, envelope):
            src_path = root / src
            if not src_path.is_file():
                fail(f"{rel}: input {src} does not exist")
                bad = True
            elif _digest(src_path, digests) != want:
                fail(
                    f"{rel}: its input {src} changed since the envelope was produced "
                    f"(recorded {want}); the citation is stale.\n"
                    "     Re-run flow/run_physical_utmi_top.py (records are append-only), "
                    "then cite the new run."
                )
                bad = True
    for key, cited in evidence.items():
        files = _cited_files(cited)
        if key.endswith(".digital") and any("analog-layout-" in f or "utmi_stub" in f for f in files):
            fail(f"{key}: cites an analog leaf or stub artifact; digital rows cite the real top only")
            bad = True
        if key.endswith(".analog") and any(f.startswith("flow/utmi-top/") for f in files):
            fail(f"{key}: cites a digital-partition artifact")
            bad = True
    coverage = (meta.get("timing") or {}).get("coverage") or {}
    if "5.digital" in evidence and coverage.get("item_5_eligible") is not True:
        fail(
            f"5.digital: cited, but {latest} reports timing.coverage.item_5_eligible != true "
            "(constraint completeness and every corner's timing must hold); leave it uncited"
        )
        bad = True
    if not bad:
        print(f"ok   digital items 3, 4, 11: {latest}'s envelopes re-hash their layout and netlist inputs")
    return not bad


# Item 7 (digital; issue #209): the SDF-annotated post-layout regression of the
# real top. The cited envelope is the `klt functional-verification` report the
# latest `postlayout-verification` record of the nominal corner names as its
# cited run (flow/postlayout_verify_utmi_top.py). The grader reads
# `status`, the counts and `environment.sdf.annotated` and compares the
# manifest pin to the envelope's recorded `provenance.input.content_hash` (the
# design-sources digest); it opens none of the files behind the report, so
# check_item7_digital re-hashes the chain offline: the netlist the report
# simulated must be the committed as-built netlist, the SDF it annotated must
# be the committed SDF, and that SDF must be the one the record's `klt sta`
# envelope hashed from the committed SPEF, itself extracted from the committed
# GDS and read against the committed DEF. Every link is bound to the layout
# the latest `physical` record wrote, so a re-run of the physical flow fails
# item 7 until the post-layout regression is re-run.
ITEM7_DIGITAL_KEY = "7.digital"
ITEM7_RECORDS = ITEM2_RECORDS
# The post-layout record keeps the nominal corner: it is the SDF delay corner
# (decision record 0017, Decision 3). The `physical` record it must agree with
# is the layout-of-record corner's.
ITEM7_NOMINAL_CORNER = "tt_025C_1v80"
ITEM7_RECORD_KIND = "postlayout-verification"
ITEM7_ENVELOPE = "functional-verification-report.json"
ITEM7_FULL_SUITE_ENVELOPE = "functional-verification-full-suite-report.json"
ITEM7_STA_ENVELOPE = "sta-sdf-report.json"
ITEM7_EXTRACT_ENVELOPE = "extract-parasitics-report.json"
ITEM7_DEF = "layout/usb_utmi_top.def"
ITEM7_SDF = "layout/usb_utmi_top.sdf"
ITEM7_SPEF = "layout/usb_utmi_top.spef"


def _latest_digital_records(root: Path) -> dict[str, tuple[str, dict]]:
    """The latest standing record of each kind under flow/utmi-top/records.

    A candidate is a file whose stem ends in one of the two scanned corners;
    no other file is opened. One scan reads every candidate's metadata once and keys the result by
    `record_kind`, so the digital checks of one gate run share a single
    selection (issue #624). Two corners are scanned, for the two jobs decision
    record 0017 separates: the `physical` record is the layout-of-record
    corner's (the run that wrote the committed stream); the `synthesis-only`
    and `postlayout-verification` records are the nominal corner's (the
    synthesis and the SDF delay corner). Per kind the record with the greatest
    filename stem wins, whatever order the glob yields. A record whose
    metadata cannot be read or parsed is skipped, and one of another corner,
    of no string kind, or of a kind that is not its corner's to supply, is
    ignored -- never selected for any consumer.
    """
    wanted = {
        ITEM2_RECORD_KIND: ITEM2_LAYOUT_OF_RECORD_CORNER,
        "synthesis-only": ITEM7_NOMINAL_CORNER,
        ITEM7_RECORD_KIND: ITEM7_NOMINAL_CORNER,
    }
    suffixes = tuple({f"-{corner}" for corner in wanted.values()})
    latest: dict[str, tuple[str, dict]] = {}
    for path in (root / ITEM7_RECORDS).glob("*.md"):
        if not path.stem.endswith(suffixes):
            continue
        try:
            meta = _record_meta(path)
        except (OSError, ValueError):
            continue
        kind = meta.get("record_kind")
        if not isinstance(kind, str) or wanted.get(kind) != meta.get("corner"):
            continue
        if not path.stem.endswith(f"-{meta['corner']}"):
            continue
        found = latest.get(kind)
        if found is None or path.stem > found[0]:
            latest[kind] = (path.stem, meta)
    return latest

def _physical_artifacts(
    records: dict[str, tuple[str, dict]],
) -> dict[str, str | None] | ValueError | None:
    """The latest physical record's `provenance.artifacts` by exact path, projected once per gate run.

    Item 2, the native digital citations and item 7 each bind to the run the
    latest `physical` record of the layout-of-record corner names, and each compares
    a committed file against the digest that record lists for its exact path
    (issue #762). One traversal of the artifact list builds the lookup all
    three consult, so the record's rows are read by one rule: the key is the
    row's `path` as written, and a path listed twice keeps the digest of its
    last row. A row that is not an object carries no path to key, so the
    record cannot be read for any file the run wrote, and a row whose `path`
    is present but not a string (an array or object cannot key a lookup)
    fails the same way, naming the field: the lookup is then the
    diagnostic that says so, kept as the error for each check to report in
    its own words rather than an exception out of the gate. None when the
    scan selected no physical record; each check keeps its own
    missing-record diagnostic. Item 7's own reports are selected from the
    post-layout record by suffix and first match (``_item7_artifact``),
    not through this lookup. Nothing is kept between invocations, so a
    record replaced since the last run is projected anew by the next.
    """
    found = records.get(ITEM2_RECORD_KIND)
    if found is None:
        return None
    latest, meta = found
    wrote: dict[str, str | None] = {}
    for index, entry in enumerate((meta.get("provenance") or {}).get("artifacts") or []):
        if not isinstance(entry, dict):
            return ValueError(
                f"{ITEM2_RECORD_KIND} record {latest}: provenance.artifacts[{index}] "
                f"is not an object ({entry!r})"
            )
        path = entry.get("path")
        if path is not None and not isinstance(path, str):
            return ValueError(
                f"{ITEM2_RECORD_KIND} record {latest}: provenance.artifacts[{index}].path "
                f"is not a string ({path!r})"
            )
        wrote[path] = entry.get("content_hash")
    return wrote


def _item7_artifact(meta: dict, name: str, bad: list) -> dict | None:
    """The first row of a record's provenance.artifacts whose path ends in `name`, or None.

    One traversal selects the row, and the caller takes the path and the
    recorded digest from that same row (issue #750): a non-object row met
    before the match fails the record with a diagnostic rather than being
    stepped over for a second lookup to trip on, and a record that lists no
    `name` fails the same way.
    """
    for index, entry in enumerate((meta.get("provenance") or {}).get("artifacts") or []):
        if not isinstance(entry, dict):
            bad.append(f"provenance.artifacts[{index}] is not an object ({entry!r}) and precedes the {name} row")
            return None
        if str(entry.get("path", "")).endswith("/" + name):
            return entry
    bad.append(f"the record lists no {name} in provenance.artifacts")
    return None


def _item7_envelope(
    root: Path, meta: dict, name: str, bad: list, *, cited_path: str | None = None
) -> tuple[dict, str] | None:
    """Load a committed envelope the record lists, verified byte-identical to its listing.

    The first artifact row for `name` supplies the expected digest and must
    name the cited path when one is provided. Hash and decode the same bytes
    so the caller receives both the verified envelope and its file digest.
    """
    row = _item7_artifact(meta, name, bad)
    if row is None:
        return None
    rel = row["path"] if cited_path is None else cited_path
    if row["path"] != rel:
        bad.append(f"the record lists {row['path']} but the manifest cites {rel}")
        return None
    path = root / rel
    if not path.is_file():
        bad.append(f"{rel} is missing")
        return None
    recorded = row.get("content_hash")
    try:
        data = path.read_bytes()
    except OSError as exc:
        bad.append(f"{rel}: unreadable ({exc})")
        return None
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    if recorded != digest:
        bad.append(f"{rel} is not the envelope the record lists ({recorded}); recorded results are append-only")
        return None
    try:
        return json.loads(data.decode("utf-8")), digest
    except ValueError as exc:
        bad.append(f"{rel}: unreadable ({exc})")
        return None


def check_item7_digital(
    manifest: dict,
    root: Path | None = None,
    records: dict[str, tuple[str, dict]] | None = None,
    digests: dict[Path, str] | None = None,
    wrote: dict[str, str | None] | ValueError | None = None,
) -> bool:
    """The digital item 7 citation still binds the committed tree (issue #209).

    The citation must name the cited run of the latest `postlayout-verification`
    record of the nominal corner and pin its recorded design-sources digest --
    the pin the grader compares, never the report file's own sha256. The
    report must be a passing, SDF-annotated regression whose test set is the
    full suite minus the white-box tests the full-suite envelope shows
    failing with AttributeError on internal names. Every file behind it is
    re-hashed: the simulated netlist (the report names a staged copy; its
    digest must be the committed as-built netlist's), the SDF, the SPEF, and
    the GDS and DEF the extraction and the SDF-producing session consumed;
    and the layout inputs must still be the ones the latest `physical`
    record wrote. `records` is a gate run's shared `_latest_digital_records`
    scan; a standalone call scans `root` itself. `digests` is a gate run's
    shared memo of artifact digests; a standalone call observes its own.
    `wrote` is the same run's one projection of that scan's physical record
    (``_physical_artifacts``); a standalone call projects the record itself.
    The post-layout record's own reports are still selected from that record
    by suffix and first match (``_item7_artifact``).
    """
    root = root or REPO_ROOT
    refresh = (
        f"     With klt {pinned_grader_version()} on PATH after re-running "
        "flow/postlayout_verify_utmi_top.py, cite the new record's "
        f"{ITEM7_ENVELOPE} under \"{ITEM7_DIGITAL_KEY}\" with content_hash set to "
        "its provenance.input.content_hash, then python3 signoff/check.py --regen"
    )
    cited = manifest["evidence"].get(ITEM7_DIGITAL_KEY)
    if not isinstance(cited, dict) or not isinstance(cited.get("file"), str):
        return True  # uncited is an honest statement, not rot
    records = records if records is not None else _latest_digital_records(root)
    digests = digests if digests is not None else {}
    wrote = wrote if wrote is not None else _physical_artifacts(records)
    bad: list[str] = []
    found = records.get(ITEM7_RECORD_KIND)
    if found is None:
        fail(f"{ITEM7_DIGITAL_KEY}: no {ITEM7_RECORD_KIND} record of {ITEM7_NOMINAL_CORNER} under {ITEM7_RECORDS}\n{refresh}")
        return False
    latest, meta = found
    rel = f"{DIGITAL_DIR}/{latest}/{ITEM7_ENVELOPE}"
    if cited["file"] != rel:
        fail(
            f"{ITEM7_DIGITAL_KEY}: must cite {rel} (the cited run of the latest "
            f"{ITEM7_RECORD_KIND} record {latest}); cited {cited['file']}\n{refresh}"
        )
        return False
    loaded = _item7_envelope(root, meta, ITEM7_ENVELOPE, bad, cited_path=cited["file"])
    if loaded is None:
        for message in bad:
            fail(f"{ITEM7_DIGITAL_KEY}: {message}")
        return False
    envelope, report_sha256 = loaded
    provenance = envelope.get("provenance") or {}
    pin = ((provenance.get("input") or {}).get("content_hash")) or ""
    if cited.get("content_hash") != pin:
        basis = "the report file's own sha256" if cited.get("content_hash") == report_sha256 else "something else"
        fail(
            f"{ITEM7_DIGITAL_KEY}: pins {cited.get('content_hash')} but the report records "
            f"provenance.input.content_hash {pin} ({basis}) -- the grader compares the "
            "recorded design-sources digest and renders this stale_evidence"
        )
        bad.append("pin")
    environment = envelope.get("environment") or {}
    sdf = environment.get("sdf") or {}
    if (
        envelope.get("status") != "pass"
        or envelope.get("failed_count") != 0
        or not envelope.get("passed_count")
        or sdf.get("annotated") is not True
    ):
        fail(
            f"{rel}: not a passing SDF-annotated regression (status {envelope.get('status')!r}, "
            f"{envelope.get('passed_count')}/{envelope.get('test_count')}, annotated {sdf.get('annotated')!r}) -- "
            "item 7 needs the post-layout run, not the pre-layout zero-delay one"
        )
        bad.append("verdict")
    sdf_pin = "sha256:" + str(provenance.get("sdf_sha256", "")).removeprefix("sha256:")
    file_pin = ((sdf.get("file") or {}).get("sha256")) or ""
    if not file_pin.removeprefix("sha256:") or file_pin.removeprefix("sha256:") != sdf_pin.removeprefix("sha256:"):
        fail(f"{rel}: provenance.sdf_sha256 and environment.sdf.file.sha256 must agree on the annotated SDF")
        bad.append("sdf-pin")
    if not (root / ITEM7_SDF).is_file():
        fail(f"{ITEM7_DIGITAL_KEY}: the SDF the cited run annotated ({ITEM7_SDF}) is not committed")
        bad.append("sdf")
    elif sha256_file(root / ITEM7_SDF) != sdf_pin:
        fail(f"{ITEM7_DIGITAL_KEY}: {ITEM7_SDF} changed since the cited run annotated it (recorded {sdf_pin})")
        bad.append("sdf")
    sources = [e for e in (environment.get("sources") or []) if isinstance(e, dict)]
    netlist = next((e for e in sources if isinstance(e.get("path"), str) and Path(e["path"]).name == Path(DIGITAL_ASBUILT).name), None)
    if netlist is None:
        fail(f"{rel}: environment.sources names no as-built netlist")
        bad.append("dut")
    elif (
        not (root / DIGITAL_ASBUILT).is_file()
        or _digest(root / DIGITAL_ASBUILT, digests).removeprefix("sha256:") != netlist.get("sha256")
    ):
        fail(f"{ITEM7_DIGITAL_KEY}: the cited run simulated a netlist that is not the committed {DIGITAL_ASBUILT}")
        bad.append("dut")
    excluded = {
        e.get("name"): e
        for e in ((meta.get("stages", {}).get("functional_verification") or {}).get("testcase_selection") or {}).get("excluded") or []
        if isinstance(e, dict)
    }
    loaded = _item7_envelope(root, meta, ITEM7_FULL_SUITE_ENVELOPE, bad)
    if loaded is not None:
        full, _ = loaded
        full_tests = {t.get("name"): t for t in (full.get("tests") or []) if isinstance(t, dict)}
        cited_tests = sorted(t.get("name") for t in (envelope.get("tests") or []) if isinstance(t, dict))
        for ex_name, entry in excluded.items():
            test = full_tests.get(ex_name) or {}
            message = str(test.get("error_message") or "")
            if (
                test.get("status") == "passed"
                or test.get("error_type") != "AttributeError"
                or not any(f"child object named {net}" in message for net in entry.get("reads") or [])
            ):
                bad.append(f"excluded test {ex_name} is not a measured white-box name failure on the full suite")
        stray = sorted(n for n, t in full_tests.items() if n not in excluded and t.get("status") != "passed")
        if stray:
            bad.append(f"tests {stray} fail on the full suite but are not excluded")
        if cited_tests != sorted(n for n in full_tests if n not in excluded):
            bad.append("the cited run is not exactly the full suite minus the excluded tests")
    loaded = _item7_envelope(root, meta, ITEM7_STA_ENVELOPE, bad)
    if loaded is not None:
        sta, _ = loaded
        sta_sdf = (sta.get("sdf") or {}).get("content_hash")
        sta_spef = "sha256:" + str(sta.get("spef_content_hash", "")).removeprefix("sha256:")
        sta_input = ((sta.get("provenance") or {}).get("input") or {}).get("content_hash")
        if sta_sdf != sdf_pin:
            bad.append("the klt sta envelope did not hash the SDF the cited run annotated")
        if not (root / ITEM7_SPEF).is_file() or sha256_file(root / ITEM7_SPEF) != sta_spef:
            bad.append(f"{ITEM7_SPEF} is not the SPEF the SDF-producing session read")
        if not (root / ITEM7_DEF).is_file() or sha256_file(root / ITEM7_DEF) != sta_input:
            bad.append("the SDF-producing session did not read the committed routed DEF")
    loaded = _item7_envelope(root, meta, ITEM7_EXTRACT_ENVELOPE, bad)
    if loaded is not None:
        extract, _ = loaded
        extract_input = ((extract.get("provenance") or {}).get("input") or {}).get("content_hash")
        if not (root / DIGITAL_STREAM).is_file() or _digest(root / DIGITAL_STREAM, digests) != extract_input:
            bad.append("the parasitics were not extracted from the committed routed GDS")
    physical = records.get(ITEM2_RECORD_KIND)
    if physical is None:
        bad.append(
            f"no {ITEM2_RECORD_KIND} record of {ITEM2_LAYOUT_OF_RECORD_CORNER} names "
            "the layout's producing run"
        )
    elif isinstance(wrote, ValueError):
        bad.append(str(wrote))
    else:
        inputs = {e.get("path"): e.get("content_hash") for e in (meta.get("provenance") or {}).get("inputs") or [] if isinstance(e, dict)}
        for path in (DIGITAL_STREAM, ITEM7_DEF, DIGITAL_ASBUILT):
            if inputs.get(path) != wrote.get(path):
                bad.append(f"{path} is not the file {physical[0]} wrote; re-run flow/postlayout_verify_utmi_top.py")
    for message in sorted(set(bad)):
        fail(f"{ITEM7_DIGITAL_KEY}: {message}")
    if not bad:
        print(
            f"ok   {ITEM7_DIGITAL_KEY}: {latest}'s cited run re-hashes its netlist, SDF, SPEF, DEF and GDS; "
            f"{envelope.get('passed_count')}/{envelope.get('test_count')} passed, SDF annotated"
        )
    return not bad


def run_grader() -> tuple[str, dict, bool]:
    argv = [
        "klt",
        "signoff",
        "--manifest",
        str(MANIFEST.relative_to(REPO_ROOT)),
        "--format",
        "json",
    ]
    proc = subprocess.run(argv, cwd=REPO_ROOT, capture_output=True, text=True)
    if proc.returncode not in RAN_CLEAN:
        fail(
            f"klt signoff --manifest exited {proc.returncode} (expected 0 or 3). "
            "The manifest is malformed:"
        )
        sys.stderr.write(proc.stderr)
        return "", {}, False
    try:
        return proc.stdout, json.loads(proc.stdout), True
    except ValueError as exc:
        fail(f"klt signoff produced output that is not valid JSON: {exc}")
        return "", {}, False


def projection(report: dict) -> dict:
    """The part of a tier report whose drift is a real, actionable change.

    Deliberately excludes `citation` detail and `schema_version`: a klt
    release that adds a citation field (e.g. klayout-tools#2002's DRC
    `coverage` block) is not rot, and should not fail this gate. Per-item
    `status`/`reason`, the item set itself, and the counts are what a reader
    of signoff/signoff-report.json is relying on.
    """
    return {
        "block": report.get("block"),
        "kind": report.get("kind"),
        "tier": report.get("tier"),
        "t1_item_count": report.get("t1_item_count"),
        "t1_met_count": report.get("t1_met_count"),
        "source_doc": report.get("source_doc"),
        "items": [
            {
                "tier": item.get("tier"),
                "id": item.get("id"),
                "partition": item.get("partition"),
                "status": item.get("status"),
                "reason": item.get("reason"),
            }
            for item in report.get("items", [])
        ],
    }


def check_no_stale(report: dict) -> bool:
    stale = [
        item
        for item in report.get("items", [])
        if item.get("reason") == "stale_evidence"
    ]
    if not stale:
        return True
    for item in stale:
        fail(
            f"T1 item {item.get('id')} partition {item.get('partition')}: "
            "stale_evidence -- the cited check ran against a different input "
            "revision than the manifest pins."
        )
    return False


def check_drift(report: dict) -> bool:
    if not REPORT.is_file():
        fail(
            f"{REPORT.relative_to(REPO_ROOT)} is missing. "
            "Run: python3 signoff/check.py --regen"
        )
        return False
    try:
        committed = json.loads(REPORT.read_text())
    except ValueError as exc:
        fail(f"{REPORT.relative_to(REPO_ROOT)} is not valid JSON: {exc}")
        return False
    want, got = projection(committed), projection(report)
    if want == got:
        print(
            f"ok   {REPORT.relative_to(REPO_ROOT)} matches what the current "
            "tree grades to"
        )
        return True
    fail(
        f"{REPORT.relative_to(REPO_ROOT)} no longer matches what the current "
        "tree grades to."
    )
    by_id = {(i["tier"], i["id"], i["partition"]): i for i in want["items"]}
    for item in got["items"]:
        key = (item["tier"], item["id"], item["partition"])
        old = by_id.pop(key, None)
        if old is None:
            print(
                f"     + new checklist row {key}: {item['status']} "
                f"({item['reason']})",
                file=sys.stderr,
            )
        elif old != item:
            print(
                f"     ~ {key}: committed {old['status']}/{old['reason']}"
                f" -> now {item['status']}/{item['reason']}",
                file=sys.stderr,
            )
    for key in by_id:
        print(f"     - checklist row {key} no longer rendered", file=sys.stderr)
    for field, was in want.items():
        if field != "items" and was != got[field]:
            print(
                f"     ~ {field}: committed {was!r} -> now {got[field]!r}",
                file=sys.stderr,
            )
    print(
        "     If the new verdict is the correct one, regenerate the evidence "
        "record and commit it:\n"
        "       python3 signoff/check.py --regen\n"
        "     and update signoff/README.md's claim to match -- the prose and "
        "the report are one artifact, not two.",
        file=sys.stderr,
    )
    return False


def refresh_item8_source_hash(manifest: dict) -> str | None:
    """--regen: re-derive the item-8 pins from the current artifact hash.

    Mirrors gf180-sram's regenerate.sh: the wrapper's pin is a pure
    derivation from the file it wraps, so refreshing it on regen is
    mechanical. The loud warning is the honesty price: a moved hash means
    the characterization REPORT's content changed, and re-pinning without
    re-reading it is how an unexamined change launders itself into a met row.
    """
    source_path = REPO_ROOT / CHARACTERIZATION_SOURCE
    if not source_path.is_file():
        fail(f"{CHARACTERIZATION_SOURCE} does not exist; cannot refresh item 8")
        return None
    new_hash = sha256_file(source_path)

    envelope_path = REPO_ROOT / CHARACTERIZATION_ENVELOPE
    envelope = json.loads(envelope_path.read_text())
    old_hash = (
        (envelope.get("provenance") or {}).get("input", {}).get("content_hash")
    )
    if new_hash != old_hash:
        print(
            f"note {CHARACTERIZATION_SOURCE} changed "
            f"({old_hash} -> {new_hash}).\n"
            "     Re-read the report and update the envelope's summary and\n"
            "     signoff/README.md's disclosed verdict if its content moved\n"
            "     before committing the refreshed pins -- a refreshed hash is\n"
            "     an observation, not an audit.",
            file=sys.stderr,
        )
        envelope["provenance"]["input"]["content_hash"] = new_hash
        envelope_path.write_text(json.dumps(envelope, indent=2) + "\n")

    entry = manifest["evidence"].get("8")
    if isinstance(entry, dict):
        entry["content_hash"] = new_hash
    return new_hash


def refresh_anchored(manifest: dict) -> None:
    """--regen: re-hash inventory members, re-bind envelopes and the manifest.

    Same honesty price as refresh_item8_source_hash: a refreshed hash is an
    observation, not an audit -- re-read what changed first.

    Each inventory is opened once. Its members are re-hashed from the bytes
    that read returned, and the pin published for it -- to its envelope and
    to the manifest alike -- is the digest of those same bytes when no member
    moved, so the file is left as it lies, formatting included; when one did
    move, the updated inventory is serialised once, written, and the pin is
    the digest of the bytes written (issue #676). Reopened for
    the pin, an inventory replaced between the two reads would have its
    replacement's hash published over a member list that came from the
    original. The verification that follows the manifest save reads the
    finished files afresh (``_read_anchored_inventories``), so a file
    replaced after this refresh is still reported against the pin.
    """
    pins: dict[str, str] = {}
    for name in [v[0] for v in ANCHORED.values()]:
        path = REPO_ROOT / name
        observed = path.read_bytes()
        inventory = json.loads(observed.decode("utf-8"))
        moved = []
        for member in _members(inventory):
            new = sha256_file(REPO_ROOT / member["path"])
            if new != member["sha256"]:
                moved.append(member["path"])
                member["sha256"] = new
        if moved:
            print(
                f"note {name}: re-hashed {', '.join(moved)}.\n"
                "     Re-read what changed and update signoff/README.md if a "
                "claim moved.",
                file=sys.stderr,
            )
            observed = (json.dumps(inventory, indent=2) + "\n").encode("utf-8")
            path.write_bytes(observed)
        pins[name] = "sha256:" + hashlib.sha256(observed).hexdigest()
    for item_id, (inventory, envelope_rel, claim) in ANCHORED.items():
        pin = pins[inventory]
        envelope = {
            "schema_version": 1,
            "kind": "generic",
            "t1_item": int(item_id.split(".")[0]),
            "status": "pass",
            "summary": (
                f"T1 item {item_id}: {claim}. The audited artifact is {inventory}; "
                "check.py additionally re-hashes every file it lists. This "
                "asserts the inventory is complete and current; it does not "
                "assert that any test passes or any spec row is met."
            ),
            "source": inventory,
            "provenance": {
                "klt_version": None,
                "klayout_version": None,
                "pdk": None,
                "deck": None,
                "input": {
                    "path": {"path": inventory, "scope": "repo"},
                    "content_hash": pin,
                },
            },
        }
        (REPO_ROOT / envelope_rel).write_text(json.dumps(envelope, indent=2) + "\n")
        manifest["evidence"][item_id] = {"file": envelope_rel, "content_hash": pin}


def _check_spec_hash(
    spec: dict, rel: str, root: Path, label: str, digests: dict[Path, str] | None = None
) -> bool:
    """Re-hash the spec markdown against the rows file's recorded source.

    The source is resolved against ``root`` and hashed through ``digests``,
    the gate run's memo of observed digests, so rows files naming the same
    source judge one observation of it; a standalone call observes its own.
    A source that is not in the tree is reported and never hashed.
    """
    digests = digests if digests is not None else {}
    source = spec.get("source") or {}
    source_path = root / str(source.get("file", ""))
    if not source.get("file") or not source_path.is_file():
        fail(f"{rel}: source {source.get('file')!r} does not exist")
        return False
    actual = _digest(source_path.resolve(), digests)
    if actual != source.get("content_hash"):
        fail(
            f"{rel}: records {source.get('content_hash')} for "
            f"{source['file']} but it now hashes to {actual}.\n"
            f"     The spec changed since the {label} rows were accounted for. "
            "Re-read it, update the rows file and what cites it,\n"
            "     then re-pin (python3 signoff/check.py --regen)."
        )
        return False
    return True


def _read_item6_statement(root: Path | None = None) -> dict | OSError | ValueError:
    """The item-6 digital statement, read and parsed once per gate invocation.

    The statement is judged twice in a run: check_evidence_envelopes opens
    every evidence JSON to decide whether the generic freshness checks apply,
    and check_item6_binding holds its rows to the rows file's. Both take the
    same object from here (issue #679), so the rows judged are the ones the
    scan looked at -- read twice, a statement replaced between the reads
    could show the scan a plain statement and the row check another, one
    declaring itself generic without a source, that passed on its rows. One
    that cannot be read or parsed is kept as its error, for each check to
    report in its own words. Nothing is kept between invocations, so a
    statement replaced since the last run is read anew by the next.
    """
    root = root or REPO_ROOT
    try:
        parsed = json.loads((root / ITEM6_STATEMENT).read_text())
    except (OSError, ValueError) as exc:
        return exc
    if not isinstance(parsed, dict):
        # A parsed JSON null must not look like "no observation supplied" to
        # the consumers, which would read the file again themselves.
        return ValueError(f"{ITEM6_STATEMENT} must be a JSON object")
    return parsed


def check_item6_binding(
    manifest: dict,
    root: Path | None = None,
    digests: dict[Path, str] | None = None,
    statement: dict | OSError | ValueError | None = None,
) -> bool:
    """The item-6 digital statement is bound to the live spec markdown.

    `klt signoff` hash-pins the rows file and the statement but never opens
    spec/usb2-phy.md, so a spec edit would leave the "accounts for every row"
    claim silently stale. This re-hashes the markdown against the rows file's
    recorded source and requires the statement to name exactly the same rows.
    `digests` is a gate run's shared memo of observed digests; a standalone
    call observes its own. `statement` is the same run's one parse of the
    statement (``_read_item6_statement``), the object the freshness scan
    looked at; a standalone call reads it itself.
    """
    root = root or REPO_ROOT
    if statement is None:
        statement = _read_item6_statement(root)
    try:
        spec = json.loads((root / ITEM6_SPEC).read_text())
        unreadable = statement if isinstance(statement, (OSError, ValueError)) else None
    except (OSError, ValueError) as exc:
        unreadable = exc
    if unreadable is not None:
        fail(f"item 6 (digital): rows file or statement unreadable ({unreadable})")
        return False
    ok = _check_spec_hash(spec, ITEM6_SPEC, root, "digital", digests)
    spec_ids = sorted(r.get("id") for r in spec.get("rows", []))
    statement_ids = sorted(r.get("id") for r in statement.get("rows", []))
    if spec_ids != statement_ids:
        fail(
            f"{ITEM6_STATEMENT}: must account for exactly the rows of "
            f"{ITEM6_SPEC}; missing {sorted(set(spec_ids) - set(statement_ids))}, "
            f"extra {sorted(set(statement_ids) - set(spec_ids))}"
        )
        ok = False
    cited = ((manifest["evidence"].get(ITEM6_KEY) or {}).get("not_applicable")) or {}
    for part, rel in (("spec", ITEM6_SPEC), ("statement", ITEM6_STATEMENT)):
        if (cited.get(part) or {}).get("file") != rel:
            fail(f"signoff/block-manifest.json: {ITEM6_KEY} must cite {rel} as {part}")
            ok = False
    if ok:
        print(f"ok   {ITEM6_SPEC}: bound to {spec['source']['file']}; statement covers {len(spec_ids)} rows")
    return ok


def yield_samples_pin(root: Path, report_rel: str) -> str | None:
    """The pin `klt signoff` expects for a `klt yield` citation.

    A yield report carries no input hash of its own; the grader hashes the
    samples document the report names, resolved next to the report.
    """
    try:
        report = json.loads((root / report_rel).read_text())
        samples = report["samples"]
    except (OSError, ValueError, KeyError):
        return None
    path = (root / report_rel).parent / str(samples)
    return sha256_file(path) if path.is_file() else None


def _read_store_manifest(
    root: Path, manifest_rel: object, manifests: dict[Path, list | None] | None = None
) -> list | None:
    """Read the entries of a manifest cited under ``manifests/artifacts/``.

    Validate each citation's original spelling before normalizing the path
    for lookup. With a per-pass memo, every valid citation of the same path
    uses the first read, including a failed read. This keeps the yield and
    samples entries for both citations of a campaign on the same snapshot.
    """
    prefix = f"{STORE_MANIFEST_DIR}/"
    if not isinstance(manifest_rel, str) or not manifest_rel.startswith(prefix):
        return None
    path = root / manifest_rel
    if manifests is not None and path in manifests:
        return manifests[path]
    try:
        entries = json.loads(path.read_text())["entries"]
    except (OSError, ValueError, KeyError, TypeError):
        entries = None
    entries = entries if isinstance(entries, list) else None
    if manifests is not None:
        manifests[path] = entries
    return entries


def _store_entry(entries: list | None, member: str) -> dict | None:
    """One entry of a parsed artifact-store manifest, by exact ``name``.

    ``None`` unless ``entries`` lists exactly one entry named ``member``
    carrying a sha256.
    """
    if entries is None or not isinstance(member, str) or not member:
        return None
    hits = [e for e in entries if isinstance(e, dict) and e.get("name") == member]
    if len(hits) != 1 or not isinstance(hits[0].get("sha256"), str) or not hits[0]["sha256"]:
        return None
    return hits[0]


def _store_pin(entry: dict) -> str:
    return f"sha256:{entry['sha256'].removeprefix('sha256:')}"


def _read_report(path: Path) -> tuple[str, bytes] | None:
    """One committed report, read once: its sha256 pin and the bytes.

    A store-backed resolver proves a report is the stored verdict by hashing
    it, then reads the metadata its pin comes from out of the same report.
    Both come off this one buffer, so the report hashed is the report read:
    opened twice, a report replaced between the opens could supply metadata
    from a different version than the one verified against the store.
    ``None`` when the file cannot be read.
    """
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return "sha256:" + hashlib.sha256(data).hexdigest(), data


def _report_samples_ref(data: bytes) -> str | None:
    """The samples document a committed yield report names, or ``None``."""
    try:
        samples = json.loads(data.decode("utf-8"))["samples"]
    except (ValueError, KeyError, TypeError):
        return None
    return samples if isinstance(samples, str) and samples else None


def item6_yield_pin(
    root: Path, cite: dict, manifests: dict[Path, list | None] | None = None
) -> tuple[str | None, str]:
    """The pin `klt signoff` compares for an item-6 `klt yield` citation.

    Resolves a citation to the one hash the grader takes its pin from, for
    the two citation shapes :func:`check_item6_analog` accepts:

    * a **committed-report** citation (`file`) names its samples document
      next to the report; the pin is that document's sha256, from the bytes
      in the tree (:func:`yield_samples_pin`).
    * a **store-pinned** citation (`file` + `artifact_manifest` +
      `artifact_member`) keeps the samples bytes in the fleet store; the
      pin is the committed store manifest's recorded sha256 for the samples
      entry (:func:`_store_entry`) -- but only once the committed report is
      proven to be the stored verdict byte-for-byte, by hashing it against
      the stored yield entry paired with the samples member. An edited
      report resolves to nothing: it no longer binds to its entry, so no pin
      is derived for it. The report is read once (:func:`_read_report`): the
      samples reference the member is matched against and that digest come
      off the same bytes. The store manifest is parsed once per pass
      (:func:`_read_store_manifest`): the yield entry the report is verified
      against and the samples entry the pin comes from are looked up in the
      same entries, and so are those of the citation's paired report from
      the same campaign.

    `manifests` is the pass's memo of parsed store manifests, keyed by path:
    both yield citations of one campaign are judged against one version of
    its manifest. A standalone call reads the manifest for itself; nothing
    is kept between passes, so a later pass reads the current file.

    Returns ``(pin, "")``, or ``(None, why)`` when the pin cannot be derived.
    Both :func:`check_item6_analog` and :func:`refresh_item6` resolve an
    item-6 citation's expected hash here and nowhere else, so verification
    and `--regen` cannot disagree, and a citation that does not resolve
    fails verification with its stale pin left untouched by `--regen`.
    """
    cite = cite if isinstance(cite, dict) else {}
    rel = cite.get("file")
    manifest_rel = cite.get("artifact_manifest")
    member = cite.get("artifact_member")
    if not isinstance(rel, str) or not rel:
        return None, "a 6.analog citation must name its committed klt yield report ('file')"
    if bool(manifest_rel) != bool(member):
        return None, (
            f"{rel}: a store-pinned citation names both 'artifact_manifest' and "
            "'artifact_member' (the full store name of the samples entry), never one alone"
        )
    if manifest_rel is None:
        actual = yield_samples_pin(root, rel)
        if actual is None:
            return None, f"{rel}: report or the samples document it names is unreadable"
        return actual, ""
    ref = f"{manifest_rel}#{member}"
    report = _read_report(root / rel)
    samples_ref = None if report is None else _report_samples_ref(report[1])
    if samples_ref is None:
        return None, f"{rel}: a store-pinned citation's report must be committed and name its samples document"
    envelope_pin = report[0]
    if (
        not isinstance(member, str)
        or not member.endswith(".samples.json")
        or member.rsplit("/", 1)[-1] != samples_ref.rsplit("/", 1)[-1]
    ):
        return None, (
            f"{rel}: artifact_member {member!r} must be the full store name of the "
            f"samples entry the report names ({samples_ref!r})"
        )
    entries = _read_store_manifest(root, manifest_rel, manifests)
    stored = _store_entry(entries, member[: -len(".samples.json")] + ".yield.json")
    if stored is None:
        return None, (
            f"{ref}: the artifact-store manifest or the yield entry paired with the "
            "samples member is unreadable or inconsistent"
        )
    if envelope_pin != _store_pin(stored):
        return None, (
            f"{rel}: hashes to {envelope_pin} but the store manifest records "
            f"{_store_pin(stored)} for its yield entry.\n"
            "     A store-pinned report must be the stored verdict byte-for-byte; "
            "recorded results are append-only. Restore it from the store "
            f"(klt artifact get {manifest_rel}#{stored['name']})."
        )
    samples = _store_entry(entries, member)
    if samples is None:
        return None, (
            f"{ref}: the artifact-store manifest or the samples "
            "entry it must name is unreadable or inconsistent"
        )
    return _store_pin(samples), ""


def item5_corner_pin(root: Path, cite: dict) -> tuple[str | None, str]:
    """The pin `klt signoff` compares for a store-pinned item-5 corner report.

    A `klt sim` corner report carries its own provenance and names no separate
    samples document; what the grader compares against the manifest's pin is
    the report's recorded ``provenance.input.content_hash`` (the netlist the
    run simulated) -- never the report file's own sha256, which it renders
    ``stale_evidence`` with ``pin_is_envelope_file_hash: true``. That only
    went unnoticed while every cited report carried no ``limits``: the grader
    refuses those as ``no_limits_checked`` before comparing any pin, so the
    first limit-carrying citation is the first to exercise the comparison.

    The pin is therefore read from the report, and the report is bound to the
    store: the committed copy must hash to the sha256 its committed store
    manifest records for ``artifact_member`` (:func:`_store_entry`). That is
    the one check the grader cannot make -- it never opens the bytes behind a
    store entry -- and it is what keeps a hand-edited verdict from passing
    here or being absorbed by `--regen`. The report is read once
    (:func:`_read_report`): the pin is read off the same bytes that hashed
    to the store entry's sha256.

    Returns ``(pin, "")``, or ``(None, why)`` when the pin cannot be derived.
    Both :func:`check_item5_analog` and :func:`refresh_item6` resolve an item-5
    citation's expected hash here and nowhere else, so verification and
    `--regen` cannot disagree, and a citation whose store entry does not
    resolve fails verification with its stale pin left untouched by `--regen`.
    """
    cite = cite if isinstance(cite, dict) else {}
    rel = cite.get("file")
    manifest_rel = cite.get("artifact_manifest")
    member = cite.get("artifact_member")
    if not isinstance(rel, str) or not rel:
        return None, "a 5.analog citation must name its committed klt sim corner report ('file')"
    if not manifest_rel or not member:
        return None, (
            f"{rel}: a store-pinned citation names both 'artifact_manifest' and "
            "'artifact_member' (the full store name of the corner report entry), "
            "never one alone"
        )
    stored = _store_entry(_read_store_manifest(root, manifest_rel), member)
    if stored is None:
        return None, (
            f"{manifest_rel}#{member}: the artifact-store manifest or the corner "
            "report entry it must name is unreadable or inconsistent"
        )
    path = root / rel
    if not path.is_file():
        return None, f"{rel}: cited corner report is missing from the tree"
    unreadable = f"{rel}: the report is unreadable or records no provenance.input.content_hash"
    report = _read_report(path)
    if report is None:
        return None, unreadable
    actual, data = report
    if actual != _store_pin(stored):
        return None, (
            f"{rel}: hashes to {actual} but the store manifest records "
            f"{_store_pin(stored)} for its entry.\n"
            "     A store-pinned corner report must be the stored verdict "
            "byte-for-byte; recorded results are append-only. Restore it from "
            f"the store (klt artifact get {manifest_rel}#{stored['name']})."
        )
    try:
        pin = json.loads(data.decode("utf-8"))["provenance"]["input"]["content_hash"]
    except (ValueError, KeyError, TypeError):
        return None, unreadable
    if not isinstance(pin, str) or not pin:
        return None, f"{rel}: the report records no provenance.input.content_hash to pin"
    return pin, ""


def _check_analog_rows(
    manifest: dict,
    key: str,
    rows_file: str,
    root: Path,
    digests: dict[Path, str] | None = None,
) -> tuple[dict, list, bool] | None:
    """The analog row set declared under ``spec_rows.<key>`` is bound to its
    rows file -- the one implementation both analog items share.

    The rows file records the spec markdown's hash, which is re-hashed here
    (:func:`_check_spec_hash`), and the manifest's declared ids must equal the
    file's. That comparison is of sorted lists, not sets: a duplicated id on
    either side is a mismatch, where a set comparison would let it through.

    Returns ``(spec, ids, ok)``: the parsed rows file, its row ids and whether
    the row set is bound. A caller gets the ids even after a mismatch so it
    can still judge its citations against them. ``None`` means the rows file
    is unreadable and there is nothing to judge against. ``digests`` is a gate
    run's shared memo of observed digests; a standalone call observes its own.
    """
    try:
        spec = json.loads((root / rows_file).read_text())
    except (OSError, ValueError) as exc:
        fail(f"item {key.replace('.', ' (')}): rows file unreadable ({exc})")
        return None
    ok = _check_spec_hash(spec, rows_file, root, "analog", digests)
    ids = sorted(r.get("id") for r in spec.get("rows", []))
    declared = sorted(r.get("id") for r in (manifest.get("spec_rows") or {}).get(key, []))
    if declared != ids:
        fail(
            f"signoff/block-manifest.json: spec_rows.{key} must equal the "
            f"rows of {rows_file}; missing {sorted(set(ids) - set(declared))}, "
            f"extra {sorted(set(declared) - set(ids))}"
        )
        ok = False
    return spec, ids, ok


def _check_analog_citation_rows(
    cite: dict, spec_ids: list[str], rel: str | None
) -> bool:
    rows = cite.get("rows", [])
    undeclared = sorted(set(rows).difference(spec_ids))
    if not rows or undeclared:
        fail(
            f"{rel}: must cite declared rows only; undeclared {undeclared or 'none cited'}"
        )
        return False
    return True


def check_item6_analog(
    manifest: dict, root: Path | None = None, digests: dict[Path, str] | None = None
) -> bool:
    """The item-6 analog row set and its yield citations are bound to the tree.

    Re-hashes the spec markdown against the analog rows file, requires the
    manifest's declared `spec_rows."6.analog"` to equal that file's ids, and
    requires every cited `klt yield` report to name only declared rows and
    to still hash (via its samples document) to the manifest's pin. `digests`
    is a gate run's shared memo of observed digests; a standalone call
    observes its own.

    Two citation shapes are accepted, exactly the two the pinned grader
    takes (the store-pinned one since klt 0.10.0). Both resolve to one
    expected samples hash through :func:`item6_yield_pin`, which `--regen`
    shares, so neither path can derive a pin the other refuses.

    A **committed-report** citation (`file`) re-hashes the samples document
    next to the report from the bytes in the tree, exactly as the grader
    does.

    A **store-pinned** citation (`file` + `artifact_manifest` +
    `artifact_member`) commits only the small report; the samples bytes stay
    in the fleet store. The grader reads the verdict from `file` and takes
    the pin from the store manifest's recorded sha256 for the samples entry
    -- it never re-hashes either. So this check closes both holes offline:

    * the committed report must hash to the store manifest's recorded sha256
      of the stored yield entry paired with the samples member (a hand-edited
      verdict cannot pose as the stored one; this is not re-pinnable, the
      store is append-only);
    * `artifact_member` must be the full store name of the **samples** entry
      the report's own `samples` field names, and the citation's
      `content_hash` must equal that entry's recorded sha256.

    A citation with invalid rows is still checked against the resolved pin.
    A store-pinned citation must supply a nonempty `content_hash`.

    The two yield citations of one campaign share its store manifest. One
    parsed entry list per manifest path serves the whole loop
    (:func:`_read_store_manifest`), so both are judged against the same version
    of their campaign; the memo is this pass's own, and the `--regen` pass
    and the next invocation each start afresh and read the current file.
    """
    root = root or REPO_ROOT
    rows = _check_analog_rows(
        manifest, ITEM6_ANALOG_KEY, ITEM6_ANALOG_SPEC, root, digests
    )
    if rows is None:
        return False
    spec, spec_ids, ok = rows
    citations = (manifest["evidence"].get(ITEM6_ANALOG_KEY)) or []
    if not isinstance(citations, list) or not citations:
        fail(f"signoff/block-manifest.json: {ITEM6_ANALOG_KEY} must cite the committed klt yield reports")
        return False
    manifests: dict[Path, list | None] = {}
    for cite in citations:
        cite = cite if isinstance(cite, dict) else {}
        rel = cite.get("file")
        manifest_rel = cite.get("artifact_manifest")
        if not _check_analog_citation_rows(cite, spec_ids, rel):
            ok = False
        expected, problem = item6_yield_pin(root, cite, manifests)
        if expected is None:
            fail(problem)
            ok = False
            continue
        store_pinned = manifest_rel is not None
        pinned = cite.get("content_hash")
        if store_pinned and (not isinstance(pinned, str) or not pinned):
            fail(f"{rel}: a store-pinned citation must pin its samples document's content_hash")
            ok = False
        elif expected != pinned:
            if store_pinned:
                fail(
                    f"{manifest_rel}#{cite.get('artifact_member')}: pinned to {pinned} but "
                    f"the store manifest records {expected} for its samples document.\n"
                    "     The store manifests are append-only: cite the entry that "
                    "was produced, or re-pin deliberately "
                    "(python3 signoff/check.py --regen)."
                )
            else:
                fail(
                    f"{rel}: pinned to {pinned} but its samples "
                    f"document now hashes to {expected}.\n"
                    "     The cited samples changed; recorded results are append-only. "
                    "Restore it, or re-pin deliberately (python3 signoff/check.py --regen)."
                )
            ok = False
    if ok:
        print(f"ok   {ITEM6_ANALOG_SPEC}: bound to {spec['source']['file']}; {len(citations)} yield reports cited against {len(spec_ids)} declared rows")
    return ok


def check_item5_analog(
    manifest: dict, root: Path | None = None, digests: dict[Path, str] | None = None
) -> bool:
    """The item-5 analog row set and its 45-point corner citations are bound.

    Re-hashes the spec markdown against the analog rows file, requires the
    manifest's declared `spec_rows."5.analog"` to equal that file's ids, and
    requires every cited `klt sim` corner report to name only declared rows
    and to be a store-pinned citation pinning exactly what the grader compares
    (:func:`item5_corner_pin`): the committed report's recorded
    ``provenance.input.content_hash``, with the committed bytes first proven
    identical to the stored verdict through its committed store manifest.
    `digests` is a gate run's shared memo of observed digests; a standalone
    call observes its own.
    """
    root = root or REPO_ROOT
    rows = _check_analog_rows(
        manifest, ITEM5_ANALOG_KEY, ITEM5_ANALOG_SPEC, root, digests
    )
    if rows is None:
        return False
    spec, spec_ids, ok = rows
    citations = (manifest["evidence"].get(ITEM5_ANALOG_KEY)) or []
    if not isinstance(citations, list) or not citations:
        fail(f"signoff/block-manifest.json: {ITEM5_ANALOG_KEY} must cite the committed klt sim corner reports")
        return False
    for cite in citations:
        cite = cite if isinstance(cite, dict) else {}
        rel = cite.get("file", "")
        if not _check_analog_citation_rows(cite, spec_ids, rel):
            ok = False
        expected, problem = item5_corner_pin(root, cite)
        if expected is None:
            fail(problem)
            ok = False
        elif expected != cite.get("content_hash"):
            fail(
                f"{rel}: pinned to {cite.get('content_hash')} but the report records "
                f"{expected} for its input.\n"
                "     The cited report changed; recorded results are append-only. "
                "Restore it, or re-pin deliberately (python3 signoff/check.py --regen)."
            )
            ok = False
    if ok:
        print(f"ok   {ITEM5_ANALOG_SPEC}: bound to {spec['source']['file']}; {len(citations)} corner reports cited against {len(spec_ids)} declared rows")
    return ok


def _repin_analog_citations(
    key: str, citations: list, resolve: Callable[[Path, dict], tuple[str | None, str]]
) -> None:
    """--regen: rewrite each analog citation's pin to what ``resolve`` derives.

    A citation that resolves is re-pinned to the hash the gate compares. One
    that does not is not re-pinnable: its pin is left exactly as written and
    the reason is noted, for the gate to fail on -- never replaced by a
    hash derived some other way.
    """
    for cite in citations:
        pin, problem = resolve(REPO_ROOT, cite)
        if pin is not None:
            cite["content_hash"] = pin
        else:
            print(
                f"note {key} {cite.get('file') if isinstance(cite, dict) else cite!r}: "
                f"pin left untouched -- {problem}",
                file=sys.stderr,
            )


def refresh_item6(manifest: dict) -> None:
    """--regen: re-pin the item-6 and item-5 analog citations to the tree.

    Re-pins each cited `klt yield` report through :func:`item6_yield_pin`
    and each cited item-5 `klt sim` corner report through
    :func:`item5_corner_pin` -- the same resolutions :func:`check_item6_analog`
    and :func:`check_item5_analog` verify against, so neither gate and
    `--regen` can disagree. A store-pinned item-6 citation re-pins from its
    committed store manifest (offline; the manifest's recorded samples sha256
    is the pin) -- never the committed report's own bytes, which must equal
    the stored yield entry and are not re-pinnable. A citation that does not
    resolve -- an item-6 report that is not the stored verdict byte-for-byte
    or names no samples entry, an item-5 citation whose stored entry does not
    resolve or whose committed bytes are not the stored verdict -- is not
    re-pinnable either: its pin is left as written and the reason is noted,
    for the gate to fail on. The spec-markdown hash inside either rows file
    is deliberately NOT refreshed: re-pinning it is the human act of
    re-reading the spec and re-accounting for its rows, not a derivation.

    The item-6 pass parses each campaign's store manifest once for both of
    its yield citations, with the same scope as the gate's loop
    (:func:`item6_yield_pin`): the memo is this pass's own, so the gate's
    pass, this one and the next invocation each read the current file.
    """
    entry = (manifest["evidence"].get(ITEM6_KEY) or {}).get("not_applicable")
    if isinstance(entry, dict):
        for part, rel in (("spec", ITEM6_SPEC), ("statement", ITEM6_STATEMENT)):
            entry[part] = {"file": rel, "content_hash": sha256_file(REPO_ROOT / rel)}
    manifests: dict[Path, list | None] = {}
    _repin_analog_citations(
        ITEM6_ANALOG_KEY,
        manifest["evidence"].get(ITEM6_ANALOG_KEY) or [],
        partial(item6_yield_pin, manifests=manifests),
    )
    _repin_analog_citations(
        ITEM5_ANALOG_KEY, manifest["evidence"].get(ITEM5_ANALOG_KEY) or [], item5_corner_pin
    )


def print_pins_refresh_recipe() -> None:
    """Print how to provision the pinned grader and re-pin.

    A red re-hash check already names the stale member; this closes the
    follow-up "and how do I refresh it?" without a second lookup. Only the
    venv provisioning is reproduced here -- the PATH rules have a single
    home, signoff/README.md's "How to re-run the grading", and this hint
    defers to that recipe instead of keeping a second copy that drifts.
    """
    ver = pinned_grader_version()
    sys.stderr.write(
        "     To refresh the pins, run --regen under the pinned grader:\n"
        "       uv venv /tmp/signoff-grader\n"
        f'       uv pip install --python /tmp/signoff-grader/bin/python "klayout-tools[functional-verification]=={ver}"\n'
        "       # (uv venv ships no pip; python -m pip fails in it)\n"
        '     Then follow signoff/README.md "How to re-run the grading" for the\n'
        "     PATH rules (a klt-only wrapper dir -- never the venv's bin/) and\n"
        "     the --regen / re-grade commands themselves.\n"
    )


def run_rehash_checks(manifest: dict) -> bool:
    """The stdlib re-hash checks -- the grader-free half of the gate.

    Shared by the default path and --pins-only so the two can never drift
    into checking different things. The nominal UTMI records are scanned once
    up front and the selection is handed to the three digital checks that bind
    to a producing run, so within one invocation they all judge the same
    records (issue #624); the selected physical record's artifact rows are
    projected once into the lookup those three consult (issue #762), so they
    all read that record by one rule. One memo of observed digests lets the
    relevant checks share one read of each routed GDS, as-built netlist and
    synthesis netlist (issues #639, #670), specification source (issue #648),
    analog leaf GDS (issue #663), and SPICE reference netlist (issue #670).
    Each check compares that digest against its own recorded pin. Each
    anchored inventory is also read once.
    The envelope check hashes those bytes and the member check parses them
    (issue #657). The item-6 digital statement is read and parsed once too:
    the envelope check decides whether it is generic and the item-6 binding
    check judges its rows, both on that one object (issue #679). A --regen
    refresh reads each inventory once itself and hands nothing here: the
    finished files are judged on this loop's own read, so a file replaced
    after the refresh is still reported (issue #676). The next invocation
    reads the records and files afresh.
    """
    records = _latest_digital_records(REPO_ROOT)
    wrote = _physical_artifacts(records)
    inventories = _read_anchored_inventories(REPO_ROOT)
    statement = _read_item6_statement(REPO_ROOT)
    digests: dict[Path, str] = {}
    ok = check_evidence_envelopes(manifest, inventories=inventories, statement=statement)
    ok = check_inventory_members(inventories=inventories, digests=digests) and ok
    ok = check_item6_binding(manifest, digests=digests, statement=statement) and ok
    ok = check_item6_analog(manifest, digests=digests) and ok
    ok = check_item5_analog(manifest, digests=digests) and ok
    ok = check_attested(manifest, digests=digests) and ok
    ok = check_item2_digital(manifest, records=records, digests=digests, wrote=wrote) and ok
    ok = check_digital_native(manifest, records=records, digests=digests, wrote=wrote) and ok
    ok = check_item7_digital(manifest, records=records, digests=digests, wrote=wrote) and ok
    ok = check_native_citations(manifest, digests=digests) and ok
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--regen",
        action="store_true",
        help=(
            "rewrite signoff/signoff-report.json from the current tree instead "
            "of comparing against it"
        ),
    )
    parser.add_argument(
        "--pins-only",
        action="store_true",
        help=(
            "run only the stdlib re-hash checks and skip every grader-dependent "
            "step: answers 'did I just stale a pin?' with no klt on PATH"
        ),
    )
    args = parser.parse_args(argv)

    if args.pins_only and args.regen:
        parser.error(
            "--pins-only and --regen are mutually exclusive: --pins-only runs "
            "without the pinned grader, --regen rewrites pins and the report "
            "with it. Run them separately."
        )

    if not args.pins_only:
        if shutil.which("klt") is None:
            fail(
                "klt is not on PATH. Install the pinned grader:\n"
                f"       pip install klayout-tools=={pinned_grader_version()}\n"
                "     (see signoff/toolchain.json for why this pin is what CI "
                "also installs); or run the grader-free subset as "
                "`python3 signoff/check.py --pins-only`"
            )
            return 1
        if not check_toolchain_pin():
            fail(
                "stopped before regenerating or grading: the pinned released "
                "wheel is a prerequisite for both, so no pin was refreshed, "
                "nothing was graded and nothing was written.\n"
                "     For grader-free evidence diagnostics run "
                "`python3 signoff/check.py --pins-only`"
            )
            return 1

    manifest = load_manifest()

    if args.regen and manifest is not None:
        refreshed = refresh_item8_source_hash(manifest)
        if refreshed is None:
            return 1
        refresh_anchored(manifest)
        refresh_item6(manifest)
        save_manifest(manifest)

    if manifest is None:
        return 1

    if args.pins_only:
        ok = run_rehash_checks(manifest)
        if ok:
            print("ok   pins-only: no pinned member has moved (grader-free)")
        else:
            print_pins_refresh_recipe()
        return 0 if ok else 1

    ok = run_rehash_checks(manifest)

    stdout, report, ran = run_grader()
    if not ran:
        return 1

    if args.regen:
        REPORT.write_text(stdout)
        print(f"wrote {REPORT.relative_to(REPO_ROOT)}")
        print(
            f"     tier={report.get('tier')} "
            f"met={report.get('t1_met_count')}/{report.get('t1_item_count')} "
            f"(source_doc={report.get('source_doc')})"
        )
        return 0 if ok else 1

    ok = check_no_stale(report) and ok
    ok = check_drift(report) and ok

    print(
        f"     tier={report.get('tier')} "
        f"met={report.get('t1_met_count')}/{report.get('t1_item_count')} "
        f"(source_doc={report.get('source_doc')})"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
