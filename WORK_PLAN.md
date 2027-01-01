# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2027-01-01T21:06:30Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog

## Important

`loom:important`; taken before unlabelled work.

- **#436**: diff-driver-pex: drop check_nonzero_envelope on the citable re-run, so exit 0 asserts a clean extraction *(held)*
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken
- **#1892**: Cut a tagged release with layout renders and signoff files (Bronze requirement) *(held)*
- **#1979**: Derive the D+ pull-up’s 66 Monte Carlo measurements from its 16 trim codes *(held)*
- **#1988**: Use one single-ended receiver cell for both D+ and D−: 495 simulator logs from the two copies are identical *(held)*
- **#2055**: Delete the receiver timing cross-check script, whose one-time check is done, and add a test: 542 fewer lines, and CI would catch a wrong offset formula it misses today
- **#2057**: Catch committed copies of nested stored files: the artifact check reads the wrong run ID for 3,263 of 4,986 objects (50 fewer lines)
- **#2061**: Share the driver’s SPICE card parser so refreshing the receiver deck can’t erase the 2.5 V circuit
- **#2066**: Merge the D+ pull-up wiring checks so they catch a probe reading the wrong trim code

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
- **#2026**: Delete ten flow lint tests that recheck the one-read rule file by file (275 lines)
- **#2038**: Give four testbench generators one argument parser so --help stops overwriting edited decks

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#2067**: Give four testbench generators one argument parser so --help stops overwriting edited decks

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)*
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
- **#1856**: Retire run_flow.parse_record_meta after switching the gate-level cell-model assertion to read_record_meta *(hermit)* *(held)*
- **#1922**: Stop logging every UTMI re-mint in docs/characterization.md and remove the 22 entries (496 lines) *(hermit)* *(held)*
- **#1928**: Stop committing a repeat of the 51,000-line extraction report when a post-layout re-run uses the same layout *(hermit)* *(held)*
- **#1930**: Commit the UTMI LVS reports without their per-net table, which is 95% of their size *(hermit)* *(held)*
- **#1933**: Stop repeating the artifact manifest's file list in new sim evidence records *(hermit)* *(held)*
- **#1948**: Re-mint each analog leaf once, not three times, when a pinned input changes *(hermit)* *(held)*
- **#1953**: Remove one full simulation lint scan from pytest and save 3,584 file opens *(hermit)* *(held)*
- **#1954**: Halve the gap sweep in the TxValid end-of-packet test, which takes 57% of the UTMI suite's run time *(hermit)* *(held)*
- **#1962**: Remove the copied characterization hash from signoff/README.md, which 54 commits have updated by hand in ten days *(hermit)* *(held)*
- **#1965**: Delete docs/baseline.md: two READMEs still give its August cell count as the current synthesis result *(hermit)* *(held)*
- **#1966**: Derive the static driver’s 57 PEX probes from the schematic to catch pad mix-ups *(hermit)* *(held)*
- **#1979**: Derive the D+ pull-up’s 66 Monte Carlo measurements from its 16 trim codes *(hermit)* *(held)*
- **#1980**: Stop hashing RTL test files in the item 9 inventory, so PRs that edit different suites stop conflicting *(hermit)* *(held)*
- **#1988**: Use one single-ended receiver cell for both D+ and D−: 495 simulator logs from the two copies are identical *(hermit)* *(held)*
- **#1994**: Replace the 8-entry receive FIFO with a toggle handoff: it never holds more than one byte and costs 30% of the UTMI top's flip-flops *(hermit)* *(held)*
- **#1996**: Cut the driver LVS reference path checks to two: the atomic replace already protects linked files *(hermit)* *(held)*
- **#1997**: Remove the 16 synchronizer flip-flops on DataOut: decision record 0001 says the bus needs none, and they tighten the link's timing *(hermit)* *(held)*
- **#1999**: Match D+ trim codes to their corner IDs and skip 628 redundant file opens *(hermit)* *(held)*
- **#2002**: Stop caching file hashes in the signoff gate: it saves 17 ms and lets a file edited mid-run pass *(hermit)* *(held)*
- **#2013**: Have the transmitter report each byte it takes, instead of inferring it from TxReady's falling edge *(hermit)* *(held)*
- **#2022**: Replace two of the three end-of-packet counters with one flag: same behavior, 10 fewer flip-flops in the UTMI top *(hermit)* *(held)*
- **#2028**: Remove the hash manifests from flow/: Git already catches edited and deleted records, and neither check notices a deleted records directory *(hermit)* *(held)*
- **#2030**: Let the UTMI top's DRC deck be upgraded: the flow lint also holds 128 records that can never be re-made to the old pin *(hermit)* *(held)*
- **#2034**: Keep one history of received bits in usb_rx_framer instead of two: 7 fewer flip-flops, and a proof shows the same SYNC matches and bytes *(hermit)* *(held)*
- **#2035**: Delete five request files for the retired UTMI stub: nothing runs them, and the real top's floorplan can't change without editing one *(hermit)* *(held)*
- **#2037**: Fail the analog layout checks when the LVS report signoff cites does not match: today the run says it passed *(hermit)* *(held)*
- **#2039**: Run the signoff gate with one uvx command instead of a hand-built venv: 134 fewer lines, and it works with or without pytest on the host *(hermit)* *(held)*
- **#2040**: Run seven analog benches on one corner grid instead of two: the 225-point run already repeats all 45 points of the other, with identical logs *(hermit)* *(held)*
- **#2053**: Delete WORK_LOG.md and WORK_PLAN.md: Loom stopped updating them on 1 January, and every issue the plan lists as ready is already closed *(hermit)*
- **#2054**: Refuse PEX inputs outside the testbench directory: the fallback that stages them can't pass the artifact manifest check, and no bench uses it *(hermit)*
- **#2055**: Delete the receiver timing cross-check script, whose one-time check is done, and add a test: 542 fewer lines, and CI would catch a wrong offset formula it misses today *(hermit)*
- **#2057**: Catch committed copies of nested stored files: the artifact check reads the wrong run ID for 3,263 of 4,986 objects (50 fewer lines) *(hermit)*
- **#2058**: Delete two receive tests that add no coverage: the "all 12 phases" test reaches only 2, and a newer test reaches all 12 *(hermit)*
- **#2059**: Fail npm run check:ci when klt is missing: today it skips all 14 RTL test requests and exits 0 *(hermit)*
- **#2060**: Find the synthesized UTMI netlist one way instead of two: klt's run ID locates it in all 28 recorded runs (62 fewer lines) *(hermit)*
- **#2061**: Share the driver’s SPICE card parser so refreshing the receiver deck can’t erase the 2.5 V circuit *(hermit)*
- **#2063**: Send SYNC through the transmit bit stuffer instead of flagging the first data bit: one less flip-flop, and a proof shows the same output *(hermit)*
- **#2064**: Let klt convert the driver's LVS reference and delete our rewritten copy: 414 fewer lines, once a klt bug is fixed *(hermit)*
- **#2065**: Remove the jitter estimate from docs/bit-sync-budget.md: it says the PLL limit fits with 23% to spare, but it fails once USB's allowed data jitter is counted *(hermit)*
- **#2066**: Merge the D+ pull-up wiring checks so they catch a probe reading the wrong trim code *(hermit)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 10 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 5 |
| Held, no other bucket | 4 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 0 |
| Curated | 5 |
| Architect / Hermit proposals | 76 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
