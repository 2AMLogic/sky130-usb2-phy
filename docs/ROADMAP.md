# Roadmap

A full-speed USB 2.0 PHY on sky130 (digital UTMI layer plus a ported analog
front end), built to exercise the open flow and
[klayout-tools](https://github.com/2AMLogic/klayout-tools) end to end.

This file holds direction: what the project intends, in what order, and why.
It carries no verdict table and no issue list. Those are read from the sources
below, and where this file disagrees with any of them, the source wins.

## Where status lives

| Question | Source of record |
|---|---|
| Which T1 rows are met, and why | [`signoff/signoff-report.json`](../signoff/signoff-report.json), the committed `klt signoff` verdict (regenerate with `python3 signoff/check.py --regen`); [`signoff/README.md`](../signoff/README.md) is the row-by-row disclosure |
| Recorded analog results | [`docs/characterization.md`](characterization.md) and the records it cites |
| What is startable, in progress or held | The live [open issues](https://github.com/2AMLogic/sky130-usb2-phy/issues): `loom:issue` means startable, `loom:building` in progress, `loom:blocked` or `loom:operator` held |
| The gap to T1, item by item | Tracker [#23](https://github.com/2AMLogic/sky130-usb2-phy/issues/23); analog evidence tracker [#40](https://github.com/2AMLogic/sky130-usb2-phy/issues/40) |
| What a decision record has decided | The `Status` line of each record under [`spec/decision-records/`](../spec/decision-records/) |

## The ladder

The ladder is the klayout-tools design-evidence checklist, graded by
`klt signoff` and enforced in CI by [`signoff/check.py`](../signoff/check.py)
against the ratified spec ([`spec/usb2-phy.md`](../spec/usb2-phy.md)). The
block is `mixed-signal`, so each of the 11 items is graded per partition:
analog (five leaves) and digital (`usb_utmi_top`).

Standing practices:

- **Re-pin the grader to each klt release and regrade.** A release can change
  how a row grades, so once [`signoff/toolchain.json`](../signoff/toolchain.json)
  names the new version and tag, the report is regenerated with it and read
  again. The gate and the `signoff` CI job both read the pin from that file,
  so a re-pin edits neither.
- **Cite the newest passing record.** Corner evidence is the limit-carrying
  `klt sim` envelope committed store-pinned under
  `signoff/evidence/item5-corner-envelopes/`; a row with no source block is
  declared as a gap rather than left uncited.
- **Prose that quotes the verdict matches the report.** The top-level README is
  in the item 10 inventory, so a verdict change re-pins it with `--regen`.

## Sequence

Both partitions climb the ladder in the same order, and each step cites its
own record before the next one starts.

- **Analog, one leaf at a time.** Schematic and netlist; a generated layout
  with a clean `klt drc`, a matching PDK-runset LVS report and a `klt erc`
  supply report; the corner envelopes; Monte Carlo (`klt yield`); a `klt pex`
  post-layout record giving the schematic-versus-extracted delta for the
  leaf's section 6 rows. A leaf's first post-layout record is then superseded
  by full-matrix runs, and the five leaf records are cited once as a set.
  When a tool cannot produce a record, the deliverable is the upstream
  klayout-tools issue describing the gap.
- **Digital, the physical chain in order:** stage 2–6 driver and request
  templates; six-corner layout, DRC, LVS, ERC and STA; the citations and the
  SDF-annotated re-run of the UTMI cocotb suite on the routed netlist.

## Later

- **PLL rows 6-01 to 6-03.** First question: what evidence from the pinned
  `sky130-pll` reference ([`reuse.lock.json`](../reuse.lock.json)) can this
  block cite, and against which pin?
- **PHY top assembly** (analog leaves, digital macro, pads). First question:
  what is the top-level floorplan and supply plan, as a decision record?
- **Driver output resistance** fails the 28 to 44 ohm bound at 27 of 225
  supplemental points. First question: is DR-0005's corner coverage ratified?
- **High-speed (480 Mbps).** Stretch goal; first question: is full-speed
  assembled and evidenced? The squelch rows 6-12 and 6-13 belong to that
  stretch scope (DR-0003 Decision 2, ratified 2026-12-22). Row 6-12's
  historical target does not match the USB 2.0 text, so a high-speed squelch
  target is a separate ratification owed before any high-speed commitment.

## Not planned

- A PLL designed here (pinned reference only), or a squelch detector or
  regulator without a ratified decision record.
- Relaxing a ratified spec row, or citing the `utmi_stub` smoke as block evidence.
