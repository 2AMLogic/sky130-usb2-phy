"""RTL-only checks of the UTMI top's synchronizer depths (decision record #9).
The port-level suite shares its clock and reset setup with these checks.
"""

import cocotb
from cocotb.triggers import ClockCycles, NextTimeStep, ReadOnly, RisingEdge

from test_usb_utmi_top import _start_test


async def _measure_sync_depth(dut, port, internal, new_value):
    """Drive `port` to `new_value` immediately after a `clk_144` edge and
    return how many `clk_144` edges pass before `internal` follows.

    White-box on purpose: decision record #9 Decision 3 fixes the *depth*
    of these crossings (2 flops), and depth is not observable from the
    top's ports alone. A 1-flop mutation returns 1 here and a 3-flop
    mutation returns 3, so this doubles as the negative control on
    synchronizer depth."""
    await RisingEdge(dut.clk_144)
    await NextTimeStep()
    port.value = new_value
    edges = 0
    while True:
        await RisingEdge(dut.clk_144)
        await ReadOnly()
        edges += 1
        if int(internal.value) == new_value:
            await NextTimeStep()
            return edges
        await NextTimeStep()
        assert edges < 16, "synchronized value never followed its port"


@cocotb.test()
async def test_control_input_synchronizer_depth_is_two(dut):
    """Every 30 -> 144 MHz control crossing decision record #9 Decision 3's
    table lists is a **2-flop** synchronizer: the destination-domain value
    must not follow after one edge, and must follow after exactly two."""
    await _start_test(dut)

    for port, internal, new_value, name in (
        (dut.TermSelect, dut.term_select_144, 0, "TermSelect"),
        (dut.XcvrSelect, dut.xcvr_select_144, 0b10, "XcvrSelect"),
        (dut.SuspendM, dut.suspendm_144, 0, "SuspendM"),
        (dut.OpMode, dut.opmode_144, 0b10, "OpMode"),
    ):
        depth = await _measure_sync_depth(dut, port, internal, new_value)
        assert depth == 2, f"{name}: synchronizer depth {depth}, expected 2"

    # Restore the idle configuration for the tests that follow.
    dut.SuspendM.value = 1
    dut.TermSelect.value = 1
    dut.XcvrSelect.value = 0b01
    dut.OpMode.value = 0b00
    await ClockCycles(dut.clk_utmi, 4)


@cocotb.test()
async def test_txvalid_lags_dataout_by_the_skew_guard_flop(dut):
    """`TxValid` crosses through Decision 3's 2-flop synchronizer **plus**
    one destination-domain pipeline flop (`rtl/usb_utmi_top.v`'s skew
    guard), so `DataOut` -- which crosses through 2 flops -- is guaranteed
    settled in the 144 MHz domain before the serializer is ever told a byte
    is available. This pins that relationship: 3 edges for `TxValid`, 2 for
    `DataOut`."""
    clocks = await _start_test(dut)

    dut.DataOut.value = 0xA5
    depth_data = await _measure_sync_depth(dut, dut.TxValid, dut.txvalid_144, 1)
    assert depth_data == 3, (
        f"TxValid reached the serializer after {depth_data} edges, expected 3 "
        f"(2-flop synchronizer + 1 skew-guard flop)"
    )
    dut.TxValid.value = 0
    await ClockCycles(dut.clk_utmi, 4)

    await _start_test(dut, clocks=clocks)
    depth = await _measure_sync_depth(dut, dut.DataOut, dut.dataout_144, 0x5A)
    assert depth == 2, f"DataOut synchronizer depth {depth}, expected 2"
    dut.DataOut.value = 0
    await ClockCycles(dut.clk_utmi, 4)
