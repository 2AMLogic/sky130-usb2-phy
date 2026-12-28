# `layout/` — committed physical artifacts

**The `usb_utmi_top` files are the real UTMI digital top**, and they anchor
claims about that top's physical implementation — whatever its verdicts say.
They landed with the six-corner physical records of issue #117 and are
described under ["The real UTMI top"](#the-real-utmi-top-issue-117) below.
Nothing named `utmi_stub` is committed here any more: [the stub's
copies](#the-stubs-copies-1013-1022) were removed in #1022. Nothing named
`utmi_stub` may be cited as evidence for a `spec/` claim.

## The real UTMI top (issue #117)

`flow/run_physical_utmi_top.py` copies the **layout-of-record corner's**
(`ss_n40C_1v60`) artifacts here, under the `<hdl_toplevel>.<role>` naming, and
runs the ERC supply read against the committed GDS. The layout of record is
the build that closes at all six committed corners ([decision record 0017](../spec/decision-records/0017-utmi-top-layout-of-record.md),
#902); before it the nominal corner's build was the one committed.

| File | What it is | Produced by |
|---|---|---|
| `usb_utmi_top.gds` | Routed GDS of the real top | `klt place-and-route` (`gds_path`) |
| `usb_utmi_top.def` | Routed DEF | `klt place-and-route` (`def_path`) |
| `usb_utmi_top.asbuilt.v` | As-built gate-level netlist — the LVS reference | `klt place-and-route` (`verilog_path`) |
| `usb_utmi_top.extracted.spice` | Layout-derived netlist at cell granularity — the LVS layout side | `klt extract` (`abstract_cells`) |
| `erc-supply-spec-usb_utmi_top.json` | The T1 item 11 supply spec for the real top, with sky130 well/substrate `ties[]` | committed data |
| `erc-supply-report-usb_utmi_top.json` | Verbatim supply-connectivity and antenna report for that spec and the committed GDS, in the compact graded form: `gates[]` keeps only the rows that did not pass and `antenna_summary` counts every gate per verdict (issue #954) | `klt erc --format json --omit-antenna-tables` (klt ≥ 0.10.11) |
| `usb_utmi_top.spef` | Post-route parasitics for timing, extracted from the committed GDS with one series R and one ground C per net plus vertical-overlap coupling | `klt extract` (`parasitics`, `spef`; issue #209) |
| `usb_utmi_top.sdf` | Post-route delay file for T1 item 7 (digital): `klt sta` with both clock domains declared, `read_spef` then `write_sdf` on the SPEF above and the committed DEF | `klt sta` (`sdf: true`, issue #209) |

Naming is `<hdl_toplevel>.<role>.<ext>`, with the routed DEF/GDS taking the
bare `<hdl_toplevel>.<ext>` form. One top-level design per name — there is no
per-corner or per-run suffix here, because only one corner's artifacts are
ever committed.

The other five committed corners each get a full, independent rebuild, but
their DEF/GDS stay in gitignored scratch under `flow/build/`. Their content
hashes are recorded in their evidence records, so a run is reproducible and
auditable; the files themselves are regenerated on demand rather than stored
six times over.

In the [UTMI top records](../flow/utmi-top/records/), use the newest
`physical` record of the layout-of-record corner (`ss_n40C_1v60`) and the
newest `synthesis-only` and `postlayout-verification` records of the nominal
corner (`tt_025C_1v80`, the synthesis and SDF delay corner). The `physical`
record hashes the GDS, DEF, as-built and extracted netlists, and ERC report
in `provenance.artifacts`. It hashes the ERC spec in `provenance.inputs`.
The `postlayout-verification` record hashes the SPEF and SDF in
`provenance.artifacts`. Every corner's `physical` record times the one
committed DEF: `timing.timed_def.sha256` is its digest on all six, and the
lint fails a standing record whose gating STA read another DEF. The other
corners' own rebuilds stay in gitignored scratch; their records describe them
under `stages.place_and_route`, `extract`, `lvs` and `drc` as a tool-load
exercise, not as verdicts of record, and give their paths.

**Post-layout verification (T1 item 7, digital).** `flow/postlayout_verify_utmi_top.py`
derives the SPEF and the SDF from the committed GDS, DEF and as-built netlist
above — never from a re-run of the physical flow — and re-runs
`verification/test_usb_utmi_top.py` on `usb_utmi_top.asbuilt.v` with the SDF
back-annotated through `klt functional-verification`. The cited regression
passes under annotated delays. The full-suite run also exercises the
white-box synchronizer tests, which raise `AttributeError` because synthesis
renamed the RTL nets they inspect. The record lists those exclusions in
`stages.functional_verification.testcase_selection`.
The SPEF is byte-reproducible (`*DATE` is a fixed placeholder).
The SDF carries OpenSTA's `(DATE …)` stamp, so a re-run replaces
it and must re-mint the record. `signoff/check.py` re-hashes the whole chain
(GDS → SPEF → SDF → regression) and binds the three layout inputs to the
latest physical record; editing any of them fails the signoff gate until both
flows are re-run ([`signoff/README.md`](../signoff/README.md), item 7 digital).

**Provenance.** The physical record gives the source revision in
`git_revision` and the klt version by stage, OpenROAD, KLayout and PDK
versions in `provenance`. DRC uses the reviewed deck pinned in
[`flow/drc-deck-coverage.json`](../flow/drc-deck-coverage.json).

**Signoff.** The [T1 item 2 digital attestation](../signoff/evidence/item-2-digital-layout.json)
cites `usb_utmi_top.gds`. The `klt signoff --attest 2` report binds this
stream and the flow inputs
(`design/netlist/usb_utmi_top.v` and `flow/request-par-usb_utmi_top.json`)
by hash. The attestation records that
re-running the layout-of-record corner under the same toolchain reproduced the GDS,
DEF, as-built netlist and extracted netlist byte for byte. That claim applies
to the layout identified by the attestation. Editing the stream or either
input requires [refreshing the attestation](../signoff/README.md#refresh-the-item-2-digital-attestation)
to pass the signoff gate. The driver, `flow/run_physical_utmi_top.py`, is not
bound, so a driver edit no longer forces a re-run (#964).

### DRC — `clean`, with its coverage quoted

`klt drc --deck sky130 --engine curated --top usb_utmi_top` reports
`status: clean`, `violation_count: 0` on the committed stream and on every
corner's rebuild, against deck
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
netlist in `gate-level-verilog` form) reports `status: match` at all six
corners. The warnings cover pruning power-only cells, joining plain
`assign` port aliases and anchoring top-level pins by name. Each physical
record lists the warnings and comparison counts in `stages.lvs`.

The separate power check reports `power_connectivity.status: match` on
`VGND`, `VPB` and `VPWR`, with every expected pin checked. klt includes
`VPB` because every instantiated master declares it.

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

`uvx --from klayout-tools==0.10.12 klt erc layout/usb_utmi_top.gds
layout/erc-supply-spec-usb_utmi_top.json --top usb_utmi_top --deck sky130
--pdk sky130 --omit-antenna-tables --format json` reads the committed GDS.
Combining `--omit-antenna-tables` and `--pdk` requires klt 0.10.11 or later.
The connectivity half is the item-11 read and it is **clean**:

- `VPWR` and `VGND` each resolve to **exactly one island**
  as the supply spec requires.
- **Both ties checked, none skipped**: `erc.missing_tie:["nwell_vpwr"]` (every
  merged n-well carries an n+ tap reaching VPWR on li1) and
  `erc.missing_tie:["psub_vgnd"]` (the substrate outside the n-wells carries a
  p+ tap reaching VGND). This is the half the stub's spec (removed, see
  below) could only declare not-computed (`no_ties_declared`,
  klayout-tools#2169); the installed klt evaluates each tie in its own
  extraction.
- **No supply short, including through the substrate**:
  `erc.supply_short` and `erc.supply_short.substrate` are both under
  `checked` — `--deck sky130` is what lets klt measure substrate isolation
  (the `dnwell` layer) instead of reporting `substrate_isolation_undecidable`.
  `inapplicable` and `skipped` are empty.

The envelope's **overall `status` is `clean_partial` (exit 0), and that is
the antenna scope's verdict, a different item's subject** — quoted in the
record's `stages.erc.antenna`, not graded here. No gate violates the ratio
check. The gate nets are `pass_partial` where the sky130 antenna table lacks
poly/met3/met4/met5 limits (`antenna:["levels"]`, `missing_antenna_limit`).
The one row `gates[]` keeps is gate net `D,HI,VPWR`, the VPWR supply reached
through `sky130_fd_sc_hd__conb_1`, the constant-bind cell that ties its `HI`
output to VPWR on li1 inside the cell; the reset synchronizers' `D` inputs
are driven by it, so the ERC connectivity model sees their gates on the VPWR
net and attributes the whole supply grid's li1 conductor area to one gate.
klt exempts a gate on a supply net from the ratio check
(`antenna_exemption`, `reason: "supply_net"`): the row is kept with
`unchecked` verdicts and null ratios and counted under `exempt`, and its
levels are `inapplicable` in `coverage`. Before that exemption
([klayout-tools#9453](https://github.com/2AMLogic/klayout-tools/issues/9453),
closed 2026-12-08) the same net was a `violate` and the status
`violations`: the model has no diffusion-diode accounting on sky130, so a
supply-tied constant failed by construction. The device-aware antenna check
in `klt place-and-route` passed after repair. It is recorded, not waived: the
report is committed verbatim, and the record's antenna block must equal it.

**The committed form is the compact one (issue #954).** With
`--omit-antenna-tables`, `gates[]` keeps only the rows whose verdict is not
`pass` or `pass_partial` — here the one exempt row — and `antenna_summary`
carries what the dropped rows said: `gates`, one count per verdict (`pass`,
`pass_partial`, `violate`, `unchecked` and `exempt`; the five add up to
`gate_count`, 3407), and `levels[]`, one entry per stackup level with its
pass, violate and unchecked counts, how many gates have conductor on it, and
the worst graded ratio with its gate. Verdicts, findings, coverage and the
exit code are those of the same run without the flag, and `klt erc --check
<report> --rerun` replays the flag from `antenna_tables_omitted: true`. The
full table — 9.5 MB and 280,000 lines, against 0.5 MB and 14,000 here, and
rewritten by every layout change — is regenerated in seconds by leaving the
flag out.

The lint checks the ERC report's `provenance.input.content_hash` against the
physical record's hash of `usb_utmi_top.gds` and its
`provenance.spec.content_hash` against the spec's `provenance.inputs` entry
in that record. It holds the record's `stages.erc.antenna.verdicts` to the
report's `antenna_summary.gates` — it never re-counts `gates[]`, which keeps
only the non-passing rows — and a report without `antenna_summary` is a
finding of its own.

**The stub's read this spec is described against is no longer committed.**
The spec's `_comment` describes it as "the stub's
layout/erc-supply-spec.json with two changes" and its stackup and vias as
"identical to the stub's spec". That spec and its report,
`layout/erc-supply-report.json`, were a `klt erc` read of `utmi_stub`
committed for issue #72. Issue #872 removed them after `utmi_stub.gds` was
regenerated and the unused report described a superseded layout. Both files can be
found at `75be39a5` (`git show 75be39a5:layout/erc-supply-spec.json`). The
`_comment` still names the removed file because the spec is a hashed input of
the physical record. The #557 records used the spec from before the removal.
Correcting the comment therefore requires re-running the physical flow with
the edited spec.

**Where the stackup's layer numbers come from.** The removed spec recorded
the derivation, and its `stackup`, `vias` and `nets` blocks are the ones the
real top's spec carries unchanged. The GDS layer numbers are sky130's own
drawn-layer numbers, resolved from the PDK's
`libs.tech/klayout/tech/sky130A.lyp` (volare open_pdks
`c6d73a35f524070e85faff4a6a9eef49553ebc2b`) and cross-checked against
klayout-tools' curated sky130 deck layer table
(`src/klayout_tools/decks/sky130.py`), agreeing in every entry:

| Layer | GDS | Layer | GDS |
|---|---|---|---|
| `diff.drawing` | 65/20 | `met2.drawing` | 69/20 |
| `poly.drawing` | 66/20 | `via2.drawing` | 69/44 |
| `licon1.drawing` | 66/44 | `met3.drawing` | 70/20 |
| `li1.drawing` | 67/20 | `via3.drawing` | 70/44 |
| `mcon.drawing` | 67/44 | `met4.drawing` | 71/20 |
| `met1.drawing` | 68/20 | `via4.drawing` | 71/44 |
| `via.drawing` | 68/44 | `met5.drawing` | 72/20 |

The derivation used the stub's PDK revision. When the stub spec was removed
(#872), a check against the real top's `sky130A.lyp` confirmed each entry.
That check covered only the PDK layer map.

### Timing coverage, stated plainly

**Setup and hold pass at all six corners on the one committed layout.** The
gating STA session clocks every register in both domains and measures hold
with ideal clocks and no annotated parasitics. Each physical record gives
the setup and hold slacks in `timing` and identifies the limiting hold path
in `timing.coverage.worst_hold_path`, a reset-removal check at every corner.

Place-and-route builds separate clock trees for `clk_144` and `clk_utmi` (#557).
The driver checks for a root per domain in `stages.place_and_route.clock_roots`.
The output `Clock` remains a direct feed-through from `clk_utmi`. Including
`clk_utmi` in hold repair allowed the cold slow build (`ss_n40C_1v60`) to
repair the reset-removal path on `rst_utmi_n` with a delay cell. Only that
build needed the repair. The ideal-clock gate measures the added data-path
delay. The nominal post-layout SDF-writing session also passes hold with SPEF
parasitics and ideal clocks. Propagated-clock hold remains unverified.

**The layout of record is the build that closes at all six corners** (#902,
decision record 0017). Place-and-route times each rebuild against every
Liberty corner and reports the result in
`stages.place_and_route.native_corner_sweep`. The cold slow build
(`ss_n40C_1v60`) is the only one that passes setup and hold across its own
sweep; every other build fails hold at the cold slow corner, a path the sweep
first covered when #557 added the second clock, and the nominal build also
failed setup there. Under the gating request, the nominal DEF that was
committed before 0017 read setup −0.462 ns and hold −0.048 ns at
`ss_n40C_1v60`. The committed DEF is now the `ss_n40C_1v60` build's, and the
six standing records time it (setup WNS / hold WNS, ns):

| Corner | Setup WNS | Hold WNS |
|---|---|---|
| `ss_n40C_1v60` | +1.435 | +0.103 |
| `ss_100C_1v60` | +1.296 | +0.191 |
| `tt_025C_1v80` | +4.292 | +0.153 |
| `tt_100C_1v80` | +4.172 | +0.164 |
| `ff_n40C_1v95` | +5.348 | +0.119 |
| `ff_100C_1v95` | +5.189 | +0.135 |

No TNS at any corner.

**T1 item 5 (digital) remains ineligible.** At every corner, output ports and
input-capture flop pins remain unconstrained in the absence of a ratified I/O
timing budget (proposed in DR-0011). The gate reports incomplete constraints
and excludes the asynchronous crossing defined by DR-0001. The UTMI-only
session passes setup at every corner. The CDC probe reports negative slack
when it treats the clocks as synchronous. Place-and-route reports transition
and capacitance violations that standalone STA does not reproduce. For the
session definitions and how the flow computes eligibility, see
[Timing: two clocks, four STA sessions](../flow/README.md#timing-two-clocks-four-sta-sessions).

## Where the DRC and LVS reports land

**Not here.** Reports are evidence, and evidence lives with the
evidence-record convention:

```
flow/utmi-top/
  records/<record-id>.md                 # the human-readable verdict + provenance
  artifacts/<record-id>/drc-report.json  # `klt drc` envelope, verbatim
  artifacts/<record-id>/lvs-report.json  # `klt lvs` envelope, verbatim
  artifacts/<record-id>/extract-report.json
  artifacts/<record-id>/place-and-route-report.json
  artifacts/<record-id>/sta-report.json  # the gating session; the readouts sit beside it
```

with `<record-id>` = `<YYYYMMDD>-<HHMMSS>-<short-git-sha>-<corner-id>`. There
is one such directory per corner per run, and DRC/LVS are run on **every**
corner's own rebuild, not only the layout of record committed here. Only the
layout-of-record corner's DRC, LVS and ERC are verdicts of record; the
signoff manifest cites that corner's record.

Records are append-only: never edited, never deleted, enforced by
`flow/check_records.py` and by CI. See
[`flow/README.md`](../flow/README.md) for the full convention, the required
fields, the freshness rule, and what the current verdicts do and do not
claim.

## Regenerating

Use klt 0.10.0 on PATH for the standing layout and post-layout flow. The
physical driver uses the coverage-pinned klt 0.5.0 for DRC and defaults to
klt 0.10.12 for the compact ERC report.

```bash
PDK=sky130A python3 flow/run_physical_utmi_top.py --erc-klt-from klayout-tools==0.10.12
PDK=sky130A python3 flow/postlayout_verify_utmi_top.py     # usb_utmi_top.{spef,sdf} + the item-7 record
```

Everything in this directory is a build product. Editing a file here by hand
invalidates every record whose `provenance.artifacts` cites its content hash,
and the lint will say so.

## The stub's copies (#1013, #1022)

Until #1022 the stub's flow driver copied its **nominal corner's**
(`tt_025C_1v80`) four physical artifacts here: `utmi_stub.gds`,
`utmi_stub.def`, `utmi_stub.asbuilt.v` and `utmi_stub.extracted.spice`.
`utmi_stub` is nine flip-flops with no combinational logic; the copies were
toolchain plumbing that anchored no design claim and that no code read. The
driver was retired in #1013 and the copies removed with it.

The records under `flow/smoke-utmi_stub/records/` are frozen and keep citing
the four paths and their hashes as evidence of what that run produced; the
files remain in git history (`git show 366e3231:layout/utmi_stub.gds`). What
is given up is a browsable routed stream of the trivial design in the working
tree. A new one means running the six `klt` stages the
`flow/request-*-utmi_stub.json` documents describe, by hand: the stub records
are no longer re-minted, so the lint does not ask freshness of them
([`flow/README.md`](../flow/README.md), "The freshness rule").

## Analog leaves

The analog partition's layouts live under
[`analog/`](analog/README.md), one directory per leaf, with their own generator,
reports and conventions. They are separate from the `usb_utmi_top` artifacts
above and are real analog leaf layouts, but anchor no sign-off claim until
every analog leaf has one.
