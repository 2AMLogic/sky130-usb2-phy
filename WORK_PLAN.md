# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-21T17:18:20Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#557**: Real UTMI top: close the ss_n40C_1v60 hold violation (and give clk_utmi a P&R clock tree) *(held)*
- **#863**: Flow lint: accept a two-clock P&R request for usb_utmi_top, the repo-side decision #557 is waiting on

## Important

`loom:important`; taken before unlabelled work.

- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(held)*
- **#436**: diff-driver-pex: drop check_nonzero_envelope on the citable re-run, so exit 0 asserts a clean extraction *(held)*
- **#859**: UTMI top: drive the D+ pull-up enable (PU_EN) from usb_utmi_top; a signoff statement claims it is already checked
- **#860**: T1 item 6 (analog): driver matching and crossover miss the yield target; study schematic-level levers and record feasibility in a decision record
- **#861**: T1 item 5 (digital): propose the UTMI top's I/O timing budget as a decision record

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#858**: Remove the simulation runner's test-only library path parser
- **#859**: UTMI top: drive the D+ pull-up enable (PU_EN) from usb_utmi_top; a signoff statement claims it is already checked
- **#862**: T1 item 5 (analog), PLL rows 6-01 to 6-03: deliver this block's clock requirement to sky130-pll and re-pin the reference
- **#863**: Flow lint: accept a two-clock P&R request for usb_utmi_top, the repo-side decision #557 is waiting on
- **#864**: T1 item 5 (analog), row 6-16: state the pull-up enable/disable as a bench claim, as row 6-08 is, and cite it
- **#866**: UTMI top: add an input for the differential receiver's RXD and recover data from it; reception would otherwise run through the single-ended receivers

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#861**: T1 item 5 (digital): propose the UTMI top's I/O timing budget as a decision record

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

_None._

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)* *(held)*
- **#557**: Real UTMI top: close the ss_n40C_1v60 hold violation (and give clk_utmi a P&R clock tree) *(curated)* *(held)*
- **#860**: T1 item 6 (analog): driver matching and crossover miss the yield target; study schematic-level levers and record feasibility in a decision record *(curated)*

## Proposed (Architect / Hermit)

- **#860**: T1 item 6 (analog): driver matching and crossover miss the yield target; study schematic-level levers and record feasibility in a decision record *(architect)*
- **#865**: T1 item 5 (analog), rows 6-12, 6-13 and 6-15: rule on DR-0003 Decisions 2 and 3, then apply the record's consequences *(architect)* *(held)*
- **#867**: Remove the post-layout driver's own source from the inputs its records pin *(hermit)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 2 |
| Important | 5 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 6 |
| In Progress (`loom:building`) | 1 |
| Held, no other bucket | 1 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 0 |
| Curated | 4 |
| Architect / Hermit proposals | 3 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
