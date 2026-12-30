"""cocotb testbench for the RX async FIFO in `rtl/usb_rx_cdc.v` (issue #164).

Directed FIFO-full checks for the registered `full_q` flag that replaced the
combinational `wr_en -> wptr_*_next -> full -> wr_en` loop. The DUT is
`usb_rx_cdc` itself, so the write side can be driven back-to-back and the read
side stalled by stopping `clk_utmi` -- the full receive path never presents
that stimulus. Input to `klt functional-verification` (see
`request-usb-rx-cdc.json`), not a pytest module.

FIFO capacity is 8 entries (`FIFO_DEPTH_LOG2 = 3`, DR-0001 Decision 3). The
write side has no backpressure port, so bytes offered while full are dropped
by design; the property checked is that bytes already accepted are never
overwritten and that nothing past capacity is accepted.

`RxActive` against the last byte (issue #1086): the byte and the active level
cross into `clk_utmi` by different paths, so the level must not fall before
the byte has been popped. The boundary tests sweep the two clocks' phase and
the gap between the last write and the source level's fall, once with
ordinary write-pointer capture and once with the first synchronizer stage
holding its old value through its first eligible edge (a digital model of a
late capture), and score the bytes a link gated by `RxActive` receives.
They also bound how late the fall may be: one `clk_144` cycle for the hold,
or the time to drain the FIFO if that is longer, then the two level flops.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.handle import Force, Release
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

from monitors import LinkScoreboard

DEPTH = 8
CLK144_PS = 6944
CLK_UTMI_PS = 33333

_clk = {}


def start_clock(name, sig, period_ps):
    stop_clock(name)
    _clk[name] = cocotb.start_soon(
        Clock(sig, period_ps, unit="ps", period_high=period_ps // 2).start()
    )


def stop_clock(name):
    task = _clk.pop(name, None)
    if task is not None:
        task.cancel()


async def reset_dut(dut):
    start_clock("144", dut.clk_144, CLK144_PS)
    start_clock("utmi", dut.clk_utmi, CLK_UTMI_PS)
    dut.rx_byte_valid.value = 0
    dut.rx_byte.value = 0
    dut.rx_active_144.value = 0
    dut.rx_error_144.value = 0
    dut.line_state_144.value = 0
    dut.bus_reset_144.value = 0
    dut.suspend_144.value = 0
    dut.reset_async.value = 1
    await ClockCycles(dut.clk_144, 8)
    dut.reset_async.value = 0
    await ClockCycles(dut.clk_utmi, 8)


async def write_burst(dut, data):
    """One byte per clk_144 cycle, back to back, then deassert valid."""
    for b in data:
        dut.rx_byte.value = b
        dut.rx_byte_valid.value = 1
        await RisingEdge(dut.clk_144)
    dut.rx_byte_valid.value = 0
    await ClockCycles(dut.clk_144, 4)


async def drain(dut, cycles=40):
    """Run clk_utmi and collect every RxValid byte."""
    start_clock("utmi", dut.clk_utmi, CLK_UTMI_PS)
    got = []
    for _ in range(cycles):
        await RisingEdge(dut.clk_utmi)
        await Timer(1, unit="ns")
        if int(dut.RxValid.value):
            got.append(int(dut.DataIn.value))
    return got


@cocotb.test()
async def test_fill_to_capacity_no_overwrite(dut):
    """Back-to-back writes with the reader stalled: exactly the first DEPTH
    bytes survive, in order; later offers are dropped, not overwritten."""
    await reset_dut(dut)
    stop_clock("utmi")
    data = [0xA0 + i for i in range(DEPTH + 4)]
    await write_burst(dut, data)
    got = await drain(dut)
    assert got == data[:DEPTH], f"got {[hex(g) for g in got]}"


@cocotb.test()
async def test_reset_mid_fill_clears_full(dut):
    """Reset while full: full_q clears and a fresh burst is accepted."""
    await reset_dut(dut)
    stop_clock("utmi")
    await write_burst(dut, [0x11 + i for i in range(DEPTH + 2)])
    await reset_dut(dut)  # restarts both clocks, pulses reset_async
    stop_clock("utmi")
    fresh = [0xC0 + i for i in range(3)]
    await write_burst(dut, fresh)
    got = await drain(dut)
    assert got == fresh, f"got {[hex(g) for g in got]}"


@cocotb.test()
async def test_write_after_pop_from_full(dut):
    """After a full FIFO is drained, the write side accepts new bytes again
    (full_q clears one clk_144 cycle late, conservatively)."""
    await reset_dut(dut)
    stop_clock("utmi")
    await write_burst(dut, [0x20 + i for i in range(DEPTH + 1)])
    first = await drain(dut)
    assert first == [0x20 + i for i in range(DEPTH)]
    second_in = [0x80 + i for i in range(DEPTH)]
    stop_clock("utmi")
    await write_burst(dut, second_in)
    second = await drain(dut)
    assert second == second_in, f"got {[hex(g) for g in second]}"


# The boundary sweep's clocks keep the 144:30 ratio with round periods.
SWEEP_CLK144_PS = 1000
SWEEP_CLK_UTMI_PS = 4800
# First clk_utmi edge after a write edge, 96 offsets 50 ps apart, none on a
# clk_144 edge.
SWEEP_PHASES_PS = tuple(range(25, SWEEP_CLK_UTMI_PS, 50))
# clk_144 cycles from the last write to the source level's fall: from the
# same cycle, through the short end gaps of an EOP, to a FIFO long drained.
END_GAPS = (0, 1, 2, 4, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 40)
# The clk_144 edge of a trial's first write: a multiple of both periods, so a
# phase above is the offset from that write to the next clk_utmi edge.
FIRST_WRITE_CYCLE = 48
BYTE_SPACING_CYCLES = 96  # eight bit times at 12x
INTER_PACKET_CYCLES = 30  # from one packet's source fall to the next's rise


async def _start_after(name, sig, period_ps, delay_ps):
    """`start_clock`, `delay_ps` from now. The clock's own task replaces this
    one in `_clk`: cancelling a task that only awaits it would leave the
    clock running."""
    await Timer(delay_ps, unit="ps")
    del _clk[name]
    start_clock(name, sig, period_ps)


async def _delay_capture(dut):
    """Make the first write-pointer synchronizer stage hold its old value
    through the first clk_utmi edge after each change of the pointer."""
    old = 0
    while True:
        await dut.wptr_gray.value_change
        await Timer(1, unit="ps")
        dut.wptr_gray_rs1.value = Force(old)
        old = int(dut.wptr_gray.value)
        await RisingEdge(dut.clk_utmi)
        await Timer(1, unit="ps")
        dut.wptr_gray_rs1.value = Release()


async def _run_trial(dut, packets, end_gap, phase_ps, delayed):
    """Drive `packets` (lists of bytes), dropping the source active level
    `end_gap` clk_144 edges after each packet's last write, and return the
    link-side scoreboard. Each `RxActive` fall is checked against the latest
    time the crossing allows."""
    stop_clock("144")
    stop_clock("utmi")
    dut.clk_144.value = 0
    dut.clk_utmi.value = 0
    for sig in (dut.rx_byte_valid, dut.rx_byte, dut.rx_active_144,
                dut.rx_error_144, dut.line_state_144, dut.bus_reset_144,
                dut.suspend_144):
        sig.value = 0
    dut.reset_async.value = 1
    await Timer(10, unit="ns")
    dut.reset_async.value = 0
    start_clock("144", dut.clk_144, SWEEP_CLK144_PS)
    _clk["utmi"] = cocotb.start_soon(
        _start_after("utmi", dut.clk_utmi, SWEEP_CLK_UTMI_PS, phase_ps))
    capture = cocotb.start_soon(_delay_capture(dut)) if delayed else None
    link = LinkScoreboard(dut)
    link.start()

    falls = []  # (time of each RxActive fall, latest allowed), ps

    async def watch_falls():
        while True:
            await FallingEdge(dut.RxActive)
            falls.append(get_sim_time(units="ps"))

    watcher = cocotb.start_soon(watch_falls())
    bounds = []
    cycle = -1  # the next rising edge is number 0

    async def to_edge(n):
        """Return 1 ps after rising edge `n`: what is written now is what a
        register clocked by that edge would drive."""
        nonlocal cycle
        assert n > cycle
        while cycle < n:
            await RisingEdge(dut.clk_144)
            cycle += 1
        await Timer(1, unit="ps")

    write = FIRST_WRITE_CYCLE
    for data in packets:
        await to_edge(write - 40)
        dut.rx_active_144.value = 1
        for i, byte in enumerate(data):
            at = write + i * BYTE_SPACING_CYCLES
            await to_edge(at - 1)
            dut.rx_byte.value = byte
            dut.rx_byte_valid.value = 1
            if end_gap == 0 and i == len(data) - 1:
                # The fall in the cycle the write is taken.
                dut.rx_active_144.value = 0
            await to_edge(at)
            dut.rx_byte_valid.value = 0
        # The last write was at edge `at`, 1 ps ago; the fall is `end_gap`
        # edges after it. Drain: the pop, then two flops back and the hold.
        t_write = get_sim_time(units="ps") - 1
        drain = (4 if delayed else 3) * SWEEP_CLK_UTMI_PS + 3 * SWEEP_CLK144_PS
        bounds.append(t_write + max((end_gap + 1) * SWEEP_CLK144_PS, drain)
                      + 2 * SWEEP_CLK_UTMI_PS)
        fall = write + (len(data) - 1) * BYTE_SPACING_CYCLES + end_gap
        if end_gap:
            await to_edge(fall)
            dut.rx_active_144.value = 0
        write = fall + INTER_PACKET_CYCLES + 40
    await to_edge(fall + 60)
    link.stop()
    watcher.cancel()
    late = [(f, b) for f, b in zip(falls, bounds) if f > b]
    assert not late, f"end gap {end_gap}, phase {phase_ps}: RxActive fell late {late}"
    if capture is not None:
        capture.cancel()
        dut.wptr_gray_rs1.value = Release()
    return link


async def _sweep(dut, packets, end_gaps, delayed):
    failures = []
    for end_gap in end_gaps:
        for phase_ps in SWEEP_PHASES_PS:
            link = await _run_trial(dut, packets, end_gap, phase_ps, delayed)
            failure = link.failure(packets)
            if failure:
                failures.append((end_gap, phase_ps, failure))
    by_gap = {g: sum(1 for f in failures if f[0] == g) for g in end_gaps}
    assert not failures, (
        f"{len(failures)} of {len(end_gaps) * len(SWEEP_PHASES_PS)} trials failed "
        f"(by end gap: {by_gap}); first: {failures[0]}"
    )


@cocotb.test()
async def test_last_byte_inside_rxactive_ordinary_capture(dut):
    """Every end gap at every phase: the link receives the byte."""
    await _sweep(dut, [[0xA5]], END_GAPS, delayed=False)


@cocotb.test()
async def test_last_byte_inside_rxactive_delayed_capture(dut):
    """The same with the write pointer captured one clk_utmi edge late."""
    await _sweep(dut, [[0xA5]], END_GAPS, delayed=True)


@cocotb.test()
async def test_two_multi_byte_packets_keep_two_intervals(dut):
    """Two packets in succession: every byte, in order, each packet in its
    own `RxActive` interval, with ordinary and delayed capture."""
    packets = [[0x11, 0x22, 0x33], [0x44, 0x55]]
    for delayed in (False, True):
        await _sweep(dut, packets, (0, 9, 14, 40), delayed)


async def _late_capture(dut, source, first_stage):
    """Make `first_stage` hold `source`'s old value through the first clk_utmi
    edge after each change: one of the two status synchronizers, one edge
    later than the other."""
    old = 0
    while True:
        await source.value_change
        await Timer(1, unit="ps")
        first_stage.value = Force(old)
        old = int(source.value)
        await RisingEdge(dut.clk_utmi)
        await Timer(1, unit="ps")
        first_stage.value = Release()


@cocotb.test()
async def test_packet_status_is_coherent_under_synchronizer_skew(dut):
    """An aborted packet, then a clean one, with the source levels changing
    together as the framer drives them. Whichever status synchronizer is one
    edge late, the link sees `RxError` while `RxActive` is still high for the
    aborted packet, and never during the clean one."""
    for late in (None, "error", "active"):
        for phase_ps in SWEEP_PHASES_PS:
            stop_clock("144")
            stop_clock("utmi")
            dut.clk_144.value = 0
            dut.clk_utmi.value = 0
            for sig in (dut.rx_byte_valid, dut.rx_byte, dut.rx_active_144,
                        dut.rx_error_144, dut.line_state_144, dut.bus_reset_144,
                        dut.suspend_144):
                sig.value = 0
            dut.reset_async.value = 1
            await Timer(10, unit="ns")
            dut.reset_async.value = 0
            start_clock("144", dut.clk_144, SWEEP_CLK144_PS)
            _clk["utmi"] = cocotb.start_soon(
                _start_after("utmi", dut.clk_utmi, SWEEP_CLK_UTMI_PS, phase_ps))
            skew = None
            if late == "error":
                skew = cocotb.start_soon(_late_capture(
                    dut, dut.rxerror_held_144, dut.rxerror_s1))
            elif late == "active":
                skew = cocotb.start_soon(_late_capture(
                    dut, dut.rxactive_hold_144, dut.rxactive_s1))

            samples = []  # (RxActive, RxError) at each clk_utmi edge

            async def watch():
                while True:
                    await RisingEdge(dut.clk_utmi)
                    await ReadOnly()
                    samples.append((int(dut.RxActive.value), int(dut.RxError.value)))

            watcher = cocotb.start_soon(watch())

            async def source(active, error, hold_cycles):
                await RisingEdge(dut.clk_144)
                await Timer(1, unit="ps")
                dut.rx_active_144.value = active
                dut.rx_error_144.value = error
                await ClockCycles(dut.clk_144, hold_cycles)

            await ClockCycles(dut.clk_144, 40)
            await source(1, 0, 60)
            await source(0, 1, INTER_PACKET_CYCLES)  # abort
            aborted = len(samples)
            await source(1, 0, 60)  # next SOP clears the sticky error
            await source(0, 0, 40)
            watcher.cancel()
            if skew is not None:
                skew.cancel()
                dut.rxerror_s1.value = Release()
                dut.rxactive_s1.value = Release()

            what = f"late {late}, phase {phase_ps} ps: {samples}"
            first = samples[:aborted]
            fall = next(i for i in range(1, len(first))
                        if first[i - 1][0] and not first[i][0])
            assert first[fall - 1][1], f"RxActive fell ahead of RxError; {what}"
            clean = [s for s in samples[aborted:] if s[0]]
            assert clean, f"the clean packet never raised RxActive; {what}"
            assert not any(s[1] for s in clean), f"stale RxError; {what}"
