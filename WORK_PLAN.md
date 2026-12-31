# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T05:59:08Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#1078**: Re-run post-layout reports for the three receiver cells on the current layouts

## Important

`loom:important`; taken before unlabelled work.

- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(held)*
- **#436**: diff-driver-pex: drop check_nonzero_envelope on the citable re-run, so exit 0 asserts a clean extraction *(held)*
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1078**: Re-run post-layout reports for the three receiver cells on the current layouts
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken
- **#1197**: Remove six unused imports from the differential_driver layout generator
- **#1720**: Share seeded payload generation in USB full-speed scenarios
- **#1724**: Derive differential receiver PEX pin order from the schematic export

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1737**: Derive differential receiver PEX pin order from the schematic export
- **#1741**: refactor: share seeded payload generation between USB scenarios

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1164**: sim(pex): full-corner post-layout records for the three receiver cells — closes #1078

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)* *(held)*
- **#1078**: Re-run post-layout reports for the three receiver cells on the current layouts *(curated)*
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample *(curated)*
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken *(curated)*
- **#1426**: Use one PEX resistance setting for the driver’s two extraction flags *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#1011**: Remove the suspend detector and the unconnected BusReset/Suspend outputs: 25 of the UTMI top's 259 flip-flops drive no port *(hermit)* *(held)*
- **#1111**: Derive the receiver --full PEX requests from tb.json and delete the three copied tb-full.json files (3,751 lines) *(hermit)* *(held)*
- **#1121**: Bind PVT and Monte Carlo evidence to the revision that named the run *(hermit)* *(held)*
- **#1263**: Return one validated revision from the pinned-PDK helpers *(hermit)* *(held)*
- **#1330**: Stage the UTMI netlist at the checked PAR path and remove the second assignment *(hermit)* *(held)*
- **#1341**: Remove the uncalled drive_reset and drive_suspend methods from IdealTransceiver *(hermit)* *(held)*
- **#1359**: Use one fixed tolerance for PEX schematic equivalence *(hermit)* *(held)*
- **#1360**: Remove the unused PEX grading summary opt-out *(hermit)* *(held)*
- **#1395**: Use the submitted FV requests to name the post-layout library sources *(hermit)* *(held)*
- **#1426**: Use one PEX resistance setting for the driver’s two extraction flags *(hermit)* *(held)*
- **#1447**: Stop requiring Yosys hierarchy statistics to record UTMI synthesis *(hermit)* *(held)*
- **#1457**: Stop selecting unused synthesis records in the signoff scan *(hermit)* *(held)*
- **#1486**: Use one Monte Carlo spec loader for --list, runs and tests *(hermit)* *(held)*
- **#1498**: Reuse drive_and_receive for the UTMI split-receiver test helper *(hermit)* *(held)*
- **#1506**: Use the selected Monte Carlo report bytes throughout recovery *(hermit)* *(held)*
- **#1508**: Remove the per-bit jitter knob from the USB test model: only its own two tests set it *(hermit)* *(held)*
- **#1511**: Remove the check_env projection of the installed model library preflight *(hermit)* *(held)*
- **#1515**: Fold the DRC argv adapter into the physical flow driver *(hermit)* *(held)*
- **#1550**: Use the planned extraction output path for the UTMI physical run *(hermit)* *(held)*
- **#1571**: Import StoreUnavailable directly in run_corners and remove the runner re-export *(hermit)* *(held)*
- **#1581**: Drop the environment fallback from the PVT subprocess launcher *(hermit)* *(held)*
- **#1656**: Avoid new analog layout records when generator edits reproduce the same GDS *(hermit)* *(held)*
- **#1699**: Return the UTMI physical driver to a per-record manifest rebuild and remove record_publisher *(hermit)* *(held)*
- **#1715**: Adopt Repo Skills release with unused CI audit declarations removed *(hermit)* *(held)*
- **#1718**: Remove the run_flow.RECORD_SCHEMA re-export after migrating both UTMI drivers *(hermit)* *(held)*
- **#1736**: Use the NRZI idle default for packet SYNC in the USB FS model *(hermit)*
- **#1746**: Use run_flow.log for synthesis progress and remove the duplicate say wrapper *(hermit)*
- **#1747**: Remove the PEX corner-ID wrapper from mock responses *(hermit)*
- **#1748**: Remove the duplicate synthesis stale-input negative control *(hermit)*
- **#1751**: Parameterize the repeated spec-limit mapping tests by bench *(hermit)*
- **#1752**: Drop the test-only path return from the simulation snapshot writer *(hermit)*
- **#1753**: Remove the never-passed path parameter from matrix.pin_reader *(hermit)*
- **#1754**: Drop two unread parameters from test helpers run_script and _leaf_gds *(hermit)*
- **#1755**: Parameterize the alternate-directory citation regression across flow documents *(hermit)*
- **#1756**: Drop the flow manifest check’s duplicate record digest map *(hermit)*
- **#1757**: Drop per-caller path maps from simulation artifact uploads *(hermit)*
- **#1758**: Require the shared reader when checking analog evidence citations *(hermit)*
- **#1759**: Run analog testbench freshness checks through the shared CLI suite *(hermit)*
- **#1760**: Share the clean-packet scenario registry across RX and UTMI replays *(hermit)*
- **#1761**: Reuse catalog matrix ID validation in analog evidence lint *(hermit)*
- **#1762**: Share the byte-for-byte repair checks in receiver PEX drift tests *(hermit)*
- **#1763**: Use one stage key for analog working and frozen reports *(hermit)*
- **#1764**: Use the shared clock field tuples in flow request schemas *(hermit)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 6 |
| Held, no other bucket | 4 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 1 |
| Curated | 6 |
| Architect / Hermit proposals | 43 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
