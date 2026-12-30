# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T20:37:05Z (snapshot; compare against live labels)_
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

- **#980**: Move the two register-reading tests out of the UTMI top suite: at least one fails in all 32 netlist reports, and each post-layout run simulates the suite twice to excuse them
- **#1077**: Remove the unused XcvrSelect input from usb_utmi_top (DR-0014 Decision 4, awaiting ratification)
- **#1078**: Re-run post-layout reports for the three receiver cells on the current layouts
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken
- **#1197**: Remove six unused imports from the differential_driver layout generator
- **#1555**: Set JSON output once in the analog leaf check runner
- **#1558**: Move shared timing predicates out of the flow record linter
- **#1562**: Use the shared UTMI physical report names in digital signoff
- **#1563**: Use the declared netlist path for generated receiver testbench decks
- **#1565**: Route PAR, extraction and LVS through write_input
- **#1569**: Remove repeated entry validation from the artifact duplicate scan
- **#1572**: Count receiver test J runs using the packet field boundaries
- **#1573**: Derive LVS warning rows and supply pairings in one module
- **#1579**: Share the committed UTMI SPEF and SDF paths across the writer and evidence checks
- **#1588**: Generate differential receiver PEX probes from the sensitivity bench

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1595**: Set JSON output once in the analog leaf check runner
- **#1601**: Generate differential receiver PEX probes from the sensitivity bench
- **#1602**: Share the committed UTMI SPEF and SDF paths

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1164**: sim(pex): full-corner post-layout records for the three receiver cells — closes #1078 *(held: champion merge-risk hold)*
- **#1580**: refactor: move shared timing predicates out of the flow record linter — closes #1558
- **#1582**: Use one writer for physical stage inputs — closes #1565
- **#1583**: Use shared UTMI physical report filenames in digital signoff — closes #1562
- **#1585**: Remove repeated entry validation from the artifact duplicate scan — closes #1569
- **#1589**: Count receiver test J runs using the packet field boundaries — closes #1572
- **#1592**: Derive LVS warning rows and supply pairings in one module — closes #1573
- **#1597**: fix: use declared netlist paths for receiver testbench decks — closes #1563

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)* *(held)*
- **#1078**: Re-run post-layout reports for the three receiver cells on the current layouts *(curated)*
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample *(curated)*
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken *(curated)*
- **#1426**: Use one PEX resistance setting for the driver’s two extraction flags *(curated)* *(held)*
- **#1555**: Set JSON output once in the analog leaf check runner *(curated)*
- **#1563**: Use the declared netlist path for generated receiver testbench decks *(curated)*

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
- **#1550**: Use the planned extraction output path for the UTMI physical run *(hermit)* *(held)*
- **#1555**: Set JSON output once in the analog leaf check runner *(hermit)*
- **#1563**: Use the declared netlist path for generated receiver testbench decks *(hermit)*
- **#1571**: Import StoreUnavailable directly in run_corners and remove the runner re-export *(hermit)* *(held)*
- **#1579**: Share the committed UTMI SPEF and SDF paths across the writer and evidence checks *(hermit)*
- **#1581**: Drop the environment fallback from the PVT subprocess launcher *(hermit)* *(held)*
- **#1588**: Generate differential receiver PEX probes from the sensitivity bench *(hermit)*
- **#1590**: Select digital item 7 artifact rows in one pass *(hermit)*
- **#1591**: Declare request-lvs-curated.json once for the five layout leaves *(hermit)*
- **#1593**: Reuse the artifact-path projection in UTMI record lint *(hermit)*
- **#1596**: Read the receiver snapshot fixture paths from its testbench *(hermit)*
- **#1598**: Use the staged .request.json basename for mismatch batch submission and lookup *(hermit)*
- **#1599**: Pass the routed DEF directly between UTMI sweep corners *(hermit)*
- **#1600**: Drop duplicate clk_144 and clk_utmi declarations from UTMI flow checks *(hermit)*
- **#1603**: Pass one supersession flag to the flow record checks *(hermit)*
- **#1604**: Use one grader result and tier summary in the signoff CLI *(hermit)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 16 |
| Held, no other bucket | 4 |
| PRs awaiting review | 3 |
| Approved PRs awaiting merge | 8 |
| Curated | 8 |
| Architect / Hermit proposals | 36 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
