# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-15T07:08:54Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#598**: chore(loom): resync installed Loom to v0.20.136 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#557**: Real UTMI top: close the ss_n40C_1v60 hold violation (and give clk_utmi a P&R clock tree) *(held)*

## Important

`loom:important`; taken before unlabelled work.

- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(held)*
- **#436**: diff-driver-pex: drop check_nonzero_envelope on the citable re-run, so exit 0 asserts a clean extraction *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#620**: Remove duplicate PEX deck and shim settings from the leaf runner
- **#632**: Validate inventory-backed evidence envelopes from a single read
- **#641**: Read each committed simulation evidence manifest once
- **#642**: Reuse GDS and PDK pin reads when minting analog layout records
- **#644**: Share each analog leaf GDS digest across native signoff reports
- **#647**: Share request filenames and STA order in the real UTMI dry run and runner
- **#648**: Read the shared specification once per signoff gate run
- **#649**: Use one campaign snapshot for paired yield citations
- **#650**: Reuse verified artifact digests when minting UTMI post-layout records
- **#652**: Read physical reports once for flow provenance and verdict lint

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#646**: fix: read each committed simulation evidence manifest once

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#598**: chore(loom): resync installed Loom to v0.20.136 *(held: champion merge-risk hold)*
- **#622**: fix: stage and freeze the PEX inputs named by each request — closes #620
- **#638**: fix: validate signoff evidence envelopes from a single read — closes #632
- **#651**: fix: read GDS and PDK pin file once per analog layout record build — closes #642

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)* *(held)*
- **#557**: Real UTMI top: close the ss_n40C_1v60 hold violation (and give clk_utmi a P&R clock tree) *(curated)* *(held)*
- **#632**: Validate inventory-backed evidence envelopes from a single read *(curated)*

## Proposed (Architect / Hermit)

- **#633**: Remove the unused receiver polarity field from the PEX bench config *(hermit)* *(held)*
- **#641**: Read each committed simulation evidence manifest once *(hermit)*
- **#652**: Read physical reports once for flow provenance and verdict lint *(hermit)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 10 |
| Held, no other bucket | 2 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 4 |
| Curated | 4 |
| Architect / Hermit proposals | 3 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
