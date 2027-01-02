# `flow/` — the digital physical flow and its evidence-record convention

**`rtl/utmi_stub.v` is toolchain plumbing only, and the records under
`flow/smoke-utmi_stub/` anchor no design claim.** It is nine flip-flops with
no combinational logic — a registered pass-through that borrows UTMI signal
*names* from `spec/usb2-phy.md` §3 and implements none of UTMI's behaviour.
It ran through the physical flow because a design that trivial makes every
failure in the flow unambiguously a *tool* failure: there is no circuit
complex enough to blame. Its driver was retired in #1013, so those records
are **frozen** (["The frozen stub records"](#the-frozen-stub-records-1013)):
they stay, unedited, as evidence of what the toolchain reported, and nothing
re-mints them. Nothing under `flow/smoke-utmi_stub/` says anything about the
USB 2.0 PHY's eventual area, timing, or correctness, and no record there may
be cited as evidence for a `spec/` claim. The real UTMI digital layer has its
own drivers and its own records in this same format, under
`flow/utmi-top/records/`.

**This file is the authoritative convention.** `flow/check_records.py` is its
enforcement. Where the two disagree, this file wins and the script is the
thing that gets fixed.

**For what the records in this directory add up to, read
[`docs/characterization.md`](../docs/characterization.md)** — the
authoritative characterization summary, which indexes every row of
`spec/usb2-phy.md` §6 against the evidence that exists, per corner.

---

## What the flow does

Six stages, all driven through `klt` — never a raw `openroad` or `klayout`
subprocess (`CLAUDE.md`). The stub's six committed requests name them; the
real top has a `request-*-usb_utmi_top.json` of its own for each, and its
drivers are what run the flow today:

| # | Stage | Command | The stub's committed request |
|---|---|---|---|
| 1 | Synthesis | `klt synthesize` (Yosys) | `request-synth-utmi_stub.json` |
| 2 | Place & route | `klt place-and-route` (OpenROAD) | `request-par-utmi_stub.json` |
| 3 | Timing | `klt sta` (OpenSTA) | `request-sta-utmi_stub.json` |
| 4 | Extraction | `klt extract` (KLayout) | `request-extract-utmi_stub.json` |
| 5 | LVS | `klt lvs` (KLayout `NetlistComparer`) | `request-lvs-utmi_stub.json` |
| 6 | DRC | `klt drc` (klt's curated sky130 deck) | `request-drc-utmi_stub.json` |

Stage 2 produces the routed DEF, the merged GDS, **and** the as-built
gate-level netlist (`write_verilog`, with CTS buffers, resizes and antenna
diodes included). Stage 5 compares the layout-derived netlist against *that*
as-built netlist — not against stage 1's pre-CTS synthesis netlist, which
describes a different design.

Every stage is committed **data**, not prose. A driver does exactly three
things to those documents (`run_flow.resolve_*` and `chain_*`): substitutes
the corner, rewrites relative paths to absolute, and chains one stage's output
into the next stage's input. It never invents a parameter that is not in a
committed file.

### One of the six requests is not a `klt` schema

`request-drc-utmi_stub.json` carries a repo-local
`usb2phy.flow.drc-invocation/1` schema that `run_flow.drc_argv` translates into
argv (the one translation; `run_physical_utmi_top.py` applies it to the real
top's template, issue #549). The reason is
the deck pin: DRC runs through the klt release
[`drc-deck-coverage.json`](drc-deck-coverage.json) pins the curated deck to
(`klayout-tools==0.5.0`), and `klt drc` takes no request document in that
release. Later releases take one
([klayout-tools#1867](https://github.com/2AMLogic/klayout-tools/issues/1867)),
so the file should be *replaced* by a real request when the deck pin moves, not
kept alongside one.

### What the extraction requests set, and why

The three extraction templates are `klt.extract.request/1` documents. klt
refuses a request with a key it does not know, so they carry no notes; the
reasons are here.

- **`abstract_cells`** (all three): every standard cell becomes a pin-only
  black box. A digital gate-level LVS needs it: the reference side is
  `klt place-and-route`'s as-built `write_verilog` netlist, which instantiates
  cells, not transistors, so a transistor-level extraction could never match
  it. In the parasitics run it makes the SPEF's `*CONN` entries name the
  gate-level instances `klt sta` links from the routed DEF.
- **`def_net_names`** (all three): every routed net takes its DEF name
  (klayout-tools#951), so the SPEF's `*D_NET` names are the strings the OpenSTA
  session has linked. Without it almost nothing annotates.

The two real-top templates also set:

- **`omit_dead_metal`**: the report leaves out the `dead_metal` rows, one per
  metal cluster that joins no extracted net. With `abstract_cells` set, the
  wiring inside every abstracted cell is such a cluster, so the list grows with
  the instance count and nothing here reads it. klt still detects dead metal:
  the report keeps the totals per layer in `dead_metal_summary` and the one
  warning that states them, and says `dead_metal_omitted: true`. To get the
  rows, run the archived request again without this key.

`request-extract-parasitics-usb_utmi_top.json` alone also sets:

- **`parasitics`, `spef`**: real per-net R/C of the committed routed stream,
  written as SPEF for the SDF-producing `klt sta` session. klt resolves a
  relative path in a request against the request's own directory; the driver
  saves the request in its work directory, so the SPEF lands there.
- **`def_net_connections`**: device-terminal (`*I <inst>:<pin>`) connectivity
  from the DEF's `NETS` section (klayout-tools#961), so `read_spef` attaches
  each net's parasitics to its driver and load pins instead of discarding the
  `*D_NET` block as unconnected.
- **`def_pins`**: needed beside `def_net_connections` (klayout-tools#3257). It
  restricts the promoted pins to the DEF's own `PINS` section, so only real
  design ports remain SPEF ports.
- **`report_parasitics: "slim"`**: the report leaves out what the SPEF already
  carries, chiefly each net's coupling list, and keeps the totals, the per-net
  R and C and the integrity summary.
- **`no_netlist`**: the SPICE netlist is the LVS extraction's deliverable
  (`request-extract-usb_utmi_top.json`), already committed as
  `layout/usb_utmi_top.extracted.spice`.

## Running it

The real top is run by its two drivers, documented under ["Synthesis-only
records and the `utmi-top` experiment"](#synthesis-only-records-and-the-utmi-top-experiment)
and ["Real-top physical driver and records"](#real-top-physical-driver-and-recordsflowrun_physical_utmi_topy-issues-116117)
below. The stub has no driver any more (["The frozen stub records"](#the-frozen-stub-records-1013)).
What every run needs:

`klt`, `uvx`, a `sky130A` PDK install, and an `openroad` binary on `$PATH` —
see [`docs/environment-setup.md`](../docs/environment-setup.md). DRC runs
through `uvx --from` at the release `drc-deck-coverage.json` pins
(`--drc-klt-from` overrides); the other five stages use the installed `klt`. If
DRC still ran a different deck, the run exits `2` before writing that corner's
record.
Scratch lands under `flow/build/` (gitignored). Records and raw `klt`
envelopes land under `flow/<experiment>/` (committed). The real top commits
its **layout-of-record** corner's build under `layout/` — `ss_n40C_1v60`
since decision record 0017, the nominal corner's before it; see
[`layout/README.md`](../layout/README.md) and "Timing: two clocks" below. The
stub's nominal-corner copies under `layout/` were removed in #1022.

Exit codes: `0` every gate passed, `1` a gate failed (negative WNS, DRC
violations, LVS mismatch), `2` a stage or the environment failed outright.

### How the PDK root is resolved

The drivers resolve the PDK root through `run_flow.resolve_pdk_root` (the
analog layout checks too). It uses `$PDK_ROOT` when it is set and `~/.ciel`
otherwise, exports the result as `PDK_ROOT` before invoking any stage, and refuses a tree whose
open_pdks revision differs from the pin in `sim/corners.json`. Nothing else is
searched: with the PDK in neither place the run exits `2` and asks for
`PDK_ROOT` — see [`docs/environment-setup.md`](../docs/environment-setup.md).

## Analog layout records (issue #167)

`flow/analog-layout-<block>/` holds the append-only records for an analog leaf's
layout (`record_kind: "analog-layout"`), minted by
`layout/analog/<block>/run_checks.py --record`. They share this directory's
mechanics (manifest, base-ref comparison, freshness, supersession) but have no
corner and no timing: the record id ends in the block name, not a corner, and
`ANALOG_LAYOUT_REQUIRED_FIELDS` in `check_records.py` is normative. On top of
the shared rules the lint (`check_analog_layout`) fails a record unless:

- the curated DRC verdict is clean **and** quotes its coverage (`deck_scope`,
  `rules_skipped`, `layers_in_stream_without_rules`, `voltage_domain_warnings`);
- the PDK-native DRC run is clean against its `--expect-rule-categories`
  assertion (without it a zero-finding native run is `coverage_unknown`);
- PDK runset LVS is `match` with equal, non-zero device/net/pin counts and only
  listed warnings, and the record explains `body_verification: null`. Records
  that pin a curated LVS request also freeze the comparison with MOS fingers
  combined, which retains the measured `match` or `mismatch`. Older records also
  carry `lvs-curated-baseline-report.json`, the same comparison without the
  request's `options`; new ones do not (#955);
- every supply net in the ERC report is exactly one island, the ties were
  actually *checked* (a skipped tie is not a pass), and `erc_finding_count` is 0.
  Records minted after `ANALOG_SUBSTRATE_ISOLATION_CUTOFF` (#591) must also
  record a verifiable `stages.erc.deck` (`sky130`), bind `spec_sha256` to
  `erc-supply-spec.json`, evaluate `erc.supply_short.substrate` with empty
  `supply_short_inapplicable` (verified against the frozen
  `erc-supply-report.json`), record the measured `dnwell` (`64/18`) and `nwell`
  (`64/20`) isolation-layer geometry, carry exactly the eleven ERC fields
  `record_projections.analog_erc_fields` reads from that frozen report -- the
  one projection the record writer takes from its own in-memory report
  (#1053) -- and match the frozen curated LVS report's
  supply-net correspondence -- `record_projections.supply_net_correspondence`
  of that report, the one projection the record writer also records with, so
  the writer cannot mint rows the lint rejects (#748) -- and its separate
  `power_connectivity` block;
- the GDS is the one the generator reproduces, the open_pdks revision is accepted by
  `sim/pdk-pins.json`, and the frozen report copies match their hashes;
- `design.anchors_design_claim` is `false`: one leaf does not anchor a block claim.

`--record` names the newest existing record in `supersedes`. A leaf whose chain
has forked (issue #438, reported as a warning) keeps several standing tips and
the lint asks freshness of each, so a re-run that retires one of them passes
`--supersedes <record-id>`; the id must be a record of that leaf.

The conventions the layouts follow are in
[`layout/analog/README.md`](../layout/analog/README.md).

## Corner matrix

`flow/corners.json` is the single source of truth, and it is **not
provisional**. It transcribes the six shipped `sky130_fd_sc_hd` corners that
`spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md`
Decision 5 commits to:

```
ss_n40C_1v60   ss_100C_1v60   tt_025C_1v80   tt_100C_1v80   ff_n40C_1v95   ff_100C_1v95
```

`tt_025C_1v80` is nominal. Decision 5 names `ss_n40C_1v60` the presumptive
setup-binding corner (sky130's low-Vdd temperature inversion) and
`ff_n40C_1v95` the presumptive hold-binding one — both stated there as design
targets awaiting real STA, which is what this flow is for. Issue #11 proposed
an interim slow/typ/fast triple *pending* that decision record; the record
landed first, so this flow adopts the full committed six instead.

A run covering fewer than all six corners must state why, in
`--subset-justification`; the justification is written into every record the
run produces, and `check_records.py` rejects a subset record without one.

**Each corner gets its own full rebuild** — synthesis and place-and-route are
re-run against that corner's liberty, not just re-timed. That is more
expensive than one build swept across corners, and it is the point: this flow
exists to put the *tools* under load at every corner, not only OpenSTA.

**One DEF, six verdicts** ([decision record 0017](../spec/decision-records/0017-utmi-top-layout-of-record.md), #902).
The **layout of record** is the `ss_n40C_1v60` build: its GDS, routed DEF,
as-built netlist and extracted netlist are the files committed under
`layout/usb_utmi_top.*`, and its record is the one that carries the ERC
supply read. That corner runs first. Every corner's four `klt sta` sessions
read **that one DEF** — the layout-of-record corner its own build, every
other corner a copy staged byte for byte into its work directory and hashed
against it (or against the committed `layout/usb_utmi_top.def` when the
layout-of-record corner is not in the run). So a record's `timing` verdict
is always about the layout in the tree: `timing.timed_def.sha256` is the
DEF's digest, the gating STA envelope's own `provenance.input.content_hash`,
and the lint fails a standing record whose gating STA read any other DEF.
The publisher refuses a run whose corners timed different DEFs. Before 0017
each corner timed its own rebuild and the nominal build was the one
committed — a layout that failed setup and hold at `ss_n40C_1v60` under the
gating request.

The rebuilds stay, as the tool-load exercise they are. On a corner other
than the layout of record, `stages.place_and_route`, `stages.extract`,
`stages.lvs` and `stages.drc` describe **that corner's own rebuild**: its
stream is not committed and they are not verdicts of record (each carries a
`role` or `subject` saying so). `stages.place_and_route.native_corner_sweep`
is the rebuild's own cross-corner timing, a readout and not the verdict.
`tt_025C_1v80` remains the synthesis corner: the standing synthesis-only
record a physical record pins is resolved there, and so is the post-layout
SDF delay corner.

---

## Directory and naming convention

```
flow/
  corners.json                   # the committed corner matrix
  drc-deck-coverage.json         # the DRC deck's known gaps, pinned by content hash
  request-*.json                 # one committed request per stage
  run_flow.py                    # the helpers the drivers share; no driver of its own (#1013)
  run_synth_utmi_top.py          # sibling driver: utmi-top, synthesis only
  run_physical_utmi_top.py       # sibling driver: utmi-top, stages 2-6
  postlayout_verify_utmi_top.py  # sibling driver: utmi-top, SDF-annotated item 7 (issue #209)
  check_records.py               # the lint
  record_projections.py          # envelope-to-record projections the writers and the lint share (#748)
  tests/                         # the lint's own self-tests
  build/<driver-scratch>/        # per-driver, per-corner scratch (gitignored)
  smoke-utmi_stub/               # <experiment-slug>; frozen, its driver retired (#1013)
    records/
      <record-id>.md             # one append-only record per corner
      MANIFEST.sha256            # one line per record: <sha256>  <filename>
    artifacts/
      <record-id>/               # every klt JSON envelope, verbatim
  utmi-top/                      # the real digital datapath
    records/ artifacts/          # same layout; `synthesis-only` records (stage 1),
                                 # `physical` records (stages 2-6, issue #117) and
                                 # `postlayout-verification` records (item 7, issue #209)
                                 # side by side
    gatelevel-fv-request.template.json
    postlayout-fv-request.template.json
```

- **`<experiment-slug>`** — one directory per distinct claim under test, not
  per run. `smoke-utmi_stub` is the toolchain-plumbing smoke experiment, frozen
  since #1013. Real RTL gets its own slug: the real top's is `utmi-top`.
- **`<record-id>`** — `<YYYYMMDD>-<HHMMSS>-<short-git-sha>-<corner-id>`, e.g.
  `20260915-113028-7d56be5-tt_025C_1v80`. Every corner of one sweep shares the
  timestamp and sha, so the six records of a run sort together and are
  visibly one run. The `git_revision` field records the revision the flow was
  *run at* — necessarily the parent of the commit that adds the record.
- **`<corner-id>`** — the liberty corner name exactly as the PDK spells it
  (`tt_025C_1v80`), never a re-invented spelling. It must be one of
  `corners.json`'s committed names; the lint checks that the record-id's
  corner field, the record's `corner` field, and `corner_matrix.run` all
  agree.

This mirrors the analog side's convention in
[`2AMLogic/gf180-bandgap`'s `sim/README.md`](https://github.com/2AMLogic/gf180-bandgap)
(experiment slug / record id / append-only records / frozen artifacts per
record) so the two halves of this program read as one house style.

## The append-only rule

**A record, once written, is never edited and never deleted.** A re-run —
including one that corrects a mistake — mints a *new* record with a new id
and names the record it replaces in its `supersedes` field. There is no
mechanism for changing what a record said, and that is the entire point: an
evidence trail you can rewrite is not evidence.

Enforced in two layers, because either alone is insufficient:

1. **`MANIFEST.sha256`** — one line per record. The lint fails if a listed
   record is missing (deletion) or its hash has changed (edit), and if a
   record exists on disk with no manifest line (an unverifiable record).
   Works offline, with no git.
2. **A base-ref comparison** — every record blob present at
   the merge base of the selected ref (locally, `origin/main`) and `HEAD`
   must be byte-identical in the working tree,
   and no manifest line present there may be removed or rewritten. This closes
   the hole layer 1 cannot: an edit that also re-stamps the manifest. The base
   ref is not writable from a PR, so the comparison cannot be laundered.

Both layers read `MANIFEST.sha256` through one parser
(`parse_manifest_text` in `sim/harness/append_only.py`), so they cannot
disagree about which digests a manifest declares; they differ only in what a
malformed line does — layer 1 reports it with its line number, layer 2 reads
past it (issue #689). Within one lint run the two layers also read the working
tree's manifest once, and judge the same parse, so a manifest rewritten while
the lint runs cannot satisfy one layer and betray the other (issue #726).

Two properties of layer 2 are deliberate, and `sim/harness/append_only.py` is
the single implementation of them that both this lint and the analog evidence
lint (`sim/check_records.py`) call, so the two cannot drift apart:

- **The comparison point is the merge base, not the base-ref tip.** The
  question layer 2 asks is "what did *this* branch do to the evidence?", so
  records that landed on `origin/main` after the branch point are not
  deletions. This is what makes `npm run lint` meaningful in a worktree cut
  before the last evidence commit.
- **An unresolvable base ref fails.** A shallow clone, or a `$BASE_REF` that
  does not exist, is a finding — never a silent skip, which would present a
  check that *could not run* as one that passed. `--no-git` is the only way to
  opt out, it is explicit, and it says so in the report (layer 1 still runs).

CI runs both. Layer 2 needs real history, which is why the `flow-records` job
checks out with `fetch-depth: 0` — and now, if that ever regresses, the lint
fails instead of quietly dropping the check.

On a pull request, `.github/scripts/resolve-base-ref.sh` uses the first
parent of GitHub's checked-out merge commit. This pins both lints to the base
commit GitHub tested even if the target branch advances. The resolver reads
the local history and fails unless the checkout has exactly two resolvable
parents. Pushes use the pre-push commit (or `HEAD~1` when unset). Merge
groups require their recorded `merge_group.base_sha` to resolve in the
checkout because a group can include several PRs. The resolver tests cover
all three events in `flow/tests/test_resolve_base_ref.py`.

## Required fields

`check_records.py`'s `REQUIRED_FIELDS` table is normative; the list below is
its shape, grouped. Every record embeds them as JSON in a
`<!-- record-meta ... -->` block at the top of the file, with a human-readable
rendering below it. The JSON is what the lint reads; the prose is what a
human reads. They are generated together from one source, so they cannot
drift apart.

- **Identity** — `schema`, `record_id`, `experiment`, `corner`,
  `created_utc`, `git_revision`, `supersedes` (may be null).
- **Design** — `design.hdl_toplevel`, `design.sources`, and
  `design.anchors_design_claim`, which is `false` for every record in this
  experiment and is checked as such by the tests.
- **Corner matrix** — `corner_matrix.committed` (must equal
  `corners.json`), `corner_matrix.run`, `corner_matrix.subset_justification`.
- **Timing** — `timing.corner`, `timing.worst_slack_ns`,
  `timing.total_negative_slack_ns`, `timing.verdict`, `timing.waiver`,
  `timing.note`.
- **Stages** — a status for each of the six, plus the numbers each stage's
  verdict rests on: synthesis instance count, P&R `stage_reached`,
  `gds_path` and the `power` block `klt place-and-route` echoes back (what
  PDN it actually generated), LVS engine, its warnings-only mismatches and
  its separate `power_connectivity` verdict, DRC violation count, deck name,
  deck content hash, the deck's known coverage gaps, and the run's own
  per-run coverage block.
- **Provenance** — `klt` / KLayout / OpenROAD / Yosys versions, the resolved
  PDK, `provenance.inputs` (every committed file the run consumed, with its
  content hash), and `provenance.artifacts` (every committed output, with its
  content hash).
- **Tool gaps** — `tool_gaps`, the upstream filings made while producing the
  record. No driver fills it with a fixed list: a run that files a gap lists
  it, and the real top's two drivers write an empty list (#959).

## The freshness rule

Every path in `provenance.inputs` is re-hashed by the lint against the
current tree. A record whose recorded input hash no longer matches the file
it names is **stale** and fails CI: the evidence describes a source that no
longer exists. The fix is always to re-run the flow and mint new records —
never to edit the hash.

This is what makes "staleness is failure" enforceable rather than
aspirational: editing an `rtl/usb_*.v` source or any committed request
document turns every standing record of a live experiment red until the flow
is re-run. One file is deliberately not an input: the minting script itself.
A record names the revision that minted it in `git_revision`, and the lint
re-derives every verdict from the committed envelopes, so a driver's own
source is not hashed into `provenance.inputs` (#867, #964).

**Two exemptions, and only two, both frozen evidence.**

1. **A record another record supersedes.** Records are append-only, so a
   re-run never edits or deletes its predecessor — it mints a new record
   naming the old one in `supersedes`. The superseded record is then frozen
   evidence of what the flow reported against an *earlier* revision of its
   own committed inputs, and that is exactly what it is kept for; freshness,
   which is a claim about the current tree, is not asked of it. Freshness
   still applies in full to every **standing** record, so a request change
   with no re-run still turns the evidence red — the only thing the
   exemption removes is retro-failing history that a deliberate, recorded
   re-run has already replaced. Each driver fills `supersedes` in
   automatically, from the newest standing record of its own kind at that
   corner (`run_flow.latest_record_of_kind`), so the chain is
   machine-maintained rather than hand-asserted.
2. **A record of an experiment whose driver is retired** — `FROZEN_EXPERIMENTS`
   in `check_records.py`, today `smoke-utmi_stub` alone. Rule 4's only remedy
   is a re-run, and there is none to have, so the rule is not asked. See
   ["The frozen stub records"](#the-frozen-stub-records-1013).

### The frozen stub records (#1013)

`flow/run_flow.py` used to end in a second half: a driver that ran
`rtl/utmi_stub.v` through all six stages and minted the `smoke-utmi_stub`
records. It was retired once the real UTMI top had its own drivers and
records, and what the drivers share stayed in `run_flow.py` — `run_klt`, the
`resolve_*` / `chain_*` request resolvers, `drc_argv`, `resolve_pdk_root`,
`latest_record_of_kind`, `evaluate_timing`, `power_connectivity_meta` and the
small I/O helpers.

What is frozen, exactly:

- **The records.** Everything under `flow/smoke-utmi_stub/` stays as
  committed: append-only as before, never edited, never re-minted. Six stand,
  one per corner; the rest are superseded history.
- **Only rule 4 is lifted.** The lint still holds every stub record to its
  shape and required fields, the corner matrix, the timing gate, the
  power-connectivity verdict and the pinned DRC deck. So an edit to
  `rtl/utmi_stub.v` or to a `request-*-utmi_stub.json` — cited by stub
  records alone — no longer turns the lint red through them, while the real
  top's standing records still go stale on their own inputs as before. A
  change to `corners.json`'s committed list or to the pinned deck hash still
  fails the stub records, under rules 3 and 6 rather than 4: the freeze
  lifts the one rule whose only remedy is a re-run, and nothing else.
- **The committed requests stay.** The six `request-*-utmi_stub.json`
  documents are still validated by rule 7, and the real top's static gate
  holds its P&R and LVS requests against `request-par-utmi_stub.json` and
  `request-lvs-utmi_stub.json` (the PDN `power` block and the LVS
  `power_connectivity` gate). `rtl/utmi_stub.v` stays too.

What is given up, stated plainly:

- **No new stub evidence after a toolchain or PDK pin change, and no
  ready-made tool-versus-design check.** To separate a tool fault from a
  design fault on a trivial design again, `git show` the driver at
  `366e3231` (the last revision that had it), or hand-run the six `klt`
  stages the `request-*-utmi_stub.json` documents describe against
  `rtl/utmi_stub.v`.
- **The four `layout/utmi_stub.*` copies** (#1022). Nothing read them. They
  are in git history at the same revision, and the stub records keep citing
  their paths and hashes.

## The timing gate

`klt place-and-route` reports scalar WNS/TNS and documents that it has no
pass/fail concept of its own, so **this flow owns the gate.** Three verdicts,
and `check_records.py` enforces the consistency of each against the numbers:

| Verdict | Means | Gate |
|---|---|---|
| `pass` | WNS ≥ 0 and TNS ≥ 0, from a real measurement | run continues |
| `fail` | WNS < 0, or TNS < 0 | the driver **exits 1**; the lint rejects the record |
| `unconstrained` | OpenSTA reported its no-constrained-path sentinel | **not a pass**; requires a written `timing.note` |

There are no timing waivers: a negative margin is fixed, or this rule is
changed by review. Records keep the `timing.waiver` key, and the lint requires
it to be `null` on every record.

One rule, two readers. `evaluate_timing` in `run_flow.py` (the real-top
physical driver's gate; the stub's, before its driver was retired) *produces* a verdict;
`check_timing_gate` in `check_records.py` *audits* a recorded one. Both defer
to the same function in `record_projections.py` — `pass_problem` (WNS ≥ 0 **and**
TNS ≥ 0, from a real measurement) — so a WNS of 0 over a TNS of −0.25 fails
the corner rather than reading as a pass.

### Why every corner of the stub's evidence is `unconstrained`

This is the single most important thing to understand about the stub's
frozen evidence, and it is stated here rather than buried in a record.

`utmi_stub` is nine flip-flops whose `D` inputs are primary input ports and
whose `Q` outputs are primary output ports. **There is no
register-to-register path anywhere in it.** The stub's P&R and STA requests
constrain only the clock. Without input or output delays, OpenSTA has no
constrained data path to time and reports its worst-slack sentinel, `1e+39`.

That sentinel is a *positive number*. A naive `wns >= 0` gate reads it as an
enormous margin and reports "timing closed" with maximum confidence on zero
evidence. This flow classifies it as its own verdict precisely so that cannot
happen here, and `check_records.py` fails any record that calls it a pass.

The original report covered both the missing I/O delay support and the risk
of interpreting the sentinel as measured slack.
[klayout-tools#1865](https://github.com/2AMLogic/klayout-tools/issues/1865)

**Consequence, stated plainly: the stub closed no timing, at any corner.**
Its six standing records are evidence that the multi-corner plumbing ran,
reported, and was gated — not evidence that anything met a timing target.
The first design with a real register-to-register path, the real top, does
produce real numbers through the same gate ("Physical records" and "Timing:
two clocks" below).

## The DRC coverage rule

A clean DRC verdict from a deck whose holes are undisclosed is a false claim.
So:

- `flow/drc-deck-coverage.json` enumerates the deck's known gaps — ten of
  them, with sources — pinned to the deck's **content hash**.
- Every DRC record embeds that enumeration and the deck's content hash.
- `check_records.py` fails if the record's deck hash does not equal the
  pinned hash (so a `klt` upgrade that changes the deck forces the
  enumeration to be re-derived and re-reviewed, rather than silently going
  stale), and fails if a record drops a gap the pinned coverage declares.

Read a record's DRC verdict together with its per-run `coverage` block, never
alone: `rules_skipped` names rules that never executed because their layers
are absent from the stream, and `layers_in_stream_without_rules` names drawn
geometry no rule looked at.

The deck is `klt`'s **curated** sky130 deck: 47 rules built from KLayout
`Region` primitives, not the PDK-native `sky130A.lydrc` signoff deck. It is a
real check, and it is not signoff.

## The power-connectivity rule

**An LVS `match` is a verdict about signals only. It is not evidence that the
design is powered, and this flow never lets the first stand in for the
second.**

The LVS reference here is `klt place-and-route`'s own as-built
`write_verilog` netlist, which carries no supply pins at all. A
`gate-level-verilog` compare therefore *drops* the layout's supply nets
rather than failing on them — so a layout with no power grid whatsoever can
and did report `status: "match"` at all six corners — with one supply rail
corresponded to a *signal* net in the bargain (`VGND` → `TXREADY`). That was
issue #59,
and the hole mattered because this experiment is the template the real UTMI
digital layer inherits.

Four things close it, and all four are enforced, not documented:

- **`request-par-utmi_stub.json` must declare a `power` block.**
  `check_records.py`'s `REQUEST_REQUIREMENTS` requires `power.power_net`,
  `power.ground_net` and `power.straps` on the P&R request. Without them
  `klt place-and-route` generates no PDN at all: no straps, no global
  connect, no tapcells, and every standard cell's `VPWR`/`VGND` pin left on
  a per-row island. The committed block is met1 `FOLLOWPIN` rails plus met4
  and met5 straps, with met1↔met4 and met4↔met5 connects.
- **`request-lvs-utmi_stub.json` must declare
  `options.power_connectivity.expected_nets`** (also enforced by
  `REQUEST_REQUIREMENTS`). Omitted, `klt lvs` still runs the check — but only
  as a *relative* one: every instance's same-named pin must reach the same
  net as every other instance's. A design where all of them agree on the
  *wrong* net passes that, which is exactly how the pre-#59 evidence
  corresponded `VGND` to `TXREADY` and still reported `match`. Naming the
  nets makes it absolute — verified by construction: re-running `klt lvs` on
  the committed `tt_025C_1v80` artifacts with `VPWR` declared as `TXREADY`
  returns `power_connectivity.status: "mismatch"` while the signal `status`
  stays `match`. `klt lvs` also emits no finding for a declared pin it never
  resolved, so `unchecked_expected_pins` is recorded and gated on as well
  (klayout-tools#1978): a non-empty list is a gate failure, and `null` means
  the `klt` build that wrote the record predates the field, so that gate had
  nothing to read.
- **Every record carries `stages.lvs.power_connectivity`**, `klt lvs`'s
  separate power/ground verdict (klayout-tools#1964), reported *beside*
  `status` and never folded into it. The drivers record a klt build that
  emits no such block as its own `unreported` status with a written note
  (`run_flow.power_connectivity_meta`) — never as a pass.
- **The drivers and `check_records.py` both gate on it.** A `mismatch` is a
  gate failure (the driver exits 1; the lint rejects the record); an
  `unchecked`/`unreported`/absent verdict on a record that claims a generated
  PDN is UNVERIFIED and must be written down as such. Records minted before
  the `power` block existed predate the verdict entirely and are not
  retro-failed — they are append-only evidence of exactly the state this
  section describes.

What the committed evidence says is read from each record, not from this
file: `stages.place_and_route.power` (`pdn`, `tapcell_master`) says whether a
grid was generated, and `stages.lvs.power_connectivity` — its `status`,
`instance_count` and `finding_count` — is the verdict on it. Read that
verdict together with the LVS `status` beside it, never instead of it.

**One caveat, in the check itself, filed as
[klayout-tools#2076](https://github.com/2AMLogic/klayout-tools/issues/2076).**
`klt` derives the power-pin universe as "declared by the library, not carried
by the gate-level-Verilog reference", so a signal output that no reference
pin names can be admitted into `power_connectivity.power_pins`. At one
instance the check's "all instances of this pin reach the same net" rule
passes trivially and the entry is harmless, as it was where this flow met it:
the records that carry the 2026-09-18 run's LVS measurement list `Y` because
CTS's clock-load `inv_1` had its `Y` output dangling, leaving no reference
pin of that name to subtract. At two instances on different nets that rule
turns the entry into a spurious `mismatch`. So read the `power_pins` list of
each record for an entry that is not a supply, rather than inheriting the
verdict.

**The `VGND` → `TXREADY` pairing belongs to two superseded runs, not to this
flow.** The `lvs-report.json` of every corner of the 2026-09-15 and
2026-09-18 runs carries, verbatim,
`{"layout": "VGND", "reference": "TXREADY", "pin": true}` in
`net_correspondence`, under an overall `status: "match"` — the same pairing
issue #59 was filed about, which the PDN fix described above did not remove.
(Each of those reports carries four `VGND` rows: three with
`"reference": null` — the dropped-supply-net behaviour this section opens
with — and this fourth mis-pairing.) A reader of those reports still needs
the reason: with no `VGND` of its own to match against, the compare has
nothing to reject the correspondence *with*, so it pairs the rail off against
an unrelated signal net and reports `match` regardless. The 2026-10-22
regeneration carries no such row, and nothing in a stub record says which
case a report is in — the stub's driver never recorded the list — so read a
report's own `net_correspondence` for it.

**This is exactly why `power_connectivity` — not the LVS `status` above it —
is this flow's power verdict.** `power_connectivity` is derived from the
library's own declared supply pins rather than from the reference's
(non-existent) supply nets, so it is the field that actually answers "is
`VGND` connected correctly" — and it answers it independently of anything
`net_correspondence` says. Whether or not a `net_correspondence` carries such
a pairing, do not read its `match` as saying anything whatsoever about
power. Filed generically upstream as
[klayout-tools#2136](https://github.com/2AMLogic/klayout-tools/issues/2136)
(a signal compare that corresponds a supply net to an unrelated signal net
and still reports `match`) — distinct from #2076 above, which is a spurious
*signal* admitted to the power side, not a *power* net wrongly matched on the
signal side.

## Synthesis-only records and the `utmi-top` experiment

`utmi-top` is the experiment for the real digital datapath (`usb_utmi_top`
and the other `rtl/usb_*.v` sources; `rtl/utmi_stub.v` is excluded). It is
driven by `flow/run_synth_utmi_top.py`. Its stage-1 request is
`flow/request-synth-usb_utmi_top.json`.

```bash
PDK=sky130A python3 flow/run_synth_utmi_top.py --dry-run   # the plan
PDK=sky130A python3 flow/run_synth_utmi_top.py             # synthesize x2, RTL + gate-level FV, record
```

The driver runs `klt synthesize` twice from fresh scratch directories under
`flow/build/utmi-top/`, refuses to proceed unless the two netlists are
byte-identical (no normalisation is applied; if one is ever needed it must be
committed and documented first), copies the netlist to
`design/netlist/usb_utmi_top.v`, runs `verification/test_usb_utmi_top.py`
through `klt functional-verification` against the RTL and against that netlist
(plus `sky130_fd_sc_hd` `primitives.v` / `sky130_fd_sc_hd.v`, `-DFUNCTIONAL`,
no power pins), and writes the record. `klt functional-verification` needs
cocotb, which the shared worker's `klt` does not have, so the default is a
throwaway `uvx` environment: `PORT_SUITE_KLT` in `flow/utmi_port_suite.py`,
the one pin both drivers run this suite with (`--fv-klt` overrides).

The two compared runs use one Yosys build. The netlist's header comment
carries the Yosys version and git sha, but no host path or timestamp, so a
different Yosys build may give different netlist bytes.

Run one synthesis at a time per checkout. The driver holds
`flow/build/utmi-top/writer.lock` from before it picks a record ID until the
record and manifest are written, and a second run is refused (exit 2). This
keeps publication in ID order, so the `supersedes` chain does not fork.

The synthesis request is resolved by the shared resolver (issue #558):
`run_flow.resolve_synth(template_text)` parses the template as its driver read
it from disk and rewrites each committed `flow/`-relative source to an
absolute path, so the build directory cannot change which RTL a request means.
The committed nominal corner is kept. The driver reads
`request-synth-usb_utmi_top.json` once, resolves it and serializes it once (issue #1049): the same request bytes go to both synthesis
runs and into the record's `request-synth.json` artifact, and the record's
source list and template digest are derived from those bytes. A template
edited mid-run therefore reaches neither run B nor the record; the
standing-record freshness rule reports the changed file against that digest.
The corner matrix and the two functional-verification request templates (RTL
and gate level) are likewise read once each, when the driver first uses them, and
their record digests are of those bytes (issue #1161).
The request filename
(`request-synth.json`), the `klt synthesize` invocation, the scratch
directories, the returned netlist path and the artifact names are unchanged.

**How a synthesis-only record differs from a full-flow record.** It declares
`"record_kind": "synthesis-only"` (full-flow records omit the key) and is
held to a different required-field set (`SYNTH_ONLY_REQUIRED_FIELDS` in
`check_records.py`). It is not a relaxed full-flow record:

- `stages.place_and_route`, `sta`, `extract`, `lvs` and `drc` must each be
  present as exactly `{"status": "not_run", "reason": ...}`. A missing
  declaration, a non-`not_run` status, an empty reason or any extra result
  field is a finding (`synthesis-only`), so a result for a stage that did not
  run cannot be smuggled in.
- There is no `timing` block. The unconstrained sentinel means "STA ran and
  found no path"; it is never a stand-in for "STA did not run", and timing
  verdict fields are refused.
- `stages.synthesize` carries cell count, flip-flop count, `area_by_cell_um2`
  (each cell's count times its liberty `area`, checked to sum to `area_um2`),
  the netlist path and sha256 (re-hashed against the file), the structural
  verdict (a critical one, e.g. a combinational loop, must be disclosed in
  `comb_loop_finding`) and the reproduction result.
- When a record supersedes another whose netlist bytes differ
  (`stages.synthesize.netlist.sha256` changes across the `supersedes` edge,
  compared pairwise within the experiment), it must carry
  `stages.synthesize.netlist_delta`: `prior_klt_version` and
  `new_klt_version` (the `provenance.klt_version` on each side of the delta,
  stated explicitly even when the two are equal) and a
  `structural_equivalence` statement saying what changed in the netlist and
  why it is, or is not, logically equivalent. An empty or whitespace-only
  field is a finding, as is a disclosed version that disagrees with the two
  records' own `provenance.klt_version` values (rule 8f;
  [DR-0009](../spec/decision-records/0009-netlist-delta-disclosure-lint.md)).
  The rule is not retroactive: it holds only records minted after
  `NETLIST_DELTA_DISCLOSURE_CUTOFF` (`20261117-051541-1378c0e-tt_025C_1v80`,
  named in `check_records.py` and DR-0009), because records are append-only
  and the pre-rule hash changes cannot be retrofitted. Same-hash
  supersessions need no disclosure and no field.
- `design.sources` must name every `rtl/usb_*.v` in the tree, every one must
  be in `provenance.inputs` (freshness-checked like any record), and
  `provenance.artifacts` must include the `synthesize-report.json` envelope;
  all artifact hashes are re-checked.
- `stages.gate_level_functional_verification` records the exact outcome. A
  `pass` must have zero failures; every failure must be named.
- `design.clock_note` is required: `klt synthesize`'s single
  `clock_period_ns` cannot describe a two-clock design (`clk_144` at 144 MHz,
  `clk_utmi` at 30 MHz; klayout-tools#2883).

**Corner subset.** A synthesis-only record runs the nominal corner only. The
existing `corner_matrix.subset_justification` rule applies unchanged and the
record states why: logic synthesis maps against one liberty deck, and the
other five corners matter for STA, which was not run. It establishes no
six-corner timing claim, and no timing claim at all.

`python3 flow/check_records.py` with no `--experiment` lints every experiment
directory that has a `records/` directory; `--experiment` (repeatable) narrows it.

## Real-top physical driver and records (`flow/run_physical_utmi_top.py`, issues #116/#117)

Stages 2-6 (PAR, STA, extract, LVS, DRC) of the real `usb_utmi_top`, a sibling
of `run_synth_utmi_top.py`; both take their shared helpers from `run_flow.py`.
It consumes the committed `design/netlist/usb_utmi_top.v` and the templates
`flow/request-{par,sta,sta-clk_144,sta-clk_utmi,sta-cdc,extract,lvs,drc}-usb_utmi_top.json`.
The PDN `power` block, floorplan, IO layers and the LVS `power_connectivity`
gate are identical to the stub's (the driver checks this on every run).

Use klt 0.10.0 on PATH to reproduce the standing P&R, STA, extraction and LVS
results. DRC uses the coverage-pinned klt 0.5.0 and ERC uses klt 0.10.12.

```bash
python3 flow/run_physical_utmi_top.py --dry-run                       # all six corners
PDK=sky130A python3 flow/run_physical_utmi_top.py --erc-klt-from klayout-tools==0.10.12
PDK=sky130A python3 flow/run_physical_utmi_top.py --corners tt_025C_1v80 --no-record   # inspection run
```

Exit codes: `0` every gate passed, `1` a gate failed (records are still
written), `2` a stage or the environment failed outright (no record is
written; the per-corner `summary.json` under `flow/build/utmi-top-physical/
<corner>/` keeps what did run). Four things in the driver are load-bearing:

- **The committed netlist is staged into each corner's work directory**, byte
  for byte and hash-checked against `design/netlist/usb_utmi_top.v`. `openroad`
  on this fleet is a container wrapper that bind-mounts only `$PWD`,
  `$PDK_ROOT` and `$TMPDIR`, and `klt place-and-route` runs it with the
  request's directory as `$PWD`, so a netlist under `design/netlist/` is
  unreadable from inside the container. The record cites the committed file.
- **DRC runs through the klt release `flow/drc-deck-coverage.json` pins**
  (`klt_release.package_version`, today `klayout-tools==0.5.0`, via
  `uvx --from …`; `--drc-klt-from` overrides). The installed klt's curated
  sky130 deck is a later revision with a different content hash; the lint
  refuses a record whose deck hash is not the one that file enumerates gaps
  for, so the driver runs DRC on the pinned deck and fails the corner (exit 2,
  no record) if the hash still differs. Re-deriving the gap enumeration for
  the newer deck is a separate, reviewed change, not something a run may do
  implicitly.
- **ERC runs once, on the layout-of-record corner's committed GDS**
  (`ss_n40C_1v60`, decision record 0017). That corner's
  routed GDS is staged as `layout/usb_utmi_top.gds` before the read runs,
  and the record hashes that same file alongside the
  newly copied routed DEF, as-built Verilog and extracted SPICE, so the GDS
  digest it cites is the one the read ran against. A failed read restores
  the previous GDS. The driver exits 2 before staging if the layout-of-record
  summary has no GDS source. The read is `uvx --from klayout-tools==0.10.12 klt erc
  layout/usb_utmi_top.gds layout/erc-supply-spec-usb_utmi_top.json --top
  usb_utmi_top --deck sky130 --pdk sky130 --omit-antenna-tables`. `--deck`
  is what lets klt measure substrate isolation and actually check
  `erc.supply_short`; the spec's `ties[]` is what turns `erc.missing_tie`
  from the stub's not-computed `no_ties_declared` into two checked ties
  (the stub's read was removed and can be found at `75be39a5`).
  `--omit-antenna-tables` (issue #954) is what keeps the report committable:
  the passing gates' rows stay out of `gates[]`, which is 9.5 MB without it,
  and `antenna_summary.gates` carries klt's count per verdict, which is
  what the record's `stages.erc.antenna.verdicts` quotes. The flag needs
  klt 0.10.11 or later with `--pdk`. The driver pins klt 0.10.12 for ERC,
  and `--erc-klt-from REQUIREMENT` overrides that pin. The driver accepts
  exit 3 with an antenna `status: violations` as a verdict envelope. The
  standing read reports `clean_partial` and exits 0. See
  [`layout/README.md`](../layout/README.md).
- **Records are written whatever the gates said.** A corner with a negative
  WNS, a hold violation or an ERC finding is still a measurement of the real
  design, and the record stands as that measurement with its `gate_findings`
  listed at the top; the driver's exit code is `1`. Only a stage or
  environment failure writes nothing.

The `klt drc` argument list — the printed plan, the `invocation-drc.json`
saved beside the envelope, and the argv actually run — comes from the shared
translation `run_flow.drc_argv`, fed this driver's own template (issue #549).
The PAR, STA, extraction and LVS requests go through the shared resolvers
too (issues #553, #929): `run_flow.resolve_par` /
`resolve_sta` / `resolve_extract` / `resolve_lvs` each load a fresh copy of a
template and substitute only the corner and the chained path(s), so the
committed `pdk.sweep_corners` list, the two-clock constraints, the extraction
settings and the LVS `power_connectivity` options pass through untouched. The
extraction request is saved as `invocation-extract.json`, the name it had when
it held an argument list; records from before issue #929 still hold one there.

Those seven templates (place-and-route, the four STA sessions, extraction,
LVS) are read **once per corner**, before any stage (issue #914). The static
gate checks the resolved documents (it has no rule for the extraction one),
`--dry-run` prints its plan from them, and the runner saves the same ones as
each stage's request, filling in the staged netlist, the routed DEF and GDS
and the two LVS netlists as they appear (`run_flow.chain_par` / `chain_sta` /
`chain_extract` / `chain_lvs`, the chained-path half of the resolvers above).
So the clocks `klt sta` is handed are the ones the gate accepted, even if a
template is edited while place-and-route runs; and a template the gate
refuses stops the corner before any stage, with no request written.

A record-producing run retains the gating STA request (`request-sta.json`)
and the effective DRC invocation (`invocation-drc.json`) when it launches
each stage. It archives the exact bytes written at launch and uses the same
inputs for `stages.sta.constraints` and `stages.drc.deck.runner`. Editing or
deleting either scratch file after the stage runs has no effect on the record.
If any completed corner lacks either retained input, the driver exits 2
before staging the layout of record, running ERC or publishing any corner.
Inspection runs (`--no-record`) write the usual scratch files and retain no
inputs for publication.

The other six requests are copied from the corner's work directory when its
record is written, so each must still be there. If one is missing, the driver
stops with `FileNotFoundError` and that corner gets no record; records the
same run already published stand, and the manifest registers them. The stop
leaves the corner's partial `flow/utmi-top/artifacts/<record-id>/` directory
behind, and on the layout-of-record corner also the newly staged
`layout/usb_utmi_top.gds`. No record cites either: delete the directory, and
restore the GDS or re-run the corner.

**The record is built from the envelopes the gates read, not from the scratch
files (issue #1045).** Each stage's envelope is serialized once, when the
stage returns: the work directory's `*-report.json` is those bytes, and a
record-producing run keeps the envelope beside them until it publishes that
corner, in the same process that ran the stages. The record's stage blocks
come from those envelopes and the archived reports are those bytes, so a
scratch report changed after the corner ran — while a later corner runs, or
during the ERC read — reaches neither the record nor its archive, and the
published verdict cannot disagree with the one that set the exit code.
Nothing is read back from a scratch report for a record. An inspection run
(`--no-record`) keeps no copy: only the scratch files are written. A corner's
kept reports are released once its record stands. On the current six-corner
artifacts the whole set is about 4.0 MB serialized (48 reports, 0.65–0.68 MB
per corner, the LVS report the largest at about 0.3 MB), about 13 MB of
process memory with the envelopes parsed.

### Physical records (`record_kind: "physical"`)

One record per corner under `flow/utmi-top/records/`, beside the
synthesis-only records of the same experiment, with every resolved request and
raw envelope under `flow/utmi-top/artifacts/<record-id>/`. The two kinds never
supersede each other: a physical record's `supersedes` names the previous
*physical* record of its corner (the driver picks it that way, and the lint
refuses a cross-kind `supersedes`), because a synthesis-only record stays
standing and must keep its freshness obligation. `PHYSICAL_REQUIRED_FIELDS` in
`check_records.py` is normative; it is the full-flow set minus
`stages.synthesize.*` (synthesis did not run here; `design.netlist` cites the
committed netlist and the synthesis record that pinned it) plus the two-clock
timing coverage, the supply-to-signal pairing and the ERC read.

**What the lint holds a physical record to (`check_physical`).** Every
verdict, count and coverage figure in the record must equal the committed
envelope it cites — timing WNS/TNS/hold numbers, `timing_status`, the clocks
applied, the constraint-completeness counts, the P&R `power` echo and
`clock_roots`, the LVS status and warning count, the DRC status and deck hash,
and the whole ERC block, its `antenna.verdicts` being the report's own
`antenna_summary.gates` count (never a re-count of `gates[]`, issue #954).
Beyond that it refuses:

- a record that declines the design claim (`anchors_design_claim` must be
  `true`: this is the real top) or names a different top, a different RTL set,
  or a netlist hash the synthesis record on record did not pin;
- a corner whose STA did not constrain both `clk_144` and `clk_utmi`;
- a `corner_eligible: true` with a sentinel, a negative setup **or hold**
  margin, an unclocked register, an unconstrained endpoint or an incomplete
  `constraint_completeness`;
- an `item_5_eligible: true` unless every record of the same run is
  corner-eligible and the run covers all six committed corners — a property
  of the run, so `check_physical_item5` is its one owner: it is checked once
  per run, against the members the run has and the matrix the record
  declares, and a record whose id cannot be grouped with a run is refused
  outright;
- a `supply_to_signal_pairings` list that differs from what the committed
  `lvs-report.json` actually pairs (the stub's VGND → TXREADY artifact,
  #66/#69, is recorded or measured absent, never asserted);
- a missing request or envelope artifact, a standing record whose gating STA
  read a DEF other than the committed `layout/usb_utmi_top.def` (decision
  record 0017), a layout-of-record record without the `layout/` copies and the ERC report,
  or a record of any other corner (the nominal corner's before 0017 excepted)
  citing them.

A failed corner is **not** a finding: `timing.verdict: "fail"`, a dirty DRC or
a power `mismatch` are evidence the way the run produced them (issue #117),
which is why `check_timing_gate` and `check_power_connectivity` skip their
"this corner did not pass" findings for this kind only. What those rules still
refuse for every kind is a failure that reads as a success.

### Timing: two clocks, four STA sessions

`usb_utmi_top` is clocked by `clk_144` (144 MHz, 6.944 ns) and `clk_utmi`
(30 MHz, 33.333 ns), and decision record 0001 (Decision 3) defines the
boundary between them as a genuine asynchronous CDC with 2-flop synchronizers
and a Gray-coded FIFO. `klt sta` accepts `constraints.clocks` and
`constraints.clock_groups` (klayout-tools#4241; the single-clock gap
klayout-tools#2883 named is closed), so the driver runs four sessions per
corner, all against the layout-of-record DEF (decision record 0017; see "One
DEF, six verdicts" above):

| Session | Template | Role |
|---|---|---|
| `sta` | `request-sta-usb_utmi_top.json` | **the gate.** Both clocks, in asynchronous clock groups: every register is clocked, the crossing is excluded, and `constraint_completeness` says what is left. |
| `sta_clk_144` | `request-sta-clk_144-usb_utmi_top.json` | readout: the 144 MHz domain alone (the #116 template, unchanged in shape). Its `unclocked_registers` is the size of the 30 MHz domain. |
| `sta_clk_utmi` | `request-sta-clk_utmi-usb_utmi_top.json` | readout: the 30 MHz domain alone. |
| `sta_cdc` | `request-sta-cdc-usb_utmi_top.json` | **CDC probe.** Both clocks and *no* groups, so OpenSTA times the crossing as if the clocks were synchronous — pessimistic by construction for an asynchronous crossing. Recorded so the crossing is never described as "not looked at"; never gated. |

Excluding the crossing from timing does not check that the synchronizers
exist: this flow runs no CDC-structure lint.

Only `sta` gates, through the shared `run_flow.evaluate_timing` plus a hold
gate (`hold_verdict`): a negative WNS, a negative TNS, a
negative hold WNS/TNS or the `1e+39` sentinel each fail the corner. The
verdict's coverage is recorded beside it, verbatim from the envelope:
`timing_status`, the clocks applied, the clock groups, and
`constraint_completeness` (unconstrained endpoints, unclocked registers, with
the engine's own sample of each).

**Item 5 eligibility is computed, never asserted.** `timing.coverage.
corner_eligible` is true only for a constrained measurement of both domains
with zero unclocked registers, zero unconstrained endpoints, a `complete`
`constraint_completeness` and non-negative setup and hold WNS/TNS;
`item_5_eligible` is true only when every corner of the run is eligible and
the run is the whole committed matrix. As long as no ratified I/O timing
budget exists, `klt sta` is run without `set_input_delay`/`set_output_delay`
(klt has the surface, klayout-tools#1865; this repo has nothing to put in
it), the input-first-stage and output-port endpoints stay unconstrained, and
`constraint_completeness` is `incomplete` at every corner — which the record
states rather than works around. The lint re-derives the eligibility from
the record's own numbers and fails a record that claims more.

**Place-and-route is given both clocks, and its envelope is read back (issue
#557).** `request-par-usb_utmi_top.json` declares `clk_144` and `clk_utmi` in
asynchronous groups, exactly as the gating `sta` template does, so
`klt place-and-route` synthesizes a clock tree for each domain. The request
declaring a clock is not evidence that a tree was built for it, so the driver
reads the P&R envelope's `clock_roots` (`clock_root_findings`): it must list
one root per declared domain, at the declared period, each clocking at least
one register. Anything else is a gate finding of the corner; the later stages
still run and the record stands with the finding at its head. Until this
change the request declared `clk_144` alone, the 30 MHz domain was routed as
an ordinary net, and `ss_n40C_1v60` failed hold by 0.04795 ns on that domain's
reset-removal path; the records of that period say so and are superseded, not
edited. The `sta_clk_144` readout still reports the 30 MHz domain's registers
as unclocked, because that session declares one clock by design.

One further fact about the implementation is disclosed in every record rather
than fixed here, because fixing it is design work and not evidence work: the
P&R envelope reports `max_transition` / `max_capacitance` violation counts of
its own that the standalone STA session does not reproduce. They are quoted
from the envelope, not interpreted.

**The P&R template declares its clocks once, as the gating STA template does
(issues #863 and #557).** `check_records.py` holds
`request-par-usb_utmi_top.json` to every field the stub's P&R template must
carry except the scalar clock pair, and judges the clock declaration by its
own rule (`REQUEST_CLOCK_REFERENCES`). The template carries
`constraints.clocks` with `constraints.clock_groups`, and both must equal the
gating `sta` template's, so place-and-route and timing analysis cannot declare
different domains. The scalar pair (`constraints.clock_port` with
`constraints.clock_period_ns`) is a finding: it names one clock, and the
domain place-and-route is not told about gets no clock tree. A field of one
form beside a field of the other is a finding too (`klt place-and-route`
refuses such a request), and so is no clock field at all (klt would run it
unconstrained). The stub's P&R template has one clock domain and is still
held to the scalar pair.

## Post-layout verification of the real top (`flow/postlayout_verify_utmi_top.py`, issue #209)

T1 checklist item 7 (digital): the UTMI cocotb suite re-run against the
as-built post-route netlist with back-annotated SDF delays, evidenced by a
`klt functional-verification` report whose `environment.sdf.annotated` is
`true` (an unannotated gate-level run renders `not_post_layout`; a `klt sta`
report renders `wrong_kind`). A third sibling of `run_synth_utmi_top.py` and
`run_physical_utmi_top.py`; the three committed templates it consumes are
`flow/request-extract-parasitics-usb_utmi_top.json`,
`flow/request-sta-sdf-usb_utmi_top.json` and
`flow/utmi-top/postlayout-fv-request.template.json`.

```bash
PDK=sky130A python3 flow/postlayout_verify_utmi_top.py --dry-run   # the plan
PDK=sky130A python3 flow/postlayout_verify_utmi_top.py             # run -> layout/usb_utmi_top.{spef,sdf} + record
PDK=sky130A python3 flow/postlayout_verify_utmi_top.py --no-record # inspection run
```

Exit codes: `0` the cited regression passed with SDF annotated and a record
was written, `1` a gate failed (the record is still written: a failed run is
evidence), `2` a stage or the environment failed outright (no record;
`summary.json` under `flow/build/utmi-top-postlayout/` keeps what did run).
The record is minted from the envelopes the gates were computed on; the
report files under `flow/build/utmi-top-postlayout/` are inspection copies.
Each stage reads its request template once. The record pins those bytes under
the template's declared repository path (issue #1726). If that path later
contains or links to different bytes, the freshness check reports it as stale.
`klt functional-verification` needs cocotb in klt's own environment, so the
default `--klt` is a throwaway `uvx` environment of a released wheel with the
extra installed: `PORT_SUITE_KLT` in `flow/utmi_port_suite.py`, shared with
the synthesis driver's `--fv-klt`.
Three stages, every one against the **committed** layout of record (the
`ss_n40C_1v60` build, decision record 0017) that the latest `physical`
record of that corner wrote — the driver refuses to run if
`layout/usb_utmi_top.{gds,def,asbuilt.v}` no longer hash to what that record
listed, so a re-run of the physical flow must land before this one. The work
copies the tools read must match the digests that passed that check, and a
recording run re-checks the committed files against them and the latest
`physical` record before it writes anything:

| Stage | What runs | What it delivers |
|---|---|---|
| `parasitics_extract` | `klt extract` with `parasitics` and `spef` on the routed GDS, and `def_net_names`, `def_net_connections` and `def_pins` from the routed DEF (see "What the extraction requests set, and why") | `layout/usb_utmi_top.spef`: real per-net lumped RC, byte-reproducible (`*DATE` is a fixed placeholder) |
| `sta_sdf` | `klt sta` with that SPEF, **both** `clk_144` and `clk_utmi` declared in asynchronous groups, and `sdf: true` (`write_sdf` right after `read_spef`) | `layout/usb_utmi_top.sdf`: the post-route delay file, written by a session that has the whole design under constraint |
| `functional_verification` | `klt functional-verification` on `layout/usb_utmi_top.asbuilt.v` with the timing-branch cell models (no `FUNCTIONAL` define — klt rejects it with `options.sdf`) and `options.sdf` | one SDF-annotated regression of every test in `verification/test_usb_utmi_top.py`; results are recorded under `stages.functional_verification` |

The port-level suite runs on RTL, the synthesized netlist and the as-built
netlist. Its request sets `testbench.testcase` to `null`, so new tests in
the module run automatically. The driver clears inherited cocotb test selectors.
The driver and digital item 7 require one passing report row for each name in
`flow/utmi_port_suite.py`. CI checks that inventory against the full RTL run,
including dynamically generated tests. Update the inventory when cases change.
CI also runs `test_usb_utmi_top_cdc_depth.py`
on RTL to measure synchronizer depth and the TXValid skew guard by their
internal register names.

**Why the SDF is produced standalone rather than by `post_route_sdf` on the
P&R request.** Setting `post_route_spef`/`post_route_sdf` in
`flow/request-par-usb_utmi_top.json` would change a committed input of all
six standing `physical` records, staling them under the freshness rule and
with them the `2.digital` attestation and the `3/4/11.digital` citations —
a re-mint of the whole physical flow for one delay file. `klt sta`'s `sdf`
option exists for exactly this case: one SDF per analyzed corner from the
**same committed DEF + SPEF**, through the same `write_sdf -divider .
-include_typ` the in-flow option uses. The chain is committed end to end
and the lint re-hashes every link: GDS → SPEF (the extraction envelope's
input hash) → SDF (the `klt sta` envelope's `spef_content_hash` and
`sdf.content_hash`) → the regression (`provenance.sdf_sha256`). The SDF
carries OpenSTA's `(DATE …)` stamp, so it is not byte-reproducible; the
committed file is the one the cited run annotated.

**What the record discloses that the run cannot exercise** (all quoted from
the envelopes, the drop counts under
`stages.functional_verification.sdf.dropped`): Icarus applies no SDF
`TIMINGCHECK`, so every block is dropped and setup/hold limits are never
checked in simulation; the zero-delay `INTERCONNECT` entries Icarus cannot
insert are dropped by class, none of which modelled a delay. The two CDC
depth checks run only on RTL. Both clock trees use delays from a single
corner (`tt_025C_1v80`) on the committed `ss_n40C_1v60` layout. The simulation
checks neither skew nor insertion limits. The crossing's *function* is
exercised: every loopback, TX-only and RX-only test drives bytes through both
domains and the Gray-coded FIFO under annotated delays.

`klt functional-verification` uses Icarus, which cannot simulate SPICE.
It runs the as-built Verilog netlist that LVS matched to the extracted
SPICE netlist. OpenROAD omits `VPWR` and `VGND` connections on cell instances,
so the driver compiles the cell models without `USE_POWER_PINS`. The physical
flow checks supply connectivity with LVS and ERC. The models come from the
host PDK, so their hashes appear in `cell_library.sources` and the report's
`environment.sources`. Only files the freshness check can rehash from the
repository belong in `provenance.inputs`.

### Post-layout records (`record_kind: "postlayout-verification"`)

One record per run under `flow/utmi-top/records/`, beside the synthesis-only
and physical records of the same experiment, with every resolved request and
raw envelope under `flow/utmi-top/artifacts/<record-id>/`, plus the SPEF and
SDF committed under `layout/`. The three kinds never supersede each other: a
postlayout record's `supersedes` names the previous *postlayout* record of
its corner, and `design.netlist.physical_record` names the physical record
whose layout it verified. It carries **no `timing` block** — the SDF-producing
session's numbers are quoted under `stages.sta_sdf` because it wrote the SDF,
not because this stage gates on them — and `POSTLAYOUT_REQUIRED_FIELDS` in
`check_records.py` is normative.

**What the lint holds a postlayout record to (`check_postlayout`).** Every
verdict, count and hash must equal the committed envelope it cites — the
extraction's status and RC counts, the STA session's clocks, slack numbers
and SPEF/SDF hashes, the regression's counts, failing tests and SDF
annotation (`environment.sdf.annotated` must be `true`, and the record must
quote it). Beyond that it refuses: a record that declines the design claim or
names another top; a GDS, DEF or as-built netlist that is not what the named
physical record wrote; a
`clock_domain_coverage` block that differs from what `clock_domain_coverage`
re-derives from the committed netlist and SDF (each flop's CLK net traces
through the clock-tree buffers to its port, the SDF names every register on
`clk_144` and `clk_utmi`, and the `conb_1` tie cells carry no arc);
a `timing` block; and a `claims.post_layout_functional:
true` the cited envelope does not carry. A failed cited run is evidence, not
a finding — the record stands with the claim `false`, and `signoff/check.py`
(`check_item7_digital`) is what refuses to cite it.

## Upstream tool gaps found while building this flow

These issues were filed against `2AMLogic/klayout-tools` while building the
flow. All are closed upstream.

| Issue | Gap at the time of filing |
|---|---|
| [#1865](https://github.com/2AMLogic/klayout-tools/issues/1865) | No `set_input_delay`/`set_output_delay`/SDC surface on `place-and-route` or `sta`, and the `1e+39` unconstrained sentinel is returned as if it were slack. |
| [#1866](https://github.com/2AMLogic/klayout-tools/issues/1866) | The per-corner sweep reports WNS only — no per-corner TNS, so recovering it costs one extra `klt sta` run per corner. |
| [#1867](https://github.com/2AMLogic/klayout-tools/issues/1867) | `klt drc` and `klt extract` had no request-document surface. Closed upstream: extraction here reads `klt.extract.request/1`. DRC stays argv-only in this flow while the curated deck is pinned to klt 0.5.0, which predates the change. |
| [#1868](https://github.com/2AMLogic/klayout-tools/issues/1868) | `place-and-route` resolves the PDK via a search root, but the documented `openroad` container wrapper only mounts `$PDK_ROOT` — every stage dies on an opaque `cannot read file`. |
| [#2073](https://github.com/2AMLogic/klayout-tools/issues/2073) | Stage responses use two shapes for the same output-artifact path field — `synthesize` emits `{"path": …, "scope": "repo"}`, `place-and-route` a plain absolute string — with `schema_version` unchanged, so a flow chaining the stages cannot detect which it will get. `run_flow.py`'s `envelope_path()` accepts both. |
| [#2076](https://github.com/2AMLogic/klayout-tools/issues/2076) | `lvs`'s `power_connectivity` admits a dangling signal output (CTS's clock-load `inv_1.Y`) into its power-pin universe when the design has no other carrier of that pin name — harmless at one instance, a spurious `mismatch` at two. See "The power-connectivity rule". |
| [#2136](https://github.com/2AMLogic/klayout-tools/issues/2136) | `lvs`'s signal compare corresponds a supply net in the layout to an unrelated signal net in the reference and still reports `status: "match"` on that pairing, with no distinguishing flag, when the reference (`gate-level-verilog`) carries no supply pins to match against. See "The power-connectivity rule". |
| [#9453](https://github.com/2AMLogic/klayout-tools/issues/9453) | `erc --pdk sky130` reports an antenna `violate` on every gate whose net is a supply rail reached through a tie cell: no diode credit on sky130 and no contacted-diffusion disclosure (the #6975/#7243 field is GF180-only). Found on the real top's ERC read (issue #117). Closed 2026-12-08: klt now exempts such a gate (`antenna_exemption`, `reason: supply_net`) and the standing read is `clean_partial`; see `layout/README.md`. |

The [synthesis baseline](../docs/baseline.md) exposed a crash in
`klt synthesize` 0.2.0 when Yosys omitted `sequential_area` from its
statistics. The upstream issue closed on 2026-08-05.
[klayout-tools#560](https://github.com/2AMLogic/klayout-tools/issues/560)

## What this flow does *not* produce

Stated so no reader mistakes the committed GDS for a signoff artifact:

- **No timing closure.** See above for the stub. The real top's six-corner
  STA is committed ("Physical records" above) and is evidence, not closure:
  read each record's `timing.coverage` and `corner_eligible`.
- **A PDN, but no power signoff.** `request-par-utmi_stub.json` now declares
  a `power` block (met1 `FOLLOWPIN` rails, met4 + met5 straps, met1↔met4 and
  met4↔met5 connects), so `klt place-and-route` generates a real grid,
  inserts `sky130_fd_sc_hd__tapvpwrvgnd_1` tapcells and places fillers
  explicitly — and `klt lvs`'s `power_connectivity` verdict is `match` at
  every corner (see "The power-connectivity rule" above). What that is
  **not**: an IR-drop, electromigration or power-integrity analysis, or a
  power number of any kind. No stage in this flow performs power analysis,
  and the grid's geometry was chosen to be a working, checkable PDN on this
  PDK, not a budgeted one. (The `sky130_fd_sc_hd` tap and filler cells have
  only supply pins, which the as-built gate-level Verilog reference does not
  carry, so `klt lvs` prunes them as power-only cells before comparing —
  that is the one warnings-only mismatch every LVS record carries.)
- **No IO ring, no metal fill, no `DONT_USE_CELLS` exclusion.** Core-only
  floorplan.
- **No post-layout simulation of the stub.** No standing stub record carries a
  `functional_verification` stage; the older records that do remain as history.
  The stage's driver was retired in issue #948. The real top's SDF-annotated
  re-verification is the next section; what it still is **not** is a timing
  simulation in the STA sense (Icarus applies no SDF `TIMINGCHECK`) or
  anything beyond the nominal corner.
- **No antenna/ERC signoff.** `klt place-and-route` reports zero post-repair
  antenna violations, and `klt erc` has run only as the real top's supply
  read (see "Real-top physical driver and records" above) — a
  supply-connectivity result, not a signoff.
