# 0016: Full-speed pad capacitance and single-ended receiver hysteresis

- **Status**: proposed
- **Date**: 2026-12-22
- **Decided by**: Proposed by the Builder for [issue #913](https://github.com/2AMLogic/sky130-usb2-phy/issues/913). The PR adding this record does not ratify it.

## Context

A review of the full-speed PHY asked what an integrator can count on for
D+/D− capacitance and receiver hysteresis. [The PHY specification](../usb2-phy.md)
assigns the pad ring to a sibling block in §5. Section 6 specifies the
single-ended receiver thresholds but gives no value for either parameter.

### USB 2.0 basis

The following references use the printed pages of *Universal Serial Bus
Specification, Revision 2.0* (April 27, 2000). The file read was
`usb_20.pdf`, SHA-256
`d39698a33486c399124af92bd02e4f978fd9a836b5cf4e52e6e4633eb1d89f61`,
from the [USB-IF specification bundle](https://www.usb.org/sites/default/files/usb_20_20250603.zip).

- **Capacitance is a port requirement.** Section 7.1.6.1 (p. 142) and
  Table 7-7 (p. 179, notes 2 and 3 on p. 185) limit an upstream FS device
  with a detachable cable to 100 pF per data line at the B receptacle with
  the cable removed (`CINUB`). Up to 75 pF per line is lumped at the
  transceiver and connector together, with up to 25 pF per conductor in
  the intervening transmission line. D+ and D− capacitances must differ
  by less than 10%. For a captive cable the device may contribute up to
  75 pF lumped per line, with the cable contributing the rest. The 150 pF
  `CIND` limit applies to a downstream host or hub at the A receptacle.
  If an edge-rate capacitor (`CEDGE`) is fitted, §7.1.6.1 requires that
  the capacitor, transceiver and trace to the series resistor together
  fit within 75 pF and balance within 10%. USB allocates no separate
  maximum to this PHY's devices at DP or DM.
- **Hysteresis is a receiver recommendation.** Section 7.1.4.1 (p. 140)
  requires a single-ended receiver on each data line with its switching
  threshold between 0.8 V and 2.0 V. It recommends hysteresis for noise
  immunity and specifies no minimum or maximum separation between the
  rising and falling thresholds. This applies at each receiver's input.

### Commercial comparison

TI specifies a **maximum** of 25 pF for transceiver capacitance
(`CIN`, pin to ground) and a **maximum** of 0.7 V for single-ended
receiver hysteresis voltage (`Vhys`) on the TUSB1105/TUSB1106.
The latter has no additional row-specific test condition. Both rows use
VCC = 4–5.5 V or Vreg(3.3) = 3–3.6 V, ground at 0 V and ambient
temperature from −40 to 85 °C. These values describe TI's part.
[TI datasheet SCAS818E, p. 10](https://www.ti.com/lit/ds/symlink/tusb1105.pdf#page=10)

## Decision

1. **Pad capacitance.** Propose no §6 capacitance guarantee for the complete
   pad or for this block's incremental load on either line. The in-tree
   driver and receivers load both lines, and the pull-up adds load on D+.
   These cells contribute only part of the capacitance of a complete pad,
   which also includes the pad ring's wiring and protection devices.
   No port budget has been allocated to the in-tree cells,
   and no in-tree bench measures their combined capacitance or the whole
   pad. The [analog netlists](../../design/netlist/) identify the connected
   devices, and the [design notes](../../design/README.md) list input
   capacitance and pad loading as gaps.
2. **Single-ended receiver hysteresis.** Propose no §6 hysteresis guarantee.
   Both [D+](../../design/netlist/se_receiver_dp.spice) and
   [D−](../../design/netlist/se_receiver_dm.spice) use a comparator against
   a resistor-divider reference followed by two inverters. Neither output
   feeds back to the comparator or its reference to create hysteresis.
   The [threshold bench](../../sim/se-receiver-dp-thresholds/testbench/se_rx_dp_tb.spice)
   sweeps the input from 0 to 3 V. Its [generator](../../sim/make_se_receiver_tb.py)
   measures the rising crossing for each receiver. A falling sweep would
   also be needed to measure hysteresis. The existing evidence supports
   the §6 threshold row alone.

## Alternatives considered

- Adopt TI's limits. USB gives no basis for assigning TI's pin capacitance
  to this block, and a maximum hysteresis would guarantee no minimum noise
  margin.
- Specify a positive minimum hysteresis. This would require a noise-margin
  target, a receiver change and evidence that both switching thresholds
  remain inside the required window across operating corners.

## Consequences

Ratifying this disposition would add no §6 row or signoff handle. An
integrator must budget and verify D+/D− loading for the assembled port,
including the pad ring, package and board. Anyone relying on hysteresis
for noise rejection needs a separate design target and measurements of
both trip points on each receiver.
