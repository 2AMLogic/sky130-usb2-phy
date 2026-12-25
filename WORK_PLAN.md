# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-25T15:02:13Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(held)*
- **#436**: diff-driver-pex: drop check_nonzero_envelope on the citable re-run, so exit 0 asserts a clean extraction *(held)*
- **#860**: T1 item 6 (analog): driver matching and crossover miss the yield target; study schematic-level levers and record feasibility in a decision record
- **#945**: Remove the stub's copied results from docs/characterization.md: all six records it calls current were superseded on 2026-10-22, and section 5 says no record measures the real RTL
- **#1004**: Receive path: test the missing-EOP watchdog, which no testbench drives

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#906**: Remove the timing waiver path from flow/: its table has never held an entry, and the real top refuses one
- **#933**: Remove the re-pin history from signoff/toolchain.json's note: four of nine edits changed no pin field, and it still reads item 11 analog as unmet
- **#945**: Remove the stub's copied results from docs/characterization.md: all six records it calls current were superseded on 2026-10-22, and section 5 says no record measures the real RTL
- **#947**: Replace the flow lint's six snapshot classes with one per-run file cache: about 540 fewer lines, and 34 files are still opened more than once per run
- **#948**: Remove the stub's post-layout driver from flow/: the real top has its own, no check reads the stub's result, and its next record would deny the real top's layout exists
- **#965**: Retire the ERC command examples that skip substrate isolation when the five analog leaf records are refreshed
- **#970**: Remove attribution_walk.py from diff-driver-pex: it reproduces a klt resistance figure that klt stopped reporting in November, and nothing runs it
- **#1001**: Remove the DP/DM wire-loopback suite: it compiles no RTL, and the real RTL suites already drive the transceiver model it was built to prove

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#860**: T1 item 6 (analog): driver matching and crossover miss the yield target; study schematic-level levers and record feasibility in a decision record
- **#910**: Remove the flow lint's opt-in --klt-check tier: it fails on all 386 committed reports and nothing runs it
- **#911**: Remove the second copy of the grader pin from signoff/check.py: read signoff/toolchain.json, as the CI job already does
- **#955**: Remove the ungraded baseline LVS run from the analog leaf checks: it has read `mismatch` in all 51 records and is the largest report each one freezes
- **#964**: Stop binding the physical driver's source in the item 2 layout attestation: 11 of 18 re-attestations moved nothing else, and the layout never changed in those
- **#1004**: Receive path: test the missing-EOP watchdog, which no testbench drives

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1006**: test: drive the receive path's missing-EOP watchdog
- **#1007**: refactor(flow): remove the lint's opt-in --klt-check tier
- **#1012**: refactor(signoff): read the grader pin from signoff/toolchain.json alone
- **#1014**: refactor: stop running the ungraded baseline LVS in analog leaf checks

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#1008**: fix(signoff): stop binding the physical driver's source in the item 2 layout attestation — closes #964

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)* *(held)*
- **#860**: T1 item 6 (analog): driver matching and crossover miss the yield target; study schematic-level levers and record feasibility in a decision record *(curated)*
- **#1004**: Receive path: test the missing-EOP watchdog, which no testbench drives *(curated)*

## Proposed (Architect / Hermit)

- **#954**: Stop committing the passing gates' antenna rows in the real top's ERC report: it is the largest tracked file, and every layout change rewrites it *(hermit)* *(held)*
- **#980**: Move the two register-reading tests out of the UTMI top suite: at least one fails in all 32 netlist reports, and each post-layout run simulates the suite twice to excuse them *(hermit)* *(held)*
- **#1010**: Remove the retired strobe-qualified EOP detector from the receive RTL: only its own negative control builds it *(hermit)* *(held)*
- **#1011**: Remove the suspend detector and the unconnected BusReset/Suspend outputs: 25 of the UTMI top's 259 flip-flops drive no port *(hermit)* *(held)*
- **#1013**: Retire the stub's record-minting path from flow/run_flow.py: 853 of its 1463 lines only produce utmi_stub smoke records, which anchor no design claim *(hermit)* *(held)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 5 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 8 |
| In Progress (`loom:building`) | 6 |
| Held, no other bucket | 2 |
| PRs awaiting review | 4 |
| Approved PRs awaiting merge | 1 |
| Curated | 4 |
| Architect / Hermit proposals | 5 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
