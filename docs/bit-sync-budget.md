# Bit/edge synchronizer sampling-margin budget (issue #13)

**Status: measured, 2026-08-07**, against `rtl/usb_bit_sync.v` /
`rtl/usb_rx_path.v` through `verification/test_usb_rx.py`'s frequency-offset
suite (Icarus Verilog 13.0, cocotb 2.0.1, `klt functional-verification`).
This document is the written derivation issue #13 asks for: the sampling
window, the worst-case drift between guaranteed transitions, the resulting
margin, and how that margin compares to the PLL jitter figure in
`spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md`
("decision record #9" below).

## 1. The design being budgeted

`rtl/usb_bit_sync.v` implements a **hard-resync, transition-tracking**
bit/edge synchronizer: a free-running mod-12 phase counter tracks position
within the current bit cell (`OVERSAMPLE_RATIO = 12`, matching 144 MHz / 12
Mbps); every clk_144 cycle in which a synchronized NRZI transition is
detected on the recovery line, the counter is reset unconditionally to the
reference position (phase 0). The recovery line is `rxd`, the differential
receiver's output, since #866 (`spec/decision-records/0015`; section 8
below); it was `dp` before, and the measurements of §4 below were taken
through `dp`. Between transitions the counter free-runs at the local
144 MHz rate, and `bit_strobe`/`bit_level` sample the line at
`CENTER_PHASE = 6` — the exact centre of the recovered 12-cycle bit cell.

Two properties of this design matter for the margin derivation:

1. **Full half-cell margin by construction.** Sampling at the exact centre
   of the bit cell gives the maximum theoretically achievable margin before
   a sample lands in the *wrong* bit: the sample point can drift up to
   `CENTER_PHASE = 6` cycles in either direction (half of the 12-cycle bit
   period) before crossing an actual bit boundary. This is the total
   available budget, before subtracting anything: **6 oversampling cycles =
   6 x 6.944 ns = 41.67 ns** (half of the 83.33 ns FS bit period).
2. **No error accumulates across a resync.** Because every detected
   transition is a *hard* reset (not a filtered/tracking-loop correction),
   timing error does not compound across multiple bit periods — each
   transition discards all prior phase error and re-anchors to the
   just-observed edge (to within input-synchronizer latency, see §4). The
   quantity that must stay inside the 6-cycle margin is therefore the error
   accumulated **since the last transition**, not error accumulated over an
   entire packet.

## 2. The worst-case drift window: 7 bit times, fixed by bit stuffing

`rtl/usb_bit_destuffer.v` (mirroring `verification/usbfs/stuffing.py`)
implements USB 2.0's bit-stuffing rule: a 0 is inserted after every six
consecutive 1s. This guarantees **at least one NRZI transition every seven
bit times** (six consecutive 1-bits with no transition, followed by a
mandatory stuffed 0, which is a transition). Seven bit times at 12x
oversampling is:

```
7 bit times x 12 cycles/bit = 84 oversampling cycles (clk_144 cycles)
```

This — not one bit period (12 cycles) — is the longest interval the
bit/edge synchronizer must ever bridge with **zero** resync opportunity.
Any timing-margin analysis of this design must use this 84-cycle window,
not a 12-cycle one; §5 below explains why this matters when comparing
against decision record #9's stated metric.

## 3. Margin consumed by the required host/device frequency offset

The acceptance criteria for this issue require correct reception at up to
±0.25% (2500 ppm) offset on either endpoint alone, and ±0.5% (5000 ppm)
**combined**, host and device offset in opposite directions (USB 2.0 §7.1.11
FS reference-clock tolerance, `spec/usb2-phy.md` §4).

A relative frequency offset `f` accumulates a timing error of
`f x (elapsed time)` between the true bit boundary and where the local,
freely-running phase counter would place it, absent a resync. Over the
worst-case 84-cycle (7-bit-time) window from §2, expressed in oversampling
cycles:

```
error_cycles = f x 84 cycles
```

At the required ±0.5% (0.005) combined bound:

```
error_cycles = 0.005 x 84 = 0.42 cycles = 0.42 x 6.944 ns = 2.92 ns
```

Against the 6-cycle (41.67 ns) total budget from §1, the *required*
frequency-offset tolerance consumes only **0.42 / 6 ≈ 7% of the available
margin** — the design has substantial headroom over the spec-mandated
bound by this analytic estimate alone, before even running a simulation.

Solving the same equation for the offset that exactly exhausts the full
6-cycle budget gives the analytic (idealized, no synchronizer-latency or
quantization loss) failure point:

```
f_analytic = 6 cycles / 84 cycles = 0.0714 = 7.14%
```

## 4. Measured result: the cocotb offset sweep

`verification/test_usb_rx.py::test_offset_sweep_finds_first_failure` drives
combined host+device offset (opposite directions, `usbfs.scenarios.all_ones_payload`
— the maximum-transition-density-adjacent stuffing pattern, chosen so every
inter-transition gap in the driven stream sits near the 7-bit-time worst
case from §2) through an increasing step list and records the first offset
at which the received byte stream or `RxError` diverges from the reference
model.

**Measured result (2026-08-07 run, Icarus 13.0):**

| Combined offset | Result |
|---|---|
| 0.5% (5000 ppm) | pass (also confirmed by the dedicated acceptance-criterion tests: ±2500 ppm each endpoint alone, and ±0.5% combined in both directions) |
| 1.0% – 5.0% (10000–50000 ppm) | pass |
| 5.5% (55000 ppm) | pass |
| **6.0% (60000 ppm)** | **first failure** |

The measured failure point (somewhere in **(5.5%, 6.0%]**, bounded by the
sweep's 0.5%-step granularity — a finer sweep would narrow this further but
was not run, since the acceptance criterion only asks the sweep to *locate*
the first-failing offset, not resolve it to arbitrary precision) is **10x –
12x the required ±0.5% combined bound**, and reasonably close to but
somewhat tighter than the §3 analytic estimate (7.14%). The gap between the
7.14% analytic figure and the ~6% measured figure is attributable to
effects the §3 arithmetic does not model:

- The 2-flop input synchronizer in `rtl/usb_bit_sync.v` (block 1) adds up
  to 2 clk_144 cycles of latency between a real line transition and the
  hard-resync reacting to it — a fixed latency, not scaling with offset,
  but it eats directly into the same 6-cycle budget.
- `all_ones_payload`'s stuffing pattern places *every* inter-transition gap
  near the 7-bit-time maximum (rather than just one occurrence in a mixed
  packet), so the sweep exercises the worst case repeatedly across the
  packet, and any single occurrence failing fails the whole test — a
  stricter bar than a single-worst-case-gap analytic estimate.

Both effects reduce the achievable margin relative to the idealized
analytic figure, which is the expected direction (measurement should be
`<=` the ideal estimate, not `>`) and is exactly what was observed.

**Conclusion for the acceptance criteria:** the design passes at ±0.25% each
endpoint alone and at ±0.5% combined (both directions) with the
maximum-length (1023-byte) FS isochronous payload (`test_offset_host_plus_quarter_percent`,
`test_offset_host_minus_quarter_percent`, `test_offset_combined_half_percent_host_fast`,
`test_offset_combined_half_percent_host_slow` in `test_usb_rx.py`, all
passing), and the sweep identifies first failure at 6.0% combined offset —
comfortably outside the required envelope, with roughly an order of
magnitude of margin to spare.

## 5. Relationship to decision record #9's PLL jitter figure — a real gap, stated plainly

Decision record #9 ("0001-clocking-cdc-jitter-metric-and-pvt-envelope.md")
Decision 1 restates the PLL's jitter requirement as: **accumulated (12-UI)
peak-to-peak jitter < 5% of one FS bit period (< 4.17 ns), measured as the
maximum deviation of the 12th rising edge of the 144 MHz clock from its
ideal position, relative to a reference edge.** Its own derivation text
states the window explicitly: *"the quantity that must stay inside the
4.17 ns margin is therefore the 12-cycle (12-UI) accumulated jitter of the
144 MHz clock."*

**This does not match the window this specific bit/edge synchronizer design
actually needs**, and that mismatch should be stated plainly rather than
silently reconciled:

- Decision record #9's 12-UI metric implicitly assumes the relevant
  reference-edge-to-sample-edge span is **one bit period** (12 UI).
- This design's actual worst-case span between a resync opportunity and
  the sample point it must still land correctly for is **up to 84 UI**
  (7 bit times), per §2 above — because bit stuffing, not "once per bit,"
  is what fixes the transition-density guarantee this design relies on for
  resync.

A 12-UI accumulated-jitter figure does not, by itself, bound an 84-UI
window without an explicit accumulation model (how does jitter grow from a
12-UI observation to an 84-UI one?) — decision record #9 does not supply
one, and this record does not invent one either. What can be said,
honestly, is only a **conservative, unverified extrapolation**:

- If the PLL's 12-UI figure (4.17 ns) is assumed to scale **linearly** with
  window length (the pessimistic assumption for a jitter source with any
  systematic/deterministic component, and an overestimate for pure random
  jitter, which typically grows closer to sqrt(N) over N periods) — the
  worst-case 84-UI figure would be `4.17 ns x (84 / 12) = 29.17 ns`.
- Added to the §3 required frequency-offset allocation (2.92 ns) over the
  same 84-cycle window: `29.17 + 2.92 = 32.08 ns`, against the total 41.67 ns
  budget (§1) — **fits, with 9.58 ns (23%) headroom**, under this
  conservative linear-scaling assumption.

**This is not a verification of decision record #9's figure** — no real PLL
exists yet to characterize (per that record's own "sibling-canary ownership
status" section, no `sky130-pll` canary exists in the org), and a linear
jitter-accumulation assumption is exactly the kind of unstated-model gap
CLAUDE.md's "no claim without a testbench" rule warns about. What this
section *does* establish, honestly: decision record #9's 12-UI metric, as
literally written, does not bound the window this design's resync algorithm
actually depends on, and a conservative (not proven) extrapolation suggests
the two are compatible with real margin to spare, rather than in tension.
**A future decision record — once a real sky130 PLL canary exists to
characterize — should either (a) restate the jitter requirement directly
over an 84-UI (7-bit-time) window to match this design's actual dependency,
or (b) state an explicit accumulation model (e.g. a documented random-walk
assumption) sufficient to derive an 84-UI bound from a 12-UI measurement
rigorously.** Until then, treat the extrapolation in this section as a
plausibility argument, not a closed derivation.

## 6. Reproducing this

```bash
cd verification
klt functional-verification request-usb-rx.json --format json
```

`test_offset_sweep_finds_first_failure`'s log lines (`offset sweep:
combined=<ppm> ppm ok=<bool>` and the final `first failing combined offset =
<ppm> ppm`) are what §4's table above was read from
(`verification/.klt/functional-verification/test_icarus.log` after a run).
The step list in that test is intentionally coarser near the low end (fast
CI) and finer (0.5% steps) around the measured failure region documented
here; widen it locally for a tighter bound on the exact failure point if
that precision is ever needed.

## 7. Receiver edge skew: the analog input to the receive-path tests (#871)

**Status: measured, 2026-12-21**, schematic-level, record
[`sim/receiver-edge-skew/records/20261221-193725-dbac1c8.md`](../sim/receiver-edge-skew/records/20261221-193725-dbac1c8.md)
(PASS 45/45, batch job `klt-sim-b0870e9355f3`). This is the receiver term the
digital budget above leaves out: the three full-speed receiver outputs do not
switch together. The differential receiver (`RXD`) and the single-ended D+ /
D- receivers (`RXDP`, `RXDM`) were driven from one D+/D- stimulus in one
transient deck, with 50 fF on each output and every crossing taken at VDD/2 of
the corner supply, over the 45-point PVT grid, at the 4 ns and 20 ns line edge
rates and at 1.3 / 1.65 / 2.0 V pad crossover voltages (the bounds and the
midpoint of the ratified crossover row). It is a schematic measurement at that
loading: no pad, package, cable, termination, level shifter, interconnect or
layout parasitic is modelled, mismatch was not simulated, and no receiver-delay
limit is ratified, so nothing here is graded against one. Since #900, row 6-17
carries a skew window ([DR-0018](../spec/decision-records/0018-single-ended-receiver-output-skew-window.md):
each single-ended output within three `clk_144` cycles of `rxd`'s edge either
way, ratified 2026-12-23 after these measurements); the bench's re-run,
[`sim/receiver-edge-skew/records/20261224-025400-9115eb0.md`](../sim/receiver-edge-skew/records/20261224-025400-9115eb0.md),
reproduces these ranges exactly and grades the offsets against that window.
Method and the full
per-measurement ranges: `sim/README.md` under `receiver-edge-skew` and the
record itself. One case was cross-checked by re-deriving the offsets and the
low interval from the waveform's own time points (180 of 180 quantities agree
with the `.meas` cards, worst 0.485 ps).

Sign convention: an offset is the single-ended output's VDD/2 crossing time
minus RXD's, so positive means the single-ended output switches after RXD.

| Stimulus (edge rate, crossover) | `off_dp` J -> K | `off_dm` J -> K | `off_dp` K -> J | `off_dm` K -> J | both low | both high |
|---|---|---|---|---|---|---|
| 4 ns, 1.3 V | 0.90 to 5.59 | -2.01 to 0.56 | 0.03 to 0.38 | 1.12 to 7.35 | 0 | 0.89 to 7.06 |
| 4 ns, 1.65 V | 1.47 to 6.22 | -2.46 to 0.06 | -0.04 to 0.38 | 1.93 to 8.61 | 0 | 1.86 to 8.23 |
| 4 ns, 2.0 V | 1.96 to 6.78 | -2.97 to -0.37 | -0.18 to 0.47 | 2.76 to 9.86 | 0 | 2.83 to 9.40 |
| 20 ns, 1.3 V | -1.04 to 3.90 | -1.68 to 1.75 | 0.12 to 1.53 | -1.03 to 4.94 | 0 to 2.56 | 0 to 4.77 |
| 20 ns, 1.65 V | 1.70 to 7.58 | -3.84 to -0.38 | -2.00 to -0.19 | 2.05 to 9.30 | 0 | 2.30 to 10.60 |
| 20 ns, 2.0 V | 4.37 to 11.03 | -6.40 to -2.57 | -4.30 to -1.67 | 5.04 to 13.48 | 0 | 7.16 to 16.44 |

All values in ns, each the range over the 45 corners. `off_dp` is RXDP against
RXD and `off_dm` RXDM against RXD; RXDP falls in J -> K and rises in K -> J,
RXDM the reverse. "Both low" / "both high" is the interval within the
transition during which both single-ended outputs read low (an SE0 indication)
or both read high (an SE1 indication); the two never overlap.

The observed cases the receive-path tests of #866 can use as displaced-edge
stimulus:

- **Largest offset, +13.48 ns** (`off_dm_e20_c2p0_kj`): RXDM falls 13.48 ns
  after RXD rises in K -> J at `ss_-40c_3.00v`, 20 ns edges, 2.0 V crossover,
  with RXDP rising 2.96 ns *before* RXD there (`off_dp_e20_c2p0_kj` = -2.96).
  The pair reads high together for 16.44 ns.
- **Largest offset, -6.40 ns** (`off_dm_e20_c2p0_jk`): RXDM rises 6.40 ns
  before RXD falls in J -> K at `sf_-40c_3.00v`, 20 ns edges, 2.0 V crossover,
  with RXDP falling 9.80 ns after RXD at the same corner and stimulus
  (`off_dp_e20_c2p0_jk`); the pair reads high together for 16.20 ns.
- **Longest both-low interval, 2.56 ns** (`both_low_e20_c1p3_*`): at
  `fs_100c_3.60v`, 20 ns edges, 1.3 V crossover, in both transitions
  (J -> K: `off_dp_e20_c1p3_jk` = -0.82, `off_dm_e20_c1p3_jk` = 1.75; K -> J:
  `off_dp_e20_c1p3_kj` = 1.53, `off_dm_e20_c1p3_kj` = -1.03). It is the only
  both-low case in the record: 21 of the 45 corners, all at 3.3 V or 3.6 V,
  0.07 to 2.56 ns; every 4 ns case reads zero at every corner.
- **Nominal corner** `tt_27c_3.30v`, J -> K then K -> J: 4 ns / 1.3 V `off_dp`
  2.26 / 0.14, `off_dm` -0.60 / 3.06, both high 2.86 / 2.91; 20 ns / 2.0 V
  `off_dp` 6.66 / -2.80, `off_dm` -4.22 / 8.07, both high 10.87 / 10.87; both
  low 0 for every stimulus.

What this means for the digital side, stated as measured fact and acted on
in section 8 (#866):

1. During an ordinary J <-> K transition the two single-ended outputs overlap
   **high** (SE1) for 0.9 to 16.4 ns in ten of the twelve stimuli at every
   corner; they overlap **low** (SE0) only at the slowest edge rate with the
   lowest crossover, and never for more than 2.56 ns. A line-state decode that
   reads SE0 / SE1 straight from `RXDP` / `RXDM` therefore sees a false SE1,
   or at the slow edge rate and low crossover a false SE0, on every data
   transition unless the indication is qualified.
2. The falling single-ended output lags RXD by up to 13.5 ns, about 1.9 cycles
   of the 144 MHz oversampling clock (6.944 ns), and the rising one can lead
   by up to 6.4 ns. The edge RXD recovers and the edges the single-ended
   receivers deliver are up to two sampling cycles apart, with the sign set by
   the crossover voltage and the magnitude by the edge rate and the ss / -40 C /
   3.0 V corner.
3. These numbers end at the 3.3 V receiver outputs with 50 fF; the level
   shifter and interconnect are separate terms and are not in them.

## 8. What the receive path tolerates of that skew (#866)

**Status: derived from the RTL, the tolerance measured at the RTL by
committed tests, 2026-12-22**, by `verification/test_usb_utmi_top.py`
(section 7 of that bench) and `verification/test_usb_rx.py` through `klt
functional-verification` (klt 0.10.0: Icarus Verilog 13.0, cocotb 2.1.0);
the RTL's own bounds in the table below were swept once, as the table says.
The gate-level and SDF-annotated runs of the same tests at the nominal
corner are in the post-layout record the re-mint of #866 cites.

**The decision** (`spec/decision-records/0015`, proposed): bit timing and
the bit level come from `rxd`, the differential receiver's output, as USB
2.0 section 7.1.4.1 requires; the single-ended pair is read for the J/K
qualification of each sampled cell, SE0 and EOP, bus reset and
`LineState`. The sampler itself is unchanged (§1): the same 12x
oversampling, the same hard resync on every transition, the same
`CENTER_PHASE = 6`.

**The sampler's timing, in clk_144 cycles.** For a transition on the
recovery line at pad time `a`: the first synchronizer stage captures it at
the first edge after `a`; `edge_detect` resets the phase counter two edges
later; the sample is the level the first stage takes at phase
`CENTER_PHASE = 6`, which is 6 or 7 edges after `a`; the strobe that
presents it is two edges later still. One cycle of `a`'s placement is
quantization and cannot be removed. A strobe due in the very cycle
`edge_detect` is high is not presented (#1000): in idle the counter
free-runs, and that strobe would take the new level at the start of its
cell, the cell the re-anchored counter samples again six edges later. The
first strobe after a transition is therefore always the re-anchored one,
and the start of a packet is received at every phase the counter can hold
(`test_packet_start_at_every_sampler_phase`, 96 gaps across one bit time).

**Three necessary conditions on every sampled cell**, with the next
transition `a'` and the previous one `a"`. (ii) and (iii) are the bounds at
which the RTL simulation of a zero-jitter clock first fails, each for the
arrangement of the pair that isolates it, so each is the RTL's own:
sweeping the offset with the section 7 bench of
`verification/test_usb_utmi_top.py`, resetting the DUT between stimuli
(2026-12-22, a one-off sweep, not a committed test), one output late with
the other on time is received through 6 cycles and lost from 7, and the
pair leading as a whole is received through 5 and lost from 6. In the other
arrangements the two conditions add and the loss comes sooner: the falling
output late and the rising one early is lost from 5 cycles, the reverse
from 6. A pair that lags as a whole was still received at 9 cycles, because
an unsettled pair that is still complementary qualifies and the level comes
from `rxd`; (ii) bites when the lagging output leaves the other one reading
an equal state at the sample. (i) is a property of the recovery line, not of the pair;
it is read off the sampler's timing and swept by
`verification/test_usb_rx_jitter.py` (section 9).

| | Condition | Bound | With `rxd` as the recovery line |
|---|---|---|---|
| (i) | the line is still in this cell at the sample | `a' - a > 7` | one bit is 12 cycles: **5 cycles = 34.7 ns** to spare, before the drift of §3 and the jitter of §5. Swept (§9): a one-bit cell of 48.75 ns is received at every sampled edge position, 34.6 ns short of nominal |
| (ii) | the single-ended pair has settled (J or K) by the sample | each output switches at most **6 cycles = 41.7 ns** after `a` | the latest measured switch is 13.48 ns, 1.9 cycles: 4.1 cycles inside |
| (iii) | the pair still held the previous cell at the previous sample, 6 or 7 cycles after `a"` | with transitions every bit, each output switches no more than **5 cycles = 34.7 ns** before `a` | the earliest measured switch is 6.40 ns, 0.9 cycles: 4.1 cycles inside |

**The tolerance recorded**: each single-ended output within three cycles
(20.8 ns) of `rxd`'s edge, either way. That leaves three cycles in hand
against (ii) and two against (iii) for what the RTL simulation does not
model -- clock jitter, metastability resolution in the first stage,
clock-tree delay -- and it covers every measured offset (1.9 cycles late,
0.9 early) and the 14 ns of section 7.1.4.1 (2.0 cycles). It is a design
target, pinned by `test_single_ended_displacement_within_three_cycles_is_received`
at one, two and three cycles in five arrangements of the pair (late, early,
each output falling late and rising early, the reverse, and two receivers
that disagree); the constant is `SKEW_TOLERANCE_CYCLES`.

**Both lines low or both high across a transition.** DR-0018 §1 measures
each receiver output crossing from the `rxd` crossing, with an absolute
limit of three recovery periods (3T). TFST describes the both-low time on
the bus. Its 14 ns is already covered by the pin window. At any phase of
an ideal clock, two crossings at most 3T apart are captured at most three
clock edges apart. When the synchronized SE0 straddles the sampled
crossover, at most three samples lie on either side, excluding that sample.
The framer requires five on one side to declare EOP on return to J. That
leaves two counts of margin against the three-sample bound. Five sampling
instants span 4T, which exceeds the allowed pin offset by 1T (6.94 ns).
If the SE0 misses the crossover sample entirely, it lasts at most three
samples, below the quiet threshold of four. A true ten-sample SE0 with
one crossover leaves nine other samples, at least five on one side.

`test_data_transition_at_pin_skew_limit` puts the K-to-J crossover at
the start of the second byte 28 ps after a rising edge, with DM falling
3T earlier and DP rising 3T later. The framer sees three SE0 samples
before the crossover sample and two after. Both bytes arrive with
`RxActive` held through the data and `RxError` clear. Widening each
offset to 3T + 7 ns at that same phase exceeds DR-0018 and yields five
samples before the crossover, enough to end the packet early.

A bus reset needs 2.5 µs of SE0. Driven with
both lines low for the full 14 ns at every transition, the packet is
received with one `RxActive` interval, no `RxError` and no bus reset
(`test_both_lines_low_at_a_transition_is_not_an_eop` in
`test_usb_utmi_top.py`;
`test_displaced_single_ended_edges_are_received_and_are_not_se0` and
`test_se0_of_14_ns_at_a_transition_is_not_an_eop` in `test_usb_rx.py`).
`rxd`'s level while the line is SE0 is not defined by
the receiver and is not relied on: the detector reads `rxd`'s transitions
and never its level, and EOP is recognised with `rxd` held, and
with it reading K so that it re-anchors the sampler on entry and on exit
(`test_rxd_level_in_se0_is_not_relied_on` in `test_usb_utmi_top.py`;
`test_short_eop_is_received_with_the_pair_displaced` in `test_usb_rx.py`).

**Measured cases as stimulus**: the four corners §7 names and the
per-direction extremes of the 20 ns / 2.0 V stimulus, each driving a
transition-every-bit packet (`test_displaced_edges_*`), with the driven
writes read back in every test to prove the displacement was applied.

**What recovery from `rxd` buys over recovery from `dp`.** With `dp` as
the recovery line, `a` is D+'s own threshold crossing, displaced from the
differential crossover by `d`, positive for a falling edge and negative for
a rising one when the threshold is below the crossover. Condition (i)
becomes `12 + d' - d > 7`: the *difference* between a falling and a rising
edge's displacement comes out of the 5-cycle margin. At the measured worst
pair (+11.03 ns falling, -4.30 ns rising, 20 ns edges, 2.0 V crossover)
that is 15.3 of the 34.7 ns; at three cycles each way it is 41.7 ns, the
margin is gone, and the packet is lost. At the measured skew a `dp` path
still receives in RTL simulation -- the difference there is margin, not a
byte error. The negative control
(`verification/request-usb-utmi_top-dp-recovery.json`, which builds the top
with `RECOVER_FROM_RXD = 0`) pins both facts: it receives the packet on
`dp`/`dm` alone, and it loses it at the three-cycle tolerance.

**Not in these numbers**: the level shifters and interconnect between the
3.3 V receiver outputs and the 1.8 V core inputs; device mismatch of the
receivers; the clock jitter and frequency offset, which are §3's and §5's
terms and sit on top of (i) as before.

## 9. Data-edge jitter, measured at the RTL (#1005)

**Status: measured, 2026-12-25**, by `verification/test_usb_rx_jitter.py`
through `klt functional-verification` on
`verification/request-usb-rx-jitter.json` (Icarus Verilog 13.0, cocotb
2.0.1). RTL simulation with an ideal 144 MHz clock (a 6.944 ns period, on
the simulator's 1 ps grid): no clock jitter, no metastability, no gate
delay.

**The limits** (USB 2.0, quoted in full in the bench):

| Source | Next transition | Paired transitions |
|---|---|---|
| Table 7-9, `TJR1` / `TJR2` (receiver jitter) | ±18.5 ns | ±9 ns |
| Table 7-4, receiver jitter budget | 20.0 ns | 12.0 ns |
| Section 7.1.15.1, "plus and minus a nominal quarter bit cell" | ±20.83 ns | -- |

**Inside the limits: 936 cases, all byte-exact**, each with one `RxActive`
interval, no `RxError` and no bus reset. The cases are 13 edge-displacement
patterns (on grid; alternating, both polarities, at 18.5 and 20.83 ns;
next-transition and paired limits together, 18.5 / 9 ns and 20.83 / 12 ns,
in four rotations) x two packets (a transition in every cell; seven-bit
stuffed runs) x 12 oversampling phases x three rate settings. The rate
settings offset both endpoints: host and device bit/clock *periods* at
(0, 0), (+2500, -2500) and (-2500, +2500) ppm, on top of the jitter. `dp`
and `dm` switch with `rxd` (no receiver skew; section 8 budgets that), and
the EOP's SE0 and J stay on the grid.

**The bound on a one-bit cell** (nominal rate, one cell shortened equally at
both ends, 52 to 40 ns in 0.25 ns steps, its opening edge at 26 positions
within a clk_144 period including 7 ps either side of the edge):

| One-bit cell | Result |
|---|---|
| 48.75 ns and wider | received at every position |
| 41.75 to 48.5 ns | depends on where the edge falls within the clock period |
| 41.5 ns and narrower | lost at every position |

This is condition (i) of section 8 as measured: the sampler takes the line
6 to 7 cycles (41.67 to 48.6 ns) after a transition. The figure to budget
with is the first row, the narrowest cell received *everywhere*: **48.75 ns,
34.6 ns short of the 83.33 ns bit**, against 34.7 ns derived. That leaves
16.1 ns beyond `TJR1` and 13.8 ns beyond the quarter bit cell, for clock
jitter and whatever else this simulation does not model.

**One reading of section 7.1.15.1 that this receiver does not meet.** The
quarter bit cell is taken here as the rounded-up 20.0 ns of Table 7-4, a
bound on the time between two transitions, as Table 7-9 states the
requirement. Read instead as each edge independently a quarter bit from a
fixed grid, two edges could approach each other by 41.67 ns and leave a
41.67 ns cell, which the sweep shows is received only at some edge
positions. Such a cell changes the interval by 41.67 ns, more than twice
`TJR1`.

## What this does and does not prove

This proves the **digital** bit/edge synchronizer's margin against an
*ideal*, jitter-free 144 MHz clock plus a modeled host/device frequency
offset (`usbfs.timing.TimingConfig` and direct `clk_144`/`clk_utmi` period
scaling in `test_usb_rx.py`) and data-edge jitter (§9) — it does not, and cannot, verify the real PLL
sibling canary's actual jitter performance, which does not exist yet. §5's
extrapolation is explicitly flagged as unverified for exactly that reason.
