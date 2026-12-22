# 0011: I/O timing budget for the UTMI top (`usb_utmi_top`)

- **Status**: proposed. It changes no ratified target; `spec/usb2-phy.md` and
  `spec/architecture.md` are not edited. The PR that adds it changes no STA or
  P&R request, no lint rule and no eligibility computation, and neither does
  the 2026-12-22 revision.
- **Date**: 2026-12-21. Revised 2026-12-22 (issue #894).
- **Decided by**: proposed by the Builder agent, issue #861. Needs operator
  ratification, and is **not** self-ratified by the PR that adds it.
- **Related**: #861; #894 (the 2026-12-22 revision); #557 (hold failure and the
  `clk_utmi` clock tree, whose six-corner re-run is where a ratified budget
  would first be applied); #859 (the `pullup_en` output); #866 (the `rxd`
  input, PR #893) and DR-0015, proposed, whose clause 6 reserves this
  revision; #869 (port-table reconciliation, below); DR-0001 Decisions 2 to 5;
  `flow/README.md` "Timing: two clocks, four STA sessions"; `signoff/README.md`
  row "5 — Full corner verification (digital)"; upstream
  `2AMLogic/klayout-tools#10192` and `#10193`.

Every number this record introduces is a **design target**. None is a verified
result: no committed STA record applies it. The probe in "Evidence" was used to
check that the constraint forms do what this record says they do. It is not
evidence for T1 item 5 and nothing in `signoff/` may cite it.

**Revised 2026-12-22 (issue #894).** The record was written against a 39-bit
interface with two pad-side inputs. #859 then added the `pullup_en` output and
#866 (PR #893) the `rxd` input, a third pad-side input of the same
asynchronous class (DR-0015, proposed). The revision puts the port table,
Decision 5, the `false_path_from` examples and the endpoint counts on the
41-bit port list of `rtl/usb_utmi_top.v`. No budget value moves and nothing was
re-run: Context and Evidence still describe the 2026-12-20 run and probe on
the 39-bit interface, as measured. For the 41-bit interface, the 36
unconstrained endpoints are measured (run `20261222-082604-7ceb48f`) and what
would remain under this budget is labelled as expected.

## Context

### What forced this

T1 item 5 (digital) grades `unmet` / `no_evidence` for two independent reasons.
`ss_n40C_1v60` fails hold, which #557 owns. And `constraint_completeness` is
`incomplete` at all six corners of run `20261220-094556-f0dff8d`: 33 endpoints
of `usb_utmi_top` are unconstrained, because, in `flow/README.md`'s words, "no
ratified I/O timing budget exists" and "this repo has nothing to put in" the
tool's I/O-delay surface. `signoff/README.md` says to cite the row "once #557
lands and an I/O timing budget is ratified". No issue or record owned the
budget before #861. Records 0001 to 0010 define the clocks, the CDC discipline
and the port table, and none gives a port an arrival or a required time.

### The 33 endpoints, confirmed

Historical: the 2026-12-20 netlist, 39 port bits, before `pullup_en` and
`rxd` existed. Kept as measured; today's interface is the next subsection.

The committed envelopes list a 20-name sample of the 33 (`truncated: true`).
The probe resolved the rest on the routed DEF that record
`20261220-094556-f0dff8d-tt_025C_1v80` timed (same content hash):

- **19 output port bits**: `Clock`, `DataIn[7:0]`, `RxValid`, `RxActive`,
  `RxError`, `TxReady`, `LineState[1:0]`, `tx_dp`, `tx_dn`, `tx_oe`,
  `tx_drive_en`.
- **14 register `D` pins**, each the first flop after an input port, each
  clocked by `clk_144`, each wired to its port with no cell between: `TxValid`
  (`_24_`), `DataOut[7:0]` (`_27_` to `_34_`), `OpMode[1:0]` (`_43_`, `_44_`),
  `SuspendM` (`_47_`), `dp` (`u_rx_path/u_bit_sync/_26_`) and `dm`
  (`u_rx_path/u_bit_sync/_28_`).

Three inputs contribute nothing to the count. `TermSelect` and
`XcvrSelect[1:0]` have no pin connection in `layout/usb_utmi_top.asbuilt.v`:
synthesis pruned their synchronizers, as `rtl/usb_utmi_top.v:201` says it
would. `Reset` reaches only the `RESET_B` pins of the eight reset-synchronizer
flops, and the engine lists none of them.

### The interface since: `pullup_en` and `rxd` (2026-12-22)

Two ports were added after that run. Both are in `rtl/usb_utmi_top.v` (`:319`
to `:328`), and the port list is now 41 bits.

- **`pullup_en`**, an output (#859). It is the `TermSelect` synchronizer's
  second stage, wired to its port with no cell between
  (`rtl/usb_utmi_top.v:473`). Decision 4 already budgets it. #859 also gave
  `TermSelect` a consumer, so its first-stage capture pin is an endpoint today
  where the list above has none for it.
- **`rxd`**, an input (#866, PR #893): the differential receiver's output, the
  input the receive path now recovers data from (DR-0015, proposed). It
  reaches the first stage of a 2-flop synchronizer in `usb_bit_sync` from its
  port with no cell between (`layout/usb_utmi_top.asbuilt.v:1180`,
  `u_rx_path/u_bit_sync/_21_`), clocked by `clk_144`, exactly as `dp` and
  `dm` do (`_30_` and `_32_` of that netlist). It is a third pad-side input of
  the class Decision 5 excepts, and a third capture pin with no constraint.

The committed STA request is unchanged: it carries only `clocks` and
`clock_groups`. So the pad inputs were unconstrained before #866 and are
unconstrained after it, and no timing verdict moved (nominal setup WNS
3.87075 ns; `ss_n40C_1v60` still fails hold at −0.04795 ns, #557). Each of the
six records of `20261222-082604-7ceb48f` reports **36** unconstrained
endpoints, at every corner: the 33 above, the `pullup_en` port and
`TermSelect`'s capture pin once #859 landed (35), and `rxd`'s capture pin
(36). The count is measured; the split is not. Each record's 20-name sample is
the twenty output ports, `pullup_en` included, and is truncated. The sixteen
capture pins are read from the as-built netlist, and no constraint in this
record has been applied to that netlist. This is a gap in the record, not in
the timing: what the budget is expected to leave on this interface is under
Decision, "What this does to the unconstrained endpoints".

### What the numbers rest on

DR-0001 Decision 4 records that no primary copy of the UTMI specification
could be located. One is retrievable (reference 1), and its section 6.3,
"Timing Constraints", reads: "The following figure must be filled in by the UTM
vendor." Figure 33 then names six parameters and gives each as "? ns":

| Figure 33 parameter | Meaning |
|---|---|
| `Tcsu`, `Tdsu` | control and data input setup time to `CLK`, minimum |
| `Tch`, `Tdh` | control and data input hold time from `CLK`, minimum |
| `Tcco`, `Tdco` | control and data output clock-to-out time, minimum and maximum |

So the specification fixes the **form** of the link-side budget and leaves
every **value** to the PHY. The form below is taken from that primary text.
The values are engineering derivations and are labelled as such where they
appear. The pad-side interface is not a UTMI interface, and everything about it
here is an engineering derivation from this repo's own driver evidence.

**Names.** This record uses the port names in `rtl/usb_utmi_top.v`. The primary
text names the two data buses the other way round: its `DataIn` is the input
that carries transmit data (this repo's `DataOut[7:0]`) and its `DataOut` is
the output that carries receive data (this repo's `DataIn[7:0]`). Read Figure
33 with that mapping. This record does not reconcile the port table with the
primary text. DR-0001 Decision 4 asks for that in a superseding record, and
#869 tracks it.

## Decision

Each of the 41 port bits of `usb_utmi_top` gets one row, and the rows sum to
41. `T_utmi` is the 33.333 ns `clk_utmi` period and `T_144` the 6.944 ns
`clk_144` period, both as the STA request already declares them.

| # | Ports (bits) | Class | Constraint or exception |
|---|---|---|---|
| — | `clk_144`, `clk_utmi` (2) | clocks | unchanged: the two `create_clock` periods and the asynchronous `clock_groups` already in `flow/request-sta-usb_utmi_top.json` |
| 1 | `DataIn[7:0]`, `RxValid`, `RxActive`, `RxError`, `TxReady`, `LineState[1:0]` (14) | link-side outputs | output delay against `clk_utmi`: `min_ns` 0.0, `max_ns` 20.0 |
| 2 | `Clock` (1) | forwarded clock | must be the `clk_utmi` net; output delay against `clk_utmi`, `max_ns` 0.0, no `min_ns` |
| 3 | `TxValid`, `DataOut[7:0]`, `OpMode[1:0]`, `SuspendM`, `TermSelect`, `XcvrSelect[1:0]` (15) | link-side inputs | input delay against `clk_utmi`: `min_ns` 0.0, `max_ns` 20.0, as a declaration that nothing checks; plus a 3.472 ns skew rule on `DataOut` against `TxValid` |
| 4 | `tx_dp`, `tx_dn`, `tx_oe`, `tx_drive_en`, `pullup_en` (5) | pad-side outputs | output delay against `clk_144`: `max_ns` 3.472, no `min_ns`; plus a 0.25 ns skew bound on the `tx_dp`/`tx_dn` pair, which `pullup_en` does not get |
| 5 | `rxd`, `dp`, `dm` (3) | pad-side inputs | exception: asynchronous. No delay against either local clock |
| 6 | `Reset` (1) | asynchronous reset | exception: `false_path_from` |

The same values apply at all six committed corners. An interface number does
not move with the corner the block is timed at.

### Decision 1 — Link-side outputs: the link gets 20.0 ns of each cycle

Reference: the rising edge of `Clock` at the PHY boundary. The PHY presents
each link-side output no later than **13.333 ns** after that edge, and does not
change it before the edge. In Figure 33's terms:

- `Tdco` (`DataIn[7:0]`) and `Tcco` (`RxValid`, `RxActive`, `RxError`,
  `TxReady`, `LineState[1:0]`): **0 ns minimum, 13.333 ns maximum**.

As a request field that is `min_ns` 0.0 and `max_ns` 20.0 (33.333 − 13.333)
against `clk_utmi`.

*Source: engineering derivation.* The link controller is given 20.0 ns of the
33.333 ns cycle (60 %) for its routing from the boundary, its input logic, its
setup time and its own clock insertion. The PHY keeps 13.333 ns (40 %). The
larger share goes to the side whose implementation is unknown. The hold side is
0 ns because the PHY can promise only that an output does not move before the
edge that launches it; closing hold against the link's own clock insertion
delay is the link's work.

### Decision 2 — `Clock` is the reference, not a data output

`Clock` is the clock the link controller captures on (DR-0001 Decision 4: "this
repo's PHY is the clock source"). It has no setup or hold relation to itself,
so it gets no budget of the kind Decision 1 gives.

- **Structural condition.** `Clock` is the `clk_utmi` port's own net, with no
  cell between the two ports. That is what the RTL (`rtl/usb_utmi_top.v:258`)
  and the as-built netlist (`layout/usb_utmi_top.asbuilt.v:4367`) both say
  today: `assign Clock = clk_utmi`. Under it, a delay stated against `clk_utmi`
  is a delay stated against `Clock`, to within the wire between the two ports.
- **Request field.** `output_delays.Clock = {"clock": "clk_utmi", "max_ns":
  0.0}`, with no `min_ns`. This entry is here for one reason: the tool counts
  an output port with no output delay as an unconstrained endpoint, and offers
  no other way to clear a clock output (probe; upstream #10193). The engine
  reads it as clock-as-data and times the falling edge, launched at
  `T_utmi`/2, against the next rising edge. With `max_ns` 0.0 that checks only
  that the forwarded falling edge reaches the port before the next rising
  edge. Under the gate's ideal clocks its slack is a constant 16.6665 ns.
  **It measures nothing and must not be read as a result.**

No insertion-delay number is levied on the `clk_utmi`-to-`Clock` path. The gate
session times with ideal clocks, under which that delay is zero by definition,
so a number here would be a claim no committed session could test.

### Decision 3 — Link-side inputs: a declared window, and one real rule

Every link-side input is captured by a `clk_144` flop: the first stage of a
DR-0001 Decision 3 synchronizer. The capturing clock is asynchronous to
`Clock`, so **the PHY has no setup or hold requirement on these inputs against
any clock.** Two things are still decided.

**The declared window.** The link launches these inputs on `Clock` and presents
them at the PHY boundary between 0 ns and **20.0 ns** after the edge. In Figure
33's terms:

- `Tdsu` (`DataOut[7:0]`) and `Tcsu` (`TxValid`, `OpMode[1:0]`, `SuspendM`,
  `TermSelect`, `XcvrSelect[1:0]`): **13.333 ns minimum**.
- `Tdh` and `Tch`: **0 ns minimum**.

As a request field that is `min_ns` 0.0 and `max_ns` 20.0 against `clk_utmi`.

*Source: engineering derivation*, the mirror of Decision 1, so that the link
has one number for both directions. **No PHY check depends on it.** With
`clk_144` and `clk_utmi` in asynchronous `clock_groups`, the engine carries the
`clk_utmi` arrival to the `clk_144` flop and makes no check between the two
clocks. In the probe the twelve capture pins left the unconstrained list while
setup and hold WNS and TNS, both violation counts and the worst path of every
path group stayed exactly as they were. The entry names the launch clock
truthfully and that is all it does. What protects these inputs is the
synchronizer structure, the cocotb suite and the `sta_cdc` probe session, as
before.

`TermSelect` and `XcvrSelect[1:0]` take the same entry. All three ports were
unconnected on the netlist probed, so none had a timing endpoint there
(Context). On the current interface #859 has given `TermSelect` a consumer and
a capture pin; only `XcvrSelect[1:0]` still has none. The tool accepts a delay
on an unconnected port (probe), and `XcvrSelect[1:0]` is listed so that the
port list and the budget do not drift apart.

**The rule that is real: `DataOut` against `TxValid`.** On the first byte of a
packet the link raises `TxValid` in the cycle it first presents `DataOut`.
`rtl/usb_utmi_top.v:119` closes that with a skew-guard flop: `TxValid` reaches
the serializer one `clk_144` cycle after `DataOut` does. The guard therefore
tolerates `DataOut` settling up to one `clk_144` period, less the capture
flops' setup and hold window, after `TxValid` rises at the capture pins, and no
more. That period is split in half:

- **Link**: every `DataOut[7:0]` bit is valid at the PHY boundary no later than
  **3.472 ns** after `TxValid` rises there. A bit may be earlier by any amount.
- **PHY**: the remaining 3.472 ns covers the spread of port-to-register delay
  across the nine capture pins, the skew of `clk_144` between them and their
  setup and hold window.

*Source: engineering derivation* from the RTL's skew guard: `T_144`/2 to each
side. The cocotb suite pins the guard's cycle count
(`test_txvalid_lags_dataout_by_the_skew_guard_flop`). Nothing measures the
PHY's 3.472 ns share yet.

### Decision 4 — Pad-side outputs: a clock-to-output bound and a pair skew bound

The consumer of `tx_dp`, `tx_dn`, `tx_oe` and `tx_drive_en` is the FS line
driver, by way of a level shifter that is not designed yet. Neither is clocked,
so there is no capturing edge and no hold relation.

**Clock-to-output.** Each pad-side output settles no later than **3.472 ns**
after the `clk_144` edge that launches it. As a request field: `max_ns` 3.472
against `clk_144`, no `min_ns`.

*Source: engineering derivation.* Half of `T_144` to the digital top, half
reserved for the level shifter and its wiring, so that the driver's inputs
settle within one oversampling period. It also bounds how far an enable can be
misaligned from the data: under 3.472 ns, 4.2 % of the 83.33 ns bit time.

**`tx_dp`/`tx_dn` pair skew. Yes, a bound is needed.** For every pair of
complementary transitions that the two outputs make in response to one
`clk_144` edge, their arrivals at the PHY boundary differ by no more than
**0.25 ns**, in every committed corner. The sufficient check is by STA, per
corner: the latest arrival of either port minus the earliest arrival of the
other. `klt sta`'s `report_ports` returns both for a port that carries both
bounds.

*Source: engineering derivation* from the driver evidence. Section 6's
crossover row (1.3 to 2.0 V) was measured with ideal complementary inputs at
zero skew (`sim/driver-signal-quality/testbench/driver_tb.spice:33`, lines 33
to 35: one control source and its complement). To first
order a skew `Δt` between the driver's inputs moves one of the two crossings up
by `Δt · s_r · s_f / (s_r + s_f)`, where `s_r` and `s_f` are the edge rates.
Record `20261122-153200-e260498` gives 10 % to 90 % times of 8.43 to 11.70 ns
over 3.0 to 3.6 V, so 0.21 to 0.34 V/ns, so 0.10 to 0.17 V of shift per
nanosecond of skew. A 0.25 ns skew is then 26 to 43 mV, at most about 6 % of
the 0.7 V window. Two limits of this number are stated in "Consequences": the
as-built outputs do not demonstrate it, and the driver cannot presently afford
it.

**`pullup_en`** landed with #859 and joins this class with the same
clock-to-output entry. It follows a quasi-static input, so it gets no skew
bound.

### Decision 5 — `rxd`, `dp` and `dm` are asynchronous, and are not given a local clock

`rxd`, `dp` and `dm` carry the host's bit timing, which DR-0001 Decision 3
defines as "asynchronous to every local clock by construction". The
oversampling in `usb_bit_sync` is the mechanism that resolves it. They are an
**exception**: no arrival requirement against `clk_144` or `clk_utmi`.

Each of the three reaches a first-stage capture flop from its port with no
cell between, and each capture flop is clocked by `clk_144`: one unconstrained
endpoint per input, three in all. `rxd` is the differential receiver's output,
the input the receive path recovers data from (DR-0015, proposed), added in
#866 after the probe below. It is of exactly the class `dp` and `dm` are, so
it takes the same exception and, like them, no input delay against a local
clock.

How the exception is written decides whether the completeness count can reach
zero, so it is part of the decision.

- **5a (recommended).** An input delay of 0 ns against a **virtual clock** for
  the host domain (12 MHz, 83.333 ns, attached to no port) in its own
  asynchronous group. It is the one form that is both true and counted. `klt
  sta` cannot declare a clock without a port, and upstream #10192 asks for it.
  **Until it can**, the request carries `false_path_from: ["rxd", "dp", "dm"]`,
  the three capture pins stay on the unconstrained list, and
  `constraint_completeness` stays `incomplete` on those three pins alone.
- **5b (fallback, the operator's to choose).** Keep `false_path_from`, and rule
  that the eligibility computation may subtract exactly the endpoints this
  record names as exceptions. That is a change to
  `flow/run_physical_utmi_top.py`, `flow/check_records.py` and the way
  `signoff/check.py` reads the result, none of which this record makes.

### Decision 6 — `Reset` is asynchronous

`Reset` is an **exception**: `false_path_from: ["Reset"]`. It asserts
asynchronously, and each domain synchronizes its own deassertion (DR-0001
Decision 3). The paths that matter, from the reset synchronizers to the
registers they release, start at registers. They are already timed and include
the removal path #557 owns.

The exception assumes the link holds `Reset` asserted for at least one `Clock`
period (33.333 ns). *Source: engineering derivation*, far above any cell's
minimum pulse width. No session checks it. The cocotb suite asserts `Reset` for
eight `clk_144` cycles (55.6 ns).

### The budget as request fields

The `constraints` additions a follow-up would apply, one entry shown per class.
Keys are literal bit names, as `klt sta` requires.

```json
"output_delays": {
  "RxValid":  {"clock": "clk_utmi", "min_ns": 0.0, "max_ns": 20.0},
  "Clock":    {"clock": "clk_utmi", "max_ns": 0.0},
  "tx_dp":    {"clock": "clk_144", "max_ns": 3.472}
},
"input_delays": {
  "TxValid":  {"clock": "clk_utmi", "min_ns": 0.0, "max_ns": 20.0}
},
"false_path_from": ["Reset", "rxd", "dp", "dm"]
```

- The `RxValid` entry repeats for `RxActive`, `RxError`, `TxReady`,
  `LineState[0]`, `LineState[1]` and `DataIn[0]` to `DataIn[7]`.
- The `tx_dp` entry repeats for `tx_dn`, `tx_oe`, `tx_drive_en` and `pullup_en`.
- The `TxValid` entry repeats for `DataOut[0]` to `DataOut[7]`, `OpMode[0]`,
  `OpMode[1]`, `SuspendM`, `TermSelect`, `XcvrSelect[0]` and `XcvrSelect[1]`.

The two skew rules have no request field. Decision 4's is computed from
`report_ports`. The link's half of Decision 3's is the link integrator's to
meet.

### What this does to the unconstrained endpoints

Ratifying this record does not by itself make T1 item 5 eligible: the pad-side
capture pins stay until Decision 5a's tool support exists or the operator
chooses 5b, and #557 must still close hold. How many they are depends on the
interface.

**On the interface probed (2026-12-20, 39 bits; historical, measured).**

| Endpoints | Before | After | Why |
|---|---|---|---|
| 18 data output ports | unconstrained | constrained and timed | Decisions 1 and 4 |
| `Clock` | unconstrained | counted as constrained, not measured | Decision 2 |
| 12 link-side capture pins | unconstrained | counted as constrained, not timed | Decision 3 |
| 2 capture pins of `dp`, `dm` | unconstrained | **still unconstrained** | Decision 5 |
| **Total** | **33** | **2** | |

**On the 41-bit interface (2026-12-22; expected, not probed).** The six
records of run `20261222-082604-7ceb48f` report 36 unconstrained endpoints at
every corner, under a request that carries no I/O constraint. Under this
budget:

| Endpoints | Today | Under this budget | Why |
|---|---|---|---|
| 19 data output ports, `pullup_en` among them | unconstrained | constrained and timed | Decisions 1 and 4 |
| `Clock` | unconstrained | counted as constrained, not measured | Decision 2 |
| 13 link-side capture pins, `TermSelect`'s among them | unconstrained | counted as constrained, not timed | Decision 3 |
| 3 capture pins of `rxd`, `dp`, `dm` | unconstrained | **still unconstrained** | Decision 5 |
| **Total** | **36** | **3** | |

The 36 is measured; the split is read from the as-built netlist (Context), and
no constraint above has been applied to that netlist. Three capture pins are
expected to remain on this interface, one more than on the interface probed.

### This extends

- `spec/usb2-phy.md` section 3 (UTMI interface) and the two section 6 rows
  "Control interface from UTMI layer" (driver, and pull-up): it adds timing to
  interfaces those sections name without timing.
- DR-0001 Decisions 3 and 4: it adds arrival and required times to their
  port tables. No row of either is contradicted or superseded.

## Evidence: the probe behind the numbers

**Historical (2026-12-20/21).** The probe ran on the 39-bit interface, before
`pullup_en` and `rxd` existed. Its 33-endpoint baseline, its two residual
capture pins and every figure below are kept as measured. Nothing was re-run
on the 41-bit interface; where a figure depends on the interface, the value
expected there is stated and labelled as expected.

A throwaway run, not a record. klt `0.10.10.dev246+gee6e74a21e78`, OpenROAD
`26Q3-1510-g6cb3f2b704`, `def` mode, ideal clocks, on `layout/usb_utmi_top.def`
(sha256 `7a3541232dc64cbbc45aa43ea368e7903cdf7279f944c49f92f1555b77e85019`, the
`provenance.input.content_hash` of record
`20261220-094556-f0dff8d-tt_025C_1v80`). Unchanged, the request reproduces that
record: 33 unconstrained endpoints, setup WNS 4.09784 ns, hold WNS 0.02651 ns.

**Which form clears an endpoint** (`tt_025C_1v80`):

| Form | Unconstrained endpoints |
|---|---|
| committed request | 33 |
| output delays on the 19 outputs | 14, all named in Context |
| and input delays against `clk_utmi` on the 12 link-side capture ports | 2 (`dp`, `dm`) |
| and `false_path_from` on `dp`, `dm`, with or without an input delay against `clk_144` | 2 |
| or an input delay on `dp`, `dm` against `clk_144`, timed | 0 |
| or an input delay on `dp`, `dm` against `clk_utmi` | 0, nothing timed |
| `Clock` with no output delay | `Clock` stays listed |
| a `clocks[]` entry with no `port` | request error |

`Clock` with `max_ns` 16.0 gave a slack of 0.6665 ns, and with 20.0 a violation
of −3.3335 ns, on a port that is a wire to its own source. That is the
clock-as-data reading in Decision 2. A generated clock on the `Clock` port, and
an output delay naming one, are both request errors.

**The whole budget**, on that one geometry at the six liberty corners, for the
39-bit interface (historical). This is not the six-corner evidence run, in
which every corner routes its own DEF. The hold WNS equals each corner's own
committed record. The register-to-register setup WNS at the two `ss` corners
does not (0.41 and 1.27 ns here, 1.40 and 1.79 ns recorded), so every figure
away from `tt_025C_1v80` is indicative only.

| Liberty corner | Unconstrained | Link-side output arrival, earliest / latest (ns) | Pad-side output arrival, latest (ns) | `tx_dp`/`tx_dn` window (ns) |
|---|---|---|---|---|
| `ss_n40C_1v60` | 2 | 0.5792 / 1.0755 | 2.2622 | 1.3516 |
| `ss_100C_1v60` | 2 | 0.5584 / 1.0114 | 2.0346 | 1.1630 |
| `tt_025C_1v80` | 2 | 0.2721 / 0.4960 | 0.9962 | 0.5677 |
| `tt_100C_1v80` | 2 | 0.2774 / 0.4989 | 0.9944 | 0.5544 |
| `ff_n40C_1v95` | 2 | 0.1700 / 0.3133 | 0.6170 | 0.3522 |
| `ff_100C_1v95` | 2 | 0.1825 / 0.3227 | 0.6276 | 0.3390 |

Against the budget: the link-side outputs use at most 1.08 ns of 13.333 ns, the
pad-side outputs at most 2.26 ns of 3.472 ns, and the budget adds no violating
endpoint. The only violators are the three `ss_n40C_1v60` removal endpoints
that #557 already owns. The `tx_dp`/`tx_dn` window exceeds 0.25 ns at every
corner.

The `Unconstrained` column is the two `dp`, `dm` capture pins of the interface
probed. On the 41-bit interface the same budget is expected to leave **three**,
`rxd`'s capture pin joining them (Decision 5). That follows from the class
rule; no session has been run on that interface to show it.

## Alternatives considered

- **One scalar I/O delay on every port** (the open-flow default of a fixed
  fraction of the period). Rejected: it lands a primary-clock delay on ports of
  the other domain and on asynchronous inputs, and so times checks the design
  does not have.
- **A different link-side split**, such as 20 % to the link. Rejected: the
  probe shows the PHY needs about 1 ns, so a small link share buys the PHY
  nothing and costs the unknown side most of its cycle. The 60/40 split is a
  judgment, and the operator may move it; every value passes with wide margin.
- **`rxd`/`dp`/`dm` given an input delay against `clk_utmi`.** It clears the
  count today, because `clk_utmi` sits in the other asynchronous group and
  nothing is timed. Rejected: it names a launch clock that is not the signal's,
  to make a counter read zero.
- **`rxd`/`dp`/`dm` timed against `clk_144`.** Rejected: it asserts a setup and
  hold relation that a synchronizer's first stage does not have by construction.
- **A numeric insertion bound on `Clock`**, such as 1.0 ns (`max_ns` 15.666).
  Rejected: under ideal clocks its slack is a constant 1.0005 ns, which then
  becomes the reported setup WNS at five of six corners in the probe and hides
  the real one.
- **A minimum bound on the pad-side outputs**, to make a common window that
  bounds skew. Rejected: one window that holds from `ss` to `ff` is over 2 ns
  wide and bounds nothing useful, and a hold check against an unclocked
  consumer has no meaning.
- **Leave the budget until the gate uses propagated clocks.** Rejected: it
  would hold item 5 behind work no issue owns, and the caveats it would remove
  are stated below.

## Consequences

- **A follow-up applies it, after ratification.** The STA templates under
  `flow/` and `flow/request-par-usb_utmi_top.json` are untouched here. How the
  P&R request can carry per-port delays was not examined. The natural carrier
  is #557's six-corner re-run, which #859 already plans to share.
- **36 becomes 3, not 0; on the interface probed, 33 became 2.** See Decision 5.
- **`complete`, when it is reached, will not mean every endpoint was timed.**
  Fourteen of the 36 endpoints (`Clock` and the thirteen link-side capture
  pins; thirteen of the 33 on the interface probed) leave the list without a
  slack being computed for them. The record of the run that first reports
  `complete` should say so.
- **The reported setup WNS will change.** In the probe the pad-side row is the
  worst setup path at the four `tt` and `ff` corners (2.48 to 2.86 ns, against
  4.1 to 5.2 ns recorded). That is a real check binding, not a regression.
- **The as-built `tx_dp`/`tx_dn` do not demonstrate the 0.25 ns bound.** Both
  are combinational decodes of the framer state (`rtl/usb_tx_framer.v:176`),
  and the probe's window is 0.34 to 1.35 ns. The window is a worst case over
  all paths, so it overstates the skew of a real complementary transition, but
  it is what STA can show. Closing it takes either a matched register pair at
  the boundary, which is an RTL change that stales the routed evidence, or a
  measurement on real transitions in the post-layout simulation.
- **The driver's crossover row has no room for the bound as measured.** Record
  `20261122-153200-e260498` puts the crossover between 1.48444 V and 1.9933 V
  at zero input skew. The headroom to the 2.0 V limit at `fs_100c_3.60v` is
  6.7 mV, which the first-order estimate above converts to about 40 to 65 ps of
  skew. The level shifter between the two domains will add its own. No digital
  budget closes that. A skew-swept driver testbench is owed before section 6's
  crossover row can be claimed for the assembled PHY, and this record does not
  provide one.
- **The gate times with ideal clocks.** Neither the launch flops' clock
  insertion nor the `clk_utmi`-to-`Clock` path enters any check here. Decision
  2's structural condition is what keeps the hold side of Decision 1 honest. If
  #557's clock tree puts a cell between the two ports, Decisions 1 and 2 need a
  superseding record, and the exact form then needs upstream #10193.
- **DR-0001 Decision 4's availability finding is out of date.** Reference 1 is
  a primary copy. This record uses its section 6.3 and reconciles nothing else
  (#869).
- **Nothing here is verified.** Every value is a design target until a
  committed STA record applies it at all six corners.

## References

1. "USB 2.0 Transceiver Macrocell Interface (UTMI) Specification", Version
   1.05, 3/29/2001, © 1999-2001 Intel Corporation, 66 pages. Section 6.3 and
   Figure 33 (timing constraints, "must be filled in by the UTM vendor");
   Tables 4 and 5 (data bus names and directions). Retrieved 2026-12-21 from
   <https://www.intel.com.au/content/dam/www/public/us/en/documents/technical-specifications/usb2-transceiver-macrocell-interface-specifications.pdf>,
   sha256 `a17a14406f4198a13f718243c0559c6ca2fb61486a5108223b91d4210a860652`.
   Its licence allows reproduction for internal use only, so it is cited and
   not committed.
2. `spec/usb2-phy.md` sections 3 and 6, and DR-0001 Decisions 2 to 5: the
   interface, the two clocks, the CDC discipline and the committed corner set.
3. `flow/utmi-top/records/20261220-094556-f0dff8d-*.md` and the envelopes under
   `flow/utmi-top/artifacts/`: the 33 unconstrained endpoints at six corners.
4. `sim/driver-signal-quality/records/20261122-153200-e260498.md`: crossover
   voltage and edge times of the sky130 FS line driver over 45 corners.
5. `klt sta` request contract (`docs/cli/sta.md` in `2AMLogic/klayout-tools`):
   `input_delays`, `output_delays`, `false_path_from`, `report_ports`,
   `constraint_completeness`.
6. `2AMLogic/klayout-tools#10192` (no virtual clock) and `#10193` (no generated
   clock on a port, and no output delay against one), both filed 2026-12-21.
