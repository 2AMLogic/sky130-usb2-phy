"""cocotb testbench for the last received byte against `RxActive` through the
whole receive path (issue #1086). Input to `klt functional-verification` (see
`request-usb-rx-eop-boundary.json`), not a pytest module.

One ACK handshake, J idle, SYNC, PID and then EOP with the shortest SE0 a
receiver must take as one (82 ns, USB 2.0 TFEOPR) or the nominal two bit
times, `rxd` holding its last data level through the SE0. A link that delimits
packets by `RxActive` must receive the PID. The sweep steps the phase of both
clocks against the packet, with ordinary write-pointer capture and with the
first synchronizer stage holding its old value through its first eligible
edge (a digital model of a late capture; `test_usb_rx_cdc.py` sweeps the
crossing on its own).

Each sweep also measures how long after the line's SE0->J transition
`RxActive` falls, and logs the range.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.handle import Force, Release
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

from monitors import LinkScoreboard
from usbfs import packets
from usbfs.linestate import LineState, to_dpdm

CLK144_PS = 6944
CLK_UTMI_PS = 33332
BIT_PS = 83333
SHORT_SE0_PS = 82000
NOMINAL_SE0_PS = 2 * BIT_PS
RESET_RELEASE_PS = 200001
SYNC_START_PS = 700001
ACK_PID = 0xD2

# First rising edge of (clk_144, clk_utmi): 8 x 16 offsets across one period of
# each, and the one schedule issue #1086 gives as a failing witness.
PHASES = tuple(
    (1 + i * CLK144_PS // 8, 1001 + j * CLK_UTMI_PS // 16)
    for i in range(8) for j in range(16)
) + ((3571, 35551),)

# Latest `RxActive` may fall after the SE0->J transition:
#   - the framer drops `rx_active` within 3 clk_144 cycles (two input
#     flops, one register) and the CDC's hold takes one more, unless the
#     FIFO is still undrained;
#   - an undrained FIFO holds it instead: the last byte was written before the
#     SE0, at least the SE0's duration before the J, and is popped within 3 clk_utmi
#     periods (4 with late capture), then 3 clk_144 cycles bring the read
#     pointer back and drop the hold;
#   - the level synchronizer then takes up to 2 clk_utmi periods.
def _fall_bound_ps(se0_ps, delayed):
    framer = 4 * CLK144_PS
    drain = (4 if delayed else 3) * CLK_UTMI_PS + 3 * CLK144_PS - se0_ps
    return max(framer, drain) + 2 * CLK_UTMI_PS


async def _clock(sig, period_ps, first_edge_ps):
    sig.value = 0
    await Timer(first_edge_ps, unit="ps")
    while True:
        sig.value = 1
        await Timer(period_ps // 2, unit="ps")
        sig.value = 0
        await Timer(period_ps - period_ps // 2, unit="ps")


async def _delay_capture(dut):
    cdc = dut.u_rx_cdc
    old = 0
    while True:
        await cdc.wptr_gray.value_change
        await Timer(1, unit="ps")
        cdc.wptr_gray_rs1.value = Force(old)
        old = int(cdc.wptr_gray.value)
        await RisingEdge(dut.clk_utmi)
        await Timer(1, unit="ps")
        cdc.wptr_gray_rs1.value = Release()


def _line(dut, state, rxd=None):
    dp, dm = to_dpdm(state)
    dut.dp.value = dp
    dut.dm.value = dm
    dut.rxd.value = dp if rxd is None else rxd


async def _trial(dut, first144_ps, first_utmi_ps, se0_ps, delayed):
    """One ACK. Returns the scoreboard and the SE0->J to `RxActive` fall time."""
    dut.Reset.value = 0
    _line(dut, LineState.J)
    await Timer(1, unit="ps")
    dut.Reset.value = 1
    tasks = [
        cocotb.start_soon(_clock(dut.clk_144, CLK144_PS, first144_ps)),
        cocotb.start_soon(_clock(dut.clk_utmi, CLK_UTMI_PS, first_utmi_ps)),
    ]
    if delayed:
        tasks.append(cocotb.start_soon(_delay_capture(dut)))
    await Timer(RESET_RELEASE_PS - 1, unit="ps")
    dut.Reset.value = 0
    link = LinkScoreboard(dut)
    link.start()

    async def watch_fall():
        await FallingEdge(dut.RxActive)
        return get_sim_time(units="ps")

    fall = cocotb.start_soon(watch_fall())
    await Timer(SYNC_START_PS - RESET_RELEASE_PS, unit="ps")
    states = packets.build("ACK")[:-len(packets.EOP_STATES)]
    for state in states:
        _line(dut, state)
        await Timer(BIT_PS, unit="ps")
    _line(dut, LineState.SE0, rxd=to_dpdm(states[-1])[0])
    await Timer(se0_ps, unit="ps")
    _line(dut, LineState.J)
    t_j = get_sim_time(units="ps")
    await Timer(8 * BIT_PS, unit="ps")
    link.stop()
    latency = (fall.result() - t_j) if fall.done() else None
    fall.cancel()
    for task in tasks:
        task.cancel()
    if delayed:
        dut.u_rx_cdc.wptr_gray_rs1.value = Release()
    return link, latency


async def _sweep(dut, se0_ps, delayed):
    failures = []
    latencies = []
    for first144_ps, first_utmi_ps in PHASES:
        link, latency = await _trial(dut, first144_ps, first_utmi_ps, se0_ps, delayed)
        failure = link.failure([[ACK_PID]])
        if failure:
            failures.append((first144_ps, first_utmi_ps, failure))
        else:
            latencies.append(latency)
    assert not failures, (
        f"{len(failures)} of {len(PHASES)} phases failed; first: {failures[0]}"
    )
    lo, hi = min(latencies) / 1000, max(latencies) / 1000
    dut._log.info(f"SE0 {se0_ps / 1000} ns, delayed capture {delayed}: "
                  f"RxActive falls {lo:.3f} to {hi:.3f} ns after SE0->J")
    assert min(latencies) > 0, f"RxActive fell before the SE0->J transition: {lo} ns"
    assert max(latencies) <= _fall_bound_ps(se0_ps, delayed), (
        f"RxActive fell {hi} ns after SE0->J, over {_fall_bound_ps(se0_ps, delayed) / 1000} ns"
    )


@cocotb.test()
async def test_ack_shortest_eop_ordinary_capture(dut):
    await _sweep(dut, SHORT_SE0_PS, delayed=False)


@cocotb.test()
async def test_ack_shortest_eop_delayed_capture(dut):
    await _sweep(dut, SHORT_SE0_PS, delayed=True)


@cocotb.test()
async def test_ack_nominal_eop_ordinary_capture(dut):
    """The FIFO has drained by the EOP: the hold costs one clk_144 cycle."""
    await _sweep(dut, NOMINAL_SE0_PS, delayed=False)


@cocotb.test()
async def test_ack_nominal_eop_delayed_capture(dut):
    await _sweep(dut, NOMINAL_SE0_PS, delayed=True)
