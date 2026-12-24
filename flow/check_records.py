#!/usr/bin/env python3
"""Lint for this repo's digital-flow evidence records.

`flow/README.md` is the authoritative statement of the convention; this file
is its enforcement. Where the two disagree, README.md wins and this file is
the thing that gets fixed.

The three conditions this lint exists to fail on -- the ones issue #11 names
explicitly -- are:

  1. A record missing a required field.
  2. An existing record that was edited or deleted (the append-only rule).
  3. A record whose corner set is a subset of the committed matrix with no
     stated justification.

It additionally enforces four rules the convention needs in order to mean
anything (each is reported under its own check name so a failure is never
ambiguous about which rule it broke):

  4. Freshness -- a recorded input hash must still match the file it names.
  5. The timing gate -- a negative WNS needs an explicit written waiver, and
     OpenSTA's unconstrained sentinel is never a pass.
  6. DRC deck pinning -- a DRC record's deck content hash must equal the hash
     `flow/drc-deck-coverage.json` enumerates gaps for, and the record must
     carry that enumeration.
  7. Request validity -- every committed `flow/request-*.json` must parse and
     carry the fields its stage actually needs; the real top's P&R request
     must declare its clocks exactly once, as the scalar pair or as the
     gating STA template's own clock list and groups (issue #863).
  8. Analog layout records (`record_kind: "analog-layout"`, issue #167) -- a
     clean layout record must say what its DRC deck did not look at, LVS must
     be a match with nothing but warnings, the supply nets must each be one
     island with their ties actually checked, and the PDK must be the pinned one.
  9. Physical records of the real top (`record_kind: "physical"`, issue #117)
     -- every verdict, count and coverage figure must equal the committed
     `klt` envelope the record cites; both clock domains must be constrained;
     and item-5 eligibility is refused on any sentinel, coverage gap or
     negative margin. A failed corner is evidence, not a finding.
 10. Post-layout verification records of the real top (`record_kind:
     "postlayout-verification"`, issue #209) -- every verdict, count and
     hash must equal the committed envelope the record cites; the layout
     inputs must be the ones the named `physical` record wrote; the cited
     functional-verification run must be SDF-annotated and must be exactly
     the full suite minus the measured white-box failures; and the
     per-clock-domain SDF coverage is re-derived from the committed netlist
     and SDF. A failed cited run is evidence, not a finding.

Pure standard library, no `klt` and no PDK required, so CI can run it on
every PR without provisioning an EDA toolchain. `--klt-check` opts into the
deeper tier (re-verifying committed `klt` reports through `klt drc --check` /
`klt lvs --check`) when a toolchain happens to be present.

Exit codes: 0 clean, 1 one or more findings, 2 usage/internal error.
"""

from __future__ import annotations

import argparse
import errno
import fnmatch
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FLOW_DIR = REPO_ROOT / "flow"

sys.path.insert(0, str(FLOW_DIR))
from record_projections import supply_net_correspondence  # noqa: E402  (path set above on purpose)

# The append-only base-ref rule has one implementation for every evidence tree
# in this repo (issue #276); `sim/harness/` is where this repo keeps the shared
# evidence machinery, as scripts/check_artifact_manifests.py does too.
# Appended, never inserted at the front: `sim/` has a `check_records.py` of its
# own, and putting it ahead of this file's own directory would shadow this
# module for anything that imports it by name.
sys.path.append(str(REPO_ROOT / "sim"))

from harness import append_only as ao  # noqa: E402

RECORD_SCHEMA = "usb2phy.flow.record/1"

# OpenSTA reports 1e+39 when a design has no constrained timing path at all.
# It is a positive number, so a naive `wns >= 0` gate reads it as an enormous
# margin. Anything at or beyond this magnitude is the sentinel, not a slack.
UNCONSTRAINED_SENTINEL_FLOOR = 1e30

RECORD_ID_RE = re.compile(
    r"^(?P<date>\d{8})-(?P<time>\d{6})-(?P<sha>[0-9a-f]{7,40})-(?P<corner>[A-Za-z0-9_]+)$"
)

# Dotted paths into a record's `record-meta` JSON block. A missing path, or a
# `None` where `None` is not allowed, is condition 1.
REQUIRED_FIELDS: tuple[tuple[str, bool], ...] = (
    # (dotted path, may_be_null)
    ("schema", False),
    ("record_id", False),
    ("experiment", False),
    ("corner", False),
    ("created_utc", False),
    ("git_revision", False),
    ("supersedes", True),
    ("design.hdl_toplevel", False),
    ("design.sources", False),
    ("design.anchors_design_claim", False),
    ("corner_matrix.committed", False),
    ("corner_matrix.run", False),
    ("corner_matrix.subset_justification", True),
    ("timing.corner", False),
    ("timing.worst_slack_ns", False),
    ("timing.total_negative_slack_ns", False),
    ("timing.verdict", False),
    ("timing.waiver", True),
    ("timing.note", False),
    ("stages.synthesize.status", False),
    ("stages.synthesize.instance_count", False),
    ("stages.place_and_route.status", False),
    ("stages.place_and_route.stage_reached", False),
    ("stages.place_and_route.gds_path", False),
    ("stages.extract.status", False),
    ("stages.lvs.status", False),
    ("stages.lvs.engine", False),
    ("stages.lvs.warnings_only_mismatches", False),
    ("stages.drc.status", False),
    ("stages.drc.violation_count", False),
    ("stages.drc.deck.name", False),
    ("stages.drc.deck.content_hash", False),
    ("stages.drc.deck.known_coverage_gaps", False),
    ("stages.drc.coverage.rules_skipped", False),
    ("stages.drc.coverage.layers_in_stream_without_rules", False),
    ("provenance.klt_version", False),
    ("provenance.klayout_version", False),
    ("provenance.openroad_version", False),
    ("provenance.pdk", False),
    ("provenance.inputs", False),
    ("provenance.artifacts", False),
    ("tool_gaps", False),
)

VALID_TIMING_VERDICTS = {"pass", "fail", "waived", "unconstrained"}

# --------------------------------------------------------------------------
# Synthesis-only records (experiment `utmi-top`, issue #104)
#
# A record normally describes the whole six-stage flow and `REQUIRED_FIELDS`
# demands a result for every stage. A synthesis-only record declares
# `"record_kind": "synthesis-only"` and is held to `SYNTH_ONLY_REQUIRED_FIELDS`
# instead. It is NOT a relaxed full-flow record: every stage after synthesis
# must be present and explicitly `{"status": "not_run", "reason": ...}` with
# no result fields, and there is no `timing` verdict at all (the unconstrained
# sentinel means "STA ran and found no path", which is not "STA did not run").
# Anything else is a finding, so a synthesis-only record cannot smuggle in, or
# imply, a place-and-route / timing / LVS / DRC result that was never produced.
# --------------------------------------------------------------------------
RECORD_KIND_SYNTH_ONLY = "synthesis-only"
RECORD_KIND_ANALOG_LAYOUT = "analog-layout"
# Stages 2-6 of the real top, driven by flow/run_physical_utmi_top.py (issue
# #117). The synthesis-only records in the same experiment directory stay
# standing: a physical record never supersedes one, and its `supersedes` chain
# runs through physical records only (`run_flow.latest_record_of_kind`).
RECORD_KIND_PHYSICAL = "physical"
# Post-layout verification of the real top (issue #209), driven by
# flow/postlayout_verify_utmi_top.py. Supersedes within its own kind only, like
# the physical records: it re-verifies the layout a physical record produced
# and never replaces that record.
RECORD_KIND_POSTLAYOUT = "postlayout-verification"
VALID_RECORD_KINDS = {
    RECORD_KIND_SYNTH_ONLY,
    RECORD_KIND_ANALOG_LAYOUT,
    RECORD_KIND_PHYSICAL,
    RECORD_KIND_POSTLAYOUT,
}

SYNTH_ONLY_REQUIRED_FIELDS: tuple[tuple[str, bool], ...] = (
    ("schema", False),
    ("record_kind", False),
    ("record_id", False),
    ("experiment", False),
    ("corner", False),
    ("created_utc", False),
    ("git_revision", False),
    ("supersedes", True),
    ("design.hdl_toplevel", False),
    ("design.sources", False),
    ("design.anchors_design_claim", False),
    ("design.clock_note", False),
    ("corner_matrix.committed", False),
    ("corner_matrix.run", False),
    ("corner_matrix.subset_justification", True),
    ("stages.synthesize.status", False),
    ("stages.synthesize.instance_count", False),
    ("stages.synthesize.flip_flop_count", False),
    ("stages.synthesize.area_um2", False),
    ("stages.synthesize.instance_counts_by_type", False),
    ("stages.synthesize.area_by_cell_um2", False),
    ("stages.synthesize.netlist.path", False),
    ("stages.synthesize.netlist.sha256", False),
    ("stages.synthesize.reproduction.byte_identical", False),
    ("stages.synthesize.reproduction.normalisation", False),
    ("stages.gate_level_functional_verification.status", False),
    ("stages.gate_level_functional_verification.test_count", False),
    ("stages.gate_level_functional_verification.passed_count", False),
    ("stages.gate_level_functional_verification.failed_count", False),
    ("stages.gate_level_functional_verification.failing_tests", False),
    ("provenance.klt_version", False),
    ("provenance.pdk", False),
    ("provenance.inputs", False),
    ("provenance.artifacts", False),
    ("tool_gaps", False),
)

# --------------------------------------------------------------------------
# Analog layout records (experiment `analog-layout-<block>`, issue #167)
#
# One record per physical-check run of one analog leaf's layout. There is no
# corner and no timing: the record is addressed by its block name (the last
# field of the record id) and is held to what DRC, LVS and ERC each report.
# --------------------------------------------------------------------------
ANALOG_LAYOUT_REQUIRED_FIELDS: tuple[tuple[str, bool], ...] = (
    ("schema", False),
    ("record_kind", False),
    ("record_id", False),
    ("experiment", False),
    ("block", False),
    ("created_utc", False),
    ("git_revision", False),
    ("supersedes", True),
    ("design.block", False),
    ("design.netlist", False),
    ("design.gds", False),
    ("design.generator", False),
    ("design.anchors_design_claim", False),
    ("design.claim_note", False),
    ("reproducibility.generator", False),
    ("reproducibility.gds_sha256", False),
    ("reproducibility.regenerated_identical", False),
    ("stages.drc_curated.status", False),
    ("stages.drc_curated.violation_count", False),
    ("stages.drc_curated.deck.name", False),
    ("stages.drc_curated.deck.content_hash", False),
    ("stages.drc_curated.coverage.layers_in_stream_without_rules", False),
    ("stages.drc_curated.coverage.rules_skipped", False),
    ("stages.drc_curated.coverage.deck_scope", False),
    ("stages.drc_curated.coverage.voltage_domain_warnings", False),
    ("stages.drc_native.status", False),
    ("stages.drc_native.violation_count", False),
    ("stages.drc_native.deck_sha256", False),
    ("stages.drc_native.expected_rule_categories", False),
    ("stages.drc_native.declared_rule_categories", False),
    ("stages.lvs.status", False),
    ("stages.lvs.engine", False),
    ("stages.lvs.counts", False),
    ("stages.lvs.warnings_only_mismatches", False),
    ("stages.lvs.mismatch_count", False),
    ("stages.lvs.body_verification", True),
    ("stages.lvs.body_verification_note", False),
    ("stages.lvs.power_connectivity.status", False),
    ("stages.erc.status", False),
    ("stages.erc.erc_finding_count", False),
    ("stages.erc.supply_islands", False),
    ("stages.erc.ties_checked", False),
    ("stages.erc.ties_skipped", False),
    ("provenance.klt_version", False),
    ("provenance.klayout_version", False),
    ("provenance.pdk.open_pdks_commit", False),
    ("provenance.inputs", False),
    ("provenance.artifacts", False),
    ("tool_gaps", False),
)

# Stages a synthesis-only record must declare as not run, and the only keys
# such a declaration may carry.
SYNTH_ONLY_NOT_RUN_STAGES = ("place_and_route", "sta", "extract", "lvs", "drc")
NOT_RUN_KEYS = {"status", "reason"}
# Timing result fields that may never appear in a synthesis-only record.
TIMING_RESULT_KEYS = {"verdict", "worst_slack_ns", "total_negative_slack_ns", "waiver"}

# --------------------------------------------------------------------------
# Physical records of the real top (experiment `utmi-top`, issue #117)
#
# Stages 2-6 ran, synthesis did not (the committed netlist is the input), so a
# physical record carries every full-flow field except `stages.synthesize.*`,
# plus what the two-clock timing coverage, the supply-to-signal check, the ERC
# read and the item-5 eligibility rule each need. It is NOT a relaxed
# full-flow record: `check_physical` re-reads the committed envelopes and
# refuses any verdict, count or coverage figure the envelopes do not carry.
# --------------------------------------------------------------------------
PHYSICAL_TOP = "usb_utmi_top"
PHYSICAL_CLOCK_DOMAINS = ("clk_144", "clk_utmi")
PHYSICAL_LAYOUT_COPIES = (
    "layout/usb_utmi_top.gds",
    "layout/usb_utmi_top.def",
    "layout/usb_utmi_top.asbuilt.v",
    "layout/usb_utmi_top.extracted.spice",
)
PHYSICAL_ENVELOPES = (
    "place-and-route-report.json",
    "sta-report.json",
    "sta-clk_144-report.json",
    "sta-clk_utmi-report.json",
    "sta-cdc-report.json",
    "extract-report.json",
    "lvs-report.json",
    "drc-report.json",
)
PHYSICAL_REQUESTS = (
    "request-par.json",
    "request-sta.json",
    "request-sta-clk_144.json",
    "request-sta-clk_utmi.json",
    "request-sta-cdc.json",
    "invocation-extract.json",
    "request-lvs.json",
    "invocation-drc.json",
)
PHYSICAL_REQUIRED_FIELDS: tuple[tuple[str, bool], ...] = tuple(
    (dotted, nullable)
    for dotted, nullable in REQUIRED_FIELDS
    if not dotted.startswith("stages.synthesize.")
) + (
    ("record_kind", False),
    ("design.netlist.path", False),
    ("design.netlist.sha256", False),
    ("timing.worst_hold_slack_ns", False),
    ("timing.total_negative_hold_slack_ns", False),
    ("timing.hold_verdict", False),
    ("timing.coverage.clock_domains", False),
    ("timing.coverage.clocks_applied", False),
    ("timing.coverage.clock_groups", False),
    ("timing.coverage.timing_status", False),
    ("timing.coverage.constraint_completeness", False),
    ("timing.coverage.cdc", False),
    ("timing.coverage.corner_eligible", False),
    ("timing.coverage.item_5_eligible", False),
    ("timing.coverage.note", False),
    ("stages.place_and_route.power", False),
    ("stages.place_and_route.clock_roots", False),
    ("stages.sta.status", False),
    ("stages.sta.timing_status", False),
    ("stages.sta.clock_targets", False),
    ("stages.sta_clk_144.worst_slack_ns", False),
    ("stages.sta_clk_utmi.worst_slack_ns", False),
    ("stages.sta_cdc.worst_slack_ns", False),
    ("stages.lvs.supply_to_signal_pairings", False),
    ("stages.drc.deck.content_hash", False),
    ("stages.erc.status", False),
    ("provenance.klt_version_by_stage", False),
)

# --------------------------------------------------------------------------
# Post-layout verification records of the real top (experiment `utmi-top`,
# issue #209)
#
# T1 item 7 (digital): the UTMI cocotb suite re-run on the committed as-built
# netlist with back-annotated post-route delays, driven by
# flow/postlayout_verify_utmi_top.py. No stage of the six-stage flow ran, so
# the record carries no `timing` block and no `stages.synthesize` /
# `place_and_route` / `lvs` / `drc` result at all; what it carries is the
# three stages that produce and consume the SDF, each held by
# `check_postlayout` to its own committed envelope. The cited run's SDF
# annotation, its test selection and its per-domain coverage are re-derived
# from the envelopes, never trusted from the record.
# --------------------------------------------------------------------------
POSTLAYOUT_ENVELOPES = (
    "extract-parasitics-report.json",
    "sta-sdf-report.json",
    "functional-verification-full-suite-report.json",
    "functional-verification-report.json",
)
POSTLAYOUT_REQUESTS = (
    "invocation-extract-parasitics.json",
    "request-sta-sdf.json",
    "request-postlayout-fv-full-suite.json",
    "request-postlayout-fv.json",
)
POSTLAYOUT_LAYOUT_OUTPUTS = (
    "layout/usb_utmi_top.spef",
    "layout/usb_utmi_top.sdf",
)
POSTLAYOUT_REQUIRED_FIELDS: tuple[tuple[str, bool], ...] = (
    ("schema", False),
    ("record_kind", False),
    ("record_id", False),
    ("experiment", False),
    ("corner", False),
    ("created_utc", False),
    ("git_revision", False),
    ("supersedes", True),
    ("design.hdl_toplevel", False),
    ("design.sources", False),
    ("design.anchors_design_claim", False),
    ("design.netlist.path", False),
    ("design.netlist.sha256", False),
    ("design.netlist.physical_record", False),
    ("design.layout.gds.path", False),
    ("design.layout.gds.sha256", False),
    ("design.layout.def.path", False),
    ("design.layout.def.sha256", False),
    ("corner_matrix.committed", False),
    ("corner_matrix.run", False),
    ("corner_matrix.subset_justification", True),
    ("stages.parasitics_extract.status", False),
    ("stages.parasitics_extract.input_content_hash", False),
    ("stages.parasitics_extract.spef.path", False),
    ("stages.sta_sdf.status", False),
    ("stages.sta_sdf.spef.sha256", False),
    ("stages.sta_sdf.sdf.path", False),
    ("stages.sta_sdf.sdf.sha256", False),
    ("stages.sta_sdf.clock_targets", False),
    ("stages.sta_sdf.spef_annotation.annotation_complete", False),
    ("stages.functional_verification.status", False),
    ("stages.functional_verification.test_count", False),
    ("stages.functional_verification.passed_count", False),
    ("stages.functional_verification.failed_count", False),
    ("stages.functional_verification.skipped_count", False),
    ("stages.functional_verification.failing_tests", False),
    ("stages.functional_verification.sdf.annotated", False),
    ("stages.functional_verification.sdf.file.sha256", False),
    ("stages.functional_verification.sdf.dropped", False),
    ("stages.functional_verification.design_under_test.path", False),
    ("stages.functional_verification.design_under_test.sha256", False),
    ("stages.functional_verification.testcase_selection.excluded", False),
    ("stages.functional_verification.clock_domain_coverage.clock_domains", False),
    ("stages.functional_verification.cdc_disclosure", False),
    ("stages.functional_verification_full_suite.status", False),
    ("stages.functional_verification_full_suite.test_count", False),
    ("stages.functional_verification_full_suite.passed_count", False),
    ("stages.functional_verification_full_suite.failed_count", False),
    ("stages.functional_verification_full_suite.skipped_count", False),
    ("stages.functional_verification_full_suite.failing_tests", False),
    ("stages.functional_verification_full_suite.sdf.annotated", False),
    ("provenance.klt_version", False),
    ("provenance.klt_version_by_stage", False),
    ("provenance.klayout_version", False),
    ("provenance.openroad_version", False),
    ("provenance.pdk", False),
    ("provenance.inputs", False),
    ("provenance.artifacts", False),
    ("tool_gaps", False),
    ("claims.post_layout_functional", False),
)

# Committed request documents, and the fields each one must actually carry for
# the stage it drives to be reproducible from the file alone.
REQUEST_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "request-synth-utmi_stub.json": (
        "schema",
        "engine",
        "sources",
        "hdl_toplevel",
        "pdk.cell_library",
        "pdk.corner",
    ),
    "request-par-utmi_stub.json": (
        "schema",
        "engine",
        "netlist",
        "hdl_toplevel",
        "pdk.cell_library",
        "pdk.corner",
        "floorplan.method",
        "io.layer_h",
        "io.layer_v",
        # Without `power`, `klt place-and-route` generates no PDN at all: every
        # standard cell's VPWR/VGND pin belongs to no net, no tapcells are
        # inserted, and LVS's signal-only compare still reports `match`
        # because its gate-level-verilog reference carries no supply pins.
        # Requiring these three here is what stops that hole reappearing
        # silently in this template (issue #59).
        "power.power_net",
        "power.ground_net",
        "power.straps",
        "constraints.clock_port",
        "constraints.clock_period_ns",
        "seed",
        "target_stage",
    ),
    "request-sta-utmi_stub.json": (
        "schema",
        "def",
        "hdl_toplevel",
        "pdk.cell_library",
        "pdk.corner",
        "constraints.clock_port",
        "constraints.clock_period_ns",
    ),
    "request-extract-utmi_stub.json": (
        "schema",
        "file",
        "deck",
        "top",
        "output",
        "abstract_cells",
    ),
    "request-lvs-utmi_stub.json": (
        "schema",
        "engine",
        "layout.netlist",
        "layout.top",
        "reference.netlist",
        "reference.top",
        "reference.form",
        "reference.library",
        # Omitted, `klt lvs` still runs the power/ground check, but only as a
        # *relative* one: every instance's same-named pin must reach the same
        # net as every other instance's. That passes on a design where all of
        # them agree on the wrong net -- which is exactly how the pre-#59
        # evidence came to correspond `VGND` to the signal net `TXREADY` while
        # reporting `match`. Naming the nets makes it absolute: each supply
        # pin must reach the net the P&R request's `power` block declares.
        "options.power_connectivity.expected_nets",
    ),
    "request-drc-utmi_stub.json": (
        "schema",
        "file",
        "deck",
        "engine",
    ),
}

# The two forms `klt place-and-route` takes a clock declaration in: one clock
# as a scalar pair, or a list of clocks with their asynchronous groups. klt's
# CLI reference makes the list "mutually exclusive with both scalar clock
# fields", and `clock_groups` names ports out of `clocks`, so it belongs to
# the list form.
SCALAR_CLOCK_FIELDS: tuple[str, ...] = ("constraints.clock_port", "constraints.clock_period_ns")
LIST_CLOCK_FIELDS: tuple[str, ...] = ("constraints.clocks", "constraints.clock_groups")

# Request documents that belong to one experiment and are only required (and
# only validated) when that experiment is in scope.
EXPERIMENT_REQUEST_REQUIREMENTS: dict[str, dict[str, tuple[str, ...]]] = {
    "utmi-top": {
        "request-synth-usb_utmi_top.json": (
            "schema",
            "engine",
            "sources",
            "hdl_toplevel",
            "pdk.cell_library",
            "pdk.corner",
            "constraints.clock_period_ns",
        ),
        # Stage 2-6 templates for the real top (issue #116): same field
        # requirements as the stub's, so the PDN and LVS power gate cannot be
        # silently dropped from them.
        **{
            name.replace("utmi_stub", "usb_utmi_top"): fields
            for name, fields in REQUEST_REQUIREMENTS.items()
            if not name.startswith(("request-synth-", "request-sta-"))
        },
        # The P&R template keeps every inherited field but the stub's scalar
        # clock pair (issue #863). A design with two clock domains declares
        # them as a list, which is judged by `REQUEST_CLOCK_REFERENCES`'s
        # rule below and not by this field list.
        "request-par-usb_utmi_top.json": tuple(
            field
            for field in REQUEST_REQUIREMENTS["request-par-utmi_stub.json"]
            if field not in SCALAR_CLOCK_FIELDS
        ),
        # The real top has two clock domains (issue #117). The gating STA
        # template declares both and separates them into asynchronous groups;
        # the CDC probe declares both with no groups; the two readouts are
        # single-clock requests in the stub's shape.
        "request-sta-usb_utmi_top.json": (
            "schema",
            "def",
            "hdl_toplevel",
            "pdk.cell_library",
            "pdk.corner",
            "constraints.clocks",
            "constraints.clock_groups",
        ),
        "request-sta-clk_144-usb_utmi_top.json": REQUEST_REQUIREMENTS["request-sta-utmi_stub.json"],
        "request-sta-clk_utmi-usb_utmi_top.json": REQUEST_REQUIREMENTS["request-sta-utmi_stub.json"],
        "request-sta-cdc-usb_utmi_top.json": (
            "schema",
            "def",
            "hdl_toplevel",
            "pdk.cell_library",
            "pdk.corner",
            "constraints.clocks",
        ),
        # Post-layout verification (issue #209): the parasitics extraction that
        # writes the SPEF, and the STA session that writes the SDF from it.
        # `sdf` and `spef` are required so the request cannot silently degrade
        # to an unannotated delay file (klt refuses `sdf` without `spef`; the
        # lint refuses a template that drops either). Both clocks and the
        # asynchronous groups are required for the same reason as the gating
        # STA template: the SDF is written by a session that has the whole
        # design under constraint.
        "request-extract-parasitics-usb_utmi_top.json": (
            "schema",
            "file",
            "deck",
            "top",
            "abstract_cells",
            "def_net_names",
            "def_net_connections",
            "def_pins",
            "parasitics",
            "spef",
        ),
        "request-sta-sdf-usb_utmi_top.json": (
            "schema",
            "def",
            "hdl_toplevel",
            "pdk.cell_library",
            "pdk.corner",
            "spef",
            "sdf",
            "constraints.clocks",
            "constraints.clock_groups",
        ),
    },
}

# Requests that must declare their clocks in the list form, each mapped to the
# template that list must equal (issue #863). The real top's P&R template
# carries the gating STA template's own `clocks` and `clock_groups`, so
# place-and-route and timing analysis cannot declare different domains. The
# scalar pair is refused here (issue #557): it names one clock, and a domain
# place-and-route is not told about is routed as an ordinary net with no
# clock tree, which is how `ss_n40C_1v60` came to fail hold on the 30 MHz
# domain's reset-removal path.
REQUEST_CLOCK_REFERENCES: dict[str, str] = {
    "request-par-usb_utmi_top.json": "request-sta-usb_utmi_top.json",
}


class Findings:
    """Collects failures, each tagged with the check that produced it.

    Warnings are a separate channel: they mark shapes the evidence should not
    gain *again* (issue #442's forked supersede chains and duplicate same-sha
    tips) but that committed append-only history already legitimately holds,
    so they never turn the lint red.
    """

    def __init__(self) -> None:
        self.items: list[tuple[str, str]] = []
        self.warnings: list[tuple[str, str]] = []

    def add(self, check: str, message: str) -> None:
        self.items.append((check, message))

    def warn(self, check: str, message: str) -> None:
        """Record a warning; unlike `add`, this never affects the exit code."""
        self.warnings.append((check, message))

    def __bool__(self) -> bool:
        return bool(self.items)

    def report(self, stream=sys.stdout) -> None:
        if not self.items:
            return
        width = max(len(check) for check, _ in self.items)
        for check, message in self.items:
            print(f"  [{check.ljust(width)}]  {message}", file=stream)

    def report_warnings(self, stream=sys.stdout) -> None:
        if not self.warnings:
            return
        width = max(len(check) for check, _ in self.warnings)
        for check, message in self.warnings:
            print(f"  [{check.ljust(width)}]  {message}", file=stream)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def check_provenance_paths(meta: dict, path: Path, findings: Findings) -> None:
    """Every provenance entry that carries a `path` carries a string (issue #710).

    `check_hashed_entries` joins each path onto the repo root and the record
    checks key their lookups by it, so a list or an object there raised before
    the report printed. Said once per entry here, for every record whether or
    not it stands: a superseded record's inputs are never re-hashed, so the
    hash loop is not always reached to say it. The hash loop and the lookups
    (`hashes_by_path`) then pass such an entry by. An entry with no `path` at
    all stays `check_hashed_entries`' finding.
    """
    provenance = meta.get("provenance")
    for field in ("inputs", "artifacts"):
        entries = provenance.get(field) if isinstance(provenance, dict) else None
        if not isinstance(entries, list):
            continue
        for index, entry in enumerate(entries):
            if isinstance(entry, dict) and "path" in entry and not isinstance(entry["path"], str):
                findings.add(
                    "provenance",
                    f"{path.name}: provenance.{field}[{index}].path must be a string, "
                    f"got {entry['path']!r}",
                )


def hashes_by_path(entries) -> dict[str, str]:
    """`{path: content_hash}` over the entries that carry a string `path`.

    A wrong-typed `path` is `check_provenance_paths`' finding and is left out
    here, so a lookup built on the result can neither raise on an unhashable
    key nor match one.
    """
    if not isinstance(entries, list):
        return {}
    return {
        entry["path"]: entry.get("content_hash")
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("path"), str)
    }


def check_hashed_entries(
    entries: list,
    record_name: str,
    field: str,
    tag: str,
    findings: Findings,
    *,
    exempt=None,
    keep=None,
    kept=None,
    observed=None,
    use_observed_existence=False,
) -> set[str]:
    """Verify each `{path, content_hash}` provenance entry against the tree.

    The one hash loop every record kind shares: a malformed entry, a vanished
    file, or a hash mismatch is reported under `tag`, with `field` named so
    the operator knows which provenance list to fix. `exempt(rel_path)`
    suppresses only the mismatch finding (e.g. a superseded record's frozen
    netlist); the file must exist either way. Return the exempt paths whose
    bytes have been replaced, so callers do not read them as historical data.

    A path in `keep` is read once, whole, when `kept` is given: its digest is
    taken from those bytes and they are handed back as `kept[path]`, so a
    caller that also parses the file compares the very bytes it just verified
    (issues #652 and #686). Each citation of that path is checked against the
    same digest. `observed` maps a cited path to its previously read digest
    (issue #705). With `use_observed_existence`, an observed digest also
    establishes that the file existed, and an observed `None` means it was
    missing (issue #714). Other files use a live existence check and stream
    through `sha256_file` when a digest is needed. An entry whose `path` is
    not a string is `check_provenance_paths`' finding and is not hashed.
    """
    noun = {"inputs": "input", "artifacts": "artifact"}[field]
    replaced = set()
    observed = observed or {}
    retained_digests: dict[str, str | None] = dict(observed)
    for entry in entries:
        if not isinstance(entry, dict) or "path" not in entry or "content_hash" not in entry:
            findings.add(
                tag,
                f"{record_name}: provenance.{field} entry must carry `path` and `content_hash`: "
                f"{entry!r}",
            )
            continue
        rel = entry["path"]
        if not isinstance(rel, str):
            continue  # named by check_provenance_paths
        target = REPO_ROOT / rel
        has_observed_existence = use_observed_existence and rel in observed
        if not has_observed_existence and not target.exists():
            actual = None
        elif rel in retained_digests:
            actual = retained_digests[rel]
        elif kept is not None and str(rel) in (keep or ()):
            kept[str(rel)] = data = target.read_bytes()
            actual = "sha256:" + hashlib.sha256(data).hexdigest()
            retained_digests[rel] = actual
        else:
            actual = sha256_file(target)
        if actual is None:
            findings.add(
                tag,
                f"{record_name}: provenance {noun} {rel} no longer exists -- "
                "the record cites a file that is gone",
            )
            continue
        if actual != entry["content_hash"]:
            if exempt and exempt(rel):
                replaced.add(rel)
                continue
            findings.add(
                tag,
                f"{record_name}: provenance {noun} {rel} has changed since this record was "
                f"written (recorded {entry['content_hash']}, now {actual}) -- "
                "the record is stale; re-run the flow and mint a new record",
            )
    return replaced


def dotted_get(data, path: str):
    """Fetch `a.b.c` out of nested dicts. Raises KeyError if any hop is absent."""
    node = data
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(path)
        node = node[part]
    return node


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_json_bytes(data: bytes):
    """`load_json` over bytes already read: the same UTF-8 text handle, so the
    parse -- and every decode or JSON error -- is what opening the file gives."""
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8") as handle:
        return json.load(handle)


def cited_paths(entries: list) -> set[str]:
    """The original path strings of entries eligible for the hash loop."""
    return {
        entry["path"]
        for entry in entries
        if isinstance(entry, dict)
        and "content_hash" in entry
        and isinstance(entry.get("path"), str)
    }


def observed_citation_digests(
    snapshots: Sequence[FlowDocument | RequestSnapshot],
    citations: Iterable[str],
) -> dict[str, str]:
    """Map citations of already-read files to the digests of those reads.

    Every snapshot keeps the same two lookups, `targets_by_path` (each path it
    loaded, resolved) and `digests_by_target`. A citation can use a load
    path, the resolved target, or another path that resolves to that target;
    citations of other files are left to the hash loop.

    `snapshots` is in rising precedence: where more than one read the file a
    citation names, the last one's digest is the citation's, whether it is
    named by its load path, its target or an alias.

    One pass serves every snapshot (issue #790): a citation is resolved, and
    its original spelling checked for existence, at most once for all of
    them. The check is needed because resolution may collapse ".." after a
    non-directory component. The pass lives one record: the next record
    resolves again, so a path changed in between is observed.
    """
    observed = {}
    for rel in citations:
        cited = REPO_ROOT / rel
        target: Path | None = None
        # Cleared once the citation is known to name no target by resolving:
        # it does not resolve, or its original spelling does not exist.
        by_resolution = True
        for snapshot in reversed(snapshots):
            digest = snapshot.digests_by_target.get(snapshot.targets_by_path.get(cited, cited))
            if digest is None:
                if not by_resolution:
                    continue
                if target is None:
                    try:
                        target = cited.resolve(strict=True)
                    except (OSError, RuntimeError, ValueError):
                        by_resolution = False
                        continue  # The hash loop handles paths that cannot be resolved.
                digest = snapshot.digests_by_target.get(target)
                if digest is None:
                    continue
                # Resolution may collapse ".." after a non-directory component.
                by_resolution = cited.exists()
                if not by_resolution:
                    continue
            observed[rel] = digest
            break
    return observed


# The PDK pin document every analog layout record cites (rule 4 hashes it)
# and is judged by (rule 9f parses it): the one input two rules read, so it
# gets one reader.
ANALOG_PDK_PINS_REL = "sim/pdk-pins.json"
ANALOG_PDK_PINS = REPO_ROOT / ANALOG_PDK_PINS_REL


class PdkPinSnapshot:
    """`sim/pdk-pins.json` as one lint invocation read it: once, on demand.

    `main` creates one per invocation and hands it to the rules that need the
    file. Rule 4 compares every citation of the file against `digest`, and
    rule 9f judges a recorded open_pdks commit against `document`; both derive
    from the same bytes, so a pin file replaced mid-lint cannot satisfy one
    check and betray the other (issue #714). Nothing is read until a rule
    asks: a lint that cites the file nowhere -- a digital-only run -- never
    opens it.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = ANALOG_PDK_PINS if path is None else path
        self._digest: str | None = None
        self._document: object = None
        self._read = False

    def _load(self) -> None:
        """Read, digest and parse the file the first time a rule asks for it."""
        if self._read:
            return
        self._read = True
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return
        self._digest = "sha256:" + hashlib.sha256(data).hexdigest()
        try:
            self._document = load_json_bytes(data)
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._document = None

    @property
    def exists(self) -> bool:
        """The file was there when read."""
        return self.digest is not None

    @property
    def digest(self) -> str | None:
        """`sha256:<hex>` of the bytes read, or `None` when the file was gone."""
        self._load()
        return self._digest

    @property
    def document(self) -> object:
        """The parsed pin document, whatever JSON type it is; `None` when the
        file was gone or its bytes do not decode."""
        self._load()
        return self._document

    def observed(self, citations: Iterable[str]) -> dict[str, str | None]:
        """Map each spelling of a pin citation to the first read's result."""
        pin = Path(ANALOG_PDK_PINS_REL)
        citations = {rel for rel in citations if Path(rel) == pin}
        return dict.fromkeys(citations, self.digest) if citations else {}


# The committed SPEF every post-layout record of the real top cites as an
# artifact and no check parses: the artifact hash loop only digests it.
POSTLAYOUT_SPEF_REL = POSTLAYOUT_LAYOUT_OUTPUTS[0]


class PostlayoutSpefSnapshot:
    """`layout/usb_utmi_top.spef` as one lint invocation read it: once, on demand.

    `main` creates one per invocation and hands it to the post-layout check.
    Every post-layout record of the real top cites the same committed SPEF as
    an artifact, and the artifact hash loop only digests it, so the first
    record to cite it supplies its digest -- or that the file is missing --
    to the hash loop for every record. Each record still compares that digest
    with its own pin, a missing file is still reported for every citing
    record, and a superseded record's mismatch keeps its exemption; a SPEF
    rebuilt mid-lint can no longer be judged one way for one record and
    another way for the next (issue #828). The SDF and the envelopes are not
    shared this way: each record's hash pass retains their bytes for the
    checks that parse them (issues #686 and #703). Nothing is read until a
    record cites the file, and the observation lives one `main` call -- a
    later invocation reads the file again. The path is resolved when the
    snapshot is made, against the repo root the lint runs with, as the hash
    loop resolves each citation, and the file is looked for as the loop looks
    for any artifact: one that is not there is a missing artifact, not an
    error.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = REPO_ROOT / POSTLAYOUT_SPEF_REL if path is None else path
        self._digest: str | None = None
        self._read = False

    def _load(self) -> None:
        """Look for the file and digest it the first time a record cites it."""
        if self._read:
            return
        self._read = True
        if self.path.exists():
            self._digest = sha256_file(self.path)

    @property
    def digest(self) -> str | None:
        """`sha256:<hex>` of the bytes read, or `None` when the file was gone."""
        self._load()
        return self._digest

    def observed(self, entries: list) -> dict[str, str | None]:
        """Map the SPEF's artifact citation to the first read's result.

        `entries` is a record's `provenance.artifacts`. A list that cites the
        SPEF eligible for the hash loop gets `{spef: digest}`, or `{spef:
        None}` when the file was gone: the hash loop then reports the missing
        file for that record as it did before the digest was shared. Any
        other list gets `{}` and reads nothing -- a record that cites no SPEF
        is `check_postlayout`'s own finding.
        """
        if POSTLAYOUT_SPEF_REL not in cited_paths(entries):
            return {}
        return {POSTLAYOUT_SPEF_REL: self.digest}


# The two documents `main` reads before any record is judged: the corner
# matrix every record's `corner_matrix` block answers to, and the deck
# coverage rule 6 pins a DRC record's deck by. Records cite both as inputs.
class FlowDocument:
    """A flow document as one lint invocation read it: once, at startup.

    `main` reads `flow/corners.json` and `flow/drc-deck-coverage.json` before
    the first record is judged and hands each to the rules that need it: the
    corner matrix rule and rule 6 judge `document`, and rule 4 compares every
    citation of the file against `digest`. Both derive from the same bytes,
    so a document replaced mid-lint cannot be applied as one version and
    attested to as another (issue #761).

    The document comes from `--flow-dir`. Citations resolving to that file
    use its first digest. Citations of other files are hashed live.

    `targets_by_path` and `digests_by_target` are what rule 4 looks a
    citation up in, the same two maps `RequestSnapshot` keeps.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.target = path.resolve(strict=True)
        data = self.target.read_bytes()
        self.digest = "sha256:" + hashlib.sha256(data).hexdigest()
        self.document = load_json_bytes(data)
        self.targets_by_path = {path: self.target}
        self.digests_by_target = {self.target: self.digest}


# The RTL sources three digital record checks judge a record's `design.sources`
# against (rule 8d, rule 10a and the post-layout identity check) and that rule
# 4 hashes under every standing record citing one: one reader for the
# directory listing and one for each cited source's bytes.
RTL_SOURCE_DIR = Path("rtl")
RTL_SOURCE_GLOB = "usb_*.v"


def is_rtl_source(rel: str) -> bool:
    """Whether a cited path is an RTL source rule 4 reads once: `rtl/usb_*.v`, by shape.

    Judged on the cited path itself, so equivalent spellings of one source are
    one source, and a file that merely shares the name under another
    directory -- the netlist `design/netlist/usb_utmi_top.v` among them -- is
    not one. It is the same rule `RtlSourceInventory` lists the directory by.
    """
    cited = Path(rel)
    return cited.parent == RTL_SOURCE_DIR and fnmatch.fnmatchcase(cited.name, RTL_SOURCE_GLOB)


class RtlSourceInventory:
    """The repo's `rtl/usb_*.v` sources as one lint invocation saw them: each read once, on demand.

    `main` creates one per invocation and hands it to the checks that read the
    sources. Three digital record checks judge a record's `design.sources`
    against `sources`, the directory listing: rule 8d requires every listed
    source to be named and every named source hashed, and rule 10a and the
    post-layout identity check require `design.sources` to be exactly the
    listed sources, in order. Every digital record is judged against the same
    tree, so a source added or removed while the lint runs cannot be required
    of one record and waived for the next (issue #771).

    Rule 4 asks `observed` for each citation of a source and is handed the
    digest of the invocation's first read of it, or `None` when it was gone
    then, so the standing records citing one source are all judged against
    the same bytes and a source edited while the lint runs cannot pass one of
    them and fail the next (issue #829). Nothing is listed and no source is
    read until a check asks: a lint that judges no digital record never scans
    the directory. The inventory lives one `main` call -- a later invocation
    lists the tree and reads each cited source again.
    """

    def __init__(self) -> None:
        self._sources: list[str] | None = None
        self._digests: dict[Path, str | None] = {}

    def _load(self) -> None:
        """List the directory the first time a check asks for it."""
        if self._sources is None:
            self._sources = sorted(
                p.relative_to(REPO_ROOT).as_posix()
                for p in (REPO_ROOT / RTL_SOURCE_DIR).glob(RTL_SOURCE_GLOB)
            )

    def _digest(self, rel: str) -> str | None:
        """Hash the cited source the first time a citation of it is judged."""
        cited = Path(rel)
        if cited not in self._digests:
            target = REPO_ROOT / rel
            try:
                self._digests[cited] = sha256_file(target) if target.exists() else None
            except FileNotFoundError:
                self._digests[cited] = None
        return self._digests[cited]

    @property
    def sources(self) -> list[str]:
        """The `rtl/usb_*.v` paths, repo-relative and sorted."""
        self._load()
        return self._sources

    def observed(self, citations: Iterable[str]) -> dict[str, str | None]:
        """Map each spelling of an RTL source citation to the first read's result."""
        return {rel: self._digest(rel) for rel in citations if is_rtl_source(rel)}


def extract_record_meta(text: str, path: Path, findings: Findings):
    """Pull the `<!-- record-meta ... -->` JSON block out of a record.

    Returns `None` -- after recording one `record-meta` finding -- when the
    block is missing, unterminated, not valid JSON, or not a JSON object.
    The root shape is checked here because every consumer indexes into the
    metadata: `[]`, `null` or a scalar parses, and would otherwise reach the
    record checks and crash the lint before its report prints.
    """
    start = text.find("<!-- record-meta")
    if start == -1:
        findings.add("record-meta", f"{path.name}: no `<!-- record-meta ... -->` block")
        return None
    end = text.find("-->", start)
    if end == -1:
        findings.add("record-meta", f"{path.name}: unterminated `<!-- record-meta` block")
        return None
    blob = text[start + len("<!-- record-meta") : end]
    try:
        meta = json.loads(blob)
    except ValueError as exc:
        findings.add("record-meta", f"{path.name}: record-meta is not valid JSON: {exc}")
        return None
    if not isinstance(meta, dict):
        findings.add(
            "record-meta",
            f"{path.name}: record-meta must be a JSON object, not {type(meta).__name__}",
        )
        return None
    return meta


def read_record(path: Path) -> tuple[str, str]:
    """Read a record once: `(text, sha256 digest)` from the very same bytes.

    The digest is the form `MANIFEST.sha256` carries and the text is what
    `Path.read_text` would have returned (UTF-8, universal newlines), so the
    parser sees exactly what it always saw -- while a record that changes on
    disk mid-lint can no longer be hashed one way and parsed another.
    """
    data = path.read_bytes()
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8") as handle:
        text = handle.read()
    return text, "sha256:" + hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------
# Nested record-meta shape (issue #693)
#
# `extract_record_meta` guards the root of the block; the blocks inside it are
# read by the record checks through unguarded `.get()` chains, iterations and
# `len()` calls, so a `provenance` of `[]` reached `check_freshness` and killed
# the lint with a traceback before the report printed (46 sites in 9 checks;
# the same failure #684 and #692 fixed for the request and record-meta roots).
#
# `META_SHAPES` lists every block the checks index into without a shape guard
# of their own, and `check_meta_shapes` runs over a record's decoded metadata
# before any check sees it: a block of the wrong shape is one `record-shape`
# finding naming the record and its dotted path, and is then dropped, so each
# check handles it exactly as an absent block -- the case it already reasons
# about. A check with its own guard keeps its diagnostic (for example,
# `corner_matrix.committed` in `check_corner_matrix`). A new unguarded read
# needs its block in the table.
# --------------------------------------------------------------------------
OBJECT = "an object"
ARRAY = "an array"
STRING_ARRAY = "an array of strings"

META_SHAPES: dict[str, str] = {
    "design": OBJECT,
    "design.sources": STRING_ARRAY,
    "design.netlist": OBJECT,
    "design.layout.gds": OBJECT,
    "provenance": OBJECT,
    "provenance.artifacts": ARRAY,
    "stages": OBJECT,
    "stages.synthesize": OBJECT,
    "stages.synthesize.netlist": OBJECT,
    "stages.place_and_route.power": OBJECT,
    "stages.lvs.warnings_only_mismatches": ARRAY,
    "stages.drc.deck": OBJECT,
    "stages.erc.supply_islands": OBJECT,
    "timing": OBJECT,
    "timing.coverage": OBJECT,
    "timing.coverage.clocks_applied": ARRAY,
    "timing.coverage.constraint_completeness": OBJECT,
    "claims": OBJECT,
    "stages.parasitics_extract": OBJECT,
    "stages.parasitics_extract.deck": OBJECT,
    "stages.sta_sdf": OBJECT,
    "stages.sta_sdf.spef": OBJECT,
    "stages.sta_sdf.sdf": OBJECT,
    "stages.sta_sdf.spef_annotation": OBJECT,
    "stages.sta_sdf.constraint_completeness": OBJECT,
    "stages.functional_verification": OBJECT,
    "stages.functional_verification.sdf": OBJECT,
    "stages.functional_verification.sdf.file": OBJECT,
    "stages.functional_verification.design_under_test": OBJECT,
    "stages.functional_verification.testcase_selection": OBJECT,
    "stages.functional_verification.testcase_selection.excluded": ARRAY,
    # `excluded[]` is every object element of `excluded`.
    "stages.functional_verification.testcase_selection.excluded[].reads": ARRAY,
    "stages.functional_verification.clock_domain_coverage": OBJECT,
    "stages.functional_verification.clock_domain_coverage.clock_domains": OBJECT,
    # `clock_domains{}` is every value of `clock_domains`, one per clock.
    "stages.functional_verification.clock_domain_coverage.clock_domains{}": OBJECT,
    "stages.functional_verification_full_suite": OBJECT,
    "stages.functional_verification_full_suite.sdf": OBJECT,
    "stages.functional_verification_full_suite.sdf.file": OBJECT,
    "stages.functional_verification_full_suite.design_under_test": OBJECT,
}
# Where a record kind gives a table path another meaning, and the path is not
# the table's to report for that kind: an analog-layout record names its
# netlist by path, so `design.netlist` is a string there, and a
# synthesis-only record's `timing` is `check_synthesis_only`'s own to guard
# (absent, `null`, or an object carrying no result field).
META_SHAPE_EXEMPT: dict[str, str] = {
    "design.netlist": RECORD_KIND_ANALOG_LAYOUT,
    "timing": RECORD_KIND_SYNTH_ONLY,
}
# Only check_physical reads this echo without a guard. Full-flow records keep
# the original value for check_power_connectivity and its supersession check.
META_SHAPE_ONLY_FOR: dict[str, str] = {
    "stages.place_and_route.power": RECORD_KIND_PHYSICAL,
}


def _shape_targets(
    container, parts: list[str], label: str
) -> list[tuple[dict, str | int, str]]:
    """Every place a table path lands under `container`: `(holder, key, label)` triples.

    `holder[key]` is the block and `label` its dotted path as a reader would
    write it. Each segment names a key of an object; one spelled `name[]`
    steps into every object element of the array `name` (`excluded[].reads`
    reaches `excluded[0].reads`, `excluded[1].reads`, ...) and one spelled
    `name{}` into every value of the object `name` (`clock_domains{}` reaches
    `clock_domains.clk_144`, ...). A segment that meets a missing key, or a
    container of another shape, ends that walk quietly: the block it stopped
    at is another entry's finding, under its own name.
    """
    first, *rest = parts
    name = first.rstrip("[]{}")
    step = first[len(name):]
    if not isinstance(container, dict) or name not in container:
        return []
    value, here = container[name], label + name
    if step == "[]":
        if not isinstance(value, list):
            return []
        children = [(value, i, f"{here}[{i}]") for i in range(len(value))]
    elif step == "{}":
        if not isinstance(value, dict):
            return []
        children = [(value, key, f"{here}.{key}") for key in value]
    elif rest:
        return _shape_targets(value, rest, here + ".") if isinstance(value, dict) else []
    else:
        return [(container, name, here)]
    if not rest:
        return children
    return [
        target
        for holder, key, sub in children
        if isinstance(holder[key], dict)
        for target in _shape_targets(holder[key], rest, sub + ".")
    ]


def _json_type(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "a string"
    return "an array" if isinstance(value, list) else "an object"


def _shape_problem(value, expected: str, label: str) -> str | None:
    """Why `value` at `label` is not of the shape `expected` (`"... must be ..."`), or None.

    A string array names each offending element by its full path
    (`design.sources[0]`), as a reader would write it in the record.
    """
    if expected == OBJECT:
        return None if isinstance(value, dict) else f"must be {expected}, not {_json_type(value)}"
    if not isinstance(value, list):
        return f"must be {expected}, not {_json_type(value)}"
    if expected == ARRAY:
        return None
    bad = [f"{label}[{i}]" for i, item in enumerate(value) if not isinstance(item, str)]
    return f"must be {expected}, but element(s) at {', '.join(bad)} are not strings" if bad else None


def check_meta_shapes(meta: dict, path: Path, findings: Findings) -> None:
    """Drop every wrong-shaped `META_SHAPES` block in a record, reporting each one.

    Runs over a record's decoded metadata before any check reads it, so the
    cross-record checks and the `by_filename` citation lookup, which are built
    from the same metadata, see the same absent block the record's own checks
    do. Afterwards an applicable table path is either absent or has the shape
    the checks assume. The decode site reports metadata with a non-object root.
    """
    if not isinstance(meta, dict):
        return
    kind = meta.get("record_kind")
    for dotted, expected in META_SHAPES.items():
        if dotted in META_SHAPE_EXEMPT and kind == META_SHAPE_EXEMPT[dotted]:
            continue
        if dotted in META_SHAPE_ONLY_FOR and kind != META_SHAPE_ONLY_FOR[dotted]:
            continue
        for holder, key, label in _shape_targets(meta, dotted.split("."), ""):
            problem = _shape_problem(holder[key], expected, label)
            if problem:
                findings.add("record-shape", f"{path.name}: {label} {problem}")
                del holder[key]
# --------------------------------------------------------------------------
# Condition 1 -- required fields
# --------------------------------------------------------------------------
def check_required_fields(meta: dict, path: Path, findings: Findings) -> None:
    kind = meta.get("record_kind")
    if "record_kind" in meta and not isinstance(kind, str):
        findings.add(
            "required-field", f"{path.name}: record_kind must be a string, got {kind!r}"
        )
    elif kind is not None and kind not in VALID_RECORD_KINDS:
        findings.add(
            "required-field",
            f"{path.name}: record_kind {kind!r} is not one of "
            f"{sorted(VALID_RECORD_KINDS)} (omit it for a full-flow record)",
        )
    required = (
        SYNTH_ONLY_REQUIRED_FIELDS
        if kind == RECORD_KIND_SYNTH_ONLY
        else ANALOG_LAYOUT_REQUIRED_FIELDS
        if kind == RECORD_KIND_ANALOG_LAYOUT
        else PHYSICAL_REQUIRED_FIELDS
        if kind == RECORD_KIND_PHYSICAL
        else POSTLAYOUT_REQUIRED_FIELDS
        if kind == RECORD_KIND_POSTLAYOUT
        else REQUIRED_FIELDS
    )
    for dotted, may_be_null in required:
        try:
            value = dotted_get(meta, dotted)
        except KeyError:
            findings.add("required-field", f"{path.name}: missing required field `{dotted}`")
            continue
        if value is None and not may_be_null:
            findings.add(
                "required-field",
                f"{path.name}: required field `{dotted}` is null (null is not allowed here)",
            )
        elif isinstance(value, str) and not value.strip() and not may_be_null:
            findings.add(
                "required-field", f"{path.name}: required field `{dotted}` is empty"
            )

    if meta.get("schema") not in (None, RECORD_SCHEMA):
        findings.add(
            "required-field",
            f"{path.name}: schema is {meta.get('schema')!r}, expected {RECORD_SCHEMA!r}",
        )

    record_id = meta.get("record_id")
    if isinstance(record_id, str):
        if path.stem != record_id:
            findings.add(
                "record-id",
                f"{path.name}: record_id {record_id!r} does not match the filename stem",
            )
        match = RECORD_ID_RE.match(record_id)
        if not match:
            findings.add(
                "record-id",
                f"{path.name}: record_id {record_id!r} does not match "
                "<YYYYMMDD>-<HHMMSS>-<short-sha>-<corner-id>",
            )
        elif kind == RECORD_KIND_ANALOG_LAYOUT:
            # No corner for a layout record: the last field names the block.
            if match.group("corner") != meta.get("block"):
                findings.add(
                    "record-id",
                    f"{path.name}: record_id block field {match.group('corner')!r} "
                    f"does not match `block` ({meta.get('block')!r})",
                )
        elif match.group("corner") != meta.get("corner"):
            findings.add(
                "record-id",
                f"{path.name}: record_id corner field {match.group('corner')!r} "
                f"does not match `corner` ({meta.get('corner')!r})",
            )
    elif record_id is not None:
        findings.add("record-id", f"{path.name}: record_id must be a string, got {record_id!r}")


# --------------------------------------------------------------------------
# Condition 2 -- append-only
# --------------------------------------------------------------------------
class ManifestSnapshot:
    """One experiment's `MANIFEST.sha256` as one lint invocation read it: once, on demand.

    `main` creates one per experiment and hands it to both layers of the
    append-only rule. Layer 2 compares the merge base's entries against
    `parsed.entries`; layer 1 reports `parsed.malformed` by line number and
    verifies `parsed.entries` against the record digests. Both derive from the
    same parse, so a manifest rewritten on disk mid-lint cannot satisfy one
    layer and betray the other (issue #726). `parsed` is `None` when the file
    was not there.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._parsed: ao.ManifestParse | None = None
        self._read = False

    def _load(self) -> None:
        """Read and parse the file the first time a layer asks for it."""
        if self._read:
            return
        self._read = True
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            if exc.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
                return
            raise
        self._parsed = ao.parse_manifest_text(text)

    @property
    def parsed(self) -> ao.ManifestParse | None:
        """The one parse of the file, or `None` when it was not there."""
        self._load()
        return self._parsed


def check_append_only_manifest(
    records_dir: Path,
    digests: dict[str, str],
    findings: Findings,
    manifest: ManifestSnapshot | None = None,
) -> None:
    """Layer 1: every manifest line matches a file on disk, and vice versa.

    `digests` maps each top-level record's name to the digest of its one read
    in `lint_experiment`. A manifest line naming anything the Markdown scan
    does not cover is hashed here, as before.

    `manifest` is the invocation's read of the manifest file, shared with
    layer 2 (issue #726); without one this check takes its own. The grammar is
    the one layer 2 parses with as well (issue #689), so the two layers cannot
    disagree about which digests a manifest declares; the policy stays this
    layer's own: each malformed row is a finding at its line number, and the
    readable entries are still verified. A missing manifest is a finding, not
    an empty manifest.
    """
    manifest_path = records_dir / "MANIFEST.sha256"
    parsed = (ManifestSnapshot(manifest_path) if manifest is None else manifest).parsed
    if parsed is None:
        findings.add("append-only", f"{manifest_path.name} is missing -- records cannot be verified")
        return
    for lineno, raw in parsed.malformed:
        findings.add("append-only", f"{manifest_path.name}:{lineno}: malformed entry {raw!r}")

    for name, expected in sorted(parsed.entries.items()):
        if name in digests:
            actual = digests[name]
        else:
            record = records_dir / name
            if not record.exists():
                findings.add(
                    "append-only",
                    f"{name} is listed in MANIFEST.sha256 but is not on disk -- "
                    "records are append-only and are never deleted",
                )
                continue
            actual = sha256_file(record)
        if actual != expected:
            findings.add(
                "append-only",
                f"{name} has been edited in place (manifest {expected}, on disk {actual}) -- "
                "a correction mints a new record that names the old one in `supersedes`",
            )

    for name in sorted(set(digests) - set(parsed.entries)):
        findings.add(
            "append-only",
            f"{name} is on disk but absent from MANIFEST.sha256 -- "
            "every record must be registered when it is added",
        )


def check_append_only_base_ref(
    flow_dir: Path,
    experiments: list[str],
    base_ref: str,
    findings: Findings,
    repo_root: Path = REPO_ROOT,
    manifests: dict[str, ManifestSnapshot] | None = None,
) -> str:
    """Layer 2: the real append-only enforcement, compared against a base ref.

    The manifest alone (layer 1) cannot stop an edit that also rewrites the
    manifest line, because both are writable from the branch under review. The
    base ref is not, so comparing against it can -- and that comparison is
    `sim/harness/append_only.py`, the one implementation both of this repo's
    evidence lints call (issue #276). Two consequences worth stating, because
    this layer used to get both wrong:

    * It diffs `merge-base(base_ref, HEAD)`, so a worktree merely *behind* the
      base ref is not accused of deleting the records that landed after its
      branch point.
    * An unresolvable base ref is a finding, not a skip. `--no-git` is the only
      way to opt out, and it says so in the report.

    `manifests` holds the invocation's read of each experiment's live
    `MANIFEST.sha256`, the same one layer 1 verifies against the record
    digests, so both layers judge one version of the file (issue #726); without
    one this layer takes its own. No manifest is read before the merge base
    resolves.

    Returns a one-line status for the report; findings go to `findings`.
    """
    if not flow_dir.is_relative_to(repo_root):
        findings.add(
            "append-only",
            f"--flow-dir {flow_dir} is outside the git repo at {repo_root}, so the base-ref "
            "comparison cannot run -- pass --no-git if that is deliberate",
        )
        return "not run (flow dir is outside the repo)"

    merge_base, problems = ao.resolve_merge_base(repo_root, base_ref)
    if merge_base is None:
        for problem in problems:
            findings.add("append-only", problem)
        return "not run (the base ref could not be resolved -- see the findings)"

    flow_rel = flow_dir.relative_to(repo_root).as_posix()
    record_re = re.compile(rf"^{re.escape(flow_rel)}/[^/]+/records/.*\.md$")
    pathspec = [f"{flow_rel}/{experiment}/records" for experiment in experiments]

    # Every record blob must be byte-identical; the manifest is the one file
    # that legitimately grows, so it gets the line-level assertion instead.
    problems = ao.check_paths_append_only(
        repo_root, merge_base, pathspec, record_re.match, base_ref
    )
    if manifests is None:
        manifests = {
            experiment: ManifestSnapshot(flow_dir / experiment / "records" / "MANIFEST.sha256")
            for experiment in experiments
        }
    for experiment in experiments:
        problems += ao.check_manifest_append_only(
            repo_root,
            merge_base,
            f"{flow_rel}/{experiment}/records/MANIFEST.sha256",
            base_ref,
            live=manifests[experiment].parsed,
        )

    for problem in problems:
        findings.add("append-only", problem)
    return (
        f"{len(problems)} finding(s) against merge-base({base_ref}, HEAD) = {merge_base[:7]}"
        if problems
        else f"clean against merge-base({base_ref}, HEAD) = {merge_base[:7]}"
    )


# --------------------------------------------------------------------------
# Condition 3 -- corner subset without justification
# --------------------------------------------------------------------------
def check_corner_matrix(
    meta: dict, path: Path, committed: list[str], findings: Findings
) -> None:
    matrix = meta.get("corner_matrix")
    if not isinstance(matrix, dict):
        return  # already reported by the required-field check

    declared = matrix.get("committed")
    run = matrix.get("run")
    justification = matrix.get("subset_justification")

    if not isinstance(declared, list) or not isinstance(run, list):
        findings.add(
            "corner-matrix",
            f"{path.name}: corner_matrix.committed and .run must both be lists",
        )
        return

    if not all(isinstance(corner, str) for corner in declared):
        findings.add(
            "corner-matrix",
            f"{path.name}: corner_matrix.committed must be a list of strings, got {declared!r}",
        )
    elif sorted(declared) != sorted(committed):
        findings.add(
            "corner-matrix",
            f"{path.name}: corner_matrix.committed does not match flow/corners.json "
            f"(record: {sorted(declared)}, repo: {sorted(committed)})",
        )

    missing = [corner for corner in committed if corner not in run]
    if missing:
        if not (isinstance(justification, str) and justification.strip()):
            findings.add(
                "corner-matrix",
                f"{path.name}: run covers {len(run)} of {len(committed)} committed corners "
                f"(missing {missing}) and corner_matrix.subset_justification is empty -- "
                "a reduced corner set must state why",
            )
    elif isinstance(justification, str) and justification.strip():
        # Not fatal, but a justification for a full run is noise that will
        # mislead the next reader.
        findings.add(
            "corner-matrix",
            f"{path.name}: corner_matrix.subset_justification is set but the run covers "
            "every committed corner -- remove it or record the real subset",
        )

    unknown = [corner for corner in run if corner not in committed]
    if unknown:
        findings.add(
            "corner-matrix",
            f"{path.name}: corner_matrix.run names corner(s) not in the committed "
            f"matrix: {unknown}",
        )

    if meta.get("corner") not in run:
        findings.add(
            "corner-matrix",
            f"{path.name}: this record's own corner {meta.get('corner')!r} is not in "
            "corner_matrix.run",
        )


# --------------------------------------------------------------------------
# Rule 4 -- freshness
# --------------------------------------------------------------------------
def superseded_record_ids(metas: list[dict]) -> set[str]:
    """Every record id that some other record names in its `supersedes` field.

    Freshness is a claim about the *current* tree, so it can only sensibly be
    asked of records that still stand. A superseded record is frozen evidence
    of what the flow reported at an earlier revision of its own committed
    inputs -- it is append-only precisely so it can go on saying that, and
    re-running the flow after a deliberate request change (e.g. adding the
    `power` block, issue #59) must not retro-fail it.
    """
    ids: set[str] = set()
    for meta in metas:
        prior = meta.get("supersedes")
        if isinstance(prior, str) and prior.strip():
            ids.add(prior.strip())
    return ids


def record_is_superseded(meta: dict, superseded: set[str] | None) -> bool:
    record_id = meta.get("record_id")
    return isinstance(record_id, str) and superseded is not None and record_id in superseded


def check_freshness(
    meta: dict,
    path: Path,
    findings: Findings,
    superseded: set[str] | None = None,
    *,
    keep=None,
    kept=None,
    pins: PdkPinSnapshot | None = None,
    documents: Iterable[FlowDocument] = (),
    requests: RequestSnapshot | None = None,
    rtl_sources: RtlSourceInventory | None = None,
) -> None:
    """Rule 4: every provenance input of a standing record still hashes to its pin.

    A path in `keep` is read whole, its digest taken from those bytes, and they
    are handed back as `kept[path]` (`check_hashed_entries`), so a later rule
    that parses that input sees the very bytes the freshness digest came from,
    never a second read (issue #709). A superseded record is not hashed at
    all, so nothing is retained for it.

    `pins` supplies the invocation's digest or missing-file observation for
    each citation of the PDK pin file (issue #714), each of `documents` its
    digest for each citation of the flow file it read (issue #761), and
    `requests` the digest of the loaded template for each citation naming one
    (issue #781). The citations are collected once and, for `documents` and
    `requests`, resolved once each: where more than one of them read the file
    a citation names, the request's digest is the citation's, then a later
    document's (issue #790). `rtl_sources` supplies the digest, or
    missing-file observation, of the invocation's first read of each cited
    `rtl/usb_*.v` source (issue #829); without one, each call gets its own.
    RTL citations requested for byte retention use the hash loop's whole-file read.
    """
    if record_is_superseded(meta, superseded):
        return
    inputs = meta.get("provenance", {}).get("inputs")
    if not isinstance(inputs, list):
        return
    citations = cited_paths(inputs)
    observed: dict[str, str | None] = {}
    observed.update((pins if pins is not None else PdkPinSnapshot()).observed(citations))
    rtl_citations = citations
    if kept is not None and keep:
        rtl_citations = {rel for rel in citations if rel not in keep}
    observed.update(
        (rtl_sources if rtl_sources is not None else RtlSourceInventory()).observed(rtl_citations)
    )
    snapshots = (*documents, requests) if requests is not None else (*documents,)
    observed.update(observed_citation_digests(snapshots, citations))
    check_hashed_entries(
        inputs,
        path.name,
        "inputs",
        "freshness",
        findings,
        keep=keep,
        kept=kept,
        observed=observed,
        use_observed_existence=True,
    )


# --------------------------------------------------------------------------
# Rule 5 -- the timing gate
# --------------------------------------------------------------------------
def is_sentinel(value) -> bool:
    return isinstance(value, (int, float)) and abs(value) >= UNCONSTRAINED_SENTINEL_FLOOR


def pass_problem(wns, tns) -> str | None:
    """Why a `pass` does not hold for these numbers, or None when it does.

    The one constrained-pass rule, shared by the drivers (run_flow.evaluate_timing,
    which produces the verdict) and the lint (check_timing_gate, which audits a
    recorded one): WNS >= 0 AND TNS >= 0, from a real measurement. A slack that
    is not a number is no measurement either: the rule says so for every
    caller, since one of them (`physical_eligibility_problem`) asks without
    having checked the record's types first (issue #710).
    """
    if not isinstance(wns, (int, float)) or not isinstance(tns, (int, float)):
        return "WNS and TNS must both be numbers"
    if is_sentinel(wns):
        return "the unconstrained sentinel is not a measurement, so a 'pass' on it is a false claim"
    if wns < 0:
        return f"WNS is negative ({wns})"
    if tns < 0:
        return f"TNS is negative ({tns})"
    return None


def hold_slack_ok(wns, tns) -> bool:
    """True when hold WNS/TNS are real, non-negative measurements.

    The one hold-slack rule inside the physical record lint, shared by corner
    eligibility (physical_eligibility_problem) and the hold-verdict audit
    (check_physical): both numbers numeric, WNS not the unconstrained
    sentinel, and both margins >= 0 (zero slack passes).
    """
    return (
        isinstance(wns, (int, float))
        and isinstance(tns, (int, float))
        and not is_sentinel(wns)
        and wns >= 0
        and tns >= 0
    )


def waiver_problem(waiver) -> str | None:
    """Why `waiver` is not a written waiver, or None when it is.

    The one waiver rule, shared by the drivers (which apply a waiver to a
    negative WNS) and the lint (which audits a recorded one): a `reason`, an
    `author` and a `date`.
    """
    if not (isinstance(waiver, dict) and str(waiver.get("reason", "")).strip()):
        return "a waiver must be written down with a non-empty `reason`, not implied"
    if not str(waiver.get("author", "")).strip() or not str(waiver.get("date", "")).strip():
        return "a waiver must name an `author` and a `date`"
    return None


def check_timing_gate(meta: dict, path: Path, findings: Findings) -> None:
    timing = meta.get("timing")
    if not isinstance(timing, dict):
        return

    verdict = timing.get("verdict")
    wns = timing.get("worst_slack_ns")
    tns = timing.get("total_negative_slack_ns")
    waiver = timing.get("waiver")
    note = timing.get("note")

    if not isinstance(verdict, str) or verdict not in VALID_TIMING_VERDICTS:
        findings.add(
            "timing-gate",
            f"{path.name}: timing.verdict {verdict!r} is not one of "
            f"{sorted(VALID_TIMING_VERDICTS)}",
        )
        return

    if not isinstance(wns, (int, float)) or not isinstance(tns, (int, float)):
        findings.add(
            "timing-gate",
            f"{path.name}: timing.worst_slack_ns and .total_negative_slack_ns must both "
            "be numbers",
        )
        return

    sentinel = is_sentinel(wns)

    if sentinel and verdict != "unconstrained":
        findings.add(
            "timing-gate",
            f"{path.name}: worst_slack_ns is OpenSTA's unconstrained sentinel ({wns}) but "
            f"timing.verdict is {verdict!r} -- a design with no constrained timing path has "
            "not closed timing, and this record must not read as if it had",
        )
    if verdict == "unconstrained":
        if not sentinel:
            findings.add(
                "timing-gate",
                f"{path.name}: timing.verdict is 'unconstrained' but worst_slack_ns ({wns}) "
                "is a real measurement",
            )
        if not (isinstance(note, str) and note.strip()):
            findings.add(
                "timing-gate",
                f"{path.name}: an 'unconstrained' verdict must carry a non-empty timing.note "
                "explaining what was (and was not) measured",
            )
        if waiver is not None:
            findings.add(
                "timing-gate",
                f"{path.name}: a waiver cannot apply to an 'unconstrained' verdict -- "
                "there is no violation to waive, only a measurement that did not happen",
            )

    if verdict == "fail" and meta.get("record_kind") != RECORD_KIND_PHYSICAL:
        findings.add(
            "timing-gate",
            f"{path.name}: timing.verdict is 'fail' (WNS {wns} ns, TNS {tns} ns) with no "
            "waiver -- the flow does not accept a negative-WNS corner unwaived",
        )
    # A physical record's 'fail' is the evidence itself (issue #117: a failed
    # run stays failed evidence); `check_physical` is what refuses such a
    # corner that reads as a success.

    if verdict == "waived":
        problem = waiver_problem(waiver)
        if problem:
            findings.add("timing-gate", f"{path.name}: timing.verdict is 'waived' but {problem}")
        if not sentinel and wns >= 0:
            findings.add(
                "timing-gate",
                f"{path.name}: timing.verdict is 'waived' but WNS ({wns}) is not negative",
            )

    if verdict == "pass":
        problem = pass_problem(wns, tns)
        if problem:
            findings.add(
                "timing-gate",
                f"{path.name}: timing.verdict is 'pass' but {problem}",
            )


# --------------------------------------------------------------------------
# Rule 5b -- a record that claims a PDN must carry a power/ground verdict
# --------------------------------------------------------------------------
VALID_POWER_CONNECTIVITY_STATUSES = {"match", "mismatch", "unchecked", "unreported"}


def check_power_connectivity(
    meta: dict, path: Path, findings: Findings, superseded: set[str] | None = None
) -> None:
    """`klt lvs`'s signal verdict says nothing about power -- issue #59.

    The LVS reference this flow uses is `klt place-and-route`'s as-built
    gate-level Verilog, which carries no supply pins. The signal compare
    therefore drops the layout's supply nets instead of failing on them, and
    reports `status: "match"` on a layout with no power grid at all. The
    power/ground half is a separate verdict (`power_connectivity`,
    klayout-tools#1964) and this repo must never let the first stand in for
    the second.

    Scoped to records that actually claim a PDN
    (`stages.place_and_route.power.pdn` is true). `stages.place_and_route.power`
    is deliberately *not* in `REQUIRED_FIELDS`, because records minted before
    `request-par-utmi_stub.json` grew its `power` block predate the verdict
    entirely -- they are append-only evidence of exactly that, and the PDN
    itself is enforced at the request level by `REQUEST_REQUIREMENTS`.

    But that exemption must not become a way to make the check silently
    decline to run: a *standing* (non-superseded) record that omits the
    `power` echo entirely cannot say whether it generated a PDN, and issue #67
    is exactly that hole -- an absent echo taking the same code path as a
    genuine pre-`power`-block vintage record. The vintage exemption is
    therefore scoped the same way `check_freshness`'s supersession exemption
    is: only a record some other record `supersedes` is frozen evidence of an
    earlier schema and stays exempt. A standing record with no `power` key is
    a finding, not a pass-by-omission.
    """
    if record_is_superseded(meta, superseded):
        return
    if meta.get("record_kind") in (
        RECORD_KIND_SYNTH_ONLY,
        RECORD_KIND_ANALOG_LAYOUT,
        RECORD_KIND_POSTLAYOUT,
    ):
        return  # no place-and-route ran; the kind's own check owns this case

    try:
        par = dotted_get(meta, "stages.place_and_route")
    except KeyError:
        return  # already reported by check_required_fields
    if not isinstance(par, dict):
        return

    if "power" not in par:
        findings.add(
            "power-connectivity",
            f"{path.name}: stages.place_and_route carries no `power` echo at all -- a "
            "standing record that cannot say whether it generated a PDN does not pass "
            "the PDN check (issue #67); a record that genuinely predates the `power` "
            "echo must be superseded, not left standing without one",
        )
        return

    power_echo = par.get("power")
    if not isinstance(power_echo, dict):
        findings.add(
            "power-connectivity",
            f"{path.name}: stages.place_and_route.power must be an object",
        )
        return

    pdn = power_echo.get("pdn")
    if pdn is not True:
        return

    try:
        power = dotted_get(meta, "stages.lvs.power_connectivity")
    except KeyError:
        findings.add(
            "power-connectivity",
            f"{path.name}: place_and_route reports a generated PDN but the record carries "
            "no `stages.lvs.power_connectivity` verdict -- a signal-only LVS `match` is "
            "not evidence that the design is powered (issue #59)",
        )
        return
    if not isinstance(power, dict):
        findings.add(
            "power-connectivity",
            f"{path.name}: `stages.lvs.power_connectivity` must be an object",
        )
        return

    status = power.get("status")
    if not isinstance(status, str) or status not in VALID_POWER_CONNECTIVITY_STATUSES:
        findings.add(
            "power-connectivity",
            f"{path.name}: stages.lvs.power_connectivity.status {status!r} is not one of "
            f"{sorted(VALID_POWER_CONNECTIVITY_STATUSES)}",
        )
        return

    if status == "mismatch" and meta.get("record_kind") != RECORD_KIND_PHYSICAL:
        findings.add(
            "power-connectivity",
            f"{path.name}: stages.lvs.power_connectivity.status is 'mismatch' "
            f"({power.get('finding_count')} finding(s)) -- the power/ground half of LVS "
            "failed and this record must not read as a clean LVS result",
        )
    # A physical record may carry a 'mismatch' as failed evidence;
    # `check_physical` holds the recorded verdict to the committed envelope.
    if status in ("unchecked", "unreported") and not str(power.get("note", "")).strip():
        findings.add(
            "power-connectivity",
            f"{path.name}: stages.lvs.power_connectivity.status is {status!r} but the "
            "record carries no note saying power connectivity went unverified -- an "
            "unverified half of LVS must be written down, not implied",
        )

    # `klt lvs` produces no finding for an `expected_nets` pin it never
    # resolved, so a typo'd or absent pin name reads exactly like a pin that
    # was checked and found correct (klayout-tools#1978). The report names
    # them; a record that carries names here is not a clean verdict.
    unchecked_pins = power.get("unchecked_expected_pins")
    if unchecked_pins:
        findings.add(
            "power-connectivity",
            f"{path.name}: stages.lvs.power_connectivity.unchecked_expected_pins is "
            f"{unchecked_pins!r} -- request-lvs-utmi_stub.json declares an expected net "
            "for a pin the check never resolved, so that part of the verdict was never "
            "asked rather than answered",
        )


# --------------------------------------------------------------------------
# Rule 8 -- synthesis-only records
# --------------------------------------------------------------------------
def check_synthesis_only(
    meta: dict,
    path: Path,
    findings: Findings,
    superseded: set[str] | None = None,
    *,
    rtl_sources: RtlSourceInventory | None = None,
) -> None:
    """Hold a `synthesis-only` record to what it claims and to nothing more.

    The netlist is committed at one fixed path (`design/netlist/`), so only the
    newest record can be re-hashed against it; a superseded record is frozen
    evidence of the netlist it reported and its recorded hash is not compared
    to the current file (same reasoning as `superseded_record_ids`).

    `rtl_sources` is the invocation's listing of `rtl/usb_*.v`, shared with
    the physical and post-layout checks (issue #771); without one this check
    lists the directory for itself.
    """
    if meta.get("record_kind") != RECORD_KIND_SYNTH_ONLY:
        return
    name = path.name
    is_superseded = record_is_superseded(meta, superseded)
    stages = meta.get("stages")
    if not isinstance(stages, dict):
        return  # reported by check_required_fields

    # 8a. every later stage is declared not run, and carries no result.
    for stage in SYNTH_ONLY_NOT_RUN_STAGES:
        block = stages.get(stage)
        if not isinstance(block, dict):
            findings.add(
                "synthesis-only",
                f"{name}: stages.{stage} must be present and declared "
                '{"status": "not_run", "reason": ...} -- silence is not a declaration',
            )
            continue
        if block.get("status") != "not_run":
            findings.add(
                "synthesis-only",
                f"{name}: stages.{stage}.status is {block.get('status')!r}; a synthesis-only "
                "record never ran this stage and must say status 'not_run'",
            )
        if not str(block.get("reason", "")).strip():
            findings.add(
                "synthesis-only",
                f"{name}: stages.{stage} is 'not_run' with no `reason`",
            )
        extra = sorted(set(block) - NOT_RUN_KEYS)
        if extra:
            findings.add(
                "synthesis-only",
                f"{name}: stages.{stage} is 'not_run' but carries result field(s) {extra} -- "
                "a stage that did not run has no results",
            )
    timing = meta.get("timing")
    if isinstance(timing, dict):
        leaked = sorted(set(timing) & TIMING_RESULT_KEYS)
        if leaked:
            findings.add(
                "synthesis-only",
                f"{name}: a synthesis-only record carries timing field(s) {leaked} -- no "
                "timing was measured (and the unconstrained sentinel is not a stand-in "
                "for 'not run')",
            )
    elif timing is not None:
        findings.add("synthesis-only", f"{name}: `timing` must be absent or an object")

    # 8b. the synthesis result is internally consistent.
    synth = stages.get("synthesize")
    netlist_digests: dict[str, str] = {}
    if isinstance(synth, dict):
        if synth.get("status") != "ok":
            findings.add("synthesis-only", f"{name}: stages.synthesize.status is not 'ok'")
        counts = synth.get("instance_counts_by_type")
        if isinstance(counts, dict):
            if sum(v for v in counts.values() if isinstance(v, int)) != synth.get(
                "instance_count"
            ):
                findings.add(
                    "synthesis-only",
                    f"{name}: instance_counts_by_type does not sum to instance_count",
                )
            areas = synth.get("area_by_cell_um2")
            if not isinstance(areas, dict) or set(areas) != set(counts):
                findings.add(
                    "synthesis-only",
                    f"{name}: area_by_cell_um2 must have exactly the cells in "
                    "instance_counts_by_type",
                )
            elif isinstance(synth.get("area_um2"), (int, float)):
                total = sum(v for v in areas.values() if isinstance(v, (int, float)))
                if abs(total - synth["area_um2"]) > 0.01:
                    findings.add(
                        "synthesis-only",
                        f"{name}: area_by_cell_um2 sums to {total}, area_um2 is "
                        f"{synth['area_um2']}",
                    )
        repro = synth.get("reproduction")
        if isinstance(repro, dict):
            if repro.get("byte_identical") is not True and str(
                repro.get("normalisation", "none")
            ).strip().lower() in ("", "none"):
                findings.add(
                    "synthesis-only",
                    f"{name}: reproduction is not byte-identical and no normalisation rule "
                    "is documented -- differing netlists may not be silently accepted",
                )
        structural = synth.get("structural")
        if isinstance(structural, dict) and (
            structural.get("has_critical") or structural.get("comb_loops")
        ):
            if not str(synth.get("comb_loop_finding", "")).strip():
                findings.add(
                    "synthesis-only",
                    f"{name}: klt's structural verdict reports a critical finding "
                    "(e.g. a combinational loop) but stages.synthesize.comb_loop_finding "
                    "does not disclose it",
                )
        netlist = synth.get("netlist")
        if isinstance(netlist, dict) and isinstance(netlist.get("path"), str):
            target = REPO_ROOT / netlist["path"]
            if not target.exists():
                findings.add(
                    "synthesis-only",
                    f"{name}: netlist {netlist['path']} does not exist",
                )
            elif not is_superseded:
                netlist_digests[netlist["path"]] = actual = sha256_file(target)
                if "sha256:" + str(netlist.get("sha256")) != actual:
                    findings.add(
                        "synthesis-only",
                        f"{name}: netlist {netlist['path']} no longer matches the recorded sha256",
                    )

    # 8c. the gate-level result cannot be a false pass.
    gl = stages.get("gate_level_functional_verification")
    if isinstance(gl, dict):
        status, total = gl.get("status"), gl.get("test_count")
        passed, failed = gl.get("passed_count"), gl.get("failed_count")
        failing = gl.get("failing_tests")
        if status not in ("pass", "fail"):
            findings.add(
                "synthesis-only",
                f"{name}: gate-level functional verification status {status!r} is not "
                "'pass' or 'fail'",
            )
        elif isinstance(passed, int) and isinstance(failed, int) and isinstance(total, int):
            if status == "pass" and (failed != 0 or passed != total):
                findings.add(
                    "synthesis-only",
                    f"{name}: gate-level status is 'pass' but {passed}/{total} passed, "
                    f"{failed} failed",
                )
            if status == "fail" and failed == 0:
                findings.add(
                    "synthesis-only",
                    f"{name}: gate-level status is 'fail' but failed_count is 0",
                )
            if isinstance(failing, list) and len(failing) < failed:
                findings.add(
                    "synthesis-only",
                    f"{name}: failing_tests lists {len(failing)} test(s) but failed_count "
                    f"is {failed} -- every failure must be named",
                )

    # 8d. every rtl/usb_*.v source is named, hashed, and no stub leaks in.
    design = meta.get("design", {})
    sources = design.get("sources") if isinstance(design, dict) else None
    inputs = meta.get("provenance", {}).get("inputs")
    if isinstance(sources, list) and isinstance(inputs, list):
        hashed = set(hashes_by_path(inputs))
        for index, src in enumerate(sources):
            if not isinstance(src, str):
                findings.add(
                    "synthesis-only",
                    f"{name}: design.sources[{index}] must be a string, got {src!r}",
                )
            elif src not in hashed:
                findings.add(
                    "synthesis-only",
                    f"{name}: source {src} is not in provenance.inputs (unhashed source)",
                )
        if "rtl/utmi_stub.v" in sources:
            findings.add(
                "synthesis-only", f"{name}: rtl/utmi_stub.v is the stub, not the real top"
            )
        on_disk = (RtlSourceInventory() if rtl_sources is None else rtl_sources).sources
        missing = [p for p in on_disk if p not in sources]
        if missing:
            findings.add(
                "synthesis-only",
                f"{name}: design.sources omits rtl source(s) present in the tree: {missing}",
            )

    # 8e. artifact hashes (the synthesis envelope must be among them).
    artifacts = meta.get("provenance", {}).get("artifacts")
    if isinstance(artifacts, list):
        synth_block = stages.get("synthesize")
        netlist_block = synth_block.get("netlist") if isinstance(synth_block, dict) else None
        netlist_path = netlist_block.get("path") if isinstance(netlist_block, dict) else None
        if not any(
            isinstance(a, dict) and str(a.get("path", "")).endswith("/synthesize-report.json")
            for a in artifacts
        ):
            findings.add(
                "synthesis-only",
                f"{name}: provenance.artifacts does not include the synthesize-report.json "
                "envelope",
            )
        check_hashed_entries(
            artifacts,
            name,
            "artifacts",
            "synthesis-only",
            findings,
            exempt=lambda rel: is_superseded and rel == netlist_path,
            observed=netlist_digests,
        )


# --------------------------------------------------------------------------
# Rule 8f -- a superseding record must disclose a netlist-hash delta
# --------------------------------------------------------------------------
# `check_synthesis_only` compares a record against itself: its netlist against
# its own recorded sha256, its reproduction run against its own bytes. Nothing
# compared a record's netlist hash with its `supersedes` target's, so a new
# record could commit different netlist bytes in silence -- exactly what the
# utmi-top chain did twice (`20261008` -> `20261017`, and `20261024` ->
# `20261117`, the record PR #285 landed). Rule 8f closes that (issue #387,
# decision record 0009): a record minted after the cutoff that supersedes a
# record in the same experiment whose `stages.synthesize.netlist.sha256`
# differs must carry `stages.synthesize.netlist_delta` -- the
# `provenance.klt_version` on both sides of the delta (stated even when
# equal), and a structural-equivalence statement.
#
# The rule is deliberately NOT retroactive. Records are append-only, so the
# committed hash changes cannot be retrofitted with disclosures;
# NETLIST_DELTA_DISCLOSURE_CUTOFF is the newest record id on main carrying
# a stages.synthesize.netlist hash when the rule was written (PR #285's
# record); the analog-layout-* record ids minted later on main sort after
# it but carry no synthesize stage, so the rule does not reach them. Only
# a record whose id sorts strictly after the cutoff is held to the
# disclosure. Record ids begin with their mint date, so a plain string
# compare is the cutoff test. Naming the constant here and in decision
# record 0009 is what makes the grandfathering auditable.
NETLIST_DELTA_DISCLOSURE_CUTOFF = "20261117-051541-1378c0e-tt_025C_1v80"


def record_metadata_by_id(parsed: list[tuple[Path, dict]]) -> dict[str, dict]:
    by_id: dict[str, dict] = {}
    for _, meta in parsed:
        record_id = meta.get("record_id")
        if isinstance(record_id, str) and record_id:
            by_id[record_id] = meta
    return by_id


def check_netlist_delta_disclosure(
    parsed: list[tuple[Path, dict]], by_id: dict[str, dict], findings: Findings
) -> None:
    """Pairwise Rule 8f over one experiment's parsed records (issue #387).

    Kept a small pure helper over `(path, meta)` pairs so the test suite can
    drive it directly; `lint_experiment` supplies the records it has already
    parsed and the `record_id` lookup built from them. A `supersedes` target
    absent from this experiment is not this rule's finding -- the pairwise
    comparison needs both sides in hand.
    """
    for path, meta in parsed:
        record_id = meta.get("record_id")
        if not isinstance(record_id, str) or not record_id:
            continue
        if record_id <= NETLIST_DELTA_DISCLOSURE_CUTOFF:
            continue  # grandfathered: minted before the rule (decision record 0009)
        prior_id = meta.get("supersedes")
        if not isinstance(prior_id, str) or not prior_id.strip():
            continue
        prior = by_id.get(prior_id.strip())
        if prior is None:
            continue
        stages = meta.get("stages")
        prior_stages = prior.get("stages")
        synth = stages.get("synthesize") if isinstance(stages, dict) else None
        prior_synth = (
            prior_stages.get("synthesize") if isinstance(prior_stages, dict) else None
        )
        if not isinstance(synth, dict) or not isinstance(prior_synth, dict):
            continue
        netlist = synth.get("netlist")
        prior_netlist = prior_synth.get("netlist")
        sha = netlist.get("sha256") if isinstance(netlist, dict) else None
        prior_sha = (
            prior_netlist.get("sha256") if isinstance(prior_netlist, dict) else None
        )
        if not isinstance(sha, str) or not isinstance(prior_sha, str) or sha == prior_sha:
            continue  # same bytes (or no recorded hash): nothing to disclose

        # The netlist bytes changed across a supersession: the whole disclosure
        # is mandatory, and none of its fields may be empty or whitespace.
        delta = synth.get("netlist_delta")
        name = path.name
        if not isinstance(delta, dict):
            findings.add(
                "synthesis-only",
                f"{name}: stages.synthesize.netlist.sha256 differs from superseded "
                f"{prior_id.strip()} and stages.synthesize.netlist_delta is missing -- "
                "changed netlist bytes must disclose the klt-version delta and state "
                "structural equivalence (rule 8f, decision record 0009)",
            )
            continue
        prior_klt = str(delta.get("prior_klt_version", "")).strip()
        new_klt = str(delta.get("new_klt_version", "")).strip()
        equivalence = str(delta.get("structural_equivalence", "")).strip()
        if not prior_klt:
            findings.add(
                "synthesis-only",
                f"{name}: stages.synthesize.netlist_delta.prior_klt_version is empty -- "
                "state the superseded record's provenance.klt_version even if it equals "
                "this record's (rule 8f)",
            )
        if not new_klt:
            findings.add(
                "synthesis-only",
                f"{name}: stages.synthesize.netlist_delta.new_klt_version is empty -- "
                "state this record's provenance.klt_version even if it equals the "
                "superseded record's (rule 8f)",
            )
        if not equivalence:
            findings.add(
                "synthesis-only",
                f"{name}: stages.synthesize.netlist_delta.structural_equivalence is "
                "empty -- state what changed in the netlist and why it is, or is not, "
                "logically equivalent (rule 8f)",
            )
        # The disclosed versions must agree with the two records' own
        # provenance.klt_version values; a disclosure naming versions the
        # records do not carry is a misstatement, not a disclosure. A missing
        # or non-string provenance.klt_version is required-fields' finding,
        # not this rule's.
        recorded_prior = prior.get("provenance")
        recorded_new = meta.get("provenance")
        prior_klt_recorded = (
            recorded_prior.get("klt_version")
            if isinstance(recorded_prior, dict)
            else None
        )
        new_klt_recorded = (
            recorded_new.get("klt_version") if isinstance(recorded_new, dict) else None
        )
        if (
            prior_klt
            and isinstance(prior_klt_recorded, str)
            and prior_klt_recorded.strip()
            and prior_klt != prior_klt_recorded.strip()
        ):
            findings.add(
                "synthesis-only",
                f"{name}: netlist_delta.prior_klt_version {prior_klt!r} disagrees with "
                f"the superseded record's own provenance.klt_version "
                f"{prior_klt_recorded.strip()!r} (rule 8f)",
            )
        if (
            new_klt
            and isinstance(new_klt_recorded, str)
            and new_klt_recorded.strip()
            and new_klt != new_klt_recorded.strip()
        ):
            findings.add(
                "synthesis-only",
                f"{name}: netlist_delta.new_klt_version {new_klt!r} disagrees with this "
                f"record's own provenance.klt_version {new_klt_recorded.strip()!r} "
                "(rule 8f)",
            )


def find_chain_anomalies(
    parsed: list[tuple[Path, dict]], superseded: set[str]
) -> list[str]:
    """Warn-only scan of one experiment's supersede graph (issue #442).

    A forked chain -- one record named in `supersedes` by two or more records
    -- or two standing tips at the same (git sha, corner) is a double
    `run_checks.py --record` pass leaving two parallel histories behind (found
    in #438). The committed records are append-only and cannot be rewritten,
    so these shapes are reported as warnings, never findings: they say "a
    human should reconcile which tip is canonical", not "the evidence is
    corrupt". Like `check_netlist_delta_disclosure`, this is a pure helper
    over `(path, meta)` pairs so the test suite can drive it standalone.

    `superseded` is the experiment's `superseded_record_ids` set -- the one the
    freshness exemption is judged against -- so a standing record means the
    same thing here as it does there; the scan does not derive its own.
    """
    messages: list[str] = []

    # Shape 1 -- forked chain: one target, several successors.
    children: dict[str, list[str]] = {}
    for _, meta in parsed:
        record_id = meta.get("record_id")
        prior = meta.get("supersedes")
        if not isinstance(record_id, str) or not record_id:
            continue
        if not isinstance(prior, str) or not prior.strip():
            continue
        children.setdefault(prior.strip(), []).append(record_id)
    for target, successors in sorted(children.items()):
        if len(successors) < 2:
            continue
        messages.append(
            f"supersedes chain forked at {target}: {len(successors)} records "
            f"name it in `supersedes` ({', '.join(sorted(successors))})"
        )

    # Shape 2 -- duplicate tips: standing records sharing (git sha, corner, kind).
    # Only records nothing supersedes count: a re-mint at an unmoved HEAD
    # (same sha, superseding its own predecessor) leaves one tip and is the
    # legitimate way to repair a record. The corner component keeps one
    # digital mint pass -- legitimately one record per committed corner at
    # one sha -- from looking like a fork, and the kind component keeps a
    # synthesis-only and a physical record of the same corner (issue #117)
    # from looking like one too: they are different claims, not rivals. A
    # `record_kind` that is not a string is `check_required_fields`' finding
    # (issue #701); here it keys like an absent one, so the key stays hashable.
    tips: dict[tuple[str, str, str], list[str]] = {}
    for _, meta in parsed:
        record_id = meta.get("record_id")
        if not isinstance(record_id, str) or record_id in superseded:
            continue
        match = RECORD_ID_RE.match(record_id)
        if match is None:
            continue  # a malformed id is `record-id`'s finding, not this warning's
        kind = meta.get("record_kind")
        key = (match.group("sha"), match.group("corner"), kind if isinstance(kind, str) else "")
        tips.setdefault(key, []).append(record_id)
    for (sha, corner, kind), members in sorted(tips.items()):
        if len(members) < 2:
            continue
        label = f"corner {corner}" + (f" (kind {kind})" if kind else "")
        messages.append(
            f"{len(members)} standing records share git sha {sha} and {label} "
            f"({', '.join(sorted(members))})"
        )
    return messages


# --------------------------------------------------------------------------
# Rule 9 -- analog layout records
# --------------------------------------------------------------------------
ANALOG_SUBSTRATE_ISOLATION_CUTOFF = "20261124-015258-bc17801-se_receiver_dp"
ANALOG_ERC_DECK = {
    "name": "sky130",
    "content_hash": "sha256:325e3e3961a67f0ea98be5aa5157fff686d63cad5943c2c18bcc8ac5d0f2f1fc",
}
ANALOG_ISOLATION_LAYER_IDS = {"dnwell": "64/18", "nwell": "64/20"}
ANALOG_REPORT_NAMES = (
    "drc-report.json",
    "drc-native-report.json",
    "lvs-report.json",
    "erc-supply-report.json",
)
# The reports the post-cutoff comparisons read; each is read once per record
# so its provenance digest and its compared JSON share one open (issue #699).
ANALOG_REPORTS = ("erc-supply-report.json", "lvs-curated-report.json")
VALID_ANALOG_POWER_STATUSES = {"match", "mismatch", "unchecked"}


def _is_count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_analog_erc_substrate_isolation(
    meta: dict,
    path: Path,
    hashed: dict[str, str],
    findings: Findings,
    cited_paths: dict[str, str],
    kept: dict[str, bytes],
) -> None:
    name = path.name
    tag = "analog-layout"
    erc = (meta.get("stages") or {}).get("erc")
    if not isinstance(erc, dict):
        return
    block = str(meta.get("block") or "")
    spec_path = f"layout/analog/{block}/erc-supply-spec.json"

    deck = erc.get("deck")
    if (
        not isinstance(deck, dict)
        or not str(deck.get("name") or "").strip()
        or not str(deck.get("content_hash") or "").strip()
    ):
        findings.add(
            tag,
            f"{name}: stages.erc.deck must record a verifiable deck name and content_hash",
        )
    elif {k: deck.get(k) for k in ANALOG_ERC_DECK} != ANALOG_ERC_DECK:
        findings.add(
            tag,
            f"{name}: stages.erc.deck is {deck!r}, not the pinned SKY130 deck {ANALOG_ERC_DECK!r}",
        )
    if erc.get("spec_sha256") != hashed.get(spec_path):
        findings.add(
            tag,
            f"{name}: stages.erc.spec_sha256 ({erc.get('spec_sha256')!r}) does not equal "
            f"{spec_path}'s hash in provenance.inputs ({hashed.get(spec_path)!r})",
        )
    short_checked = erc.get("supply_short_checked")
    if not isinstance(short_checked, list) or "erc.supply_short.substrate" not in short_checked:
        findings.add(
            tag,
            f"{name}: stages.erc.supply_short_checked must include 'erc.supply_short.substrate' "
            f"(got {short_checked!r})",
        )
    short_inapp = erc.get("supply_short_inapplicable")
    if short_inapp != []:
        findings.add(
            tag,
            f"{name}: stages.erc.supply_short_inapplicable must be empty (got {short_inapp!r})",
        )
    iso = erc.get("isolation_layers")
    layers = iso.get("layers") if isinstance(iso, dict) else None
    if (
        not isinstance(iso, dict)
        or not isinstance(iso.get("isolation_boxes_declared"), bool)
        or not isinstance(layers, dict)
        or not {"dnwell", "nwell"} <= set(layers)
    ):
        findings.add(
            tag,
            f"{name}: stages.erc.isolation_layers must record measured dnwell and nwell geometry "
            "and isolation_boxes_declared",
        )
    else:
        for layer_name, layer_id in ANALOG_ISOLATION_LAYER_IDS.items():
            entry = layers.get(layer_name)
            if not isinstance(entry, dict) or entry.get("layer") != layer_id:
                findings.add(
                    tag,
                    f"{name}: stages.erc.isolation_layers.layers.{layer_name} must record "
                    f"layer {layer_id!r} (got {entry!r})",
                )
                continue
            for field in ("shape_count", "merged_polygons"):
                if not _is_count(entry.get(field)) or entry[field] < 0:
                    findings.add(
                        tag,
                        f"{name}: stages.erc.isolation_layers.layers.{layer_name}.{field} must be "
                        f"a nonnegative integer (got {entry.get(field)!r})",
                    )
            area = entry.get("area_um2")
            if isinstance(area, bool) or not isinstance(area, (int, float)) or not area >= 0:
                findings.add(
                    tag,
                    f"{name}: stages.erc.isolation_layers.layers.{layer_name}.area_um2 must be "
                    f"a nonnegative number (got {area!r})",
                )

    report = load_report(cited_paths, "erc-supply-report.json", kept)
    if report is None:
        findings.add(tag, f"{name}: erc-supply-report.json is not a readable cited artifact")
        return
    cov = report.get("erc_coverage") or {}
    prov = report.get("provenance") or {}
    rep_deck = prov.get("deck")
    rep_deck_summary = (
        {"name": rep_deck.get("name"), "content_hash": rep_deck.get("content_hash")}
        if isinstance(rep_deck, dict)
        else None
    )
    ties_checked, ties_skipped, rep_short_checked = _erc_lists(report)
    rep_short_inapp = [
        i for i in (cov.get("inapplicable") or [])
        if isinstance(i, dict) and str(i.get("id", "")).startswith("erc.supply_short")
    ]
    if "erc.supply_short.substrate" not in rep_short_checked or rep_short_inapp:
        findings.add(
            tag,
            f"{name}: frozen erc-supply-report.json did not decide substrate isolation "
            f"(checked={rep_short_checked!r}, inapplicable={rep_short_inapp!r})",
        )
    if report.get("erc_status") != "clean" or report.get("erc_finding_count") != 0 or report.get("erc_findings"):
        findings.add(
            tag,
            f"{name}: frozen erc-supply-report.json is not clean "
            f"(erc_status={report.get('erc_status')!r}, findings={report.get('erc_finding_count')!r})",
        )
    expected = {
        "erc_status": report.get("erc_status"),
        "erc_finding_count": report.get("erc_finding_count"),
        "spec_sha256": (prov.get("spec") or {}).get("content_hash"),
        "deck": rep_deck_summary,
        "supply_islands": {n.get("name"): n.get("matched_islands") for n in (report.get("nets") or [])},
        "ties_checked": ties_checked,
        "ties_skipped": ties_skipped,
        "supply_short_checked": rep_short_checked,
        "supply_short_inapplicable": rep_short_inapp,
        "checked_by_assertion": cov.get("checked_by_assertion") or [],
        "substrate_bodies": prov.get("substrate_bodies") or [],
    }
    for key, value in expected.items():
        if erc.get(key) != value:
            findings.add(
                tag,
                f"{name}: stages.erc.{key} is {erc.get(key)!r} but erc-supply-report.json says {value!r}",
            )


def _check_analog_curated_lvs_supply(
    meta: dict, path: Path, findings: Findings, cited_paths: dict[str, str], kept: dict[str, bytes]
) -> None:
    name = path.name
    tag = "analog-layout"
    stages = meta.get("stages") or {}
    lvs_cur = stages.get("lvs_curated")
    if not isinstance(lvs_cur, dict):
        findings.add(tag, f"{name}: stages.lvs_curated is missing; records after the cutoff must carry it")
        return
    erc = stages.get("erc") if isinstance(stages.get("erc"), dict) else {}
    supply_nets = set((erc.get("supply_islands") or {}).keys())
    power = lvs_cur.get("power_connectivity") if isinstance(lvs_cur.get("power_connectivity"), dict) else {}
    status = power.get("status")
    if not isinstance(status, str) or status not in VALID_ANALOG_POWER_STATUSES:
        findings.add(
            tag,
            f"{name}: stages.lvs_curated.power_connectivity.status {status!r} "
            f"is not one of {sorted(VALID_ANALOG_POWER_STATUSES)}",
        )
    elif status == "unchecked" and not str(power.get("reason", "")).strip():
        findings.add(tag, f"{name}: stages.lvs_curated.power_connectivity is 'unchecked' with no reason")
    report = load_report(cited_paths, "lvs-curated-report.json", kept)
    if report is None:
        findings.add(tag, f"{name}: lvs-curated-report.json is not a readable cited artifact")
        return
    rep_power = report.get("power_connectivity") or {}
    expected_power = {"status": rep_power.get("status"), "reason": rep_power.get("reason")}
    if power != expected_power:
        findings.add(
            tag,
            f"{name}: stages.lvs_curated.power_connectivity is {power!r} but "
            f"lvs-curated-report.json says {expected_power!r}",
        )
    expected_corr = supply_net_correspondence(report, supply_nets)
    if lvs_cur.get("supply_net_correspondence") != expected_corr or len(expected_corr) < len(supply_nets):
        findings.add(
            tag,
            f"{name}: stages.lvs_curated.supply_net_correspondence is "
            f"{lvs_cur.get('supply_net_correspondence')!r}, expected {expected_corr!r}",
        )


def check_analog_layout(
    meta: dict,
    path: Path,
    findings: Findings,
    pins: PdkPinSnapshot | None = None,
) -> None:
    """Hold an `analog-layout` record to what DRC, LVS and ERC each said.

    Freshness against the current tree (the superseded exemption) is
    `check_freshness`'s job; this checks the record's internal consistency.
    `pins` is the invocation's read of the PDK pin file (rule 9f).
    """
    if meta.get("record_kind") != RECORD_KIND_ANALOG_LAYOUT:
        return
    name = path.name
    tag = "analog-layout"
    stages = meta.get("stages")
    if not isinstance(stages, dict):
        return  # reported by check_required_fields
    pins = pins if pins is not None else PdkPinSnapshot()

    design = meta.get("design") if isinstance(meta.get("design"), dict) else {}
    if design.get("anchors_design_claim") is not False:
        findings.add(
            tag,
            f"{name}: design.anchors_design_claim must be false -- one leaf's layout does "
            "not anchor a block-level claim, and citing it is out of this record's scope",
        )

    # 9a. the GDS is the one the generator reproduces, and the record names it.
    repro = meta.get("reproducibility") if isinstance(meta.get("reproducibility"), dict) else {}
    if repro.get("regenerated_identical") is not True:
        findings.add(
            tag,
            f"{name}: reproducibility.regenerated_identical is not true -- a layout the "
            "generator does not reproduce byte for byte is not evidence",
        )
    inputs = meta.get("provenance", {}).get("inputs")
    hashed = hashes_by_path(inputs)
    for field in ("netlist", "gds", "generator"):
        value = design.get(field)
        if not isinstance(value, str) or value not in hashed:
            findings.add(
                tag, f"{name}: design.{field} {value!r} is not in provenance.inputs (unhashed input)"
            )
    gds = design.get("gds")
    gds_hash = hashed.get(gds) if isinstance(gds, str) else None
    if gds_hash is not None and gds_hash != str(repro.get("gds_sha256")):
        findings.add(
            tag,
            f"{name}: reproducibility.gds_sha256 does not equal the GDS's provenance.inputs hash",
        )

    # 9b. curated DRC: clean, and the deck's blind spots are in the record.
    drc = stages.get("drc_curated")
    if isinstance(drc, dict):
        if drc.get("status") != "clean" or drc.get("violation_count") != 0:
            findings.add(
                tag,
                f"{name}: stages.drc_curated is status {drc.get('status')!r} with "
                f"{drc.get('violation_count')!r} violations; the record must be clean",
            )
        cov = drc.get("coverage") if isinstance(drc.get("coverage"), dict) else {}
        for key in ("layers_in_stream_without_rules", "rules_skipped", "deck_scope"):
            if not isinstance(cov.get(key), list):
                findings.add(tag, f"{name}: stages.drc_curated.coverage.{key} must be a list (quote it verbatim)")
        if not cov.get("deck_scope"):
            findings.add(
                tag,
                f"{name}: stages.drc_curated.coverage.deck_scope is empty -- a clean verdict "
                "that does not say what the deck covers is a false claim",
            )

    # 9c. native DRC: a zero-finding run is clean only against its category assertion.
    nat = stages.get("drc_native")
    if isinstance(nat, dict):
        if nat.get("status") != "clean" or nat.get("violation_count") != 0:
            findings.add(
                tag,
                f"{name}: stages.drc_native is status {nat.get('status')!r} with "
                f"{nat.get('violation_count')!r} violations; the record must be clean",
            )
        expected, declared = nat.get("expected_rule_categories"), nat.get("declared_rule_categories")
        if not _is_count(expected) or expected <= 0 or expected != declared:
            findings.add(
                tag,
                f"{name}: stages.drc_native.expected_rule_categories ({expected!r}) must be a "
                f"positive count equal to declared_rule_categories ({declared!r}); without the "
                "assertion a zero-finding native run is coverage_unknown, not clean",
            )

    # 9d. LVS: a match, and nothing but warnings was left over.
    lvs = stages.get("lvs")
    if isinstance(lvs, dict):
        if lvs.get("status") != "match":
            findings.add(tag, f"{name}: stages.lvs.status is {lvs.get('status')!r}, not 'match'")
        counts = lvs.get("counts")
        if isinstance(counts, dict):
            for kind in ("devices", "nets", "pins"):
                row = counts.get(kind) if isinstance(counts.get(kind), dict) else {}
                values = [row.get("layout"), row.get("reference"), row.get("matched")]
                if not all(_is_count(v) for v in values) or len(set(values)) != 1 or values[0] <= 0:
                    findings.add(
                        tag,
                        f"{name}: stages.lvs.counts.{kind} is {row!r}; layout, reference and "
                        "matched must be one positive number",
                    )
        warnings = lvs.get("warnings_only_mismatches")
        if isinstance(warnings, list) and lvs.get("mismatch_count") != len(warnings):
            findings.add(
                tag,
                f"{name}: stages.lvs.mismatch_count ({lvs.get('mismatch_count')!r}) is not the "
                f"{len(warnings)} warning(s) listed -- a match may carry warnings only, all listed",
            )
        if lvs.get("body_verification") is None and not str(lvs.get("body_verification_note", "")).strip():
            findings.add(
                tag,
                f"{name}: stages.lvs.body_verification is null with no body_verification_note -- "
                "an unreported field must say why",
            )
        power = lvs.get("power_connectivity") if isinstance(lvs.get("power_connectivity"), dict) else {}
        status = power.get("status")
        if not isinstance(status, str) or status not in VALID_ANALOG_POWER_STATUSES:
            findings.add(
                tag,
                f"{name}: stages.lvs.power_connectivity.status {status!r} is not one "
                f"of {sorted(VALID_ANALOG_POWER_STATUSES)}",
            )
        elif status == "unchecked" and not str(power.get("reason", "")).strip():
            findings.add(tag, f"{name}: power_connectivity is 'unchecked' with no reason")

    # 9e. ERC: every supply net one island, ties actually checked, never skipped.
    erc = stages.get("erc")
    if isinstance(erc, dict):
        islands = erc.get("supply_islands")
        if not isinstance(islands, dict) or len(islands) < 2:
            findings.add(
                tag,
                f"{name}: stages.erc.supply_islands must name at least two supply nets, got {islands!r}",
            )
        if isinstance(islands, dict):
            for net, count in islands.items():
                if not _is_count(count) or count != 1:
                    findings.add(
                        tag,
                        f"{name}: stages.erc.supply_islands.{net} must be the integer 1, got {count!r}",
                    )
        if erc.get("erc_finding_count") != 0:
            findings.add(tag, f"{name}: stages.erc.erc_finding_count is {erc.get('erc_finding_count')!r}, not 0")
        if not erc.get("ties_checked"):
            findings.add(
                tag,
                f"{name}: stages.erc.ties_checked is empty -- no tie was actually graded "
                "(a degenerate or undeclared tie is skipped work, not a pass)",
            )
        if erc.get("ties_skipped"):
            findings.add(tag, f"{name}: stages.erc.ties_skipped is {erc.get('ties_skipped')!r}; a skipped tie is not a pass")
        if erc.get("status") != "clean" and not str(erc.get("status_note", "")).strip():
            findings.add(
                tag,
                f"{name}: stages.erc.status is {erc.get('status')!r} with no status_note saying why "
                "it is not 'clean'",
            )

    # 9f. the decks and device models came from the pinned PDK revision (#151).
    # The pin document is the invocation's one read of the file -- the bytes
    # every freshness check digested (issue #714). A superseded record keeps
    # this date-sensitive check; only its freshness is exempt.
    pdk = meta.get("provenance", {}).get("pdk")
    commit = pdk.get("open_pdks_commit") if isinstance(pdk, dict) else None
    if isinstance(commit, str) and pins.exists:
        document = pins.document
        if not isinstance(document, dict):
            findings.add(
                tag,
                f"{name}: {ANALOG_PDK_PINS_REL} is not a JSON object, so provenance.pdk."
                f"open_pdks_commit {commit} cannot be checked against a pin",
            )
        else:
            allowed = {document.get("current", {}).get("open_pdks_commit")}
            stamp = str(meta.get("record_id", ""))[:8]
            for retired in document.get("retired", []):
                if isinstance(retired, dict) and stamp <= str(retired.get("records_through", "")):
                    allowed.add(retired.get("open_pdks_commit"))
            if commit not in allowed:
                findings.add(
                    tag,
                    f"{name}: provenance.pdk.open_pdks_commit {commit} is not a pin "
                    f"{ANALOG_PDK_PINS_REL} accepts for this record's date (the decks and "
                    "models must match the pinned PDK)",
                )

    # 9g. every report from this run has a frozen, hash-anchored copy. The two
    # a post-cutoff record compares are cited once, here, and read once,
    # whole, so that one open serves both the digest and the comparison
    # (issues #699 and #755); every other artifact keeps streaming.
    post_cutoff = str(meta.get("record_id") or "") > ANALOG_SUBSTRATE_ISOLATION_CUTOFF
    artifacts = meta.get("provenance", {}).get("artifacts")
    cited_paths: dict[str, str] = {}
    kept: dict[str, bytes] = {}
    if isinstance(artifacts, list):
        names = {Path(str(a.get("path", ""))).name for a in artifacts if isinstance(a, dict)}
        required = set(ANALOG_REPORT_NAMES)
        if f"layout/analog/{meta.get('block')}/request-lvs-curated.json" in hashed:
            required.update(("lvs-curated-baseline-report.json", "lvs-curated-report.json"))
        missing = sorted(required - names)
        if missing:
            findings.add(tag, f"{name}: provenance.artifacts omits report(s) {missing}")
        if post_cutoff:
            cited_paths = cited_report_paths(meta, ANALOG_REPORTS)
        check_hashed_entries(
            artifacts, name, "artifacts", tag, findings,
            keep=set(cited_paths.values()), kept=kept,
        )

    # 9h. past the cutoff, the substrate-isolation and curated-LVS reads are
    # the frozen reports' own, compared from the bytes 9g digested.
    if post_cutoff and isinstance(erc, dict):
        _check_analog_erc_substrate_isolation(meta, path, hashed, findings, cited_paths, kept)
        _check_analog_curated_lvs_supply(meta, path, findings, cited_paths, kept)

    gaps = meta.get("tool_gaps")
    if not isinstance(gaps, list) or not all(isinstance(g, str) and g.startswith("https://") for g in gaps):
        findings.add(tag, f"{name}: tool_gaps must be a list of https URLs (the upstream filings made)")


# --------------------------------------------------------------------------
# Rule 10 -- physical records of the real top (issue #117)
# --------------------------------------------------------------------------
# Two corners, two jobs (decision record 0017). The nominal corner is where
# the standing synthesis-only record resolves. The layout-of-record corner is
# the build committed under layout/ -- the one record per run that cites the
# layout copies and the ERC report -- and the DEF every corner's gating STA
# reads. Before 0017 the nominal corner's build was the one committed, so a
# superseded nominal-corner record may still cite `layout/`.
NOMINAL_CORNER = "tt_025C_1v80"
LAYOUT_OF_RECORD_CORNER = "ss_n40C_1v60"
LAYOUT_OF_RECORD_DECISION = "spec/decision-records/0017-utmi-top-layout-of-record.md"
PHYSICAL_DEF = PHYSICAL_LAYOUT_COPIES[1]
PHYSICAL_ERC_REPORT = "layout/erc-supply-report-usb_utmi_top.json"
PHYSICAL_ERC_SPEC = "layout/erc-supply-spec-usb_utmi_top.json"
# The reports `check_physical` compares the record against; each is read once
# per record so its provenance digest and its compared JSON share one open.
PHYSICAL_REPORTS = (
    "place-and-route-report.json",
    "sta-report.json",
    "lvs-report.json",
    "drc-report.json",
    Path(PHYSICAL_ERC_REPORT).name,
)


def supply_to_signal_pairings(lvs: dict) -> list[dict]:
    """`net_correspondence` rows pairing a layout supply net with a reference signal net.

    The stub's LVS reports carry `{"layout": "VGND", "reference": "TXREADY"}`
    under an overall `match` (issues #59/#66/#69, klayout-tools#2136): its
    gate-level-Verilog reference has no supply pins, so nothing rejects the
    pairing. One implementation for the driver (which records the list) and
    the lint (which re-derives it from the committed envelope).
    """
    supplies = set((lvs.get("power_connectivity") or {}).get("power_pins") or []) | {
        "VPWR",
        "VGND",
        "VPB",
        "VNB",
    }
    return [
        {"layout": r.get("layout"), "reference": r.get("reference"), "pin": r.get("pin")}
        for r in (lvs.get("net_correspondence") or [])
        if isinstance(r, dict) and r.get("layout") in supplies and r.get("reference") is not None
    ]


def artifact_entry(meta: dict, name: str) -> dict | None:
    """The `provenance.artifacts` entry for the file called `name`, or `None`."""
    for entry in meta.get("provenance", {}).get("artifacts") or []:
        if isinstance(entry, dict) and str(entry.get("path", "")).endswith("/" + name):
            return entry
    return None


def cited_report_paths(meta: dict, reports: tuple[str, ...] = PHYSICAL_REPORTS) -> dict[str, str]:
    """`{report name: cited path}` over the compared `reports`, first match each.

    Resolved once per record, and the one decision of which citation a
    compared report names: the hash pass retains the bytes of these paths
    and `load_report` reads them, so retention and comparison cannot pick
    different rows (issue #755).
    """
    paths: dict[str, str] = {}
    for report in reports:
        entry = artifact_entry(meta, report)
        if entry is not None:
            paths[report] = str(entry["path"])
    return paths


def load_report(cited: dict[str, str], name: str, kept: dict[str, bytes]):
    """A compared report's JSON, parsed from the bytes its provenance check digested.

    `cited` is `cited_report_paths`' selection for this record -- the paths
    the hash pass was asked to retain -- and `kept` maps each to the bytes
    `check_hashed_entries` read for it, so the verdict comparison sees
    exactly the bytes the digest came from, never a re-read. Only when the
    hash loop opened none (a malformed entry, or a file that is gone) is that
    same selected path read here; a report that is missing or not JSON is
    `None`.
    """
    rel = cited.get(name)
    if rel is None:
        return None
    path = REPO_ROOT / rel
    if rel in kept:
        try:
            return load_json_bytes(kept[rel])
        except json.JSONDecodeError:
            return None
    if not path.is_file():
        return None
    try:
        return load_json(path)
    except json.JSONDecodeError:
        return None


def retained_text(rel: str, path: Path, kept: dict[str, bytes]) -> str:
    """`path.read_text(encoding="utf-8")` over the bytes retained for `rel`.

    When `check_hashed_entries` or `retain_pinned_bytes` read `rel` whole
    into `kept`, the text is decoded from those very bytes -- the ones the
    provenance digest was taken from, universal newlines and all -- so a
    caller that parses the file never sees a second read. Only when no hash
    check opened that path (the record does not cite it, or the file is gone)
    does this read the file.
    """
    if rel not in kept:
        return path.read_text(encoding="utf-8")
    with io.TextIOWrapper(io.BytesIO(kept[rel]), encoding="utf-8") as handle:
        return handle.read()


def retain_pinned_bytes(rel: str, path: Path, pinned: str, kept: dict[str, bytes]) -> bool:
    """Read `path` once and retain its bytes as `kept[rel]` while they hash to `pinned`.

    The historical netlist guard of a superseded post-layout record, whose
    freshness pass retained nothing: the digest is taken from the bytes read
    and, when it is the record's pin, those same bytes are handed back for
    `retained_text`, so the coverage is never decoded from a second read
    (issue #716). A replaced file is neither retained nor a finding.
    """
    data = path.read_bytes()
    if "sha256:" + hashlib.sha256(data).hexdigest() != pinned:
        return False
    kept[rel] = data
    return True


def _erc_lists(report: dict) -> tuple[list, list, list]:
    cov = report.get("erc_coverage") or {}
    checked = cov.get("checked") or []
    return (
        [x for x in checked if str(x).startswith("erc.missing_tie")],
        [x for x in (cov.get("skipped") or []) if "missing_tie" in json.dumps(x)],
        [x for x in checked if str(x).startswith("erc.supply_short")],
    )


def physical_eligibility_problem(meta: dict, missing_domains: list[str]) -> str | None:
    """Why this record cannot claim item-5 corner eligibility, or `None`.

    The one eligibility rule, shared by the lint and its tests: a constrained
    measurement of both declared clock domains, no unclocked register, no
    unconstrained endpoint, and non-negative setup and hold WNS/TNS -- with
    the numbers taken from the record and required to equal the committed
    STA envelope by `check_physical`.

    `missing_domains` is the clock audit's own result: the sorted declared
    domains that `timing.coverage.clocks_applied` does not name, which
    `check_physical` also reports as its finding. The verdict is read off
    that list and never derives a second one (issue #818).
    """
    timing = meta.get("timing") or {}
    cov = timing.get("coverage") or {}
    cc = cov.get("constraint_completeness") or {}
    wns, tns = timing.get("worst_slack_ns"), timing.get("total_negative_slack_ns")
    hw, ht = timing.get("worst_hold_slack_ns"), timing.get("total_negative_hold_slack_ns")
    hold_ok = hold_slack_ok(hw, ht)
    if timing.get("verdict") != "pass" or is_sentinel(wns) or pass_problem(wns, tns):
        return "the setup verdict is not a constrained pass"
    if timing.get("hold_verdict") != "pass" or not hold_ok:
        return "the hold verdict is not a non-negative measurement"
    if cov.get("timing_status") != "constrained":
        return f"timing_status is {cov.get('timing_status')!r}, not 'constrained'"
    if missing_domains:
        return f"STA did not constrain clock domain(s) {missing_domains}"
    if cc.get("unclocked_registers") != 0 or cc.get("unconstrained_endpoints") != 0:
        return (
            f"{cc.get('unclocked_registers')} unclocked register(s) and "
            f"{cc.get('unconstrained_endpoints')} unconstrained endpoint(s) remain"
        )
    if cc.get("status") != "complete":
        return f"constraint_completeness is {cc.get('status')!r}"
    return None


def check_physical(
    meta: dict,
    path: Path,
    findings: Findings,
    *,
    is_superseded: bool = False,
    rtl_sources: RtlSourceInventory | None = None,
    committed_def: str | None = None,
) -> None:
    """Hold a `physical` record to its own committed envelopes.

    Failed runs stay failed evidence (issue #117), so a `fail` verdict, a
    dirty DRC or a power mismatch is not a finding here; what is, is a record
    whose verdict, count or coverage figure differs from the envelope it
    cites, that claims more than the envelopes carry -- a pass on a
    sentinel, an item-5 eligibility with a negative margin, a missing clock
    domain, or a supply-to-signal pairing the LVS report does not have -- or,
    standing, whose gating STA read a DEF other than the committed
    `layout/usb_utmi_top.def` (decision record 0017: one layout, six
    verdicts). Only the layout-of-record corner's record (the nominal
    corner's, before 0017) may cite the `layout/` copies and the ERC report.

    `rtl_sources` is the invocation's listing of `rtl/usb_*.v`, shared with
    the synthesis-only and post-layout checks (issue #771); without one this
    check lists the directory for itself. `committed_def` is the
    invocation's digest of the committed DEF, hashed once for every record;
    without one this check hashes the file for itself.
    """
    if meta.get("record_kind") != RECORD_KIND_PHYSICAL:
        return
    name = path.name
    tag = "physical"
    stages = meta.get("stages")
    if not isinstance(stages, dict):
        return  # reported by check_required_fields

    # 10a. identity: the real top, its RTL, its committed netlist, a design claim.
    design = meta.get("design") or {}
    if design.get("hdl_toplevel") != PHYSICAL_TOP:
        findings.add(tag, f"{name}: design.hdl_toplevel is {design.get('hdl_toplevel')!r}, not {PHYSICAL_TOP!r}")
    if design.get("anchors_design_claim") is not True:
        findings.add(
            tag,
            f"{name}: design.anchors_design_claim must be true -- this is the real top's "
            "physical evidence, and declining the claim hides it",
        )
    inputs = meta.get("provenance", {}).get("inputs")
    hashed = hashes_by_path(inputs)
    on_disk = (RtlSourceInventory() if rtl_sources is None else rtl_sources).sources
    sources = design.get("sources")
    if sources != on_disk:
        findings.add(
            tag,
            f"{name}: design.sources does not name exactly the rtl/usb_*.v in the tree "
            f"(record: {sources}, tree: {on_disk}) -- a mismatched design identity",
        )
    for index, src in enumerate(sources or []):
        if not isinstance(src, str):
            findings.add(tag, f"{name}: design.sources[{index}] must be a string, got {src!r}")
        elif src not in hashed:
            findings.add(tag, f"{name}: source {src} is not in provenance.inputs (unhashed source)")
    netlist = design.get("netlist") if isinstance(design.get("netlist"), dict) else {}
    if netlist.get("path") != "design/netlist/usb_utmi_top.v":
        findings.add(tag, f"{name}: design.netlist.path is {netlist.get('path')!r}, not the committed netlist")
    elif netlist.get("path") not in hashed:
        findings.add(tag, f"{name}: design.netlist.path is not in provenance.inputs (unhashed input)")
    elif hashed.get(netlist.get("path")) != netlist.get("sha256"):
        findings.add(
            tag,
            f"{name}: design.netlist.sha256 does not equal the netlist's provenance.inputs hash",
        )

    # 10b. every request and envelope is committed, hashed, and this corner's own.
    artifacts = meta.get("provenance", {}).get("artifacts")
    names = (
        {Path(str(a.get("path", ""))).name for a in artifacts if isinstance(a, dict)}
        if isinstance(artifacts, list)
        else set()
    )
    missing = sorted(set(PHYSICAL_ENVELOPES + PHYSICAL_REQUESTS) - names)
    if missing:
        findings.add(tag, f"{name}: provenance.artifacts omits {missing}")
    cited = {str(a.get("path")) for a in (artifacts or []) if isinstance(a, dict)}
    shared_outputs = (*PHYSICAL_LAYOUT_COPIES, PHYSICAL_ERC_REPORT)
    absent = sorted(set(shared_outputs) - cited)
    carries_layout = bool(cited.intersection(shared_outputs))
    corner = meta.get("corner")
    of_record = corner == LAYOUT_OF_RECORD_CORNER
    if carries_layout and not of_record and corner != NOMINAL_CORNER:
        findings.add(
            tag,
            f"{name}: a {corner!r} record cites layout/ artifact(s) "
            f"{sorted(cited.intersection(shared_outputs))}; only the layout-of-record "
            f"corner's ({LAYOUT_OF_RECORD_CORNER}) physical files are committed -- the "
            "nominal corner's for records minted before decision record 0017",
        )
    if (carries_layout or (of_record and not is_superseded)) and absent:
        findings.add(
            tag,
            f"{name}: a record of {corner!r} must cite {absent} -- the committed layout "
            "copies and the ERC report are the evidence the lint re-reads, and only "
            f"the layout-of-record corner's standing record ({LAYOUT_OF_RECORD_CORNER}) "
            "carries them",
        )
    # A new layout-of-record run replaces the shared layout copies. Each run's
    # own requests and envelopes stay pinned, including those of superseded
    # runs. The compared reports are cited once, here: the same paths decide
    # which bytes the hash pass retains and which the comparisons parse
    # (issue #755).
    replaced = set()
    cited_paths: dict[str, str] = {}
    kept: dict[str, bytes] = {}
    if isinstance(artifacts, list):
        cited_paths = cited_report_paths(meta)
        replaced = check_hashed_entries(
            artifacts, name, "artifacts", tag, findings,
            exempt=lambda rel: is_superseded and rel in shared_outputs,
            keep=set(cited_paths.values()), kept=kept,
        )

    # 10c. timing: every figure equals the gating STA envelope.
    timing = meta.get("timing") or {}
    cov = timing.get("coverage") or {}
    sta = load_report(cited_paths, "sta-report.json", kept)
    if sta is not None:
        for key in (
            "worst_slack_ns",
            "total_negative_slack_ns",
            "worst_hold_slack_ns",
            "total_negative_hold_slack_ns",
        ):
            if timing.get(key) != sta.get(key):
                findings.add(
                    tag,
                    f"{name}: timing.{key} is {timing.get(key)!r} but sta-report.json says "
                    f"{sta.get(key)!r} -- the record must quote its envelope",
                )
        if cov.get("timing_status") != sta.get("timing_status"):
            findings.add(
                tag,
                f"{name}: timing.coverage.timing_status is {cov.get('timing_status')!r} but "
                f"sta-report.json says {sta.get('timing_status')!r}",
            )
        targets = (sta.get("clock_targets") or {}).get("clocks") or []
        applied = [(c.get("port"), c.get("period_ns")) for c in targets if isinstance(c, dict)]
        recorded = [(c.get("port"), c.get("period_ns")) for c in (cov.get("clocks_applied") or []) if isinstance(c, dict)]
        if recorded != applied:
            findings.add(
                tag,
                f"{name}: timing.coverage.clocks_applied is {cov.get('clocks_applied')!r} but "
                f"sta-report.json applied {targets!r}",
            )
        cc = sta.get("constraint_completeness") or {}
        rcc = cov.get("constraint_completeness") or {}
        for key in ("unconstrained_endpoints", "unclocked_registers"):
            if rcc.get(key) != (cc.get(key) or {}).get("count"):
                findings.add(
                    tag,
                    f"{name}: timing.coverage.constraint_completeness.{key} is {rcc.get(key)!r} "
                    f"but sta-report.json counts {(cc.get(key) or {}).get('count')!r}",
                )
        sta_stage = stages.get("sta") if isinstance(stages.get("sta"), dict) else {}
        if sta_stage.get("timing_status") != sta.get("timing_status"):
            findings.add(tag, f"{name}: stages.sta.timing_status differs from sta-report.json")
    # 10c'. one DEF, six verdicts (decision record 0017): the gating STA
    # envelope hashed the committed layout/usb_utmi_top.def, and a record
    # that names its timed DEF names that hash. A superseded record is frozen
    # evidence of the layout it timed and is held only to its own envelope.
    sta_input = ((sta.get("provenance") or {}).get("input") or {}).get("content_hash") if sta else None
    timed = timing.get("timed_def") if isinstance(timing.get("timed_def"), dict) else None
    if timed is not None:
        if timed.get("sha256") != sta_input:
            findings.add(
                tag,
                f"{name}: timing.timed_def.sha256 is {timed.get('sha256')!r} but sta-report.json "
                f"hashed {sta_input!r} -- the record must name the DEF its gating STA read",
            )
        if timed.get("path") != PHYSICAL_DEF or timed.get("corner") != LAYOUT_OF_RECORD_CORNER:
            findings.add(
                tag,
                f"{name}: timing.timed_def must name {PHYSICAL_DEF} of the "
                f"{LAYOUT_OF_RECORD_CORNER} build, not {timed.get('path')!r} of {timed.get('corner')!r}",
            )
    if not is_superseded and sta is not None:
        if committed_def is None:
            committed_def = sha256_file(REPO_ROOT / PHYSICAL_DEF) if (REPO_ROOT / PHYSICAL_DEF).is_file() else None
        if committed_def is None:
            findings.add(tag, f"{name}: {PHYSICAL_DEF} is not committed; no layout of record to time")
        elif sta_input != committed_def:
            findings.add(
                tag,
                f"{name}: the gating STA read a DEF hashing {sta_input!r}, not the committed "
                f"{PHYSICAL_DEF} ({committed_def[:19]}...) -- a standing record's timing verdict "
                f"is about the layout of record only ({LAYOUT_OF_RECORD_DECISION})",
            )
    applied_ports = set()
    for index, clock in enumerate(cov.get("clocks_applied") or []):
        if not isinstance(clock, dict):
            continue
        port = clock.get("port")
        if isinstance(port, str):
            applied_ports.add(port)
        else:
            findings.add(
                tag,
                f"{name}: timing.coverage.clocks_applied[{index}].port must be a string, "
                f"got {port!r}",
            )
    undeclared = sorted(set(PHYSICAL_CLOCK_DOMAINS) - applied_ports)
    if undeclared:
        findings.add(
            tag,
            f"{name}: STA did not constrain clock domain(s) {undeclared} -- every register in "
            "each declared domain must be timed before the corner reads as covered",
        )
    if timing.get("waiver") is not None or timing.get("verdict") == "waived":
        findings.add(
            tag,
            f"{name}: a physical record carries no waiver -- the physical driver consults "
            "none, and a negative margin is recorded, never waived into a pass",
        )
    hw, ht = timing.get("worst_hold_slack_ns"), timing.get("total_negative_hold_slack_ns")
    hold_ok = hold_slack_ok(hw, ht)
    if timing.get("hold_verdict") == "pass" and not hold_ok:
        findings.add(tag, f"{name}: timing.hold_verdict is 'pass' but hold WNS/TNS is {hw}/{ht}")
    if timing.get("hold_verdict") == "fail" and hold_ok:
        findings.add(
            tag,
            f"{name}: timing.hold_verdict is 'fail' but hold WNS {hw} ns and TNS {ht} ns are "
            "non-negative -- state the real verdict",
        )
    problem = physical_eligibility_problem(meta, undeclared)
    if cov.get("corner_eligible") is True and problem:
        findings.add(
            tag,
            f"{name}: timing.coverage.corner_eligible is true but {problem} -- a sentinel, a "
            "coverage gap or a negative margin cannot become success",
        )
    if cov.get("corner_eligible") is False and problem is None:
        findings.add(
            tag,
            f"{name}: timing.coverage.corner_eligible is false but every eligibility condition "
            "holds -- the record understates its own evidence",
        )

    # 10d. place and route: the PDN echo and the clock roots are the envelope's.
    par = load_report(cited_paths, "place-and-route-report.json", kept)
    sp = stages.get("place_and_route") if isinstance(stages.get("place_and_route"), dict) else {}
    if par is not None:
        for key in ("status", "stage_reached", "power", "clock_roots"):
            if sp.get(key) != par.get(key):
                findings.add(
                    tag,
                    f"{name}: stages.place_and_route.{key} differs from place-and-route-report.json",
                )
    if (sp.get("power") or {}).get("pdn") is not True:
        findings.add(
            tag,
            f"{name}: stages.place_and_route.power.pdn is not true -- the real top must be "
            "built with the committed PDN, and a record without it is not the template's evidence",
        )

    # 10e. LVS: verdict, warnings and the supply-to-signal pairing are the envelope's.
    lvs = load_report(cited_paths, "lvs-report.json", kept)
    sl = stages.get("lvs") if isinstance(stages.get("lvs"), dict) else {}
    if lvs is not None:
        for key in ("status", "error_count"):
            if sl.get(key) != lvs.get(key):
                findings.add(tag, f"{name}: stages.lvs.{key} differs from lvs-report.json")
        envelope_warnings = [m for m in (lvs.get("mismatches") or []) if m.get("severity") != "error"]
        if len(sl.get("warnings_only_mismatches") or []) != len(envelope_warnings):
            findings.add(
                tag,
                f"{name}: stages.lvs.warnings_only_mismatches lists {len(sl.get('warnings_only_mismatches') or [])} "
                f"entr(ies) but lvs-report.json carries {len(envelope_warnings)} warning(s)",
            )
        if sl.get("supply_to_signal_pairings") != supply_to_signal_pairings(lvs):
            findings.add(
                tag,
                f"{name}: stages.lvs.supply_to_signal_pairings is {sl.get('supply_to_signal_pairings')!r} "
                f"but lvs-report.json carries {supply_to_signal_pairings(lvs)!r} -- the "
                "VGND-to-signal artifact (#66, #69) is recorded or absent, never asserted",
            )
        env_power = lvs.get("power_connectivity") or {}
        rec_power = sl.get("power_connectivity") if isinstance(sl.get("power_connectivity"), dict) else {}
        if rec_power.get("status") != env_power.get("status") or rec_power.get(
            "unchecked_expected_pins"
        ) != env_power.get("unchecked_expected_pins"):
            findings.add(
                tag,
                f"{name}: stages.lvs.power_connectivity differs from lvs-report.json's block",
            )

    # 10f. DRC: verdict, count and deck hash are the envelope's (the pinned deck
    # and gap enumeration are `check_drc_deck`'s).
    drc = load_report(cited_paths, "drc-report.json", kept)
    sd = stages.get("drc") if isinstance(stages.get("drc"), dict) else {}
    if drc is not None:
        for key in ("status", "violation_count", "coverage"):
            if sd.get(key) != drc.get(key):
                findings.add(tag, f"{name}: stages.drc.{key} differs from drc-report.json")
        env_hash = (drc.get("provenance") or {}).get("deck", {}).get("content_hash")
        if (sd.get("deck") or {}).get("content_hash") != env_hash:
            findings.add(tag, f"{name}: stages.drc.deck.content_hash differs from drc-report.json")

    # 10g. the ERC supply read: once per run, on the record that carries the
    # committed layout, quoted verbatim.
    erc = stages.get("erc") if isinstance(stages.get("erc"), dict) else {}
    if not carries_layout:
        if erc.get("ran") is not False or not str(erc.get("reason", "")).strip():
            findings.add(
                tag,
                f"{name}: a record that cites no layout/ copy must carry stages.erc ran false "
                "with a reason pointing at the record that took the supply read",
            )
        return
    if erc.get("ran") is not True:
        findings.add(
            tag,
            f"{name}: the record that cites the committed layout copies must carry the ERC supply read",
        )
        return
    gds_hash = (artifact_entry(meta, Path(PHYSICAL_LAYOUT_COPIES[0]).name) or {}).get("content_hash")
    if erc.get("input_content_hash") != gds_hash:
        findings.add(
            tag,
            f"{name}: stages.erc.input_content_hash ({erc.get('input_content_hash')!r}) is not the "
            "committed layout/usb_utmi_top.gds hash this record cites -- the ERC report must "
            "be the one run against the committed GDS",
        )
    if erc.get("spec_content_hash") != hashed.get(PHYSICAL_ERC_SPEC):
        findings.add(
            tag,
            f"{name}: stages.erc.spec_content_hash does not equal the {PHYSICAL_ERC_SPEC} hash "
            "in provenance.inputs",
        )
    if PHYSICAL_ERC_REPORT in replaced:
        return  # The shared ERC report now describes the successor.
    report = load_report(cited_paths, Path(PHYSICAL_ERC_REPORT).name, kept)
    if report is None:
        findings.add(tag, f"{name}: {PHYSICAL_ERC_REPORT} is not a readable cited artifact")
        return
    ties_checked, ties_skipped, short_checked = _erc_lists(report)
    expected = {
        "erc_status": report.get("erc_status"),
        "erc_finding_count": report.get("erc_finding_count"),
        "supply_islands": {n.get("name"): n.get("matched_islands") for n in (report.get("nets") or [])},
        "ties_checked": ties_checked,
        "ties_skipped": ties_skipped,
        "supply_short_checked": short_checked,
        "connectivity_inapplicable": (report.get("erc_coverage") or {}).get("inapplicable") or [],
    }
    for key, value in expected.items():
        if erc.get(key) != value:
            findings.add(
                tag,
                f"{name}: stages.erc.{key} is {erc.get(key)!r} but {Path(PHYSICAL_ERC_REPORT).name} "
                f"says {value!r}",
            )
    tally: dict[str, int] = {}
    for gate in report.get("gates") or []:
        v = gate.get("antenna_verdict")
        tally[v] = tally.get(v, 0) + 1
    antenna = erc.get("antenna") if isinstance(erc.get("antenna"), dict) else {}
    if antenna.get("status") != report.get("status") or antenna.get("verdicts") != tally:
        findings.add(
            tag,
            f"{name}: stages.erc.antenna must quote the report's status ({report.get('status')!r}) "
            f"and verdict tally ({tally!r})",
        )


def _postlayout_dropped(envelope: dict) -> dict:
    dropped = ((envelope.get("environment") or {}).get("sdf") or {}).get("dropped") or {}
    return {key: int((block or {}).get("count") or 0) for key, block in sorted(dropped.items())}


def check_postlayout(
    meta: dict,
    path: Path,
    findings: Findings,
    *,
    by_filename: dict[str, dict],
    is_superseded: bool = False,
    retained: dict[str, bytes] | None = None,
    rtl_sources: RtlSourceInventory | None = None,
    spef: PostlayoutSpefSnapshot | None = None,
) -> None:
    """Hold a `postlayout-verification` record to its own committed envelopes.

    Issue #209, T1 item 7 (digital). Every verdict, count and hash in the
    record must equal the committed envelope it cites: the extraction's
    status, net count and RC counts; the SDF-producing session's clocks,
    slack numbers and SPEF/SDF hashes; both functional-verification runs'
    counts, failing tests and SDF annotation. Each of these four envelopes is
    opened once per record: the bytes the provenance digest was taken from are
    the ones parsed for the comparison (issue #686). The committed SDF is the
    same: the coverage below is re-derived from the bytes its artifact digest
    came from, never from a second read (issue #703). So is the as-built
    netlist: the coverage is decoded from the bytes the freshness pass
    digested for this record, which `retained` hands over (issue #709) -- or,
    for a superseded record, which freshness skips, from the one read the
    coverage guard below takes its digest from (issue #716). Only a netlist
    no hash check read -- a standing record that does not cite it -- is read
    from disk, and only an input the coverage still has to read is looked
    for there: one whose bytes were retained is not asked of the filesystem
    again (issue #813). The committed SPEF is hashed once per lint, not per
    record: no check parses it, so every record's artifact citation is judged
    by the one digest `spef` took, or by its absence (issue #828). Beyond
    that it refuses:

    - a record that declines the design claim, names another top, or hashes a
      GDS, DEF or as-built netlist that is not what the `physical` record it
      names in `design.netlist.physical_record` wrote -- the post-layout
      verification must be of the committed layout;
    - a cited run that is not SDF-annotated (`environment.sdf.annotated` is
      the grader's post-layout test for item 7, and the record must quote it),
      or whose test set is not exactly the full suite minus the excluded
      white-box tests, or an excluded test that did not fail on the full run
      with AttributeError on an internal net it declares;
    - a `clock_domain_coverage` block that differs from what the committed
      as-built netlist and SDF actually give (re-derived here, stdlib only), or
      a domain whose registers are not all named by the SDF;
    - a `timing` block (this stage quotes the SDF-producing session under
      `stages.sta_sdf` and makes no timing verdict), or a
      `claims.post_layout_functional: true` the cited envelope does not carry.

    A failed cited run is **not** a finding: the record stands as the
    measurement, `claims.post_layout_functional` is false, and `signoff/
    check.py` is what refuses to cite it.

    `by_filename` is the experiment's parsed records keyed by filename -- the
    same bytes the manifest was checked against and the metadata checks read.
    The citation is resolved from it, never by opening a second copy of the
    cited file, so a `physical` record that the scan could not parse, or that
    is not in this experiment's `records/`, is reported here as the failed
    citation it is; the format error itself stays with the cited record,
    where the main scan reports it.

    `rtl_sources` is the invocation's listing of `rtl/usb_*.v`, shared with
    the synthesis-only and physical checks (issue #771); without one this
    check lists the directory for itself. `spef` is the invocation's read of
    the committed SPEF (issue #828); without one this check reads it for
    itself.
    """
    if meta.get("record_kind") != RECORD_KIND_POSTLAYOUT:
        return
    from postlayout_verify_utmi_top import (  # noqa: E402  (local: the driver imports this module)
        WHITEBOX_TESTS,
        clock_domain_coverage,
        fv_counts,
    )

    name = path.name
    tag = "postlayout"
    stages = meta.get("stages")
    if not isinstance(stages, dict):
        return  # reported by check_required_fields
    if isinstance(meta.get("timing"), dict):
        findings.add(
            tag,
            f"{name}: a postlayout-verification record carries a `timing` block -- this stage "
            "quotes the SDF-producing session under stages.sta_sdf and makes no timing verdict; "
            "the timing evidence is the physical record it consumed",
        )

    design = meta.get("design") or {}
    if design.get("hdl_toplevel") != PHYSICAL_TOP:
        findings.add(tag, f"{name}: design.hdl_toplevel is {design.get('hdl_toplevel')!r}, not {PHYSICAL_TOP!r}")
    if design.get("anchors_design_claim") is not True:
        findings.add(
            tag,
            f"{name}: design.anchors_design_claim must be true -- this is the real top's "
            "post-layout evidence, and declining the claim hides it",
        )
    inputs = meta.get("provenance", {}).get("inputs")
    hashed = hashes_by_path(inputs)
    on_disk = (RtlSourceInventory() if rtl_sources is None else rtl_sources).sources
    if design.get("sources") != on_disk:
        findings.add(
            tag,
            f"{name}: design.sources does not name exactly the rtl/usb_*.v in the tree "
            f"(record: {design.get('sources')}, tree: {on_disk})",
        )
    layout = design.get("layout") if isinstance(design.get("layout"), dict) else {}
    netlist = design.get("netlist") if isinstance(design.get("netlist"), dict) else {}
    committed_inputs = {
        "gds": (PHYSICAL_LAYOUT_COPIES[0], layout.get("gds")),
        "def": (PHYSICAL_LAYOUT_COPIES[1], layout.get("def")),
        "asbuilt": (PHYSICAL_LAYOUT_COPIES[2], netlist),
    }
    for role, (rel, block) in committed_inputs.items():
        block = block if isinstance(block, dict) else {}
        if block.get("path") != rel:
            findings.add(tag, f"{name}: design {role} path is {block.get('path')!r}, not {rel}")
        elif hashed.get(rel) != block.get("sha256"):
            findings.add(
                tag,
                f"{name}: design {role} sha256 does not equal the file's provenance.inputs hash "
                f"({rel})",
            )
    physical_id = netlist.get("physical_record")
    physical = by_filename.get(f"{physical_id}.md")
    if not isinstance(physical, dict) or physical.get("record_kind") != RECORD_KIND_PHYSICAL:
        findings.add(
            tag,
            f"{name}: design.netlist.physical_record {physical_id!r} is not a committed physical "
            "record -- the post-layout verification must name the run that produced the layout",
        )
    else:
        wrote = hashes_by_path((physical.get("provenance") or {}).get("artifacts"))
        for role, (rel, block) in committed_inputs.items():
            block = block if isinstance(block, dict) else {}
            if wrote.get(rel) != block.get("sha256"):
                findings.add(
                    tag,
                    f"{name}: {rel} hashes to {block.get('sha256')} but physical record "
                    f"{physical_id} wrote {wrote.get(rel)} -- this run verified a layout that "
                    "record did not produce",
                )

    artifacts = meta.get("provenance", {}).get("artifacts")
    artifact_hashes = (
        {str(a.get("path")): a.get("content_hash") for a in artifacts if isinstance(a, dict)}
        if isinstance(artifacts, list)
        else {}
    )
    artifact_names = {Path(rel).name for rel in artifact_hashes}
    missing = sorted(set(POSTLAYOUT_ENVELOPES + POSTLAYOUT_REQUESTS) - artifact_names)
    if missing:
        findings.add(tag, f"{name}: provenance.artifacts omits {missing}")
    absent = sorted(set(POSTLAYOUT_LAYOUT_OUTPUTS) - set(artifact_hashes))
    if absent:
        findings.add(
            tag,
            f"{name}: the record must cite {absent} -- the SPEF and SDF are the evidence the "
            "lint re-hashes against the envelopes",
        )
    replaced = set()
    kept: dict[str, bytes] = dict(retained or {})
    spef_rel, sdf_rel = POSTLAYOUT_LAYOUT_OUTPUTS
    cited_paths: dict[str, str] = {}
    if isinstance(artifacts, list):
        spef = spef if spef is not None else PostlayoutSpefSnapshot()
        # The envelopes are cited once, here: the same paths decide which
        # bytes the hash pass retains and which the comparisons parse.
        cited_paths = cited_report_paths(meta, POSTLAYOUT_ENVELOPES)
        replaced = check_hashed_entries(
            artifacts, name, "artifacts", tag, findings,
            exempt=lambda rel: is_superseded and rel in POSTLAYOUT_LAYOUT_OUTPUTS,
            keep=set(cited_paths.values()) | {sdf_rel}, kept=kept,
            observed=spef.observed(artifacts),
            use_observed_existence=True,
        )

    extract = stages.get("parasitics_extract") or {}
    extract_env = load_report(cited_paths, POSTLAYOUT_ENVELOPES[0], kept)
    if extract_env is None:
        findings.add(tag, f"{name}: {POSTLAYOUT_ENVELOPES[0]} is missing or unreadable")
    else:
        parasitics = extract_env.get("parasitics") or {}
        for key in ("status", "net_count", "pin_count"):
            if extract.get(key) != extract_env.get(key):
                findings.add(tag, f"{name}: stages.parasitics_extract.{key} is {extract.get(key)!r} but the envelope says {extract_env.get(key)!r}")
        for key in ("r_count", "c_count", "cc_count"):
            if extract.get(key) != parasitics.get(key):
                findings.add(tag, f"{name}: stages.parasitics_extract.{key} is {extract.get(key)!r} but the envelope says {parasitics.get(key)!r}")
        extract_prov = extract_env.get("provenance") or {}
        if extract.get("input_content_hash") != (extract_prov.get("input") or {}).get("content_hash"):
            findings.add(tag, f"{name}: stages.parasitics_extract.input_content_hash does not quote the envelope's provenance.input.content_hash")
        elif extract.get("input_content_hash") != (layout.get("gds") or {}).get("sha256"):
            findings.add(tag, f"{name}: the extraction ran on {extract.get('input_content_hash')}, not the committed {PHYSICAL_LAYOUT_COPIES[0]} this record hashes")
        if ((extract.get("deck") or {}).get("content_hash")) != ((extract_prov.get("deck") or {}).get("content_hash")):
            findings.add(tag, f"{name}: stages.parasitics_extract.deck.content_hash does not quote the envelope's deck")
        spef_block = extract.get("spef") if isinstance(extract.get("spef"), dict) else {}
        if spef_block.get("path") != spef_rel or spef_block.get("sha256") != artifact_hashes.get(spef_rel):
            findings.add(tag, f"{name}: stages.parasitics_extract.spef must name {spef_rel} at its provenance.artifacts hash")

    sta = stages.get("sta_sdf") or {}
    sta_env = load_report(cited_paths, POSTLAYOUT_ENVELOPES[1], kept)
    if sta_env is None:
        findings.add(tag, f"{name}: {POSTLAYOUT_ENVELOPES[1]} is missing or unreadable")
    else:
        for key in (
            "status",
            "engine",
            "engine_version",
            "geometry_source",
            "clock_targets",
            "timing_status",
            "worst_slack_ns",
            "total_negative_slack_ns",
            "worst_hold_slack_ns",
            "total_negative_hold_slack_ns",
            "setup_violation_count",
            "hold_violation_count",
        ):
            if sta.get(key) != sta_env.get(key):
                findings.add(tag, f"{name}: stages.sta_sdf.{key} is {sta.get(key)!r} but the envelope says {sta_env.get(key)!r}")
        clocks = {c.get("port") for c in ((sta_env.get("clock_targets") or {}).get("clocks") or [])}
        if clocks != set(PHYSICAL_CLOCK_DOMAINS):
            findings.add(tag, f"{name}: the SDF-producing session constrained {sorted(clocks)}, not both {PHYSICAL_CLOCK_DOMAINS}")
        spef_hash = "sha256:" + str(sta_env.get("spef_content_hash", "")).removeprefix("sha256:")
        sdf_hash = (sta_env.get("sdf") or {}).get("content_hash")
        if (sta.get("spef") or {}).get("sha256") != spef_hash or spef_hash != artifact_hashes.get(spef_rel):
            findings.add(tag, f"{name}: stages.sta_sdf.spef.sha256, the envelope's spef_content_hash and the {spef_rel} artifact hash must agree")
        if (sta.get("sdf") or {}).get("sha256") != sdf_hash or sdf_hash != artifact_hashes.get(sdf_rel):
            findings.add(tag, f"{name}: stages.sta_sdf.sdf.sha256, the envelope's sdf.content_hash and the {sdf_rel} artifact hash must agree")
        annotation = sta_env.get("spef_annotation") or {}
        if (sta.get("spef_annotation") or {}).get("annotation_complete") != annotation.get("annotation_complete"):
            findings.add(tag, f"{name}: stages.sta_sdf.spef_annotation.annotation_complete does not quote the envelope")
        completeness = sta_env.get("constraint_completeness") or {}
        if (sta.get("constraint_completeness") or {}).get("status") != completeness.get("status"):
            findings.add(tag, f"{name}: stages.sta_sdf.constraint_completeness.status does not quote the envelope")

    # The record's own netlist hash, bare, as `netlist_pin` is the envelope's.
    # One that is not a string is named here, and no run's hash equals it.
    design_sha = netlist.get("sha256")
    if isinstance(design_sha, str):
        design_pin = design_sha.removeprefix("sha256:")
    else:
        findings.add(tag, f"{name}: design.netlist.sha256 must be a string, got {design_sha!r}")
        design_pin = None

    blocks = {}
    for key, envelope_name in (
        ("functional_verification", POSTLAYOUT_ENVELOPES[3]),
        ("functional_verification_full_suite", POSTLAYOUT_ENVELOPES[2]),
    ):
        block = stages.get(key) or {}
        blocks[key] = (block, load_report(cited_paths, envelope_name, kept))
    for key, (block, envelope) in blocks.items():
        label = f"stages.{key}"
        if envelope is None:
            findings.add(tag, f"{name}: the {label} envelope is missing or unreadable")
            continue
        summary = fv_counts(envelope)
        failing_tests = summary.pop("failing_tests")
        for field, expected in summary.items():
            if block.get(field) != expected:
                findings.add(tag, f"{name}: {label}.{field} is {block.get(field)!r} but the envelope says {expected!r}")
        if block.get("failing_tests") != failing_tests:
            findings.add(tag, f"{name}: {label}.failing_tests does not list exactly the envelope's non-passing tests")
        environment = envelope.get("environment") or {}
        sdf_env = environment.get("sdf") or {}
        annotated = (block.get("sdf") or {}).get("annotated")
        if annotated is not sdf_env.get("annotated"):
            findings.add(tag, f"{name}: {label}.sdf.annotated is {annotated!r} but the envelope says {sdf_env.get('annotated')!r}")
        if annotated is not True:
            findings.add(tag, f"{name}: {label} was not SDF-annotated -- a postlayout-verification record whose regression ran without back-annotated delays is the pre-layout run item 7 excludes")
        provenance = envelope.get("provenance") or {}
        sdf_pin = "sha256:" + str(provenance.get("sdf_sha256", "")).removeprefix("sha256:")
        if ((block.get("sdf") or {}).get("file") or {}).get("sha256") != sdf_pin or sdf_pin != artifact_hashes.get(sdf_rel):
            findings.add(tag, f"{name}: {label}.sdf.file.sha256, the envelope's provenance.sdf_sha256 and the {sdf_rel} artifact hash must agree")
        sources = [e for e in (environment.get("sources") or []) if isinstance(e, dict)]
        dut = block.get("design_under_test") or {}
        netlist_pin = next(
            (
                e.get("sha256")
                for e in sources
                if isinstance(e.get("path"), str) and Path(e["path"]).name == Path(PHYSICAL_LAYOUT_COPIES[2]).name
            ),
            None,
        )
        if dut.get("path") != PHYSICAL_LAYOUT_COPIES[2]:
            findings.add(tag, f"{name}: {label}.design_under_test.path is {dut.get('path')!r}, not the as-built netlist")
        elif dut.get("sha256") != netlist_pin or dut.get("sha256") != design_pin:
            findings.add(tag, f"{name}: {label}.design_under_test.sha256 must equal the netlist's hash in the envelope's environment.sources and in design.netlist")
        if block.get("source_pin") != (provenance.get("input") or {}).get("content_hash"):
            findings.add(tag, f"{name}: {label}.source_pin does not quote the envelope's provenance.input.content_hash")
        if key == "functional_verification" and (block.get("sdf") or {}).get("dropped") != _postlayout_dropped(envelope):
            findings.add(tag, f"{name}: {label}.sdf.dropped does not quote the envelope's dropped classes and counts")

    cited, cited_env = blocks["functional_verification"]
    full, full_env = blocks["functional_verification_full_suite"]
    if cited_env is not None and full_env is not None:
        full_tests = {t.get("name"): t for t in (full_env.get("tests") or []) if isinstance(t, dict)}
        cited_names = sorted(t.get("name") for t in (cited_env.get("tests") or []) if isinstance(t, dict))
        selection = cited.get("testcase_selection") or {}
        excluded = {}
        for index, entry in enumerate(selection.get("excluded") or []):
            if not isinstance(entry, dict):
                continue
            ex_name = entry.get("name")
            if not isinstance(ex_name, str):
                findings.add(
                    tag,
                    f"{name}: stages.functional_verification.testcase_selection.excluded[{index}].name "
                    f"must be a string, got {ex_name!r}",
                )
            else:
                excluded[ex_name] = entry
        if sorted(excluded) != sorted(WHITEBOX_TESTS):
            findings.add(tag, f"{name}: the excluded tests {sorted(excluded)} are not the driver's declared white-box set {sorted(WHITEBOX_TESTS)}")
        for ex_name, entry in excluded.items():
            test = full_tests.get(ex_name) or {}
            reads = entry.get("reads") or []
            message = str(test.get("error_message") or "")
            if (
                test.get("status") == "passed"
                or test.get("error_type") != "AttributeError"
                or not any(f"child object named {net}" in message for net in reads)
            ):
                findings.add(
                    tag,
                    f"{name}: excluded test {ex_name} did not fail on the full-suite run with "
                    f"AttributeError on one of {reads} (status {test.get('status')!r}, "
                    f"{test.get('error_type')!r}) -- only a measured white-box name failure "
                    "may leave the cited suite",
                )
        stray = sorted(n for n, t in full_tests.items() if n not in excluded and t.get("status") != "passed")
        if stray:
            findings.add(tag, f"{name}: test(s) {stray} failed on the full-suite run but are not excluded -- the cited suite would fail")
        if cited_names != sorted(n for n in full_tests if n not in excluded):
            findings.add(tag, f"{name}: the cited run's tests are not exactly the full suite minus the excluded tests")
        if (selection.get("selected_count")) != len(cited_names):
            findings.add(tag, f"{name}: testcase_selection.selected_count is {selection.get('selected_count')!r}, the cited run has {len(cited_names)}")
        passed = cited.get("status") == "pass" and (cited.get("sdf") or {}).get("annotated") is True
        if (meta.get("claims") or {}).get("post_layout_functional") is not passed:
            findings.add(tag, f"{name}: claims.post_layout_functional must be true exactly when the cited run passed with SDF annotated")

    coverage = cited.get("clock_domain_coverage") or {}
    domains = coverage.get("clock_domains") or {}
    for port, counts in domains.items():
        if counts.get("registers") != counts.get("annotated_registers"):
            findings.add(tag, f"{name}: SDF annotation covers {counts.get('annotated_registers')} of {counts.get('registers')} register(s) of {port}")
    if set(domains) != set(PHYSICAL_CLOCK_DOMAINS):
        findings.add(tag, f"{name}: clock_domain_coverage must cover both {PHYSICAL_CLOCK_DOMAINS}")
    netlist_rel = PHYSICAL_LAYOUT_COPIES[2]
    netlist_path = REPO_ROOT / netlist_rel
    sdf_path = REPO_ROOT / sdf_rel
    # Only an input the coverage still has to read is looked for on disk --
    # always a superseded record's netlist, whose pinned read is its own
    # (issue #716); one whose bytes a hash check retained is not (issue #813).
    from_disk = [
        path
        for rel, path in ((netlist_rel, netlist_path), (sdf_rel, sdf_path))
        if rel not in kept or (is_superseded and rel == netlist_rel)
    ]
    if not all(path.is_file() for path in from_disk):
        findings.add(tag, f"{name}: cannot re-derive clock_domain_coverage -- {netlist_rel} or {sdf_rel} is missing")
    elif sdf_rel not in replaced and (
        not is_superseded
        or retain_pinned_bytes(netlist_rel, netlist_path, hashed.get(netlist_rel), kept)
    ):
        # Re-derive coverage only from the bytes this run actually used.
        try:
            derived = clock_domain_coverage(
                retained_text(netlist_rel, netlist_path, kept),
                retained_text(sdf_rel, sdf_path, kept),
            )
        except Exception as exc:  # the driver's StageError: an unattributable clock net
            derived = None
            findings.add(tag, f"{name}: clock_domain_coverage could not be re-derived from the committed netlist and SDF: {exc}")
        if derived is not None:
            if domains != derived["clock_domains"]:
                findings.add(tag, f"{name}: clock_domain_coverage.clock_domains is {domains} but the committed netlist and SDF give {derived['clock_domains']}")
            if (coverage.get("annotated_instances"), coverage.get("instances")) != (derived["annotated_instances"], derived["instances"]):
                findings.add(tag, f"{name}: clock_domain_coverage instance counts are {coverage.get('annotated_instances')}/{coverage.get('instances')} but the committed files give {derived['annotated_instances']}/{derived['instances']}")
    if not str(cited.get("cdc_disclosure") or "").strip():
        findings.add(tag, f"{name}: stages.functional_verification.cdc_disclosure is empty -- what the SDF run cannot exercise must be stated")


def check_supersession_kinds(
    parsed: list[tuple[Path, dict]], by_id: dict[str, dict], findings: Findings
) -> None:
    """`supersedes` stays within one record kind.

    `utmi-top` holds synthesis-only and physical records side by side. A
    physical record that named a synthesis-only one in `supersedes` would
    exempt that standing synthesis record from freshness and read as its
    replacement; the reverse would say a physical run was re-synthesized.
    A target absent from this experiment is not this rule's finding.
    """
    for path, meta in parsed:
        prior = meta.get("supersedes")
        if not (isinstance(prior, str) and prior.strip()):
            continue
        target = by_id.get(prior.strip())
        if target is None:
            continue
        if target.get("record_kind") != meta.get("record_kind"):
            kind = meta.get("record_kind") or "full-flow"
            other = target.get("record_kind") or "full-flow"
            findings.add(
                "physical" if kind == RECORD_KIND_PHYSICAL else "required-field",
                f"{path.name}: a {kind} record supersedes {prior.strip()}, a {other} record -- "
                "supersession stays within one record kind",
            )


def check_physical_synthesis_tie(
    parsed: list[tuple[Path, dict]], by_id: dict[str, dict], findings: Findings
) -> None:
    """A physical record's netlist is the one its standing synthesis record pinned."""
    for path, meta in parsed:
        if meta.get("record_kind") != RECORD_KIND_PHYSICAL:
            continue
        netlist = (meta.get("design") or {}).get("netlist") or {}
        cited = netlist.get("synthesis_record")
        if not (isinstance(cited, str) and cited.strip()):
            findings.add("physical", f"{path.name}: design.netlist.synthesis_record names no record")
            continue
        target = by_id.get(cited.strip())
        if target is None:
            findings.add("physical", f"{path.name}: design.netlist.synthesis_record {cited!r} is not in this experiment")
            continue
        if target.get("record_kind") != RECORD_KIND_SYNTH_ONLY:
            findings.add("physical", f"{path.name}: design.netlist.synthesis_record {cited!r} is not a synthesis-only record")
            continue
        pinned = (((target.get("stages") or {}).get("synthesize") or {}).get("netlist") or {}).get("sha256")
        # The synthesis record writes a bare hex digest; the physical record
        # the `sha256:`-prefixed form `sha256_file` returns.
        bare = lambda v: str(v or "").removeprefix("sha256:")  # noqa: E731
        if bare(pinned) != bare(netlist.get("sha256")):
            findings.add(
                "physical",
                f"{path.name}: design.netlist.sha256 {netlist.get('sha256')!r} is not the netlist "
                f"{cited!r} pinned ({pinned!r}) -- the physical evidence must describe the "
                "synthesized netlist on record",
            )


def check_physical_item5(parsed: list[tuple[Path, dict]], committed: list[str], findings: Findings) -> None:
    """`item_5_eligible` is a property of the whole run, never of one corner.

    The one owner of that claim; `check_physical` audits each corner's own
    eligibility and nothing more. Records of one run share their id's
    `<stamp>-<sha>` prefix. A record that claims eligibility while the run
    does not cover the committed matrix -- in the members it has or in the
    matrix it declares -- or while a sibling of the same run is not
    corner-eligible, overstates the run. A record whose id is not a string
    cannot be grouped with a run, so its claim is refused outright rather
    than left unchecked.
    """
    committed_matrix = sorted(committed)
    runs: dict[str, list[tuple[Path, dict]]] = {}
    for path, meta in parsed:
        if meta.get("record_kind") != RECORD_KIND_PHYSICAL:
            continue
        if not isinstance(meta.get("record_id"), str):
            cov = (meta.get("timing") or {}).get("coverage") or {}
            if cov.get("item_5_eligible") is True:
                findings.add(
                    "physical",
                    f"{path.name}: item_5_eligible is true but record_id {meta.get('record_id')!r} is "
                    "not a string -- the record cannot be grouped with its run to prove the claim",
                )
            continue
        runs.setdefault(meta["record_id"].rsplit("-", 1)[0], []).append((path, meta))
    for members in runs.values():
        for path, meta in members:
            cov = (meta.get("timing") or {}).get("coverage") or {}
            if cov.get("item_5_eligible") is not True:
                continue
            if len(members) != len(committed):
                findings.add(
                    "physical",
                    f"{path.name}: item_5_eligible is true but the run has {len(members)} record(s) "
                    f"for {len(committed)} committed corner(s) -- item 5 needs six-corner coverage",
                )
            matrix = meta.get("corner_matrix")
            run = matrix.get("run") if isinstance(matrix, dict) else None
            if not isinstance(run, list) or not all(isinstance(corner, str) for corner in run):
                findings.add(
                    "physical",
                    f"{path.name}: item_5_eligible is true but corner_matrix.run must be "
                    f"a list of strings, got {run!r}",
                )
            elif sorted(run) != committed_matrix:
                findings.add(
                    "physical",
                    f"{path.name}: item_5_eligible is true but corner_matrix.run declares {sorted(run)}, "
                    f"not the committed matrix {committed_matrix}",
                )
            for _, other in members:
                ocov = (other.get("timing") or {}).get("coverage") or {}
                if ocov.get("corner_eligible") is not True:
                    findings.add(
                        "physical",
                        f"{path.name}: item_5_eligible is true but {other.get('record_id')} of the "
                        "same run is not corner-eligible",
                    )


# --------------------------------------------------------------------------
# Rule 6 -- DRC deck pinning and gap enumeration
# --------------------------------------------------------------------------
def check_drc_deck(meta: dict, path: Path, coverage: dict, findings: Findings) -> None:
    try:
        deck = dotted_get(meta, "stages.drc.deck")
    except KeyError:
        return
    if not isinstance(deck, dict):
        return

    pinned = coverage.get("content_hash")
    if deck.get("content_hash") != pinned:
        findings.add(
            "drc-deck",
            f"{path.name}: DRC deck content_hash {deck.get('content_hash')!r} does not match "
            f"flow/drc-deck-coverage.json's pinned {pinned!r} -- the committed gap "
            "enumeration describes a different deck revision than this record used",
        )

    gaps = deck.get("known_coverage_gaps")
    if not isinstance(gaps, list) or not gaps:
        findings.add(
            "drc-deck",
            f"{path.name}: stages.drc.deck.known_coverage_gaps is empty -- a clean DRC "
            "verdict from a deck with undisclosed gaps is a false claim",
        )
        return

    expected_ids = {g["id"] for g in coverage.get("known_gaps", []) if isinstance(g, dict)}
    recorded_ids = set()
    for index, gap in enumerate(gaps):
        if not isinstance(gap, dict):
            continue
        gap_id = gap.get("id")
        if not isinstance(gap_id, str):
            findings.add(
                "drc-deck",
                f"{path.name}: stages.drc.deck.known_coverage_gaps[{index}].id must be a string, "
                f"got {gap_id!r}",
            )
            continue
        recorded_ids.add(gap_id)
    missing = sorted(expected_ids - recorded_ids)
    if missing:
        findings.add(
            "drc-deck",
            f"{path.name}: known_coverage_gaps omits gap(s) the pinned deck coverage "
            f"declares: {missing}",
        )

    status = meta.get("stages", {}).get("drc", {}).get("status")
    count = meta.get("stages", {}).get("drc", {}).get("violation_count")
    if status == "clean" and isinstance(count, int) and count != 0:
        findings.add(
            "drc-deck",
            f"{path.name}: DRC status is 'clean' but violation_count is {count}",
        )


# --------------------------------------------------------------------------
# Rule 7 -- committed request documents
# --------------------------------------------------------------------------
def required_requests(experiments: list[str] | None = None) -> dict[str, tuple[str, ...]]:
    """The request-to-required-fields table the selected experiments activate.

    The base table plus every selected experiment's own entries; `None`
    selects every experiment.
    """
    requirements = dict(REQUEST_REQUIREMENTS)
    for exp, extra in EXPERIMENT_REQUEST_REQUIREMENTS.items():
        if experiments is None or exp in experiments:
            requirements.update(extra)
    return requirements


@dataclass(frozen=True)
class RequestDocument:
    """One committed request as a single lint invocation read it.

    `doc` is the parsed JSON value -- any JSON type, since the shape is the
    checker's question, not the loader's -- or `error` says why there is none.
    `target` is the resolved path opened for `path`. `digest` is of the bytes
    read from that target: the ones decoded into `doc` or rejected with
    `error`. Both are `None` when the file could not be read.
    """

    path: Path
    target: Path | None = None
    doc: object = None
    error: Exception | None = None
    digest: str | None = None


class RequestSnapshot:
    """Index the request digests for one lint invocation by load path and target.

    `targets_by_path` and `digests_by_target` are what rule 4 looks a
    citation up in, the same two maps a `FlowDocument` keeps.
    """

    def __init__(self, documents: Mapping[str, RequestDocument]) -> None:
        self.targets_by_path: dict[Path, Path] = {}
        self.digests_by_target: dict[Path, str] = {}
        for document in documents.values():
            if document.target is not None and document.digest is not None:
                self.targets_by_path[document.path] = document.target
                self.digests_by_target[document.target] = document.digest


def load_requests(flow_dir: Path, names: Iterable[str]) -> dict[str, RequestDocument]:
    """Open and decode each resolved request template once.

    `main` hands the one mapping to the schema pass, the corner pass and, as
    a `RequestSnapshot`, rule 4, so a request all of them read costs one file
    open and one JSON decode, the corner pass judges the very object the
    schema pass judged, and a record citing the request is judged fresh or
    stale by the very bytes they judged (issue #781). Multiple templates
    resolving to the same target share that observation.
    """
    documents: dict[str, RequestDocument] = {}
    by_target: dict[Path, RequestDocument] = {}
    for name in sorted(names):
        path = flow_dir / name
        try:
            # Let the OS check the original spelling: resolve() can simplify
            # an invalid symlink target such as "sta.json/" to a regular file.
            path.stat()
            target = path.resolve(strict=True)
            if target in by_target:
                documents[name] = replace(by_target[target], path=path)
                continue
            data = target.read_bytes()
        except OSError as exc:
            documents[name] = RequestDocument(path=path, error=exc)
            continue
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        try:
            document = RequestDocument(
                path=path, target=target, doc=load_json_bytes(data), digest=digest
            )
        except json.JSONDecodeError as exc:
            document = RequestDocument(path=path, target=target, error=exc, digest=digest)
        documents[name] = by_target[target] = document
    return documents


def check_request_fields(
    name: str, doc: dict, required: Iterable[str], findings: Findings
) -> None:
    """Each of `required` is present in the request and is not empty."""
    for dotted in required:
        try:
            value = dotted_get(doc, dotted)
        except KeyError:
            findings.add("request", f"{name}: missing required field `{dotted}`")
            continue
        if value is None or (isinstance(value, str) and not value.strip()):
            findings.add("request", f"{name}: field `{dotted}` is empty")


def _declared_fields(doc: dict, fields: Iterable[str]) -> list[str]:
    """The fields of `fields` the request carries a key for, whatever its value."""
    declared = []
    for dotted in fields:
        try:
            dotted_get(doc, dotted)
        except KeyError:
            continue
        declared.append(dotted)
    return declared


def check_request_clock_declaration(
    name: str, doc: dict, documents: Mapping[str, RequestDocument], findings: Findings
) -> None:
    """A `REQUEST_CLOCK_REFERENCES` request declares its clocks once, as a list (issue #863).

    The list form, complete, and never beside a field of the scalar pair:
    `klt place-and-route` refuses a request that carries both, and runs one
    that carries neither unconstrained. The scalar pair alone is refused as
    well (issue #557): it declares one clock, so the other domain gets no
    clock tree. The list form must equal the reference template's, field for
    field; a reference with nothing to compare against is a finding here
    too, since an uncompared list form is not a checked one.
    """
    reference_name = REQUEST_CLOCK_REFERENCES[name]
    scalar = _declared_fields(doc, SCALAR_CLOCK_FIELDS)
    listed = _declared_fields(doc, LIST_CLOCK_FIELDS)

    def quoted(fields: Iterable[str]) -> str:
        return ", ".join(f"`{dotted}`" for dotted in fields)

    if scalar and listed:
        findings.add(
            "request",
            f"{name}: declares its clocks in both forms ({quoted(scalar)} and "
            f"{quoted(listed)}) -- `klt place-and-route` takes the scalar pair or the "
            "list form, never a field of each",
        )
        return
    if not scalar and not listed:
        findings.add(
            "request",
            f"{name}: declares no clock -- it must carry {quoted(LIST_CLOCK_FIELDS)} as "
            f"{reference_name} declares them; without them `klt place-and-route` runs "
            "unconstrained",
        )
        return
    if scalar:
        findings.add(
            "request",
            f"{name}: declares its clock in the scalar form ({quoted(scalar)}), which names "
            "one clock -- a domain place-and-route is not told about gets no clock tree; it "
            f"must carry {quoted(LIST_CLOCK_FIELDS)} as {reference_name} declares them",
        )
        return

    check_request_fields(name, doc, LIST_CLOCK_FIELDS, findings)
    reference = documents.get(reference_name)
    reference_doc = reference.doc if reference is not None and reference.error is None else None
    for dotted in listed:
        value = dotted_get(doc, dotted)
        if value is None:
            continue  # already reported as empty, just above
        try:
            expected = dotted_get(reference_doc, dotted)
        except KeyError:
            findings.add(
                "request",
                f"{name}: `{dotted}` cannot be checked -- {reference_name} declares none "
                "to compare it with",
            )
            continue
        if value != expected:
            findings.add(
                "request",
                f"{name}: `{dotted}` is {value!r} but {reference_name} declares "
                f"{expected!r} -- place-and-route and the gating STA session must declare "
                "the same clock domains",
            )


def check_requests(
    flow_dir: Path,
    documents: dict[str, RequestDocument],
    requirements: dict[str, tuple[str, ...]],
    findings: Findings,
) -> int:
    """Every active request is present, decodes, and carries its stage's fields.

    `requirements` is `required_requests(experiments)`, so only the selected
    experiments' requests are required and counted. Returns how many decoded.
    """
    checked = 0
    known = set(REQUEST_REQUIREMENTS).union(*EXPERIMENT_REQUEST_REQUIREMENTS.values())
    for name, required in sorted(requirements.items()):
        document = documents[name]
        if isinstance(document.error, FileNotFoundError):
            findings.add("request", f"{name} is missing -- every stage must be committed data")
            continue
        if isinstance(document.error, OSError):
            findings.add("request", f"{name}: cannot read request: {document.error}")
            continue
        if isinstance(document.error, json.JSONDecodeError):
            findings.add("request", f"{name}: not valid JSON: {document.error}")
            continue
        checked += 1
        doc = document.doc
        if not isinstance(doc, dict):
            findings.add("request", f"{name}: top level must be a JSON object")
            continue
        check_request_fields(name, doc, required, findings)
        if name in REQUEST_CLOCK_REFERENCES:
            check_request_clock_declaration(name, doc, documents, findings)

    # Stray request files that nothing knows how to validate are a trap: they
    # look authoritative and are not checked by anything.
    for path in sorted(flow_dir.glob("request-*.json")):
        if path.name not in known:
            findings.add(
                "request",
                f"{path.name} is not in check_records.py's REQUEST_REQUIREMENTS table -- "
                "add it there (with the fields its stage needs) or remove the file",
            )
    return checked


def corner_request_names() -> list[str]:
    """Request filenames whose schema requires `pdk.corner`, in table order.

    Derived from the base and every experiment schema table so a new request
    is covered by the corner/cell-library check without a second registration.
    Independent of which experiments are in scope.
    """
    tables = [REQUEST_REQUIREMENTS, *EXPERIMENT_REQUEST_REQUIREMENTS.values()]
    return [name for table in tables for name, fields in table.items() if "pdk.corner" in fields]


def check_corner_requests_agree(
    documents: dict[str, RequestDocument], corners: dict, findings: Findings
) -> None:
    """Every present request's `pdk.corner` must name a corner in the committed matrix.

    Reads the documents `load_requests` already decoded, for every schema's
    templates whether or not their experiment is in scope. A request that did
    not decode, or whose root or `pdk` block is not an object, has nothing to
    compare: an active one already carries the schema pass's finding, and the
    rest are for their own experiment's run to report.
    """
    committed = set(corners.get("committed", []))
    for name in corner_request_names():
        document = documents[name]
        if document.error is not None or not isinstance(document.doc, dict):
            continue
        pdk = document.doc.get("pdk")
        if not isinstance(pdk, dict):
            continue
        corner = pdk.get("corner")
        if corner is not None and not (isinstance(corner, str) and corner in committed):
            findings.add(
                "request",
                f"{name}: pdk.corner {corner!r} is not in flow/corners.json's committed "
                "matrix -- the request template's default corner must be one the repo "
                "actually commits to",
            )
        library = pdk.get("cell_library")
        if library is not None and library != corners.get("cell_library"):
            findings.add(
                "request",
                f"{name}: pdk.cell_library {library!r} does not match flow/corners.json's "
                f"{corners.get('cell_library')!r}",
            )


# --------------------------------------------------------------------------
# Optional deeper tier
# --------------------------------------------------------------------------
def run_klt_checks(artifacts_root: Path, findings: Findings) -> str:
    if shutil.which("klt") is None:
        return "skipped (klt is not on PATH)"
    checked = 0
    for report in sorted(artifacts_root.glob("*/drc-report.json")):
        result = subprocess.run(
            ["klt", "drc", "--check", str(report), "--format", "json"],
            capture_output=True,
            text=True,
        )
        checked += 1
        if result.returncode != 0:
            findings.add(
                "klt-check",
                f"klt drc --check {report.relative_to(REPO_ROOT)} exited "
                f"{result.returncode}: {result.stdout.strip() or result.stderr.strip()}",
            )
    for report in sorted(artifacts_root.glob("*/lvs-*report.json")):
        result = subprocess.run(
            ["klt", "lvs", "--check", str(report), "--format", "json"],
            capture_output=True,
            text=True,
        )
        checked += 1
        if result.returncode != 0:
            findings.add(
                "klt-check",
                f"klt lvs --check {report.relative_to(REPO_ROOT)} exited "
                f"{result.returncode}: {result.stdout.strip() or result.stderr.strip()}",
            )
    return f"re-verified {checked} committed klt report(s)"


def lint_experiment(
    flow_dir: Path,
    experiment: str,
    corners: FlowDocument,
    coverage: FlowDocument,
    findings: Findings,
    pins: PdkPinSnapshot | None = None,
    manifest: ManifestSnapshot | None = None,
    rtl_sources: RtlSourceInventory | None = None,
    requests: RequestSnapshot | None = None,
    spef: PostlayoutSpefSnapshot | None = None,
    committed_def: str | None = None,
) -> int | None:
    """Lint one experiment's records; returns how many records it found.

    `None` comes back instead when the experiment has no `records/` directory
    to scan: the finding is recorded, and the caller stops on that result
    rather than look at the filesystem again (issue #812). An existing, empty
    directory is scanned and counted as 0.

    `corners` and `coverage` are the invocation's reads of `flow/corners.json`
    and `flow/drc-deck-coverage.json`, shared with every other experiment: the
    corner matrix rule and rule 6 judge their documents, and rule 4 compares
    each record's citation of either against their digests (issue #761).
    `pins` is the invocation's read of the PDK pin file, shared with every
    other experiment; without one this experiment gets its own. `manifest` is
    the invocation's read of this experiment's `MANIFEST.sha256`, shared with
    the base-ref comparison that ran before this (issue #726); without one this
    experiment gets its own. `rtl_sources` is the invocation's view of the
    `rtl/usb_*.v` sources, shared with every other experiment: its listing is
    judged by rule 8d, rule 10a and the post-layout identity check (issue
    #771), and rule 4 compares each record's citation of a source against the
    digest it first read (issue #829); without one this experiment gets its
    own. `requests` is the invocation's load of the request templates, the
    bytes the schema and PDK checks judged; rule 4 compares each record's
    citation of one against its digest (issue #781), and without it each
    citation is hashed live. `spef` is the invocation's read of the committed
    SPEF the post-layout records cite as an artifact (issue #828); without one
    this experiment gets its own.
    """
    records_dir = flow_dir / experiment / "records"
    if not records_dir.is_dir():
        findings.add(
            "records", f"{records_dir} does not exist -- there is no evidence to lint"
        )
        return None
    pins = pins if pins is not None else PdkPinSnapshot()
    rtl_sources = rtl_sources if rtl_sources is not None else RtlSourceInventory()
    spef = spef if spef is not None else PostlayoutSpefSnapshot()
    committed = corners.document.get("committed", [])

    record_paths = sorted(p for p in records_dir.glob("*.md"))
    if not record_paths:
        findings.add("records", f"{records_dir} contains no records")

    texts: dict[str, str] = {}
    digests: dict[str, str] = {}
    for path in record_paths:
        texts[path.name], digests[path.name] = read_record(path)

    check_append_only_manifest(records_dir, digests, findings, manifest=manifest)
    print(f"  append-only  : {experiment}: {len(record_paths)} record(s) checked against MANIFEST.sha256")

    parsed: list[tuple[Path, dict]] = []
    for path in record_paths:
        meta = extract_record_meta(texts[path.name], path, findings)
        if meta is None:
            continue
        check_meta_shapes(meta, path, findings)
        parsed.append((path, meta))

    superseded = superseded_record_ids([meta for _, meta in parsed])
    by_id = record_metadata_by_id(parsed)
    by_filename = {cited.name: cited_meta for cited, cited_meta in parsed}
    check_netlist_delta_disclosure(parsed, by_id, findings)
    check_supersession_kinds(parsed, by_id, findings)
    check_physical_synthesis_tie(parsed, by_id, findings)
    check_physical_item5(parsed, committed, findings)
    for message in find_chain_anomalies(parsed, superseded):
        findings.warn("chain", message)

    for path, meta in parsed:
        if meta.get("experiment") != experiment:
            findings.add(
                "required-field",
                f"{path.name}: experiment is {meta.get('experiment')!r} but the record "
                f"lives under flow/{experiment}/",
            )
        check_required_fields(meta, path, findings)
        check_provenance_paths(meta, path, findings)
        check_corner_matrix(meta, path, committed, findings)
        retained: dict[str, bytes] = {}
        check_freshness(
            meta,
            path,
            findings,
            superseded,
            keep=(PHYSICAL_LAYOUT_COPIES[2],),
            kept=retained,
            pins=pins,
            documents=(corners, coverage),
            requests=requests,
            rtl_sources=rtl_sources,
        )
        check_timing_gate(meta, path, findings)
        check_power_connectivity(meta, path, findings, superseded)
        check_drc_deck(meta, path, coverage.document, findings)
        check_synthesis_only(meta, path, findings, superseded, rtl_sources=rtl_sources)
        check_analog_layout(meta, path, findings, pins=pins)
        is_superseded = record_is_superseded(meta, superseded)
        check_physical(
            meta,
            path,
            findings,
            is_superseded=is_superseded,
            rtl_sources=rtl_sources,
            committed_def=committed_def,
        )
        check_postlayout(
            meta,
            path,
            findings,
            by_filename=by_filename,
            is_superseded=is_superseded,
            retained=retained,
            rtl_sources=rtl_sources,
            spef=spef,
        )
    return len(record_paths)


# --------------------------------------------------------------------------
def main(argv: list[str] | None = None, findings: Findings | None = None) -> int:
    """Run the lint. `findings` lets a caller (the test suite) inspect results."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--flow-dir",
        type=Path,
        default=FLOW_DIR,
        help="the flow/ directory to lint (default: this repo's)",
    )
    parser.add_argument(
        "--experiment",
        action="append",
        default=None,
        help="experiment directory under flow/ holding records/ and artifacts/ "
        "(repeatable; default: every experiment directory that has a records/ dir)",
    )
    parser.add_argument(
        "--base-ref",
        default="origin/main",
        help="git ref to enforce the append-only rule against, via "
        "merge-base(<ref>, HEAD) (default: origin/main). An unresolvable ref "
        "fails -- the check is never silently skipped",
    )
    parser.add_argument(
        "--no-git",
        action="store_true",
        help="deliberately skip the base-ref append-only comparison, layer 2 "
        "(layer 1, the MANIFEST.sha256 check, still runs)",
    )
    parser.add_argument(
        "--klt-check",
        action="store_true",
        help="additionally re-verify committed klt reports via `klt drc/lvs --check`",
    )
    args = parser.parse_args(argv)

    flow_dir: Path = args.flow_dir.resolve()
    if findings is None:
        findings = Findings()

    corners_path = flow_dir / "corners.json"
    coverage_path = flow_dir / "drc-deck-coverage.json"
    for path in (corners_path, coverage_path):
        if not path.exists():
            print(f"check_records: missing {path}", file=sys.stderr)
            return 2
    corners = FlowDocument(corners_path)
    coverage = FlowDocument(coverage_path)
    committed = corners.document.get("committed", [])

    print("flow/check_records.py")
    print(f"  flow dir     : {flow_dir.relative_to(REPO_ROOT) if flow_dir.is_relative_to(REPO_ROOT) else flow_dir}")
    print(f"  corners      : {len(committed)} committed ({', '.join(committed)})")

    if args.experiment:
        experiments = list(args.experiment)
    else:
        experiments = sorted(
            p.name for p in flow_dir.iterdir() if p.is_dir() and (p / "records").is_dir()
        ) or ["smoke-utmi_stub"]
    print(f"  experiment   : {', '.join(experiments)}")

    # One read of each live manifest serves both layers of the append-only
    # rule (issue #726): layer 2 below, then layer 1 in `lint_experiment`.
    manifests = {
        experiment: ManifestSnapshot(flow_dir / experiment / "records" / "MANIFEST.sha256")
        for experiment in experiments
    }
    if args.no_git:
        base_ref_status = "skipped (--no-git); layer 1 (MANIFEST.sha256) still runs"
    else:
        base_ref_status = check_append_only_base_ref(
            flow_dir, experiments, args.base_ref, findings, manifests=manifests
        )
    print(f"  base ref     : {base_ref_status}")

    requirements = required_requests(experiments)
    documents = load_requests(flow_dir, requirements.keys() | set(corner_request_names()))
    n_requests = check_requests(flow_dir, documents, requirements, findings)
    check_corner_requests_agree(documents, corners.document, findings)
    print(f"  requests     : {n_requests} committed request document(s) validated")
    # The one load serves rule 4 as well: a record citing a template is
    # judged by the bytes the schema and PDK checks just judged (issue #781).
    requests = RequestSnapshot(documents)

    pins = PdkPinSnapshot()
    rtl_sources = RtlSourceInventory()
    spef = PostlayoutSpefSnapshot()
    committed_def = (
        sha256_file(REPO_ROOT / PHYSICAL_DEF) if (REPO_ROOT / PHYSICAL_DEF).is_file() else None
    )
    total_records = 0
    for experiment in experiments:
        scanned = lint_experiment(
            flow_dir,
            experiment,
            corners,
            coverage,
            findings,
            pins=pins,
            manifest=manifests[experiment],
            rtl_sources=rtl_sources,
            requests=requests,
            spef=spef,
            committed_def=committed_def,
        )
        if scanned is None:
            print()
            print("FAIL")
            findings.report()
            return 1
        total_records += scanned

    if args.klt_check:
        for experiment in experiments:
            klt_status = run_klt_checks(flow_dir / experiment / "artifacts", findings)
            print(f"  klt --check  : {experiment}: {klt_status}")

    print()
    if findings.warnings:
        print(f"WARN -- {len(findings.warnings)} warning(s) (advisory, not failures):")
        findings.report_warnings()
        print()
    if findings:
        print(f"FAIL -- {len(findings.items)} finding(s):")
        findings.report()
        return 1
    print(f"OK -- {total_records} record(s) clean across {len(experiments)} experiment(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
