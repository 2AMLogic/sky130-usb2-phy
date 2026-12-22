# 0014: The UTMI port table against the primary UTMI 1.05 text

- **Status**: proposed. It changes no RTL, no testbench, no flow request and
  no signoff evidence. Where DR-0001 Decision 4 departs from the
  specification it recommends one disposition, adopt or deviate, and **the
  operator chooses**. Nothing about the interface changes until the operator
  ratifies a disposition, and an adopted change is then implemented in its
  own approved issue.
- **Date**: 2026-12-22
- **Decided by**: proposed by the Builder agent, issue #869. Needs operator
  ratification, and is **not** self-ratified by the PR that adds it.
- **Related**: #869; DR-0001 Decisions 2 to 4 (the clock, the CDC discipline
  and the port table reconciled here); DR-0011 (the I/O timing budget,
  written in this repo's names); DR-0012 (attachment through `TermSelect`);
  `spec/usb2-phy.md` §3 and §8.1 to §8.2; #861, #859;
  `2AMLogic/sky130-pll#830`.

This record introduces no timing value and no design target. Its statements
about the specification were checked against the primary text at the digest
in "Context", and its statements about this repo against `378c2617`. See
"What is verified here".

## Context

### What forced this

DR-0001 Decision 4 was written without the specification. Its availability
finding records that no primary copy could be located. The table was rebuilt
from secondary sources, six of its fourteen rows are marked
**[reconstructed]** as design targets, and it asks that the table be
reconciled against the primary text in a superseding record if one surfaced,
rather than the RTL drifting from what is written there. A copy is
retrievable. DR-0011 used its section 6.3 for the form of the timing budget,
found the two data buses named the other way round, and left the table to
#869.

### The primary source, verified

- *USB 2.0 Transceiver Macrocell Interface (UTMI) Specification*, Version
  1.05, 3/29/2001, © 1999-2001 Intel Corporation. 67 PDF pages; its footers
  read "of 66" up to page 43 and "of 67" from page 44. Page numbers below are
  PDF page numbers.
- Source URL:
  <https://www.intel.com.au/content/dam/www/public/us/en/documents/technical-specifications/usb2-transceiver-macrocell-interface-specifications.pdf>
- Retrieved 2026-12-22 for this record. Intel's server answered 403 to this
  host at `www.intel.com.au` and at `www.intel.com`. The bytes were taken
  from the Internet Archive's snapshot of the `www.intel.com` URL (snapshot
  of 2026-10-01 06:29:39 UTC, reached by prefixing
  `https://web.archive.org/web/20261001062939id_/` to it; 345 769 bytes as
  stored, gzip; 411 807 bytes decompressed).
- sha256 of the decompressed file:
  `a17a14406f4198a13f718243c0559c6ca2fb61486a5108223b91d4210a860652`. That is
  the digest DR-0011 reference 1 recorded from a retrieval on 2026-12-21, so
  two retrievals a day apart agree on every byte.
- Licence (page 2): Intel grants a copyright licence to reproduce and
  distribute the specification for internal use only. The file is cited and
  not committed. This record summarizes it; its quoted strings are signal
  names and other identifiers.

### Which UTMI this PHY is

The specification defines three kinds of macrocell, HS/FS, FS Only and LS
Only (§2.1, page 10; §4.1.1.1, page 13), and several rows read differently
for each. `spec/usb2-phy.md` §8.1 resolves this device FS-only, so it is an
**FS Only** UTM, and the FS Only reading is what the table is compared with:

- `CLK` is 48 MHz with an 8-bit interface (Table 1, page 12; §4.1.1.1;
  §5.1.1.2, page 22).
- `XcvrSelect` and `TermSelect` are "not provided" (Table 1; §2.1; §5.17,
  page 34; the note under Figure 40, page 66).
- `LineState` always uses FS thresholds (§4.1.4.2, page 14).
- This PHY's interface is 8-bit and unidirectional, one of the two 8-bit
  forms an FS Only UTM may take (§4.1.1.1). The 16-bit options (§5.19,
  page 35) and `DataBus16_8` (Table 7, page 20) exist for HS/FS only.

## Decision (proposed)

Every disposition below is read against the FS Only UTM. None brings an HS
capability into the design, and §8.1's trigger is untouched.

### The complete table

Every row of DR-0001 Decision 4's "Full UTMI port table" against the
specification. The repo side is the declaration at `rtl/usb_utmi_top.v:266`
to `:283`.

| DR-0001 Decision 4 row | UTMI 1.05 (where) | Direction | Width | Polarity or encoding | Verdict |
|---|---|---|---|---|---|
| `Clock`, PHY -> Link | `CLK`, output, rising edge (Table 1, p. 12; §4.1.1, p. 13) | same | same | 30 MHz matches none of Table 1's four points at 8 bits | deviates, Decision 1 |
| `Reset`, Link -> PHY | `Reset`, input, active high (Table 1) | same | same | same | agrees |
| `TxValid`, Link -> PHY | `TXValid`, input, active high (Table 4, p. 17) | same | same | same | agrees, case differs (Decision 5) |
| `TxReady`, PHY -> Link | `TXReady`, output, active high (Table 4) | same | same | same | agrees, case differs (Decision 5) |
| `DataOut[7:0]`, Link -> PHY | `DataIn0-7`, input (Table 4) | same | same | data | deviates, Decision 2 |
| `RxValid`, PHY -> Link | `RXValid`, output, active high (Table 5, p. 18) | same | same | same | agrees, case differs (Decision 5) |
| `RxActive`, PHY -> Link | `RXActive`, output, active high (Table 5) | same | same | same | agrees, case differs (Decision 5) |
| `RxError`, PHY -> Link | `RXError`, output, active high (Table 5) | same | same | same | agrees, case differs (Decision 5) |
| `DataIn[7:0]`, PHY -> Link | `DataOut0-7`, output (Table 5) | same | same | data | deviates, Decision 2 |
| `LineState[1:0]`, PHY -> Link | `LineState(0-1)`, output (Table 1) | same | same | same: `[0]` is DP, `[1]` is DM; 00 SE0, 01 J, 10 K, 11 SE1 | agrees |
| `OpMode[1:0]`, Link -> PHY | `OpMode(0-1)`, input (Table 1, p. 13) | same | same | same: 00 normal, 01 non-driving, 10 disable bit stuffing and NRZI, 11 reserved | agrees |
| `TermSelect`, Link -> PHY | `TermSelect`, input (Table 1) | same | same | same: 1 enables the FS termination | deviates, Decision 3 |
| `XcvrSelect`, Link -> PHY | `XcvrSelect`, input (Table 1) | same | **1 bit, not 2** | 0 HS, 1 FS; there is no third value | deviates, Decision 4 |
| `SuspendM`, Link -> PHY | `SuspendM`, input, active low (Table 1) | same | same | same: 0 draws suspend current, 1 normal | agrees |

What the table shows:

- **No direction and no polarity is wrong, and one width is.** Four rows
  agree outright, five agree in everything but letter case, and five carry
  the four deviations.
- **Of the six rows DR-0001 marks [reconstructed], five are confirmed**
  (`Reset`, `RxError`, `LineState`, `OpMode`, `SuspendM`). The sixth,
  `XcvrSelect`, was reconstructed with a width the specification does not
  have, and with an LS encoding it does not define.
- **Three properties of this repo's rows are also the specification's**:
  `RXValid` and `TXReady` are each asserted for one CLK per byte (§5.1.1.1,
  page 21), and `LineState` is synchronized to CLK once CLK is usable
  (§4.1.4.1, page 13).
- **Specification signals with no row here, none a discrepancy.**
  `VControl0-3`, `VControlLoadM` and `VStatus0-7` are optional for a
  transceiver (Table 3, page 16). `TXValidH`, `RXValidH`, `DataIn8-15`,
  `DataOut8-15` and `DataBus16_8` belong to the 16-bit HS/FS interface. `DP`
  and `DM` (Table 2, page 15) are this repo's pad-side `dp` and `dm`, which
  `spec/usb2-phy.md` §6 owns.

### Decision 1 — Operating point: keep 8 bits at 30 MHz, recorded as a deviation

**The specification** lists four `CLK` operating points (Table 1, page 12;
§4.1.1.1, page 13):

| Implementation | Interface | `CLK` |
|---|---|---|
| HS/FS | 8-bit | 60 MHz |
| HS/FS | 16-bit | 30 MHz |
| FS Only | 8-bit | 48 MHz |
| LS Only | 8-bit | 6 MHz |

For FS Only, §5.1.1.2 (page 22) gives 32 CLK cycles per byte time at
48.0 MHz, and footnote 3 to Table 4 (page 17) gives the maximum TX start
delay as 8 CLKs.

**This repo** runs 8 bits at 30 MHz (`spec/usb2-phy.md` §3 and §8.2;
`rtl/usb_utmi_top.v:298`). That is the 16-bit interface's clock at the 8-bit
interface's width, and it matches none of the four. DR-0001 Decision 4
recorded it as a deviation, but from a list of two: it took the two HS/FS
points to be all that UTMI defines, and called both HS-motivated. The list
has four, and the point the specification gives an FS-only device is 48 MHz.

**Proposed: deviate.** §3's "Interface clock" row and §8.2 stay as ratified.
This record supersedes DR-0001 Decision 4's paragraph "The recorded
deviation", so that the deviation is recorded against the complete list, and
corrects two statements that rested on the short list:

- DR-0001 Context item 4 and Decision 4: UTMI defines four operating points,
  not two.
- DR-0001 Decision 2, rationale point 3, rejects 48 MHz as further from
  either canonical rate, with no canonical width to match. 48 MHz at 8 bits
  is the FS Only point. Decision 2's other two reasons stand, and so does
  its decision.

**Why keep 30 MHz.**

1. It is ratified twice, in §3 and in §8.2, and `spec/architecture.md`'s
   block diagram is drawn against it (line 33).
2. It is levied on another repository. DR-0001 Decision 2 makes it a second
   PLL output, co-generated with the 144 MHz clock, and that requirement is
   filed on the PLL's tracker as `sky130-pll#830` (`docs/porting-plan.md`).
   The PLL is never designed here, so a new frequency is a changed request
   to a sibling, not a divider in this repo.
3. Every digital record is timed in it. The STA requests declare `clk_utmi`
   at 33.333 ns (`flow/request-sta-usb_utmi_top.json:12`), DR-0011's budget
   is a share of that period, and the six-corner, extraction and post-layout
   streams that `signoff/README.md` cites were produced under it.
4. FS does not need 48 MHz. The payload rate is 1.5 MB/s and 8 bits at
   30 MHz carry 30 MB/s (DR-0001 Decision 4's arithmetic).
5. DR-0001 Decision 2's first reason still holds. The boundary that matters
   is the host's bit timing against any local clock, and 48 MHz does not
   move it.

**What the deviation costs.** The block is not a drop-in for a SIE timed for
the FS Only point. Several of the specification's clauses are counted in
CLKs and bound USB times: the TX start delay (footnote 3), `RXActive`
negated within 2 CLKs of FS idle (Table 5), and the inter-packet accounting
of §6.4.3.2 (page 63). At 30 MHz a CLK is worth 1.6 times what it is at
48 MHz, so the CLK counts a SIE may assume are fewer: the 6.5 bit-time
inter-packet gap is 26 CLKs there and 16.25 here. **This record does not
check the RTL against those clauses.** Whether it meets them at 30 MHz is
unverified, as it was before.

**If the operator adopts 48 MHz instead**, these follow. §3's "Interface
clock" row and §8.2 are superseded, and `spec/architecture.md` line 33
changes. DR-0001 Decision 2 is reopened, because 48 MHz is 144 MHz divided
by three, the clean division that decision rejected to keep 30 MHz.
`sky130-pll#830` is amended. DR-0011's `T_utmi` becomes 20.833 ns and every
number derived from it is re-derived. The STA periods, the cocotb periods
and the CDC analysis follow, and every digital record is re-minted. DR-0001
Decision 3's discipline could stay as written, since it already treats the
two clocks as asynchronous.

### Decision 2 — The data buses: adopt the specification's names

**The specification** names the transmit bus `DataIn0-7`, an input, and the
receive bus `DataOut0-7`, an output (Tables 4 and 5). It names them from the
macrocell's pins: data into the PHY is data to transmit. **This repo** names
them from the link's pins: `DataOut[7:0]` is data leaving the link
(`rtl/usb_utmi_top.v:271`) and `DataIn[7:0]` is data reaching it (`:276`).
Each reading is consistent with itself. The two agree on direction and width
and differ in the names, which the ratified `spec/usb2-phy.md` §3 "Core
signals" row carries with their TX and RX roles in parentheses.

**Proposed: adopt.** Upon ratification the transmit input is `DataIn[7:0]`
and the receive output is `DataOut[7:0]`. This supersedes the `DataOut[7:0]`
and `DataIn[7:0]` rows of DR-0001 Decisions 3 and 4, the two names in §3's
"Core signals" row, and DR-0011's "Names" paragraph, whose mapping becomes
the identity.

**Why adopt rather than keep the names and map them.**

1. A SIE written to the specification and connected by name puts its
   transmit drivers on this PHY's receive output, and takes its receive data
   from this PHY's transmit input. Nothing in the name says so. A direction
   lint on the merged netlist catches it, and so does the first loopback
   test. A wrapper written without either does not.
2. It is the one discrepancy that is wrong at the connector. A different
   clock rate, a missing input or a 1-bit output into a 2-bit input stops a
   build or shows in a timing report.
3. It is a rename. No logic changes, a rename moves no flop and no path, and
   the cost falls once. Every record, test and script added before it lands
   adds to it.

**The mapping, needed under either choice:**

| UTMI 1.05 | This repo today | Direction | Carries |
|---|---|---|---|
| `DataIn0-7` | `DataOut[7:0]` | Link -> PHY | the byte to transmit, valid with `TXValid` (`TxValid`) |
| `DataOut0-7` | `DataIn[7:0]` | PHY -> Link | the received byte, valid with `RXValid` (`RxValid`) |

Until a ratified rename lands, a SIE is connected by this table, not by
name. It is the mapping DR-0011's "Names" paragraph already states.

**If the operator keeps this repo's names instead**, the deviation is
recorded, §3's row stands and nothing is re-minted. The mapping then becomes
permanent: it belongs in the `rtl/usb_utmi_top.v` port table and in every
integration document, and each integration is checked by a direction lint.

**What adoption costs**, at `378c2617`:

| Area | Files | What changes |
|---|---|---|
| RTL | `rtl/usb_utmi_top.v`, `usb_tx_serializer.v`, `usb_tx_framer.v`, `usb_rx_path.v`, `usb_rx_cdc.v`, `utmi_stub.v`; `rtl/README.md` | The names are ports of all six modules, not only of the top, and the comments follow. DR-0002 Decision 2 classifies all six as not shared, so the four vendored modules and the gf180 twin are untouched. |
| cocotb | 5 test files, `monitors.py`, `usbfs/scenarios.py`, `README.md` (8 files, 34 occurrences) | The drives and the reads, and the name of `test_txvalid_lags_dataout_by_the_skew_guard_flop`. |
| Flow | `flow/run_synth_utmi_top.py:84`, `flow/postlayout_verify_utmi_top.py:146`, `flow/tests/test_run_physical_utmi_top.py` | Strings that name the ports. |
| Signoff | `signoff/spec/digital-rows.json:37`, `signoff/evidence/item-6-digital-not-applicable.json`, `signoff/signoff-report.json` | The requirement text, which is bound to §3, then `--regen` under the pinned grader. |
| Layout and evidence | `layout/usb_utmi_top.*` (netlist, DEF, SDF, SPEF, GDS), `layout/utmi_stub.*`, `design/netlist/usb_utmi_top.v`, 240 generated reports and 58 records under `flow/` | The pin names are in the placed, routed and extracted layout. |
| Spec and docs | DR-0001 Decisions 3 and 4, DR-0011, `docs/baseline.md`, `layout/erc-supply-spec.json` | The names. |

- **Timing budget.** DR-0011's values do not move. Its `Tdco` is the receive
  bus and its `Tdsu` and skew rule are the transmit bus, whatever either is
  called. Its port list, its request-field block and the skew rule's test
  name do.
- **Recorded evidence.** Records are append-only and stay as evidence of the
  netlists they measured. Against the renamed source every digital item is
  stale until synthesis, the six-corner place-and-route and STA, the
  parasitic extraction and the post-layout simulation are re-run. The
  streams `signoff/README.md` cites today are `20261221-222119-399ab14` and
  `20261221-234506-18a2c93`. That is the re-mint DR-0012 caused for
  `pullup_en`.
- **One re-mint, not two.** If Decision 4 is ratified as well, both land in
  one change.

### Decision 3 — `TermSelect`: keep it, recorded as an extension

**The specification** gives `TermSelect` one bit: 0 enables the HS
termination and 1 the FS termination. It is "not provided" in FS Only and LS
Only implementations (Table 1), because with one speed there is nothing to
select (§5.17, page 34). In the HS/FS UTM the input does the work this repo
needs of it. In FS mode it enables the 1.5 kΩ pull-up on DP (§4.1.3, page
13). A device attaches by the SIE setting it to FS (§5.22.5, page 52), with
Table 15 giving 100 ms as the latest attach after VBUS is valid. While
suspended it must stay in FS mode so that the pull-up stays powered (Table
1, `SuspendM`).

**This repo** provides it (`rtl/usb_utmi_top.v:281`), one bit, same
direction, same encoding, and DR-0012 builds attachment on it: `pullup_en`
is the synchronized `TermSelect` (`:439`). The specification gives an FS
Only UTM no signal for that control, and says nothing about how an FS Only
transceiver switches its pull-up.

**Proposed: deviate, by providing it.** DR-0001 Decision 4's row is
superseded in one clause: the port is this repo's extension to the FS Only
port list, with the HS/FS UTM's meaning restricted to its FS value. DR-0012
is left as proposed. Two of its clauses read the same in the primary text:
clause 3, suspend does not drop the pull-up, is what Table 1 requires of an
HS/FS UTM, and clause 4's order, the SIE selecting FS termination and then
releasing `Reset`, is the order of §5.22.5.

**Why keep it.**

1. It is the attach signal a SIE written for an HS/FS UTM drives. Set to FS
   at attach and left there, the device attaches, suspends and resumes as
   that SIE expects, with no adaptation.
2. Removing it leaves `pullup_en` with no source. The link would lose
   detach, and DR-0012's clauses 1, 2 and 4 would be re-derived for a
   pull-up that is always on.
3. It adds one input and removes none. A SIE that has no such output leaves
   it to the tie below, and one that has it drives it as usual.

**What it costs.** A SIE written for an FS Only UTM does not drive
`TermSelect`. The integrator ties it to 1, and the device is then attached
whenever it is not in `Reset`. That tie is an integration obligation, and it
belongs in §3 with this clause when the clause is ratified.

**If the operator adopts the FS Only list instead**, the port is removed,
`pullup_en` is re-sourced, DR-0012 is superseded, and the port list shrinks
by one more bit.

### Decision 4 — `XcvrSelect`: remove it

**The specification** gives `XcvrSelect` one bit, 0 for the HS transceiver
and 1 for the FS transceiver (Table 1), and it is "not provided" in FS Only
and LS Only implementations (Table 1; §2.1; §5.17; the note under Figure 40).
There are two encodings. LS is another kind of UTM, not a third value.

**This repo** declares two bits (`rtl/usb_utmi_top.v:282`). DR-0001 Decision
4 calls that the canonical UTMI width, which it is not, and keeps it so that
a future HS effort need not widen the port. Nothing consumes it: the
synchronized copy is described as the attachment point for a future consumer
(`:367`), synthesis prunes it, and DR-0011's Context records that it has no
pin connection in the as-built netlist.

**Proposed: adopt the FS Only list.** The port is removed. This supersedes
the `XcvrSelect` rows of DR-0001 Decisions 3 and 4 and the name in §3's
"Core signals" row.

**Why remove it.**

1. The FS Only port list has no such input, and the width is not the
   specification's either: a SIE's 1-bit output would meet a 2-bit input.
2. The reason given for keeping it is one `spec/usb2-phy.md` §8.1 rules out:
   HS accommodation is not a factor in any FS design choice made in this
   repo. A future HS effort is a new transceiver, not this port widened.
3. It changes no behaviour. No logic reads it.

**What removal touches.** The port and its synchronizer in
`rtl/usb_utmi_top.v`; `verification/test_usb_utmi_top.py` (lines 148, 794
and 804: the drive, and the synchronizer-depth test's list);
`flow/postlayout_verify_utmi_top.py:141`; `signoff/spec/digital-rows.json:37`;
DR-0011's class 3 (15 bits to 13), its request-field block and its count of
39 port bits (to 37); `rtl/README.md`; `docs/characterization.md`. The
netlist changes, so the evidence is re-minted, together with Decision 2 if
both are ratified.

**If the operator keeps it**, narrow it to one bit, so that the width
matches, and record it as an extension like `TermSelect`. Two bits have no
reading in the specification.

### Decision 5 — Letter case: keep this repo's spelling

The specification writes `TXValid`, `TXReady`, `RXValid`, `RXActive` and
`RXError`. This repo writes `Tx` and `Rx` (`rtl/usb_utmi_top.v:269` to
`:275`). The five signals agree in direction, width and polarity. **Proposed:
deviate.** A case mismatch is loud: a by-name connection to a port that does
not exist fails to elaborate. The names stay as §3 has them.

### What is superseded upon ratification, and what is not

Superseded, as each disposition is ratified:

- **DR-0001 Decision 4**: the availability finding, replaced by "The
  primary source, verified" above; the paragraph "The recorded deviation"
  (Decision 1); the rows `DataOut[7:0]` and `DataIn[7:0]` (Decision 2),
  `TermSelect` (Decision 3) and `XcvrSelect` (Decision 4). The nine
  agreeing rows stand, five of them without their **[reconstructed]** mark.
- **DR-0001 Decision 3**: the per-signal rows of the renamed and the removed
  signals, in name and width only.
- **DR-0001 Decision 2**: rationale point 3's statement about 48 MHz
  (Decision 1).
- **DR-0001 Consequences and References**: the bullet and reference 2 that
  describe the availability gap.
- **`spec/usb2-phy.md` §3, "Core signals"**: the two data-bus names
  (Decision 2) and `XcvrSelect` (Decision 4).
- **DR-0011**: its "Names" paragraph (Decision 2).

Extended or confirmed:

- **`spec/usb2-phy.md` §3, "Interface clock"**: the deviation against the
  four operating points (Decision 1).
- **`spec/usb2-phy.md` §3, "Core signals"**: `TermSelect` as an extension,
  and the tie to 1 (Decision 3).
- **DR-0011**: its port count (Decision 4).
- **DR-0012**: its source, and clauses 3 and 4 (Decision 3).

Not changed:

- **`spec/usb2-phy.md` §8.1** (FS-only) and **§8.2** (UTMI, 8-bit, 30 MHz).
  Decision 1 keeps both. §3's "Interface" and "Data bus width" rows stand.
- **DR-0001 Decisions 1 to 3 as discipline**: the 144 MHz clock, the PLL
  outputs, the crossings, the reset scheme and the FIFO.
- **DR-0002's classification**, the pad-side interface of §6, and every
  value in DR-0011.

### What is verified here

The table was verified by reading the cited tables and sections of the file
at the digest in "Context". Each "same" was checked for direction, width,
polarity or encoding, and for its FS Only reading where the row has one. The
repo statements were read at `378c2617`, and the file counts come from
`git grep` at that commit. No testbench ran for this record, no STA or
simulation output supports a sentence of it, and nothing here is a measured
result. The arithmetic is carried from DR-0001 or derived from the two
periods.

## Alternatives considered

- **Adopt every specification row, 48 MHz included.** Not chosen: Decisions 2
  and 4 fall on the specification's side, and 1 and 3 do not, for the
  reasons in their sections.
- **Record all five as deviations and change nothing.** Not chosen: it
  leaves the two data buses named the other way round at the connector,
  which is the one discrepancy a build does not refuse.
- **Declare the PHY an HS/FS UTM operated in FS mode.** `TermSelect` and
  `XcvrSelect` would then be specification ports. Not chosen: §8.1 keeps HS
  out of every FS design choice, the HS/FS 8-bit clock is 60 MHz, and the HS
  receiver, driver and terminations do not exist here.
- **Keep the internal names and add a wrapper with the specification's.** It
  would settle Decision 2 at the pins without touching six modules. Not
  decided here: it is an implementation choice for the follow-up, and it
  keeps both conventions in one netlist. Decision 2 is satisfied by it.
- **Keep `XcvrSelect` at two bits.** No reading of the specification has it.
  See Decision 4.

## Consequences

- **Nothing moves until the operator rules.** Until then the interface is as
  `rtl/usb_utmi_top.v` declares it, DR-0001 Decision 4 is the port table of
  record, and a SIE is connected by the mapping in Decision 2.
- **With Decisions 2 to 5 as proposed, the link sees the specification's
  8-bit interface (Figure 40) with three differences.** `TermSelect` is
  present, `CLK` runs at 30 MHz, and the five `TX` and `RX` names differ in
  letter case.
- **Ratifying Decision 2 or Decision 4 re-mints the digital evidence**, once
  if both are ratified. Synthesis, the six-corner place-and-route and STA,
  the parasitic extraction and the post-layout simulation are re-run, and
  `signoff/` is regenerated under the pinned grader. DR-0011's numbers
  survive the rename unchanged.
- **Conformance to the specification's behaviour is not claimed.** This
  record compares port names, directions, widths and encodings. The
  specification's other requirements are not compared: `CLK` accuracy and
  duty (§4.1.1), the gating of `CLK` until it is usable (§4.1.1, §5.22.2.3),
  `LineState` within 2 or 3 CLKs of the bus (§4.1.4.4), the CLK-counted
  clauses of Decision 1, the suspend, reset and resume timings of §5.22, and
  the inter-packet delays of §6.4.
- **DR-0001 is itself proposed.** This record supersedes parts of a proposed
  record. If the operator ratifies DR-0001, it should be with these rows as
  ratified here.
- **Each adopted disposition is implemented in its own approved issue**:
  the rename with its re-mint (Decision 2), the removal (Decision 4), the
  edits to §3, `spec/architecture.md` and DR-0011, and the tie to 1 in the
  integration documents (Decision 3).
- **`sky130-pll#830` is unaffected**, under Decision 1.

## References

1. *USB 2.0 Transceiver Macrocell Interface (UTMI) Specification*, Version
   1.05, 3/29/2001, © 1999-2001 Intel Corporation, 67 PDF pages. Tables 1
   to 5 and 7 (pages 12, 15 to 18 and 20); §2.1 (page 10); §4.1.1 to §4.1.5
   (pages 13 to 15); §5.1.1.1 and §5.1.1.2 (pages 21 and 22); §5.17 to §5.19
   (pages 34 and 35); §5.22.5 with Table 15 (page 52); §6.4.3.2 (page 63);
   Figure 40 (page 66). Source
   <https://www.intel.com.au/content/dam/www/public/us/en/documents/technical-specifications/usb2-transceiver-macrocell-interface-specifications.pdf>,
   retrieved 2026-12-22, sha256
   `a17a14406f4198a13f718243c0559c6ca2fb61486a5108223b91d4210a860652`.
   Reproduction is licensed for internal use only, so it is cited and not
   committed.
2. `spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md`
   Decisions 2 to 4; `0011-utmi-top-io-timing-budget.md`;
   `0012-pullup-enable-sequencing.md`; `spec/usb2-phy.md` §3, §6, §8.1 and
   §8.2; `spec/architecture.md`.
3. `rtl/usb_utmi_top.v` at `378c2617`: the port table in its header, the
   declarations at lines 266 to 283, `Clock` at line 298 and `pullup_en` at
   line 439.
4. `2AMLogic/sky130-pll#830`, and `docs/porting-plan.md`, which records
   what this repo has filed on the PLL's tracker.
5. The consumer inventory of Decision 2:
   `git grep -l -E '\b(DataIn|DataOut)\b' origin/main` at `378c2617`, 335
   files, 37 of them outside the generated reports and records under
   `flow/`.
