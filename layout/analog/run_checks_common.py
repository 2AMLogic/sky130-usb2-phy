"""Shared runner for the per-leaf `layout/analog/<block>/run_checks.py` entry points.

Each leaf directory keeps a thin `run_checks.py` that builds a `LeafConfig` and calls
`main(cfg)`; the command `python3 layout/analog/<block>/run_checks.py [--record]` is
unchanged. Shared code, per-leaf outputs: the reports, GDS, requests and append-only
records stay in the leaf (and flow/analog-layout-<block>/); only this logic is shared
(operator ruling on #238, which covers #233).

Six steps, every one driven through `klt` (never a raw `klayout`):

  1. `gen.py --check`  the committed GDS is what the generator emits.
  2. `klt drc`         klt's curated sky130 deck          -> drc-report.json
  3. `klt drc`         the PDK-native sky130A_mr.drc deck -> drc-native-report.json
  4. `klt lvs`         the PDK's sky130.lvs runset vs the leaf's reference netlist
                                                          -> lvs-report.json
  5. `klt lvs`         curated sky130, MOS fingers combined and geometry compared
  6. `klt erc`         supply islands + well/substrate ties -> erc-supply-report.json

The reports are `klt`'s own JSON, written verbatim: each working report beside the leaf
GDS, and with `--record` a frozen copy under flow/analog-layout-<block>/artifacts/<id>/
written from the same invocation's stdout bytes, never from the working file, which an
overlapping run can overwrite (#1043). The PDK tree is resolved by
`flow/run_flow.py`'s `resolve_pdk_root`, which refuses a tree whose open_pdks
revision differs from the repo's pin (sim/corners.json, #151).

`--record` mints one append-only record under flow/analog-layout-<block>/ (see
flow/README.md, "Analog layout records"). Its `supersedes` names the newest
existing record, or the one `--supersedes RECORD_ID` names: a forked chain has
several standing tips and one re-run retires only the record it names. This module's path and digest are
deliberately NOT in a record's `provenance.inputs` (they are the same list as before
the extraction). Exit codes: 0 mandatory checks passed and curated comparison completed, 1 a check failed, 2 the
environment failed.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
FLOW_DIR = REPO_ROOT / "flow"
sys.path.insert(0, str(FLOW_DIR))

import run_flow  # noqa: E402  (resolve_pdk_root, git_revision, rebuild_manifest)
from record_projections import (  # noqa: E402
    ANALOG_CURATED_LVS_REQUEST_FILENAME,
    ANALOG_REPORT_FILENAMES as REPORTS,
    RECORD_KIND_ANALOG_LAYOUT as RECORD_KIND,
    RECORD_SCHEMA,
    SKY130_ERC_DECK,
    SUPPLY_SHORT_RULE,
    TIE_RULE,
    analog_erc_fields,
    format_record_meta,
    is_pinned_erc_deck,
    rows_of_rule,
    supply_net_correspondence,
)

# Appended, never inserted at the front: `sim/check_records.py` would shadow
# the flow lint for anything that imports it by name.
sys.path.append(str(REPO_ROOT / "sim"))
from harness.integrity import prefixed_sha256_bytes as sha256_bytes  # noqa: E402
from harness.integrity import prefixed_sha256_file as sha256_file  # noqa: E402

# The PDK-native deck is run with every rule group on except the seal ring (this is a
# block, not a die) and floating-metal (a die-level fill check). The category count is
# the deck's own, from its first run's `coverage.rule_categories`; `klt drc` accepts a
# zero-finding native run as clean only against that assertion.
NATIVE_DECK = "libs.tech/klayout/drc/sky130A_mr.drc"
NATIVE_DECK_VARS = {
    "feol": "true",
    "beol": "true",
    "offgrid": "true",
    "seal": "false",
    "floating_met": "false",
    "thr": "2",
}
NATIVE_RULE_CATEGORIES = 244
ERC_DECK = SKY130_ERC_DECK["name"]
ERC_PDK = "sky130"
ERC_SUBSTRATE_WORK_ID = "erc.supply_short.substrate"
SKY130_ISOLATION_LAYERS = {
    "dnwell": {"layer": "64/18", "role": "substrate_isolation"},
    "nwell": {"layer": "64/20", "role": "nwell_ring_and_well_body"},
}


@dataclass
class LeafConfig:
    """Everything that differs between leaves. Prose fields are inserted verbatim."""

    here: Path                      # the leaf directory (Path(__file__).resolve().parent)
    issue: int
    supply_nets: tuple[str, str]    # the two nets the ERC island check expects (1 island each)
    claim_subject: str              # "the first analog leaf's" / "this leaf's" / ...
    bulk_note_tail: str             # sentence tail after "still extracted and compared"
    doc: str = ""                   # the wrapper's __doc__ (first line used for --help)
    inputs_after_common: list[str] = field(default_factory=list)  # after gen_common.py
    derive_lvs_reference: Callable[[], str] | None = None

    @property
    def block(self) -> str:
        return self.here.name

    @property
    def experiment(self) -> str:
        return f"analog-layout-{self.block}"

    @property
    def rel(self) -> str:
        return self.here.relative_to(REPO_ROOT).as_posix()

    @property
    def gds(self) -> str:
        return f"{self.rel}/{self.block}.gds"

    @property
    def netlist(self) -> str:
        return f"design/netlist/{self.block}.spice"

    @property
    def generator(self) -> str:
        return f"{self.rel}/gen.py"

    @property
    def erc_spec(self) -> str:
        return f"{self.rel}/erc-supply-spec.json"

    @property
    def lvs_request(self) -> str:
        return f"{self.rel}/request-lvs.json"


def se_receiver_config(here: Path, doc: str) -> LeafConfig:
    """Build the physical-check configuration for either single-ended receiver."""
    return LeafConfig(
        here=here,
        issue=221,
        supply_nets=("VDD", "VSS"),
        claim_subject="this leaf's",
        bulk_note_tail=(
            " -- the runset's MOS4 and resistor-with-bulk "
            "device classes carry B / W -- so the matched devices include their bulk nets."
        ),
        doc=doc,
        inputs_after_common=["layout/analog/gen_se_receiver.py"],
    )


def log(msg: str) -> None:
    print(msg, flush=True)


def erc_argv(cfg: LeafConfig) -> list[str]:
    return [
        "erc", cfg.gds, cfg.erc_spec, "--top", cfg.block,
        "--deck", ERC_DECK, "--pdk", ERC_PDK,
    ]


def erc_findings(rep: dict, supply_nets: tuple[str, str]) -> list[str]:
    failures: list[str] = []
    if (
        rep.get("erc_status") != "clean"
        or rep.get("erc_finding_count") != 0
        or rep.get("erc_findings")
    ):
        failures.append(
            f"ERC erc_status {rep.get('erc_status')!r} with "
            f"{rep.get('erc_finding_count')!r} finding(s): {rep.get('erc_findings')}"
        )
    islands = {n["name"]: n["matched_islands"] for n in rep.get("nets", [])}
    sa, sb = supply_nets
    if islands != {sa: 1, sb: 1}:
        failures.append(f"ERC supply islands {islands} (want {sa} and {sb} exactly 1 each)")
    cov = rep.get("erc_coverage") or {}
    checked = cov.get("checked") or []
    skipped = cov.get("skipped") or []
    inapplicable = cov.get("inapplicable") or []
    if not any(str(c).startswith(TIE_RULE) for c in checked):
        failures.append(f"ERC checked no erc.missing_tie ({skipped})")
    ties_skipped = rows_of_rule(skipped, TIE_RULE)
    if ties_skipped:
        failures.append(f"ERC skipped tie check(s): {ties_skipped}")
    if ERC_SUBSTRATE_WORK_ID not in checked:
        failures.append(
            f"ERC did not check {ERC_SUBSTRATE_WORK_ID} (inapplicable: {inapplicable})"
        )
    short_inapp = rows_of_rule(inapplicable, SUPPLY_SHORT_RULE)
    if short_inapp:
        failures.append(f"ERC supply_short inapplicable: {short_inapp}")
    deck = (rep.get("provenance") or {}).get("deck")
    if not isinstance(deck, dict) or not str(deck.get("name") or "").strip() or not str(deck.get("content_hash") or "").strip():
        failures.append(f"ERC missing verifiable provenance.deck identity ({deck!r})")
    elif not is_pinned_erc_deck(deck):
        failures.append(
            f"ERC provenance.deck {deck.get('name')!r} {deck.get('content_hash')!r} is not the "
            f"pinned {ERC_DECK!r} deck {SKY130_ERC_DECK['content_hash']!r}; its isolation verdict earns no credit"
        )
    return failures


def measure_isolation_layers(gds_path: Path, top: str, erc_spec_path: Path) -> dict:
    import klayout.db as kdb

    ly = kdb.Layout()
    ly.read(str(gds_path))
    cell = ly.cell(top)
    if cell is None:
        raise SystemExit(f"top cell {top!r} not found in {gds_path}")
    scale = ly.dbu * ly.dbu
    measured: dict[str, dict] = {}
    for name, info in SKY130_ISOLATION_LAYERS.items():
        layer_num, dtype = (int(part) for part in info["layer"].split("/"))
        idx = ly.find_layer(layer_num, dtype)
        if idx is None:
            measured[name] = {
                "layer": info["layer"],
                "role": info["role"],
                "shape_count": 0,
                "merged_polygons": 0,
                "area_um2": 0.0,
            }
        else:
            raw = kdb.Region(cell.begin_shapes_rec(idx))
            merged = raw.merged()
            measured[name] = {
                "layer": info["layer"],
                "role": info["role"],
                "shape_count": raw.count(),
                "merged_polygons": merged.count(),
                "area_um2": round(merged.area() * scale, 4),
            }
    spec = json.loads(erc_spec_path.read_text(encoding="utf-8"))
    isolation_boxes_declared = any(
        bool(tie.get("isolation_boxes")) for tie in spec.get("ties", []) if isinstance(tie, dict)
    )
    return {
        "deck_family": ERC_DECK,
        "substrate_isolation_needs_nwell_ring": True,
        "isolation_boxes_declared": isolation_boxes_declared,
        "layers": measured,
    }


@dataclass(frozen=True)
class KltReport:
    """One `klt` stage's stdout: the JSON its checks read and the bytes written for it."""

    report: dict
    raw: bytes


def klt(args: list[str], env: dict[str, str], out: Path) -> tuple[int, KltReport]:
    """Run one `klt` verb from the repo root; write its stdout verbatim to `out`.

    `args` are the stage's own arguments; `--format json` is added here because
    the stdout is always parsed as JSON.
    """
    argv = ["klt", *args, "--format", "json"]
    log(f"    $ {shlex.join(argv)}")
    proc = subprocess.run(argv, cwd=REPO_ROOT, env=env, capture_output=True, encoding="utf-8")
    if not proc.stdout.strip():
        raise SystemExit(f"klt {args[0]} wrote no JSON (rc={proc.returncode}): {proc.stderr[-800:]}")
    raw = proc.stdout.encode("utf-8")
    if not raw.endswith(b"\n"):
        raw += b"\n"
    out.write_bytes(raw)
    return proc.returncode, KltReport(json.loads(proc.stdout), raw)


@dataclass(frozen=True)
class NativeLvsRequest:
    raw: dict
    reference: str
    content_hash: str
    generated_dest: Path | None = None


def load_native_lvs_request(cfg: LeafConfig) -> NativeLvsRequest:
    request_path = REPO_ROOT / cfg.lvs_request
    raw_bytes = request_path.read_bytes()
    content_hash = sha256_bytes(raw_bytes)
    raw = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{cfg.lvs_request}: expected a JSON object")
    reference_section = raw.get("reference")
    if not isinstance(reference_section, dict):
        raise ValueError(f"{cfg.lvs_request}: missing 'reference' object")
    raw_ref = reference_section.get("netlist")
    if not isinstance(raw_ref, str) or not raw_ref or raw_ref != raw_ref.strip():
        raise ValueError(f"{cfg.lvs_request}: missing non-empty string 'reference.netlist'")
    if "\\" in raw_ref or "\x00" in raw_ref or raw_ref.endswith("/"):
        raise ValueError(
            f"{cfg.lvs_request}: reference.netlist must be a repo-relative POSIX file path: {raw_ref!r}"
        )
    rel_candidate = Path(raw_ref)
    if rel_candidate.is_absolute() or ".." in rel_candidate.parts:
        raise ValueError(
            f"{cfg.lvs_request}: reference.netlist must be a repo-relative path without '..': {raw_ref!r}"
        )
    repo_root = REPO_ROOT.resolve()
    candidate = repo_root / rel_candidate
    resolved = candidate.resolve()
    if not resolved.is_relative_to(repo_root) or resolved == repo_root:
        raise ValueError(f"{cfg.lvs_request}: reference.netlist escapes the repository: {raw_ref!r}")

    generated_dest: Path | None = None
    if cfg.derive_lvs_reference is not None:
        leaf_dir = cfg.here.resolve()
        source_netlist = (repo_root / cfg.netlist).resolve()
        if candidate.is_symlink():
            raise ValueError(
                f"{cfg.lvs_request}: generated reference destination cannot be a symlink: {raw_ref!r}"
            )
        if resolved == source_netlist or (candidate.exists() and candidate.samefile(source_netlist)):
            raise ValueError(
                f"{cfg.lvs_request}: generated reference destination cannot overwrite source netlist {cfg.netlist!r}"
            )
        if rel_candidate.parent.as_posix() != cfg.rel or resolved.parent != leaf_dir:
            raise ValueError(
                f"{cfg.lvs_request}: generated reference destination must stay inside {cfg.rel!r}: {raw_ref!r}"
            )
        if resolved.suffix != ".spice":
            raise ValueError(
                f"{cfg.lvs_request}: generated reference destination must be a .spice file: {raw_ref!r}"
            )
        if resolved.is_dir():
            raise ValueError(
                f"{cfg.lvs_request}: generated reference destination cannot be a directory: {raw_ref!r}"
            )
        generated_dest = candidate

    return NativeLvsRequest(
        raw=raw,
        reference=rel_candidate.as_posix(),
        content_hash=content_hash,
        generated_dest=generated_dest,
    )


def run_all(
    cfg: LeafConfig,
    env: dict[str, str],
    pdk_root: str,
    *,
    native_lvs: NativeLvsRequest,
) -> tuple[dict[str, KltReport], list[str]]:
    """Run steps 1-6 against the validated `native_lvs` request.

    Returns ({stage: report}, [failure messages]). The request is the one
    `load_native_lvs_request` validated, not a re-read of the file: the LVS
    run and the record then cannot disagree about the reference.
    """
    failures: list[str] = []
    reports: dict[str, KltReport] = {}

    log("  [1/6] generator reproduces the committed GDS")
    gen = subprocess.run([sys.executable, str(cfg.here / "gen.py"), "--check"], capture_output=True, text=True)
    if gen.returncode != 0:
        failures.append(f"gen.py --check: {gen.stdout.strip()}")

    log("  [2/6] klt drc, curated sky130 deck")
    rc, rep = klt(["drc", "--deck", "sky130", cfg.gds, "--top", cfg.block], env, cfg.here / REPORTS["drc_curated"])
    reports["drc_curated"] = rep
    if rep.report.get("status") != "clean":
        failures.append(f"curated DRC status {rep.report.get('status')!r} (rc={rc})")

    log("  [3/6] klt drc, PDK-native sky130A_mr.drc")
    native_args = ["drc", cfg.gds, "--top", cfg.block, "--engine", "klayout", "--pdk", "sky130A",
                   "--deck-file", f"{pdk_root}/sky130A/{NATIVE_DECK}",
                   "--expect-rule-categories", str(NATIVE_RULE_CATEGORIES)]
    for name, value in NATIVE_DECK_VARS.items():
        native_args += ["--deck-var", f"{name}={value}"]
    rc, rep = klt(native_args, env, cfg.here / REPORTS["drc_native"])
    reports["drc_native"] = rep
    if rep.report.get("status") != "clean":
        failures.append(f"native DRC status {rep.report.get('status')!r} (rc={rc})")

    log("  [4/6] klt lvs, PDK runset sky130.lvs")
    if cfg.derive_lvs_reference is not None:
        if native_lvs.generated_dest is None:
            raise ValueError(f"{cfg.lvs_request}: missing validated generated reference destination")
        dest = native_lvs.generated_dest
        # Replace the directory entry so regeneration never truncates a shared inode.
        with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
            staged = Path(scratch) / dest.name
            staged.write_text(cfg.derive_lvs_reference(), encoding="utf-8")
            staged.replace(dest)
    request = {k: v for k, v in native_lvs.raw.items() if k != "_comment"}
    request["layout"] = {**request["layout"], "file": str(REPO_ROOT / request["layout"]["file"])}
    request["reference"] = {**request["reference"], "netlist": str(REPO_ROOT / native_lvs.reference)}
    request["deck_file"] = request["deck_file"].replace("$PDK_ROOT", pdk_root)
    with tempfile.TemporaryDirectory(prefix="klt-lvs-request-") as scratch:
        scratch_request = Path(scratch) / "request-lvs.json"
        scratch_request.write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
        rc, rep = klt(["lvs", str(scratch_request)], env, cfg.here / REPORTS["lvs"])
    reports["lvs"] = rep
    # The runset writes its extracted netlist next to the input layout, not into klt's
    # scratch directory (klayout-tools#3752 notes the same side effect). It is a by-product.
    (cfg.here / f"{cfg.block}_extracted.cir").unlink(missing_ok=True)
    if rep.report.get("status") != "match":
        failures.append(f"LVS status {rep.report.get('status')!r} (rc={rc})")

    log("  [5/6] klt lvs, curated sky130 against the design netlist")
    curated_path = cfg.here / ANALOG_CURATED_LVS_REQUEST_FILENAME
    rc, rep = klt(["lvs", str(curated_path)], env, cfg.here / REPORTS["lvs_curated"])
    reports["lvs_curated"] = rep
    status = rep.report.get("status")
    if rep.report.get("engine") != "klayout" or (rc, status) not in {(0, "match"), (3, "mismatch")}:
        failures.append(f"lvs_curated: no completed curated LVS comparison (status={status!r}, rc={rc})")
    else:
        log(f"    lvs_curated: {status}, devices {rep.report['counts']['devices']}")

    log("  [6/6] klt erc, supply islands, ties and substrate isolation")
    rc, rep = klt(erc_argv(cfg), env, cfg.here / REPORTS["erc"])
    reports["erc"] = rep
    failures.extend(erc_findings(rep.report, cfg.supply_nets))
    return reports, failures


# --------------------------------------------------------------------------
# The record
# --------------------------------------------------------------------------
def build_meta(
    cfg: LeafConfig,
    reports: dict[str, dict],
    pdk_root: str,
    record_id: str,
    supersedes: str | None,
    *,
    native_lvs: NativeLvsRequest,
    git_revision: str,
) -> dict:
    drc, nat, lvs, erc = (reports[k] for k in ("drc_curated", "drc_native", "lvs", "erc"))
    cov = drc["coverage"]
    lvs_runset = lvs["provenance"]["runset"]
    native_deck = Path(pdk_root) / "sky130A" / NATIVE_DECK
    erc_cov = erc["erc_coverage"]
    erc_fields = analog_erc_fields(erc)
    lvs_cur = reports["lvs_curated"]
    pin_path = "sim/pdk-pins.json"
    pin_bytes = (REPO_ROOT / pin_path).read_bytes()
    pin = json.loads(pin_bytes.decode("utf-8"))["current"]
    extra_lvs_inputs = [native_lvs.reference] if native_lvs.reference != cfg.netlist else []
    inputs = [
        cfg.gds, cfg.generator, "layout/analog/gen_common.py", *cfg.inputs_after_common,
        cfg.netlist, *extra_lvs_inputs, cfg.erc_spec, cfg.lvs_request,
        f"{cfg.rel}/{ANALOG_CURATED_LVS_REQUEST_FILENAME}", pin_path,
    ]
    gds_sha256 = sha256_bytes((REPO_ROOT / cfg.gds).read_bytes())
    input_hashes = {
        cfg.lvs_request: native_lvs.content_hash,
        cfg.gds: gds_sha256,
        pin_path: sha256_bytes(pin_bytes),
    }
    return {
        "schema": RECORD_SCHEMA,
        "record_kind": RECORD_KIND,
        "record_id": record_id,
        "experiment": cfg.experiment,
        "block": cfg.block,
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_revision": git_revision,
        "supersedes": supersedes,
        "design": {
            "block": cfg.block,
            "netlist": cfg.netlist,
            "gds": cfg.gds,
            "generator": cfg.generator,
            "anchors_design_claim": False,
            "claim_note": (
                f"This record supplies {cfg.claim_subject} physical evidence. The block manifest selects "
                "frozen reports for the partition, and the pinned signoff grader evaluates them."
            ),
        },
        "reproducibility": {
            "generator": cfg.generator,
            "gds_sha256": gds_sha256,
            "regenerated_identical": True,
        },
        "stages": {
            "drc_curated": {
                "status": drc["status"],
                "violation_count": drc["violation_count"],
                "deck": {"name": drc["provenance"]["deck"]["name"], "content_hash": drc["provenance"]["deck"]["content_hash"]},
                "coverage": {
                    "layers_in_stream_without_rules": cov["layers_in_stream_without_rules"],
                    "rules_checked_count": len(cov["rules_checked"]),
                    "rules_skipped": cov["rules_skipped"],
                    "deck_scope": cov["deck_scope"],
                    "unmodeled_rules": cov["unmodeled_rules"],
                    "voltage_domain_warnings": cov["voltage_domain_warnings"],
                },
            },
            "drc_native": {
                "status": nat["status"],
                "violation_count": nat["violation_count"],
                "engine": nat["engine"],
                "deck_file": f"sky130A/{NATIVE_DECK}",
                "deck_sha256": sha256_file(native_deck),
                "deck_vars": NATIVE_DECK_VARS,
                "expected_rule_categories": NATIVE_RULE_CATEGORIES,
                "declared_rule_categories": len(nat["coverage"]["rule_categories"]),
            },
            "lvs": {
                "status": lvs["status"],
                "engine": lvs["engine"],
                "reference": native_lvs.reference,
                "counts": lvs["counts"],
                "device_census": lvs["device_census"],
                "warnings_only_mismatches": [m for m in lvs["mismatches"] if m.get("severity") == "warning"],
                "mismatch_count": lvs["mismatch_count"],
                "body_verification": lvs["body_verification"],
                "body_verification_note": (
                    "null: the klayout-runset engine does not compute it. The bulk terminal is "
                    "still extracted and compared" + cfg.bulk_note_tail
                ),
                "power_connectivity": {
                    "status": lvs["power_connectivity"]["status"],
                    "reason": lvs["power_connectivity"]["reason"],
                },
                "runset": {
                    "name": lvs["provenance"]["deck"]["name"],
                    "content_hash": lvs["provenance"]["deck"]["content_hash"],
                    "deck_vars": lvs_runset["deck_vars"],
                    "klayout_application_version": lvs_runset["klayout_application_version"],
                },
                "declared_not_recognized_count": len(lvs["coverage"]["declared_not_recognized"]),
            },
            "lvs_curated": {
                "engine": lvs_cur["engine"],
                "reference": cfg.netlist,
                "status": lvs_cur["status"],
                "counts": lvs_cur["counts"],
                "category_error_counts": lvs_cur["category_error_counts"],
                "supply_net_correspondence": supply_net_correspondence(lvs_cur, cfg.supply_nets),
                "power_connectivity": {
                    "status": lvs_cur["power_connectivity"]["status"],
                    "reason": lvs_cur["power_connectivity"]["reason"],
                },
            },
            "erc": {
                "status": erc["status"],
                "erc_status": erc_fields["erc_status"],
                "erc_finding_count": erc_fields["erc_finding_count"],
                "spec_sha256": erc_fields["spec_sha256"],
                "deck": erc_fields["deck"],
                "supply_islands": erc_fields["supply_islands"],
                "ties_checked": erc_fields["ties_checked"],
                "ties_skipped": erc_fields["ties_skipped"],
                "ties_checked_by_well_assertion": erc_cov["checked_by_well_assertion"],
                "supply_short_checked": erc_fields["supply_short_checked"],
                "supply_short_inapplicable": erc_fields["supply_short_inapplicable"],
                "checked_by_assertion": erc_fields["checked_by_assertion"],
                "layers_in_stream_without_declaration": erc_cov.get("layers_in_stream_without_declaration", []),
                "substrate_bodies": erc_fields["substrate_bodies"],
                "isolation_layers": measure_isolation_layers(
                    REPO_ROOT / cfg.gds, cfg.block, REPO_ROOT / cfg.erc_spec
                ),
                "status_note": (
                    "the overall status is clean_partial because the antenna table has no met3 "
                    "limit (antenna coverage.skipped: missing_antenna_limit); item 11 is graded "
                    "from the supply findings, not from this status."
                ),
            },
        },
        "provenance": {
            "klt_version": drc["provenance"]["klt_version"],
            "klayout_version": drc["provenance"]["klayout_version"],
            "pdk": {"name": "sky130A", "open_pdks_commit": pin["open_pdks_commit"]},
            "inputs": [
                {"path": p, "content_hash": input_hashes.get(p) or sha256_file(REPO_ROOT / p)}
                for p in inputs
            ],
            "artifacts": [],
        },
        "tool_gaps": [],
    }


def render_record(cfg: LeafConfig, meta: dict) -> str:
    st = meta["stages"]
    drc, nat, lvs, lvs_cur, erc = (
        st["drc_curated"], st["drc_native"], st["lvs"], st["lvs_curated"], st["erc"]
    )
    cov = drc["coverage"]
    counts = lvs["counts"]
    cur_devices = lvs_cur["counts"]["devices"]
    iso = erc["isolation_layers"]
    dnw = iso["layers"]["dnwell"]
    nw = iso["layers"]["nwell"]
    cur_supply_corr = ", ".join(
        f"`{r['layout']}` -> `{r['reference']}` (pin={r['pin']})"
        for r in lvs_cur["supply_net_correspondence"]
    )
    return f"""{format_record_meta(meta)}

# {meta['record_id']}

Physical checks of the `{meta['block']}` layout leaf (issue #{cfg.issue}), generated by
`{cfg.rel}/run_checks.py` from the committed GDS.
Every `klt` JSON envelope is committed verbatim under
`flow/{cfg.experiment}/artifacts/{meta['record_id']}/`.

**Scope.** {meta['design']['claim_note']}

## Layout

`{meta['design']['gds']}` (`sha256:{meta['reproducibility']['gds_sha256'].split(':')[1]}`) is emitted by
`{meta['design']['generator']}`; regenerating it reproduces that hash byte for byte.
All devices are drawn for sky130 from `{meta['design']['netlist']}`; no gf180 geometry is used.

## DRC

- **Curated deck** (`klt drc --deck sky130`): `status: {drc['status']}`, {drc['violation_count']} violations.
  Deck content hash `{drc['deck']['content_hash']}`.
  - `layers_in_stream_without_rules`: {', '.join(cov['layers_in_stream_without_rules'])}
  - `rules_skipped`: {len(cov['rules_skipped'])} of the deck's rules (layers absent from the stream), {cov['rules_checked_count']} rules checked
  - `deck_scope`: {', '.join(cov['deck_scope'])}
  - `unmodeled_rules` ({len(cov['unmodeled_rules'])}): {', '.join(cov['unmodeled_rules'])}
  - `voltage_domain_warnings`: {json.dumps(cov['voltage_domain_warnings'])}
- **PDK-native deck** (`klt drc --engine klayout`, `{nat['deck_file']}`, `{nat['deck_sha256']}`):
  `status: {nat['status']}`, {nat['violation_count']} violations, against
  `--expect-rule-categories {nat['expected_rule_categories']}` ({nat['declared_rule_categories']} declared). This is the
  stronger check: the curated deck cannot see the 5V (`hvi`) rule columns, the native one does.
  It is not a foundry signoff run.

## LVS

`klt lvs` engine `{lvs['engine']}`, runset `{lvs['runset']['name']}` (`{lvs['runset']['content_hash']}`),
deck vars {json.dumps(lvs['runset']['deck_vars'])}, standalone klayout {lvs['runset']['klayout_application_version']}.

- `status: {lvs['status']}`; devices {counts['devices']['matched']}/{counts['devices']['reference']}, nets {counts['nets']['matched']}/{counts['nets']['reference']}, pins {counts['pins']['matched']}/{counts['pins']['reference']}
- warnings-only mismatches: {json.dumps(lvs['warnings_only_mismatches']) if lvs['warnings_only_mismatches'] else 'none'}
- `body_verification`: {json.dumps(lvs['body_verification'])} -- {lvs['body_verification_note']}
- `power_connectivity`: `{lvs['power_connectivity']['status']}` -- {lvs['power_connectivity']['reason']}
- {lvs['declared_not_recognized_count']} runset device classes are declared but not present in this block (not a gap for this block).

Curated sky130 LVS reads `{cfg.netlist}` directly. Layout / reference / matched
device counts are reported by the comparison below.

| Curated comparison | Status | Layout | Reference | Matched |
|---|---|---:|---:|---:|
| {REPORTS['lvs_curated']} | {lvs_cur['status']} | {cur_devices['layout']} | {cur_devices['reference']} | {cur_devices['matched']} |

- curated LVS supply-net correspondence (used by item 11): {cur_supply_corr}
- curated LVS `power_connectivity` (separate from ERC and supply-net correspondence): `{lvs_cur['power_connectivity']['status']}` -- {lvs_cur['power_connectivity']['reason']}

## ERC (supply, T1 item 11)

`klt erc` (`--deck {ERC_DECK} --pdk {ERC_PDK}`) overall `status: {erc['status']}`, `erc_status: {erc['erc_status']}`, {erc['erc_finding_count']} findings.
{erc['status_note']}

- deck: `{erc['deck']['name']}` (`{erc['deck']['content_hash']}`); supply spec `{cfg.erc_spec}` (`{erc['spec_sha256']}`)
- supply islands: {json.dumps(erc['supply_islands'])} (`{cfg.supply_nets[0]}` and `{cfg.supply_nets[1]}` one island each)
- `erc.missing_tie` checked: {', '.join(erc['ties_checked'])}; skipped: {json.dumps(erc['ties_skipped']) if erc['ties_skipped'] else 'none'}
- `erc.supply_short` checked: {', '.join(erc['supply_short_checked'])}; inapplicable: {json.dumps(erc['supply_short_inapplicable']) if erc['supply_short_inapplicable'] else 'none'}; `checked_by_assertion`: {json.dumps(erc['checked_by_assertion'])}
- isolation layers evaluated by `{iso['deck_family']}` (`substrate_isolation_needs_nwell_ring: {str(iso['substrate_isolation_needs_nwell_ring']).lower()}`, `isolation_boxes_declared: {str(iso['isolation_boxes_declared']).lower()}`):
  - `dnwell` (`{dnw['layer']}`): {dnw['shape_count']} shape(s), {dnw['merged_polygons']} merged polygon(s), {dnw['area_um2']} um^2
  - `nwell` (`{nw['layer']}`): {nw['shape_count']} shape(s), {nw['merged_polygons']} merged polygon(s), {nw['area_um2']} um^2
- measured `substrate_bodies`: {json.dumps(erc['substrate_bodies'])}
- `layers_in_stream_without_declaration`: {json.dumps(erc['layers_in_stream_without_declaration'])}
- the substrate tie is graded by the region assertion `well_complement_of: [nwell]`
  (`checked_by_well_assertion`: {json.dumps(erc['ties_checked_by_well_assertion'])}), not by a drawn well layer.
"""


def resolve_supersedes(records_dir: Path, requested: str | None = None) -> str | None:
    """The existing record a new record names in `supersedes`: the newest, or `requested`.

    A leaf whose chain has forked (issue #438) keeps several standing tips, and the
    lint asks freshness of each, so a re-run retires only the tip its record names.
    A requested id must be a record of this leaf: an unknown one would stand as a
    new tip while the stale one it was meant to replace stays standing.
    """
    existing = sorted(p.stem for p in records_dir.glob("*.md"))
    if requested is None:
        return existing[-1] if existing else None
    if requested not in existing:
        raise ValueError(f"--supersedes {requested!r}: no such record under {records_dir}")
    return requested


def mint_record(
    cfg: LeafConfig,
    reports: dict[str, KltReport],
    pdk_root: str,
    *,
    native_lvs: NativeLvsRequest,
    supersedes: str | None = None,
) -> Path:
    """Mint the record, freezing each report from the stdout its checks read.

    The working reports are never read back here: by minting time an overlapping
    run may have rewritten them, and a frozen artifact must be the bytes of the
    invocation that passed (#1043).
    """
    records_dir = FLOW_DIR / cfg.experiment / "records"
    records_dir.mkdir(parents=True, exist_ok=True)
    prior = resolve_supersedes(records_dir, supersedes)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    git_revision = run_flow.git_revision()
    record_id = f"{stamp}-{git_revision[:7]}-{cfg.block}"
    meta = build_meta(
        cfg,
        {stage: rep.report for stage, rep in reports.items()},
        pdk_root,
        record_id,
        prior,
        native_lvs=native_lvs,
        git_revision=git_revision,
    )
    art_dir = FLOW_DIR / cfg.experiment / "artifacts" / record_id
    art_dir.mkdir(parents=True, exist_ok=True)
    for stage, name in REPORTS.items():
        (art_dir / name).write_bytes(reports[stage].raw)
        meta["provenance"]["artifacts"].append(
            {
                "path": (art_dir / name).relative_to(REPO_ROOT).as_posix(),
                "content_hash": sha256_bytes(reports[stage].raw),
            }
        )
    record = records_dir / f"{record_id}.md"
    record.write_text(render_record(cfg, meta), encoding="utf-8")
    run_flow.rebuild_manifest(records_dir)
    return record


def main(cfg: LeafConfig) -> int:
    ap = argparse.ArgumentParser(description=(cfg.doc or __doc__).splitlines()[0])
    ap.add_argument("--record", action="store_true", help="also mint the append-only record")
    ap.add_argument(
        "--supersedes",
        metavar="RECORD_ID",
        help="with --record: name this existing record in `supersedes` instead of the newest",
    )
    args = ap.parse_args()
    if args.supersedes is not None and not args.record:
        ap.error("--supersedes requires --record")

    env = dict(os.environ, PDK="sky130A")
    try:
        pdk_root = run_flow.resolve_pdk_root(env)
    except run_flow.StageError as exc:
        print(f"environment: {exc}", file=sys.stderr)
        return 2
    if not pdk_root:
        print("environment: no sky130A PDK found; see docs/environment-setup.md", file=sys.stderr)
        return 2

    try:
        native_lvs = load_native_lvs_request(cfg)
        if args.supersedes is not None:
            resolve_supersedes(FLOW_DIR / cfg.experiment / "records", args.supersedes)
    except ValueError as exc:
        print(f"configuration: {exc}", file=sys.stderr)
        return 2

    reports, failures = run_all(cfg, env, pdk_root, native_lvs=native_lvs)
    if failures:
        print("\nFAILED:\n  " + "\n  ".join(failures))
        return 1
    log("\nmandatory checks passed. Curated LVS " + reports["lvs_curated"].report["status"])
    if args.record:
        record = mint_record(
            cfg, reports, pdk_root, native_lvs=native_lvs, supersedes=args.supersedes
        )
        log(f"record: {record.relative_to(REPO_ROOT)}")
    return 0
