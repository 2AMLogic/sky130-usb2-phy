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
    _eop_sweep_scenarios,
    _lost_at_sync,
    _packet_failure,
    _receive_at_phase,
    start_test,
)
from usbfs import scenarios

# The issue's own evidence: 130 ns and below was never detected, 140 ns
# and above always was.
_UNDETECTED_WIDTHS_NS = (EOP_SE0_RECEIVER_MIN_NS, 130.0)


def _closed_cleanly(mon, expected):
    """True when exactly `expected` came back, no `RxError`, and `RxActive`
    formed one interval: the packet was neither cut short nor dropped and
    locked again later."""
    high = [i for i, v in enumerate(mon.active_trace) if v]
    one_interval = bool(high) and high[-1] - high[0] + 1 == len(high)
    return one_interval and not mon.saw_error and bytes(mon.bytes) == expected


@cocotb.test()
async def test_strobe_qualified_eop_receives_the_transmitters_eop(dut):
    """Positive control: with EOP's SE0 the transmitter's two bit cells,
    the packet is received byte-exact where this build closes it, so the
    failures below are the short SE0's."""
    await start_test(dut)
    closed = 0
    for scenario in _eop_sweep_scenarios():
        expected = scenarios.byte_stream_for_scenario(scenario)
        for phase in range(EOP_SWEEP_PHASES):
            mon, _rst, _t, _stamps = await _receive_at_phase(dut, scenario.states, phase)
            closed += _closed_cleanly(mon, expected)
    assert closed, "no packet with the transmitter's EOP was received: the build is not alive"


@cocotb.test()
async def test_strobe_qualified_eop_misses_a_short_eop(dut):
    """An EOP whose SE0 is 82 ns (TFEOPR), and 130 ns, is not received at
    any phase where the same packet with the transmitter's EOP is: the
    packet is not lost at SYNC, which the EOP cannot cause, and it ends in
    `RxError` with the wrong bytes instead of being delivered."""
    await start_test(dut)
    tried = 0
    for scenario in _eop_sweep_scenarios():
        expected = scenarios.byte_stream_for_scenario(scenario)
        for phase in range(EOP_SWEEP_PHASES):
            mon, _rst, _t, _stamps = await _receive_at_phase(dut, scenario.states, phase)
            if not _closed_cleanly(mon, expected):
                continue  # this build does not close the control packet here
            for width in _UNDETECTED_WIDTHS_NS:
                what = f"SE0 of {width} ns, {scenario.name}, phase {phase}/12"
                mon, _rst, t_start, _stamps = await _receive_at_phase(
                    dut, scenario.states, phase, se0_ns=width
                )
                assert not _lost_at_sync(mon, t_start), (
                    f"{what}: lost at SYNC, which the EOP's width cannot cause"
                )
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
