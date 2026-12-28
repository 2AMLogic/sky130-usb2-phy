# 0019: Driver matching and crossover miss the yield target — schematic-level levers studied, no lever tested closes the gap

- **Status**: proposed. It changes no ratified target: `spec/usb2-phy.md` section 6
  ("matched to within 10%", "1.3-2.0 V"), `sim/driver-matching-mismatch/testbench/mc.json`,
  `signoff/block-manifest.json`, `design/` and every committed record are untouched.
  It records a measured feasibility result and routes one question to the operator.
- **Date**: 2026-12-21; figures reconciled against all 62 original worker
  reports on 2026-12-28 (appendix).
- **Decided by**: proposed by the Builder agent, issue #860. Needs operator
  ratification (precedent: DR-0004, 0005, 0008).
- **Related**: #860 (this study), #40 and #23 (T1 item 6, "Where status lives"),
  #223 (the campaign that recorded the failures), #307 / DR-0008 (the crossover
  negative control), #404 (PEX, which a driver change would stale),
  `signoff/evidence/item6-driver-pullup-store-pinned/` (the four unmet citations),
  `design/netlist/differential_driver.spice` (the circuit studied, unchanged),
  `sim/driver-signal-quality/`, `sim/driver-static/`,
  `sim/driver-matching-mismatch/` (the three benches used, unchanged).

## Context

T1 item 6 (analog) grades `unmet` / `check_failed` on four citations.
The two matching reports and `xover-fs100v36` have top-level status `fail`.
The fourth, `xover-sf40v36`, passes nominal yield on both directions, but
its negative control is `not_detected`, so its citation is unmet.
See `signoff/evidence/item6-driver-pullup-store-pinned/README.md`.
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
- **A common shift alone cannot meet the modelled 99 % bounds at the measured spreads.** With `mean_sf40v36 = 1.0765`,
  `mean_fs100v30 = 0.9272` the corner-to-corner spread of the ratio's mean is
  0.1492 against a 0.2 window. At the 99 % quantile the two corners need
  `(0.1492) + 2.326 (0.0207 + 0.0123) = 0.2259 <= 0.2`: an excess of 0.026. A
  common shift of the mean moves both corners the same way, so only a cut in sd
  closes it: `sd_sf + sd_fs` from 0.0329 to at most 0.0218 (x0.66) at the quantile,
  or per-corner `sd_sf40v36 <= 0.0080` and `sd_fs100v30 <= 0.0093` for a coin-flip
  chance of 400/400 (cuts of 61 % and 24 %). By Pelgrom scaling a 0.66x cut needs
  about 2.3x the gate area on whichever devices dominate; which devices dominate
  has not been measured; section 5.1 measures what scaling that chain does to the sd.

For a single ratio with independent normal draws, the two-sided 95 % interval
for its population SD is the sample SD times [0.878, 1.162] at n = 100 or
[0.935, 1.075] at n = 400. The four ratios share edge measurements. Each
interval applies to one ratio individually.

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
- **Control.** On the unchanged netlist, the exploration reported D+ ratios of
  0.9279–1.0772 and rising crossings of 1.4847–1.9933 V. These agree to the
  quoted precision with the corresponding measurements in 45-point record
  `20261122-153200-e260498`. Across all four graded ratios and both crossings,
  that record gives 0.927808–1.0772 and 1.48444–1.9933 V. Section 3 names the
  measurements responsible for these extrema.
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

The control's complete 45-point extrema come from committed record
`20261122-153200-e260498`. The exploration control (`klt-sim-c242eaf4bdd6`)
passes 45/45. Its rise and fall ranges are 8.69–11.23 and 8.43–11.70 ns.

| Control, all graded measurements | Minimum (measurement, corner) | Maximum (measurement, corner) |
|---|---|---|
| Matching ratio | 0.927808 (`trf_dm_ratio` and `trf_x1_ratio`, `fs_100c_3.00v`) | 1.0772 (`trf_dp_ratio`, `sf_-40c_3.60v`) |
| Crossover (V) | 1.48444 (`vcross_fall_v`, `sf_-40c_3.00v`) | 1.9933 (`vcross_rise_v`, `fs_100c_3.60v`) |

The candidate extrema below cover all four graded ratios and both crossing
directions over the 45 corners, read from each job's worker report. Each names
the measurement and corner; `dp/x2` means `trf_dp_ratio` and `trf_x2_ratio`
tie, `rise` / `fall` mean `vcross_rise_v` / `vcross_fall_v`. Rise and fall times
are quoted as ranges.

| candidate | ratio min (measurement, corner) | ratio max (measurement, corner) | crossover min, V (measurement, corner) | crossover max, V (measurement, corner) | rise / fall (ns) | limit check | job ID |
|---|---|---|---|---|---|---|---|
| `c1-area2` | 0.9339 (`dm`, `fs_100c_3.00v`) | **1.1268** (`dp/x2`, `sf_-40c_3.60v`) | 1.4950 (`fall`, `sf_-40c_3.00v`) | **2.0448** (`rise`, `fs_100c_3.60v`) | 7.83-10.00 / 7.46-10.08 | FAIL 39/45: ratio > 1.1 on 1 corner, crossover > 2.0 V on 5 | `klt-sim-1956afd9710a` |
| `c2-area4` | **0.9090** (`dm`, `ss_100c_3.00v`) | **1.1154** (`dp`, `sf_-40c_3.60v`) | 1.5822 (`fall`, `sf_-40c_3.00v`) | **2.1631** (`rise`, `ss_100c_3.60v`) | 6.87-8.44 / 6.46-9.22 | FAIL 33/45: ratio outside on 1 corner, crossover > 2.0 V on 11 | `klt-sim-1cc9d1a8a4c3` |
| `c3-ndrv14` | 0.9363 (`dm/x1`, `fs_100c_3.00v`) | 1.0811 (`dp/x2`, `sf_-40c_3.60v`) | 1.4787 (`fall`, `sf_-40c_3.00v`) | 1.9819 (`rise`, `fs_100c_3.60v`) | 8.69-11.23 / 8.36-11.67 | PASS 45/45 | `klt-sim-29a364f67300` |
| `c4-nsrc9` | **1.0017** (`dm`, `ss_100c_3.00v`) | **1.1931** (`dp/x2`, `sf_-40c_3.60v`) | 1.3983 (`fall`, `sf_-40c_3.00v`) | 1.9094 (`rise`, `fs_100c_3.60v`) | 8.69-11.23 / 7.76-10.59 | FAIL 28/45: ratio > 1.1 on 17 corners | `klt-sim-556277286e56` |
| `c5-psrc26` | **0.9020** (`dm/x1`, `fs_100c_3.00v`) | 1.0440 (`dp/x2`, `sf_-40c_3.60v`) | 1.5187 (`fall`, `sf_-40c_3.00v`) | **2.0332** (`rise`, `fs_100c_3.60v`) | 8.45-10.85 / 8.42-11.67 | FAIL 43/45: crossover > 2.0 V on 2 corners | `klt-sim-388fb084066f` |
| `c6-ndrv16` | 0.9491 (`dm/x1`, `fs_100c_3.00v`) | 1.0856 (`dp/x2`, `sf_-40c_3.60v`) | 1.4705 (`fall`, `sf_-40c_3.00v`) | 1.9644 (`rise`, `fs_100c_3.60v`) | 8.70-11.23 / 8.26-11.65 | PASS 45/45 | `klt-sim-244e25cbbc18` |
| `c7-ndrv17` | 0.9519 (`dm`, `fs_27c_3.00v`) | 1.0871 (`dp/x2`, `sf_27c_3.60v`) | 1.4678 (`fall`, `sf_-40c_3.00v`) | 1.9579 (`rise`, `fs_100c_3.60v`) | 8.70-11.24 / 8.22-11.65 | PASS 45/45 | `klt-sim-7a26422d1a27` |
| `c8-ndrv20` | 0.9554 (`dm`, `fs_-40c_3.00v`) | 1.0912 (`dp/x2`, `sf_27c_3.60v`) | 1.4631 (`fall`, `sf_-40c_3.00v`) | 1.9442 (`rise`, `fs_100c_3.60v`) | 8.70-11.24 / 8.15-11.67 | PASS 45/45 | `klt-sim-a16fbfc66e92` |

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

Binding-corner shifts against the control for `trf_dp_ratio` and `vcross_rise_v`:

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

1. **The two tested slew changes trade matching against crossover.** Faster N-gate slew (`c4-nsrc9`) lowers the crossover by 84 mV —
   more than the 27-44 mV the `fs100v36` crossover needs — and raises the ratio
   by 0.116 at `sf40v36`, 5.1x the deterministic margin there (1.1 - 1.0772 =
   0.023): 17 corners leave 0.9-1.1. Faster P-gate slew (`c5-psrc26`) lowers the
   ratio by 0.033 at `sf40v36` and raises the crossover 40 mV at `fs100v36`, to
   2.033 V (2 corners leave 1.3-2.0 V). For these two changes, the rising edge is set by the P-gate slew and the falling
   edge by the N-gate slew, so the rise/fall ratio and the D+/D- crossing
   point move together. In the differential transition D+ rises while D-
   falls, and for two edges that start together the crossing sits at
   `VDD * t_fall / (t_rise + t_fall)`: a ratio above 1 puts the crossover
   below VDD / 2 and a ratio below 1 puts it above, which is the direction
   every row of the table shows (a linear-ramp picture that explains the
   sign, not the magnitude: at `fs_100c_3.60v` it gives 1.83 V against 1.99 V
   measured, the rest being the edges' relative start).
2. **Increasing N output strength shifts crossover and consumes Rout margin.**
   Going from m = 13 to m = 17 lowers the `fs100v36` crossing by 35.4 mV
   and raises the D+ ratio by 0.0094 at `sf40v36`. It raises the `fs100v30`
   ratio by 0.0260, narrowing the spread between the two corners from 0.149
   to 0.133. At m = 20, four points fall below the 28 ohm Rout limit,
   reaching 27.70 ohm at `sf_-40c_3.60v`. Of the N-output settings tested,
   m = 17 is the highest that passes both deterministic benches. It shifts crossover by -35 mV and leaves 0.26 ohm of margin, against
   1.42 ohm for the committed design. Settings 18 and 19 were not measured.
   This grid uses typical poly sheet resistance (DR-0005).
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
deck. The n = 100 runs screen candidates. The campaign grade uses n = 400.

**Reference for each ratio.** The committed `match-sf40v36.yield.json` and
`match-fs100v30.yield.json` give the following n = 400 sample SDs. Brackets
give the individual normal-model 95 % intervals from section 1.

| Ratio | `sf40v36` SD [95 % CI] | `fs100v30` SD [95 % CI] |
|---|---|---|
| `trf_dp_ratio` | 0.02053 [0.01920, 0.02206] | 0.01227 [0.01148, 0.01319] |
| `trf_dm_ratio` | 0.02010 [0.01880, 0.02160] | 0.01183 [0.01106, 0.01271] |
| `trf_x1_ratio` | 0.02014 [0.01884, 0.02164] | 0.01194 [0.01116, 0.01283] |
| `trf_x2_ratio` | 0.02067 [0.01933, 0.02222] | 0.01227 [0.01147, 0.01318] |

### 5.1 The area candidates: sd measured at the two binding ratio corners

Both area candidates left a ratified bound at the limit check (section 3), which
drops them. The mismatch runs also measured how the widths affect spread.

| candidate | corner | ratio mean (4 ratios) | ratio sd, mean of 4 (descriptive) | sd vs `c0-base` | samples above 1.1 or below 0.9, worst ratio | jobs |
|---|---|---|---|---|---|---|
| `c0-base` | `sf40v36` | 1.0730 | 0.0189 | — | 9/100 | `klt-sim-f9feec522cbf` `klt-sim-ea33071d3cc1` `klt-sim-401147a0cc0d` `klt-sim-27e51610adc7` |
| `c1-area2` | `sf40v36` | 1.1291 | 0.0181 | -4 % | 95/100 | `klt-sim-ebcdb0dbf713` `klt-sim-880c0027a10b` `klt-sim-8ad805bcd11c` `klt-sim-8bf4e5f97a9f` |
| `c2-area4` | `sf40v36` | 1.1137 | 0.0129 | -32 % | 89/100 | `klt-sim-173976d147d1` `klt-sim-d17ba89d0bda` `klt-sim-b108f0bcd3fa` `klt-sim-8438703bd81d` |
| `c0-base` | `fs100v30` | 0.9252 | 0.0112 | — | 1/100 | `klt-sim-d9ac11d940a1` `klt-sim-7125ae5b6081` `klt-sim-502f24403000` `klt-sim-75629806ba46` |
| `c1-area2` | `fs100v30` | 0.9354 | 0.0102 | -9 % | 0/100 | `klt-sim-2c1425cf27ad` `klt-sim-1b5eb7dbb184` `klt-sim-70a2766d6271` `klt-sim-5fe16eacc027` |
| `c2-area4` | `fs100v30` | 0.9094 | 0.0072 | -35 % | 12/100 | `klt-sim-b57fa1048e00` `klt-sim-7d44f5ae0184` `klt-sim-7884f77b5ddc` `klt-sim-f299a1bfb050` |

Per-ratio sample SD at n = 100 with its individual 95 % interval (section 1
factors), from the worker reports:

| corner | ratio | `c0-base` | `c1-area2` | `c2-area4` |
|---|---|---|---|---|
| `sf40v36` | `trf_dp_ratio` | 0.0192 [0.0168, 0.0222] | 0.0184 [0.0162, 0.0214] | 0.0134 [0.0117, 0.0155] |
| `sf40v36` | `trf_dm_ratio` | 0.0186 [0.0163, 0.0216] | 0.0177 [0.0155, 0.0206] | 0.0124 [0.0109, 0.0144] |
| `sf40v36` | `trf_x1_ratio` | 0.0186 [0.0164, 0.0216] | 0.0183 [0.0161, 0.0213] | 0.0134 [0.0117, 0.0155] |
| `sf40v36` | `trf_x2_ratio` | 0.0193 [0.0170, 0.0224] | 0.0178 [0.0157, 0.0207] | 0.0124 [0.0109, 0.0145] |
| `fs100v30` | `trf_dp_ratio` | 0.0114 [0.0100, 0.0132] | 0.0105 [0.0092, 0.0122] | 0.0075 [0.0066, 0.0087] |
| `fs100v30` | `trf_dm_ratio` | 0.0111 [0.0097, 0.0128] | 0.0099 [0.0087, 0.0114] | 0.0070 [0.0062, 0.0082] |
| `fs100v30` | `trf_x1_ratio` | 0.0110 [0.0097, 0.0128] | 0.0103 [0.0091, 0.0120] | 0.0075 [0.0066, 0.0087] |
| `fs100v30` | `trf_x2_ratio` | 0.0114 [0.0100, 0.0133] | 0.0100 [0.0088, 0.0116] | 0.0070 [0.0061, 0.0081] |

- The average of the four sample SDs falls 4 % / 9 % at x2 and 32 % / 35 % at
  x4 at the two corners. The ratios on a draw share rise and fall
  measurements, so the average has no interval of its own.
- **The mean moves first and the wrong way.** At `sf40v36` the ratio mean rises
  0.056 (x2) and 0.041 (x4); at `fs100v30` it falls 0.016 (x4). 89-95 of 100
  samples leave the window at `sf40v36`, against 9 for the control.
- **Restored-mean model for x4** (hypothetical: no such candidate was built). The
  model probability of 400/400 for one ratio with SD `s` and mean `mu` is
  `[Phi((1.1-mu)/s) - Phi((0.9-mu)/s)]^400`. With the x4 SD of the binding
  ratio at its baseline mean: at `sf40v36` (`trf_x2_ratio`, `s` = 0.01245,
  `mu` = 1.07648) it is 7e-6 (5e-10 to 0.002 over the SD interval); at
  `fs100v30` (`trf_dp_ratio`, `s` = 0.00751, `mu` = 0.92724) it is 0.94 (0.70 to
  0.99). The `sf40v36` SD interval lies wholly above the 0.0080 of section 1.
  A further common mean shift of about -0.008, splitting the 0.149 corner
  separation evenly in sd units (2.55 sd each side), would give about 0.11 per
  corner. So even with x4 area and the means restored, the model does not
  predict a likely 400/400. The empirical grade depends on the count inside the
  window.
- Crossover sd at `sf40v36` fell with the chain too (0.0179 V to 0.0126 V at x4),
  but that row already passes there.

### 5.2 The mean-moving candidates

Both slew candidates exceed a deterministic limit (section 3). At m = 16
and 17 the N-output candidates raise the binding `sf40v36` D+ ratio and
lower the `fs100v36` rising crossing by 29 and 35 mV respectively.
At the baseline crossover SD, section 1 models shifts of 36 and 44 mV for
roughly 50 % and 91 % chances of 400/400. Section 5.2 compares those estimates
with the observed samples.

**Crossover at `fs100v36` — nominal yield** (the control verdict is a separate
result, section 6):

| candidate | n | `vcross_rise_v`: mean, sd, samples above 2.0 V (max) | `vcross_fall_v`: mean, sd, samples above 2.0 V (max) | nominal yield rise / fall | screen or n = 400 grade | jobs |
|---|---|---|---|---|---|---|
| committed (`c0-base`, record `20261115-172039-45b6298`) | 400 | 1.9942 V, 0.0138 V, 133/400 (2.0537 V) | 1.9942 V, 0.0142 V, 138/400 (2.0348 V) | 0.6675 / 0.6550 | fail | — |
| `c6-ndrv16` | 100 | 1.9671 V, 0.0131 V, 0/100 (1.9991 V) | 1.9685 V, 0.0134 V, 2/100 (2.0027 V) | 1.0000 / 0.9800 | screen only (98/100 lower bound 0.92962, 100/100 lower bound 0.96378) | `klt-sim-c865eb9daa52` `klt-sim-3d1ff4dd25db` `klt-sim-552497355166` `klt-sim-fb2f47750fec` |
| `c7-ndrv17` | **400** | 1.9587 V, 0.0140 V, **1/400** (2.0194 V) | 1.9588 V, 0.0144 V, 0/400 (1.9997 V) | 0.9975 / 1.0000 | **fail** (rise 1 of 400: CP lower 0.98615 < 0.99) | `klt-sim-367b4eeb9c9b` `klt-sim-a15b84b780d6` `klt-sim-05aad4dd719c` `klt-sim-7a415e38cc60` `klt-sim-2203a6ca10e7` `klt-sim-a48ea90eac97` `klt-sim-51f66574acfd` `klt-sim-9cab2932f124` |

Even 100/100 gives a two-sided 95 % Clopper–Pearson lower bound of
`0.025**(1/100) = 0.96378`. The m = 16 run measures the direction and size
of the shift. Only m = 17, the highest passing setting tested on the two
deterministic benches, was screened for crossover at n = 400 / seed 166.
The eight worker reports hold 400 distinct samples: 399/400 on the rising
crossing (sample 365 at 2.01941 V) and 400/400 on the falling crossing. The
rising result falls one sample short of the campaign rule (appendix).

**Ratio at `sf40v36` with the N-output candidates.** Per ratio, the sample SD
is 0.0191-0.0198 (`c6-ndrv16`) and 0.0193-0.0200 (`c7-ndrv17`), with individual
95 % intervals inside 0.0168-0.0232. The following means and
SDs are averages across the four ratios (n = 100 per ratio): mean 1.0813,
sd 0.0195, 16-18/100 above 1.1 (`c6-ndrv16`); mean 1.0823, sd 0.0196, 17-19/100
(`c7-ndrv17`); against mean 1.0730, sd 0.0189, 6-9/100 for `c0-base`. The
re-centre makes the matching row worse at its binding corner: the ratio mean
rises 0.008–0.009 and the average SD rises 0.0006–0.0007. Jobs: `klt-sim-08c28e9b96a6` `klt-sim-e9f98d18c1e0`
`klt-sim-4e01132c275c` `klt-sim-342dd0ba7337` (`c6-ndrv16`),
`klt-sim-7aea9f8a4a78` `klt-sim-a5c5ddba99ff` `klt-sim-6235bae6c867`
`klt-sim-1cbc57919604` (`c7-ndrv17`).

### 5.3 Shortfall of every candidate tested

| candidate | lever | limit check (section 3) | measured shortfall |
|---|---|---|---|
| `c1-area2` | area x2, bias chain | FAIL: ratio 1.1268 at `sf40v36`, crossover 2.0448 V at `fs100v36` | ratio mean +0.056 at `sf40v36`; four-ratio average SD fell 4 % at that corner |
| `c2-area4` | area x4, bias chain | FAIL: ratio 1.1154, 0.9090; crossover 2.1631 V | ratio mean +0.041 at `sf40v36`, -0.016 at `fs100v30`; four-ratio average SD fell 32 % / 35 % |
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

1. **Both slew changes moved the two binding D+ ratios in the same direction.**
   `c4-nsrc9` raised both ratios and exceeded 1.1 at 17 corners.
   `c5-psrc26` lowered both, with a range over all four ratios of
   0.9020–1.0440. Its failing
   measurement was crossover at 2.0332 V. Both area changes also exceeded
   a deterministic limit at `sf40v36` (section 3).
2. **Increasing N output strength improved crossover at a cost in Rout.**
   At m = 17 the shift was -35 mV and the rising yield was 399/400.
   The minimum `rout_low` was 28.26 ohm there and 27.70 ohm at m = 20,
   below the 28 ohm limit. The boundary between those settings is unmeasured.
   Control detection is a separate requirement (section 6).
3. **The acceptance-basis question goes to the operator.** Nothing in this
   record relaxes a target. The operator picks; the options are laid out so the
   pick can be recorded by number.
   - **Option A: keep the basis as it stands** (0.99 at 95 % confidence, zero
     failures in 400, local mismatch stacked on the four binding global
     corners). Item 6 stays unmet on the current evidence. Candidates include
     gate-kick asymmetry, combined sizing and slew changes, or a redesign of
     edge-rate control. A schematic change carried forward would require a
     new item 1 attestation, layout, DRC / LVS / ERC, #404 PEX, the 45- and
     225-point records and the four mismatch corners.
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
     0.9975-1.0 in the reported sample. It still fails the campaign's
     rule there (399 of 400 on `vcross_rise_v`, section 5.2), stales the same
     evidence as A's redesign, makes the matching row worse at `sf40v36`
     (17-19 of 100 above 1.1 against 6-9), consumes 1.2 of the 1.4 ohm
     `rout_low` margin before resistor spread (DR-0005), and still needs DR-0008
     for the control. Ranked last: it pays the full re-mint cost and no row
     changes verdict.

The candidate results in sections 3–5 are exploration figures from the
45-point grid, the n = 100 screens and the n = 400 crossover run. The
cited committed records supply the baseline signoff comparisons.

## Alternatives considered

- **Redesign the driver's edge-rate control.** A replica or feedback scheme
  could reduce the ratio's sensitivity to the P/N corner. This is one possible
  follow-up under Option A. Gate-kick asymmetry and combined device changes
  also remain open.
- **Re-center the ratio with the tested slew changes.** `c4-nsrc9` breaches
  the upper ratio bound and `c5-psrc26` breaches the upper crossover bound
  (section 4).
- **Scale the bias chain's area to cut the sd** — rejected by measurement: the
  mean moves first (section 4.3) and both candidates leave a ratified bound at
  the limit check. Section 5 gives the mismatch screening results for those
  two candidates.
- **Scale the N output to m = 20** —
  rejected by measurement: `rout_low` leaves 28-44 ohm (section 3, static).
- **Change `mc.json` corners, target yield or the manifest to make the item
  pass** — not a Builder's change: it is the verification-basis ruling this
  record routes to the operator (Option B).
- **Drop the four unmet citations** — rejected: the reports are hash-pinned
  append-only evidence of failure and the item must read `unmet` while they stand.

## Levers not tested

A no-go is a finding about what was run. These were not run, and this record
does not call the basis unreachable on their account:

- **Gate-kick asymmetry** (`XMP_KICK1N/2N`, `XMN_KICK1/2`, the replica devices
  `XMP_KREP` / `XMN_KREPN` and their bias `XMP_KBIASN` / `XMN_KBIAS`): the kick
  sets how quickly each gate reaches threshold, so it should shift the
  edges' relative start (the crossover) more than their 10-90 % slope (the
  ratio). This possible way to adjust the two rows independently remains untested.
- **The Miller capacitors alone** (`XCP` 42x42, `XCN` 24x24 um): they set the
  same I/C slew as the current sources and are expected to couple the same way;
  they were not varied separately.
- **Area on any device other than the bias / mirror chain** (the output devices,
  the predriver, the kick devices), and **area scaling at constant current
  density** (area and bias current scaled together with the Miller capacitors,
  which keeps the mean but is a larger change; section 5.1 models what x4
  spread with restored means would give).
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
  passes. Item 6 keeps reading `unmet` / `check_failed` on its four unmet
  citations.
- The control quantifies two design goals. At fixed `sf40v36` binding mean,
  SD near 0.0080 gives roughly a 50 % chance of 400/400 in the normal model.
  At fixed spreads, the 99 % model quantile needs the separation of the
  binding means to shrink by about 0.026. Each is a comparison point for
  further candidates under Option A.
- **What does not change by itself:** the `fs100v36` crossover control. Even if
  the nominal crossover yield is re-centered, `xover-fs100v36` needs DR-0008
  ratified and the corner re-recorded; DR-0008 covers the control at both
  `sf40v36` and `fs100v36`.
- **Cost of this study:** 18 deterministic 45-point batch jobs (about 3-8 min
  each on `c7i.4xlarge` / `m7i.4xlarge`) and the Monte Carlo jobs of section 5, on the Spot
  fleet; no local grid was run. The study used the Builder's ignored `sim/.work/` directory.
  All 62 reports were later collected read-only for the reconciliation (appendix).
- **Limits of these figures.** (1) Schematic level: no extracted parasitics, no
  pad, no ESD. (2) Section 3 is mismatch-free; section 5's sd values are
  reduced-n screening summaries, not the campaign's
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

## Appendix: reading the original worker reports

A batch worker writes its own klt output to
`<jobs-prefix>/<job-id>/outputs/report.json`. Each Monte Carlo corner carries
the global `monte_carlo.sample_index`. Use the IDs from **one candidate at one
corner** per call. Reading these objects needs fleet archive read access. It
requires neither a new simulation nor the Builder's original request.

From a fresh checkout in Bash, set `KLT_BATCH_PROVISION_SCRIPT` to the fleet
provision script installed for your batch client. This example reads the
eight `c7-ndrv17` crossover shards, using the bucket, prefix, region and
submit profile declared by that installation.

```bash
set -e
source "$(dirname "${KLT_BATCH_PROVISION_SCRIPT:?}")/batch-fleet.env"
reports=$(mktemp -d)
study=spec/decision-records/evidence/driver_yield_study.py
fetch_reports() {
    files=()
    for job in "$@"; do
        file="$reports/$job.json"
        aws --profile "$BATCH_SUBMIT_PROFILE" --region "$BATCH_REGION" s3 cp \
            "s3://$BATCH_JOB_BUCKET/$BATCH_JOBS_PREFIX/$job/outputs/report.json" \
            "$file" --only-show-errors
        files+=("$file")
    done
}

fetch_reports klt-sim-367b4eeb9c9b klt-sim-a15b84b780d6 \
    klt-sim-05aad4dd719c klt-sim-7a415e38cc60 klt-sim-2203a6ca10e7 \
    klt-sim-a48ea90eac97 klt-sim-51f66574acfd klt-sim-9cab2932f124
python3 "$study" mismatch fs100v36 400 "${files[@]}"
```

Run on 2026-12-28 against those eight worker objects, the reader prints
(ratio and intervals abridged):

```
fs100v36: 400 distinct samples (indices 0 through 399)
trf_dp_ratio: ... inside=400/400
trf_dm_ratio: ... inside=400/400
trf_x1_ratio: ... inside=400/400
trf_x2_ratio: ... inside=400/400
vcross_rise_v: mean=1.958750 sd=0.013990 ... range=[1.91342, 2.01941] inside=399/400
  sample 365: 2.01941 V
vcross_fall_v: mean=1.958782 sd=0.014394 ... range=[1.91395, 1.99972] inside=400/400
```

The reader rejects duplicate, missing or unexpected IDs and incomplete
measurements before printing per-measurement counts and the indices of
crossover failures. The other 54 reports were collected the same way on the
same date; the section 3, 4 and 5 figures above are those they give.

For the n = 100 rows in section 5, pass the four job IDs from the same row
to `fetch_reports` and use the corresponding corner and sample count. For example,
the binding high-side ratio for x4 is `trf_x2_ratio` in this output:

```bash
fetch_reports klt-sim-173976d147d1 klt-sim-d17ba89d0bda \
    klt-sim-b108f0bcd3fa klt-sim-8438703bd81d
python3 "$study" mismatch sf40v36 100 "${files[@]}"
```

For each signal-quality row in section 3, fetch its single job and use the
`grid` command. It checks the 45 PVT points and prints all ties among the
four ratios and both crossing directions. The same command works offline
on the committed 45-point control report used for the campaign's corner
selection:

```bash
python3 spec/decision-records/evidence/driver_yield_study.py grid \
    sim/driver-signal-quality/corners/20261009-182102-e232b2f/report.json
```

It returns 0.927808 (`trf_dm_ratio` and `trf_x1_ratio`) to 1.0772
(`trf_dp_ratio`), and 1.48444 V (`vcross_fall_v`) to 1.9933 V
(`vcross_rise_v`), matching the four control extrema and corners in section 3.
