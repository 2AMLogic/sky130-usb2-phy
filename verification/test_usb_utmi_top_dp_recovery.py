"""Negative control for the pad-side receive interface (issue #866):
`rtl/usb_utmi_top.v` built with `RECOVER_FROM_RXD = 0`, the configuration
in which bit timing and the bit level come from the single-ended `dp`
(`verification/request-usb-utmi_top-dp-recovery.json`).

`spec/decision-records/0015` retires that configuration because USB 2.0
section 7.1.4.1 requires the differential receiver to accept the data. The
two tests here pass exactly when it shows the two things that rule says it
would do, so `test_usb_utmi_top.py`'s section 7 cannot be passing for a
reason other than its `rxd` input:

- a packet on `dp`/`dm` alone, `rxd` idle, **is** received -- the mirror
  image of `test_single_ended_pair_alone_recovers_nothing`;
- the single-ended pair displaced by the tolerance the record gives `rxd`
  (three `clk_144` cycles, in the one arrangement of them the pair is J/K
  again before the next sample) is **not** received -- the mirror image of
  `test_single_ended_displacement_within_three_cycles_is_received`.

Each is paired with a positive control on the zero-displacement stimulus,
which this build must receive byte-exact: the build is alive and the
failure is the displacement's. Input to `klt functional-verification`, not
a pytest module. The helpers come from `test_usb_utmi_top`, which is
imported for them alone: cocotb discovers tests in the module the request
names, not in what it imports.
"""

import cocotb

from test_usb_utmi_top import (
    CLK144_PERIOD_NS,
    SKEW_TOLERANCE_CYCLES,
    _DISPLACEMENT_PATTERNS,
    _assert_displaced,
    _assert_packet_received,
    _receive_from_split_pair,
    _start_test,
)
from monitors import drive_and_receive
from usbfs import scenarios
from usbfs.transceiver import IdealTransceiver, ReceiverSkew


@cocotb.test()
async def test_recovery_from_dp_follows_the_single_ended_pair(dut):
    """With `rxd` held at idle J, a packet on `dp`/`dm` is received
    byte-exact: this build's data path listens to the single-ended pair.
    Under `RECOVER_FROM_RXD = 1` nothing is received
    (`test_single_ended_pair_alone_recovers_nothing`)."""
    await _start_test(dut)
    scenario = scenarios.all_zeros_payload()
    data_bytes = scenarios.byte_stream_for_scenario(scenario)

    dut.rxd.value = 1
    rx = await drive_and_receive(
        dut, scenario.states, transceiver=IdealTransceiver(dut.dp, dut.dm)
    )
    assert bytes(rx.bytes) == data_bytes, (
        f"recovery from dp did not receive the packet on dp/dm alone: {rx.bytes!r}"
    )
    assert rx.saw_active, "recovery from dp never asserted RxActive"


@cocotb.test()
async def test_recovery_from_dp_fails_at_the_rxd_tolerance(dut):
    """The single-ended pair at the skew `spec/decision-records/0015`
    tolerates: D+ falling three `clk_144` cycles after `rxd` and rising
    three before it (a threshold below the crossover, the measured
    pattern), D- three cycles early both ways, so the pair is J/K again
    before the next sample. One of the cases
    `test_single_ended_displacement_within_three_cycles_is_received` passes
    at. Recovering from `dp`, D+'s falling edge anchors the sampler 20.8 ns
    late and its rising edge 20.8 ns early: consecutive anchors of a
    transition-every-bit packet sit 41.7 ns apart where the sampler has
    34.7 ns between one anchor and the next, the late-anchored cell is
    sampled after D+ has already risen, and the packet is not received.
    Zero displacement on the same packet is the positive control."""
    await _start_test(dut)
    scenario = scenarios.all_zeros_payload()
    data_bytes = scenarios.byte_stream_for_scenario(scenario)

    # Positive control: no displacement, this build receives the packet.
    rx, _tx = await _receive_from_split_pair(dut, scenario.states, ReceiverSkew())
    _assert_packet_received("recovery from dp, no displacement", rx, data_bytes)

    skew = _DISPLACEMENT_PATTERNS["D+ threshold below, D- early"](
        SKEW_TOLERANCE_CYCLES * CLK144_PERIOD_NS
    )
    rx, tx = await _receive_from_split_pair(dut, scenario.states, skew)
    _assert_displaced(tx, skew, "recovery from dp, D+ falling late and rising early")
    received = (bytes(rx.bytes) == data_bytes) and not rx.saw_error
    assert not received, (
        "negative control did not fail: recovery from dp received the packet "
        f"with the pair displaced {SKEW_TOLERANCE_CYCLES} cycles: {rx.bytes!r}"
    )
