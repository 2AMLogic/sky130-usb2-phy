# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-15T14:09:14Z (snapshot; compare against live labels)_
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

- **#693**: Lint crashes on a wrong-shaped nested record-meta block instead of reporting a finding
- **#706**: signoff grader: T1 item-2 analog row grades unmet, failing a klt-gated test that CI always skips
- **#710**: Flow record lint crashes on 15 more wrong-typed scalar leaves (sweep for #701)
- **#714**: Read the PDK pin file once during flow evidence lint
- **#716**: Read the historical netlist once when linting post-layout clock coverage

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#702**: fix: report a wrong-shaped nested record-meta block as a finding
- **#717**: fix: read the PDK pin file once per flow evidence lint
- **#718**: fix: reuse the historical netlist read for post-layout coverage

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#598**: chore(loom): resync installed Loom to v0.20.136 *(held: champion merge-risk hold)*
- **#713**: test: gate signoff grader tests on the pinned klt build identity — closes #706

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)* *(held)*
- **#557**: Real UTMI top: close the ss_n40C_1v60 hold violation (and give clk_utmi a P&R clock tree) *(curated)* *(held)*
- **#693**: Lint crashes on a wrong-shaped nested record-meta block instead of reporting a finding *(curated)*
- **#706**: signoff grader: T1 item-2 analog row grades unmet, failing a klt-gated test that CI always skips *(curated)*
- **#710**: Flow record lint crashes on 15 more wrong-typed scalar leaves (sweep for #701) *(curated)*

## Proposed (Architect / Hermit)

- **#633**: Remove the unused receiver polarity field from the PEX bench config *(hermit)* *(held)*
- **#673**: Use the Links citation once when linting stored corner records *(hermit)* *(held)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 5 |
| Held, no other bucket | 2 |
| PRs awaiting review | 3 |
| Approved PRs awaiting merge | 2 |
| Curated | 6 |
| Architect / Hermit proposals | 2 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
