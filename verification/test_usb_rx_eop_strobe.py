"""Negative control for the duration-qualified EOP detector (issue #999):
`rtl/usb_rx_path.v` built with `EOP_STROBE_QUALIFY = 1`, the detector
issue #999 retired -- the line at each recovered bit strobe, SE0, SE0, J
(`verification/request-usb-rx-eop-strobe.json`).

Its two SE0 samples are a recovered bit period apart, so it closed a packet
whose EOP is the transmitter's two bit cells of SE0 (160 to 175 ns, TFEOPT)
and missed one a cable or a hub shortened to the 82 ns a receiver must
accept (TFEOPR, USB 2.0 Table 7-9): the J that ends a short SE0 was decoded
as data and the packet ended on a bit-stuff violation. The two tests here
pass exactly when it does both, so `test_usb_rx.py`'s short-EOP sweep is
not passing for a reason other than its detector. Input to `klt
functional-verification`, not a pytest module; the helpers come from
`test_usb_rx`, imported for them alone.
"""

import cocotb

from test_usb_rx import (
    EOP_SE0_RECEIVER_MIN_NS,
    EOP_SWEEP_PHASES,
    _control_packet_at_every_phase,
    _eop_sweep_scenarios,
    _packet_failure,
    _receive_at_phase,
    start_test,
)

# The issue's own evidence: 130 ns and below was never detected, 140 ns
# and above always was.
_UNDETECTED_WIDTHS_NS = (EOP_SE0_RECEIVER_MIN_NS, 130.0)


@cocotb.test()
async def test_strobe_qualified_eop_receives_the_transmitters_eop(dut):
    """Positive control: with EOP's SE0 the transmitter's two bit cells,
    the packet is received byte-exact with no `RxError` at every phase, so
    the failures below are the short SE0's."""
    await start_test(dut)
    for scenario in _eop_sweep_scenarios():
        await _control_packet_at_every_phase(dut, scenario)


@cocotb.test()
async def test_strobe_qualified_eop_misses_a_short_eop(dut):
    """An EOP whose SE0 is 82 ns (TFEOPR), and 130 ns, is not received at
    any phase: the packet is not lost at SYNC, which the EOP cannot cause,
    and it ends in `RxError` with the wrong bytes instead of being
    delivered."""
    await start_test(dut)
    tried = 0
    for scenario in _eop_sweep_scenarios():
        expected = await _control_packet_at_every_phase(dut, scenario)
        for phase in range(EOP_SWEEP_PHASES):
            for width in _UNDETECTED_WIDTHS_NS:
                what = f"SE0 of {width} ns, {scenario.name}, phase {phase}/12"
                mon, _rst, _t, _stamps = await _receive_at_phase(
                    dut, scenario.states, phase, se0_ns=width
                )
                assert mon.saw_active, f"{what}: lost at SYNC, which the EOP's width cannot cause"
                failure = _packet_failure(mon, expected)
                assert failure is not None, (
                    f"negative control did not fail: the strobe-qualified detector "
                    f"received the packet with {what}"
                )
                assert mon.saw_error, (
                    f"{what}: not received, but not on the bit-stuff violation either: {failure}"
                )
                tried += 1
    assert tried, "no phase received a control packet, so no short EOP was tried"
