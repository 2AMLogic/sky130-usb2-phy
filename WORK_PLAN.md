# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T00:56:32Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#1164**: sim(pex): full-corner post-layout records for the three receiver cells *(held: champion merge-risk hold)*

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
- **#1645**: Share request-backed KLT commands between the UTMI preview and runner
- **#1646**: Normalize supersession links consistently across lineage checks
- **#1649**: Reuse the harness prefixed SHA-256 helper in flow record tests
- **#1650**: Define the shared required-field runs once in the flow record lint
- **#1653**: Share the USB token length and CRC5 checks across SOF and address tokens
- **#1654**: Define the UTMI gate-level Verilog model paths once
- **#1655**: Import shared helpers directly in the UTMI record writers
- **#1658**: Run the synthesis-netlist stale-pin negative control once
- **#1659**: Generate the FS driver transient circuit once
- **#1660**: Use the same nominal corner for SDF generation and evidence lookup
- **#1661**: Share the ordered PEX request traversal between schematic equivalence and extracted grading
- **#1662**: Refresh the UTMI physical record manifest once per sweep
- **#1663**: Share the projection for unconstrained endpoints and unclocked registers
- **#1664**: Share the SDF annotation verdict across UTMI evidence checks
- **#1665**: Drop the removed full-suite and white-box exclusion description from the characterization report's section 4
- **#1666**: Reuse clock-domain counts across SDF evidence records

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1674**: Define the shared required-field runs once in the flow record lint
- **#1675**: Generate the FS driver transient circuit once
- **#1676**: Refresh the UTMI physical record manifest once per sweep
- **#1677**: refactor: share STA constraint counts across record writers and lint
- **#1678**: flow: define the UTMI gate-level Verilog model paths once
- **#1680**: Derive clock-domain coverage once per flow lint
- **#1681**: Reuse the harness digest helper in flow record tests
- **#1682**: Share the ordered PEX request traversal between gate and grading view
- **#1683**: Correct the UTMI verification disclosure in characterization §4

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1164**: sim(pex): full-corner post-layout records for the three receiver cells — closes #1078 *(held: champion merge-risk hold)*
- **#1669**: Share request-backed KLT commands in the UTMI physical driver — closes #1645
- **#1672**: Normalize supersedes IDs across flow lineage checks — closes #1646
- **#1673**: Share the SDF annotation verdict across UTMI evidence checks — closes #1664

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
- **#1645**: Share request-backed KLT commands between the UTMI preview and runner *(hermit)*
- **#1646**: Normalize supersession links consistently across lineage checks *(hermit)*
- **#1649**: Reuse the harness prefixed SHA-256 helper in flow record tests *(hermit)*
- **#1650**: Define the shared required-field runs once in the flow record lint *(hermit)*
- **#1653**: Share the USB token length and CRC5 checks across SOF and address tokens *(hermit)*
- **#1654**: Define the UTMI gate-level Verilog model paths once *(hermit)*
- **#1655**: Import shared helpers directly in the UTMI record writers *(hermit)*
- **#1656**: Avoid new analog layout records when generator edits reproduce the same GDS *(hermit)* *(held)*
- **#1658**: Run the synthesis-netlist stale-pin negative control once *(hermit)*
- **#1659**: Generate the FS driver transient circuit once *(hermit)*
- **#1660**: Use the same nominal corner for SDF generation and evidence lookup *(hermit)*
- **#1661**: Share the ordered PEX request traversal between schematic equivalence and extracted grading *(hermit)*
- **#1662**: Refresh the UTMI physical record manifest once per sweep *(hermit)*
- **#1663**: Share the projection for unconstrained endpoints and unclocked registers *(hermit)*
- **#1664**: Share the SDF annotation verdict across UTMI evidence checks *(hermit)*
- **#1665**: Drop the removed full-suite and white-box exclusion description from the characterization report's section 4 *(hermit)*
- **#1666**: Reuse clock-domain counts across SDF evidence records *(hermit)*
- **#1670**: Share the RxActive rising-edge count across RX packet checks *(hermit)*
- **#1671**: Read receiver deck headers and DUT includes from the same text *(hermit)*
- **#1679**: Resolve each shared request deck once during PEX shim refresh *(hermit)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 20 |
| Held, no other bucket | 4 |
| PRs awaiting review | 9 |
| Approved PRs awaiting merge | 4 |
| Curated | 6 |
| Architect / Hermit proposals | 41 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
