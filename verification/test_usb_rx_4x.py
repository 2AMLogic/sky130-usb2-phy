"""The FS receive path on the 4x falling-edge capture schedule (issue #841)
at 48 MHz, `rtl/usb_rx_path.v` built with `FALLING_EDGE_CAPTURE = 1` and
`EOP_SE0_MIN_CYCLES = 3` (`verification/request-usb-rx-eop-4x.json`).

Four cycles carry a bit, so of the two SE0 widths USB 2.0 fixes a 14 ns
both-low at a transition (TFST) is at most one clk_144 cycle and the 82 ns
a receiver must accept (TFEOPR) at least three; three cycles of SE0 followed
by J is an EOP and one is not. This is the same pair of tests
`test_usb_rx.py` runs at 144 MHz -- the short-EOP sweep over every
oversampling phase and both ends of the rate tolerance, and 14 ns both-low
at every transition -- with the 48 MHz clock periods. Input to `klt
functional-verification`, not a pytest module. The helpers come from
`test_usb_rx`, which is imported for them alone: cocotb discovers tests in
the module the request names, not in what it imports.
"""

import cocotb

from test_usb_rx import (
    EOP_SWEEP_PHASES,
    CLK_UTMI_PERIOD_NS_NOMINAL,
    TRANSITION_SE0_MAX_NS,
    _TFST_SKEW,
    _assert_received,
    _control_packet_at_every_phase,
    _eop_sweep_scenarios,
    _log_eop_sweep,
    _packet_failure,
    _receive_at_phase,
    _sweep_eop_width,
    start_test,
)

CLK48_PERIOD_NS_NOMINAL = 1000.0 / 48.0  # four cycles per 12 Mb/s bit


@cocotb.test()
async def test_short_eop_is_received_over_all_phases_and_rate_tolerances(dut):
    """An EOP whose SE0 is anywhere from the 82 ns a receiver must accept
    (TFEOPR) to the 175 ns a transmitter may send (TFEOPT) ends the packet
    at every oversampling phase, at nominal timing and at both ends of the
    rate tolerance with host and device offset in opposite directions:
    exactly the packet's bytes, no `RxError`, no `BusReset`, and `RxActive`
    falling inside the EOP window. Every phase is run: the control packet
    locks the SYNC at each one first."""
    received = await _sweep_eop_width(dut, CLK48_PERIOD_NS_NOMINAL)
    _log_eop_sweep(dut, received, "short-EOP sweep at 48 MHz, 4x")


@cocotb.test()
async def test_se0_of_14_ns_at_a_transition_is_not_an_eop(dut):
    """Both lines low for the full TFST of section 7.1.4.1 at every
    transition of a packet, at each oversampling phase: the packet is
    received byte-exact with no `RxError` and no `BusReset`, and `RxActive`
    forms one interval that falls inside the EOP window. The control packet
    at the same phase is the zero-skew one."""
    await start_test(dut, CLK48_PERIOD_NS_NOMINAL, CLK_UTMI_PERIOD_NS_NOMINAL)
    assert _TFST_SKEW.both_low_jk() == TRANSITION_SE0_MAX_NS
    assert _TFST_SKEW.both_low_kj() == TRANSITION_SE0_MAX_NS
    for scenario in _eop_sweep_scenarios():
        expected = await _control_packet_at_every_phase(
            dut, scenario, clk144_period_ns=CLK48_PERIOD_NS_NOMINAL)
        for phase in range(EOP_SWEEP_PHASES):
            what = (f"both lines low {TRANSITION_SE0_MAX_NS:.0f} ns at every transition, "
                    f"{scenario.name}, phase {phase}/12")
            mon, rst, _t, stamps = await _receive_at_phase(
                dut, scenario.states, phase, skew=_TFST_SKEW,
                clk_period_ps=round(CLK48_PERIOD_NS_NOMINAL * 1000),
            )
            _assert_received(_packet_failure(mon, expected), rst, mon, stamps, what,
                             CLK48_PERIOD_NS_NOMINAL)
