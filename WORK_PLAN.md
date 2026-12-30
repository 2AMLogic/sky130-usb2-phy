# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T10:39:17Z (snapshot; compare against live labels)_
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
- **#1188**: Drop the unused previous level from ReceiverSkew.offset
- **#1197**: Remove six unused imports from the differential_driver layout generator
- **#1265**: Reuse the live manifest parse in both flow lint checks
- **#1267**: Share the measured white-box name-failure rule across the post-layout evidence checks
- **#1269**: Identify the as-built netlist with one FV source-row lookup
- **#1270**: Share the power-connectivity validation for native and curated analog LVS
- **#1271**: Define the DR-0017 build corner once
- **#1276**: Remove the test-only grader_identity_problem wrapper from the signoff gate
- **#1279**: Reuse the shared FV count projection in synthesis records
- **#1280**: Use one JSON loader for committed Monte Carlo campaign members

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1204**: Drop the unused previous level from ReceiverSkew.offset

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1164**: sim(pex): full-corner post-layout records for the three receiver cells — closes #1078 *(held: champion merge-risk hold)*
- **#1286**: refactor: use the grader probe directly in the signoff skip marker — closes #1276
- **#1288**: refactor: share the analog LVS power-connectivity check — closes #1270
- **#1290**: Reuse the shared FV projection for UTMI synthesis records — closes #1279
- **#1291**: Reuse the live manifest parse in both flow lint checks — closes #1265
- **#1293**: refactor: share as-built netlist selection across FV checks — closes #1269
- **#1294**: Define the DR-0017 build corner once — closes #1271
- **#1296**: Use the campaign JSON loader for Monte Carlo simulator reports — closes #1280

## Proposed

Issues carrying `loom:curated`.

- **#394**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#404**: T1 item 7 (analog): klt pex report for the differential_driver leaf, then cite all five leaf reports as 7.analog *(curated)* *(held)*
- **#1078**: Re-run post-layout reports for the three receiver cells on the current layouts *(curated)*
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample *(curated)*
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken *(curated)*

## Proposed (Architect / Hermit)

- **#980**: Move the two register-reading tests out of the UTMI top suite: at least one fails in all 32 netlist reports, and each post-layout run simulates the suite twice to excuse them *(hermit)* *(held)*
- **#1011**: Remove the suspend detector and the unconnected BusReset/Suspend outputs: 25 of the UTMI top's 259 flip-flops drive no port *(hermit)* *(held)*
- **#1031**: Remove the 4x falling-edge capture mode from usb_bit_sync: the assembled PHY cannot select it, and the sibling that asked for it still vendors its own sampler *(hermit)* *(held)*
- **#1037**: Use one reset synchronizer per domain in usb_utmi_top: it duplicates the pair already inside usb_rx_path (8 flip-flops for 4) *(hermit)* *(held)*
- **#1042**: Remove the synthesis corner override left by the retired UTMI stub driver *(hermit)* *(held)*
- **#1048**: Remove the utmi_stub cocotb smoke test: the real RTL suites exercise the same simulation harness *(hermit)* *(held)*
- **#1071**: Run PEX snapshot regressions through the CI manifest check and remove their adapter *(hermit)* *(held)*
- **#1077**: Remove the unused XcvrSelect input from usb_utmi_top (DR-0014 Decision 4, awaiting ratification) *(hermit)* *(held)*
- **#1083**: Remove the scratch reload of UTMI physical STA and DRC inputs *(hermit)* *(held)*
- **#1094**: Drop the historical Markdown output path from the simulation record writers *(hermit)* *(held)*
- **#1111**: Derive the receiver --full PEX requests from tb.json and delete the three copied tb-full.json files (3,751 lines) *(hermit)* *(held)*
- **#1121**: Bind PVT and Monte Carlo evidence to the revision that named the run *(hermit)* *(held)*
- **#1263**: Return one validated revision from the pinned-PDK helpers *(hermit)* *(held)*
- **#1295**: Use validated absolute rules in the PVT verdict cross-check *(hermit)*
- **#1298**: Remove the redundant metadata read in the cross-corner physical record test *(hermit)*
- **#1299**: Share evidence.json Links citation parsing between corner and mismatch lint *(hermit)*
- **#1300**: Stop decoding SKY130 revision pins for every analog layout record *(hermit)*
- **#1301**: Read the grader version once for signoff repair hints *(hermit)*
- **#1302**: Index store members once per analog signoff manifest *(hermit)*
- **#1303**: Use one subprocess stub for PEX run IDs and refusals *(hermit)*
- **#1304**: Reuse Monitor for the jitter bench’s pin-edge recorder *(hermit)*
- **#1305**: Compute the PEX rule verdict once for scaled and raw display rows *(hermit)*
- **#1306**: Reuse generated input bytes during Monte Carlo recovery *(hermit)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 13 |
| Held, no other bucket | 2 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 8 |
| Curated | 5 |
| Architect / Hermit proposals | 23 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
