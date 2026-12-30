"""Shared cocotb helpers for monitoring UTMI, driving RX packets,
and capturing TX line states.

Deliberately a sibling of the `test_*.py` files, not part of the `usbfs`
package: `usbfs/__init__.py` documents that cocotb-importing code is not
imported there, and these helpers need `cocotb`.
"""

from contextlib import ExitStack
from operator import index

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge
from cocotb.utils import get_sim_time

from usbfs.linestate import from_dpdm
from usbfs.scenarios import FS_MAX_ISOCHRONOUS_PACKET_SIZE
from usbfs.transceiver import IdealTransceiver


class Monitor:
    """Background sampler. Subclasses implement `async def _run(self)`."""

    def __init__(self, dut):
        self.dut = dut
        self._task = None

    def start(self):
        self._task = cocotb.start_soon(self._run())

    def stop(self):
        if self._task is not None:
            self._task.cancel()
            self._task = None


class RxMonitor(Monitor):
    """Samples RxValid/DataIn/RxActive/RxError once per clk_utmi edge (the
    rate at which the UTMI-domain outputs can change)."""

    def __init__(self, dut):
        super().__init__(dut)
        self.bytes = []
        self.saw_error = False
        self.active_trace = []  # one bool per clk_utmi edge
        # Sim time (ns) of each active_trace sample, parallel to it, so a
        # test can reason about *when* RxActive changed relative to the
        # driven stimulus rather than only about the trace's own shape
        # (issue #441: the EOP-boundary check needs an independent time
        # reference; the trace alone cannot provide one).
        self.sample_times_ns = []

    @property
    def saw_active(self):
        return any(self.active_trace)

    async def _run(self):
        while True:
            await RisingEdge(self.dut.clk_utmi)
            await ReadOnly()
            if self.dut.RxValid.value:
                self.bytes.append(int(self.dut.DataIn.value))
            if self.dut.RxError.value:
                self.saw_error = True
            self.active_trace.append(bool(self.dut.RxActive.value))
            self.sample_times_ns.append(get_sim_time(units="ns"))


class LinkScoreboard(Monitor):
    """What a link controller that delimits packets by `RxActive` receives.

    Samples on the falling clk_utmi edge: the registered outputs the link
    takes on the next rising edge."""

    def __init__(self, dut):
        super().__init__(dut)
        self.intervals = []  # the bytes taken in each `RxActive` interval
        self.outside = []  # bytes offered with `RxActive` low
        self.saw_error = False
        self.active = False

    async def _run(self):
        while True:
            await FallingEdge(self.dut.clk_utmi)
            active = bool(self.dut.RxActive.value)
            if active and not self.active:
                self.intervals.append([])
            self.active = active
            if self.dut.RxError.value:
                self.saw_error = True
            if self.dut.RxValid.value:
                byte = int(self.dut.DataIn.value)
                (self.intervals[-1] if active else self.outside).append(byte)

    def failure(self, packets):
        """None when the link received exactly `packets`, one interval each,
        with no error and `RxActive` low at the end."""
        if self.outside:
            return f"bytes {[hex(b) for b in self.outside]} offered with RxActive low"
        if self.intervals != [list(p) for p in packets]:
            return f"RxActive intervals carried {self.intervals}, not {packets}"
        if self.saw_error:
            return "RxError asserted"
        if self.active:
            return "RxActive never returned low"
        return None


async def drive_and_receive(
    dut, states, timing=None, idle_bit_times=4, settle_utmi_cycles=40, extra_monitors=(),
    transceiver=None,
):
    """Drive one packet between idle intervals and return the stopped RX monitor.

    `transceiver` replaces the default `IdealTransceiver` on `dut.dp`/`dut.dm`
    (which also drives `dut.rxd` as an ideal copy of `dp` when the DUT has
    that port): pass a `SplitReceiverTransceiver` to displace the
    single-ended pair against the differential receiver's output."""
    if transceiver is None:
        transceiver = IdealTransceiver(dut.dp, dut.dm, drive_rxd=getattr(dut, "rxd", None),
                                       timing=timing)
    tx = transceiver
    rx = RxMonitor(dut)
    with ExitStack() as cleanup:
        for monitor in (rx, *extra_monitors):
            monitor.start()
            cleanup.callback(monitor.stop)

        await tx.drive_idle(idle_bit_times)
        await tx.drive_states(states)
        await tx.drive_idle(idle_bit_times)
        await ClockCycles(dut.clk_utmi, settle_utmi_cycles)
    return rx


# ---------------------------------------------------------------------------
# Bounded TX line-state capture (issue #475), shared by test_usb_tx.py and
# test_usb_utmi_top.py.
# ---------------------------------------------------------------------------

# 144 MHz oversampling clock / 12 = 12 Mbps FS bit rate (decision record
# #9, Decision 6) -- the divide `rtl/usb_tx_serializer.v` implements, and
# hence the bit-time length in `clock` cycles of every suite that drives
# that serializer.
FS_BIT_PERIOD_CYCLES = 12

# Worst-case length, in bit times, of the longest packet the reference
# model defines: the 1023-byte FS isochronous maximum payload
# (`usbfs.scenarios.FS_MAX_ISOCHRONOUS_PACKET_SIZE`, USB 2.0's largest
# single FS transaction). PID (8) + payload (8*N) + CRC16 (16) raw field
# bits, plus one forced stuff bit per 6 raw bits (the all-ones maximum
# stuffing density), plus SYNC (8, never stuffed) and EOP (2x SE0 + J).
_MAX_PACKET_RAW_BITS = 8 + 8 * FS_MAX_ISOCHRONOUS_PACKET_SIZE + 16
_MAX_PACKET_BIT_TIMES = (
    8 + _MAX_PACKET_RAW_BITS + _MAX_PACKET_RAW_BITS // 6 + 3
)

# Default bound for both capture waits, in clock cycles of the `clock`
# passed to `collect_tx_line_states()`: the longest packet's worst-case
# duration with 2x headroom, so a passing capture never trips it while a
# driver stuck either way fails in bounded time with a readable
# assertion instead of hanging the regression (issue #475).
DEFAULT_CAPTURE_LIMIT_CYCLES = 2 * _MAX_PACKET_BIT_TIMES * FS_BIT_PERIOD_CYCLES


async def collect_tx_line_states(
    dut,
    clock,
    bit_period_cycles=FS_BIT_PERIOD_CYCLES,
    max_assert_wait_cycles=DEFAULT_CAPTURE_LIMIT_CYCLES,
    max_release_wait_cycles=DEFAULT_CAPTURE_LIMIT_CYCLES,
):
    """Sample `tx_dp`/`tx_dn` once per bit time, from the bit time `tx_oe`
    first asserts (SYNC bit 0) through the bit time before it releases
    (the EOP J bit time) -- exactly the `SYNC + body + EOP` sequence
    `usbfs.packets.build()` returns.

    The one capture loop both TX-side suites use (issue #475): pass the
    clock of the domain the serializer runs in explicitly -- `dut.clk` in
    `test_usb_tx.py`, `dut.clk_144` in `test_usb_utmi_top.py`. Check
    `tx_oe` after each rising edge settles, including the final allowed
    edge of each wait. Sample the pads on assertion and every
    `bit_period_cycles` driven cycles thereafter.

    Read-only: never writes a signal, so it is always safe to leave this
    coroutine parked in the ReadOnly phase between samples (and it
    returns the caller parked in one -- a caller that then needs to write
    a signal must `NextTimeStep()` first).

    Both waits are bounded in `clock` cycles (the units are in the
    parameter names) so a broken DUT reports a diagnostic naming *which*
    wait expired instead of hanging the simulator: `tx_oe` never
    asserting trips the assert-wait message, `tx_oe` never releasing
    trips the release-wait message.
    """
    bit_period_cycles = index(bit_period_cycles)
    if bit_period_cycles <= 0:
        raise ValueError("bit_period_cycles must be positive")

    waited = 0
    while not int(dut.tx_oe.value):
        assert waited < max_assert_wait_cycles, (
            f"tx_oe never asserted within {max_assert_wait_cycles} "
            f"clock cycles"
        )
        await RisingEdge(clock)
        await ReadOnly()
        waited += 1

    states = []
    driven = 0
    while int(dut.tx_oe.value):
        assert driven < max_release_wait_cycles, (
            f"tx_oe never released within {max_release_wait_cycles} clock "
            f"cycles ({len(states)} line states sampled)"
        )
        if driven % bit_period_cycles == 0:
            states.append(from_dpdm(dut.tx_dp.value, dut.tx_dn.value))
        await RisingEdge(clock)
        await ReadOnly()
        driven += 1
    return states
