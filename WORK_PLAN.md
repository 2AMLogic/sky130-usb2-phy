# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T18:57:38Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

- **#1164**: sim(pex): full-corner post-layout records for the three receiver cells *(held: champion merge-risk hold)*
## Very Important

- **#1078**: Re-run post-layout reports for the three receiver cells on the current layouts
## Important

- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(held)*
- **#436**: diff-driver-pex: drop check_nonzero_envelope on the citable re-run, so exit 0 asserts a clean extraction *(held)*
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken
## Ready

- **#1534**: Read the three PEX equivalence test reports from the leaf bench configurations
## Issues with Open PRs (Not Dispatchable)

_None._
## In Progress

- **#980**: Move the two register-reading tests out of the UTMI top suite: at least one fails in all 32 netlist reports, and each post-layout run simulates the suite twice to excuse them
- **#1077**: Remove the unused XcvrSelect input from usb_utmi_top (DR-0014 Decision 4, awaiting ratification)
- **#1078**: Re-run post-layout reports for the three receiver cells on the current layouts
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken
- **#1197**: Remove six unused imports from the differential_driver layout generator
- **#1381**: Derive the USB packet parser’s EOP length from EOP_STATES
- **#1502**: Size the RX framer watchdog counter from its cycle limit
- **#1512**: Define flow record schema and kind names once
- **#1514**: Reuse the signoff grader version across CLI repair hints
- **#1518**: Share UTMI physical report and request filenames between the driver and flow lint
- **#1519**: Scan the flow record fixtures once per multi-input freshness test
- **#1520**: Share the 14 ns RX transition sweep across sampler modes
- **#1521**: Build scratch summary file links from completed envelopes
- **#1522**: Share one signoff test body for malformed physical artifact rows
- **#1526**: Remove duplicate design.sources type checks from flow lint
- **#1528**: Set the UTMI timing DEF once at stage launch
- **#1531**: Share the uncited evidence scan across corner and Monte Carlo lints
- **#1533**: Generate single-ended receiver PEX probes from the schematic bench
- **#1535**: Remove unused descriptions from the routed layout copy table
- **#1538**: Derive recognized templates and PDK coverage from required_requests()
## PRs Awaiting Review

- **#1452**: refactor(verification): derive the USB parser's EOP length from EOP_STATES
- **#1537**: Set the UTMI timing DEF once at stage launch
- **#1546**: Share the uncited evidence scan across corner and Monte Carlo lints
- **#1548**: refactor: derive UTMI summary file links from recorded stages
- **#1549**: refactor: name the layout-of-record outputs once, by role
- **#1551**: refactor(flow): use the request catalog for stray files and PDK checks
- **#1552**: refactor: share UTMI physical report and request filenames between the driver and flow lint
- **#1553**: Scan flow record citations once per freshness test
- **#1554**: Remove duplicate design.sources type checks from flow lint
## Approved (Awaiting Merge)

- **#1164**: sim(pex): full-corner post-layout records for the three receiver cells — closes #1078 *(held: champion merge-risk hold)*
- **#1542**: Share flow record schema and kind identifiers — closes #1512
- **#1545**: refactor: derive receiver PEX probes from the schematic bench — closes #1533
- **#1547**: signoff: reuse one grader version across CLI repair hints — closes #1514
## Proposed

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
- **#1516**: Use one status map for UTMI post-layout stage attempts *(hermit)* *(held)*
- **#1517**: Remove the temporary stage mapping from UTMI post-layout evidence lint *(hermit)* *(held)*
- **#1550**: Use the planned extraction output path for the UTMI physical run *(hermit)*
- **#1555**: Set JSON output once in the analog leaf check runner *(hermit)*
## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*
## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 21 |
| Held, no other bucket | 1 |
| PRs awaiting review | 9 |
| Approved PRs awaiting merge | 4 |
| Curated | 6 |
| Architect / Hermit proposals | 22 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
