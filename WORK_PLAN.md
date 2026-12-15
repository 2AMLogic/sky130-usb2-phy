# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-15T09:15:03Z (snapshot; compare against live labels)_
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

- **#679**: Share the digital Monte Carlo statement between freshness and row checks
- **#684**: Parse each physical-flow request once during lint
- **#686**: Compare UTMI post-layout verdicts using the hashed envelopes
- **#689**: Share the flow record manifest parser between both lint checks

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#687**: fix: share one item-6 statement parse across scan and row checks
- **#688**: fix: decode flow request templates once and report malformed shapes

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#598**: chore(loom): resync installed Loom to v0.20.136 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)* *(held)*
- **#557**: Real UTMI top: close the ss_n40C_1v60 hold violation (and give clk_utmi a P&R clock tree) *(curated)* *(held)*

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
| In Progress (`loom:building`) | 4 |
| Held, no other bucket | 2 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 1 |
| Curated | 3 |
| Architect / Hermit proposals | 2 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
