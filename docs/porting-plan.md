# Analog porting plan: gf180-usb2-phy to sky130

Status: planning document, issue #106. Written 2026-10-09. The analog sim
harness (#109) and the four block ports (#110 to #113) it planned are merged.
Nothing here is a sky130 electrical claim: every gf180 result quoted below is
*source evidence* about the design being ported, measured on a different PDK
over a different PVT envelope. For sky130 results against this repo's ratified
targets in [`spec/usb2-phy.md`](../spec/usb2-phy.md) §6, read
[`characterization.md`](characterization.md) and the records it cites. For each
block's device choices and the reasons, read
[`design/README.md`](../design/README.md).

## The ruling this plan implements

Operator ruling, 2026-10-08, on
[#40](https://github.com/2AMLogic/sky130-usb2-phy/issues/40#issuecomment-6066642841):
the analog partition is in scope and is **ported from `gf180-usb2-phy` into
this repository**. No new sibling repositories are created. The PLL stays a
pinned reference to `sky130-pll` and is never designed here. The scope rule in
[`CLAUDE.md`](../CLAUDE.md), the partition in
[`spec/architecture.md`](../spec/architecture.md), the ownership column of
`spec/usb2-phy.md` §6, and
[DR-0003](../spec/decision-records/0003-analog-port-scope-and-squelch-disposition.md)
record the same thing.

Full-speed first still applies. Nothing in this plan, or in the port issues,
is shaped by high-speed requirements.

## Pinned sources

Every source read for this plan, at the commit read. The same files are
stamped (SHA-256 of the upstream bytes at that commit, `mode: fetched`) in
[`reuse.lock.json`](../reuse.lock.json). No gf180 bytes are committed here:
the sky130 schematics are new designs, not vendored copies.

| Repo | Commit | Read for |
|---|---|---|
| `2AMLogic/gf180-usb2-phy` | [`0aab24943aa1379026ccebb8e5746580f1eb7947`](https://github.com/2AMLogic/gf180-usb2-phy/tree/0aab24943aa1379026ccebb8e5746580f1eb7947) | schematics, netlists, testbenches, current records, evidence index, spec |
| `2AMLogic/sky130-pll` | [`79242560f91bfadb78f48e2696e58458fa27d8fd`](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/spec/target-spec.md) | `spec/target-spec.md` (output band, reference input, jitter metric), its decision-record index and `DR-002`/`DR-009`/`DR-010`, the measurement inventory, the open-loop VCO sweep and whole-PLL startup records, and the lock, jitter and divider benches (15 files), re-pinned 2026-12-21 (#862). First read at `a0af4e4` on 2026-10-09 |
| `2AMLogic/sky130-ldo` | [`7907775db9716676511eca1d53055b17b17ba200`](https://github.com/2AMLogic/sky130-ldo/tree/7907775db9716676511eca1d53055b17b17ba200) | README and `spec/target-spec.md`, for the pull-up supply question only (not imported) |
| open_pdks `sky130A` | `c6d73a35f524070e85faff4a6a9eef49553ebc2b` (installed PDK) | which `sky130_fd_pr__*` device and resistor models exist, model L bins, resistor sheet parameters |

Source documents at the gf180 pin:

- Evidence index: [`sim/spec-coverage.md`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/sim/spec-coverage.md)
- Design notes: [`design/README.md`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/README.md)
- Spec: [`spec/usb2-device-phy.md`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/spec/usb2-device-phy.md)

### Fleet edges

The workspace reuse convention
([2am `REUSE.md`](https://github.com/2AMLogic/2am/blob/main/REUSE.md)) puts
map-level edges in `fleet-gitops/repos.yml`, not in this repository. Both
edges this port needs are **already recorded** there (read at
`fleet-gitops` `7105cc67488db53dbd59d79eda798ffc2b8f92a1`):

- `sky130-usb2-phy` `ported_from: [gf180-usb2-phy]`
- `sky130-usb2-phy` `consumes: [sky130-pll]`

No fleet-manifest edit is part of this plan. `reuse.lock.json` gives the
`consumes` edge its pin (the `sky130-pll` spec read for the interface check
below). REUSE.md names `spec/porting-plan.md` as the conventional location;
this plan lives at `docs/porting-plan.md` because issue #106 asked for it
there.

## What the source has, and what it does not

At the pinned commit, `gf180-usb2-phy` has five analog leaf cells, each an
xschem schematic with an exported netlist, and a 45-corner PVT sweep for
each electrical row (5 process corners x -40/27/125 degC x 2.97/3.30/3.63 V,
`gf180mcuD`, ngspice). Its evidence index states:

- **Four index rows fail, all of them driver rows**: rise/fall time,
  crossover voltage, rise/fall matching, and the aggregate full-speed signal
  quality row. Details in the driver section below.
- **Differential receiver sensitivity now passes**, 45/45 at each of three
  common-mode points (record `20261008-193113-2e9f63e`, after that repo's
  issue #97). The earlier 30/45 failure at 2.5 V common mode is superseded
  history and is **not** inherited.
- **No delivered analog layout.** All five blocks have committed layout
  *plans* (`layout/analog/plans/*.json`) but routing is incomplete and no
  analog GDS or analog LVS result is committed under `layout/`. Dated
  experimental GDS artifacts exist under
  `verification/records/analog-layout/artifacts/`; they are experiment
  outputs, not delivered layout. A port inherits none of the layout work
  (different PDK) and should not count it.

## What changes between the two environments

These deltas apply to every block and are why no gf180 number carries over.

| Aspect | gf180-usb2-phy (source) | sky130-usb2-phy (this repo) |
|---|---|---|
| PDK | `gf180mcuD` | `sky130A` |
| Supplies | single 3.3 V rail for logic and analog | 1.8 V core + 3.3 V I/O (`spec/usb2-phy.md` §5) |
| Analog PVT envelope | -40/27/125 degC, 2.97-3.63 V | -40...100 degC, I/O 3.0-3.6 V (DR-0001 Decision 5); corner set fixed by #109 |
| MOS devices | `nfet_03v3` / `pfet_03v3`, L >= 0.28 um | no direct equivalent; choices and reasons in [`design/README.md`](../design/README.md) |
| Digital/analog boundary | same rail, no level shifting | 3.3 V analog <-> 1.8 V core needs level shifting (integration item, not owned by any port issue) |

## Per-block plan

One row per block.

| Block | Source (gf180 @ `0aab249`) | Source devices and resistors | §6 targets at risk on sky130 | Port issue |
|---|---|---|---|---|
| FS line driver | [`design/differential_driver.sch`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/differential_driver.sch), [`netlist`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/netlist/differential_driver.spice) | `nfet_03v3` x4, `pfet_03v3` x4; gate-slew `ppolyf_u` (W=1u L=2u) x2; series `rm1` (W=2u L=800u, ~36 ohm) x2 | rise/fall time, rise/fall matching, crossover, output resistance (28-44 ohm incl. FET Ron), VOH/VOL | [#112](https://github.com/2AMLogic/sky130-usb2-phy/issues/112) |
| Differential receiver | [`design/differential_receiver.sch`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/differential_receiver.sch), [`netlist`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/netlist/differential_receiver.spice) | `nfet_03v3` x6, `pfet_03v3` x4; bias `ppolyf_u_1k` (W=2u L=400u) x1 | common-mode range 0.8-2.5 V at both ends; sensitivity > 200 mV | [#111](https://github.com/2AMLogic/sky130-usb2-phy/issues/111) |
| Single-ended receivers (D+, D-) | [`se_receiver_dp.sch`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/se_receiver_dp.sch), [`se_receiver_dm.sch`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/se_receiver_dm.sch), netlists [`dp`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/netlist/se_receiver_dp.spice) / [`dm`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/netlist/se_receiver_dm.spice) | each: `nfet_03v3` x6, `pfet_03v3` x4; `ppolyf_u_1k` x3 (VREF divider 1900/1400 ohm, bias) | VIH > 2.0 V / VIL < 0.8 V threshold window under mismatch | [#110](https://github.com/2AMLogic/sky130-usb2-phy/issues/110) |
| D+ pull-up and termination | [`design/dplus_pullup.sch`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/dplus_pullup.sch), [`netlist`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/design/netlist/dplus_pullup.spice) | `pfet_03v3` x66 (switches, 10 x W=100u each), `nfet_03v3` x6; ladder `ppolyf_u` (W=4u) x6: 1000 ohm base + 30/60/120/240/480 ohm binary trim | 1.5 kohm +/-5 % (trim range must cover sky130 sheet spread + temperature + switch Ron) | [#113](https://github.com/2AMLogic/sky130-usb2-phy/issues/113) |
| Analog sim harness (prerequisite) | **Done (#109):** [`sim/`](../sim/README.md) -- [`sim/corners.json`](../sim/corners.json) (45-point sky130 matrix), [`sim/run_corners.py`](../sim/run_corners.py), [`sim/check_records.py`](../sim/check_records.py); master = `gf180-usb2-phy` @ `0aab249` (immediate lineage; `gf180-bandgap` ancestry), read not vendored (see [`sim/README.md`](../sim/README.md) "Provenance and master"); smoke record [`sim/smoke-inverter/records/`](../sim/smoke-inverter/records/) | n/a | n/a | [#109](https://github.com/2AMLogic/sky130-usb2-phy/issues/109) |
| PLL | not ported: pinned reference to `sky130-pll` | n/a | jitter metric and band agreement (see PLL section) | none in this repo (integration) |
| Squelch / envelope detector | no source block exists (gf180 spec excludes it as HS-only) | n/a | n/a | none: not ported. DR-0003 Decision 2 (ratified 2026-12-22) moved its two §6 rows to the high-speed stretch scope |

### FS line driver (#112)

Source topology per half: CMOS predriver -> poly gate-slew resistor -> large
complementary output stage (P 60u / N 30u) -> `rm1` series resistor (~36 ohm)
-> pad. Pin contract: `differential_driver VDD VSS TXDP TXDM DP DM`, no
output enable.

Inherited failures, from the index at the pin (record
[`20260817-203552-a408cb6`](https://github.com/2AMLogic/gf180-usb2-phy/blob/0aab24943aa1379026ccebb8e5746580f1eb7947/sim/driver-signal-quality/records/20260817-203552-a408cb6.md)):

| Row | gf180 verdict | Stated mechanism |
|---|---|---|
| Rise/fall time 4-20 ns | FAIL 3/45, worst `ss_125c_2.97v` 22.33 ns | weakest-drive corner; `tt` is 15.1 ns |
| Crossover voltage 1.3-2.0 V | FAIL 2/45, `fs_27c_2.97v` 1.2935 V, `fs_-40c_2.97v` 1.2968 V | fast-N/slow-P skew |
| Rise/fall matching within 10 % | FAIL 36/45, ratio 0.979-1.402 | pull-up weaker than pull-down |
| Full-speed signal quality (aggregate) | FAIL on the rows above; monotonic single crossing passes 45/45 | aggregate |

Gaps the source does not cover, which the port added: an output-enable path
(§6 "Control interface from UTMI layer" requires drive enable and OE, and
`rtl/usb_utmi_top.v` already drives `tx_drive_en`, `tx_oe`, `tx_dp`,
`tx_dn`); and measurements of VOH/VOL and output resistance, which have no
row in the source index.

Note on naming: §6 calls these "current-mode drivers". The source is a
voltage-mode CMOS driver with a series resistor, which is the usual FS
structure; current-mode drive is the HS technique. This plan does not
rename the ratified row; it records the difference so a reader does not
assume an HS-style driver is being ported.

### Differential receiver (#111)

Source: NMOS 5T OTA plus a two-inverter buffer, with the first inverter made
P-heavy (32u/2u) so its trip point sits near the OTA's balanced output. Pin
contract: `differential_receiver VDD VSS DP DM RXD`, no enable.

The mechanism the source fixed in its issue #97 (an NMOS-input OTA cannot
pull its output below its tail node, so at 2.5 V common mode a mid-rail
buffer never reads a K state) is a property of the topology, not of gf180.
On sky130's thick-oxide devices the 0.8 V floor (tail plus input-pair V_GS)
and the 2.5 V ceiling were both at risk; both were measured in #111 (schematic
level) and the ported topology passes with the P-heavy buffer (see
`design/README.md`).

### Single-ended receivers (#110)

Same OTA/buffer core comparing each line to a ratiometric `VREF` (1.4 V at
3.3 V by a 1900/1400 ohm divider). Pin contracts:
`se_receiver_dp VDD VSS DP RXDP`, `se_receiver_dm VDD VSS DM RXDM`. The two
cells differ only in pin names, so they share one issue. The 0.6 V margin each
side of `VREF` is eaten by comparator offset, which a DC sweep does not
model.

Integration note: `rtl/usb_utmi_top.v` takes `rxd`, `dp` and `dm` as 1.8 V
digital inputs (#866, `spec/decision-records/0015` proposed). It recovers
the data from `rxd`, the differential receiver's output, as USB 2.0 section
7.1.4.1 requires, and derives `LineState`, SE0/EOP, reset and suspend from
the single-ended pair; the receive path tolerates each single-ended output
switching up to three `clk_144` cycles from `rxd`
(`docs/bit-sync-budget.md` section 8, against the measured skew of
`sim/receiver-edge-skew`). The receiver outputs are on the 3.3 V domain: the
level shifters are an integration item.

### D+ pull-up and termination (#113)

Source: 1.5 kohm nominal trim ladder (1000 ohm base + 5-bit binary,
`ppolyf_u`), PMOS bypass switches, enable switch, fail-safe all-zero default
(maximum resistance). Pin contract:
`dplus_pullup DP VPU_REG VSS PU_EN TRIM0..TRIM4`. Its PASS is "some trim code
lands in band at every corner", i.e. trim selected at test.

Not built here: the 15 kohm pull-downs. §6's row 6-15 ("Host-side load
condition: downstream port pull-downs", 15 kohm +/-5 % on each of D+/D-) is
not a device element: those are host / downstream-port resistors and this
repo is a single-role FS device (§3). DR-0003 Decision 3 (ratified
2026-12-22) reads the row as the host-side load against which the device's
pull-up, driver and receivers are verified. That is how the source and #113
already treated it: both model the 15 kohm as a testbench load, and #113
builds no on-die pull-downs.

Unresolved for sky130:

- **Pull-up supply.** §6 requires the pull-up to go to an internally
  regulated 3.0-3.6 V. The source takes `VPU_REG` as an input and builds no
  regulator. Options: an integrator-supplied rail; the 3.3 V I/O rail itself
  if its envelope is guaranteed inside 3.0-3.6 V (DR-0001 Decision 5 states
  I/O 3.0-3.6 V, the same window); or a regulator from `sky130-ldo`. The
  last is recorded as `in_tree` `status: evaluate` in `reuse.lock.json`.
  **The question:** can a sky130 sibling supply a regulated 3.0-3.6 V pull-up
  rail? `sky130-ldo`'s ratified product (at `7907775`) is a 3.3 V-in /
  1.8 V-out regulator (`design/ldo_3v3in_1v8out.sch`), so it is not a drop-in;
  adopting it would need a different output or a higher input such as VBUS.
  No edge is added until this is decided.
- **Trim-code source.** No OTP/fuse/scan exists here and the UTMI interface
  has no trim port.
- **Enable source.** `PU_EN` is the analog end of §6's pull-up enable row.
  Its digital end exists since #859: `rtl/usb_utmi_top.v` drives a
  `pullup_en` output from the synchronized `TermSelect`, and
  `verification/test_usb_utmi_top.py` checks it cycle-exactly across attach,
  reset and suspend sequences (the reset and suspend behaviour is proposed
  in DR-0012, pending ratification). Still open here: connecting the two at
  assembly, which needs the level shift between the 1.8 V core and the pad
  domain.

### PLL (pinned reference, not ported)

First read, 2026-10-09: `sky130-pll` at `a0af4e4`, for interface agreement
only (re-read 2026-12-21 below):

- Output band 10-200 MHz is **DRAFT** there ("carried from gf180-pll and NOT
  assumed to hold"); this repo needs 144 MHz.
- Reference input 1-25 MHz is **DRAFT**; this repo needs 12 MHz.
- Its ratified jitter row is **period jitter <= 1.0 % of the output period,
  RMS**. This repo's requirement (DR-0001 Decision 1) is **accumulated
  12-UI peak-to-peak jitter < 4.17 ns** at 144 MHz. The metrics differ, so
  neither repo's row can yet be checked against the other's measurement.
- Its LVS closure is
  [sky130-pll#18](https://github.com/2AMLogic/sky130-pll/issues/18), still
  open.
- `sky130-pll`'s spec names no consumer. Per REUSE.md ("its consumers are its
  spec"), this repo's requirement rows should be filed on `sky130-pll` when
  integration starts; this plan does not file them.

**Re-read 2026-12-21 ([#862](https://github.com/2AMLogic/sky130-usb2-phy/issues/862)), at `7924256`.**
The five bullets above are the 2026-10-09 reading at `a0af4e4` and are left
as written. The pin now points at `7924256`, that repository's `main` when
read, and [`reuse.lock.json`](../reuse.lock.json) stamps the 15 files
read. Between the two commits its target spec changed in three places and no
row changed status: row 2's and row 16's open-question cells and the
lock-detector section gained pointers to `DR-009` and `DR-007`. Its LVS
closure, [sky130-pll#18](https://github.com/2AMLogic/sky130-pll/issues/18),
closed on 2026-12-12; the "sky130-pll LVS" row of the blockers table below
keeps the 2026-10-09 wording.

This repo's requirement was filed on that tracker on 2026-12-21 as
[sky130-pll#830](https://github.com/2AMLogic/sky130-pll/issues/830), in the
form of its two earlier consumer requests (`sky130-pll#332`, `#333`): the
12 MHz ± 0.25 % reference, the 144 MHz output, a 30 MHz output co-generated
from the same VCO, the jitter bound in both of this repo's statements of it,
and the −40 to 100 °C envelope. That issue has since closed with a scope
ruling, described after the table. At this pin, **all three PHY requirements
still lack signoff evidence**. [Roadmap question](ROADMAP.md)

| This repo's row | Required here | Ratified there | DRAFT there | Evidence that exists there | Missing |
|---|---|---|---|---|---|
| 6-01 reference input, 12 MHz ± 0.25 % | `spec/usb2-phy.md` §6 | nothing on this number. Rows 19 and 20 (five process corners; −40 to 125 °C) are ratified and contain the −40 to 100 °C envelope of DR-0001 Decision 5 | row 3, reference input 1–25 MHz | lock benches drive `REF` at 1, 10 and 25 MHz only (`sim/pll-lock-1mhz`, `sim/pll-lock`, `sim/pll-lock-25mhz`) | any run at 12 MHz; ratification of row 3 |
| 6-02 output jitter | §6: cycle-to-cycle < 4.17 ns at 144 MHz. DR-0001 Decision 1 (Proposed): 12-UI accumulated peak-to-peak < 4.17 ns | row 9: period jitter ≤ 1.0 % of the output period, RMS, at `CLK` in lock, DC-quiet supply, over the rows 19 × 20 × 1 grid and a local-mismatch Monte Carlo | row 11, integrated RMS jitter and phase noise ("not spec'd") | row 9's statistical axis only: `sim/pll-lock-mc/records/20260925-224917-3a2dd6e`, five draws at `tt`/125 °C/1.80 V, all locked at 250.3–250.4 MHz, 0.554–0.717 % RMS. Its target spec states that the deterministic grid's jitter column is declared and no committed `sim/pll-lock` record carries it | a metric that matches either statement here; any measurement at 144 MHz; the deterministic record |
| 6-03 oversampling ratio, 12× (144 MHz) | §6: a 144 MHz output | nothing on this number | rows 2 (output band 10–200 MHz) and 4 (N = 4–64) | The open-loop VCO sweep (`sim/vco/records/20261130-070036-4154748`) covered 45/45 PVT points at ten `VCTRL` values from 0.8 V to 1.6 V. 144 MHz lies between swept points at 24 of 45 and below the lowest swept point (145.1–243.6 MHz at 0.8 V) at the other 21. The [output-band inventory](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/measurements/report.md#L13-L19) also lists a [whole-PLL startup simulation](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/sim/pll-pex/records/20261212-115357-aff3100.md). With feedback active, a 250 ns warm start across 45 PVT corners gave early CLK frequencies of 375–627 MHz (schematic) and 136–232 MHz (extracted). Eventual lock was undetermined | demonstrated lock at 144 MHz from a 12 MHz reference; a divider record at N = 12 (the benches declare 4, 5, 20, 25, 63 and 64); ratification of rows 2 and 4 |
| 30 MHz output (DR-0001 Decision 2, Proposed) | 30 MHz from the same VCO as the 144 MHz output | nothing: v1 specifies a single `CLK` | `DR-009` and `DR-010`, both `proposed` in the index; the operator's `adopt` ruling on `sky130-pll#332` is recorded on that issue | `DR-010` adds a quarter-cycle phase output at the output frequency, not a second frequency. In the open-loop VCO sweep, 720 MHz (the least common multiple of 144 and 30) lies between swept points at 42 of 45 and above the highest swept point at the three `ss` / 1.62 V points (top 692.0–713.5 MHz); that record asks that top-of-band figures be re-measured before being quoted as numbers | a second output in the spec; ratification of Decision 2 here |

**Ruling on `sky130-pll#830`, 2026-12-24 (read 2027-01-02).** The table
above is the reading at `7924256` and is left as written. The issue closed
as completed on 2026-12-24 with an
[operator ruling](https://github.com/2AMLogic/sky130-pll/issues/830#issuecomment-8016485801)
that adopted the scope proposed in that repository's
[DR-018](https://github.com/2AMLogic/sky130-pll/blob/061902759351db95c8dada03d56f8330f4bac062/spec/decision-records/DR-018-usb2-phy-consumer-clock-scope.md#L106-L148).
It is a scope decision: it ratified no value and produced no signoff
evidence. DR-018 was written after the pinned commit, so it is not among the
15 files [`reuse.lock.json`](../reuse.lock.json) stamps, and the pin has not
moved.

- **In PLL v1 scope:** 144 MHz from a 12 MHz reference, as an operating
  point that evidence is owed to. DR-018 says it is not a demonstrated
  capability, and the PLL's rows 2, 3 and 4 stay DRAFT.
- **Not in PLL v1 scope:** a 30 MHz output co-generated from the same VCO.
  DR-018 tells this consumer to route the 30 MHz source elsewhere.

The PHY's 30 MHz UTMI clock is still required
([`spec/usb2-phy.md`](../spec/usb2-phy.md) §3), and DR-0001 Decision 2
(Proposed) still names the PLL's shared VCO as its source. So the clock has
no source in PLL v1 as scoped. This plan does not choose a replacement.

Rows 6-01 to 6-03 stay declared gaps in
[`signoff/block-manifest.json`](../signoff/block-manifest.json). Each entry
records `sky130-pll#830` as a closed scope decision, which is neither
pending work nor evidence. Citing PLL evidence as `met` waits for that
repository to produce it. None of its 28 open issues mentioned this
requirement or its operating point when their titles and bodies were
searched on 2027-01-02.

The PLL's ratified row 1 specifies 1.62–1.98 V for its single 1.8 V supply. The PHY's
proposed core envelope (DR-0001 Decision 5) is 1.60–1.95 V. The two ranges
overlap at 1.62–1.95 V. The PLL adopts the ±10 % tolerance as a design
assumption and its inventory lists no evidence for row 1. The shared-rail
range is an integration note outside the filed requirement.
[PLL supply decision](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/spec/decision-records/DR-002-row1-supply-range-ratification.md#L39-L55) · [Row 1 inventory](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/measurements/report.md#L11-L13)

**For the operator.** The filed issue quotes the status as it reads. DR-0001
is `Proposed` in its header and in [`spec/README.md`](../spec/README.md),
while [DR-0002](../spec/decision-records/0002-shared-protocol-rtl-master-and-interfaces.md)
calls it "the ratified record" and [`rtl/usb_utmi_top.v`](../rtl/usb_utmi_top.v)
is built on its Decisions 2 and 3. So the 30 MHz output and the 12-UI metric
are not told to `sky130-pll` as ratified. The 2026-12-24 ruling answered the
30 MHz request in `sky130-pll#830`: that output is outside PLL v1 whether or
not Decision 2 is ratified. Ratifying or amending DR-0001, and choosing
where the 30 MHz clock comes from, are operator calls this plan does not
make.

### Squelch / envelope detector

No source block exists: the gf180 spec explicitly excludes squelch as an HS
feature, and none is built here. DR-0003 Decision 2 (ratified 2026-12-22)
moved the two §6 squelch rows, 6-12 and 6-13, out of the full-speed
commitment into the high-speed stretch scope, where they bind nothing until
§8.1's trigger fires; the `LineState` half of 6-13 was re-homed to the
single-ended receivers as row 6-17. The FS/HS rationale and the USB 2.0
citation check are in
[DR-0003](../spec/decision-records/0003-analog-port-scope-and-squelch-disposition.md).

## Blockers: planning versus integration

| Item | Blocks integration until |
|---|---|
| sky130-pll LVS (sky130-pll#18), band and jitter-metric agreement | `sky130-pll` has evidence for PHY rows 6-01 to 6-03, and the 30 MHz UTMI clock has a source. The requirement was filed as [sky130-pll#830](https://github.com/2AMLogic/sky130-pll/issues/830), which closed on 2026-12-24 as a scope decision: it supplies no evidence and puts the 30 MHz output outside PLL v1 (see "PLL (pinned reference, not ported)" above); [DR-0013](../spec/decision-records/0013-pll-lvs-status.md) leaves open whether the LVS part is retired |
| Pull-up supply source (`sky130-ldo` evaluate) | a 3.0-3.6 V source for `VPU` is chosen (options under "D+ pull-up and termination" above) |
| Trim-code source for the pull-up | something stores the code selected at test and drives the `TRIM` pins |
| 3.3 V <-> 1.8 V level shifting at the analog/digital boundary | level shifters exist for the receiver outputs, the driver inputs and the pull-up controls |
