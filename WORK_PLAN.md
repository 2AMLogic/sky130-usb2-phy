# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2027-01-01T01:35:00Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(held)*

## Important

`loom:important`; taken before unlabelled work.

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

- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken
- **#1197**: Remove six unused imports from the differential_driver layout generator
- **#1877**: Fold the post-route fv_run wrapper into run_stages
- **#1878**: Share leading DUT include validation across the driver and pull-up PEX generators

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1879**: refactor: fold the post-route fv_run wrapper into run_stages

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)* *(held)*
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
- **#1736**: Use the NRZI idle default for packet SYNC in the USB FS model *(hermit)* *(held)*
- **#1747**: Remove the PEX corner-ID wrapper from mock responses *(hermit)* *(held)*
- **#1752**: Drop the test-only path return from the simulation snapshot writer *(hermit)* *(held)*
- **#1758**: Require the shared reader when checking analog evidence citations *(hermit)* *(held)*
- **#1760**: Share the clean-packet scenario registry across RX and UTMI replays *(hermit)* *(held)*
- **#1772**: Derive the analog Supersedes lookup from the record path *(hermit)* *(held)*
- **#1773**: Derive the D+ pull-up spine width from the resistor ladder *(hermit)* *(held)*
- **#1794**: Remove the UTMI verifier’s empty StageError subclass *(hermit)* *(held)*
- **#1801**: Verify the full DUT include in differential receiver snapshots *(hermit)* *(held)*
- **#1804**: Report missing PDK roots through the shared StageError path *(hermit)* *(held)*
- **#1821**: Read the grader pin once for read-only signoff checks *(hermit)* *(held)*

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
- **#1736**: Use the NRZI idle default for packet SYNC in the USB FS model *(hermit)* *(held)*
- **#1747**: Remove the PEX corner-ID wrapper from mock responses *(hermit)* *(held)*
- **#1752**: Drop the test-only path return from the simulation snapshot writer *(hermit)* *(held)*
- **#1758**: Require the shared reader when checking analog evidence citations *(hermit)* *(held)*
- **#1760**: Share the clean-packet scenario registry across RX and UTMI replays *(hermit)* *(held)*
- **#1772**: Derive the analog Supersedes lookup from the record path *(hermit)* *(held)*
- **#1773**: Derive the D+ pull-up spine width from the resistor ladder *(hermit)* *(held)*
- **#1794**: Remove the UTMI verifier’s empty StageError subclass *(hermit)* *(held)*
- **#1801**: Verify the full DUT include in differential receiver snapshots *(hermit)* *(held)*
- **#1804**: Report missing PDK roots through the shared StageError path *(hermit)* *(held)*
- **#1821**: Read the grader pin once for read-only signoff checks *(hermit)* *(held)*
- **#1856**: Retire run_flow.parse_record_meta after switching the gate-level cell-model assertion to read_record_meta *(hermit)* *(held)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held pending #404)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 5 |
| Held, no other bucket | 4 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 0 |
| Curated | 5 |
| Architect / Hermit proposals | 37 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
