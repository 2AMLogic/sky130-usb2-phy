"""The receive framer's missing-EOP watchdog (issue #1004): a packet that
never ends is abandoned `MAX_PACKET_CYCLES` clk_144 cycles after SYNC, with
`RxActive` low and `RxError` set (decision record 0001, the `RxError` row of
the port table). A line that keeps toggling has no other way out: one stuck
at a level ends on a bit-stuff violation instead.

The abort is also one of the two that hold the SYNC search (issue #1020):
no EOP ever comes here, so only the idle after the stream releases it. The
bit-stuff abort, which does see an EOP, is `test_usb_rx.py`'s.

Two builds of `rtl/usb_rx_path.v`, each request naming the tests it runs:

* `verification/request-usb-rx-watchdog.json` sets `MAX_PACKET_CYCLES` to
  2000 to keep the run short, and runs the timeout and the packet that ends
  just before the limit.
* `verification/request-usb-rx-watchdog-long.json` leaves the default,
  200 000, longer than the run, and drives the same endless stream: the
  negative control that shows the timeout is the watchdog's.

The default against the longest legal full-speed packet: 1023 data bytes,
PID and CRC16 are 8208 bits, at most 9576 once stuffed (a stuffed bit after
every six), and EOP's SE0 adds 2 bit times: 9578 bit times, 114 936 clk_144
cycles at 12 per bit, and 115 511 with the host slow and the device fast by
0.25 % each. The default is 1.7 times that. The negative control asserts it.

Input to `klt functional-verification`, not a pytest module; the helpers
come from `test_usb_rx`, imported for them alone.
"""

import cocotb
from cocotb.triggers import ClockCycles
from cocotb.utils import get_sim_time

from monitors import drive_and_receive
from test_usb_rx import (
    CLK144_PERIOD_NS_NOMINAL,
    _packet_failure,
    _PacketRxMonitor,
    _rxactive_intervals,
    _SampleMonitor,
    eop_deassert_latency_max_ns,
    start_test,
)
from usbfs import packets, scenarios
from usbfs.packets import EOP_STATES
from usbfs.timing import MAX_FREQ_OFFSET_PPM
from usbfs.transceiver import IdealTransceiver

# clk_144 cycles per bit on the 12x schedule.
_CYCLES_PER_BIT = 12
_SYNC_BITS = 8

# The endless stream: SYNC, then this many zeros (the line toggles every bit,
# nothing is stuffed, and SYNC's closing K K never recurs) and no EOP. 300
# bit times are 3600 cycles, well past the short limit.
_ENDLESS_ZERO_BITS = 300

# Idle J between the abandoned stream and the next packet, in bit times:
# the stream ends with no EOP, so the SYNC search is released by idle alone,
# and this is four bit times more than the sixteen that release it.
_RECOVERY_IDLE_BIT_TIMES = 20

# The longest FS packet as line bit times after SYNC (module docstring):
# PID, 1023 bytes and CRC16, fully stuffed, then EOP's SE0.
_RAW_BITS_MAX = 8 + 8 * scenarios.FS_MAX_ISOCHRONOUS_PACKET_SIZE + 16
_LONGEST_PACKET_CYCLES = (
    (_RAW_BITS_MAX + _RAW_BITS_MAX // 6 + 2)
    * _CYCLES_PER_BIT
    * (1 + 2 * MAX_FREQ_OFFSET_PPM / 1_000_000)
)


async def _drive_endless_stream(dut, tx):
    """Drive SYNC and the zeros with no EOP, leaving the line at the last
    bit. Returns the times SYNC's last bit starts and ends and the time the
    stream ends."""
    stream = packets.wrap_stuffed([0] * _ENDLESS_ZERO_BITS)[:-len(EOP_STATES)]
    body = stream[_SYNC_BITS - 1:]
    assert len(stream) == _SYNC_BITS + _ENDLESS_ZERO_BITS
    assert all(a != b for a, b in zip(body, body[1:])), "the body must toggle every bit"

    await tx.drive_states(stream[:_SYNC_BITS - 1])
    t_last_sync_bit = get_sim_time(units="ns")
    await tx.drive_states(stream[_SYNC_BITS - 1:_SYNC_BITS])
    t_sync_end = get_sim_time(units="ns")
    await tx.drive_states(stream[_SYNC_BITS:])
    return t_last_sync_bit, t_sync_end, get_sim_time(units="ns")


@cocotb.test()
async def test_missing_eop_times_out_and_the_next_packet_is_received(dut):
    """`RxActive` falls with `RxError` while the stream is still toggling,
    one limit after SYNC; the bytes up to there are the stream's and none
    follows; the next packet, with no reset in between, is received
    byte-exact with `RxError` clear.

    Across the stream and the idle after it `RxActive` rises once and falls
    once (issue #1020). The stream is abandoned with no EOP ever coming, so
    the SYNC search is held from the watchdog to sixteen bit times of the
    idle that follows the stream; it must not lock on the stream's zeros
    closed by the first '1' of that idle, as it did before the hold and
    raised a second, byte-less packet that ended in `RxError`."""
    await start_test(dut)
    limit = int(dut.MAX_PACKET_CYCLES.value)
    tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd)
    mon = _SampleMonitor(dut)
    mon.start()
    await tx.drive_idle(4)
    t_last_sync_bit, t_sync_end, t_stream_end = await _drive_endless_stream(dut, tx)
    await tx.drive_idle(_RECOVERY_IDLE_BIT_TIMES)
    mon.stop()

    active = [s[1] for s in mon.samples]
    assert any(active), "RxActive never asserted: SYNC was not locked"
    rise = active.index(True)
    assert False in active[rise:], "RxActive never fell: the watchdog did not fire"
    fall = active.index(False, rise)
    t_fall = mon.samples[fall][0]
    # The only rise is SYNC's and the only fall the watchdog's: across the
    # rest of the stream and the whole idle after it, to the end of the
    # recording, RxActive stays low.
    assert not any(active[fall:]), (
        f"RxActive rose again at {mon.samples[fall + active[fall:].index(True)][0]:.1f} ns, "
        f"after the watchdog abandoned the stream"
    )

    # The framer locks SYNC no earlier than the start of its last bit and no
    # later than that bit's end plus the path's latency, counts `limit`
    # cycles, and the fall then crosses to clk_utmi as an EOP's does.
    limit_ns = limit * round(CLK144_PERIOD_NS_NOMINAL * 1000) / 1000
    window_lo = t_last_sync_bit + limit_ns
    window_hi = t_sync_end + limit_ns + eop_deassert_latency_max_ns()
    assert window_hi < t_stream_end, "the stream is too short to outlast this limit"
    assert window_lo <= t_fall <= window_hi, (
        f"RxActive fell at {t_fall:.1f} ns, outside [{window_lo:.1f}, {window_hi:.1f}] ns"
    )

    # RxError leads the fall: up while RxActive is still high (DR-0001
    # Decision 4), for no more than the crossing's lead, and not before.
    errors = [s[2] for s in mon.samples[rise:fall]]
    lead = len(errors) - errors.index(True) if True in errors else 0
    assert 1 <= lead <= 3 and all(errors[len(errors) - lead:]), (
        f"RxError led the timeout's fall by {lead} samples, expected 1 to 3"
    )
    toggling = [s for s in mon.samples[fall:] if s[0] <= t_stream_end]
    assert toggling and all(s[2] for s in toggling), "RxError not held after the timeout"
    assert not any(s[1] for s in toggling), "RxActive rose again while the stream toggled"

    before = bytes(s[3] for s in mon.samples[:fall] if s[3] is not None)
    expected = bytes(limit // _CYCLES_PER_BIT // 8)  # the whole bytes of zeros
    assert before == expected, f"got {before!r} before the timeout, expected {expected!r}"
    # Through the rest of the stream and the idle after it.
    after = [s[3] for s in mon.samples[fall:] if s[3] is not None]
    assert not after, f"bytes {after} delivered after RxActive fell"

    scenario = scenarios.all_zeros_payload()
    clean = await drive_and_receive_packet(dut, scenario)
    failure = _packet_failure(clean, scenarios.byte_stream_for_scenario(scenario))
    assert failure is None, f"the packet after the timeout: {failure}"
    assert _rxactive_intervals(clean) == 1


async def drive_and_receive_packet(dut, scenario):
    """One packet between idles, `RxError` counted from its own `RxActive`
    on: the framer holds the previous packet's until SYNC locks."""
    tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd)
    mon = _PacketRxMonitor(dut)
    mon.start()
    await tx.drive_idle(4)
    await tx.drive_states(scenario.states)
    await tx.drive_idle(4)
    await ClockCycles(dut.clk_utmi, 30)
    mon.stop()
    return mon


def _line_cycles(scenario):
    """clk_144 cycles from the end of SYNC to the end of EOP's SE0, about
    what the watchdog has counted when the EOP ends the packet."""
    return (len(scenario.states) - _SYNC_BITS - 1) * _CYCLES_PER_BIT


@cocotb.test()
async def test_packet_ending_just_before_the_limit_has_no_rxerror(dut):
    """Negative control: the longest all-zeros data packet that fits under
    the limit, within ten bit times of it, is received like any other."""
    await start_test(dut)
    limit = int(dut.MAX_PACKET_CYCLES.value)
    n_bytes = 0
    while _line_cycles(scenarios.all_zeros_payload(n_bytes + 1)) < limit:
        n_bytes += 1
    scenario = scenarios.all_zeros_payload(n_bytes)
    margin = limit - _line_cycles(scenario)
    assert 0 < margin <= 10 * _CYCLES_PER_BIT, f"{margin} cycles under the limit is not close"

    mon = await drive_and_receive(dut, scenario.states)
    failure = _packet_failure(mon, scenarios.byte_stream_for_scenario(scenario))
    assert failure is None, f"{n_bytes} bytes, {margin} cycles under the limit: {failure}"
    assert _rxactive_intervals(mon) == 1


@cocotb.test()
async def test_endless_stream_stays_active_under_a_longer_limit(dut):
    """Negative control: the same endless stream, under a limit longer than
    the run, leaves `RxActive` high with no `RxError` for as long as it
    toggles. The limit here is the default, which must also clear the longest
    legal FS packet."""
    await start_test(dut)
    limit = int(dut.MAX_PACKET_CYCLES.value)
    assert limit > _LONGEST_PACKET_CYCLES, (
        f"MAX_PACKET_CYCLES = {limit} would cut a legal packet of "
        f"{_LONGEST_PACKET_CYCLES:.0f} cycles"
    )
    assert limit > (_SYNC_BITS + _ENDLESS_ZERO_BITS) * _CYCLES_PER_BIT

    tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd)
    mon = _SampleMonitor(dut)
    mon.start()
    await tx.drive_idle(4)
    await _drive_endless_stream(dut, tx)
    mon.stop()

    active = [s[1] for s in mon.samples]
    assert any(active), "RxActive never asserted: SYNC was not locked"
    assert all(active[active.index(True):]), "RxActive fell under the longer limit"
    assert not any(s[2] for s in mon.samples), "RxError under the longer limit"
    received = bytes(s[3] for s in mon.samples if s[3] is not None)
    # The last byte may still be crossing to clk_utmi when the stream ends.
    whole = _ENDLESS_ZERO_BITS // 8
    assert received in (bytes(whole - 1), bytes(whole)), f"got {received!r}"
