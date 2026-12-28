# 0013: LVS status of the pinned `sky130-pll` reference

- **Status**: proposed. It changes no requirement: no row of `spec/usb2-phy.md`
  moves, and no target is introduced or relaxed. It corrects one status
  clause of the PLL row of the partition table in `spec/architecture.md`, and
  the PR that adds this record carries that correction. It follows the usual
  ratification path and is **not** self-ratified by that PR.
- **Date**: 2026-12-21
- **Decided by**: proposed by the Builder agent, issue #882. Needs operator
  ratification.
- **Related**: #882; #862 (the 2026-12-21 re-read and re-pin, PR #878);
  `spec/architecture.md`, the partition table's PLL row (the row this record
  changes);
  `0001-clocking-cdc-jitter-metric-and-pvt-envelope.md` (Decision 1, the
  jitter metric the row says differs; unchanged);
  `0003-analog-port-scope-and-squelch-disposition.md` (the PLL is a pinned
  reference and is never designed here; unchanged); `reuse.lock.json`;
  `docs/porting-plan.md`, "PLL (pinned reference, not ported)". Upstream
  `2AMLogic/sky130-pll`: #18 (LVS closure), #16 (the layout), #459 (the
  `reports/LATEST` pointer).

## Context

The partition table's PLL row has read "LVS open (sky130-pll#18)" since
DR-0003 revised the table. At `origin/main` `29ee3298` it still does.
[sky130-pll#18](https://github.com/2AMLogic/sky130-pll/issues/18), "Get the
PLL netlist-vs-layout LVS-clean via klt (T1 item 4)", closed as completed on
2026-12-12 at 10:10:10 UTC. PR #878 re-pinned `reuse.lock.json` to
`79242560f91bfadb78f48e2696e58458fa27d8fd` on 2026-12-21 and recorded the
closure in `docs/porting-plan.md`. It left the spec row as it was, because a
change there needs a record.

A closed issue is not a measurement. This record therefore rests on what the
PLL repository has committed at the pin, read on 2026-12-21 at
`79242560f91bfadb78f48e2696e58458fa27d8fd`, the commit `reuse.lock.json`
names. The pin was re-read from `reuse.lock.json` before this record was
written.

| Evidence at the pin | What it says |
|---|---|
| [`layout/pll/reports/20261211-235758-ff0aeb16/record.md`](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/layout/pll/reports/20261211-235758-ff0aeb16/record.md#L39-L44), the newest layout record | "**Shipped stream is unrouted.** No inter-device interconnect is drawn in the root `pll_top.gds` (`--no-route`)." And: "**LVS-clean on the routed build (`route-spot-check/`).** The shipped root stream carries no routing and is not compared; `klt lvs` against the routed `route-spot-check/pll_top.gds` reports `status: match`, 0 errors (310/310 reference nets, 579/579 reference devices, routed DRC 0 violations)". Its LVS section repeats the whole-PLL result: "**Status: `match`**, 0 errors (6 warnings-only entries)" ([L74-L78](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/layout/pll/reports/20261211-235758-ff0aeb16/record.md#L74-L78), [L110](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/layout/pll/reports/20261211-235758-ff0aeb16/record.md#L110)). |
| [`layout/pll/reports/LATEST`](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/layout/pll/reports/LATEST) | `20261020-164647-ba142d6`, which is not the record above. |
| [`layout/pll/README.md`](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/layout/pll/README.md#L11-L12) | "Signoff reads the record named by `reports/LATEST`." |
| [`layout/pll/reports/20261020-164647-ba142d6/record.md`](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/layout/pll/reports/20261020-164647-ba142d6/record.md#L40), the record signoff reads | "**Not LVS-clean.**" No `klt lvs` is run against the shipped stream, "a foregone mismatch is not evidence", and the run on that record's spot-check "reports a large, honestly-recorded mismatch": "only 61 of 990 two-pin legs are drawn" ([L84](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/layout/pll/reports/20261020-164647-ba142d6/record.md#L84)). |

So two things are true at the pin at once. A whole-PLL match is recorded, on
a routed build the layout flow keeps as `route-spot-check/pll_top.gds`. And
the shipped root `pll_top.gds` is unrouted and is not compared, while
upstream signoff, which reads `reports/LATEST`, still reads the October record
that says "Not LVS-clean".
[sky130-pll#459](https://github.com/2AMLogic/sky130-pll/issues/459) is open
to move the pointer.

Three limits on that evidence:

- **The routed stream is not in the PLL repository's git.** The record says
  so ([L72](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/layout/pll/reports/20261211-235758-ff0aeb16/record.md#L72)):
  `route-spot-check/pll_top.gds` is "retained in the artifact store alongside
  `route-spot-check/drc.json` and `route-spot-check/lvs.json`". The committed
  [manifest](https://github.com/2AMLogic/sky130-pll/blob/79242560f91bfadb78f48e2696e58458fa27d8fd/manifests/artifacts/layout-pll-20261211-235758-ff0aeb16.manifest.json)
  lists each with a size and a SHA-256 digest. This record read the committed
  `record.md` files. It did not fetch the routed stream and did not re-run
  `klt lvs`.
- **The layout is "not a verified circuit"**, in the same record's words: no
  simulation was run from it.
- **The match has six warnings-only entries**, and its
  `power_connectivity.status` is `unchecked`, which the record explains:
  `reference.form` is `subckt-call`, in which `VDD`/`GND` take part in the
  topology compare directly.

## Decision

The Status cell of the PLL row of the partition table in `spec/architecture.md`
no longer reads "LVS open (sky130-pll#18)". Its LVS clause reads, links
omitted:

> LVS: sky130-pll#18 closed 2026-12-12, and at the pinned commit record
> `20261211-235758-ff0aeb16` reports whole-PLL `klt lvs` `status: match` on
> the routed `route-spot-check/pll_top.gds` (310/310 nets, 579/579 devices,
> 0 errors, 6 warnings-only entries); the shipped root `pll_top.gds` is
> unrouted and not compared, and upstream signoff still reads
> `reports/LATEST`, which names the earlier record
> `20261020-164647-ba142d6` ("Not LVS-clean")

This record **supersedes** that clause of the row and **extends** nothing.
Every other clause of the row is unchanged and still matches the 2026-12-21
re-read: the PLL is a pinned reference at a full commit in `reuse.lock.json`
and is never designed here (DR-0003); its output band and reference input are
still DRAFT there; its jitter metric still differs from DR-0001 Decision 1.
No row of `spec/usb2-phy.md` is touched.

The row reports upstream evidence. It is not a result of this repo: nothing
here ran `klt lvs`. It is a statement about one commit, and it holds for as
long as the pin does.

## Alternatives considered

- **Leave the row until upstream signoff reads the matching record** — not
  chosen. "LVS open (sky130-pll#18)" is false as written: the issue it names
  is closed. The signoff lag is stated in the row instead of hidden by it.
- **Write "LVS-clean"** — not chosen. That rounds the record upstream signoff
  reads up to clean, and it would read as a statement about the shipped
  `pll_top.gds`, which is unrouted and not compared.
- **Say only that sky130-pll#18 closed** — not chosen. A closed issue is not a
  measurement. The row names the artifact the match was recorded on, so a
  reader can follow the claim to its evidence.
- **Correct it in `docs/porting-plan.md` only, as PR #878 did** — not chosen.
  The plan is not the spec. The partition table is the document that draws
  the line between what this repo builds and what it consumes, and its row
  would have stayed wrong.

## Consequences

- The row now agrees with the PLL repository at the pin in both directions:
  the match is recorded, and it is not what upstream signoff reads.
- **This record removes no blocker.** The blockers table in
  `docs/porting-plan.md` lists "sky130-pll LVS (sky130-pll#18), band and
  jitter-metric agreement" under "blocks integration". Whether a match on a
  retained spot-check build retires the LVS part of that row is a question
  this record does not answer. The band and jitter-metric parts are untouched,
  and the three PHY requirements filed as sky130-pll#830 still lack signoff
  evidence at this pin.
- `docs/porting-plan.md`'s blockers table and its "Not filed, and why"
  paragraph still name sky130-pll#18 as a live need. Its re-read already marks
  both as the 2026-10-09 reading. This record does not edit that plan.
- **The row cites two values from another repository**: a record id and a
  pointer value. Neither can change at the pin, and both go stale the moment
  the pin moves. A re-pin re-reads them.
- This record introduces no numeric design target. The counts it quotes (310,
  579, 6) are the upstream record's own, not values this repo has verified.
