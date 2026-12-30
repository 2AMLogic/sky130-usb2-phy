# Work Plan

Prioritized roadmap generated automatically by the Guide triage agent from
current GitHub label state. Everything between the markers below is
machine-generated and is overwritten wholesale on each update; nothing
outside the markers is touched by automation.

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T06:17:36Z (snapshot; compare against live labels)_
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

- **#1141**: Index PVT report corners once for grading and log collection
- **#1152**: Stop parsing UTMI record history after signoff finds all three producers
- **#1174**: Select artifact duplicate candidates by run ID from one Git path index
- **#1177**: Read the pull-up PEX trim summary from its own check row
- **#1178**: Reuse resolve_sta for postlayout SDF requests
- **#1180**: Remove the redundant two-value artifact manifest loader
- **#1181**: Define the five common STA lint fields once
- **#1182**: Reuse the validated D+ trim voltage names
- **#1183**: Read each PEX unit’s supply once when building extracted grading inputs
- **#1185**: Pass the DRC requirement directly through the UTMI physical driver
- **#1187**: Pass the checked cell-library paths to both post-layout FV requests
- **#1188**: Drop the unused previous level from ReceiverSkew.offset

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1078**: Re-run post-layout reports for the three receiver cells on the current layouts
- **#1080**: usb_rx_framer misses an 82 ns EOP sampled as 10 cycles when rxd changes at the sixth SE0 sample
- **#1086**: usb_rx_cdc: RxActive can fall before the last received byte is taken
- **#1131**: Reuse bits_of_int for USB token fields in raw_field_bits
- **#1158**: Select the default analog layout predecessor only when minting the record
- **#1167**: Remove the test-only sim load_json path reader and exercise malformed yield names through the mismatch lint
- **#1168**: Use the imported sha256_bytes for empty files in the sim artifact store

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1189**: Use the shared digest helper for empty evidence files
- **#1190**: Remove the test-only sim load_json path reader
- **#1196**: layout/analog: skip the discarded predecessor lookup in the --record preflight

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1164**: sim(pex): full-corner post-layout records for the three receiver cells — closes #1078 *(held: champion merge-risk hold)*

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
- **#1131**: Reuse bits_of_int for USB token fields in raw_field_bits *(hermit)*
- **#1141**: Index PVT report corners once for grading and log collection *(hermit)*
- **#1152**: Stop parsing UTMI record history after signoff finds all three producers *(hermit)*
- **#1158**: Select the default analog layout predecessor only when minting the record *(hermit)*
- **#1167**: Remove the test-only sim load_json path reader and exercise malformed yield names through the mismatch lint *(hermit)*
- **#1168**: Use the imported sha256_bytes for empty files in the sim artifact store *(hermit)*
- **#1174**: Select artifact duplicate candidates by run ID from one Git path index *(hermit)*
- **#1175**: Reuse analog ERC rule-row selection in the live leaf gate *(hermit)*
- **#1193**: Use layout roles for staged UTMI inputs *(hermit)*
- **#1194**: Build the D+ PEX mutation cases from one fresh pytest fixture *(hermit)*
- **#1195**: Use the display bounds directly in the PVT spec-limit table *(hermit)*
- **#1197**: Remove six unused imports from the differential_driver layout generator *(hermit)*

## Epics

- **#23**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 12 |
| In Progress (`loom:building`) | 7 |
| Held, no other bucket | 2 |
| PRs awaiting review | 3 |
| Approved PRs awaiting merge | 1 |
| Curated | 5 |
| Architect / Hermit proposals | 24 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
