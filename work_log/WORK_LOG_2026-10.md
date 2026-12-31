# Work Log Archive — 2026-10

Sections moved byte-for-byte from [WORK_LOG.md](../WORK_LOG.md) by `loom-daemon work-docs archive`.

### 2026-10-31

- **PR #247**: Bump Repo Skills 0.24.7 -> 0.25.1

### 2026-10-30

- **PR #243**: sim: record D+ pull-up mismatch Monte Carlo; declare driver matching/crossover campaign

### 2026-10-29

- **PR #241**: refactor: share se_receiver dm/dp layout generator
- **Issue #240** (closed): Consolidate se_receiver_dm/dp gen.py: 302-line near-duplicate generators
- **PR #239**: refactor: share analog leaf generator helpers in gen_common.py
- **Issue #238** (closed): Consolidate copy-pasted helpers across five analog layout gen.py files

### 2026-10-28

- **PR #237**: docs: scope netlist byte-identity claims to one host
- **Issue #236** (closed): Committed design/netlist/*.spice do not regenerate byte-identically on all hosts (xschem line wrapping)
- **PR #235**: refactor: export netlists via klt netlist --block instead of raw xschem call
- **Issue #232** (closed): Replace raw xschem call in design/export_netlist.sh with klt netlist --block
- **PR #230**: feat: attest analog design sources as 1.analog with klt-based netlist freshness check
- **Issue #219** (closed): T1 item 1 (design sources, analog partition): attest the five analog leaf schematics + netlists and cite them as 1.analog
- **PR #227**: feat(layout): add sky130 dplus_pullup layout with DRC/LVS/ERC evidence
- **Issue #222** (closed): T1 items 2-4, 11 (analog layout): lay out the dplus_pullup leaf with DRC, LVS and ERC supply evidence
- **PR #228**: feat: add sky130 se_receiver_dp and se_receiver_dm analog layouts with check records
- **Issue #221** (closed): T1 items 2-4, 11 (analog layout): lay out the se_receiver_dp and se_receiver_dm leaves with DRC, LVS and ERC supply evidence
- **PR #229**: feat: declare analog statistical rows and cite receiver yield reports under item 6
- **Issue #224** (closed): T1 item 6 (Monte Carlo, analog): declare the analog statistical row set and cite the committed klt yield reports as 6.analog
- **PR #225**: docs: rewrite characterization per-row table from committed sim records and re-pin item 8
- **Issue #218** (closed): T1 item 8 (characterization report): docs/characterization.md is stale — it reports zero evidenced §6 rows while 45/225-point analog records pass; refresh and re-pin
- **PR #226**: feat: add differential_driver analog layout generator and DRC/ERC-clean GDS

### 2026-10-27

- **PR #214**: chore: bump pinned klayout-tools to 0.8.0 in flow defaults and docs
- **Issue #213** (closed): Bump klayout-tools pin 0.7.0 → 0.8.0
- **PR #211**: feat(signoff): bind not_applicable statement for T1 item 6 digital, re-pin klt 0.8.0
- **Issue #208** (closed): T1 item 6 (Monte Carlo, digital partition): bound not_applicable statement for the UTMI digital rows
- **PR #210**: feat(signoff): cite T1 item 1 digital via klt attest envelope
- **Issue #206** (closed): T1 item 1 (design sources, digital partition): attest and cite the ready UTMI source inventory as 1.digital

### 2026-10-24

- **PR #203**: refactor: share cocotb Monitor base and RxMonitor across verification suites
- **Issue #200** (closed): Consolidate duplicated cocotb monitor classes in verification tests
- **PR #202**: refactor: share record-header, hash and JSON helpers across sim harness
- **Issue #201** (closed): Consolidate duplicated record-header lint and hash helpers in sim/harness
- **PR #198**: feat: store Monte Carlo mismatch evidence in the artifact store

### 2026-10-23

- **PR #197**: feat: store mismatch campaign evidence in the artifact store
- **Issue #195** (closed): Rewire sim/run_mismatch.py Monte Carlo campaigns to the artifact store
- **PR #194**: feat: store new sim evidence in the artifact store with manifest-based records

### 2026-10-22

- **PR #189**: docs: remove stale harness sharing analysis
- **Issue #174** (closed): Remove sim/harness/SHARING.md: closed #119 analysis with drifted line counts and citations
- **PR #176**: sim: mismatch Monte Carlo evidence for the receiver sensitivity and threshold rows
- **Issue #166** (closed): T1 item 6 (analog): Monte Carlo mismatch evidence for the receiver sensitivity and threshold rows, and correct the "no statistical row" statement
- **PR #184**: flow: re-qualify digital flow records under open_pdks f6eeac7
- **PR #172**: feat(layout): sky130 differential_receiver layout with DRC/LVS/ERC evidence and analog record lint
- **PR #177**: test(sim): re-qualify cited analog sim records under open_pdks f6eeac7
- **Issue #152** (closed): Re-qualify cited sim and flow records under open_pdks f6eeac7 (child of #151)
- **Issue #167** (closed): T1 items 2-4 (analog): lay out the differential receiver as the first DRC/LVS-verified analog leaf

### 2026-10-21

- **PR #181**: fix(signoff): refresh item-10 ci.yml pin after comment-only change
- **PR #179**: fix: extend retired open_pdks pin records_through to 20261016
- **PR #178**: Bump Repo Skills 0.24.3 -> 0.24.7
- **Issue #180** (closed): main red: klt signoff inventory pin item-10-hygiene is stale after a ci.yml change
- **Issue #173** (closed): main red: 4 driver-signal-quality records (20261016) carry the retired open_pdks pin

### 2026-10-20

- **PR #153**: feat: re-pin open_pdks to the ciel f6eeac7 revision and verify the PDK revision at resolution
- **Issue #151** (closed): Re-pin open_pdks to f6eeac7 (ciel) — fleet retires volare c6d73a3

### 2026-10-17

- **PR #169**: fix(rtl): register RX FIFO full flag to remove wr_en combinational loop
- **PR #168**: build(signoff): re-pin grader to klayout-tools 0.7.0 and cite T1 items 9 and 10
- **Issue #165** (closed): Re-pin the signoff grader to klayout-tools 0.7.0 and cite T1 items 1 (digital), 9 and 10 with artifact-anchored envelopes
- **Issue #164** (closed): Fix the combinational loop in rtl/usb_rx_cdc.v (wr_en depends on itself through full) and re-synthesize usb_utmi_top

### 2026-10-16

- **PR #162**: sim: record driver-signal-quality 225-point resistor-sets run via sharded batch jobs
- **Issue #135** (closed): sim: resistor-set (sheet-resistance) sweep for the driver (series resistor, bias, MIM caps)
- **PR #157**: Bump Repo Skills 0.24.1 -> 0.24.3
### 2026-10-15

- **PR #155**: docs: add disabled-pad envelope study and proposed DR-0006
- **Issue #130** (closed): FS driver: disabled pad forced above VDD forward-biases output PMOS junction (up to -259 uA at 3.6 V pad on 3.0 V rail)
- **PR #148**: Bump Repo Skills 0.19.5 -> 0.24.1

### 2026-10-13

- **PR #146**: chore(loom): drop onIdle [auditor]; follow the fleet idle-role setting
- **PR #145**: chore(loom): disable buildGate for now (pre-PR preflight off)

### 2026-10-10

- **PR #143**: sim: resistor-set (225-point) sweep for the differential and single-ended receivers (#136)
- **Issue #136** (closed): sim: resistor-set (sheet-resistance) sweep for the differential and single-ended receivers
- **PR #142**: sim: resistor-sets variant for driver experiments (#135)

- **Issue #127** (closed): sim harness: tb.json trim block fails open when measure_prefix/codes do not match declared measurements
- **PR #139**: sim harness: fail closed on undeclared trim inputs (#127)

- **PR #137**: sim: resistor sheet-resistance corner coverage, 225-point D+ pull-up record (#126)
- **Issue #126** (closed): sim: resistor sheet-resistance spread is not in the 45-corner matrix (D+ pull-up trim coverage unrecorded)
- **PR #134**: docs(sim): harness sharing analysis and upstream issue draft (#119)
- **Issue #119** (closed): sim harness: extract a PDK-neutral core from gf180-usb2-phy so sky130-usb2-phy can vendor it byte-identically

### 2026-10-09

- **PR #131**: feat: sky130 FS line driver with OE, 45-corner signal-quality and static evidence (#112)
- **Issue #112** (closed): analog port: FS line driver to sky130 - schematic with OE and 45-corner signal-quality testbench (inherits four failing driver rows)
- **PR #125**: feat: sky130 trimmed D+ pull-up schematic and 45-corner tolerance record (#113)
- **Issue #113** (closed): analog port: trimmed D+ pull-up and termination to sky130 - schematic and 45-corner tolerance testbench
- **PR #124**: analog port: single-ended D+/D- receivers to sky130 with 45-corner threshold evidence (#110)
- **Issue #110** (closed): analog port: single-ended receivers (D+ and D-) to sky130 - schematics and 45-corner threshold testbenches
- **PR #122**: analog port: differential receiver to sky130 with 45-corner x 3 CM evidence (#111)
- **Issue #111** (closed): analog port: differential receiver to sky130 - schematic and 45-corner sensitivity testbench at three common-mode points
- **PR #120**: feat: sky130 analog sim harness and 45-corner PVT matrix (#109)
- **Issue #109** (closed): analog port: bootstrap the sky130 analog sim harness and 45-corner PVT matrix (prerequisite for the #106 block ports)
- **PR #114**: docs: plan the gf180-usb2-phy analog port; lift the no-analog scope rule (#106)
- **Issue #106** (closed): scope: port the analog blocks from gf180-usb2-phy into this repo (operator ruling 2026-10-08); lift the no-analog rule and write the porting plan

### 2026-10-08

- **Issue #104** (closed): Digital T1 item 1: synthesize the real UTMI datapath (usb_utmi_top) and commit its gate-level netlist
- **PR #107**: Digital T1 item 1: synthesize usb_utmi_top and commit its gate-level netlist
### 2026-10-03

- **Issue #89** (closed): Guard telemetry: bare rm -rf / (filesystem-root wipe) DENY confirmed correct
- **Issue #90** (closed): Guard telemetry: rm -rf on unresolvable variable target fails closed correctly (rm-scope-unresolved-var)
- **Issue #99** (closed): Guard friction: worktree-write-confinement denies /tmp scratch writes (4+ hits)
- **Issue #85** (closed): Guard trigger review: stash-scope:create-redirect DENY on worktree git stash (keep flagged)
- **Issue #77** (closed): Guard trigger review: gh-api-rawfield-body-literal-at DENY on -f body=@file (keep flagged)

