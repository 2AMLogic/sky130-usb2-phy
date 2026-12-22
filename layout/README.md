# `layout/` — committed physical artifacts

**The `utmi_stub` files are toolchain plumbing and anchor no design claim.**
`utmi_stub` is nine flip-flops with no combinational logic. See
[`flow/README.md`](../flow/README.md)'s opening paragraph; nothing named
`utmi_stub` here may be cited as evidence for a `spec/` claim.

**The `usb_utmi_top` files are the real UTMI digital top**, and they anchor
claims about that top's physical implementation — whatever its verdicts say.
They landed with the six-corner physical records of issue #117 and are
described under ["The real UTMI top"](#the-real-utmi-top-issue-117) below.

## What lands here

`flow/run_flow.py` copies the **nominal corner**'s (`tt_025C_1v80`) physical
artifacts into this directory, and only that corner's:

| File | What it is | Produced by |
|---|---|---|
| `utmi_stub.gds` | Routed GDS — the DEF merged with the standard-cell GDS views via KLayout's `pya`, in-process | `klt place-and-route` (`gds_path`) |
| `utmi_stub.def` | Routed DEF | `klt place-and-route` (`def_path`) |
| `utmi_stub.asbuilt.v` | As-built gate-level netlist: CTS buffers, `repair_design`/`repair_timing` resizes and antenna diodes included. **This is the LVS reference**, not the pre-CTS synthesis netlist | `klt place-and-route` (`verilog_path`) |
| `utmi_stub.extracted.spice` | Layout-derived netlist at cell-instance granularity (every standard cell a pin-only black box). **This is the LVS layout side** | `klt extract --abstract-cells` |
| `erc-supply-spec.json` | The **T1 item 11** (power delivery, structural) `klt erc` supply spec — every field justified inline (issue #72) | committed data (not a flow stage) |
| `erc-supply-report.json` | Verbatim `klt erc --format json` run of that spec against the committed `utmi_stub.gds` — the item-11 supply read | `klt erc` (see "The ERC supply read" below) |

Naming is `<hdl_toplevel>.<role>.<ext>`, with the routed DEF/GDS taking the
bare `<hdl_toplevel>.<ext>` form. One top-level design per name — there is no
per-corner or per-run suffix here, because only one corner's artifacts are
ever committed.

The other five committed corners each get a full, independent rebuild, but
their DEF/GDS stay in gitignored scratch under `flow/build/<corner>/`. Their
content hashes are recorded in their evidence records, so a run is
reproducible and auditable; the files themselves are regenerated on demand
rather than stored six times over.

## The ERC supply read (T1 item 11, issue #72)

The two `erc-*` files are one artifact pair, the structural power-delivery
read the T1 checklist grew on 2026-09-17 (upstream
[klayout-tools#2025](https://github.com/2AMLogic/klayout-tools/issues/2025)):
the spec declares every supply (`VPWR`, `VGND` — the names the cited P&R
response's own `power.power_net`/`.ground_net` report) as a `nets[]` entry
with `"kind": "supply"`, and the report shows each resolving to **exactly one
electrical island** — `erc_finding_count: 0`, with
`erc.net_connectivity:["VPWR"]` and `["VGND"]` in its `erc_coverage.checked`
(the tool stating the checks actually ran) and zero `erc.unconnected_net` /
`erc.supply_short`. Per item 11, that supply-findings state is the graded
quantity — **not** the envelope's overall `status: "clean_partial"`, whose
`_partial` is the sky130 antenna table's met3-met5 coverage gap, a
different item's subject.

**The `erc.missing_tie` half is not computed, and the report says so
mechanically**: `erc_coverage.inapplicable` carries
`{"id": "erc.missing_tie:[]", "reason": "no_ties_declared"}`. Declaring
`ties[]` on the klt release line this repo's records cite pins collapses a
routed design into one island and reports a false `erc.supply_short`
(upstream [klayout-tools#2169](https://github.com/2AMLogic/klayout-tools/issues/2169),
reproduced four ways in `gf180-drone-fc`'s FRICTION F-034), so the spec
deliberately omits it — see the spec's own `_comment` block. What stands in
for the well-tie evidence, per the same records, is the real PDN the routed
artifact was produced with (`stages.place_and_route.power`:
`power.pdn: true`, `power.tapcell_master:
"sky130_fd_sc_hd__tapvpwrvgnd_1"`, straps on met1/met4/met5 — all covered by
the spec's stackup) and the same run's device-aware
`stages.lvs.power_connectivity.status: "match"` on power pins VGND, VPB and
VPWR. That is an absence-of-evidence disclosure, not a zero.

**Pinned tool state.** The committed report's provenance pins itself:
`provenance.input.content_hash` is `sha256:f234c14426e7…` — the committed
`utmi_stub.gds`, byte for byte — and `provenance.spec.content_hash` is the
committed spec. It was produced by klayout-tools at commit
`e8ca621a6961879cec1af60cc932c3b3d58ddcaa` (upstream main, unreleased
post-v0.5.0): the released `klt` v0.5.0 that this repo's flow records cite
predates `stackup[0].active_layer` and silently ignores it (its spec
validation accepts unknown keys), which would compute raw-poly antenna
denominators while the spec looks like it requires `poly ∩ diff`. Re-verify
either hash with `sha256sum`, and regenerate the report with the exact
invocation recorded in the spec's `_comment`.

## The real UTMI top (issue #117)

`flow/run_physical_utmi_top.py` copies the **nominal corner's** (`tt_025C_1v80`)
artifacts here, beside the stub's and under the same `<hdl_toplevel>.<role>`
naming, and runs the ERC supply read against the committed GDS:

| File | What it is | Produced by |
|---|---|---|
| `usb_utmi_top.gds` | Routed GDS of the real top (die 31 179 µm², utilization 43.8 %) | `klt place-and-route` (`gds_path`) |
| `usb_utmi_top.def` | Routed DEF | `klt place-and-route` (`def_path`) |
| `usb_utmi_top.asbuilt.v` | As-built gate-level netlist — the LVS reference | `klt place-and-route` (`verilog_path`) |
| `usb_utmi_top.extracted.spice` | Layout-derived netlist at cell granularity — the LVS layout side | `klt extract --abstract-cells` |
| `erc-supply-spec-usb_utmi_top.json` | The T1 item 11 supply spec for the real top, with sky130 well/substrate `ties[]` | committed data |
| `erc-supply-report-usb_utmi_top.json` | Verbatim `klt erc --format json` run of that spec against the committed GDS (9.0 MB: 3 203 per-gate antenna tables) | `klt erc` |
| `usb_utmi_top.spef` | Post-route parasitics of the committed GDS: one series R and one ground C per net plus vertical-overlap coupling, 1 005 nets. **The LVS-extraction's cell-level sibling, written for timing** | `klt extract --parasitics --spef` (issue #209) |
| `usb_utmi_top.sdf` | Post-route delay file for T1 item 7 (digital): `klt sta` with both clock domains declared, `read_spef` then `write_sdf` on the SPEF above and the committed DEF | `klt sta` (`sdf: true`, issue #209) |

The six physical-check files are hashed in the nominal record's
`provenance.artifacts`
(`flow/utmi-top/records/20261222-180034-a1712fd-tt_025C_1v80.md`); the SPEF
and SDF in the post-layout verification record's
(`flow/utmi-top/records/20261222-180521-a1712fd-tt_025C_1v80.md`, issue #209);
the other five corners' DEF/GDS stay in gitignored scratch and are provenance
only, as for the stub.

**Post-layout verification (T1 item 7, digital).** `flow/postlayout_verify_utmi_top.py`
derives the SPEF and the SDF from the committed GDS, DEF and as-built netlist
above — never from a re-run of the physical flow — and re-runs
`verification/test_usb_utmi_top.py` on `usb_utmi_top.asbuilt.v` with the SDF
back-annotated through `klt functional-verification`. 38 of the suite's 40
tests pass under annotated delays; the two white-box synchronizer-depth tests
read RTL-internal net names that synthesis renamed and raise `AttributeError`
on any gate-level netlist, which the record measures on a full-suite run and
discloses. The SPEF is byte-reproducible (`*DATE` is a fixed placeholder);
the SDF carries OpenSTA's `(DATE …)` stamp and is not, so a re-run replaces
it and must re-mint the record. `signoff/check.py` re-hashes the whole chain
(GDS → SPEF → SDF → regression) and binds the three layout inputs to the
latest physical record; editing any of them fails the signoff gate until both
flows are re-run ([`signoff/README.md`](../signoff/README.md), item 7 digital).

**Provenance.** The nominal corner ran at `a1712fd` with released klt
`0.10.0` (OpenROAD `26Q3-1510-g6cb3f2b704`, KLayout
`0.30.14`) on open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, except
DRC, which ran through the pinned release `klayout-tools==0.5.0` so its deck
hash is the one `flow/drc-deck-coverage.json` enumerates.

**Signoff.** `usb_utmi_top.gds` is cited for T1 item 2 (digital) through
`signoff/evidence/item-2-digital-layout.json`, a `klt signoff --attest 2`
stream attestation that binds this stream and the flow inputs
(`design/netlist/usb_utmi_top.v`, `flow/request-par-usb_utmi_top.json`,
`flow/run_physical_utmi_top.py`) by hash and carries the regeneration claim:
the driver's nominal-corner command, re-run on 2026-12-22 after the
six-corner run that minted the record, under the same toolchain, reproduced
the GDS, the DEF, the as-built netlist and the extracted netlist byte for
byte. This layout is new with issue #557 (the netlist is unchanged; the
place-and-route request now declares `clk_utmi` beside `clk_144`); the
byte-identity statement of the attestation it supersedes described the
previous layout only. Editing any of those four files fails the
signoff gate until the stream is re-attested
([`signoff/README.md`](../signoff/README.md), "Refresh the item 2 digital
attestation").

### DRC — `clean`, with its coverage quoted

`klt drc --deck sky130 --engine curated --top usb_utmi_top` reports
`status: clean`, `violation_count: 0` at all six corners, against deck
content hash `sha256:a903acb18b47d47e73460b10e9c80edd3466193ffc9da0c01c2103f7fdfcf36f`
(klt v0.5.0). That verdict is a claim about the 47 rules the curated deck
transcribes, nothing more. Read it with the deck's ten known gaps
(`flow/drc-deck-coverage.json`, quoted in every record) and with this run's own
coverage block:

- **10 rules never executed** because their layers are absent from the
  stream: `capm.enclosing.via3.1`, `capm.separation.via3.1`, `capm.space.1`,
  `capm.width.1`, `capm2.enclosing.via4.1`, `capm2.separation.via4.1`,
  `capm2.space.1`, `capm2.width.1`, `met3.enclosing.capm.1`,
  `met4.enclosing.capm2.1` (the MIM capacitor rules — no capm is drawn).
- **22 layers present in the stream that no rule in the deck references**:
  `64/5`, `64/16`, `64/59`, `65/44`, `66/15`, `67/5`, `67/16`, `68/5`,
  `68/16`, `69/5`, `69/16`, `72/5`, `72/16`, `78/44`, `81/4`, `83/44`,
  `93/44`, `94/20`, `95/20`, `122/16`, `235/4`, `236/0` — every label and
  pin layer, the `tap` layer 65/44, and the cell-boundary layers. Nothing in
  this deck looks at labels, so a mislabelled supply is DRC-clean by
  construction; that is LVS's and ERC's job below.
- `voltage_domain_warnings: []`.

The installed klt's deck is a later revision (`sha256:4c9f613f…`, more rules);
its gap enumeration has not been re-derived and reviewed, so the records pin
DRC to the reviewed deck rather than silently changing deck under the
disclosure.

### LVS — `match`, power `match`, no supply-to-signal pairing

`klt lvs` (layout = the extracted cell-level netlist, reference = the as-built
netlist in `gate-level-verilog` form) reports `status: match`, 0 errors, at
all six corners, with six warnings-only mismatches: the power-only cells
pruned before comparing (`topology.power_only_pruned`), four
`reference_port_alias_joined` warnings (`Clock`, `tx_dp`, `tx_dn` and
`pullup_en` are plain `assign` aliases in the netlist — `assign Clock =
clk_utmi` is a clock feed-through to an output port), and
`top_level_pins_anchored`. Counts at the nominal corner: 1 005 layout nets,
993 reference nets, 1 441 matched; 965 / 41 / 1 412 pins.

`power_connectivity.status: match` over 4 252 instances on pins `VGND`,
`VPB`, `VPWR`, 0 findings, `unchecked_expected_pins: []`. (`VPB` is admitted
by the installed klt's "declared by every instantiated master" rule; the
stub's spurious `Y` is gone on this build.)

**The stub's VGND → TXREADY correspondence artifact (#66, #69) is ABSENT on
the real top, at all six corners.** This is a measured absence, not a
judgement: `stages.lvs.supply_to_signal_pairings` in each record is read
mechanically from that corner's committed `lvs-report.json` (every
`net_correspondence` row whose layout net is a supply and whose reference net
is non-null), it is `[]` in all six, and `flow/check_records.py` re-derives
the list from the envelope and fails a record that disagrees. The rows that
pair `VGND`/`VPWR` with `"reference": null` — the dropped-supply-net behaviour
of a pin-less reference — are still present; what is gone is the pairing with
an unrelated signal net.

### ERC supply read — one island each, no short, ties checked

`klt erc layout/usb_utmi_top.gds layout/erc-supply-spec-usb_utmi_top.json
--top usb_utmi_top --deck sky130 --pdk sky130 --format json` on the committed
GDS. The connectivity half is the item-11 read and it is **clean**:

- `erc_status: clean`, `erc_finding_count: 0`.
- `VPWR` and `VGND` each resolve to **exactly one island**
  (`matched_islands: 1`, `expected_islands: 1`).
- **Both ties checked, none skipped**: `erc.missing_tie:["nwell_vpwr"]` (every
  merged n-well carries an n+ tap reaching VPWR on li1) and
  `erc.missing_tie:["psub_vgnd"]` (the substrate outside the n-wells carries a
  p+ tap reaching VGND). This is the half the stub's spec could only declare
  not-computed (`no_ties_declared`, klayout-tools#2169); the installed klt
  evaluates each tie in its own extraction.
- **No supply short, including through the substrate**:
  `erc.supply_short` and `erc.supply_short.substrate` are both under
  `checked` — `--deck sky130` is what lets klt measure substrate isolation
  (the `dnwell` layer) instead of reporting `substrate_isolation_undecidable`.
  `inapplicable` and `skipped` are empty.

The envelope's **overall `status` is `violations` (exit 3), and that is the
antenna scope's verdict, a different item's subject** — quoted in the record's
`stages.erc.antenna`, not graded here. Of 3 203 gate nets, 3 202 are
`pass_partial` (the sky130 antenna table has no poly/met3/met4/met5 limit:
`antenna:["levels"]`, `missing_antenna_limit`) and exactly **one `violate`**:
gate net `D,HI,VPWR`, antenna ratio 3 496 at li1 against a limit of 75. That
net is the VPWR supply reached through `sky130_fd_sc_hd__conb_1`, the
constant-bind cell that ties its `HI` output to VPWR on li1 inside the cell;
the reset synchronizers' `D` inputs are driven by it, so the ERC connectivity
model sees their gates on the VPWR net and attributes the whole supply grid's
conductor area (1 755 µm² of li1) to one 0.5 µm² gate. The model has no
diffusion-diode accounting on sky130 and no supply-net exemption, so a
supply-tied constant fails by construction; `klt place-and-route`'s own
device-aware antenna check reported 0 violations after repair. Filed upstream
as [klayout-tools#9453](https://github.com/2AMLogic/klayout-tools/issues/9453).
It is recorded, not waived: the report is committed verbatim, and the record's
antenna block must equal it.

`provenance.input.content_hash` of the report is `sha256:6646daa9…` — the
committed `usb_utmi_top.gds` — and `provenance.spec.content_hash` is
`sha256:14ee4af0…`, the committed spec; the lint checks the first against the
record's own GDS artifact hash and the second against the spec's
`provenance.inputs` hash.

### Timing coverage, stated plainly

Six-corner `klt sta` evidence is committed; none of it is a closure claim.
Setup closes at every corner on that corner's own rebuild (WNS 1.435 ns at
`ss_n40C_1v60`, the thinnest, to 5.14 ns at `ff_n40C_1v95`), and **hold now
passes at all six, each on its own rebuild** (`timing.hold_verdict: pass`,
0 violations, hold TNS 0):

| Corner | Hold WNS, superseded run `20261222-082604-7ceb48f` | Hold WNS, run `20261222-180034-a1712fd` |
|---|---|---|
| `ss_n40C_1v60` | **−0.04795 ns** (3 endpoints, TNS −0.14385 ns) | **+0.10277 ns** |
| `ss_100C_1v60` | +0.01544 ns | +0.01544 ns |
| `tt_025C_1v80` | +0.02651 ns | +0.02651 ns |
| `tt_100C_1v80` | +0.03649 ns | +0.03649 ns |
| `ff_n40C_1v95` | +0.02132 ns | +0.02132 ns |
| `ff_100C_1v95` | +0.03459 ns | +0.03459 ns |

What changed (issue #557) is the place-and-route request, which now declares
`clk_utmi` beside `clk_144` in the asynchronous groups the gating STA request
already used. Two things follow, and they are different things:

- **The 30 MHz domain has a clock tree.** Every corner's
  `place_and_route.clock_roots` lists both domains (269 registers on
  `clk_144`, 43 on `clk_utmi`), and `flow/run_physical_utmi_top.py` fails a
  corner whose roots are not one per declared domain. The `clk_utmi` tree is
  five `buf_4` clock buffers (one root, four leaves) at every corner; `Clock`
  is still the plain feed-through `assign Clock = clk_utmi`, with no cell
  between the two ports.
- **Place-and-route's hold repair now sees the `clk_utmi` domain.** At
  `ss_n40C_1v60` it found the three failing endpoints the superseded record
  counted and inserted one `dlygate4sd3_1` on `rst_utmi_n`, between the reset
  synchronizer's output flop (`_52_`) and the three `clk_utmi` flops it
  releases. No other corner's build has a hold cell, because none had a
  violation to repair.

**The hold figures above are an ideal-clock measurement, and the tree does not
enter them.** The gating `klt sta` session reports `clock_mode: ideal` with no
parasitics annotated, as it did before, which is why five corners' margins are
unchanged to five decimals: the closure at `ss_n40C_1v60` is the delay cell, not
the tree. The thinnest margin is still a reset-removal check at every corner —
`_52_/Q → _20_/RESET_B` (`rst_utmi_n` deasserting into a `clk_utmi` flop) at
five, 0.015 ns at `ss_100C_1v60`, and a removal check inside `u_rx_cdc` at
`ss_n40C_1v60` now that the repaired path is no longer the worst. The
post-layout record's SDF-writing session annotates the nominal corner's SPEF
and reports hold WNS +0.040 ns there, also under ideal clocks; no
propagated-clock hold check of this layout is recorded.

**Six corners were timed on six layouts, and one is committed.** Each verdict
above is on that corner's own rebuild
([`flow/README.md`](../flow/README.md), "Each corner gets its own full
rebuild"). The build committed here is the nominal corner's, which has no hold
cell, and its own cross-corner sweep says it does not close at the slow
corners: `stages.place_and_route.native_corner_sweep` in the nominal record —
place-and-route re-timing the committed DEF against every committed liberty
corner — reads setup −2.389 ns and hold −0.027 ns at `ss_n40C_1v60`, and setup
−0.642 ns at `ss_100C_1v60`. The same sweep is negative for hold at
`ss_n40C_1v60` in every build but that corner's own (−0.026 to −0.033 ns), and
non-negative at all six liberty corners only for the `ss_n40C_1v60` build
(setup 0.12 to 5.02 ns, hold 0.14 to 0.28 ns). The setup shortfall of the
nominal build was already in the superseded records; the hold shortfall is
newly visible, because before #557 place-and-route knew one clock and its
sweep never timed this path. So the violation is closed where it was
measured, on the `ss_n40C_1v60` build, and the committed layout is not that
build: #902.

**Item 5 is still not eligible**, for one measured reason and one structural
one:

1. **36 endpoints are unconstrained at every corner**: the twenty output
   ports (each record's truncated 20-name sample) and, read from the as-built
   netlist, sixteen input-capture flop pins have no arrival or required time,
   because the ratified spec levies no I/O timing budget and none was invented
   (decision record 0011 proposes one and is not ratified).
   `constraint_completeness` is therefore `incomplete` everywhere.
2. The 144 MHz / 30 MHz crossing is **not timed** — the two clocks are in
   asynchronous groups, as decision record 0001 (Decision 3) defines them. The
   `sta_cdc` probe times it as if the clocks were synchronous and reports what
   that assumption is worth: WNS −0.53 to −2.67 ns and TNS −22 to −240 ns
   across the six corners.

Both clock domains are constrained (`unclocked_registers: 0` in the gating
session; the 30 MHz domain alone has ≥ 30 ns of setup slack at every corner).
One implementation fact the records disclose rather than fix: each P&R
envelope reports `max_transition` / `max_capacitance` counts (19–405 / 1–20)
that the standalone STA session does not reproduce.

## Where the DRC and LVS reports land

**Not here.** Reports are evidence, and evidence lives with the
evidence-record convention:

```
flow/smoke-utmi_stub/
  records/<record-id>.md                 # the human-readable verdict + provenance
  artifacts/<record-id>/drc-report.json  # `klt drc` envelope, verbatim
  artifacts/<record-id>/lvs-report.json  # `klt lvs` envelope, verbatim
  artifacts/<record-id>/extract-report.json
  artifacts/<record-id>/place-and-route-report.json
  artifacts/<record-id>/sta-report.json
  artifacts/<record-id>/synthesize-report.json
```

with `<record-id>` = `<YYYYMMDD>-<HHMMSS>-<short-git-sha>-<corner-id>`. There
is one such directory per corner per run, and DRC/LVS are run on **every**
corner's own GDS, not only the nominal one committed here.

Records are append-only: never edited, never deleted, enforced by
`flow/check_records.py` and by CI. See
[`flow/README.md`](../flow/README.md) for the full convention, the required
fields, the freshness rule, and what the current verdicts do and do not
claim.

## Regenerating

```bash
PDK=sky130A python3 flow/run_flow.py                      # the stub's four files + ERC pair
PDK=sky130A python3 flow/run_physical_utmi_top.py          # usb_utmi_top.* + its ERC pair
PDK=sky130A python3 flow/postlayout_verify_utmi_top.py     # usb_utmi_top.{spef,sdf} + the item-7 record
```

Everything in this directory is a build product. Editing a file here by hand
invalidates every record whose `provenance.artifacts` cites its content hash,
and the lint will say so.

## Analog leaves

The analog partition's layouts live under
[`analog/`](analog/README.md), one directory per leaf, with their own generator,
reports and conventions. They are separate from the `utmi_stub` smoke artifacts above and
are real leaf layouts rather than toolchain plumbing,
but anchor no sign-off claim until every analog leaf has one.
