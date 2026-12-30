"""cocotb testbench for the FS receive datapath (issue #13):
`rtl/usb_bit_sync.v` .. `rtl/usb_rx_cdc.v`, wired together in
`rtl/usb_rx_path.v`. Drives `usbfs.transceiver.IdealTransceiver` /
`usbfs.scenarios` stimulus onto the DUT's `rxd`/`dp`/`dm` pads (`rxd`, the
differential receiver's output, as an ideal copy of `dp`: the receive path
recovers data from it since issue #866) and checks the UTMI-side output (`RxValid`/`DataIn`/`RxActive`/`RxError`/`LineState`),
including the frequency-offset sweep this issue exists to exercise --
"the frequency-offset tests are the point of this issue."

Like `test_utmi_stub.py`, this file is *input* to
`klt functional-verification` (see `request-usb-rx.json`), not a pytest
module.

---------------------------------------------------------------------
Expected byte stream
---------------------------------------------------------------------
`DataIn` delivers PID + type-specific fields + CRC (SYNC is consumed by
SOP lock and never delivered; EOP is not part of the bit-stuffed stream
at all -- see `rtl/usb_rx_framer.v`'s header). The expected sequence is
`usbfs.scenarios.byte_stream_for_scenario(scenario)` -- the one shared,
independently verified reference the scenario builders themselves come
from, not a local re-derivation (issue #386). `RxMonitor` collects
`list[int]` (`monitors.py`) while the helper returns `bytes`, so every
comparison converts the monitor side: `bytes(mon.bytes) == ...`.

---------------------------------------------------------------------
Combined host+device frequency offset
---------------------------------------------------------------------
`usbfs.timing.TimingConfig.freq_offset_ppm` is capped at +/-2500 ppm per
instance (the USB FS reference-clock tolerance, USB 2.0 section 7.1.11) --
it cannot itself represent the +/-0.5% *combined* host+device acceptance
criterion. This suite models the two offset sources separately, per the
issue's Test Plan guidance: a host-side offset via `TimingConfig` (how
fast/slow the driven bit stream arrives) and a *device*-side offset by
directly scaling the DUT's own `clk_144`/`clk_utmi` periods (how fast/slow
this device's own local oscillator runs) -- physically what "the device's
local crystal is off by up to +/-0.25%" means. Driving both to the same
extreme in *opposite* directions reproduces the full +/-0.5% relative
separation the acceptance criterion asks for, without exceeding
`TimingConfig`'s own per-instance bound.

---------------------------------------------------------------------
"Maximum-length FS payload" -- which one, and why
---------------------------------------------------------------------
Per the issue's Test Plan: the dedicated offset-tolerance acceptance
criteria (+/-0.25%, +/-0.5% combined) use
`usbfs.scenarios.max_length_isochronous_payload()` (1023 bytes, the FS
isochronous max -- added to `scenarios.py` by this issue, shared with
#12), matching the decision record's own FIFO-depth derivation's
worst-case drift-accumulation window, rather than the 64-byte FS bulk max.
See `docs/bit-sync-budget.md` for why this repo's hard-resync-per-NRZI-
transition CDR design predicts *no* dependence on packet length in the
first place (each transition discards all prior phase error), and how the
measured sweep result relates to that prediction.

---------------------------------------------------------------------
LineState comparison methodology
---------------------------------------------------------------------
The 144->30 MHz CDC latency for `LineState` (2 flops in each of two
domains, `rtl/usb_rx_cdc.v`) is, worst-case, ~80 ns -- close to one full
83.33 ns FS bit period. A fixed-offset, per-bit-window absolute-timestamp
comparison against the driven stimulus is therefore too tight to be
robust. Instead, `LineStateMonitor` samples `LineState` continuously (once
per `clk_utmi` edge -- `LineState` only *updates* at that rate) and the
test compares the **de-duplicated, order-preserving sequence** of distinct
values observed against the de-duplicated sequence of driven states: this
is latency-agnostic (works for any bounded, sub-bit-period-ish latency)
while still checking every value transition the driven stimulus produced
shows up, in order, exactly once each -- "matches the reference model's
line state...at every sample point across a full packet" without
depending on nailing an exact absolute-time alignment.

---------------------------------------------------------------------
RxActive end-of-packet window (issue #441)
---------------------------------------------------------------------
The EOP-boundary test bounds RxActive's deassertion with references
*independent of the monitored trace*: the lower edge is the driven EOP's
SE0->J transition (the earliest event the receive path could possibly
react to -- `usb_rx_framer.v` declares the EOP in the first clk_144 cycle
the line is J after an SE0 long enough, two synchronizer flops after that
edge, and drops `rx_active` on the next one), and the upper edge is the end of
the driven EOP's J bit plus `EOP_DEASSERT_LATENCY_MAX_NS`, a budget
assembled from the documented receive-path latencies (CDR strobe
placement, framer registration, 2-flop CDC into clk_utmi, one monitor
sampling period). The trace contributes only the *observation*: RxActive
must form exactly one contiguous interval whose observed fall lands
inside the window. Issue #441 replaced an earlier last-high-sample search
plus trailing-sum check that was circular -- the sum after the last high
sample is zero by construction, so it accepted any trace shape at all.
"""

import json
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

from monitors import Monitor, RxMonitor, drive_and_receive
from usbfs import packets, scenarios, stuffing
from usbfs.bits import bits_to_bytes, bytes_to_bits
from usbfs.linestate import LineState, to_dpdm
from usbfs.packets import EOP_STATES
from usbfs.timing import FS_BIT_PERIOD_NS, MAX_FREQ_OFFSET_PPM, TimingConfig
from usbfs.transceiver import IdealTransceiver, ReceiverSkew, SplitReceiverTransceiver

GOLDEN = json.loads((Path(__file__).parent / "golden" / "vectors.json").read_text())

CLK144_PERIOD_NS_NOMINAL = 1000.0 / 144.0  # 6.9444... ns (144 MHz)
CLK_UTMI_PERIOD_NS_NOMINAL = 1000.0 / 30.0  # 33.333... ns (30 MHz)

_clock_tasks = {}


async def set_clocks(dut, clk144_period_ns=CLK144_PERIOD_NS_NOMINAL,
                      clk_utmi_period_ns=CLK_UTMI_PERIOD_NS_NOMINAL):
    """(Re)start both clocks at the given periods, killing any
    previously-started clock task on the same signal. `klt
    functional-verification` runs every `@cocotb.test()` in this file
    sequentially inside one live simulation (no automatic per-test reset),
    so tests that need a different (offset) clock period restart it
    explicitly rather than relying on a single session-wide Clock."""
    for name, sig, period_ns in (
        ("144", dut.clk_144, clk144_period_ns),
        ("utmi", dut.clk_utmi, clk_utmi_period_ns),
    ):
        old = _clock_tasks.get(name)
        if old is not None:
            old.cancel()
        # 144/30 MHz do not divide 1 ns evenly (6.9444.../33.333... ns
        # repeating), so no exact `Fraction`-at-1ps-precision period
        # exists -- round to the nearest integer picosecond (matching
        # usbfs.transceiver._ns_to_timer's convention) and give an
        # explicit `period_high` half-period so an odd total picosecond
        # count doesn't also trip cocotb's "must be evenly divisible by 2"
        # check for an *implicit* 50% duty cycle split.
        period_ps = round(period_ns * 1000)
        _clock_tasks[name] = cocotb.start_soon(
            Clock(sig, period_ps, unit="ps", period_high=period_ps // 2).start()
        )
    await Timer(1, unit="ns")


async def reset_dut(dut):
    dut.Reset.value = 1
    dut.dp.value = 1  # idle J
    dut.dm.value = 0
    dut.rxd.value = 1  # the differential receiver reads J (issue #866)
    await ClockCycles(dut.clk_144, 8)
    dut.Reset.value = 0
    # Both per-domain reset synchronizers (rtl/usb_rx_cdc.v) need to
    # deassert before the FIFO/pointers come out of reset.
    await ClockCycles(dut.clk_utmi, 8)


async def start_test(dut, clk144_period_ns=CLK144_PERIOD_NS_NOMINAL,
                      clk_utmi_period_ns=CLK_UTMI_PERIOD_NS_NOMINAL):
    await set_clocks(dut, clk144_period_ns, clk_utmi_period_ns)
    await reset_dut(dut)


def _encode_state(state):
    """LineState -> the 2-bit value rtl/usb_linestate.v reports
    ({dm_sync, dp_sync}, per Decision 4's port table)."""
    dp, dm = to_dpdm(state)
    return (dm << 1) | dp


def _dedupe(seq):
    out = []
    for v in seq:
        if not out or out[-1] != v:
            out.append(v)
    return out


def _is_subsequence(needle, haystack):
    it = iter(haystack)
    return all(x in it for x in needle)


class LineStateMonitor(Monitor):
    def __init__(self, dut):
        super().__init__(dut)
        self.trace = []

    async def _run(self):
        while True:
            await RisingEdge(self.dut.clk_utmi)
            await ReadOnly()
            self.trace.append(int(self.dut.LineState.value))


# ---------------------------------------------------------------------------
# Zero-offset, bit-exact reception -- every usbfs.scenarios scenario.
# ---------------------------------------------------------------------------

_ZERO_OFFSET_SCENARIOS = {
    "max_length_bulk_payload": scenarios.max_length_bulk_payload,
    "max_length_isochronous_payload": scenarios.max_length_isochronous_payload,
    "stuff_before_eop_payload": scenarios.stuff_before_eop_payload,
    "all_ones_payload": scenarios.all_ones_payload,
    "all_zeros_payload": scenarios.all_zeros_payload,
    "corrupted_crc_token": scenarios.corrupted_crc_token,  # correct base case
    "truncated_packet": scenarios.truncated_packet,  # correct base case
}


def _make_zero_offset_test(name, builder):
    async def _test(dut):
        await start_test(dut)
        scenario = builder()
        mon = await drive_and_receive(dut, scenario.states)
        assert bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario), (
            f"{name}: byte mismatch, got {mon.bytes!r}"
        )
        assert not mon.saw_error, f"{name}: unexpected RxError at zero offset"

    _test.__name__ = f"test_zero_offset_{name}"
    _test.__qualname__ = _test.__name__
    _test.__doc__ = f"Bit-exact zero-offset reception: usbfs.scenarios.{name}()."
    return _test


for _name, _builder in _ZERO_OFFSET_SCENARIOS.items():
    globals()[f"test_zero_offset_{_name}"] = cocotb.test()(
        _make_zero_offset_test(_name, _builder)
    )


# ---------------------------------------------------------------------------
# Frequency-offset acceptance criteria -- the point of this issue.
# ---------------------------------------------------------------------------


async def _device_clock_periods(offset_ppm, clk144_period_ns=CLK144_PERIOD_NS_NOMINAL):
    scale = 1.0 + offset_ppm / 1_000_000.0
    return clk144_period_ns * scale, CLK_UTMI_PERIOD_NS_NOMINAL * scale


async def _run_offset_case(dut, host_offset_ppm, device_offset_ppm, scenario=None,
                            allow_out_of_spec=False):
    clk144_ns, clk_utmi_ns = await _device_clock_periods(device_offset_ppm)
    await start_test(dut, clk144_ns, clk_utmi_ns)
    if scenario is None:
        scenario = scenarios.max_length_isochronous_payload()
    timing = TimingConfig(freq_offset_ppm=host_offset_ppm,
                           allow_out_of_spec=allow_out_of_spec)
    mon = await drive_and_receive(
        dut, scenario.states, timing=timing, settle_utmi_cycles=60
    )
    return scenario, mon


@cocotb.test()
async def test_offset_host_plus_quarter_percent(dut):
    """USB FS reference-clock tolerance, host side alone: +2500 ppm
    (+0.25%), device nominal."""
    scenario, mon = await _run_offset_case(dut, host_offset_ppm=2500.0,
                                            device_offset_ppm=0.0)
    assert bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario)
    assert not mon.saw_error


@cocotb.test()
async def test_offset_host_minus_quarter_percent(dut):
    scenario, mon = await _run_offset_case(dut, host_offset_ppm=-2500.0,
                                            device_offset_ppm=0.0)
    assert bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario)
    assert not mon.saw_error


@cocotb.test()
async def test_offset_combined_half_percent_host_fast(dut):
    """Both endpoints of the +/-0.25% tolerance simultaneously, host and
    device offset in opposite directions: host slow (+2500 ppm bit
    period) + device fast (-2500 ppm clk period) = ~0.5% combined
    relative separation."""
    scenario, mon = await _run_offset_case(
        dut, host_offset_ppm=MAX_FREQ_OFFSET_PPM, device_offset_ppm=-MAX_FREQ_OFFSET_PPM
    )
    assert bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario)
    assert not mon.saw_error


@cocotb.test()
async def test_offset_combined_half_percent_host_slow(dut):
    """The opposite pairing: host fast, device slow."""
    scenario, mon = await _run_offset_case(
        dut, host_offset_ppm=-MAX_FREQ_OFFSET_PPM, device_offset_ppm=MAX_FREQ_OFFSET_PPM
    )
    assert bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario)
    assert not mon.saw_error


@cocotb.test()
async def test_offset_sweep_finds_first_failure(dut):
    """Sweep the *combined* host+device relative offset beyond the
    required +/-0.5% bound, in coarse steps, to locate (and log) the first
    combined offset at which reception fails. Uses `all_ones_payload` (not
    the 1023-byte scenario) purely to keep this exploratory sweep's total
    simulated cycle count small -- see this file's module docstring for
    why packet length is not expected to matter to this design's failure
    point. Asserts only that the suite's own required bound (+/-0.5%
    combined, checked above) is not the sweep's own stopping point --
    the *measured* failure offset is recorded in docs/bit-sync-budget.md,
    not re-derived from this test on every run.
    """
    combined_ppm_steps = [5000.0, 10000.0, 20000.0, 30000.0, 40000.0, 50000.0,
                          55000.0, 60000.0, 65000.0]
    first_failure = None
    for combined_ppm in combined_ppm_steps:
        half = combined_ppm / 2.0
        scenario, mon = await _run_offset_case(
            dut, host_offset_ppm=half, device_offset_ppm=-half,
            scenario=scenarios.all_ones_payload(),
            # Steps beyond 5000 ppm combined exceed the +/-2500 ppm
            # per-instance USB FS physical tolerance (timing.MAX_FREQ_OFFSET_PPM)
            # by design -- this sweep exists to find the design's actual
            # failure point, which is expected to lie beyond the spec-required
            # bound, not to claim a real device could run this far out of spec.
            allow_out_of_spec=True,
        )
        ok = (bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario)) and not mon.saw_error
        dut._log.info(f"offset sweep: combined={combined_ppm} ppm ok={ok}")
        if not ok and first_failure is None:
            first_failure = combined_ppm
            break
    dut._log.info(f"offset sweep: first failing combined offset = {first_failure} ppm")
    assert first_failure is None or first_failure > 5000.0, (
        "design fails at or before the required +/-0.5% combined bound"
    )


# ---------------------------------------------------------------------------
# SOP lock from every one of the 12 oversampling phases.
# ---------------------------------------------------------------------------


@cocotb.test()
async def test_sop_lock_all_oversample_phases(dut):
    period_ps = round(CLK144_PERIOD_NS_NOMINAL * 1000)
    for phase_idx in range(12):
        await start_test(dut)
        offset_ps = round(phase_idx * period_ps / 12)
        scenario = scenarios.stuff_before_eop_payload()

        tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd)
        mon = RxMonitor(dut)
        mon.start()
        await tx.drive_idle(2)
        if offset_ps > 0:
            # cocotb's Timer rejects a zero duration (phase_idx == 0 needs
            # no extra phase shift at all -- skip the call rather than
            # asking for Timer(0, ...)).
            await Timer(offset_ps, unit="ps")
        await tx.drive_states(scenario.states)
        await tx.drive_idle(2)
        await ClockCycles(dut.clk_utmi, 30)
        mon.stop()

        assert bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario), (
            f"phase {phase_idx}/12: byte mismatch"
        )
        assert not mon.saw_error, f"phase {phase_idx}/12: unexpected RxError"


# ---------------------------------------------------------------------------
# A packet's start at every sampler phase (issue #1000).
# ---------------------------------------------------------------------------
# The test above moves the packet's start across one clk_144 period counted
# from reset, which leaves the cycle the first SYNC transition is detected in
# where it was: the phase counter is anchored at reset and again at the last
# transition of whatever went before, so what decides reception is the gap
# from that last transition to the packet's first one. This sweep measures it
# from there.

# One bit time in this many steps: a twelfth of a clk_144 cycle at 12x and a
# 24th at 4x, in both cases finer than the one-cycle period the sweep must
# resolve so that every phase the counter can hold is landed on.
GAP_SWEEP_STEPS = 96

# Idle either side of the packet pair, in bit times.
SWEEP_IDLE_BIT_TIMES = 4


def _sampler_clock_ns(dut):
    """The period `clk_144` runs at for the sampler this build elaborates:
    144 MHz, twelve cycles per bit, for the default path, and 48 MHz, four
    cycles per bit, for the 4x falling-edge capture schedule (issue #841),
    which `usb_rx_path` passes through as `FALLING_EDGE_CAPTURE`."""
    if int(dut.FALLING_EDGE_CAPTURE.value):
        return 1000.0 / 48.0
    return CLK144_PERIOD_NS_NOMINAL


def _handshake_scenario(pid_name):
    """SYNC, one PID byte and EOP: the shortest packet the reference builds."""
    states = packets.build(pid_name)
    return scenarios.Scenario(pid_name, states, packets.parse(states), None,
                              f"{pid_name} handshake packet.")


async def _gap_ns(ns):
    ps = round(ns * 1000)
    if ps > 0:
        await Timer(ps, unit="ps")


def _rxactive_intervals(mon):
    """How many separate `RxActive` intervals the monitor saw: one per packet
    the framer locked and ran to its EOP."""
    return sum(1 for was, now in zip(mon.active_trace, mon.active_trace[1:]) if now and not was)


@cocotb.test()
async def test_packet_start_at_every_sampler_phase(dut):
    """Issue #1000. Two handshake packets, each started after a gap that is
    stepped across one bit time in steps finer than one clk_144 period; the
    second packet's gap is counted from the end of the first, so its start
    sweeps every phase the counter can hold relative to the transition that
    last anchored it. Each packet must be received with its byte and no
    error, at every step. Before the fix the first SYNC bit was sampled
    twice at one phase in twelve, SYNC then never matched, and the packet
    was lost without `RxActive` or `RxError`."""
    clk144_ns = _sampler_clock_ns(dut)
    step_ns = FS_BIT_PERIOD_NS / GAP_SWEEP_STEPS
    assert step_ns < clk144_ns, "the gap must step by less than one clk_144 period"
    await set_clocks(dut, clk144_ns, CLK_UTMI_PERIOD_NS_NOMINAL)
    anchor = _handshake_scenario("ACK")
    probe = _handshake_scenario("NAK")
    expected = [scenarios.byte_stream_for_scenario(s) for s in (anchor, probe)]
    lost = []
    for step in range(GAP_SWEEP_STEPS):
        await reset_dut(dut)
        tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd)
        mon = RxMonitor(dut)
        mon.start()
        await tx.drive_idle(SWEEP_IDLE_BIT_TIMES)
        await _gap_ns(step * step_ns)
        await tx.drive_states(anchor.states)
        # drive_states returns at the end of the EOP's J bit, one bit time
        # after the SE0 -> J transition that anchored the counter.
        await _gap_ns(step * step_ns)
        await tx.drive_states(probe.states)
        await tx.drive_idle(SWEEP_IDLE_BIT_TIMES)
        await ClockCycles(dut.clk_utmi, 40)
        mon.stop()
        received = bytes(mon.bytes)
        intervals = _rxactive_intervals(mon)
        if received != b"".join(expected) or mon.saw_error or intervals != 2:
            lost.append(f"step {step} ({step * step_ns:.3f} ns): {intervals} packet(s), "
                        f"bytes {received!r}, RxError {mon.saw_error}")
    assert not lost, (
        f"{len(lost)} of {GAP_SWEEP_STEPS} gaps lost or corrupted a packet "
        f"(expected {expected} at each):\n  " + "\n  ".join(lost)
    )


# ---------------------------------------------------------------------------
# Bit-stuff violation -> RxError, no silent corruption.
# ---------------------------------------------------------------------------


@cocotb.test()
async def test_bit_stuff_violation_asserts_rxerror(dut):
    await start_test(dut)
    scenario = scenarios.all_ones_payload()
    mutated_states = scenarios.missing_stuff_bit("DATA1", payload=scenario.payload)

    mon = await drive_and_receive(dut, mutated_states)

    assert mon.saw_error, "RxError was never asserted on a bit-stuff violation"
    assert bytes(mon.bytes) != scenarios.byte_stream_for_scenario(scenario), (
        "corrupted stream must not silently reproduce the clean byte sequence"
    )


@cocotb.test()
async def test_no_bit_stuff_violation_on_clean_all_ones(dut):
    """Negative-control pairing: the *correctly* stuffed all-ones payload
    must not spuriously assert RxError."""
    await start_test(dut)
    scenario = scenarios.all_ones_payload()
    mon = await drive_and_receive(dut, scenario.states)
    assert not mon.saw_error
    assert bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario)


# ---------------------------------------------------------------------------
# After an aborted packet the SYNC search waits (issue #1020).
# ---------------------------------------------------------------------------
# A bit-stuff violation drops `RxActive` while the transmitter is still
# sending the rest of the packet, and the framer searched that remainder for
# SYNC as it searches idle. Seven decoded zeros closed by a one in it -- which
# a sender that left its stuffing out makes readily -- locked a second packet
# no transmitter started, and its bytes reached the link with `RxError`
# clear. `rtl/usb_rx_framer.v` now holds the search from the abort until the
# abandoned packet's EOP, or until sixteen bit times of idle J when none
# comes. The bit-stuff abort is exercised here; the watchdog's, which never
# sees an EOP, in `test_usb_rx_watchdog.py`.

# The issue's own stimulus: a field of these six bytes sent unstuffed. The
# destuffer meets its seventh one at the fifth bit of 0xFF, with 0xC3
# delivered and five bits of the next byte assembled; seventeen zeros follow
# before the next one.
_UNSTUFFED = bytes([0xC3, 0xFF, 0x00, 0x00, 0x5A, 0xA5])


def _violation_index(bits):
    """Where the destuffer raises on a post-SYNC field, as
    `packets.destuff_field` counts it: the bit that is a seventh
    consecutive one, None if there is none."""
    run = packets.SYNC_RUN
    for i, bit in enumerate(bits):
        if run == 6:
            if bit:
                return i
            run = 0
        else:
            run = run + 1 if bit else 0
    return None


def _sync_locks_after(bits, first):
    """The indices of `bits` at which a SYNC search shifting in
    `bits[first:]` over seven zeros left by its last match would lock: a
    one closing a window of eight bits that all lie at or after `first`,
    the first seven of them zeros."""
    return [j for j in range(first + 7, len(bits))
            if bits[j] and not any(bits[j - 7:j])]


def _longest_j_run(states):
    """(first bit, length) of the longest run of J in a packet's field,
    `states`, SYNC and EOP excluded; the first bit after SYNC is 0. Ties
    go to the earliest."""
    runs = []
    start = None
    for i, state in enumerate(states[8:-3]):
        if state is LineState.J:
            start = i if start is None else start
        elif start is not None:
            runs.append((start, i - start))
            start = None
    if start is not None:
        runs.append((start, len(states) - 5 - start))
    return max(runs, key=lambda run: run[1])


async def _abandon_then_receive(dut, states, gap_bit_times=2):
    """Drive one packet, `states` (SYNC to EOP), that the framer abandons,
    then `gap_bit_times` of idle J, then a legal packet, recording every
    clk_utmi sample of the RX port from before the first to after the
    second. Returns the samples, the time the next packet's SYNC began and
    the bytes it must deliver."""
    assert tuple(states[-3:]) == EOP_STATES, "does not terminate in a well-formed EOP"
    following = scenarios.all_zeros_payload()
    tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd)
    mon = _SampleMonitor(dut)
    mon.start()
    try:
        await tx.drive_idle(4)
        await tx.drive_states(states)
        # The spec's minimum inter-packet idle, USB 2.0 section 7.1.18.1.
        await tx.drive_idle(gap_bit_times)
        t_next = get_sim_time(units="ns")
        await tx.drive_states(following.states)
        await tx.drive_idle(4)
        await ClockCycles(dut.clk_utmi, 30)
    finally:
        mon.stop()
    return mon.samples, t_next, scenarios.byte_stream_for_scenario(following)


def _assert_abandoned_once(samples, t_next, expected_before, expected_next, what):
    """Before the next packet begins, at `t_next`: `RxActive` rose once and
    fell once; the bytes delivered up to its fall are `expected_before`;
    none follows; and it stays low to the next packet. That packet is then
    received as `expected_next` with `RxError` clear from its own `RxActive`
    on."""
    times = [s[0] for s in samples]
    active = [s[1] for s in samples]
    nxt = next(i for i, t in enumerate(times) if t >= t_next)
    rises = [i for i in range(1, nxt) if active[i] and not active[i - 1]]
    falls = [i for i in range(1, nxt) if not active[i] and active[i - 1]]
    assert rises, f"{what}: RxActive never asserted: SYNC was not locked"
    assert len(rises) == 1, f"{what}: RxActive rose {len(rises)} times before the next packet"
    assert falls, f"{what}: RxActive never fell: the packet was not abandoned"
    back = next((i for i in range(falls[0], nxt) if active[i]), None)
    assert back is None, (
        f"{what}: RxActive came back at {times[back]:.1f} ns, before the abandoned "
        f"packet's EOP and the idle after it"
    )
    before = bytes(s[3] for s in samples[:falls[0]] if s[3] is not None)
    assert before == expected_before, (
        f"{what}: before the abort got {before!r}, expected {expected_before!r}"
    )
    after = [s[3] for s in samples[falls[0]:nxt] if s[3] is not None]
    assert not after, f"{what}: bytes {after} delivered after the packet was abandoned"
    following = samples[nxt:]
    received = bytes(s[3] for s in following if s[3] is not None)
    assert received == expected_next, (
        f"{what}: the next packet came back as {received!r}, expected {expected_next!r}"
    )
    assert any(s[1] for s in following), f"{what}: the next packet never raised RxActive"
    assert not any(s[2] for s in following if s[1]), f"{what}: RxError in the next packet"


def _unstuffed_states(repeats=1):
    """`_UNSTUFFED` repeated, SYNC..EOP, and what the framer sees up to the
    violation: the field's bits (nothing in it is stuffed, and the destuffer
    removes nothing before it raises), where it raises, and the whole bytes
    assembled by then."""
    bits = bytes_to_bits(_UNSTUFFED * repeats)
    assert packets.stuff_field(bits) != bits, "the field must need stuffing"
    violation = _violation_index(bits)
    assert violation is not None
    assert packets.destuff_field(bits[:violation]) == bits[:violation]
    return packets.wrap_stuffed(bits), bits, violation


@cocotb.test()
async def test_abandoned_packet_is_not_searched_for_sync_before_its_eop(dut):
    """Issue #1020, case B. SYNC, `_UNSTUFFED` sent unstuffed, a proper EOP
    and two bit times of idle. `RxActive` rises once, at SYNC; 0xC3 is
    delivered and no byte follows it; `RxActive` does not come back before
    the EOP and the idle after it; and the next packet is received
    byte-exact with `RxError` clear. Before the fix the search re-locked
    on the tail at 0x5A's second bit, seventeen zeros on, delivered 0x56
    as a second packet and ended that on the EOP with `RxError` clear."""
    await start_test(dut)
    states, bits, violation = _unstuffed_states()
    assert violation == 12 and bits_to_bytes(bits[:8]) == b"\xc3"
    assert _sync_locks_after(bits, violation + 1) == [33]
    assert _longest_j_run(states)[1] == 2, "the tail must not idle in J"

    samples, t_next, expected = await _abandon_then_receive(dut, states)
    _assert_abandoned_once(samples, t_next, bytes([0xC3]), expected,
                           "a packet sent unstuffed, then its EOP")


@cocotb.test()
async def test_abandoned_packet_with_a_long_tail_is_not_searched_for_sync(dut):
    """The same stimulus with four copies of the unstuffed bytes after SYNC:
    a tail long enough to hold four SYNC-like sequences, the first of them
    where the single copy's was. Judged as the single copy is: no second
    packet out of the tail, and the next packet received after its EOP and
    the minimum gap."""
    await start_test(dut)
    states, bits, violation = _unstuffed_states(repeats=4)
    assert violation == 12
    assert len(_sync_locks_after(bits, violation + 1)) == 4
    assert _longest_j_run(states)[1] == 2, "the tail must not idle in J"

    samples, t_next, expected = await _abandon_then_receive(dut, states)
    _assert_abandoned_once(samples, t_next, bytes([0xC3]), expected,
                           "a long unstuffed tail, then its EOP")


# A conforming packet corrupted in one bit: its field stuffed as the sender
# should, then the stuffed 0 after the second byte's sixth one read as a 1.
# That joins two runs of six ones, so from the zero cell the run opens on
# the line stays J for fourteen bit times -- the longest a single corrupted
# bit makes it -- and sixteen zeros and a one follow before the EOP. A hold
# that released on less idle than `SYNC_HOLD_IDLE_CYCLES`, seven bit times
# say, would take that run for idle and lock on the one.
_ONE_FLIPPED_STUFF_BIT = bytes([0xC3, 0xFE, 0xFF, 0x00, 0x80])
_FLIPPED_BIT = 15


def _one_bit_corrupted_states():
    """The conforming packet's wire states, and the field as sent with the
    stuffed 0 at `_FLIPPED_BIT` a 1."""
    stuffed = packets.stuff_field(bytes_to_bits(_ONE_FLIPPED_STUFF_BIT))
    assert stuffed[_FLIPPED_BIT] == 0 and stuffed[_FLIPPED_BIT - 6:_FLIPPED_BIT] == [1] * 6
    assert len(stuffed) == len(bytes_to_bits(_ONE_FLIPPED_STUFF_BIT)) + 2
    sent = stuffed[:_FLIPPED_BIT] + [1] + stuffed[_FLIPPED_BIT + 1:]
    return packets.wrap_stuffed(sent), sent


@cocotb.test()
async def test_packet_corrupted_in_one_bit_is_not_searched_for_sync(dut):
    """A conforming packet with one stuffed 0 flipped to a 1: a bit-stuff
    violation seven bit times into a run of J that lasts fourteen -- six
    ones, the flipped bit and six more -- then sixteen zeros and a one
    before the EOP. The run is shorter than the sixteen bit times of idle
    J that release the SYNC search, so the hold stands to the EOP: one
    `RxActive` interval, 0xC3 and no byte after it, and the next packet
    received byte-exact with `RxError` clear. Before the fix the sixteen
    zeros and the one locked a second packet."""
    await start_test(dut)
    states, sent = _one_bit_corrupted_states()
    assert _violation_index(sent) == _FLIPPED_BIT
    assert _sync_locks_after(sent, _FLIPPED_BIT + 1) == [41]
    first, length = _longest_j_run(states)
    assert (first, length) == (8, 14) and first <= _FLIPPED_BIT < first + length, (
        "the violation must sit in the longest run of J, fourteen bit times"
    )

    samples, t_next, expected = await _abandon_then_receive(dut, states)
    _assert_abandoned_once(samples, t_next, bytes([0xC3]), expected,
                           "one stuffed 0 read as a 1, then the EOP")


# ---------------------------------------------------------------------------
# The destuffing count opens on SYNC's final 1 (USB 2.0 section 7.1.9,
# spec/decision-records/0010).
# ---------------------------------------------------------------------------

# Idle ahead of SOP in the "long idle" case below: ~83 us of J,
# many times the run counter's depth.
LONG_IDLE_BIT_TIMES = 1000


def _golden_first_byte_ff_wire():
    """(byte stream, SYNC..EOP line states) of the golden
    `wire_first_byte_ff_after_sync` vector: a first byte of 0xFF, then 0x00."""
    vec = GOLDEN["wire_first_byte_ff_after_sync"]
    sync = [LineState(s) for s in GOLDEN["nrzi_sync"]["expected_levels"]]
    body = [LineState(s) for s in vec["line_states_after_sync"]]
    return bytes(vec["byte_stream"]), sync + body + list(EOP_STATES)


@cocotb.test()
async def test_first_byte_ones_is_destuffed_from_the_sync_one(dut):
    """Drives the golden `wire_first_byte_ff_after_sync` cells (five K
    then four J after SYNC: the stuffed zero after five payload ones) and
    a longer stream whose stuff bits fall at several phases of the
    count. Both come back as exactly the bytes that were stuffed --
    SYNC's 1 is counted and never delivered as payload -- with no
    RxError."""
    await start_test(dut)
    payload, golden_states = _golden_first_byte_ff_wire()
    assert golden_states == packets.build_byte_stream(payload)

    mon = await drive_and_receive(dut, golden_states)
    assert bytes(mon.bytes) == payload, f"got {mon.bytes!r}"
    assert mon.bytes[0] == 0xFF  # SYNC's 1 is not payload
    assert not mon.saw_error

    longer = bytes([0xFF, 0xFF, 0x00, 0xFF, 0xFF, 0xFF])
    longer_bits = bytes_to_bits(longer)
    stuffed = packets.stuff_field(longer_bits)
    # Stuff bits at several phases of the count, and placed differently
    # from a count that opened at zero.
    assert len(stuffed) - len(longer_bits) >= 3
    assert stuffed != stuffing.stuff(longer_bits)
    mon = await drive_and_receive(dut, packets.wrap_stuffed(stuffed))
    assert bytes(mon.bytes) == longer, f"got {mon.bytes!r}"
    assert not mon.saw_error


@cocotb.test()
async def test_run_of_seven_ones_with_the_sync_one_asserts_rxerror(dut):
    """Negative control: a sender that opened its count at zero puts the
    stuffed zero after six payload ones; with SYNC's 1 that is seven
    consecutive ones, and the destuffer -- counting from one -- pulses
    `stuff_err` for it: RxError, and the corrupted stream is not
    delivered as the clean bytes."""
    await start_test(dut)
    payload = bytes([0xFF, 0x00])
    states = packets.wrap_stuffed(stuffing.stuff(bytes_to_bits(payload)))
    assert states != packets.build_byte_stream(payload)

    mon = await drive_and_receive(dut, states)

    assert mon.saw_error, "RxError was never asserted on the run of seven ones"
    assert bytes(mon.bytes) != payload


@cocotb.test()
async def test_sync_one_count_ignores_idle_and_earlier_packets(dut):
    """The count opens at one on SOP lock whatever came before: a long
    idle, an earlier packet that left the run at three, or neither. All
    three give the same bytes for a stream that begins with 0xFF."""
    payload = bytes([0xFF, 0xFF, 0x00])
    states = packets.build_byte_stream(payload)
    earlier = bytes([0xFF])  # stuffed ...1,0,1,1,1: the run is 3 at EOP
    assert packets.stuff_field(bytes_to_bits(earlier))[-4:] == [0, 1, 1, 1]

    await start_test(dut)
    alone = await drive_and_receive(dut, states)
    assert bytes(alone.bytes) == payload, f"alone: got {alone.bytes!r}"
    assert not alone.saw_error

    await start_test(dut)
    after_idle = await drive_and_receive(
        dut, states, idle_bit_times=LONG_IDLE_BIT_TIMES
    )
    assert bytes(after_idle.bytes) == bytes(alone.bytes), (
        f"after idle: got {after_idle.bytes!r}"
    )
    assert not after_idle.saw_error

    await start_test(dut)
    tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd)
    mon = RxMonitor(dut)
    mon.start()
    await tx.drive_idle(4)
    await tx.drive_states(packets.build_byte_stream(earlier))
    await tx.drive_idle(2)  # the spec's minimum inter-packet idle
    await tx.drive_states(states)
    await tx.drive_idle(4)
    await ClockCycles(dut.clk_utmi, 40)
    mon.stop()
    assert bytes(mon.bytes) == earlier + payload, f"back to back: got {mon.bytes!r}"
    assert not mon.saw_error


# ---------------------------------------------------------------------------
# EOP detection / RxActive deassertion at the correct boundary.
# ---------------------------------------------------------------------------

# Upper bound on how long after the driven EOP's terminating J bit ends the
# UTMI-side RxActive may take to fall, assembled from the receive path's
# documented latencies (worst-case terms, each independently derivable from
# the RTL this suite drives):
#   - 3 clk_144 cycles: `usb_bit_sync.v`'s two-flop input synchronizer
#     and `usb_rx_framer.v`'s registration of `rx_active` off
#     `eop_detected`, which the duration-qualified detector asserts in
#     the first clk_144 cycle the line is J after a duration-qualified
#     SE0 (issue #999; until then the
#     terminating J's own bit strobe, one bit period, was budgeted here);
#   - 3 clk_utmi cycles: `usb_rx_cdc.v`'s 2-flop level synchronizer (the
#     fall can land just after an edge, so two flops cost up to just under
#     three periods);
#   - 1 clk_utmi cycle: `RxMonitor` samples once per clk_utmi edge, so the
#     fall is observed up to one period after it happens.
def eop_deassert_latency_max_ns(clk144_period_ns=CLK144_PERIOD_NS_NOMINAL):
    """`EOP_DEASSERT_LATENCY_MAX_NS` for a clk_144 period other than the
    nominal 144 MHz one (the 4x schedule runs the framer at 48 MHz)."""
    return 3 * clk144_period_ns + 3 * CLK_UTMI_PERIOD_NS_NOMINAL + CLK_UTMI_PERIOD_NS_NOMINAL


EOP_DEASSERT_LATENCY_MAX_NS = eop_deassert_latency_max_ns()


def _assert_rxactive_eop_window(active_trace, sample_times_ns,
                                window_lo_ns, window_hi_ns):
    """Assert that RxActive framed exactly one packet and fell inside the
    given deassertion window. Everything here is checked against the
    caller-supplied window (derived from the driven stimulus and the
    receive path's latency budget, never from the trace itself), so the
    assertion can actually fail on a mis-timed drop -- unlike the
    last-high-search + trailing-sum check it replaces (issue #441), whose
    trailing sum was zero by construction.
    """
    assert active_trace, "RxActive trace is empty"
    assert len(sample_times_ns) == len(active_trace)
    assert not active_trace[-1], "RxActive never returned low (EOP not recognized)"
    high_idx = [i for i, v in enumerate(active_trace) if v]
    assert high_idx, "RxActive never asserted (SOP not recognized)"
    first, last = high_idx[0], high_idx[-1]
    n_intervals = 1 + sum(1 for a, b in zip(high_idx, high_idx[1:])
                          if b != a + 1)
    assert last - first + 1 == len(high_idx), (
        f"RxActive asserted in {n_intervals} disjoint "
        f"intervals (dropped and re-asserted), expected exactly one"
    )
    # The fall event itself lies in (t_last_high, t_first_low]: bounding the
    # first low sample bounds the fall.
    t_fall = sample_times_ns[last + 1]
    assert t_fall >= window_lo_ns, (
        f"RxActive fell at t={t_fall:.1f} ns, before the EOP window opened "
        f"at t={window_lo_ns:.1f} ns (the SE0->J transition) -- an early or "
        f"mid-packet drop"
    )
    assert t_fall <= window_hi_ns, (
        f"RxActive fell at t={t_fall:.1f} ns, after the EOP window closed "
        f"at t={window_hi_ns:.1f} ns (EOP end + receive-path latency budget)"
    )


async def _drive_packet_with_eop_timestamps(dut, scenario, idle_bit_times=4,
                                            settle_utmi_cycles=30):
    """Drive one packet split at its own EOP boundaries (per
    `usbfs.packets.EOP_STATES`, which `scenarios`' parse() already
    guarantees terminates every scenario) and return the monitor plus the
    driven-stimulus timestamps the EOP window is measured from: the start
    of the stuffed body, the start of EOP's SE0 pair, the SE0->J
    transition, and the end of EOP's terminating J bit. Measuring the
    boundaries from the drive sequence itself -- rather than re-deriving
    them from bit arithmetic -- keeps the window independent of both the
    monitor trace and the timing model's internals."""
    assert tuple(scenario.states[-3:]) == EOP_STATES, (
        f"scenario {scenario.name} does not terminate in a well-formed EOP"
    )
    tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd)
    mon = RxMonitor(dut)
    mon.start()

    await tx.drive_idle(idle_bit_times)
    t_body_start = get_sim_time(units="ns")
    await tx.drive_states(scenario.states[:-3])  # SYNC + stuffed body
    t_se0_start = get_sim_time(units="ns")
    await tx.drive_states(scenario.states[-3:-1])  # EOP's two SE0 bit times
    t_se0_to_j = get_sim_time(units="ns")
    await tx.drive_states(scenario.states[-1:])  # EOP's terminating J bit
    t_eop_end = get_sim_time(units="ns")
    await tx.drive_idle(idle_bit_times)
    await ClockCycles(dut.clk_utmi, settle_utmi_cycles)

    mon.stop()
    return mon, (t_body_start, t_se0_start, t_se0_to_j, t_eop_end)


@cocotb.test()
async def test_eop_deasserts_rxactive_at_correct_boundary(dut):
    """RxActive asserts exactly once per packet and falls inside the window
    bounded by the driven EOP (its SE0->J transition on the early side,
    its end plus the receive path's synchronization-latency budget on the
    late side) -- the byte comparison alone cannot see a dropped or stuck
    RxActive."""
    await start_test(dut)
    scenario = scenarios.stuff_before_eop_payload()
    mon, (_t_body_start, _t_se0_start, t_se0_to_j, t_eop_end) = (
        await _drive_packet_with_eop_timestamps(dut, scenario)
    )

    assert bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario)
    _assert_rxactive_eop_window(
        mon.active_trace, mon.sample_times_ns,
        window_lo_ns=t_se0_to_j,
        window_hi_ns=t_eop_end + EOP_DEASSERT_LATENCY_MAX_NS,
    )


@cocotb.test()
async def test_eop_window_check_rejects_dropped_rxactive(dut):
    """Negative controls for `test_eop_deasserts_rxactive_at_correct_boundary`
    (issue #441): a mid-packet RxActive drop and an early final drop must
    both FAIL the window check even though the received bytes are correct
    -- the circular trailing-sum check this replaces accepted both. The
    synthetic drop traces are the real clean run's trace (whose byte
    stream is asserted correct here) truncated at the drop point, so only
    *where RxActive falls* differs from the passing run above."""
    await start_test(dut)
    scenario = scenarios.stuff_before_eop_payload()
    mon, (t_body_start, t_se0_start, t_se0_to_j, t_eop_end) = (
        await _drive_packet_with_eop_timestamps(dut, scenario)
    )

    # The clean run's bytes are correct -- the negative controls below
    # mis-time RxActive only, which is exactly the failure mode the byte
    # comparison cannot catch.
    assert bytes(mon.bytes) == scenarios.byte_stream_for_scenario(scenario)
    window_lo, window_hi = t_se0_to_j, t_eop_end + EOP_DEASSERT_LATENCY_MAX_NS

    def dropped_trace(t_drop_ns):
        """The clean trace with RxActive forced low from the first sample
        at/after `t_drop_ns` (the clean trace is a single contiguous
        interval, so the truncation yields a shorter single interval)."""
        drop_idx = next(i for i, t in enumerate(mon.sample_times_ns)
                        if t >= t_drop_ns)
        return (mon.active_trace[:drop_idx]
                + [False] * (len(mon.active_trace) - drop_idx))

    def must_fail(trace, why):
        try:
            _assert_rxactive_eop_window(trace, mon.sample_times_ns,
                                        window_lo, window_hi)
        except AssertionError:
            return
        raise AssertionError(f"EOP window check accepted {why}")

    # Mid-packet drop: halfway through the stuffed body, long before any
    # EOP signaling exists on the bus.
    must_fail(dropped_trace((t_body_start + t_se0_start) / 2.0),
              "a mid-packet RxActive drop")
    # Early final drop: right as EOP's SE0 begins -- after the last byte
    # has been deserialized, but two bit times before the window opens.
    must_fail(dropped_trace(t_se0_start), "an early final RxActive drop")
    # And the honest trace itself must pass the same check (pairing the
    # controls with the positive case they are mutations of).
    _assert_rxactive_eop_window(mon.active_trace, mon.sample_times_ns,
                                window_lo, window_hi)


# ---------------------------------------------------------------------------
# The pad-side receive interface (issue #866, spec/decision-records/0015):
# the single-ended pair displaced against `rxd`.
# ---------------------------------------------------------------------------
#
# Recovery takes bit timing and the bit level from `rxd`; `dp`/`dm` are
# read for the J/K qualification of each sampled cell, SE0, EOP and bus
# reset. The two single-ended outputs do not switch together
# with RXD, or with each other (`sim/receiver-edge-skew`), and USB 2.0
# section 7.1.4.1 lets both read low for up to 14 ns (TFST) at a transition
# without that being an SE0. Here the pair is displaced at every transition
# by the measured worst case and by the full TFST interval, and the packet
# is still received exactly: no EOP at a transition (one RxActive interval,
# falling inside the EOP window), no `RxError`, and no bus reset.

# Measured at `ss_-40c_3.00v`, 20 ns edges, 2.0 V crossover
# (`docs/bit-sync-budget.md` section 7): the largest late offsets of the
# record; the pair reads both high for 16.2 ns (J -> K) and 16.4 ns (K -> J).
_MEASURED_SKEW = ReceiverSkew(rxdp_fall=11.0304, rxdm_rise=-5.1939,
                              rxdp_rise=-2.9572, rxdm_fall=13.4796)
# Both single-ended outputs low for 14 ns at every transition: the falling
# one switches with `rxd`, the rising one TFST later.
_TFST_SKEW = ReceiverSkew(rxdp_fall=0.0, rxdm_rise=14.0, rxdp_rise=14.0, rxdm_fall=0.0)


class BusResetMonitor(Monitor):
    """Records whether the framer detected bus reset, once per clk_144 edge."""

    def __init__(self, dut):
        super().__init__(dut)
        self.saw_reset = False

    async def _run(self):
        while True:
            await RisingEdge(self.dut.clk_144)
            await ReadOnly()
            if self.dut.u_rx_framer.bus_reset_detected.value:
                self.saw_reset = True


@cocotb.test()
async def test_displaced_single_ended_edges_are_received_and_are_not_se0(dut):
    """With the pair displaced by the measured worst case, and then held
    both low for the full 14 ns of section 7.1.4.1 at every transition, the
    packet comes back byte-exact, RxActive forms one interval that falls
    inside the EOP window (the same check as
    `test_eop_deasserts_rxactive_at_correct_boundary`, measured here from
    the driven cells of the split stimulus), and the reset detector never asserts."""
    await start_test(dut)
    scenario = scenarios.all_zeros_payload()  # a transition in every cell
    data_bytes = scenarios.byte_stream_for_scenario(scenario)
    assert _TFST_SKEW.both_low_jk() == 14.0 and _TFST_SKEW.both_low_kj() == 14.0

    for name, skew in (("measured worst case", _MEASURED_SKEW),
                       ("14 ns both low", _TFST_SKEW)):
        tx = SplitReceiverTransceiver(dut.dp, dut.dm, dut.rxd, skew=skew)
        mon = RxMonitor(dut)
        rst = BusResetMonitor(dut)
        mon.start()
        rst.start()
        try:
            await tx.drive_idle(4)
            await tx.drive_states(scenario.states)
            # The EOP's SE0->J cell is the packet's last; the idle after it
            # starts one bit period later.
            t_se0_to_j = tx.cell_starts[-1]
            t_eop_end = get_sim_time(units="ns")
            await tx.drive_idle(4)
            await ClockCycles(dut.clk_utmi, 30)
        finally:
            rst.stop()
            mon.stop()

        assert bytes(mon.bytes) == data_bytes, f"{name}: byte mismatch, got {mon.bytes!r}"
        assert not mon.saw_error, f"{name}: unexpected RxError"
        assert not rst.saw_reset, f"{name}: a transition's both-low interval was taken for a bus reset"
        _assert_rxactive_eop_window(
            mon.active_trace, mon.sample_times_ns,
            window_lo_ns=t_se0_to_j,
            window_hi_ns=t_eop_end + EOP_DEASSERT_LATENCY_MAX_NS,
        )


# ---------------------------------------------------------------------------
# LineState matches the reference model's driven sequence.
# ---------------------------------------------------------------------------


@cocotb.test()
async def test_linestate_matches_driven_sequence(dut):
    await start_test(dut)
    scenario = scenarios.stuff_before_eop_payload()
    lsmon = LineStateMonitor(dut)

    await drive_and_receive(
        dut,
        scenario.states,
        idle_bit_times=4,
        settle_utmi_cycles=20,
        extra_monitors=(lsmon,),
    )

    driven = [LineState.J] * 4 + list(scenario.states) + [LineState.J] * 4
    expected_seq = _dedupe(_encode_state(s) for s in driven)
    observed_seq = _dedupe(lsmon.trace)
    assert _is_subsequence(expected_seq, observed_seq), (
        f"LineState sequence mismatch:\nexpected order {expected_seq}\n"
        f"observed {observed_seq}"
    )


# ---------------------------------------------------------------------------
# Bus reset (sustained SE0) detection.
# ---------------------------------------------------------------------------


@cocotb.test()
async def test_bus_reset_detected_on_sustained_se0(dut):
    from usbfs.timing import RESET_DETECT_MIN_NS

    await start_test(dut)
    detected = dut.u_rx_framer.bus_reset_detected
    assert detected.value == 0

    dut.dp.value = 0
    dut.dm.value = 0
    await Timer(RESET_DETECT_MIN_NS * 0.5, unit="ns")
    assert detected.value == 0, "reset asserted before the detection threshold"

    await Timer(RESET_DETECT_MIN_NS * 0.75, unit="ns")
    assert detected.value == 1, "reset not asserted after the detection threshold"

    dut.dp.value = 1
    dut.dm.value = 0
    await ClockCycles(dut.clk_144, 6)
    assert detected.value == 0, "reset did not clear once SE0 ended"


# ---------------------------------------------------------------------------
# EOP is qualified by the duration of its SE0 (issue #999).
# ---------------------------------------------------------------------------
# Read on 2026-12-24 from usb.org's `usb_20.pdf` (sha256
# d39698a33486c399124af92bd02e4f978fd9a836b5cf4e52e6e4633eb1d89f61, the copy
# spec/decision-records/0015 and 0018 cite):
#
#   - section 7.1.13.2.1: "For full-speed transmissions, the SE0 for EOP
#     width from the transmitter must be between 160 ns and 175 ns." and
#     "A receiver must accept any valid EOP." ... "A full-speed EOP may
#     have the SE0 interval reduced to as little as 82 ns (TFEOPR)";
#   - Table 7-9: "Receiver SE0 interval of EOP  TFEOPR  Note 13; Section
#     7.1.13.2; Figure 7-50  82 ns" (its minimum; Note 13 reads "Must
#     accept as valid EOP") and "Width of SE0 interval during
#     differential transition  TFST  Section 7.1.4  14 ns" (its maximum);
#   - section 7.1.4.1: "Both D+ and D- may temporarily be less than VIH
#     (min) during differential signal transitions.  This period can be up
#     to 14 ns (TFST) for full-speed transitions" ... "Logic in the
#     receiver must ensure that that this is not interpreted as an SE0."
#
# So an SE0 of 82 ns must end a packet and an SE0 of 14 ns at a transition
# must not. `rtl/usb_rx_framer.v` tells them apart by duration, on every
# clk_144 cycle: the thresholds count the edge sample on either side
# (6 at 12x, 3 at 4x), or the whole quiet run (4 at 12x, 2 at 4x). The detector it replaces looked at the line once
# per bit strobe and wanted SE0, SE0, J; it is built by
# `request-usb-rx-eop-strobe.json` and shown here to miss the short EOP,
# and a single-cycle threshold by `request-usb-rx-eop-single-sample.json`
# and shown to end a packet at a transition.

EOP_SE0_RECEIVER_MIN_NS = 82.0  # TFEOPR, Table 7-9
EOP_SE0_TRANSMITTER_MAX_NS = 175.0  # TFEOPT, Table 7-9
TRANSITION_SE0_MAX_NS = 14.0  # TFST, Table 7-9 and section 7.1.4.1

# The sweep: from the shortest SE0 a receiver must accept to the longest a
# transmitter sends, over the 12 oversampling phases of a bit period, at
# nominal timing and at both ends of the +/-2500 ppm rate tolerance
# (section 7.1.11) with host and device offset in opposite directions.
EOP_SWEEP_WIDTHS_NS = (82.0, 95.0, 110.0, 125.0, 140.0, 155.0, 170.0, 175.0)
EOP_SWEEP_PHASES = 12
EOP_SWEEP_OFFSETS_PPM = (
    (0.0, 0.0),
    (MAX_FREQ_OFFSET_PPM, -MAX_FREQ_OFFSET_PPM),
    (-MAX_FREQ_OFFSET_PPM, MAX_FREQ_OFFSET_PPM),
)

# A packet's first transition lands one twelfth of a clk_144 period further
# after a rising edge for each phase index (`_align_to_phase`), never
# closer than `_PHASE_MARGIN_PS` to an edge itself, so the twelve phases
# cover the clock period and none puts a transition exactly on an edge.
_PHASE_MARGIN_PS = 200


# The single-ended pair may sit three clk_144 cycles from `rxd`
# (spec/decision-records/0018). Every output that far behind `rxd` is the
# displacement `_receive_at_phase` can drive, since its receivers must not
# lead `rxd`. With it an 82 ns SE0 is seen whole and 20.8 ns late, and the
# `rxd` transition that ends the SE0 falls inside the run the pair shows,
# 61 ns (eight cycles) after that run began.
EOP_PAIR_LAG_NS = 3 * CLK144_PERIOD_NS_NOMINAL
_EOP_LAG_SKEW = ReceiverSkew(rxdp_fall=EOP_PAIR_LAG_NS, rxdm_rise=EOP_PAIR_LAG_NS,
                             rxdp_rise=EOP_PAIR_LAG_NS, rxdm_fall=EOP_PAIR_LAG_NS)


def _eop_sweep_scenarios():
    """Two short data packets, the last bit cell before the EOP a J in one
    and a K in the other: the line state SE0 starts from decides nothing in
    a duration-qualified detector, but it decided what the retired one
    decoded the J after a short SE0 as -- a '1' after a J, a '0' after a
    K. The J one has a transition in every bit cell."""
    ends_in_j = scenarios.all_zeros_payload()
    ends_in_k = scenarios.all_ones_payload(n_bytes=1)
    assert (ends_in_j.states[-4], ends_in_k.states[-4]) == (LineState.J, LineState.K)
    return [ends_in_j, ends_in_k]


def _packet_failure(mon, expected_bytes):
    """None when exactly `expected_bytes` came back with no `RxError` and
    `RxActive` is low again; else what went wrong. `RxActive` alone is not
    looked at: it falls at a missed EOP too, on the stuff error or the
    watchdog."""
    if bytes(mon.bytes) != expected_bytes:
        return f"got {mon.bytes!r}, expected {expected_bytes!r}"
    if mon.saw_error:
        return "RxError was asserted"
    if not mon.saw_active:
        return "RxActive never asserted"
    if mon.active_trace[-1]:
        return "RxActive never returned low"
    return None


class _PacketRxMonitor(RxMonitor):
    """`RxMonitor`, with `RxError` attributed to the packet. The framer holds
    `rx_error` from the cycle a packet raised it until the next SYNC locks
    (`rtl/usb_rx_framer.v`), and a monitor is started before its packet:
    where the EOP variants are packets that raise it
    (`test_usb_rx_eop_strobe.py`), it would otherwise report the previous
    packet's error for a clean one. `saw_error` counts `RxError` from the
    first sample `RxActive` is high on; `error_trace` has every sample."""

    def __init__(self, dut):
        super().__init__(dut)
        self.error_trace = []  # one bool per clk_utmi edge

    async def _run(self):
        while True:
            await RisingEdge(self.dut.clk_utmi)
            await ReadOnly()
            if self.dut.RxValid.value:
                self.bytes.append(int(self.dut.DataIn.value))
            error = bool(self.dut.RxError.value)
            self.error_trace.append(error)
            self.active_trace.append(bool(self.dut.RxActive.value))
            self.sample_times_ns.append(get_sim_time(units="ns"))
            if error and self.saw_active:
                self.saw_error = True


class _SampleMonitor(Monitor):
    """Every clk_utmi sample of the RX port, so that each byte and `RxError`
    can be placed before or after `RxActive` rises or falls."""

    def __init__(self, dut):
        super().__init__(dut)
        self.samples = []  # (time_ns, active, error, byte or None)

    async def _run(self):
        while True:
            await RisingEdge(self.dut.clk_utmi)
            await ReadOnly()
            byte = int(self.dut.DataIn.value) if self.dut.RxValid.value else None
            self.samples.append((get_sim_time(units="ns"), bool(self.dut.RxActive.value),
                                 bool(self.dut.RxError.value), byte))


async def _align_to_phase(dut, phase, clk_period_ps):
    """Return at the instant to issue a write for it to land `phase` whole
    clk_144 periods, and `phase` twelfths of one more, after the rising
    edge this wait began on -- never closer than `_PHASE_MARGIN_PS` to an
    edge. Both things a phase can mean to the sampler then vary over
    `EOP_SWEEP_PHASES`: where a transition falls within a clock period,
    and where the phase counter stands when the transition arrives. Every
    call re-anchors on a rising edge, so a phase is reproduced exactly
    however far the rate offsets moved the clock on between two calls."""
    for _ in range(phase + 1):
        await RisingEdge(dut.clk_144)
    await Timer(_PHASE_MARGIN_PS + round(phase * clk_period_ps / EOP_SWEEP_PHASES),
                unit="ps")


async def _receive_at_phase(dut, states, phase, *, se0_ns=None, skew=None,
                            rxd_se0="hold", timing=None, clk_period_ps=None,
                            idle_bit_times=4, settle_utmi_cycles=30):
    """Drive one packet between idle intervals with its first transition at
    oversampling phase `phase`, and return the receive monitor, the bus
    reset monitor, the time of that first transition and the EOP timestamps
    `_assert_rxactive_eop_window` takes (the SE0->J transition and the end
    of EOP's J bit).

    The packet is preceded by an EOP on its own (SE0, SE0, J, as a receiver
    that joins the bus mid-packet sees), started at phase 0. Its SE0 -> J
    transition is the last one before the packet and re-anchors the
    sampler's free-running phase counter, so where that counter stands when
    the packet's first transition arrives depends on the phase alone, not
    on how long the previous packet was: the control and the variants of
    one phase see the same clock relationship.

    `clk_period_ps` is the running clk_144 period (nominal by default).
    `se0_ns` drives EOP's SE0 for that time in place of its two bit cells.
    `skew` drives the single-ended pair displaced against `rxd`
    (`SplitReceiverTransceiver`), which must not lead `rxd`: the first
    cell's `rxd` crossover is then the write this sequence issues first.
    `rxd_se0` is what `rxd` reads in SE0 there (`SplitReceiverTransceiver`).
    With neither `se0_ns` nor `skew`, the packet is the scenario's own.
    """
    assert tuple(states[-3:]) == EOP_STATES, "does not terminate in a well-formed EOP"
    timing = timing if timing is not None else TimingConfig()
    if clk_period_ps is None:
        clk_period_ps = round(CLK144_PERIOD_NS_NOMINAL * 1000)
    if skew is None:
        tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd, timing=timing)
    else:
        assert min(skew.rxdp_fall, skew.rxdp_rise, skew.rxdm_rise, skew.rxdm_fall) >= 0.0
        tx = SplitReceiverTransceiver(dut.dp, dut.dm, dut.rxd, skew=skew, rxd_se0=rxd_se0,
                                      timing=timing)
    mon = _PacketRxMonitor(dut)
    rst = BusResetMonitor(dut)
    mon.start()
    rst.start()
    try:
        await tx.drive_idle(idle_bit_times)
        await _align_to_phase(dut, 0, clk_period_ps)
        await tx.drive_states(EOP_STATES)
        await _align_to_phase(dut, phase, clk_period_ps)
        t_start = get_sim_time(units="ns")
        if se0_ns is not None:
            await tx.drive_states(states[:-3])  # SYNC + stuffed body
            await tx.drive_state_for(LineState.SE0, se0_ns)
            t_se0_to_j = get_sim_time(units="ns")
            await tx.drive_states(states[-1:])  # EOP's terminating J bit
            t_eop_end = get_sim_time(units="ns")
        elif skew is None:
            await tx.drive_states(states[:-1])  # through EOP's two SE0 cells
            t_se0_to_j = get_sim_time(units="ns")
            await tx.drive_states(states[-1:])  # EOP's terminating J bit
            t_eop_end = get_sim_time(units="ns")
        else:
            await tx.drive_states(states)
            t_se0_to_j = tx.cell_starts[-1]
            t_eop_end = get_sim_time(units="ns")
        await tx.drive_idle(idle_bit_times)
        await ClockCycles(dut.clk_utmi, settle_utmi_cycles)
    finally:
        rst.stop()
        mon.stop()
    return mon, rst, t_start, (t_se0_to_j, t_eop_end)


def _assert_received(failure, rst, mon, stamps, what,
                     clk144_period_ns=CLK144_PERIOD_NS_NOMINAL):
    assert failure is None, f"{what}: {failure}"
    assert not rst.saw_reset, f"{what}: bus reset was detected"
    _assert_rxactive_eop_window(mon.active_trace, mon.sample_times_ns,
                                window_lo_ns=stamps[0],
                                window_hi_ns=stamps[1]
                                + eop_deassert_latency_max_ns(clk144_period_ns))


async def _control_packet_at_every_phase(dut, scenario, timing=None,
                                      clk144_period_ns=CLK144_PERIOD_NS_NOMINAL):
    """Drive the scenario's own packet, EOP of two bit cells, at every
    oversampling phase, and require each to come back byte-exact with no
    `RxError`: the control for the EOP variants driven at that phase, which
    shows the phase locks the SYNC and carries the packet. Returns the byte
    stream expected of it."""
    expected = scenarios.byte_stream_for_scenario(scenario)
    for phase in range(EOP_SWEEP_PHASES):
        mon, _rst, _t, _stamps = await _receive_at_phase(
            dut, scenario.states, phase, timing=timing,
            clk_period_ps=round(clk144_period_ns * 1000),
        )
        what = f"control packet with a two-bit EOP, {scenario.name}, phase {phase}/12"
        assert _packet_failure(mon, expected) is None, f"{what}: {_packet_failure(mon, expected)}"
    return expected


async def _sweep_eop_width(dut, clk144_period_ns):
    """The grid of issue #999's first acceptance criterion, for the clk_144
    period given (144 MHz here, 48 MHz on the 4x schedule): SE0 from the
    82 ns a receiver must accept to the 175 ns a transmitter sends, at
    every oversampling phase, at nominal timing and at both ends of the
    rate tolerance with host and device offset in opposite directions.
    Returns how many cases were received; each one that was not raises."""
    assert (EOP_SWEEP_WIDTHS_NS[0], EOP_SWEEP_WIDTHS_NS[-1]) == (EOP_SE0_RECEIVER_MIN_NS,
                                                                EOP_SE0_TRANSMITTER_MAX_NS)
    received = 0
    for host_ppm, device_ppm in EOP_SWEEP_OFFSETS_PPM:
        clk144_ns, clk_utmi_ns = await _device_clock_periods(device_ppm, clk144_period_ns)
        await start_test(dut, clk144_ns, clk_utmi_ns)
        timing = TimingConfig(freq_offset_ppm=host_ppm)
        for scenario in _eop_sweep_scenarios():
            label = f"host {host_ppm:+.0f} ppm, clk_144 {device_ppm:+.0f} ppm, {scenario.name}"
            expected = await _control_packet_at_every_phase(dut, scenario, timing, clk144_ns)
            for phase in range(EOP_SWEEP_PHASES):
                for width in EOP_SWEEP_WIDTHS_NS:
                    what = f"SE0 of {width} ns, {label}, phase {phase}/12"
                    mon, rst, _t, stamps = await _receive_at_phase(
                        dut, scenario.states, phase, se0_ns=width, timing=timing,
                        clk_period_ps=round(clk144_ns * 1000),
                    )
                    _assert_received(_packet_failure(mon, expected), rst, mon, stamps, what,
                                     clk144_ns)
                    received += 1
    return received


def _log_eop_sweep(dut, received, what):
    cases = len(EOP_SWEEP_OFFSETS_PPM) * 2 * EOP_SWEEP_PHASES * len(EOP_SWEEP_WIDTHS_NS)
    assert received == cases, f"{what}: {received} of {cases} cases received"
    dut._log.info(f"{what}: {received} of {cases} cases received byte-exact with no RxError")


@cocotb.test()
async def test_short_eop_is_received_over_all_phases_and_rate_tolerances(dut):
    """An EOP whose SE0 is anywhere from the 82 ns a receiver must accept
    (TFEOPR) to the 175 ns a transmitter may send (TFEOPT) ends the packet
    at every oversampling phase, at nominal timing and at both ends of the
    rate tolerance with host and device offset in opposite directions:
    exactly the packet's bytes, no `RxError`, no bus reset, and `RxActive`
    falling inside the EOP window. Every phase is run: the control packet
    locks the SYNC at each one first."""
    received = await _sweep_eop_width(dut, CLK144_PERIOD_NS_NOMINAL)
    _log_eop_sweep(dut, received, "short-EOP sweep at 144 MHz, 12x")


async def _sample_eop_inputs(dut, cycles=15):
    """Record the RXD edge flag for each synchronized SE0 sample in the window."""
    framer = dut.u_rx_framer
    edges = []
    for _ in range(cycles):
        await FallingEdge(dut.clk_144)
        if not framer.dp_sync.value and not framer.dm_sync.value:
            edges.append(int(framer.rxd_edge.value))
    return edges


@cocotb.test()
async def test_data_transition_at_pin_skew_limit(dut):
    """A K-to-J within byte traffic at DR-0018's two opposing pin limits."""
    await start_test(dut)
    period_ps = round(CLK144_PERIOD_NS_NOMINAL * 1000)
    bit_ns = 12 * period_ps / 1000
    skew_ns = 3 * period_ps / 1000
    data = bytes([0, 0])
    states = packets.build_byte_stream(data)
    # SYNC and byte one take 16 cells. K -> J starts byte two.
    assert states[15:17] == [LineState.K, LineState.J]
    tx = SplitReceiverTransceiver(dut.dp, dut.dm, dut.rxd)
    mon = RxMonitor(dut)
    mon.start()
    try:
        await tx.drive_idle(4)
        await RisingEdge(dut.clk_144)
        clock_edge_ps = get_sim_time(unit="ps")
        # Twelve recovery clocks per cell keep the crossover 28 ps after
        # a rising edge, the adverse sampling phase reported in review.
        await Timer(28, unit="ps")
        await tx.drive_states(states[:15], period_ns=bit_ns)
        samples = cocotb.start_soon(_sample_eop_inputs(dut, cycles=24))
        tx.skew = ReceiverSkew(rxdm_fall=-skew_ns, rxdp_rise=skew_ns)
        crossover_cell = len(tx.cell_starts) + 1
        await tx.drive_states(states[15:17], period_ns=bit_ns)
        pin_times = {pin: round(t * 1000) for t, pin, _, cell in tx.events
                     if cell == crossover_cell}
        assert (pin_times["rxd"] - clock_edge_ps) % period_ps == 28
        assert pin_times["rxd"] - pin_times["dm"] == 3 * period_ps
        assert pin_times["dp"] - pin_times["rxd"] == 3 * period_ps
        tx.skew = ReceiverSkew()
        await tx.drive_states(states[17:], period_ns=bit_ns)
        j_start = tx.cell_starts[-1]
        await tx.drive_idle(8)
    finally:
        mon.stop()
    # Three samples precede the crossover sample and two follow it.
    assert await samples == [0, 0, 0, 1, 0, 0]
    failure = _packet_failure(mon, data)
    assert failure is None, failure
    _assert_rxactive_eop_window(mon.active_trace, mon.sample_times_ns, j_start,
                                j_start + bit_ns + EOP_DEASSERT_LATENCY_MAX_NS)


@cocotb.test()
async def test_ten_sample_eop_with_rxd_transition(dut):
    """Accept an 82 ns EOP captured one cycle late at entry, on time at exit."""
    await set_clocks(dut)
    period_ps = round(CLK144_PERIOD_NS_NOMINAL * 1000)
    width_ps = round(EOP_SE0_RECEIVER_MIN_NS * 1000)
    tx = IdealTransceiver(dut.dp, dut.dm, drive_rxd=dut.rxd)
    for data, last, dribble in ((b"\x03", LineState.K, 8), (b"\x02", LineState.J, 0)):
        body = packets.build_byte_stream(data)[:-3]
        assert body[-1] == last
        for toggle in (None, *range(10)):
            what = f"last {last.name}, dribble {dribble} clocks, rxd toggle {toggle}"
            await reset_dut(dut)
            mon = RxMonitor(dut)
            mon.start()
            try:
                await tx.drive_idle(4)
                await tx.drive_states(body)
                if dribble:
                    await ClockCycles(dut.clk_144, dribble)
                await RisingEdge(dut.clk_144)
                # Line SE0 starts 600 ps after this edge and spans 11 edges.
                # Delay only the leading receiver edge by one clock to model
                # the first flop taking it a cycle late: 10 sampled lows.
                samples = cocotb.start_soon(_sample_eop_inputs(dut))
                await Timer(600, unit="ps")
                start_ps = get_sim_time(unit="ps")
                await Timer(period_ps, unit="ps")
                dut.dp.value = 0
                dut.dm.value = 0
                if toggle is not None:
                    await Timer(period_ps // 2 - 600 + toggle * period_ps, unit="ps")
                    dut.rxd.value = int(last == LineState.K)
                await Timer(start_ps + width_ps - get_sim_time(unit="ps"), unit="ps")
                j_start = get_sim_time(unit="ns")
                await tx.drive_idle(8)
                await ClockCycles(dut.clk_utmi, 10)
            finally:
                mon.stop()
            assert await samples == [int(i == toggle) for i in range(10)], what
            failure = _packet_failure(mon, data)
            assert failure is None, f"{what}: {failure}"
            _assert_rxactive_eop_window(mon.active_trace, mon.sample_times_ns, j_start,
                                        j_start + FS_BIT_PERIOD_NS + EOP_DEASSERT_LATENCY_MAX_NS)


@cocotb.test()
async def test_short_eop_is_received_with_the_pair_displaced(dut):
    """The 82 ns EOP (TFEOPR) with the single-ended pair three clk_144 cycles
    behind `rxd`, the window spec/decision-records/0018 ratifies, at every
    oversampling phase, with `rxd` holding its last level through the SE0,
    reading it as K and reading it as J. The SE0 the pair shows begins
    20.8 ns late and the `rxd` transition that ends it falls eight cycles
    into it: the detector must take that run for an EOP on either of its
    two rules, and must not take the 20.8 ns both-low the displacement
    puts at each transition of the packet for one."""
    await start_test(dut)
    assert min(_EOP_LAG_SKEW.rxdp_fall, _EOP_LAG_SKEW.rxdp_rise,
                _EOP_LAG_SKEW.rxdm_rise, _EOP_LAG_SKEW.rxdm_fall) == EOP_PAIR_LAG_NS
    width = EOP_SE0_RECEIVER_MIN_NS
    for scenario in _eop_sweep_scenarios():
        expected = await _control_packet_at_every_phase(dut, scenario)
        for rxd_se0 in ("hold", 0, 1):
            for phase in range(EOP_SWEEP_PHASES):
                what = (f"SE0 of {width:.0f} ns with the pair {EOP_PAIR_LAG_NS:.1f} ns behind "
                        f"rxd, rxd {rxd_se0} in SE0, {scenario.name}, phase {phase}/12")
                mon, rst, _t, stamps = await _receive_at_phase(
                    dut, scenario.states, phase, se0_ns=width, skew=_EOP_LAG_SKEW,
                    rxd_se0=rxd_se0,
                )
                _assert_received(_packet_failure(mon, expected), rst, mon, stamps, what)


@cocotb.test()
async def test_se0_of_14_ns_at_a_transition_is_not_an_eop(dut):
    """Both lines low for the full TFST of section 7.1.4.1 at every
    transition of a packet, at each oversampling phase: the packet is
    received byte-exact with no `RxError` and no bus reset, and `RxActive`
    forms one interval that falls inside the EOP window -- the both-low
    interval before a K -> J transition has the SE0-then-J shape of an EOP
    and is 14 ns long. The control packet at the same phase is the
    zero-skew one."""
    await start_test(dut)
    assert _TFST_SKEW.both_low_jk() == TRANSITION_SE0_MAX_NS
    assert _TFST_SKEW.both_low_kj() == TRANSITION_SE0_MAX_NS
    for scenario in _eop_sweep_scenarios():
        expected = await _control_packet_at_every_phase(dut, scenario)
        for phase in range(EOP_SWEEP_PHASES):
            what = (f"both lines low {TRANSITION_SE0_MAX_NS:.0f} ns at every transition, "
                    f"{scenario.name}, phase {phase}/12")
            mon, rst, _t, stamps = await _receive_at_phase(dut, scenario.states, phase,
                                                           skew=_TFST_SKEW)
            _assert_received(_packet_failure(mon, expected), rst, mon, stamps, what)
