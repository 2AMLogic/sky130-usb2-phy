# `signoff/` — the machine-graded T1 verdict of record

This directory is this block's **verdict of record** for its gap to T1
("sim-validated", the
[klayout-tools design-evidence ladder](https://github.com/2AMLogic/klayout-tools/blob/main/docs/design-evidence-tiers.md))
— the state the [#23 tracker](https://github.com/2AMLogic/sky130-usb2-phy/issues/23)
used to hand-carry as a checkbox list. That hand-read (last taken 2026-08-15,
issue #29) was written against the **ten-item checklist that no longer
exists**: the checklist grew an eleventh item on 2026-09-17
([klayout-tools#2025](https://github.com/2AMLogic/klayout-tools/issues/2025)),
which invalidated every prior hand-read in the fleet at a stroke. A manifest
cannot rot that way: "what is this block's T1 state" is now answered by
re-running a grader, not by re-reading prose.

| File | What it is |
|---|---|
| [`block-manifest.json`](block-manifest.json) | **The claim.** This block's declared `kind` and, per T1 item, the evidence envelope cited behind it, each pinned to a `content_hash`. This is the file the fleet roll-up (2AMLogic/2am#956) consumes. |
| [`signoff-report.json`](signoff-report.json) | **The verdict.** The committed `klt signoff --manifest block-manifest.json --format json` output — byte-for-byte what the grader emitted. Regenerate with `python3 signoff/check.py --regen`. |
| [`evidence/`](evidence/) | Hand-rolled **generic evidence envelopes** — the opt-in wrapper for a record no `klt` verb produces. Item 8's wraps `docs/characterization.md`; item 2 (analog), items 9 and 10 are **artifact-anchored** (klayout-tools#2718): each declares `"t1_item"` and pins its inventory by path and content hash. Item 2 (digital) is a `klt signoff --attest 2` **stream attestation** instead (see item 2 below): klt's own envelope over the routed `usb_utmi_top` GDS and the flow inputs it declares, carrying the regeneration claim. The item-6 analog citations are `klt yield` reports instead, each directory its own record: the six re-derived receiver reports under `20261120-190153-4bdccc4-item6-rx-not-applicable/` (committed samples beside them) and the ten store-pinned driver and D+ pull-up reports under `item6-driver-pullup-store-pinned/` (samples in the fleet store, pinned through `manifests/artifacts/`). The item-5 analog citations are `klt sim` corner reports: the seven cited limit-carrying envelopes under `item5-corner-envelopes/` (an eighth file, the pull-up's 2026-11-23 envelope superseded as the citation by its 2026-12-21 re-run, sits uncited beside them), committed as the stored bytes, pinned to the netlist hash each report records and bound by `check.py` to `manifests/artifacts/`. |
| [`inventory/`](inventory/) | Plain, versioned **inventories** the anchored envelopes bind: `item-9-testbenches.json`, `item-10-hygiene.json`, `item-2-analog-layout.json`, `item-1-digital-sources.json` and `item-1-analog-sources.json` (the `--attest` schema, cited as `1.digital` / `1.analog` — see item 1 below) and `item-2-digital-layout.json` (the item-2 `--attest` inventory: the flow inputs, cited as `2.digital` — see item 2 below). Items 9 and 10 list each file with its sha256 and `check.py` re-hashes them all; item 1's hashes live in its `--attest` envelope, which `check.py` re-hashes against. Items 9/10 are hand-rolled over their inventories until a later re-pin can run `--attest` over them. |
| [`tests/`](tests/) | Negative controls for the above, and the per-leaf exact-equality pin on `find_row_x`'s chosen PMOS-row offset (issue #434) (`python3 -m pytest signoff/tests`; the pin needs `klayout.db`, so it runs in the signoff CI job and skips elsewhere). |
| [`check.py`](check.py) | **The gate.** What CI runs on every PR and push: it re-grades the manifest and fails on any drift between what is committed and what the current tree actually grades to (see "What the grader cannot check" below). |
| [`spec/`](spec/) | `digital-rows.json`: the ratified digital-partition rows of `spec/usb2-phy.md`, machine-readable, with the markdown's content hash (item 6 digital). `analog-statistical-rows.json`: the four statistical analog rows (`6-06`, `6-09`, `6-11`, `6-14`, the handles in the section 6 table's `Row` column), same hash binding (item 6 analog). `analog-rows.json`: the fourteen full-speed analog-partition rows of section 6 that evidence is owed against, same hash binding (item 5 analog). |
| [`toolchain.json`](toolchain.json) | The `klt` build that grades this block, pinned — and why that pin is the *released registry wheel*. |

Checklist: `klayout-tools/docs/design-evidence-tiers.md`.
Grader contract: `klayout-tools/docs/cli/signoff.md`.

## Block kind: `mixed-signal`

Confirmed against the block, not assumed from the filing issue: this repo is
a USB 2.0 PHY — a **digital UTMI-layer datapath plus an analog front end**
(`CLAUDE.md`, `spec/architecture.md`). A `mixed-signal` manifest renders the
checklist per partition, so the partition boundary is stated explicitly:

- **Digital partition** — everything in `rtl/`: the UTMI-layer receive and
  transmit paths (oversampled bit/edge synchronization, NRZI encode/decode,
  bit (de)stuffing, framing, and the CDC crossing into the UTMI clock
  domain), i.e. `rtl/usb_rx_path.v`, `rtl/usb_tx_serializer.v`,
  `rtl/usb_utmi_top.v` and their submodules, verified by the cocotb suites
  in [`verification/`](../verification/README.md).
- **Analog partition** — the FS line driver, differential and single-ended
  receivers, and D+ pull-up/termination, which are **ported into this repo
  from `gf180-usb2-phy`** (operator ruling 2026-10-08 on
  [#40](https://github.com/2AMLogic/sky130-usb2-phy/issues/40); plan in
  [`docs/porting-plan.md`](../docs/porting-plan.md), port issues #109 to
  #113), plus the PLL, which is consumed by pinned reference to
  `sky130-pll` and never designed here. All four block ports are merged, so
  the partition has committed content: [`design/`](../design/README.md) holds
  the five leaf schematics and their derived netlists,
  [`sim/`](../sim/README.md) holds the deterministic PVT-corner and Monte
  Carlo records behind them, and [`layout/analog/`](../layout/analog/) holds
  the five leaf GDS with their generators. `measurements/` holds only its
  README until tape-out. A placed-and-routed `usb_utmi_top` exists since
  #117 ([`layout/usb_utmi_top.gds`](../layout/usb_utmi_top.gds), cited as
  `2.digital` — the item 2 row below); what does **not** exist yet is
  post-layout verification of it, or a current passing post-layout report for
  four of the five leaves (only the D+ pull-up's matches its committed GDS) —
  see the item 7 row below.
  The item 5 citations have carried `limits` since #458 (#280's cited
  records graded `no_limits_checked`; see the item 5 row).

`klt 0.10.0` (whose bundled checklist carries all 11 items, so no vendored copy is needed) renders **both columns for every T1 item** for a `mixed-signal`
manifest (even the kind-independent ones render twice, once per partition):
`t1_item_count` is 22, not 11.

## The current verdict: 17 of 22 rows met, 1 `not_applicable`

**17 `met`, 1 `not_applicable`, 22 rows, `tier: null`** — read on 2026-12-13
from [`signoff-report.json`](signoff-report.json)'s own `t1_met_count`,
`t1_not_applicable_count`, `t1_item_count` and `tier`, as graded by the
pinned klt 0.10.0 released wheel ([`toolchain.json`](toolchain.json)). Those
are a snapshot of one grader run, not a standing fact: re-read them from the
report rather than from this sentence, and treat a grader re-pin (#278, #399,
#331) as invalidating the date stamp above rather than trusting the numbers.
The 0.10.0 re-pin (#331) moved item 6 analog to `check_failed`, and #458
moved item 5 analog to `partial_coverage`. In #525, re-attesting the design
sources under 0.10.0 restored both item 1 rows to `met`. Grouping the ERC
and LVS reports by leaf let the grader identify the outstanding substrate
isolation requirement on all five leaves for item 11 analog, which #591
closed by passing `--deck sky130` alongside `--pdk sky130` in
`layout/analog/run_checks_common.py` and re-minting all five leaf records
under the pinned klt 0.10.0 wheel (moving `11.analog` to `met`, `16/22` →
`17/22`). #207 cited the
routed `usb_utmi_top` GDS as `2.digital` through a `klt signoff --attest 2`
stream attestation, the first digital physical row to read `met`. #118 cited the real top's own
DRC, LVS, ERC and place-and-route envelopes as `3.digital`, `4.digital` and `11.digital` (see the
rows below), and `check_digital_native` re-hashes the artifact behind each. #209 cited the
SDF-annotated post-layout regression of the real top as `7.digital` (see the row
below), and `check_item7_digital` re-hashes the chain behind it.

[Issue #905](https://github.com/2AMLogic/sky130-usb2-phy/issues/905) tracks the
DR-0003 wording in the pinned item 1 and 2 analog inventories and the
corresponding re-attestation and evidence-pin refresh.

Every per-item verdict below is likewise read from the report, not
hand-derived. A mostly-`unmet` mechanical reading is the desired outcome, not
a disappointment — but the reason has moved on. This block's own
characterization ([`docs/characterization.md`](../docs/characterization.md),
headline as read 2026-12-24) states that **eleven of the 14 full-speed
requirement rows of `spec/usb2-phy.md` §6 have a committed PASS
record at schematic level** (§6-04…§6-11, §6-14, the analog side of §6-16 and
the skew window of §6-17).
The §6-14 pull-up also meets its trim criterion at two post-layout corners.
Three rows read `NO EVIDENCE`. So the rows that stay grey below stay grey because the
evidence is schematic-level, uncited, or of a kind the item does not accept —
not because the analog partition is empty. A grader that painted the physical
items green off schematic-level records would be lying.

| Item (partition) | Verdict | Why — and what would change it |
|---|---|---|
| 1 — Design sources (analog) | **`met`** | klt 0.10.0 binds the five xschem leaf schematics, their five derived SPICE netlists and the inventory. All 15 producer checks passed. For each leaf, `design/check_netlist.py` re-exported the schematic using the pinned sky130A PDK and compared device, node and parameter text after normalizing export headers and line wrapping. This covers source freshness. The PLL is consumed by pinned reference in `reuse.lock.json` and the squelch detector is not a full-speed block (DR-0003 Decision 2, ratified 2026-12-22). [Evidence](evidence/item-1-analog-sources.json) · [Inventory](inventory/item-1-analog-sources.json) · [Refresh procedure](#refresh-the-item-1-attestations) |
| 1 — Design sources (digital) | **`met`** | klt 0.10.0 binds the 12 RTL files, synthesis request, derived gate-level netlist and inventory. All 15 producer checks passed. The synthesis freshness check verified the RTL and Liberty hashes, synthesis settings and committed netlist bytes against the recorded synthesis report. This is the cheap-mode source check. Timing closure and a fresh Yosys run are outside its scope. [Evidence](evidence/item-1-digital-sources.json) · [Inventory](inventory/item-1-digital-sources.json) · [Refresh procedure](#refresh-the-item-1-attestations) |
| 2 — Layout (analog) | **`met`** | Cites [`evidence/item-2-analog-layout.json`](evidence/item-2-analog-layout.json) under `"2.analog"`: an artifact-anchored generic envelope (`t1_item: 2`) pinning [`inventory/item-2-analog-layout.json`](inventory/item-2-analog-layout.json), which lists the committed GDS of each leaf (`differential_driver`, `differential_receiver`, `dplus_pullup`, `se_receiver_dm`, `se_receiver_dp`) and its generator `layout/analog/<leaf>/gen.py`, each with its sha256. This is the form used for a set of layouts because, as observed under klt 0.8.0, item 2 takes one citation and a list of native envelopes was `invalid_evidence`; that "only form" claim was not re-probed under 0.9.1, 0.9.2 or the pinned 0.10.0 (which take per-cell lists for items 3 and 4), so it is a dated 0.8.0 observation, not a standing fact. **Disclosed, not omitted:** it asserts the streams and generators are committed and current; the *reproducibly generated* half rests on each leaf's `flow/analog-layout-<leaf>/records/` entry (`reproducibility.regenerated_identical: true`), which the grader does not re-run (the envelope carries no regeneration claim); the `signoff` job of `.github/workflows/ci.yml` does re-run the check, globbing `layout/analog/*/gen.py --check` under the same pinned grader (issue #363). **Not in the partition's in-tree layout:** the PLL (a pinned reference to `2AMLogic/sky130-pll`, `reuse.lock.json`) and the squelch detector (not a full-speed block: high-speed stretch scope since DR-0003 Decision 2 was ratified on 2026-12-22) have no layout here, and neither is cited. Items 3, 4 and 11 below cover the five leaves only, not a placed-and-routed PHY top. `check.py` re-hashes every listed file, so a one-byte GDS change fails the gate. |
| 2 — Layout (digital) | **`met`** | Cites [`evidence/item-2-digital-layout.json`](evidence/item-2-digital-layout.json) under `"2.digital"`: a `klt signoff --attest 2 --input layout/usb_utmi_top.gds` **stream attestation** under klt 0.10.0 ([klayout-tools#4188](https://github.com/2AMLogic/klayout-tools/issues/4188)) — klt's own artifact-anchored envelope, not a hand-rolled one — produced with the `--attest` inventory [`inventory/item-2-digital-layout.json`](inventory/item-2-digital-layout.json), whose declared `inputs` are what the stream was built from: the gate-level netlist it was routed from (`design/netlist/usb_utmi_top.v`, stage 1's output), and the P&R request (`flow/request-par-usb_utmi_top.json`). The driver (`flow/run_physical_utmi_top.py`, #116) is deliberately not one of them (#964), so **a driver edit no longer forces a re-run**. **What the grader itself verifies:** the stream loads in KLayout with one non-empty top cell (`usb_utmi_top`) and a 1 nm database unit; the bound set — the stream and each declared input, role-tagged under `provenance.input.paths` — re-hashes member by member from the git index (`members: 3`, every one `verified`, `input_verified: true`) against the set digest the manifest pins, so a one-byte change to the GDS *or to the netlist or the request* is `stale_evidence` with the changed member named; and the **regeneration claim** ([klayout-tools#2887](https://github.com/2AMLogic/klayout-tools/issues/2887)) is graded: `provenance.regeneration.regenerated_hash` must equal that digest, or the row is `stale_artifact`. **The claim, and the re-run behind it:** `regeneration.generator` is the #116 driver command, `PDK=sky130A python3 flow/run_physical_utmi_top.py --corners ss_n40C_1v60 --no-record` (the layout-of-record corner alone rebuilds the stream), followed by a shell comment naming the two bound inputs it reads. The committed layout is the **layout of record**: the `ss_n40C_1v60` build, the one that closes at all six committed corners ([decision record 0017](../spec/decision-records/0017-utmi-top-layout-of-record.md), #902; before it the nominal corner's build was committed, and it failed setup and hold at `ss_n40C_1v60` under the gating STA request). For this attestation the recorded generator was re-run. The account of that re-run — why it was re-run, when and on what revision and toolchain it ran, and what it measured — is the envelope's `attestation.description`: the re-run exited 0 with every stage run, and the GDS (`sha256:8fb7330d…`), the routed DEF, the as-built netlist and the extracted netlist were **byte-identical** to the committed `layout/usb_utmi_top.*` files, LVS (match, power match), DRC (clean, 0 violations, the pinned deck) and timing repeating the record. The stream carries zero timestamps, so nothing in it depends on the wall clock. Because `inputs` are declared, `--regenerated-hash` is the **set digest** of the re-run's stream and the committed inputs (the `--attest 2` contract, `klayout-tools/docs/cli/signoff.md` "Pinning the generator's inputs"), which is what the grader compares; the stream's own hash is in the envelope's description and in every member list. **Disclosed, not omitted:** the grader echoes the generator and never runs it (`executed_by_klt: false`) — the re-run above is this repo's, recorded in the envelope's `attestation.description`, not the grader's; determinism is established for that toolchain, seed (1) and thread count (1) only, and another klt build, OpenROAD build or PDK install was not tried and is not claimed; `met` says the stream is committed, bound to the flow and the netlist, and reproduced by one re-run — nothing about DRC, LVS, timing or post-layout verification of it (items 3, 4, 5, 7 and 11 digital read as their rows say). **What `check.py` adds, grader-free:** `check_item2_digital` re-hashes the three bound members and the attested inventory against the envelope and requires the set digest to be what both the envelope and the manifest pin (the `--pins-only` form of the grader's own re-hash); it requires the claim's generator to name a bound input and to be the committed command; and it requires the stream to be the one the **latest `physical` record of the layout-of-record corner** (`ss_n40C_1v60`, decision record 0017) wrote (`provenance.artifacts` of [`flow/utmi-top/records/`](../flow/utmi-top/records/)), so a re-run that mints a new record and replaces the GDS fails the gate until the stream is re-attested from a fresh regeneration. That record's `provenance.inputs` (the RTL sources and every committed request) the flow lint holds fresh. Nothing named `utmi_stub` is bound: the stub's artifacts anchor no design claim. **Not a hand-rolled inventory over the stream, unlike `2.analog`:** the analog partition is a *set* of five leaf streams with five generators, which has no single `--input`; this partition is one stream with one generator, the shape `--attest 2` exists for. [Refresh procedure](#refresh-the-item-2-digital-attestation) |
| 3 — DRC clean (analog) | **`met`** | The manifest cites, under `"3.analog"`, the `drc-report.json` of the latest frozen record of each leaf (`flow/analog-layout-<leaf>/artifacts/<record>/`): all five read `status: clean`, `violation_count: 0`, deck `sky130`. **As graded by klt 0.9.2 and the pinned 0.10.0 the item is `met`:** the wheel carries upstream klayout-tools#5044 (per-cell envelope sets for items 2-4, closed 2026-11-06), so the five-citation list grades member-by-member — `members_covered: 5/5`, every citation `met`, `input_verified: true` — where 0.9.1 and earlier accepted one native envelope for item 3 and rendered the same list `invalid_evidence` for its shape (probe then: citing a single leaf's report alone graded `met`, but one leaf is not the partition, so that was deliberately not committed). The 0.9.2 re-pin first passed the previous five reports. The five DRC reports frozen alongside the curated LVS comparisons also pass. **Coverage gaps are the envelopes' own and are not hidden by `met`:** each report's `coverage` block lists layers in the stream without rules (e.g. `66/13`, `68/5`, `70/5` for `se_receiver_dm`), skipped rules and unmodeled deck rules; read them in the cited reports — `met` means five clean runs against the sky130 deck, not that the deck covers every layer drawn. **Not in the partition's in-tree layout:** the PLL (a pinned reference to `2AMLogic/sky130-pll`, `reuse.lock.json`) and the squelch detector (not a full-speed block: high-speed stretch scope since DR-0003 Decision 2 was ratified on 2026-12-22) have no layout here, and neither is cited. Items 3, 4 and 11 below cover the five leaves only, not a placed-and-routed PHY top. `check.py` re-hashes each cited leaf GDS against the envelope's recorded `content_hash`. |
| 3 — DRC clean (digital) | **`met`** | Cites the latest layout-of-record-corner (`ss_n40C_1v60`) `physical` record's `drc-report.json` under `"3.digital"` (the path is the manifest's `file` field): the pinned deck's `klt drc` of the routed `layout/usb_utmi_top.gds`, `status: clean`, 0 violations, pinned to the stream's hash. The grader reports `input_verified: null` for it, so **`check_digital_native` re-hashes `layout/usb_utmi_top.gds` against the report's recorded input** and requires the report to be the envelope the latest layout-of-record-corner `physical` record wrote (`provenance.artifacts`). The report's own `coverage` block (`layers_in_stream_without_rules`, `rules_skipped`, `deck_scope`) is echoed by the grader into the committed report and is the disclosure of the deck's gaps; "clean" is clean against that deck only. The stub's six DRC reports stay uncited (`anchors_design_claim: false`). |
| 4 — LVS clean (analog) | **`met`** | The five cited `lvs-curated-report.json` files compare the latest leaf GDS against the original design SPICE, with 5 V MOS flavour, parallel fingers and passive geometry checked. All five leaves match with complete device counts (driver 80/80, differential receiver 11/11, both single-ended receivers 13/13, D+ pull-up 20/20). The #406 repair moved one grid-aligned U-turn in the shared `gen_common.xhigh_resistor` serpentine, so the driver's XRB draws exactly 30.00 µm and each receiver XRBIAS exactly 140.00 µm at the 1.41 µm width (the pre-repair streams extracted 30.01/139.98 µm). The matching PDK runset reports remain frozen alongside the curated reports. [Per-leaf status and parameter coverage](../layout/analog/README.md#curated-lvs-by-leaf) · [Chip #406](https://github.com/2AMLogic/sky130-usb2-phy/issues/406) |
| 4 — LVS clean (digital) | **`met`** | Cites the latest layout-of-record-corner (`ss_n40C_1v60`) `physical` record's `lvs-report.json` under `"4.digital"`: engine `klayout`, `status: match`, `power_connectivity.status: match`, comparing the extracted netlist `layout/usb_utmi_top.extracted.spice` against the as-built gate-level netlist `layout/usb_utmi_top.asbuilt.v`. The grader does not open either file; `check_digital_native` re-hashes both against `environment.layout_sha256` / `reference_sha256`. The stub reports (with the VGND↔TXREADY correspondence artifact, #66/#69) stay uncited. |
| 5 — Full corner verification (analog) | `unmet` / `partial_coverage` | **Every cited row is now backed by a limit-carrying envelope (moved 2026-12-07 by #458, #401 Part B, under the pinned klt 0.10.0).** The manifest declares `spec_rows."5.analog"` = the fourteen full-speed rows of the spec's section 6 analog table that evidence is owed against (from [`spec/analog-rows.json`](spec/analog-rows.json), which `check.py` re-hashes against the spec markdown; the two squelch rows and the host-side load condition left the set on 2026-12-22, see below) and cites, per covered row, the 45-point `klt sim` record whose request carried `limits` generated from that row table: `driver-static` (`6-04`, `6-05`, `6-08`), `driver-signal-quality` (`6-06`, `6-07`), `diff-receiver-sensitivity` (`6-09`, `6-10`), `se-receiver-dp-thresholds` and `se-receiver-dm-thresholds` (`6-11`), `dplus-pullup-tolerance` (`6-14`, `6-16`), `receiver-edge-skew` (`6-17`) — eleven rows cited, all **schematic-level** records (each names a `design/netlist/*.spice` netlist; no layout, no parasitics). **As graded:** all seven citations `met`, `failed_rows` empty, `uncovered_rows` empty; the item stays `unmet` as `partial_coverage` because the three other rows are declared gaps. **The citations are store-pinned** ([`evidence/item5-corner-envelopes/`](evidence/item5-corner-envelopes/); its README is the provenance record): each `report.json` is committed as the stored bytes under `signoff/evidence/` — not at the `sim/<bench>/corners/<record>/` path the 2026-10-20 citations used, because `scripts/check_artifact_manifests.py` refuses a stored object committed under its own run directory — read by the grader from git, and bound by `check.py` to the sha256 its committed `manifests/artifacts/*.manifest.json` records for it, so a hand-edited verdict cannot pose as the stored one and `--regen` does not absorb it. The `content_hash` pin is the report's own recorded `provenance.input.content_hash` (the netlist the run simulated), the field the grader compares; the earlier citations pinned the report file's sha256, which the grader renders `stale_evidence` on a limit-carrying report and accepted before only because a zero-limit report is refused as `no_limits_checked` before any pin is compared. `check.py` resolves that pin through one function for both verification and `--regen` (`item5_corner_pin`), so a citation whose store entry does not resolve fails the gate with its stale pin left untouched (negative controls in [`tests/`](tests/)). **Limit-bearing measurements per record** (every one passing at all 45 corners; envelope and harness verdicts agree 45/0 on every mapped measurement): `driver-static` ([`20261120-231636-18ee366`](../sim/driver-static/records/20261120-231636-18ee366.md)) — VOH/VOL 2.8-3.6 V / 0.0-0.3 V (`6-04`), output resistance 28-44 ohm (`6-05`); `driver-signal-quality` ([`20261122-153200-e260498`](../sim/driver-signal-quality/records/20261122-153200-e260498.md)) — rise/fall 4-20 ns and rise/fall matching within 0.9-1.1 (`6-06`), crossover 1.3-2.0 V (`6-07`); `diff-receiver-sensitivity` ([`20261123-010210-c05f5e3`](../sim/diff-receiver-sensitivity/records/20261123-010210-c05f5e3.md)) — the input-referred differential threshold within ±0.2 V at each of `6-10`'s three common-mode conditions, 0.8 / 1.65 / 2.5 V (`6-09`; row `6-10` carries no number, so it is evidenced by those limits holding at every condition); `se-receiver-dp-thresholds` ([`20261123-021027-1a917d6`](../sim/se-receiver-dp-thresholds/records/20261123-021027-1a917d6.md)) and `se-receiver-dm-thresholds` ([`20261123-021301-1a917d6`](../sim/se-receiver-dm-thresholds/records/20261123-021301-1a917d6.md)) — switching threshold inside 0.8-2.0 V (`6-11`); `dplus-pullup-tolerance` ([`20261221-192209-55ced69`](../sim/dplus-pullup-tolerance/records/20261221-192209-55ced69.md)) — `r_c00_ohm` >= 1425 ohm, `r_c15_ohm` <= 1575 ohm (`6-14`); `receiver-edge-skew` ([`20261224-025400-9115eb0`](../sim/receiver-edge-skew/records/20261224-025400-9115eb0.md)) — each of the 24 `off_dp_*` / `off_dm_*` offsets of a single-ended output from `RXD` within ±20.833 ns (`6-17`, the window [DR-0018](../spec/decision-records/0018-single-ended-receiver-output-skew-window.md) ratified on 2026-12-23). **Four disclosed limits on what the credit rests for**, none of which the grader can see. **`6-14` proves spanning, not the existential:** the two bounds are one-sided reachability bounds on the extreme trim codes, so a ladder straddling the window with no code inside passes both; the in-window count (`n_in_window >= 1`) is the harness trim analysis's, in the record (option 1 of #458 — cited as-is with the limitation stated; `sim/tests/test_dplus_pullup.py::test_straddling_ladder_with_no_code_inside_fails_via_the_existential` pins that the harness still fails such a ladder). **`6-08`'s check is the record's harness cross-check, not an envelope limit:** the drive-enable / OE truth table (16 data × enable cells per line, 45 corners) is graded by the harness's functional bounds as engineering criteria, since the interface row has no ratified numeric limit, so the envelope carries no `6-08` bound; the citation asserts the row from the record that measures it, as the 2026-10-20 citation did. **`6-16`'s check is likewise the record's harness cross-check, not an envelope limit** (cited since #864, 2026-12-21): the pull-up's enabled and disabled states. Enabled (`PU_EN` = VPU), the trimmed ladder reaches the resistance window, which is `6-14`'s own measurement in the same report; disabled (`PU_EN` = 0), D+ is released against the 15 kohm host load: `voff_d1_v` / `voff_d0_v` at or below 0.8 V at both trim extremes, at most 0.117 mV over the 45 corners. 0.8 V is the ratified single-ended receiver VIL of `6-11`, used here as an engineering criterion because the interface row has no ratified number; no request limit is declared for it. The citation asserts the row from record `20261221-192209-55ced69`, whose claim states it (its 2026-11-23 predecessor, whose 45 corners it reproduces exactly, called the disabled state engineering data, so citing that one would have asserted more than its record said). **What that credit does not cover:** the bench holds `PU_EN` at 0 or `VPU`. Reset, attach and suspend sequencing belongs to the digital row `pullup-control-interface` (#859). The 1.8 V to `VPU` level shift is a separate integration responsibility ([architecture](../spec/architecture.md)). **`6-17`'s bound was written after the data it grades, and times each output against `RXD` only** (cited since #900, 2026-12-24): the ±20.833 ns window of `6-17` alone (3 `clk_144` cycles, [DR-0018](../spec/decision-records/0018-single-ended-receiver-output-skew-window.md)) was ratified by the operator on 2026-12-23 with the 2026-12-21 measurements in hand: over the 45 corners a single-ended output reaches VDD/2 at latest 13.48 ns after `RXD` and at earliest 6.40 ns before it. The row's text names the oversampling clock rate and no reference edge; the record supplies `RXD`, the differential receiver's output, and [DR-0015](../spec/decision-records/0015-pad-side-receive-interface.md) stays proposed. The envelope grades the window on all 24 offsets at all 45 corners and the harness agrees 45/0 on each. The citation asserts the row from record `20261224-025400-9115eb0`, whose claim states it (the bench's 2026-12-21 record `20261221-193725-dbac1c8`, whose 180 ranges it reproduces exactly, graded no timing value, so citing that one would have asserted more than its record said). The record's crossing times, its both-low and both-high intervals (up to 2.56 ns and 16.44 ns at a transition) and `RXD`'s own delay carry no bound, and the row's static levels are `6-11`'s. **Recorded as-is, nothing relaxed:** covering a row is not signing it off, and the item reads `met` only once every declared row is covered by passing citations. **Declared gaps (reasons in the manifest):** 6-01/6-02/6-03 — PLL rows, consumed by pinned reference to `sky130-pll`, never designed here (DR-0003 Decision 1); this block's requirement is filed on that tracker as [sky130-pll#830](https://github.com/2AMLogic/sky130-pll/issues/830) and each of the three gap entries names it as the issue that would close the gap (#862; the row-by-row re-read at the pin is in [`docs/porting-plan.md`](../docs/porting-plan.md#pll-pinned-reference-not-ported)). **No longer in the row set (operator ruling of 2026-12-22 on #865, ratifying [DR-0003](../spec/decision-records/0003-analog-port-scope-and-squelch-disposition.md) Decisions 2 and 3):** 6-12/6-13 — squelch, high-speed stretch scope and not full-speed commitments; 6-15 — downstream port pull-downs, the host-side load that the cited pull-up and driver records apply at its nominal 15 kohm, a condition with no pass or fail of its own (no bench sweeps its ±5 % tolerance). Leaving the set is a scope ruling, not evidence: it signed off no row, and the verdict did not move. **What would change it:** the PLL rows through sky130-pll#830; no citation change moves this row further. The supplemental 225-point resistor-set records are deliberately uncited (DR-0005 unratified, and they carry the same zero-limits shape). **History:** #280 declared the row set against the zero-limit 2026-10-20 records (`no_limits_checked`); #401 Part A re-ran all six benches with limits; #458 Part B is the citation, which waited for a released grader that takes a store-pinned shape (klayout-tools#5963, klt 0.10.0); #864 (2026-12-21) had the pull-up bench state its enable and disable states as a claim, re-ran it as record `20261221-192209-55ced69` and cited that record for `6-16`, closing a gap the manifest had declared for the reason that no analog-side measurement existed; #865 (2026-12-22) applied the ratified DR-0003 Decisions 2 and 3 to the row set, which removed three declared gaps (6-12, 6-13, 6-15) and added one (6-17), with no citation changed; #900 (2026-12-24) recorded DR-0018, the operator's ratified skew window for `6-17`, had the edge-skew bench state the row as its claim and grade its 24 offsets against the window, re-ran it as record `20261224-025400-9115eb0` and cited that record for `6-17`, closing the gap. |
| 5 — Full corner verification (digital) | `unmet` / `no_evidence` | **Deliberately uncited (#118), computed not assumed.** The six-corner `klt sta` run of `usb_utmi_top` exists (the newest `physical` records, one per corner, under [`flow/utmi-top/records/`](../flow/utmi-top/records/)), but `timing.coverage.item_5_eligible` is `false` at all six corners: `constraint_completeness` is `incomplete` (unconstrained endpoints, counted in `timing.coverage.constraint_completeness.unconstrained_endpoints` — the UTMI I/O ports, no ratified I/O timing budget; `flow/README.md`, "Timing: two clocks"). Setup and hold pass at all six **on the one committed layout** ([decision record 0017](../spec/decision-records/0017-utmi-top-layout-of-record.md), #902): every standing record's gating `klt sta` read `layout/usb_utmi_top.def`, the `ss_n40C_1v60` build's (setup WNS +1.296 to +5.348 ns, hold WNS +0.103 to +0.191 ns, no TNS), measured under ideal clocks; the flow lint fails a standing record whose gating STA read another DEF. Before 0017 each record timed its own rebuild and the nominal build was committed, a layout that read setup −0.462 ns and hold −0.048 ns at `ss_n40C_1v60`. Per-corner rebuilds are still recorded as a tool-load exercise and are not verdicts. The two-clock gap is closed upstream ([klayout-tools#4241](https://github.com/2AMLogic/klayout-tools/issues/4241)); the I/O-delay surface gap stays [klayout-tools#1865](https://github.com/2AMLogic/klayout-tools/issues/1865). No new upstream gap was found, so none was filed. `check_digital_native` refuses a `5.digital` citation while the record is ineligible. Cite it once an I/O timing budget is ratified and the endpoints are constrained under it. |
| 6 — Monte Carlo evidence (analog) | `unmet` / `check_failed` | **Every declared row is now covered; four cited reports fail on their own record (moved 2026-12-07 by #331, under the pinned klt 0.10.0).** The analog partition has statistical spec rows, named in `spec/usb2-phy.md` section 6: *Rise/fall time* (matching part) and *Output signal crossover voltage* (row `6-06`), *Differential input sensitivity* (\|(D+) − (D−)\| > 200 mV; offset-limited; `6-09`), *Single-ended receiver thresholds* (VIH > 2.0 V, VIL < 0.8 V; `docs/porting-plan.md` states it as a threshold window under mismatch; `6-11`) and *FS device D+ pull-up* (`6-14`). The manifest declares `spec_rows."6.analog"` = those four rows (from `spec/analog-statistical-rows.json`, which `check.py` re-hashes against the spec) and cites sixteen `*.yield.json` reports against them, each from a local-mismatch campaign with seed 166, n = 400 per corner, confidence 0.95 and target yield 0.99, graded by `klt yield`. **As graded:** `uncovered_rows` is empty and `failed_rows` is empty — a row is asserted by any passing citation — while `failed_citations` names four reports, so the item reads `unmet` / `check_failed`; `t1_met_count` is unaffected (it was already unmet). Every pin verifies (`content_hash_pin: verified`). **The citations, and what the grader says about each.** Rows `6-09` and `6-11`: the six receiver reports of [`evidence/20261120-190153-4bdccc4-item6-rx-not-applicable/`](evidence/20261120-190153-4bdccc4-item6-rx-not-applicable/) (its README is the derivation record), all `met` with `input_verified: true` — the October campaigns' committed samples, unchanged, with the per-measurement `{"not_applicable": true, "reason": …}` negative-control declaration that [klayout-tools#4523](https://github.com/2AMLogic/klayout-tools/issues/4523) shipped: ten measurement instances declare a one-sided defect (the differential `rxd_p200_*`, where the control's +0.25 V `skew_v` offset adds to the +200 mV stimulus and only raises RXD at VDIFF = +200 mV; and the single-ended `rxd_low_max_v`, where the control's R2 14→60 divider skew raises VREF past VIH and only keeps RXD low over 0–0.8 V), every other control `detected` (#402, 2026-11-20; the October campaign directories and records are append-only, untouched and uncited). Row `6-06`: the eight driver rise/fall-matching and crossover reports of [`evidence/item6-driver-pullup-store-pinned/`](evidence/item6-driver-pullup-store-pinned/) (its README is the provenance record), and row `6-14`: its two D+ pull-up reports. Those ten are **store-pinned** citations, the shape [klayout-tools#5963](https://github.com/2AMLogic/klayout-tools/issues/5963) settled and the first released in klt 0.10.0: the small report is committed and the grader reads the verdict from it, while the Monte Carlo samples document stays in the fleet artifact store and is pinned through the sha256 its committed `manifests/artifacts/*.manifest.json` records for it (`content_hash_basis: artifact_manifest`, `input_verified: null` — the samples bytes are not re-hashed; `klt artifact get`/`verify` remains the byte-level check, and each committed report was fetched under the pinned wheel and is re-hashed against its store entry by `check.py` on every run). **Graded result per driver corner** (newest complete record per corner; `match` = four rise/fall ratios within 0.9–1.1, `xover` = `vcross_rise_v` and `vcross_fall_v` within 1.3–2.0 V): `tt` ([`20261115-040553-f76df63`](../sim/driver-matching-mismatch/records/20261115-040553-f76df63.md)) — match `met`, xover `met`, all yields 1.0, controls `detected`. `sf40v36` ([`20261115-064022-f76df63`](../sim/driver-matching-mismatch/records/20261115-064022-f76df63.md)) — match `unmet` / `check_failed`: 11–13 % of samples' ratios leave the 0.9–1.1 window (empirical yield 0.8725–0.895 against 0.99); xover `unmet` / `negative_control_not_detected`: both measurements yield 1.0 but the 180 ohm crossover control is `not_detected` at this corner. `fs100v30` ([`20261115-141134-38bdad2`](../sim/driver-matching-mismatch/records/20261115-141134-38bdad2.md)) — match `unmet` / `check_failed`: 3–4 of 400 samples per ratio cross the 0.9 lower bound (empirical yield 0.99–0.9925; the deterministic record's thinnest low-side margin 0.9278 does not survive mismatch here); xover `met`, yield 1.0. `fs100v36` ([`20261115-172039-45b6298`](../sim/driver-matching-mismatch/records/20261115-172039-45b6298.md)) — match `met`, all four ratios yield 1.0; xover `unmet` / `check_failed`: empirical yield 0.6675 / 0.655 against 0.99 with the 180 ohm crossover control `not_detected` at 3.6 V. **Graded result for the pull-up** (record [`20261029-123112-2573ff3`](../sim/dplus-pullup-mismatch/records/20261029-123112-2573ff3.md); MOS mismatch from the PDK plus an assumed ladder-resistor spread, since the pinned PDK has no mismatch model for `res_generic_po`): `pu-tt` and `pu-binding` (ff / 100 C / 3.3 V) both `met` — `best_err_ohm` ≤ 75 and `n_in_window` ≥ 1 at yield 1.0, sample size `sufficient`, controls `detected`. **Recorded as-is, nothing relaxed:** the four failures are the campaign records' own FAIL verdicts, cited as evidence of failure; covering a row is not passing it, and the item reads `met` only once every declared row is covered by passing citations. No fleet rerun, seed, sample count, control or limit changed under #331, and the sf40v36 crossover-control question stays with #307. **What would change it:** a passing record for each failing corner, which is design work with its own issue per corner — not a citation change. **History:** #224 declared the row set and the six October receiver citations (closed 2026-10-28); #402's re-derivation replaced those six (2026-11-20) and emptied `failed_rows`; #223 was closed 2026-11-16 after decomposition into #268 and one issue per corner (#269, #271, #272, #273), all landed — the corners ran, and #331 is the citation that waited for the grader. The superseded driver records `…150101-45b6298` (preceded by `…172039-45b6298`) and `…123039-38bdad2` (lists no yield reports) are deliberately not cited. |
| 6 — Monte Carlo evidence (digital) | `not_applicable` | The ratified spec's digital-partition rows are bit-exact protocol rows, structural declarations or corner-bounded timing rows; none is statistical. [`spec/digital-rows.json`](spec/digital-rows.json) lists the 10 rows (spec sections 2 to 6) with the hash of `spec/usb2-phy.md` they were read from, and [`evidence/item-6-digital-not-applicable.json`](evidence/item-6-digital-not-applicable.json) gives each row's class and reason. Both are cited as `"6.digital"` `not_applicable` evidence (klayout-tools#2865), never `met`, and `check.py` re-hashes the markdown, so editing the spec fails the gate until the rows are re-accounted. **Excluded, with reasons in the rows file:** every row owned by the analog partition or the PLL, including the PLL output jitter (a random-process bound, so it is *not* a digital row and sits with the analog partition under #40), the 3.3 V I/O rail, and all driver, receiver and pull-up electrical rows. The squelch rows (high-speed stretch scope) and the pull-down load condition are listed there too, as rows of neither partition, with the re-homed receiver output-interface row `6-17`, whose digital consumer is already the rows `utmi-core-signal-set` and `oversampling-ratio`. |
| 7 — Post-layout verification (analog) | `unmet` / `no_evidence` | **Which leaf reports are current (checked 2026-12-29):** only the D+ pull-up's (`20261124-011843-274376a`, GDS sha256 `389fb5d9…`) was measured on the committed layout. The `differential_receiver`, `se_receiver_dp` and `se_receiver_dm` reports below were taken before commit `8b2703ab` (2026-11-22, #406) regenerated those GDS files (report → committed: `3e1055d4…` → `d5ff844d…`, `5f938312…` → `cd3a3f7a…`, `ee6f4488…` → `67abfd41…`). Their results describe superseded layouts and are **not** evidence for the committed ones; all three need re-measuring. The history of each leaf follows. The first `klt pex` report on a leaf: [`sim/diff-receiver-pex/records/20261115-051001-f76df63.md`](../sim/diff-receiver-pex/records/20261115-051001-f76df63.md) re-runs the committed differential-receiver sensitivity bench on the extracted netlist of the committed leaf layout at `tt` and at `sf_100c_3.00v` (the binding corner of the 45-point schematic record `20261020-172719-ca4a45a` it gates on), with the schematic leg verified to reproduce the committed record's values (36/36 rows, exact equality), every device body biased (`body_bias.status: "biased"` — the drawn guard rings tie every body; the comparison is not invalidated), one device-representation divergence disclosed (`model_mismatch`: the bias resistor re-expressed as generic `sky130_fd_pr__res_xhigh_po` with measured `l=139.98` where the schematic writes `res_xhigh_po_1p41 L=140`), and all 36 delta rows passing — `vth_cm2p50_v` shifts −19.4 % at the binding corner (−75.97 mV → −90.72 mV), keeping 109 mV of the ±200 mV bound. **Deliberately uncited, so the row stays `unmet` / `no_evidence`:** the partition is five leaves and the citation must cover all five; citing a subset would claim post-layout verification leaves that do not have it. Three more leaves now carry committed `klt pex` two-corner records (#403, same method): [`se-receiver-dp-pex/records/20261121-001320-3190eab.md`](../sim/se-receiver-dp-pex/records/20261121-001320-3190eab.md) and [`se-receiver-dm-pex/records/20261121-001624-3190eab.md`](../sim/se-receiver-dm-pex/records/20261121-001624-3190eab.md) (both PASS: schematic legs reproduce their 225-point resistor-set records exactly, 14/14 rows each; the crossing moves −1.1 mV at tt and +0.1 mV at the binding `ff_lh_100c_3.00v` corner, `body_bias.status: "biased"`, the `res_xhigh_po_1p41` → generic re-expression disclosed on all three resistors per leaf, and the one non-portable measurement — the internal-node `vref_v` sanity probe — dropped with the gap filed as 2AMLogic/klayout-tools#6990), and the pull-up's [`dplus-pullup-pex/records/20261121-001916-3190eab.md`](../sim/dplus-pullup-pex/records/20261121-001916-3190eab.md) — a **FAIL** record (schematic leg 52/52, but the committed layout's contacted poly heads added ~1.6–2.1 kΩ per ladder-node stub, so no trim code reached the ratified [1425, 1575] Ω window post-layout; best code 15 at 3720.78 Ω at tt, 4006.35 Ω at `fs_hl_100c_3.00v`) — **superseded 2026-11-21 by the PASS record [`dplus-pullup-pex/records/20261121-055239-432e375.md`](../sim/dplus-pullup-pex/records/20261121-055239-432e375.md)** from the #414 layout iteration: the reworked leaf (vertical ladder spine through the switch row, interleaved switch groups, two-row square li1 contacts) measures 0.2–4.3 Ω per ladder-node head stub in the extracted netlist, so tt's best code 8 lands at 1492.74 Ω and fs_hl's best code 14 at 1477.96 Ω (that GDS then failed Magic DRC review on PR #417 — `diff/tap.19`, `poly.9`, `licon.7` — so it is itself **superseded by [`dplus-pullup-pex/records/20261124-011843-274376a.md`](../sim/dplus-pullup-pex/records/20261124-011843-274376a.md)**, the same two-corner bench re-run on the DRC-repaired layout: tt best code 8 at 1492.80 Ω, fs_hl best code 14 at 1478.02 Ω, 52/52 rows passing; the 0.2–4.3 Ω stub figures above belong to the earlier extraction and were not re-tabulated) — inside the window at both corners, schematic leg 52/52, D+ off-voltage ≤ 0.8 V; spec and bench unchanged. The `differential_driver` leaf (#404) still has no citable report. Its re-measurement on the released klt 0.10.9, which carries the fix for klayout-tools#9965, is two fleet-measured records: [`sim/diff-driver-pex/records/20261221-110559-99ee65e-static.md`](../sim/diff-driver-pex/records/20261221-110559-99ee65e-static.md) (FAIL: 153/171 rows; rows 6-05 VOL and 6-08 output resistance at 5.4–8.1× their schematic values at all three corners) and [`sim/diff-driver-pex/records/20261221-113007-99ee65e-sq.md`](../sim/diff-driver-pex/records/20261221-113007-99ee65e-sq.md) (ERROR: 164/204; rise/fall 23.5–30.1 ns against 4–20 ns, cross-line ratios outside 0.9–1.1, crossover 2.13 V against 2.0 V at `fs_100c_3.60v`); each schematic leg reproduces its 45-point record exactly (171/171 and 204/204), `body_bias.status: "biased"` on both, and the `res_xhigh_po_1p41` → generic re-expression disclosed as on the receiver. The resistance network now reduces 26 of the leaf's 47 nets, but the two pad-current nets (`$22`, `$36`, 1432 graph terminals each) and the output-stage gate nets (`$16`, `$30`, 87 each; `$15`, `$29`, 141 each) exceed the default 64-terminal cap, which counts every via landing before the card-terminal grouping, so 17 nets keep the legacy series-sum star and still set the pad-referred rows: not the drawn layout. **Not citable.** Upstream owner klayout-tools#10135. Disclosed as a projection, not a measurement: with every legacy arm nulled in a single-corner probe, the graded signal-quality rows pass and VOL comes inside its bound, while output resistance still reads ~62 Ω against the 28–44 Ω bound on the graph-solved pad leads (26.93 / 27.18 Ω) alone — a layout miss a clean extraction alone can establish. On 2026-12-29 the released klt 0.10.12 was tried (#404) and produced no `klt pex` report. The driver's extraction still writes the legacy star on 13 nets, including `$22`, `$36`, `$16`, `$30`, `$15` and `$29`, with cards byte-identical to 0.10.9 ([`sim/diff-driver-pex/records/20261229-095024-49c22f8-static.md`](../sim/diff-driver-pex/records/20261229-095024-49c22f8-static.md), REFUSED: netlist only, nothing simulated; upstream owner klayout-tools#11991). All three receiver re-runs failed at batch launch (fleet vCPU / instance budget), so they added no record. What changes this row: a `differential_driver` report from a clean extraction, new reports for the three receiver leaves on their committed GDS, then one citation covering all five leaves with passing post-layout evidence (#404). |
| 7 — Post-layout verification (digital) | **`met`** | Cites the cited run of the nominal corner's latest `postlayout-verification` record under `"7.digital"` (issue #209; the manifest's `file` field names the path), produced by `flow/postlayout_verify_utmi_top.py` with the pinned klt 0.10.0 (Icarus 13.0, cocotb 2.1.0) and OpenROAD `26Q3-1510-g6cb3f2b704`. The UTMI cocotb suite re-run on the committed as-built netlist `layout/usb_utmi_top.asbuilt.v` with back-annotated post-route delays: `status: pass`, **every test passed** (`passed_count` = `test_count`), `environment.sdf.annotated: true` (corner `typ`, entries `all`). **The SDF is derived from the committed layout, not hand-written:** `klt extract` with `parasitics` set, on `layout/usb_utmi_top.gds`, wrote `layout/usb_utmi_top.spef` (byte-reproducible), and `klt sta` with BOTH clock domains declared (`clk_144` and `clk_utmi`, asynchronous groups, the same constraints as the item-5 STA) read that SPEF and wrote `layout/usb_utmi_top.sdf` (`annotation_complete: true`; every design net annotated, `spef_annotation.design_nets_annotated` = `design_nets_total` in the record). The SDF names every register of both domains — in the record's `clock_domain_coverage`, each domain's `annotated_registers` equals its `registers`, and the only `unannotated_instances` are the `sky130_fd_sc_hd__conb_1` tie cells, which carry no timing arc; this layout instantiates no antenna diode — counted mechanically from the netlist and the SDF text and re-derived by the flow lint. **What the grader itself verifies:** `status`, the four counts against the per-test records, and `environment.sdf.annotated is True` (the post-layout test for item 7: an unannotated run is `not_post_layout`, and the negative control in [`tests/`](tests/) renders exactly that when the annotation block is removed); the manifest pin against the report's recorded `provenance.input.content_hash` — the design-sources digest, **not the report file's sha256**, which grades `stale_evidence` — and the kind (`functional-verification`; a `klt sta` report is `wrong_kind`). It reports `input_verified: null`: it opens none of the files behind the report. **What `check.py` adds, grader-free:** `check_item7_digital` re-hashes the whole chain and binds it to the committed layout — the netlist the report simulated must hash to the committed as-built netlist, the SDF it annotated to the committed `layout/usb_utmi_top.sdf` (`provenance.sdf_sha256` = `environment.sdf.file.sha256` = the `klt sta` envelope's `sdf.content_hash`), that SDF's SPEF to the committed `layout/usb_utmi_top.spef` and the session's DEF to the committed routed DEF, the SPEF's extraction to the committed GDS, and all three layout inputs to the hashes the latest `physical` record of the layout-of-record corner (`ss_n40C_1v60`) wrote — so a re-run of the physical flow fails item 7 until the post-layout regression is re-run, and so does a one-byte change to any of the five files (negative controls in [`tests/`](tests/)). **Disclosed, not omitted — what the cited run does not cover:** (1) **Two white-box tests are not in the cited run.** `test_control_input_synchronizer_depth_is_two` and `test_txvalid_lags_dataout_by_the_skew_guard_flop` measure CDC synchronizer depth by reading RTL-internal registers by name (`dut.term_select_144`, `dut.txvalid_144`, …); synthesis and P&R rename those nets, so on the as-built netlist they raise `AttributeError` before asserting anything. The driver measures the exclusions by running the **full suite** under the same SDF and commits the result as `functional-verification-full-suite-report.json` — every other test passed, the same two failed with `AttributeError` — and the cited run must be exactly the full suite minus those two; the driver and the flow lint both refuse anything else (a new test is cited by default; a declared white-box test that passes or fails differently stops the run). The CDC *structure* those two tests pin is an RTL property verified pre-layout, not re-verified post-layout. (2) **The crossing's function is exercised, its setup/hold is not:** every loopback, TX-only and RX-only test drives bytes through both clock domains and the Gray-coded FIFO under annotated delays, but Icarus applies no SDF `TIMINGCHECK` — those blocks are dropped and counted (`environment.sdf.dropped.timingcheck`) — so setup/hold/recovery limits are never checked in simulation; the timing evidence remains the `klt sta` runs. (3) **Zero-delay `INTERCONNECT` entries Icarus cannot insert were dropped** by class (`environment.sdf.dropped`: `zero_delay_alias_port_interconnect`, `zero_delay_bus_port_source_interconnect`, `zero_delay_internal_bus_net_interconnect`); each modelled no delay at any corner, so no delay was lost (`partial: true`). (4) **One corner:** the delays are `tt_025C_1v80`, the SDF delay corner decision record 0017 keeps, derived from the committed layout of record; no PVT extremum is simulated. (5) Both domains have a synthesized clock tree (the P&R request declares `clk_144` and `clk_utmi`, #557); the delays annotated on each tree are this one corner's, and the simulation checks no skew or insertion limit on either. (6) The SDF carries OpenSTA's `(DATE …)` stamp, so it is not byte-reproducible; the committed file is the one the cited run annotated, bound by the three hashes above. `met` says the real top's post-route netlist reproduces the suite's port-observable behaviour under nominal-corner post-route delays — nothing about the other five corners, about timing closure (item 5 digital stays uncited), or about the analog partition (item 7 analog reads as its row says). The stub's post-layout records stay uncited (`anchors_design_claim: false`). [Driver and record convention](../flow/README.md#post-layout-verification-of-the-real-top-flowpostlayout_verify_utmi_topy-issue-209) |
| 8 — Characterization report (both) | **`met`** | Cites [`evidence/characterization-report.json`](evidence/characterization-report.json) — a hand-rolled `kind: generic` envelope (the one item this wrapper shape is allowed to satisfy) wrapping the committed, current [`docs/characterization.md`](../docs/characterization.md), with the envelope's `provenance.input.content_hash` pinning that file (sha256 `3604f947…`) and the manifest citing the same pin. Both partition rows read from the one bare `"8"` key (the doc's mixed-signal guidance: one citation, both partitions' rows). **Disclosed, not omitted:** the characterization report's own headline (as read 2026-12-24) is that eleven of the 14 full-speed requirement rows hold a committed PASS record at schematic level (for §6-16 the analog side alone, for §6-17 the skew window alone). A separate post-layout record meets the §6-14 trim criterion at two corners. The other three full-speed requirements read `NO EVIDENCE`. The two squelch rows and the host-side load condition are outside the graded set. The envelope asserts the item 8 *artifact* exists, is committed and current — it does **not** assert that any spec row is characterized, measured, or passing. |
| 9 — Testbenches shipped (both) | **`met`** | Cites [`evidence/item-9-testbenches.json`](evidence/item-9-testbenches.json), an artifact-anchored generic envelope (`t1_item: 9`) pinning [`inventory/item-9-testbenches.json`](inventory/item-9-testbenches.json): every suite in `verification/` (the cocotb suites with their `klt functional-verification` requests, plus the pytest protocol model) and every analog testbench under `sim/*/testbench/`, each with the cold-start invocation from [`verification/README.md`](../verification/README.md) or [`sim/README.md`](../sim/README.md) and the pinned PDK revision ([`sim/pdk-pins.json`](../sim/pdk-pins.json), a hashed member of the inventory). **Disclosed, not omitted:** this asserts the testbenches are committed, inventoried and current — it does **not** assert that any of them passes; the pass/fail record is the CI `check-ci` job and the `sim/` records. The grader re-hashes the inventory only; `check.py` re-hashes every listed file and fails if a `verification/test_*.py`, `verification/request-*.json` or `sim/*/testbench/` file is not listed. |
| 10 — Repo hygiene (both) | **`met`** | Cites [`evidence/item-10-hygiene.json`](evidence/item-10-hygiene.json), an artifact-anchored generic envelope (`t1_item: 10`) pinning [`inventory/item-10-hygiene.json`](inventory/item-10-hygiene.json): `README.md` (block statement, spec table, reproduction), the Apache-2.0 `LICENSE`, `.github/workflows/ci.yml`, and the CI commands that keep the harness and evidence formats valid (`npm run check:ci`, `npm run lint`, `python3 signoff/check.py`). Each command's members are its entry point and pin record (`.github/scripts/lint.sh`, `scripts/check-ci.sh`, `package.json`, `signoff/toolchain.json`), plus the sim-side lint source (`sim/check_records.py`, `sim/harness/append_only.py`), whose forced re-read caught the shared-module move in `f1fd9f22`. The gate's own source (`signoff/check.py`) and `flow/check_records.py` are deliberately **not** members (operator ruling 2026-12-06 on [#526](https://github.com/2AMLogic/sky130-usb2-phy/issues/526), option a): across the item-10 re-pins of 2026-10-17 to 2026-12-04 the two moved 16 and 9 times, 9 and 4 of those as the only change (counted 2026-12-07 with `git log --no-merges`), each owing a `--regen` under the pinned grader. The same disclosure as item 9 applies: it attests the artifacts exist and are current, not that CI is green. Because the README and the workflow are inventoried, editing either needs `python3 signoff/check.py --regen`; editing `signoff/check.py` or `flow/check_records.py` no longer does — CI still runs both lints and the gate on every PR, and `--pins-only` still re-hashes the nine remaining members. |
| 11 — Power delivery, structural (analog) | **`met`** | Each leaf cites its latest `erc-supply-report.json` alongside the curated `lvs-curated-report.json` used for item 4 (`members_covered: 5/5`, every citation `met`, `input_verified: true`, `substrate_continuity: {checked: true, by_assertion: false}` under klt 0.10.0, issue #591). `run_checks_common.py` invokes `klt erc` with `--deck sky130 --pdk sky130` (`sky130` deck content hash `sha256:325e3e3961a67f0ea98be5aa5157fff686d63cad5943c2c18bcc8ac5d0f2f1fc`, `released: true`), leaving each leaf's committed GDS and `erc-supply-spec.json` unchanged (no `ties[].isolation_boxes` is declared or justified: `dnwell` `64/18` has 0 shapes on all five leaves, and `nwell` `64/20` forms one merged well polygon per leaf, so every leaf resolves cleanly into native p-substrate `vsubs` tied via `psub_vss` and one drawn n-well tied via `nwell_vdd`/`nwell_vpu`, with `erc.supply_short.substrate` in `erc_coverage.checked`, 0 ERC findings, 1 island per supply, and `layers_in_stream_without_declaration: []`). **Curated LVS vs `power_connectivity`:** each paired `lvs-curated-report.json` matches with `net_correspondence` pairing both supply pins (`VDD`/`VSS`, or `VPU`/`VSS` for `dplus_pullup`), while its separate `power_connectivity.status` remains `unchecked` (subckt-call SPICE references carry their own supply pins in the ordinary compare; `power_connectivity` targets signal-only gate-level Verilog). **Records re-minted 2026-12-25 (#965, operator ruling option a):** each leaf's `erc-supply-spec.json` dropped from its `_comment` the standalone `klt erc` example, which omitted `--deck sky130` and so read clean while skipping the substrate check, for a pointer to that README section; the parsed specs are unchanged with `_comment` excluded. Against the `20261213` records the cited ones replace, the curated DRC and both curated LVS reports are byte-identical and each ERC report differs only in `provenance.spec.content_hash`. Each leaf's two older standing tips of its forked chain (#438) are superseded by further records of the same re-run. **Driver negative control:** on the same `differential_driver.gds` (`sha256:14f907e4…`), `erc-supply-spec.json` (`sha256:5e217674…`) and klt 0.10.0, removing `--deck sky130` (or passing `--deck asap7`) keeps `VDD=1`/`VSS=1` and 0 ERC findings but omits `erc.supply_short.substrate`, reports `substrate_isolation_undecidable`, and grades `11.analog` as `unmet / substrate_isolation_undecidable` (pinned in `signoff/tests/test_check.py`). `check_native_citations` re-hashes each leaf's GDS, LVS reference netlist, and `erc-supply-spec.json`. [Per-leaf isolation table and controls](../layout/analog/README.md#substrate-isolation-by-leaf-item-11) · [Graded pairs](signoff-report.json) · [LVS repair #406](https://github.com/2AMLogic/sky130-usb2-phy/issues/406) |
| 11 — Power delivery, structural (digital) | **`met`** | Cites, as one compound `"11.digital"` entry: `layout/erc-supply-report-usb_utmi_top.json` (`klt erc`, spec `layout/erc-supply-spec-usb_utmi_top.json`, `erc_status: clean`, 0 findings; written with `--omit-antenna-tables` under klt 0.10.12 since issue #954, so `gates[]` keeps one exempt row and `antenna_summary.gates` counts all 3,395 gates), the same LVS report as `4.digital`, and `…/place-and-route-report.json` (`power.pdn: true`, `tapcell_master: sky130_fd_sc_hd__tapvpwrvgnd_1`, straps on met1/met4/met5). **Disclosed:** the ERC envelope's own top-level `status` is `clean_partial`, from antenna-rule coverage (`missing_antenna_limit` skips, counted in the envelope's `coverage.skipped` and echoed in the report's `coverage_qualification`) rather than a supply finding; no gate violates the ratio check, the VPWR tie-cell gate that read `violate` before (klayout-tools#9453) being exempt as a gate on a supply net under klt 0.10.11 and later, so the pre-#954 report's `violations` is gone; item 11 grades the three supply rules only (`signoff.md`, "Item 11 does not grade the ERC envelope's own `status`"). `check_digital_native` re-hashes the GDS (ERC), the extracted netlist and as-built netlist (LVS) and the P&R input netlist, and requires 4 and 11 to cite one LVS report. |

**What is uncited, read off the manifest and not off this prose.** The keys
of `.evidence` in `signoff/block-manifest.json` (2026-12-08) are
`1.analog`, `1.digital`, `2.analog`, `2.digital`, `3.analog`, `4.analog`,
`3.digital`, `4.digital`, `5.analog`, `6.analog`, `6.digital`, `8`, `9`, `10`, `11.analog`, `11.digital`, `7.digital` — so 2 of
the 22 rows carry no citation at all, in two groups:

- **The digital half of item 5** — uncited because the real top's timing is not item-5 eligible (row above): `item_5_eligible` is false at every corner, on the 36 unconstrained I/O endpoints alone: since decision record 0017 (#902) the six standing records time the one committed layout, which passes setup and hold at all six.
- **The analog half of item 7** — not citable for the partition: of the five
  leaves only the D+ pull-up has a passing `klt pex` report on its committed
  GDS. The three receiver reports predate their current layouts and the
  driver has none that passes (see the item 7 row). (The digital half is
  cited since #209; see the row above.)

An uncited row is the honest machine-readable statement — *no check backs
this claim* — which is what `klt signoff` renders, with a `reason`, instead
of guessing. **Uncited is not the only route to `unmet`:** items 5 and
6 (analog) are *cited and still `unmet`* — on declared gaps, with every
cited row backed by a passing limit-carrying envelope (item 5, since #458),
and on four failing corner yield reports (item 6, since #331). Read each row's `reason` rather than
inferring one from this list.

**17 of 22 is a different number from the #29 hand-read's "1/10 pass (1 N/A)", and
both are honest reads of different questions.** The hand-read asked "does
this repo contain the artifact the item describes?" — and for item 9 it
does. The manifest asks "is there a passing, fresh, machine-readable
envelope of the kind this item accepts?" — and the second question is the one
a downstream consumer (or the fleet roll-up) can actually verify without
taking this repo's word for it. Where this README and `signoff-report.json`
disagree, the report wins and this prose is the thing that is wrong.

## What the grader cannot check

For item 1, klt verifies the bound input set at grading time. The
grader-free check also hashes the inventory and every source and derived
file, verifies the producer's recorded hashes and checks the combined hash
against the manifest pin. The PDK-dependent commands run when producing
the attestations. For item 2 (digital), likewise: klt re-hashes the bound
set (the stream and the declared flow inputs) and grades the regeneration
claim against the set digest; `check_item2_digital` is the grader-free form
of that re-hash, and adds two bindings the grader cannot make. For the
hand-written envelopes, `check.py` re-hashes `docs/characterization.md`
(item 8) and every file inventoried for items 2 (analog), 9 and 10.
[Negative controls](tests/)

- **The item 2 digital attestation's own bindings (closed).** The grader
  echoes `regeneration.generator` verbatim and never runs it, and it knows
  nothing of this repo's flow records. `check_item2_digital` requires the
  generator string to name a bound input (the netlist and the P&R request, in
  its trailing shell comment) and to be the one committed command, and
  requires the bound stream to be the one the latest `physical` record of the
  layout-of-record corner (`ss_n40C_1v60`) wrote, so a re-run that replaced
  `layout/usb_utmi_top.gds` fails the gate until the stream is re-attested
  from a fresh regeneration. The driver's source is **not** bound (#964): an
  edit to `flow/run_physical_utmi_top.py` no longer forces a re-run, so one
  that breaks a real run surfaces at the next re-mint, not at this gate.
  Negative controls in [`tests/`](tests/): a one-byte change to the GDS, the
  netlist or the P&R request each fails the gate naming the member; a dropped
  claim, a claim naming no bound input or another command, a moved manifest
  pin, a moved inventory and a newer record each fail too, and under the
  pinned grader an edited request grades the digital row alone
  `stale_evidence`.

- **Native-citation re-hashing (closed).** `check_native_citations` re-hashes
  the *input artifacts* behind the native `klt drc`/`lvs`/`erc` envelopes cited
  for items 3, 4 and 11 -- each leaf GDS (all three kinds), each LVS reference
  netlist, and each ERC `erc-supply-spec.json` -- against the hashes the
  envelope recorded, and requires every leaf to be cited once, from its latest
  `records/` entry. `klt` through 0.8.0 does not do this itself (upstream:
  klayout-tools#2196). Negative controls in [`tests/`](tests/): a one-byte GDS
  change, an edited reference netlist, or an edited `erc-supply-spec.json`
  fails the gate.
- **Store-pinned yield reports (closed).** For the ten driver and D+ pull-up
  reports (item 6) the grader reads the verdict from the committed file and
  takes the pin from the committed store manifest's recorded sha256 of the
  samples entry; it re-hashes neither the report nor the samples, and
  reports `input_verified: null` for them. `check_item6_analog` re-hashes
  each committed report against its store manifest's recorded sha256, so a
  hand-edited verdict cannot pose as the stored one — and `--regen` resolves
  the pin through the same `item6_yield_pin`, so an edited report (or a
  citation whose samples entry does not resolve) pins nothing: its stale pin
  is left as written for the gate to fail on, instead of being silently
  re-pinned from the store. Negative controls in [`tests/`](tests/): a
  flipped `status` in a committed report fails the gate before and after
  `--regen`, with its pin untouched; a stale pin on an intact citation is
  repaired by `--regen`.
- **Store-pinned corner reports (closed).** For the six item 5 reports the
  grader reads both the verdict and the pin from the committed file — the
  pin is the report's recorded `provenance.input.content_hash`, its
  netlist's sha256, not the report file's own — and ignores the store
  keys (`artifact_manifest` / `artifact_member`), which are `check.py`'s to
  enforce: `check_item5_analog` re-hashes each committed report against its
  store manifest's recorded sha256 before comparing the pin, so a
  hand-edited verdict cannot pose as the stored one, and `--regen` resolves
  the pin through the same `item5_corner_pin`, so a citation whose store
  entry does not resolve keeps its stale pin and fails the gate instead of
  being silently re-pinned. Negative controls in [`tests/`](tests/): a
  nonexistent store member, a one-byte edit to a committed report, and a
  stale pin each fail the gate; `--regen` repairs only the last.
- **The item 7 digital chain (closed).** For the cited `klt
  functional-verification` report the grader reads `status`, the counts and
  `environment.sdf.annotated` and compares the manifest pin to the report's
  recorded design-sources digest; it reports `input_verified: null` because
  it opens none of the files behind the report.
  `check_item7_digital` re-hashes them: the simulated netlist, the annotated
  SDF, the SPEF it was written from, and the DEF and GDS the two sessions
  consumed, each against the hash a committed envelope recorded, and binds
  all three layout inputs to the latest `physical` record of the
  layout-of-record corner (`ss_n40C_1v60`). Negative controls in [`tests/`](tests/): a one-byte change to any
  of the five files fails the gate naming it; an unannotated or failing
  report, a pin set to the report file's own sha256, a report that is not
  the latest record's cited run, and an edited envelope each fail; and under
  the pinned grader the unannotated report grades `not_post_layout`.
- **The grading build's identity.** `check.py` hard-fails unless the `klt`
  on PATH is the pinned *released registry wheel* (`git_tag v0.10.0`,
  `is_release: true`), because same-version git snapshots have been
  observed to grade differently (klayout-tools#2216). This is why the CI
  job `pip install`s the pin instead of trusting whatever `klt` a runner
  has. A rejected grader stops the gate before any pin is refreshed or any
  grading runs (see [How to re-run the grading](#how-to-re-run-the-grading)).

## Refresh the item 1 attestations

Run from the repo root with the pinned klt on `PATH`, xschem installed and
`PDK_ROOT` pointing to the pinned sky130A installation. Use the wheel setup
in [How to re-run the grading](#how-to-re-run-the-grading).

The digital inventory runs `klt synthesize --check`. Its report names the
original output under the ignored `flow/build/` directory. In a clean checkout,
link the committed gate-level netlist at that path so klt checks its bytes
against the report's `netlist_sha256`. If a synthesis run is present, check
that its output matches the committed copy.

```bash
set -e
report=$(jq -r '.derived[0].check.argv[-1]' signoff/inventory/item-1-digital-sources.json)
run_netlist=$(jq -r '.netlist_path.path' "$report")
netlist=design/netlist/usb_utmi_top.v
if [ -e "$run_netlist" ]; then
    cmp "$netlist" "$run_netlist"
else
    mkdir -p "$(dirname "$run_netlist")"
    ln -s "$PWD/$netlist" "$run_netlist"
fi
for partition in analog digital; do
    file="item-1-${partition}-sources.json"
    klt signoff --attest 1 --inventory "signoff/inventory/$file" -o "signoff/evidence/$file"
done
```

Copy each producer's printed `content_hash` into the matching `1.analog` or
`1.digital` manifest entry. It binds the inventory and every source and
derived file. Run `python3 signoff/check.py --regen` and then
`python3 signoff/check.py` using the same pinned klt.

## Refresh the item 2 digital attestation

Run from the repo root with the pinned klt on `PATH` (wheel setup in
[How to re-run the grading](#how-to-re-run-the-grading)). `--regen` never
rewrites this envelope: like item 1's, it is klt's record of checks that
ran, so it is refreshed by re-attesting — and because it carries a
regeneration claim, by first re-running the generator it names (step 1
needs `openroad` on `PATH` and a `sky130A` PDK; about four minutes on one
core; it writes only gitignored `flow/build/` scratch).

```bash
set -e
# The trailing comment is part of the claim (check.py, ITEM2_DIGITAL_GENERATOR).
command="PDK=sky130A python3 flow/run_physical_utmi_top.py --corners ss_n40C_1v60 --no-record  # reads design/netlist/usb_utmi_top.v flow/request-par-usb_utmi_top.json"
inv=signoff/inventory/item-2-digital-layout.json
env=signoff/evidence/item-2-digital-layout.json
inputs="design/netlist/usb_utmi_top.v flow/request-par-usb_utmi_top.json"
# 1. Re-run the generator; the stream it wrote must be the committed one, or
#    the layout changed and goes through flow/run_physical_utmi_top.py's own
#    records first -- a differing stream is a new layout, never a re-pin.
eval "$command"
cmp flow/build/utmi-top-physical/ss_n40C_1v60/.klt/place-and-route/usb_utmi_top.gds layout/usb_utmi_top.gds
# 2. The claim's hash is the set digest of the stream and the declared inputs
#    (the --attest 2 contract when inputs are declared): the sha256sum lines
#    in path order, hashed.
digest="sha256:$(sha256sum layout/usb_utmi_top.gds $inputs | LC_ALL=C sort -k2 | sha256sum | cut -d' ' -f1)"
# 3. Re-attest from the stream, then copy the digest into the manifest's
#    "2.digital" entry if it moved (an input or the stream changed).
klt signoff --attest 2 --input layout/usb_utmi_top.gds --inventory "$inv" \
    --generator "$command" --regenerated-hash "$digest" -o "$env"
jq '.evidence["2.digital"].content_hash' signoff/block-manifest.json
python3 signoff/check.py --regen && python3 signoff/check.py
```

Step 2 lists exactly the inventory's `inputs`, so a path added there or
removed from it must be mirrored in `$inputs`; `check_item2_digital` fails a
manifest pin that is not the set digest of the bound members. The envelope's
description (the inventory's, carried verbatim) records the re-run it rests
on: update it when the re-run's toolchain or result changes, which moves the
inventory hash and with it the envelope — the attestation re-reads it.

## How to re-run the grading

`klt signoff --manifest` is PDK-free — it grades committed JSON envelopes,
it does not run the gates — so grading runs anywhere. Provision the pinned
wheel in a **throwaway venv**, not host-wide: shared/fleet workers forbid
host-wide installs, and `uv venv` ships no `pip`, so `python -m pip` fails
inside it — install via `uv pip --python`. Read the version from
`signoff/toolchain.json` so this recipe survives every future re-pin. Two
rules make the *same* `PATH` serve both the grading gate and every leg of
`npm run check:all` (issue #338), and a third covers the hosts those two
cannot (issue #349):

- **Put only a `klt` symlink on `PATH` — never the venv's `bin/`.**
  `check.py` resolves the grader through `shutil.which("klt")`, so the
  pinned grader must resolve first on `PATH` — skipping the venv
  entirely fails leg 2's grader-identity check. But the pytest legs of
  `check:all` (`signoff/tests`, the lint self-tests, and leg 4's model
  test at `scripts/check-ci.sh:12`) also run under the
  `python3` that the *same* `PATH` selects, and prepending the venv's
  `bin/` puts the venv's `python3` first. A venv provisioned for grading
  alone would carry no pytest and fail at the first pytest leg, leg 1's
  lint self-tests, reporting `pytest is not installed -- the lint's own
  self-tests cannot run.` (leg 1 probes with `python3 -c "import pytest"`
  and discards its stderr, so the interpreter's own `No module named
  pytest` is not what surfaces there; that text is leg 3's form) — but
  the `[functional-verification]` extra this recipe installs pulls pytest
  in transitively (cocotb depends on it), so the venv-bin form happens to
  run those legs today. The wrapper directory is still the form to use,
  on grounds that survive measurement: it does not rest on a transitive
  *test* dependency of cocotb, which the grader makes no promise to
  keep, and it leaves `python3` as the host interpreter the rest of the
  repo's tooling assumes — whose pytest is already a hard requirement of
  every pytest leg: leg 1 (`.github/scripts/lint.sh` fails closed without
  it), leg 3 (`python3 -m pytest signoff/tests`) and leg 4's first layer
  (`scripts/check-ci.sh:12`). That hard
  requirement is also this form's boundary: on a host whose `python3`
  carries no pytest, the wrapper form cannot complete those three
  pytest legs, and extending the wrapper directory with a symlink to
  the venv's `python3` does **not** rescue it — CPython resolves the
  symlink chain down to the base interpreter before searching for
  `pyvenv.cfg`, so the venv never activates (`sys.prefix` resolves to
  the base install and `import pytest` fails even with pytest installed
  in the venv; measured 2026-11-16, issue #349). On such a host use the
  venv-bin form below.
- **Install the `[functional-verification]` extra into that venv.** Leg 4
  (`scripts/check-ci.sh`) drives the cocotb testbenches through the same
  `klt` the `PATH` selects, and `klt functional-verification` imports
  cocotb **inside `klt`'s own environment**. CI's `check-ci` job installs
  the same extra with `uv tool install` (`docs/environment-setup.md` §3).
  The pinned grader still uses the same registry wheel and `git_tag`,
  with `is_release` true.
- **No pytest in the host `python3`? Run `check:all` with the venv's
  `bin/` first.** Legs 1, 3 and leg 4's first layer (`scripts/check-ci.sh:12`)
  of `check:all` need pytest in whichever
  interpreter `PATH` selects — under the wrapper form that is the host
  `python3`, which a shared worker may not carry (fleet workers have
  drifted apart: some have pytest 9.1.1 in the user site, some have
  none at all, and worker rules forbid installing into either; issue
  #349). The measured form for such a host: install pytest into the
  same grader venv — `uv pip install --python <venv>/bin/python pytest`,
  **explicitly**, so the legs do not rest on the extra's
  transitive cocotb dependency, which the grader makes no promise to
  keep — then prepend the venv's `bin/` for the `check:all` run. The
  venv's own `python3` activates its venv normally (a real venv
  interpreter finds the `pyvenv.cfg` beside it, unlike the wrapper
  symlink measured above), so pytest resolves; being a venv interpreter
  it also ignores user site-packages (`site.ENABLE_USER_SITE` is
  `False`), so the run cannot be silently rescued by whatever the host
  happens to carry. Leg 2's grader-identity check is untouched: the
  `klt` that `PATH` selects is the same pinned wheel from the same
  venv. This is the one documented exception to the first rule — and
  neither form modifies the shared tool: `~/.local/bin/klt` (deliberately
  a git snapshot, `is_release` false) is only ever *shadowed* for the
  duration of a run, never overwritten.

```bash
VER=$(python3 -c 'import json;print(json.load(open("signoff/toolchain.json"))["klt"]["package_version"])')
uv venv /tmp/signoff-grader
uv pip install --python /tmp/signoff-grader/bin/python "klayout-tools[functional-verification]==$VER"
uv pip install --python /tmp/signoff-grader/bin/python pytest    # explicit: pytest legs (1, 3, 4's layer 1) must not rest on cocotb's transitive dep
mkdir -p /tmp/signoff-grader-bin && ln -sfn /tmp/signoff-grader/bin/klt /tmp/signoff-grader-bin/klt
PATH="/tmp/signoff-grader-bin:$PATH" python3 signoff/check.py            # the gate: re-grade + drift check
PATH="/tmp/signoff-grader-bin:$PATH" python3 signoff/check.py --regen    # refresh pins + rewrite the report
# exactly one of the next two lines — the PATHs are alternatives, not sequential:
PATH="/tmp/signoff-grader-bin:$PATH" npm run check:all                   # host python3 has pytest
PATH="/tmp/signoff-grader/bin:$PATH" npm run check:all                   # host python3 has NO pytest: venv-bin form (issue #349)
```

So `npm run check:all` needs exactly this from `PATH`: the pinned grader
`klt` resolving first, a `python3` **with pytest** resolving for
`python3`, and `iverilog` for the cocotb leg — then all four legs run
and the chain exits 0 on a clean tree, with no host-wide install anywhere
(verified on a fleet worker, 2026-11-16, main @ `80e896f`). Under the
wrapper form the `python3` is the host's, so pytest must already be
there; on a host whose `python3` has no pytest, the venv-bin form above
is the supported alternative — the venv interpreter carries the explicit
pytest install and ignores user site-packages, so it works precisely
where the wrapper form cannot (measured end to end on a fleet worker,
2026-11-16, issue #349).

**Recognise a *wrong* grader before believing any output.** The checker
stops at a rejected grader (issue #545): with a non-pinned `klt` on `PATH`,
`python3 signoff/check.py` prints the identity FAIL, exits 1, and neither
runs `klt signoff` nor compares the report against the wrong grader's
output. `--regen` stops the same way, *before* refreshing a pin or writing
`signoff-report.json`, so a rejected grader can neither overwrite the
report of record nor re-hash a stale inventory. Until #545 the gate fell
through instead: the default run printed a second FAIL,
`signoff/signoff-report.json no longer matches what the current tree grades
to`, that read exactly like evidence rot on a clean tree, and `--regen` wrote
the report regardless of the pin verdict — a same-version git snapshot is
known to grade differently from the registry wheel
([klayout-tools#2216](https://github.com/2AMLogic/klayout-tools/issues/2216)).
To look at the evidence under a rejected grader, use
`python3 signoff/check.py --pins-only`, which needs no `klt`. Two ways to
get a confidently-wrong result remain, and the checker's own FAIL text warns
about neither of them:

- **`uvx --from "klayout-tools==$VER" klt …` alone does not satisfy the
  gate.** The checker resolves the grader through `PATH` only —
  `shutil.which("klt")` and the `klt version --format json` subprocess inside
  `check_toolchain_pin()` — so a one-shot `uvx` wrapper satisfies only the
  single command it wraps, while `check.py` still sees whatever `klt` is on
  `PATH`. What is load-bearing versus `uvx` is the pinned `klt` resolving
  first on `PATH` for every command the chain runs; the wrapper dir is
  simply the form this recipe uses to arrange that.
- **Never install over the shared fleet tool.** On a shared worker,
  `~/.local/bin/klt` is deliberately a git snapshot (`is_release false`) that
  other fleet sweeps depend on; host-wide installs are forbidden by worker
  policy. The `pip install klayout-tools==…` line that the gate's own FAIL
  message prints (`check_toolchain_pin()` and the `klt`-not-on-`PATH` branch
  of `main()`) is **not** the instruction to follow on a shared worker —
  provision the throwaway venv above instead.

**Where the pin lives: `signoff/toolchain.json`, and nowhere else.** A
re-pin edits `klt.package_version`, `klt.release.git_tag` and the file's note,
then regenerates. `check_toolchain_pin()` reads the version and tag from that
file and holds the `klt` on `PATH` to them, as a release build. The `signoff`
CI job's install step builds its pip requirement from the same
`klt.package_version` (issue #815), fails before pip runs when the pin is
missing or malformed, and hands the wheel it installs to
`klt version --format json` and to the gate's release-identity check.

The re-hash half of the gate needs no grader at all: `--pins-only` runs the
ten stdlib re-hash checks with no `klt` on PATH — the cheap
"did I just stale a pin?" check to run before opening a PR (this is the
pre-PR instruction in `CLAUDE.md`). It cannot be combined with `--regen` —
the checker rejects that pair outright, because one runs without the pinned
grader and the other rewrites the report with it. On failure it names the
stale member and prints the refresh recipe above; only the `--regen` refresh
itself needs the pinned wheel:

```bash
python3 signoff/check.py --pins-only   # re-hash checks only, grader-free
```

CI (`signoff` job in `.github/workflows/ci.yml`) runs the gate on every PR
and push and requires the committed `signoff-report.json` to match what the
current tree grades to — so a citation whose underlying artifact has since
changed (today: `docs/characterization.md`) fails CI instead of silently
rotting. The fix is always the same one-liner — `python3 signoff/check.py
--regen` — **after** re-reading what changed and updating the envelope's
summary and this README's disclosed verdict if the content moved; the prose
and the report are one artifact, not two. The one exception is the
wrong-grader case above: a drift FAIL that arrives *together with* the
grader-identity FAIL is not drift at all, and `--regen` is forbidden until
the pinned venv is on `PATH` and the identity check passes.
