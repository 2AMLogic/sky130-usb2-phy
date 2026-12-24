"""Negative control for the lower side of the EOP detector's threshold
(issue #999): `rtl/usb_rx_path.v` built with `EOP_SE0_MIN_CYCLES = 1` and
`EOP_SE0_QUIET_MIN_CYCLES = 1`, a detector that ends a packet after a single
clk_144 cycle of SE0 followed by J (`verification/request-usb-rx-eop-single-sample.json`).

It accepts the 82 ns EOP a receiver must accept (TFEOPR) as readily as the
duration-qualified one, and it also takes the 14 ns both-low interval USB
2.0 permits at a differential transition (TFST, section 7.1.4.1) for an
EOP: before a K -> J transition the line reads SE0, then J. The two tests
here pass exactly when it does both, so `test_usb_rx.py`'s 14 ns test is
not passing for a reason other than its threshold. Input to `klt
functional-verification`, not a pytest module; the helpers come from
`test_usb_rx`, imported for them alone.
"""

import cocotb

from test_usb_rx import (
    EOP_SWEEP_PHASES,
    EOP_SWEEP_WIDTHS_NS,
    TRANSITION_SE0_MAX_NS,
    _TFST_SKEW,
    _assert_received,
    _eop_sweep_scenarios,
    _lock_phases,
    _packet_failure,
    _receive_at_phase,
    start_test,
)


@cocotb.test()
async def test_single_sample_eop_accepts_the_short_eop(dut):
    """Positive control: an EOP whose SE0 is 82 ns (TFEOPR) is received
    byte-exact at every phase this build locks, so the failure below is
    the both-low interval's and not a threshold that is simply too fussy
    about the short SE0."""
    await start_test(dut)
    for scenario in _eop_sweep_scenarios():
        locked, expected = await _lock_phases(dut, scenario)
        assert locked, f"{scenario.name}: no phase locked the control packet"
        for width in (EOP_SWEEP_WIDTHS_NS[0], EOP_SWEEP_WIDTHS_NS[-1]):
            for phase in locked:
                what = f"SE0 of {width} ns, {scenario.name}, phase {phase}/12"
                mon, rst, _t, stamps = await _receive_at_phase(
                    dut, scenario.states, phase, se0_ns=width
                )
                _assert_received(_packet_failure(mon, expected), rst, mon, stamps, what)


@cocotb.test()
async def test_single_sample_eop_ends_the_packet_at_a_14_ns_transition(dut):
    """With both lines low for the 14 ns of TFST at every transition, the
    packet is cut short at a K -> J transition: not received, `RxActive`
    falling before the EOP's own SE0 begins, at every phase the zero-skew
    control packet locks."""
    await start_test(dut)
    assert _TFST_SKEW.both_low_jk() == TRANSITION_SE0_MAX_NS
    assert _TFST_SKEW.both_low_kj() == TRANSITION_SE0_MAX_NS
    cut = 0
    for scenario in _eop_sweep_scenarios():
        locked, expected = await _lock_phases(dut, scenario)
        for phase in locked:
            what = (f"both lines low {TRANSITION_SE0_MAX_NS:.0f} ns at every transition, "
                    f"{scenario.name}, phase {phase}/12")
            mon, _rst, _t, stamps = await _receive_at_phase(
                dut, scenario.states, phase, skew=_TFST_SKEW
            )
            assert _packet_failure(mon, expected) is not None, (
                f"negative control did not fail: the single-sample detector received "
                f"the packet with {what}: {mon.bytes!r}"
            )
            falls = [mon.sample_times_ns[i + 1] for i in range(len(mon.active_trace) - 1)
                     if mon.active_trace[i] and not mon.active_trace[i + 1]]
            assert falls and falls[0] < stamps[0], (
                f"{what}: RxActive did not fall before the EOP's SE0 began"
            )
            cut += 1
    assert cut, "no phase locked a control packet, so no transition was tried"
