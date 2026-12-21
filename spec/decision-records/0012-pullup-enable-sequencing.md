# 0012: The D+ pull-up enable — what drives it, and what it survives

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #859. This record follows the usual
  ratification path and is **not** self-ratified by the PR that adds it.
- **Related**: #859,
  `0001-clocking-cdc-jitter-metric-and-pvt-envelope.md` (Decision 3's
  per-signal table routes `TermSelect`, `SuspendM` and `Reset`; Decision 4's
  port table describes `TermSelect` and `SuspendM`),
  `0003-analog-port-scope-and-squelch-disposition.md` (Decision 1 ported the
  D+ pull-up in-tree), `spec/usb2-phy.md` §6 pull-up/pull-down rows,
  `signoff/spec/digital-rows.json` row `pullup-control-interface`,
  `rtl/usb_utmi_top.v`, `verification/test_usb_utmi_top.py`.

## Context

`spec/usb2-phy.md` §6, pull-up/pull-down and termination block, carries one
row for this enable: "Control interface from UTMI layer — single-bit pull-up
enable/disable, driven during reset/attach/suspend sequencing", basis
"Digital-side ownership of an analog-side element". DR-0001 Decision 3
routes `TermSelect` through a 30 -> 144 MHz 2-flop synchronizer and names
its consumer: "the 144 MHz domain logic that drives the pull-up/pull-down
control interface, `spec/usb2-phy.md` §6". Decision 4's port table says
`TermSelect` "Selects FS termination (pull-up/pull-down configuration) on
the pad ring" and, for this FS-only device, is "effectively a static 'FS
termination enabled' select".

Three things are fixed, then: the enable is a single bit, it comes from
`TermSelect`, and it crosses through the 2-flop synchronizer. One thing is
not: what the bit does across the PHY's own `Reset` and `SuspendM` inputs.
§6 says only that it is "driven during reset/attach/suspend sequencing",
which states that each of those sequences has a defined value without
giving the values.

Until this change no such output existed. `rtl/usb_utmi_top.v` synchronized
`TermSelect` and dropped it (`docs/porting-plan.md`, "Enable source"), so
the in-tree `dplus_pullup` leaf's `PU_EN` was undriven at assembly, and
`signoff/evidence/item-6-digital-not-applicable.json` described a check of
the enable that did not exist (issue #859).

## USB 2.0 basis — named, not quoted

The USB 2.0 text was not available on the host this record was written on.
The passages below are named as the places where the operator confirms the
reading; nothing here is a quotation, and no clause of the decision rests
on one. They are the same anchors this repo's ratified spec already cites
for the pull-up.

- **§7.1.5 (signaling levels).** Which line carries the pull-up: D+ for a
  full-speed device. This repo's §6 row "FS device D+ pull-up" cites it.
- **§9.1.1 (USB device states).** The device states and their transitions.
  The reading this record takes from the diagram: a bus reset takes a
  device to the Default state and suspend takes it to Suspended; neither is
  a detach, and the Attached/Default/Address/Configured/Suspended states are
  all states of a device whose pull-up is asserted.
- **§7.1.7 (bus states) and §9.2 (bus protocol).** Bus reset, suspend and
  resume signalling: reset is single-ended zero on both lines for at least
  10 ms, suspend is bus idle for more than 3 ms, and resume is signalled
  upstream by the suspended device.

## Decision (proposed)

The decision **extends** `spec/usb2-phy.md` §6's "Control interface from
UTMI layer" row of the pull-up/pull-down block and DR-0001 Decision 4's
pad-side interface. It changes no ratified value.

1. **One output, driven by one net.** `usb_utmi_top` has a single-bit
   output `pullup_en`. It is `term_select_144`, the synchronized
   `TermSelect`, brought out unchanged — no gate, no further flop. It is
   the digital end of the row; the level shift from the 1.8 V core to the
   pad domain is not designed here.
2. **Attach and detach.** `pullup_en` asserted means attached. It follows
   `TermSelect` with Decision 3's 2-flop latency: it changes exactly two
   `clk_144` cycles after `TermSelect` does.
3. **Suspend does not drop it.** `SuspendM == 0` is not a gate on
   `pullup_en`. A suspended device is still attached: §9.1.1's Suspended
   state is entered from Default, Address or Configured and left by resume
   or reset, never by detach, and a device that released its pull-up on
   suspend would disappear from the bus instead of resuming. `SuspendM`
   continues to gate the line drivers (`tx_drive_en`, `tx_oe`), as before.
4. **Reset drops it, and it returns four cycles after release.** While
   `Reset` is asserted `pullup_en` is low, and it is low for the first four
   `clk_144` cycles after `Reset` releases — two for the reset
   synchronizer, two for the `TermSelect` crossing — whenever `TermSelect`
   is 1 at release. With `TermSelect` at 0 it stays low until `TermSelect`
   rises. This is the behaviour the ratified structure already implied: the
   `TermSelect` synchronizer has reset value 0 since DR-0001 was first
   implemented, and this record leaves it unchanged.
5. **`OpMode` does not drop it.** `OpMode == 2'b01` (non-driving) disables
   the line drivers, not the attachment.

Clause 4 is the one the operator is asked to rule on, because two readings
of §6's "driven during reset ... sequencing" are defensible:

- **(a) Dropped during `Reset` (this record).** The UTMI `Reset` is the
  link's local reset of the PHY; it is not a USB bus event. The bus reset of
  §7.1.7 is single-ended zero on the wire, which the receive path detects
  and which never reaches this output — so under either reading a device
  stays attached across a **bus** reset, as §9.1.1 requires. What clause 4
  governs is the PHY's own reset, and the conservative reading is that a
  PHY being reset does not claim attachment: a host that is watching sees a
  detach and a fresh attach once the link brings `TermSelect` back, which is
  also what tells it to re-enumerate a link whose state was just cleared.
- **(b) Held through `Reset`.** The `TermSelect` synchronizer resets to 1,
  so `pullup_en` stays asserted across a PHY reset whenever `TermSelect`
  is 1. The host sees no detach; a link that resets its PHY to recover from
  an error then depends on the host's next bus reset to re-enumerate it.

## Alternatives considered

- **Gate `pullup_en` with `SuspendM`** — not chosen: a suspended device
  must stay attached (clause 3).
- **Gate it with the drivers' `non_driving`** — not chosen: `OpMode ==
  2'b01` and `SuspendM == 0` share that gate, and both would then detach
  the device.
- **`assign pullup_en = TermSelect` with no crossing** — not chosen:
  DR-0001 Decision 3 specifies the 2-flop synchronizer for this signal, and
  an unsynchronized pad-domain control is exactly the crossing that record
  exists to eliminate.
- **A further output register** — not needed: `term_select_144` is already
  a flop output; another stage would add latency and change nothing else.
- **Reset value 1 (reading (b))** — not chosen here, for the reasons above;
  it is a one-constant change if the operator prefers it.

## Consequences

- The routed digital evidence is re-minted: the netlist changes, so the
  synthesis, six-corner physical and post-layout records and the signoff
  citations that bind them are regenerated in the same change.
- `signoff/evidence/item-6-digital-not-applicable.json`'s statement for
  `pullup-control-interface` is true as written: the output exists and its
  value through attach, reset and suspend sequences is checked cycle-exactly
  at the port.
- `docs/characterization.md` §6-16 stays `NO EVIDENCE` for the analog
  partition: no record gives a verdict on the `dplus_pullup` leaf's response
  to `PU_EN`. The digital half of the row now has a testbench, which is
  adjacent evidence for that table, not row evidence.
- If the operator rules for reading (b): the reset values of `termsel_s1`
  and `termsel_s2`, the reset test's expected samples, and the synchronizer
  comment in `rtl/usb_utmi_top.v` change together, and the physical
  evidence is re-minted again.
- Every cycle count above is a **design target** verified by
  `verification/test_usb_utmi_top.py` at the RTL, and — once the re-mint
  lands — on the gate-level and post-layout netlists at the nominal corner.
  None is measured in silicon. The four-cycle reset recovery of clause 4 is
  checked exactly (`[0, 0, 0, 1, 1, 1]` over the six cycles after release)
  in all three runs. Inputs are driven a fixed 1 ps after a falling edge of
  `clk_144`. An earlier stimulus used `NextTimeStep()`, which could place
  the drive in the next rising edge's timestep: the gate-level run then read
  five cycles, and the asynchronous assertion was not distinguished from a
  synchronous one. That reading was an artefact of the stimulus, not of the
  netlist.
