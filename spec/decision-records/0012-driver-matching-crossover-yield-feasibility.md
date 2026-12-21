# 0012: Driver matching and crossover miss the yield target — schematic-level levers studied, no lever tested closes the gap

- **Status**: proposed. It changes no ratified target: `spec/usb2-phy.md` section 6
  ("matched to within 10%", "1.3-2.0 V"), `sim/driver-matching-mismatch/testbench/mc.json`,
  `signoff/block-manifest.json`, `design/` and every committed record are untouched.
  It records a measured feasibility result and routes one question to the operator.
- **Date**: 2026-12-21
- **Decided by**: proposed by the Builder agent, issue #860. Needs operator
  ratification (precedent: DR-0004, 0005, 0008).
- **Related**: #860 (this study), #40 and #23 (T1 item 6, "Where status lives"),
  #223 (the campaign that recorded the failures), #307 / DR-0008 (the crossover
  negative control), #404 (PEX, which a driver change would stale),
  `signoff/evidence/item6-driver-pullup-store-pinned/` (the four failing reports),
  `design/netlist/differential_driver.spice` (the circuit studied, unchanged),
  `sim/driver-signal-quality/`, `sim/driver-static/`,
  `sim/driver-matching-mismatch/` (the three benches used, unchanged).

## Context

T1 item 6 (analog) grades `unmet` / `check_failed`: four of its cited `klt yield`
reports fail on their own record (`signoff/evidence/item6-driver-pullup-store-pinned/README.md`).
No issue owned the remedy. This record is the bounded schematic-level feasibility
study issue #860 asked for: re-derive the failure from the committed reports, run a
small number of candidate levers on the committed benches, and conclude.

**The acceptance basis is not in the ratified spec.** Section 6 gives deterministic
bounds only. Neither the 0.99 target yield nor the stacking of local mismatch on the
four binding global corners (`mc.json`) is ratified; both are verification choices.
A driver schematic change is expensive (it stales the item 1 attestation, layout,
DRC/LVS/ERC, the PEX run under #404 and the 45- and 225-point records), so the study
changes nothing under `design/` and mints no campaign record.

### 1. The failure, re-derived from the committed reports

Every figure below is read from the committed `*.yield.json` files by the
stdlib-only script in the appendix (run from the repository root; it prints
this table, both feasibility figures and the pass-rule bounds):

| report | measurement | mean | sd | samples out (of 400) | empirical yield | Clopper-Pearson 95 % | negative control |
|---|---|---|---|---|---|---|---|
| `match-sf40v36` | `trf_x2_ratio` (worst) | 1.0765 | 0.0207 | 51 | 0.8725 | [0.8358, 0.9036] | `detected` |
| `match-fs100v30` | `trf_dp_ratio` (worst) | 0.9272 | 0.0123 | 4 | 0.9900 | [0.9746, 0.9973] | `detected` |
| `xover-fs100v36` | `vcross_fall_v` (worst) | 1.9942 V | 0.0142 V | 138 | 0.6550 | [0.6062, 0.7015] | `not_detected` |
| `xover-sf40v36` | `vcross_fall_v` | 1.7612 V | 0.0193 V | 0 | 1.0000 | [0.9908, 1.0000] | `not_detected` |

All four reports reproduce the issue's table. Two further facts the issue's
revision established and this study confirms by computation (appendix output):
`0.2259 vs window 0.2 -> excess 0.0259`, `sd sum must fall 0.0329 -> 0.0218
(x0.662; Pelgrom area x2.28)`, `400/400 -> 0.99082 399/400 -> 0.98615`, and
`P(400/400) = 0.018 / 0.505 / 0.911` at 2.326 / 2.928 / 3.5 sd.

- **The campaign's pass rule is zero failures in 400.** The Clopper-Pearson lower
  bound is 0.99082 with 0 of 400 outside the window and 0.98615 with 1 outside, so
  one failing sample fails the measurement at `target_yield` 0.99. Under the normal
  model a mean sitting exactly 2.326 sd (the 99 % quantile) from a bound passes
  400 of 400 with probability 0.99^400 = 0.018; 2.93 sd gives a coin flip (0.505);
  3.5 sd gives 0.911.
- **Matching cannot be re-centered.** With `mean_sf40v36 = 1.0765`,
  `mean_fs100v30 = 0.9272` the corner-to-corner spread of the ratio's mean is
  0.1492 against a 0.2 window. At the 99 % quantile the two corners need
  `(0.1492) + 2.326 (0.0207 + 0.0123) = 0.2259 <= 0.2`: an excess of 0.026. A
  common shift of the mean moves both corners the same way, so only a cut in sd
  closes it: `sd_sf + sd_fs` from 0.0329 to at most 0.0218 (x0.66) at the quantile,
  or per-corner `sd_sf40v36 <= 0.0080` and `sd_fs100v30 <= 0.0093` for a coin-flip
  chance of 400/400 (cuts of 61 % and 24 %). By Pelgrom scaling a 0.66x cut needs
  about 2.3x the gate area on whichever devices dominate; which devices dominate
  has not been measured; section 5.1 measures what scaling that chain does to the sd.

A reduced-n sd measurement resolves enough for this screening: at n = 100 the
chi-square interval on sd is [0.878, 1.162] (normal model, 95 %), at n = 400 it is
[0.935, 1.075].

### 2. Method

Design exploration in the shape of DR-0008's `rload_ohm` sweep: the committed
testbench deck with the committed design netlist appended, the netlist transformed
by text substitution, submitted through `klt sim` on the batch fleet. **No file
under `design/`, `sim/<bench>/` or `signoff/` was changed and no campaign record
was minted.** Each request is the one the committed harness builds
(`sim/harness/results.py build_request` plus `spec_limits.apply` for the two
deterministic benches, `sim/harness/mismatch.py build_request` for Monte Carlo),
with the transformed netlist as the body; so the request carries the ratified
`measurements[].limits` and `klt sim` itself graded each bound.

- Base netlist: `design/netlist/differential_driver.spice` as committed at
  `65bbf64f`, the tree the study ran on (sha256 `bed3319d…`, last changed in
  `0aab5f67`, byte-identical at this record's HEAD), 166 lines.
- Decks: `sim/driver-signal-quality/testbench/driver_tb.spice` (sha256 `95d03055…`),
  `sim/driver-static/testbench/driver_static_tb.spice` (`7e64e922…`),
  `sim/driver-matching-mismatch/testbench/driver_mc_tb.spice` (`3104bd80…`), each
  verbatim with `rload_ohm=1e12` (no control load).
- PDK `sky130A` / `libs.tech/ngspice/sky130.lib.spice` at the pin of
  `sim/pdk-pins.json` (open_pdks `f6eeac7d…`, library sha256 `17c208a6…`), staged
  onto the fleet with `options.stage_model_inputs` (319 files per request) so the
  executed models are the pinned ones. Client klt `0.10.11.dev31`, fleet runner
  klt `0.10.0` (`runner_compatibility: match`), ngspice 47, `c7i.4xlarge` / `m7i.4xlarge` Spot
  instances. Every batch submit carried `--wait-for-capacity 600`.
- **Control.** Candidate `c0-base` is the committed netlist run through this
  exploration path. Its 45-point `driver-signal-quality` result reproduces record
  `20261122-153200-e260498` on every row quoted below (ratio 0.9279-1.0772,
  crossover 1.4847-1.9933 V, rise 8.69-11.23 ns, fall 8.43-11.70 ns), so a
  candidate's difference against `c0-base` is the candidate's and not the path's.
- 18 deterministic batch jobs (9 candidates x 2 benches, 45 corners each) and
  the Monte Carlo jobs of section 5; every job id is in the tables.

### 3. Deterministic screening (step 2): every candidate on the 45-point grid

Each candidate is one text transform of the base netlist. `ad`, `as`, `pd`, `ps`,
`nrd`, `nrs` of a re-widthed device were re-derived as the xschem export derives
them (`ad = as = 0.29 W`, `pd = ps = 2 W + 0.58`, `nrd = nrs = 0.29 / W`).

| candidate | lever it tests | device-parameter change against the base netlist |
|---|---|---|
| `c0-base` | control | none |
| `c1-area2` | device area (bias / mirror chain x2) | `XMNB`, `XMNB2`, `XMN_PSRC_DP/DM`, `XMN_KBIAS_DP/DM`: `W=4` -> `W=8`; `XMPB`, `XMP_NSRC_DP/DM`, `XMP_KBIASN_DP/DM`: `W=8` -> `W=16`; every `mult` / `m` unchanged, so the mirror ratios 25 : 1 (N) and 8 : 1 (P) are kept |
| `c2-area4` | device area (bias / mirror chain x4) | same eleven instances, `W=4` -> `W=16` and `W=8` -> `W=32` |
| `c3-ndrv14`, `c6-ndrv16`, `c7-ndrv17`, `c8-ndrv20` | P:N ratio of the output stage | `XMN_OUT_DP`, `XMN_OUT_DM`: `mult=13 m=13` -> `14`, `16`, `17`, `20` |
| `c4-nsrc9` | slew network, N-gate current | `XMP_NSRC_DP`, `XMP_NSRC_DM`: `mult=8 m=8` -> `9` (I_NSRC +12.5 %) |
| `c5-psrc26` | slew network, P-gate current | `XMN_PSRC_DP`, `XMN_PSRC_DM`: `mult=25 m=25` -> `26` (I_PSRC +4 %) |

Rise / fall time is quoted as max-min over the 45 corners.

| candidate | ratio min (corner) | ratio max (corner) | crossover min (corner) | crossover max (corner) | rise / fall (ns) | limit check | job ids |
|---|---|---|---|---|---|---|---|
| `c0-base` | 0.9279 (`fs_100c_3.00v`) | 1.0772 (`sf_-40c_3.60v`) | 1.4847 (`sf_-40c_3.00v`) | 1.9933 (`fs_100c_3.60v`) | 8.69-11.23 / 8.43-11.70 | PASS 45/45 | `klt-sim-c242eaf4bdd6` |
| `c1-area2` | 0.9339 (`fs_100c_3.00v`) | **1.1268** (`sf_-40c_3.60v`) | 1.4953 (`sf_-40c_3.00v`) | **2.0448** (`fs_100c_3.60v`) | 7.83-10.00 / 7.46-10.08 | FAIL 39/45: ratio > 1.1 on 1 corner, crossover > 2.0 V on 5 | `klt-sim-1956afd9710a` |
| `c2-area4` | **0.9090** (`ss_100c_3.00v`) | **1.1154** (`sf_-40c_3.60v`) | 1.5825 (`sf_-40c_3.00v`) | **2.1631** (`ss_100c_3.60v`) | 6.87-8.44 / 6.46-9.22 | FAIL 33/45: ratio outside on 1 corner, crossover > 2.0 V on 11 | `klt-sim-1cc9d1a8a4c3` |
| `c3-ndrv14` | 0.9364 (`fs_100c_3.00v`) | 1.0811 (`sf_-40c_3.60v`) | 1.4789 (`sf_-40c_3.00v`) | 1.9819 (`fs_100c_3.60v`) | 8.69-11.23 / 8.36-11.67 | PASS 45/45 | `klt-sim-29a364f67300` |
| `c4-nsrc9` | **1.0018** (`ss_100c_3.00v`) | **1.1931** (`sf_-40c_3.60v`) | 1.3985 (`sf_-40c_3.00v`) | 1.9094 (`fs_100c_3.60v`) | 8.69-11.23 / 7.76-10.59 | FAIL 28/45: ratio > 1.1 on 17 corners | `klt-sim-556277286e56` |
| `c5-psrc26` | **0.9021** (`fs_100c_3.00v`) | 1.0440 (`sf_-40c_3.60v`) | 1.5189 (`sf_-40c_3.00v`) | **2.0332** (`fs_100c_3.60v`) | 8.45-10.85 / 8.42-11.67 | FAIL 43/45: crossover > 2.0 V on 2 corners | `klt-sim-388fb084066f` |
| `c6-ndrv16` | 0.9491 (`fs_100c_3.00v`) | 1.0856 (`sf_-40c_3.60v`) | 1.4708 (`sf_-40c_3.00v`) | 1.9644 (`fs_100c_3.60v`) | 8.70-11.23 / 8.26-11.65 | PASS 45/45 | `klt-sim-244e25cbbc18` |
| `c7-ndrv17` | 0.9519 (`fs_27c_3.00v`) | 1.0871 (`sf_27c_3.60v`) | 1.4680 (`sf_-40c_3.00v`) | 1.9579 (`fs_100c_3.60v`) | 8.70-11.24 / 8.22-11.65 | PASS 45/45 | `klt-sim-7a26422d1a27` |
| `c8-ndrv20` | 0.9554 (`sf_-40c_3.00v`) | 1.0912 (`sf_27c_3.60v`) | 1.4634 (`sf_-40c_3.00v`) | 1.9442 (`fs_100c_3.60v`) | 8.70-11.24 / 8.15-11.67 | PASS 45/45 | `klt-sim-a16fbfc66e92` |

Monotonic single-crossing, enable/disable sign and disabled-pad checks pass on
every candidate and corner (no candidate produced a harness problem on them).
Rise and fall time stay inside 4-20 ns on every candidate.

**Static bench** (`driver-static`, the source of Rout and VOH / VOL). VOH
(15 kohm to ground, 2.9921-3.5929 V) and VOH (1.5 kohm to 3.6 V) are unchanged on
every candidate because no candidate touches `XMP_OUT` or `XRSER`; Rout driving
high is 29.82-40.19 ohm on every candidate for the same reason.

| candidate | Rout low min (corner) | Rout low max (corner) | VOL max (corner) | limit check | job id |
|---|---|---|---|---|---|
| `c0-base`, `c1-area2`, `c2-area4`, `c4-nsrc9`, `c5-psrc26` | 29.42 (`sf_-40c_3.60v`) | 42.16 (`fs_100c_3.00v`) | 0.0975 (`fs_100c_3.00v`) | PASS 45/45 | `klt-sim-a576f9d68b2c`, `klt-sim-ce2b23b6d423`, `klt-sim-93958658c0ba`, `klt-sim-9f04f74f5646`, `klt-sim-c83c9eb409d7` |
| `c3-ndrv14` | 29.06 (`sf_-40c_3.60v`) | 41.11 (`fs_100c_3.00v`) | 0.0952 (`fs_100c_3.00v`) | PASS 45/45 | `klt-sim-4bfc42ebf22c` |
| `c6-ndrv16` | **28.49** (`sf_-40c_3.60v`) | 39.41 (`fs_100c_3.00v`) | 0.0915 (`fs_100c_3.00v`) | PASS 45/45 | `klt-sim-e2a5782d997e` |
| `c7-ndrv17` | **28.26** (`sf_-40c_3.60v`) | 38.71 (`fs_100c_3.00v`) | 0.0899 (`fs_100c_3.00v`) | PASS 45/45 | `klt-sim-1303b2a82487` |
| `c8-ndrv20` | **27.70** (`sf_-40c_3.60v`) | 37.04 (`fs_100c_3.00v`) | 0.0863 (`fs_100c_3.00v`) | FAIL 41/45: Rout low < 28 ohm on 4 corners | `klt-sim-cec2acc635aa` |

Static supply current (`isup_static_ua`) is 150.8-254.7 uA on every candidate
except the two area candidates, which raise it to 161-276 uA (`c1-area2`) and
168-288 uA (`c2-area4`).

### 4. What the screening shows: the two failing rows pull the same knobs in opposite directions

Binding-corner shifts against the control (`vcross_rise_v`; `vcross_fall_v`
tracks it within 0.3 mV on every candidate):

| candidate | ratio `sf_-40c_3.60v` (delta) | ratio `fs_100c_3.00v` (delta) | crossover `fs_100c_3.60v` (delta, mV) | crossover `sf_-40c_3.00v` (delta, mV) | ratio mean spread `sf40v36 - fs100v30` |
|---|---|---|---|---|---|
| `c0-base` | 1.0772 | 0.9279 | 1993.3 | 1484.7 | 0.1493 |
| `c1-area2` | 1.1268 (+0.0496) | 0.9339 (+0.0061) | 2044.8 (+51.5) | 1495.3 (+10.6) | 0.1928 |
| `c2-area4` | 1.1154 (+0.0382) | 0.9100 (-0.0178) | 2154.8 (+161.5) | 1582.5 (+97.8) | 0.2053 |
| `c3-ndrv14` | 1.0811 (+0.0039) | 0.9364 (+0.0085) | 1981.9 (-11.4) | 1478.9 (-5.8) | 0.1447 |
| `c4-nsrc9` | 1.1931 (+0.1159) | 1.0031 (+0.0753) | 1909.4 (-83.9) | 1398.5 (-86.1) | 0.1899 |
| `c5-psrc26` | 1.0440 (-0.0332) | 0.9021 (-0.0258) | 2033.2 (+39.9) | 1518.9 (+34.2) | 0.1419 |
| `c6-ndrv16` | 1.0856 (+0.0084) | 0.9491 (+0.0213) | 1964.4 (-28.9) | 1470.8 (-13.9) | 0.1364 |
| `c7-ndrv17` | 1.0866 (+0.0094) | 0.9538 (+0.0260) | 1957.9 (-35.4) | 1468.0 (-16.7) | 0.1328 |
| `c8-ndrv20` | 1.0863 (+0.0091) | 0.9631 (+0.0353) | 1944.2 (-49.1) | 1463.4 (-21.3) | 0.1232 |

1. **The slew network is one knob, and the two rows need it in opposite
   directions.** Faster N-gate slew (`c4-nsrc9`) lowers the crossover by 84 mV —
   more than the 27-44 mV the `fs100v36` crossover needs — and raises the ratio
   by 0.116 at `sf40v36`, 5.1x the deterministic margin there (1.1 - 1.0772 =
   0.023): 17 corners leave 0.9-1.1. Faster P-gate slew (`c5-psrc26`) lowers the
   ratio by 0.033 at `sf40v36` and raises the crossover 40 mV at `fs100v36`, to
   2.033 V (2 corners leave 1.3-2.0 V). The coupling is intrinsic to the
   ported topology: the rising edge is set by the P-gate slew and the falling
   edge by the N-gate slew, so the rise/fall ratio and the D+/D- crossing
   point move together. In the differential transition D+ rises while D-
   falls, and for two edges that start together the crossing sits at
   `VDD * t_fall / (t_rise + t_fall)`: a ratio above 1 puts the crossover
   below VDD / 2 and a ratio below 1 puts it above, which is the direction
   every row of the table shows (a linear-ramp picture that explains the
   sign, not the magnitude: at `fs_100c_3.60v` it gives 1.83 V against 1.99 V
   measured, the rest being the edges' relative start).
2. **The P:N lever is weakly coupled but bounded.** Each N output unit
   lowers the `fs100v36` crossover by 7-11 mV (diminishing) and costs
   +0.001 to +0.004 in the `sf40v36` ratio mean (+0.0024 per unit at m = 17),
   because the stronger N device turns on earlier while its extra gate
   capacitance slows the N-gate slew, and the two effects nearly cancel in
   the ratio. It also narrows the ratio's corner spread (0.149 to
   0.133 at m = 17) by lifting `fs100v30` more than `sf40v36`. But each unit
   lowers the low-side output resistance, and at m = 20 `rout_low` leaves
   28-44 ohm (27.70 ohm at `sf_-40c_3.60v`, 4 corners). The lever stops at about
   m = 17, where the crossover has moved -35 mV and `rout_low` has 0.26 ohm of
   margin left (the committed design has 1.42 ohm, and the poly sheet spread
   that would consume it is not in this grid: DR-0005).
3. **The area lever is not mean-neutral.** Doubling the bias / mirror chain's
   width at constant current halves its current density, which moves the means
   more than it could shrink the spread: the ratio at `sf40v36` rises 0.050
   (`c1-area2`) and the `fs100v36` crossover rises 52 mV, both past their
   bounds; at x4 the ratio's corner spread widens to 0.205. Both area candidates
   are dropped at the limit check on these figures.

### 5. Mismatch measurements (step 3)

Monte Carlo on the batch fleet through the committed `driver-matching-mismatch`
deck (`driver_mc_tb.spice`, `*_mm` sections, `vary = mismatch`, base seed 166, the
per-sample seeds derived by `klt sim`), nominal campaigns only (no control load:
the control verdicts are a property of the testbench and are in section 6). Each
campaign is one request carrying the `match` and the `xover` measurements on one
deck. The sd values are screening values: n = 100 with its chi-square interval
stated, except where n = 400 is said.

**Control.** `c0-base` at n = 100 gives ratio sd 0.0189 [0.0166, 0.0220] at
`sf40v36` and 0.0112 [0.0099, 0.0130] at `fs100v30`, against the committed
n = 400 values 0.0207 and 0.0123: inside the interval at both corners, so a
candidate's sd difference against `c0-base` is the candidate's.

### 5.1 The area candidates: sd measured at the two binding ratio corners

Both area candidates left a ratified bound at the limit check (section 3), which
drops them. They were measured under mismatch anyway, so that the area lever is
closed on its spread effect and not on the deterministic screen alone; neither is
a go candidate.

| candidate | corner | ratio mean (4 ratios) | ratio sd, mean of 4 (95 % chi-square) | sd vs `c0-base` | samples above 1.1 or below 0.9, worst ratio | jobs |
|---|---|---|---|---|---|---|
| `c0-base` | `sf40v36` | 1.0730 | 0.0189 [0.0166, 0.0220] | — | 9/100 | `klt-sim-f9feec522cbf` `klt-sim-ea33071d3cc1` `klt-sim-401147a0cc0d` `klt-sim-27e51610adc7` |
| `c1-area2` | `sf40v36` | 1.1291 | 0.0181 [0.0159, 0.0210] | -4 % | 95/100 | `klt-sim-ebcdb0dbf713` `klt-sim-880c0027a10b` `klt-sim-8ad805bcd11c` `klt-sim-8bf4e5f97a9f` |
| `c2-area4` | `sf40v36` | 1.1137 | 0.0129 [0.0113, 0.0150] | -32 % | 89/100 | `klt-sim-173976d147d1` `klt-sim-d17ba89d0bda` `klt-sim-b108f0bcd3fa` `klt-sim-8438703bd81d` |
| `c0-base` | `fs100v30` | 0.9252 | 0.0112 [0.0099, 0.0130] | — | 1/100 | `klt-sim-d9ac11d940a1` `klt-sim-7125ae5b6081` `klt-sim-502f24403000` `klt-sim-75629806ba46` |
| `c1-area2` | `fs100v30` | 0.9354 | 0.0102 [0.0089, 0.0118] | -9 % | 0/100 | `klt-sim-2c1425cf27ad` `klt-sim-1b5eb7dbb184` `klt-sim-70a2766d6271` `klt-sim-5fe16eacc027` |
| `c2-area4` | `fs100v30` | 0.9094 | 0.0072 [0.0064, 0.0084] | -35 % | 12/100 | `klt-sim-b57fa1048e00` `klt-sim-7d44f5ae0184` `klt-sim-7884f77b5ddc` `klt-sim-f299a1bfb050` |

- **The lever does cut the sd, but not soon enough.** x2 gives -4 % / -9 %,
  inside the n = 100 interval; x4 gives -32 % / -35 %, outside it. A single
  Pelgrom-scaled variance component would have to be 17 % of the total to explain
  the x2 row and 71 % to explain the x4 row, so the x4 cut is not pure area
  scaling: the re-widthed chain also changes the operating point (its mean shift,
  section 4.3), and the circuit's mismatch sensitivities with it.
- **The mean moves first and the wrong way.** At `sf40v36` the ratio mean rises
  0.056 (x2) and 0.041 (x4); at `fs100v30` it falls 0.016 (x4). 89-95 of 100
  samples leave the window at `sf40v36`, against 9 for the control.
- **Even with the mean restored, x4 falls short at the binding corner.** With
  sd 0.0129 and the committed mean 1.0765 the `sf40v36` margin to 1.1 is
  1.82 sd, a per-sample yield of 0.966 and a chance of 400/400 of about 1e-6;
  the zero-failure rule needs 0.0080 there (section 1). At `fs100v30`, 0.0072
  would be enough (needs 0.0093), which is the corner that already nearly passes.
- Crossover sd at `sf40v36` fell with the chain too (0.0179 V to 0.0126 V at x4),
  but that row already passes there.

### 5.2 The mean-moving candidates

None clears the step 1 figures, so none goes on to a mismatch measurement as a
go candidate: the slew candidates fail the limit check (section 3), and the
P:N candidates move the `sf40v36` ratio mean the wrong way (+0.0024 per N unit)
while stopping -29 mV (`c6-ndrv16`) to -35 mV (`c7-ndrv17`) short of the
-36 to -44 mV the `fs100v36` crossover needs for a coin flip to a 0.91 chance of
400/400 (section 1). They were measured anyway, to state the shortfall under
mismatch at the campaign's own n rather than estimate it.

**Crossover at `fs100v36` — nominal yield** (the control verdict is a separate
result, section 6):

| candidate | n | `vcross_rise_v`: mean, sd, samples above 2.0 V (max) | `vcross_fall_v`: mean, sd, samples above 2.0 V (max) | nominal yield rise / fall | campaign rule (0 of n) | jobs |
|---|---|---|---|---|---|---|
| committed (`c0-base`, record `20261115-172039-45b6298`) | 400 | 1.9942 V, 0.0138 V, 133/400 (2.0537 V) | 1.9942 V, 0.0142 V, 138/400 (2.0348 V) | 0.6675 / 0.6550 | fail | — |
| `c6-ndrv16` | 100 | 1.9671 V, 0.0131 V, 0/100 (1.9991 V) | 1.9685 V, 0.0134 V, 2/100 (2.0027 V) | 1.0000 / 0.9800 | fail (fall 2 of 100: CP lower 0.92962) | `klt-sim-c865eb9daa52` `klt-sim-3d1ff4dd25db` `klt-sim-552497355166` `klt-sim-fb2f47750fec` |
| `c7-ndrv17` | **400** | 1.9587 V, 0.0140 V, **1/400** (2.0194 V) | 1.9588 V, 0.0144 V, 0/400 (1.9997 V) | 0.9975 / 1.0000 | **fail** (rise 1 of 400: CP lower 0.98615 < 0.99) | `klt-sim-367b4eeb9c9b` `klt-sim-a15b84b780d6` `klt-sim-05aad4dd719c` `klt-sim-7a415e38cc60` `klt-sim-2203a6ca10e7` `klt-sim-a48ea90eac97` `klt-sim-51f66574acfd` `klt-sim-9cab2932f124` |

`c7-ndrv17` is the last point of the N-output lever before `rout_low` runs out
of room (section 3), run at the campaign's own n = 400 and seed so it compares
directly with the committed report. The re-centre is real — 399-400 of 400
samples inside against 262-267 — and it fails the campaign's rule by one sample
on `vcross_rise_v`: at 2.95 sd the chance of 400/400 was 0.50 (section 1), and
the measurement landed on the other side of it. The sd is unchanged (0.0140 V
against 0.0138 V): the lever moves the mean and nothing else.

**Ratio at `sf40v36` with the N-output candidates** (n = 100): mean 1.0813,
sd 0.0195, 16-18/100 above 1.1 (`c6-ndrv16`); mean 1.0823, sd 0.0196, 17-19/100
(`c7-ndrv17`); against mean 1.0730, sd 0.0189, 6-9/100 for `c0-base`. The
re-centre makes the matching row worse at its binding corner: the ratio mean
rises 0.008-0.009, about half the 0.023 deterministic margin, and the sd does
not move. Jobs: `klt-sim-08c28e9b96a6` `klt-sim-e9f98d18c1e0`
`klt-sim-4e01132c275c` `klt-sim-342dd0ba7337` (`c6-ndrv16`),
`klt-sim-7aea9f8a4a78` `klt-sim-a5c5ddba99ff` `klt-sim-6235bae6c867`
`klt-sim-1cbc57919604` (`c7-ndrv17`).

### 5.3 Shortfall of every candidate tested

| candidate | lever | limit check (section 3) | measured shortfall |
|---|---|---|---|
| `c1-area2` | area x2, bias chain | FAIL: ratio 1.1268 at `sf40v36`, crossover 2.0448 V at `fs100v36` | ratio mean +0.056 at `sf40v36`; sd -4 %, inside the n = 100 interval |
| `c2-area4` | area x4, bias chain | FAIL: ratio 1.1154, 0.9090; crossover 2.1631 V | ratio mean +0.041 at `sf40v36`, -0.016 at `fs100v30`; sd -32 % / -35 %, but 0.0129 > 0.0080 needed at `sf40v36` even with the mean restored |
| `c4-nsrc9` | slew, I_NSRC +1/8 | FAIL: ratio 1.1931 at `sf40v36` (17 corners) | crossover -84 mV bought with +0.116 of ratio against a 0.023 margin; not run under mismatch |
| `c5-psrc26` | slew, I_PSRC +1/25 | FAIL: crossover 2.0332 V at `fs100v36` (2 corners) | ratio -0.033 at `sf40v36` bought with +40 mV of crossover against a 6.7 mV margin; not run under mismatch |
| `c3-ndrv14` | P:N, N out m = 14 | PASS | crossover -11 mV of the -36 to -44 mV needed; ratio +0.004 at `sf40v36`; not run under mismatch |
| `c6-ndrv16` | P:N, N out m = 16 | PASS (`rout_low` 28.49 ohm) | crossover -29 mV; at `fs100v36` 2/100 above 2.0 V on `vcross_fall_v` (2.35 sd); ratio 16-18/100 above 1.1 at `sf40v36` |
| `c7-ndrv17` | P:N, N out m = 17 | PASS (`rout_low` 28.26 ohm) | crossover -35 mV; at `fs100v36` 1/400 above 2.0 V on `vcross_rise_v` (2.95 sd), `fail` by the campaign's rule; ratio 17-19/100 above 1.1 at `sf40v36` |
| `c8-ndrv20` | P:N, N out m = 20 | FAIL: `rout_low` 27.70 ohm < 28 ohm (4 corners) | crossover -49 mV is beyond what the Rout row allows; not run under mismatch |

### 6. Crossover at `fs100v36`: nominal yield and control verdict are two separate results

- **Nominal yield** is the subject of sections 3-5: the committed design puts
  133-138 of 400 samples above 2.0 V at this corner (empirical yield 0.655-0.6675).
- **Control verdict** at this corner is `not_detected` in the committed report,
  and that is a property of the testbench's 180 ohm control load, not of the
  driver's crossover mean: DR-0008 measures the controlled crossing at 1.455 V
  here, 154 mV above the 1.3 V floor, against a 27-44 mV re-centre. **DR-0008
  covers the control at both `fs100v36` and `sf40v36`** (`xover-sf40v36` also
  reads `not_detected`), and its ratification is out of this record's scope.
- Consequence for any re-centre: a driver change that raises the nominal
  crossover yield at `fs100v36` does not by itself give `xover-fs100v36` a
  working control; the report stays `unmet` until DR-0008 is ratified and the
  corner is re-recorded under the ratified control.

## Decision (proposed)

**Finding: no-go.** No lever tested makes T1 item 6 read `met`, and this
conclusion is about the candidates and levers that were run (section 3 and the
lists below), not about every possible schematic change. This record
**extends or supersedes no section** of `spec/usb2-phy.md` or
`spec/architecture.md`: the section 6 rows stand as ratified, and the one open
question it raises (point 3) is routed to the operator rather than decided here.

1. **The rise/fall matching row cannot be re-centered and the area lever, as the
   ported topology allows it to be applied, does not deliver a usable sd cut
   without moving the mean past the bound.** The two binding ratio corners sit
   0.149 apart in a 0.2 window; the slew-network knob that lowers one raises the
   other past 1.1 or below 0.9 (section 4.1); and scaling the bias chain's area
   moves the `sf40v36` ratio mean by +0.038 to +0.050, 1.7 to 2.2 times the margin, before
   any sd benefit is banked (section 4.3, section 5). The shortfall is
   measured, not estimated: with the means fixed the `sf40v36` sd must fall
   from 0.0207 to 0.0080 for a coin-flip chance of 400/400.
2. **The `fs100v36` crossover row can be re-centered, but not far enough to
   pass the campaign's rule, and the re-centre costs Rout margin.** The N-output
   lever reaches -29 mV (m = 16) to -35 mV (m = 17) before `rout_low` runs out
   of room (section 4.2); section 5 states what that buys under mismatch at the
   campaign's own n. It does not fix the control (section 6).
3. **The acceptance-basis question goes to the operator.** Nothing in this
   record relaxes a target. The operator picks; the options are laid out so the
   pick can be recorded by number.
   - **Option A: keep the basis as it stands** (0.99 at 95 % confidence, zero
     failures in 400, local mismatch stacked on the four binding global
     corners). Then item 6 stays `unmet` until the driver's edge-rate control is
     redesigned so the ratio's corner spread and mismatch sd both fall — a
     topology change (a lever this study did not test, listed below), with its
     own issue and the full re-mint cost (item 1 attestation, layout, DRC / LVS /
     ERC, #404 PEX, the 45- and 225-point records, the four mismatch corners).
     Nothing in this record is wasted under A: it is the baseline that redesign
     is measured against.
   - **Option B: re-rule the acceptance basis for the matching row.** The
     ratified spec gives a deterministic bound ("matched to within 10 %"), which
     the committed design meets on all 45 corners with 0.023-0.028 margin;
     the 0.99-at-mismatch target is a verification choice in `mc.json` and
     `sim/README.md`. A ruling could (B1) grade the matching row at the 45-point
     deterministic grid and carry mismatch as recorded engineering data, (B2)
     keep the mismatch gate at `tt` only (which passes 400/400), or (B3) keep
     the gate at the binding corners but grade at the 99 % quantile instead of
     zero-failures-in-400 (which still fails today: 1.0765 + 2.326 x 0.0207 =
     1.1247 > 1.1, so B3 alone changes nothing until the sd also falls). Each
     of B1-B3 is a relaxation of a verification choice, never of a spec row,
     and is the operator's to make.
   - **Option C: re-center the crossover only** (N output m 13 -> 17), as
     a bounded change that raises the `fs100v36` nominal yield from 0.66 to
     0.9975-1.0 and none of the other figures. It still fails the campaign's
     rule there (399 of 400 on `vcross_rise_v`, section 5.2), stales the same
     evidence as A's redesign, makes the matching row worse at `sf40v36`
     (17-19 of 100 above 1.1 against 6-9), consumes 1.2 of the 1.4 ohm
     `rout_low` margin before resistor spread (DR-0005), and still needs DR-0008
     for the control. Ranked last: it pays the full re-mint cost and no row
     changes verdict.

Every numeric value in sections 3-5 is an **exploration figure** from
mismatch-free (section 3) or reduced-n (section 5) runs on the committed
benches. None is a recorded signoff result, and nothing under `design/` changed,
so no evidence was re-minted.

## Alternatives considered

- **Redesign the driver's edge-rate control now** (a replica or feedback scheme
  that sets the gate slew from the output device's own current, so the ratio
  stops following the P/N corner) — the one lever that attacks the 0.149 corner
  spread itself. Not taken here: issue #860 scoped the study to device-level
  levers on the committed schematic, and the downstream cost is the full re-mint
  (Context). It is the natural owner of Option A's follow-up issue.
- **Re-center the ratio with the slew network** — rejected by measurement:
  every direction that helps one binding corner puts 17 corners (`c4-nsrc9`) or
  the crossover (`c5-psrc26`) outside a ratified bound (section 4.1).
- **Scale the bias chain's area to cut the sd** — rejected by measurement: the
  mean moves first (section 4.3) and both candidates leave a ratified bound at
  the limit check. Section 5 measures what the scaling does to the sd anyway, so
  the lever is closed on evidence rather than on the deterministic screen alone.
- **Scale the N output to re-center the crossover further** (m >= 20) —
  rejected by measurement: `rout_low` leaves 28-44 ohm (section 3, static).
- **Change `mc.json` corners, target yield or the manifest to make the item
  pass** — not a Builder's change: it is the verification-basis ruling this
  record routes to the operator (Option B).
- **Drop the four failing citations** — rejected: the reports are hash-pinned
  append-only evidence of failure and the item must read `unmet` while they stand.

## Levers not tested

A no-go is a finding about what was run. These were not run, and this record
does not call the basis unreachable on their account:

- **Gate-kick asymmetry** (`XMP_KICK1N/2N`, `XMN_KICK1/2`, the replica devices
  `XMP_KREP` / `XMN_KREPN` and their bias `XMP_KBIASN` / `XMN_KBIAS`): the kick
  sets how quickly each gate reaches threshold, so it should shift the
  edges' relative start (the crossover) more than their 10-90 % slope (the
  ratio). It is the one untested knob that might decouple the two rows on the
  committed schematic. Inferred from the topology, not simulated.
- **The Miller capacitors alone** (`XCP` 42x42, `XCN` 24x24 um): they set the
  same I/C slew as the current sources and are expected to couple the same way;
  they were not varied separately.
- **Area on any device other than the bias / mirror chain** (the output devices,
  the predriver, the kick devices), and **area scaling at constant current
  density** (area and bias current scaled together with the Miller capacitors,
  which keeps the mean but is a larger change).
- **A multi-knob search** (for example area x2 plus a slew re-centering to
  undo its mean shift): two more 45-point dimensions than this study ran.
- **Resistor and MIM process spread** on any candidate (DR-0005's 225-point
  matrix): the static bench here is the 45-point grid, which loads typical
  passive parameters; `rout_low` margins below 1 ohm (section 3) are before
  that spread.
- **Mismatch at any corner other than the two binding ratio corners and
  `fs100v36`**, in particular the 45-point grid's lowest crossover corner
  `sf_-40c_3.00v`, where the re-centered candidates move the crossover toward
  the 1.3 V floor and no sd exists.

## Consequences

- **Nothing is re-minted and nothing is relaxed.** `design/`, `spec/usb2-phy.md`,
  `signoff/block-manifest.json`, `sim/driver-matching-mismatch/testbench/` and
  every record are byte-identical; `python3 signoff/check.py --pins-only`
  passes. Item 6 keeps reading `unmet` / `check_failed` on its four failing
  citations.
- **What becomes possible:** the operator has a measured basis for the ruling
  (Options A-C), and a redesign (Option A) starts from a quantified target —
  the `sf40v36` ratio sd must reach about 0.008 with the mean fixed, or the
  0.149 corner spread must shrink by 0.026 at the 99 % quantile — plus a
  control harness (the `c0-base` reproduction) to measure itself against.
- **What does not change by itself:** the `fs100v36` crossover control. Even if
  the nominal crossover yield is re-centered, `xover-fs100v36` needs DR-0008
  ratified and the corner re-recorded; DR-0008 covers the control at both
  `fs40v36` and `fs100v36`.
- **Cost of this study:** 18 deterministic 45-point batch jobs (about 3-8 min
  each on `c7i.4xlarge` / `m7i.4xlarge`) and the Monte Carlo jobs of section 5, on the Spot
  fleet; no local grid was run. The exploration decks, requests and reports
  are kept under `sim/.work/` (gitignored) on the Builder's host and are not
  committed; every figure above is re-derivable from the job ids through
  `klt sim <request> --attach <job id>` or by re-applying the transforms of
  section 3 to the committed netlist.
- **Limits of these figures.** (1) Schematic level: no extracted parasitics, no
  pad, no ESD. (2) Section 3 is mismatch-free; section 5's sd values are
  reduced-n screening values with the stated intervals, not the campaign's
  n = 400 except where said. (3) The 45-point grid carries no resistor or MIM
  process spread. (4) Client and fleet runner klt revisions differ
  (`0.10.11.dev31` against `0.10.0`, `runner_compatibility: match`), the same
  skew the committed records carry.

## Appendix: re-deriving section 1 from the committed reports

Stdlib only; run from the repository root. It prints the table of section 1,
both feasibility figures and the pass-rule bounds.

```python
# Re-derives section 1 from the committed reports. Stdlib only; run from the repository root.
import json, math
from pathlib import Path
EV = Path("signoff/evidence/item6-driver-pullup-store-pinned")
Z = 2.3263478740408408  # 99 % one-sided normal quantile
def rows(stem):
    return [dict(name=m["name"], mean=m["distribution"]["mean"], sd=m["distribution"]["stddev"],
                 emp=m["yield"]["empirical"]["estimate"], lo=m["yield"]["empirical"]["confidence_interval"]["low"],
                 out=m["n"] - round(m["yield"]["empirical"]["estimate"] * m["n"]),
                 ctl=m["negative_control"]["verdict"], st=m["status"])
            for m in json.load(open(EV / f"{stem}.yield.json"))["measurements"]]
def cp_low(k, n, a=0.05):  # Clopper-Pearson lower bound: p with P(X >= k | p) = a/2, X ~ Bin(n, p)
    sf = lambda p: sum(math.comb(n, i) * p**i * (1 - p)**(n - i) for i in range(k, n + 1))
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if sf(mid) < a / 2 else (lo, mid)
    return lo
def p400(z):  # chance that 400 of 400 samples land inside a bound z sd from the mean
    p = 0.5 * (1 + math.erf(z / math.sqrt(2))); return p, p**400
for s in ("match-sf40v36", "match-fs100v30", "xover-fs100v36", "xover-sf40v36"):
    for r in rows(s): print(f"{s:14s} {r['name']:13s} mean={r['mean']:.4f} sd={r['sd']:.4f} out={r['out']:3d} emp={r['emp']:.4f} CP_low={r['lo']:.5f} control={r['ctl']} {r['st']}")
hi = max(rows("match-sf40v36"), key=lambda r: r["mean"] + Z * r["sd"])   # binding high side
lo = min(rows("match-fs100v30"), key=lambda r: r["mean"] - Z * r["sd"])  # binding low side
spread, sds = hi["mean"] - lo["mean"], hi["sd"] + lo["sd"]
print(f"matching: spread {spread:.4f} + z(sd+sd) {Z * sds:.4f} = {spread + Z * sds:.4f} vs window 0.2 -> excess {spread + Z * sds - 0.2:.4f}")
print(f"  sd sum must fall {sds:.4f} -> {(0.2 - spread) / Z:.4f} (x{(0.2 - spread) / Z / sds:.3f}; Pelgrom area x{(sds / ((0.2 - spread) / Z))**2:.2f})")
for z in (Z, 2.928, 3.5):
    print(f"  z={z}: sd ceiling sf40v36 {(1.1 - hi['mean']) / z:.4f} (cut {1 - (1.1 - hi['mean']) / z / hi['sd']:.0%}), fs100v30 {(lo['mean'] - 0.9) / z:.4f} (cut {1 - (lo['mean'] - 0.9) / z / lo['sd']:.0%}); P(400/400)={p400(z)[1]:.3f}")
x = max(rows("xover-fs100v36"), key=lambda r: r["mean"] + Z * r["sd"])
print(f"crossover fs100v36: mean {x['mean']:.4f}, sd {x['sd']:.4f}; shift needed " + ", ".join(f"{1000 * (x['mean'] - (2.0 - z * x['sd'])):.1f} mV at z={z}" for z in (Z, 2.928, 3.5)))
print("pass rule: CP lower bound", " ".join(f"{k}/400 -> {cp_low(k, 400):.5f}" for k in (400, 399, 397, 396)))
```

Output on 2026-12-21 against `65bbf64f`, the tree the study ran on, identical
on `36d67678` (abridged to the binding rows):

```
match-sf40v36  trf_x2_ratio  mean=1.0765 sd=0.0207 out= 51 emp=0.8725 CP_low=0.83579 control=detected fail
match-fs100v30 trf_dp_ratio  mean=0.9272 sd=0.0123 out=  4 emp=0.9900 CP_low=0.97460 control=detected fail
xover-fs100v36 vcross_fall_v mean=1.9942 sd=0.0142 out= 138 emp=0.6550 CP_low=0.60615 control=not_detected fail
xover-sf40v36  vcross_fall_v mean=1.7612 sd=0.0193 out=   0 emp=1.0000 CP_low=0.99082 control=not_detected pass
matching: spread 0.1492 + z(sd+sd) 0.0766 = 0.2259 vs window 0.2 -> excess 0.0259
  sd sum must fall 0.0329 -> 0.0218 (x0.662; Pelgrom area x2.28)
  z=2.326: sd ceiling sf40v36 0.0101 (cut 51%), fs100v30 0.0117 (cut 5%); P(400/400)=0.018
  z=2.928: sd ceiling sf40v36 0.0080 (cut 61%), fs100v30 0.0093 (cut 24%); P(400/400)=0.505
  z=3.5:   sd ceiling sf40v36 0.0067 (cut 67%), fs100v30 0.0078 (cut 37%); P(400/400)=0.911
crossover fs100v36: mean 1.9942, sd 0.0142; shift needed 27.3 mV at z=2.326, 35.8 mV at z=2.928, 44.0 mV at z=3.5
pass rule: CP lower bound 400/400 -> 0.99082 399/400 -> 0.98615 397/400 -> 0.97824 396/400 -> 0.97460
```
