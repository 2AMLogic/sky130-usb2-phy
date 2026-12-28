"""cocotb testbench for the UTMI digital top (issue #52):
`rtl/usb_utmi_top.v`, which instantiates `rtl/usb_tx_serializer.v` and
`rtl/usb_rx_path.v` unmodified and adds the TX-side 30 <-> 144 MHz CDC that
`spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md`
("decision record #9") Decision 3 specifies.

Like `test_usb_rx.py` / `test_usb_tx.py`, this file is *input* to
`klt functional-verification` (see `request-usb-utmi_top.json`), not a
pytest module.

Every expected value in this file comes from `verification/usbfs` -- the
independently-verified reference model (`usbfs.packets`, `usbfs.scenarios`,
`usbfs.nrzi`, `usbfs.stuffing`) -- never from a comparison helper written
here, so a passing check means "the RTL agrees with the reference," not
"the RTL agrees with its own author."

---------------------------------------------------------------------
What this suite adds over `test_usb_rx.py` + `test_usb_tx.py`
---------------------------------------------------------------------
Those two suites drive the RX path from the pads and the TX path from
already-144 MHz-domain handshake signals. Neither exercises the UTMI
clock domain, the CDC between the two domains, or both datapaths at once.
This suite drives **only the top's own ports**:

1. **DP/DM loopback** -- the packet is handed to the top's 30 MHz UTMI TX
   ports, transmitted, wired back from `tx_dp`/`tx_dn` into `dp`/`dm`, and
   the bytes are checked as they re-emerge on `RxValid`/`DataIn`. Three
   independent `usbfs` comparisons per packet: the driven line states
   equal `scenario.states`, `usbfs.packets.parse()` of those states equals
   `scenario.fields`, and the received bytes equal the byte stream
   `usbfs.packets.raw_field_bits()` says the link handed over.
2. **RX-only / TX-only** replays of the same scenario lists
   `test_usb_rx.py` and `test_usb_tx.py` use, through the top's ports.
3. **`OpMode`** `2'b10` (bit-stuffing/NRZI bypass) and `2'b01`
   (non-driving) observed at the top's own pad-side ports, plus the
   `SuspendM` driver gate.
4. **`pullup_en`**, the D+ pull-up enable `spec/usb2-phy.md` §6 names
   (section 4 below): cycle-exact latency from `TermSelect` (attach and
   detach), its value through a `Reset` pulse, and that neither `SuspendM`
   nor `OpMode` drops it. Port-level on purpose, so the same checks run on
   the gate-level and post-layout netlists.
5. **CDC structure**: the synchronizer depth of every 30 -> 144 MHz
   crossing, and the "one byte per `TxReady`" property of the 144 -> 30 MHz
   acknowledge crossing.
6. **A negative control** on the handshake crossing (below).
7. **The pad-side receive interface** (section 7 below, `spec/decision-records/0015`):
   bit timing and the bit level come from `rxd`, the differential
   receiver's output; the single-ended pair is displaced against it, reads
   both low for the 14 ns USB 2.0 allows at a transition, and on its own
   recovers nothing.

---------------------------------------------------------------------
The UTMI-side TX protocol this suite drives
---------------------------------------------------------------------
Per decision record #9 Decision 4: the link asserts `TxValid` with a byte
on `DataOut` and holds both stable until `TxReady` acknowledges; one
`TxReady` == one byte consumed. `rtl/usb_utmi_top.v` implements that
acknowledge as a **one-`clk_utmi`-cycle pulse** produced by a toggle
synchronizer (see that file's header for the derivation and for why a
plain level synchronizer on the serializer's own `TxReady` would not hold
the one-byte-per-acknowledge contract at 83.33 ns/33.33 ns).

`_utmi_send_bytes()` below is the link-controller model for that protocol.
Its `bytes_per_ack` knob exists solely for the negative control
(`test_negative_control_over_advancing_link_corrupts_packet`): a link that
advances more than one byte per acknowledge is exactly the failure a
mis-designed `TxReady` crossing would induce (a 2.5-UTMI-cycle-wide level
observed as 2-3 asserted cycles), and the test demonstrates the suite's
comparison actually catches it.

---------------------------------------------------------------------
The loopback wire
---------------------------------------------------------------------
`_loopback_mirror()` copies `tx_dp`/`tx_dn` onto `dp`/`dm` once per
`clk_144` edge -- one 6.94 ns cycle of delay, uniform, no jitter (the
serializer's pad outputs only ever change on a `clk_144` edge). `rxd`, the
differential receiver's output, follows `tx_dp` in the same step: an ideal
receiver reads J as 1 and K as 0, and takes D+'s level in SE0. When
`tx_oe` is deasserted it drives idle J instead, modelling the FS device's
1.5 kOhm D+ pull-up (`spec/usb2-phy.md` §6) holding the bus at J whenever
no driver is enabled -- which is what makes the `OpMode = 2'b01` /
`SuspendM = 0` cases observable as "nothing was received."
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import (
    ClockCycles,
    FallingEdge,
    NextTimeStep,
    ReadOnly,
    RisingEdge,
    Timer,
)

from monitors import Monitor, RxMonitor, collect_tx_line_states, drive_and_receive
from usbfs import packets, scenarios
from usbfs.bits import bits_to_bytes
from usbfs.linestate import LineState
from usbfs.transceiver import IdealTransceiver, ReceiverSkew, SplitReceiverTransceiver

# 144 MHz / 30 MHz, in whole picoseconds: neither period is an integer
# number of nanoseconds (6.944... / 33.333...), the same reason
# `usbfs.transceiver._ns_to_timer()` and `test_usb_rx.py` use picoseconds.
CLK144_PERIOD_PS = round(1_000_000_000_000 / 144_000_000)
CLK_UTMI_PERIOD_PS = round(1_000_000_000_000 / 30_000_000)

# 144 MHz / 12 = 12 Mbps FS bit rate (decision record #9, Decision 6) --
# the same divide `rtl/usb_tx_serializer.v` implements.
BIT_STB_PERIOD_CYCLES = 12

# Generous cap so a `TxReady` that never acknowledges fails with a
# readable assertion instead of hanging the simulator until `klt`'s own
# timeout. The TX line-state capture's bounds are the shared
# `monitors.collect_tx_line_states()` defaults (issue #475).
MAX_WAIT_UTMI_CYCLES = 1_000_000


async def _start_clocks(dut):
    """Start both PLL-supplied clocks and return the pair of clock tasks
    (`clk_144`'s, then `clk_utmi`'s).

    Started per test, not once per simulation: cocotb kills every task a
    test started when that test ends, so a clock started inside the first
    test would stop with it and the simulator would run out of events. The
    same reason `test_usb_rx.py`'s `set_clocks()` restarts them per test.
    That teardown is the only cleanup a test needs once it is done with its
    clocks. A test that restarts them *within* the test cancels the first
    pair itself (`_start_test()`'s `clocks`): a clock task left running
    keeps writing its signal, and the DUT then runs on whichever of the two
    clocks writes first, not on the one just started.

    An odd total picosecond count is split explicitly with `period_high`,
    so cocotb's "evenly divisible by 2" check for an implicit 50% duty
    cycle does not trip on the 144 MHz period."""
    tasks = []
    for sig, period_ps in (
        (dut.clk_144, CLK144_PERIOD_PS),
        (dut.clk_utmi, CLK_UTMI_PERIOD_PS),
    ):
        tasks.append(
            cocotb.start_soon(
                Clock(sig, period_ps, unit="ps", period_high=period_ps // 2).start()
            )
        )
    await Timer(1, unit="ns")
    return tuple(tasks)


async def _reset_dut(dut):
    """Drive every UTMI input to its idle value and pulse the asynchronous,
    active-high `Reset` (Decision 4's port table)."""
    dut.Reset.value = 1
    dut.TxValid.value = 0
    dut.DataOut.value = 0
    dut.OpMode.value = 0b00       # normal operation
    dut.TermSelect.value = 1      # FS termination (the only mode here)
    dut.XcvrSelect.value = 0b01   # FS encoding; every other value is don't-care
    dut.SuspendM.value = 1        # active-low: 1 == not suspended
    dut.dp.value = 1              # idle J
    dut.dm.value = 0
    dut.rxd.value = 1             # the differential receiver reads J
    await ClockCycles(dut.clk_144, 8)
    dut.Reset.value = 0
    # Both per-domain reset synchronizers must deassert before anything
    # downstream (the RX FIFO pointers, the TX toggle synchronizer) leaves
    # reset -- the 30 MHz domain is the slower of the two.
    await ClockCycles(dut.clk_utmi, 8)


async def _start_test(dut, *, clocks=None):
    """Start the clocks, then reset the DUT; returns the clock tasks started.

    A test that restarts the clocks part-way through passes the pair from
    its first call as `clocks`, so that pair is cancelled first."""
    if clocks is not None:
        for task in clocks:
            task.cancel()
    clocks = await _start_clocks(dut)
    await _reset_dut(dut)
    return clocks


# ---------------------------------------------------------------------------
# UTMI-side link-controller model, pad-side monitors, loopback wire.
# ---------------------------------------------------------------------------


async def _utmi_send_bytes(dut, data_bytes, bytes_per_ack=1, ack_times=None):
    """Drive the top's 30 MHz UTMI TX ports per Decision 4's handshake:
    hold `TxValid` with a stable `DataOut`, advance one byte per `TxReady`
    acknowledge, and deassert `TxValid` once the final byte is
    acknowledged (which is what tells the serializer to close the packet
    with EOP).

    `bytes_per_ack` > 1 models a *broken* link/crossing pair -- see the
    module docstring and the negative-control test.
    `ack_times` optionally records the `clk_utmi` cycle index of each
    acknowledge, for the one-byte-per-`TxReady` timing check."""
    idx = 0
    cycle = 0
    dut.TxValid.value = 1
    dut.DataOut.value = data_bytes[0]
    while True:
        await RisingEdge(dut.clk_utmi)
        await ReadOnly()
        cycle += 1
        acked = bool(dut.TxReady.value)
        await NextTimeStep()
        if acked:
            if ack_times is not None:
                ack_times.append(cycle)
            idx += bytes_per_ack
            if idx >= len(data_bytes):
                dut.TxValid.value = 0
                return
            dut.DataOut.value = data_bytes[idx]
        assert cycle < MAX_WAIT_UTMI_CYCLES, (
            f"TxReady never acknowledged byte {idx} within "
            f"{MAX_WAIT_UTMI_CYCLES} clk_utmi cycles"
        )


class DriverMonitor(Monitor):
    """Records whether the pad-side driver enables ever asserted, and the
    `TxReady` pulse widths observed in the UTMI domain."""

    def __init__(self, dut):
        super().__init__(dut)
        self.saw_oe = False
        self.saw_drive_en = False

    async def _run(self):
        while True:
            await RisingEdge(self.dut.clk_144)
            await ReadOnly()
            if self.dut.tx_oe.value:
                self.saw_oe = True
            if self.dut.tx_drive_en.value:
                self.saw_drive_en = True


class LoopbackWire(Monitor):
    """The DP/DM loopback: `tx_dp`/`tx_dn` -> `dp`/`dm`, resampled once per
    `clk_144` edge (see the module docstring). `rxd` follows `tx_dp` in the
    same write."""

    def __init__(self, dut):
        super().__init__(dut)

    async def _run(self):
        while True:
            await RisingEdge(self.dut.clk_144)
            await ReadOnly()
            if int(self.dut.tx_oe.value):
                dp, dm = int(self.dut.tx_dp.value), int(self.dut.tx_dn.value)
            else:
                dp, dm = 1, 0  # FS D+ pull-up idles the un-driven bus at J
            await NextTimeStep()
            self.dut.dp.value = dp
            self.dut.dm.value = dm
            self.dut.rxd.value = dp


# ---------------------------------------------------------------------------
# 1. DP/DM loopback: UTMI TX ports -> pads -> UTMI RX ports, end to end.
# ---------------------------------------------------------------------------

_LOOPBACK_SCENARIOS = {
    # The two edge cases issue #52 names explicitly, plus the maximum
    # NRZI-transition payload, a 64-byte (FS bulk max) payload, and a token
    # packet (a non-DATA PID, so the loopback is not only exercised on
    # `packets.parse()`'s data-packet path).
    "stuff_before_eop_payload": scenarios.stuff_before_eop_payload,
    "all_ones_payload": scenarios.all_ones_payload,
    "all_zeros_payload": scenarios.all_zeros_payload,
    "max_length_bulk_payload": scenarios.max_length_bulk_payload,
    "corrupted_crc_token": scenarios.corrupted_crc_token,
}


async def _run_loopback(dut, scenario, settle_utmi_cycles=60):
    wire = LoopbackWire(dut)
    rx = RxMonitor(dut)
    wire.start()
    rx.start()
    try:
        data_bytes = scenarios.byte_stream_for_scenario(scenario)
        send = cocotb.start_soon(_utmi_send_bytes(dut, data_bytes))
        observed = await collect_tx_line_states(dut, dut.clk_144)
        await send
        await ClockCycles(dut.clk_utmi, settle_utmi_cycles)
    finally:
        rx.stop()
        wire.stop()
    return data_bytes, observed, rx


def _make_loopback_test(name, builder):
    async def _test(dut):
        await _start_test(dut)
        scenario = builder()
        data_bytes, observed, rx = await _run_loopback(dut, scenario)

        # (a) what left the pads is bit-exactly the reference packet
        assert observed == scenario.states, (
            f"{name}: transmitted line states differ from usbfs.scenarios"
        )
        # (b) the reference model can parse it back to the same fields
        assert packets.parse(observed) == scenario.fields, (
            f"{name}: usbfs.packets.parse() of the transmitted packet "
            f"disagrees with the scenario's own fields"
        )
        # (c) the bytes re-emerged on the UTMI RX ports, byte-exact
        assert bytes(rx.bytes) == data_bytes, (
            f"{name}: loopback byte mismatch, got {rx.bytes!r}"
        )
        assert not rx.saw_error, f"{name}: unexpected RxError on a clean loopback"
        assert rx.saw_active, f"{name}: RxActive never asserted"

    _test.__name__ = f"test_loopback_{name}"
    _test.__qualname__ = _test.__name__
    _test.__doc__ = (
        f"DP/DM loopback through the top's own ports: "
        f"usbfs.scenarios.{name}() driven into the 30 MHz UTMI TX ports, "
        f"transmitted, wired back into the pads, and checked byte-exact on "
        f"RxValid/DataIn against the same usbfs byte stream."
    )
    return _test


for _name, _builder in _LOOPBACK_SCENARIOS.items():
    globals()[f"test_loopback_{_name}"] = cocotb.test()(
        _make_loopback_test(_name, _builder)
    )


# ---------------------------------------------------------------------------
# 2. TX-only and RX-only replays of the existing suites' scenario lists.
# ---------------------------------------------------------------------------

# The same list `test_usb_tx.py` and `test_usb_rx.py` cover between them --
# replayed here through the top's ports (and hence through the CDC) rather
# than against the sub-blocks directly.
_SCENARIOS = {
    "max_length_bulk_payload": scenarios.max_length_bulk_payload,
    "max_length_isochronous_payload": scenarios.max_length_isochronous_payload,
    "stuff_before_eop_payload": scenarios.stuff_before_eop_payload,
    "all_ones_payload": scenarios.all_ones_payload,
    "all_zeros_payload": scenarios.all_zeros_payload,
    "corrupted_crc_token": scenarios.corrupted_crc_token,
    "truncated_packet": scenarios.truncated_packet,
}


def _make_tx_only_test(name, builder):
    async def _test(dut):
        await _start_test(dut)
        scenario = builder()
        data_bytes = scenarios.byte_stream_for_scenario(scenario)
        send = cocotb.start_soon(_utmi_send_bytes(dut, data_bytes))
        observed = await collect_tx_line_states(dut, dut.clk_144)
        await send
        assert observed == scenario.states, (
            f"{name}: TX line states differ from usbfs.scenarios"
        )

    _test.__name__ = f"test_tx_only_{name}"
    _test.__qualname__ = _test.__name__
    _test.__doc__ = (
        f"TX-only through the top's ports: usbfs.scenarios.{name}() driven "
        f"into the 30 MHz UTMI handshake, checked bit-exactly at "
        f"tx_dp/tx_dn."
    )
    return _test


for _name, _builder in _SCENARIOS.items():
    globals()[f"test_tx_only_{_name}"] = cocotb.test()(
        _make_tx_only_test(_name, _builder)
    )


def _make_rx_only_test(name, builder):
    async def _test(dut):
        await _start_test(dut)
        scenario = builder()
        rx = await drive_and_receive(dut, scenario.states)
        assert bytes(rx.bytes) == scenarios.byte_stream_for_scenario(scenario), (
            f"{name}: RX byte mismatch, got {rx.bytes!r}"
        )
        assert not rx.saw_error, f"{name}: unexpected RxError"
        # The TX side must stay off the bus while the link is not
        # transmitting (`TxValid` low) -- otherwise "RX-only" would not be.
        assert not int(dut.tx_oe.value)

    _test.__name__ = f"test_rx_only_{name}"
    _test.__qualname__ = _test.__name__
    _test.__doc__ = (
        f"RX-only through the top's ports: usbfs.scenarios.{name}() driven "
        f"onto the pads by usbfs.transceiver.IdealTransceiver, checked "
        f"byte-exact on RxValid/DataIn."
    )
    return _test


for _name, _builder in _SCENARIOS.items():
    globals()[f"test_rx_only_{_name}"] = cocotb.test()(
        _make_rx_only_test(_name, _builder)
    )


# ---------------------------------------------------------------------------
# 3. OpMode / SuspendM behaviour observed at the top's own ports.
# ---------------------------------------------------------------------------


@cocotb.test()
async def test_opmode_bypass_at_top_ports(dut):
    """`OpMode == 2'b10` (decision record #9 Decision 4: "Disable
    bit-stuffing and NRZI encoding") observed at the *top's* ports -- i.e.
    with `OpMode` crossing the 30 -> 144 MHz synchronizer rather than being
    presented directly to the serializer as `test_usb_tx.py` does. A
    payload of 0xFF bytes would force dense stuffing in normal mode; under
    bypass the line must carry the raw bits instead."""
    await _start_test(dut)
    dut.OpMode.value = 0b10
    # Let the 2-flop synchronizer settle before the first byte is offered.
    await ClockCycles(dut.clk_utmi, 4)

    payload_bytes = [0xFF, 0xFF, 0xFF]
    send = cocotb.start_soon(_utmi_send_bytes(dut, payload_bytes))
    observed = await collect_tx_line_states(dut, dut.clk_144)
    await send

    assert observed == packets.raw_mode_expected(bytes(payload_bytes))

    # `collect_tx_line_states()` leaves this coroutine parked in the
    # ReadOnly phase; step to a writable one before restoring `OpMode`.
    await NextTimeStep()
    dut.OpMode.value = 0b00
    await ClockCycles(dut.clk_utmi, 4)


@cocotb.test()
async def test_opmode_non_driving_at_top_ports(dut):
    """`OpMode == 2'b01` (Decision 4: "Non-driving (TX drivers disabled)").
    `usb_tx_serializer.v` does not implement this encoding -- disabling the
    drivers is an act on the pad-side control interface, which only exists
    at the top -- so this checks the integration-level gate
    `rtl/usb_utmi_top.v` adds: across a full packet's worth of accepted
    bytes, neither `tx_oe` nor `tx_drive_en` ever asserts, the looped-back
    bus therefore stays idle, and nothing is received.

    Paired with a positive control in the same test (the identical stimulus
    at `OpMode == 2'b00` *does* drive and *is* received), so a gate stuck
    permanently off could not pass."""
    clocks = await _start_test(dut)
    scenario = scenarios.stuff_before_eop_payload()
    data_bytes = scenarios.byte_stream_for_scenario(scenario)

    dut.OpMode.value = 0b01
    await ClockCycles(dut.clk_utmi, 4)

    wire = LoopbackWire(dut)
    rx = RxMonitor(dut)
    drv = DriverMonitor(dut)
    wire.start()
    rx.start()
    drv.start()
    try:
        await _utmi_send_bytes(dut, data_bytes)
        # Let the (silently running) serializer finish the packet it framed.
        await ClockCycles(dut.clk_144, BIT_STB_PERIOD_CYCLES * 40)
    finally:
        drv.stop()
        rx.stop()
        wire.stop()

    assert not drv.saw_oe, "tx_oe asserted while OpMode == 2'b01 (non-driving)"
    assert not drv.saw_drive_en, "tx_drive_en asserted while OpMode == 2'b01"
    assert rx.bytes == [], f"bus was driven while non-driving: {rx.bytes!r}"

    # Positive control: same stimulus, normal OpMode.
    await _start_test(dut, clocks=clocks)
    dut.OpMode.value = 0b00
    await ClockCycles(dut.clk_utmi, 4)
    data_bytes, observed, rx2 = await _run_loopback(dut, scenario)
    assert observed == scenario.states
    assert bytes(rx2.bytes) == data_bytes


@cocotb.test()
async def test_suspendm_disables_the_line_drivers(dut):
    """`SuspendM` is active-low (Decision 4): `SuspendM == 0` commands the
    PHY into suspend, and a suspended PHY must not drive the bus. Same
    integration-level gate as `OpMode == 2'b01`, exercised through the
    `SuspendM` 30 -> 144 MHz synchronizer, with the same
    positive-control pairing."""
    clocks = await _start_test(dut)
    scenario = scenarios.all_zeros_payload()
    data_bytes = scenarios.byte_stream_for_scenario(scenario)

    dut.SuspendM.value = 0
    await ClockCycles(dut.clk_utmi, 4)

    drv = DriverMonitor(dut)
    drv.start()
    try:
        await _utmi_send_bytes(dut, data_bytes)
        await ClockCycles(dut.clk_144, BIT_STB_PERIOD_CYCLES * 40)
    finally:
        drv.stop()

    assert not drv.saw_oe, "tx_oe asserted while SuspendM == 0 (suspended)"
    assert not drv.saw_drive_en, "tx_drive_en asserted while SuspendM == 0"

    dut.SuspendM.value = 1
    await ClockCycles(dut.clk_utmi, 4)
    await _start_test(dut, clocks=clocks)
    send = cocotb.start_soon(_utmi_send_bytes(dut, data_bytes))
    observed = await collect_tx_line_states(dut, dut.clk_144)
    await send
    assert observed == scenario.states, "driving did not resume once suspend lifted"


# ---------------------------------------------------------------------------
# 4. The D+ pull-up enable (`pullup_en`) at the top's own port.
# ---------------------------------------------------------------------------
#
# `spec/usb2-phy.md` §6, pull-up/pull-down row: "Control interface from UTMI
# layer -- single-bit pull-up enable/disable, driven during reset/attach/
# suspend sequencing". `rtl/usb_utmi_top.v` drives it from `term_select_144`,
# the 144 MHz-domain 2-flop synchronized `TermSelect` (decision record #9,
# Decision 3's per-signal table). These tests read only the port, and they
# drive at the **falling edge** of `clk_144` and sample at each cycle's
# **end**, so the cycle counts below are the same in this zero-delay RTL
# run, under the gate-level netlist and in the SDF-annotated post-layout run
# (`flow/postlayout_verify_utmi_top.py`):
#
#   - Sampling at the end of each cycle (just before the next rising edge)
#     reads the settled value in every kind of run. Sampled in the rising
#     edge's own timestep an annotated flop still shows its pre-edge value,
#     and sampled mid-cycle it can still show it under the FUNCTIONAL cell
#     models' unit delays and clock-tree latency (observed on the synthesized
#     netlist: the four-cycle reset recovery read as five).
#   - Driving mid-cycle keeps the input stable well before the next internal
#     clock edge. The drive is a fixed delay after the falling edge
#     (`_drive_point()`), not `NextTimeStep()`: that resumes at the next
#     scheduled simulator event, which can be the next rising edge itself
#     (measured: a whole half-period later), where an asynchronous `Reset`
#     assertion is indistinguishable from a synchronous one. Driven in a rising edge's own timestep, an annotated flop
#     -- whose clock arrives after the port's, through the clock tree --
#     already accepts the new value on *that* edge, one cycle early (observed
#     on the as-built netlist: the two-cycle latency read as one).
#
# which is also why the white-box `_measure_sync_depth()` above, which
# drives at the rising edge, is an RTL-only test and these are not.
#
# Expected values, derived cycle by cycle in each test's docstring, come from
# the two ratified structures alone: a 2-flop reset synchronizer and a 2-flop
# CDC synchronizer (decision record #9, Decision 3).


# End-of-cycle sample point: just before the next rising edge, when every
# output this cycle's rising edge produced has settled -- in this zero-delay
# RTL run, under the FUNCTIONAL cell models' unit delays, and under the
# annotated post-route delays alike.
SAMPLE_BEFORE_EDGE_PS = 500

# Input drive point: this long after a falling edge of `clk_144`, so half a
# period minus this much ahead of the next rising edge.
DRIVE_AFTER_FALL_PS = 1


async def _drive_point(dut):
    """Wait for the next mid-cycle drive point of `clk_144`."""
    await FallingEdge(dut.clk_144)
    await Timer(DRIVE_AFTER_FALL_PS, unit="ps")


async def _sample_pullup_en(dut, cycles):
    """`pullup_en` at the end of each of the next `cycles` rising edges of
    `clk_144` (just before the following rising edge), in order."""
    samples = []
    for _ in range(cycles):
        await RisingEdge(dut.clk_144)
        await Timer(CLK144_PERIOD_PS - SAMPLE_BEFORE_EDGE_PS, unit="ps")
        samples.append(int(dut.pullup_en.value))
    return samples


async def _drive_then_sample_pullup_en(dut, port, new_value, cycles=4):
    """Drive `port` to `new_value` just after a `clk_144` falling edge,
    then return `_sample_pullup_en(dut, cycles)` -- one end-of-cycle sample
    per rising edge that has passed since the drive."""
    await _drive_point(dut)
    port.value = new_value
    return await _sample_pullup_en(dut, cycles)


class PullupEnableSampler(Monitor):
    """Records `pullup_en` once per `clk_144` cycle, at its end, for as long
    as it runs."""

    def __init__(self, dut):
        super().__init__(dut)
        self.samples = []

    async def _run(self):
        while True:
            await RisingEdge(self.dut.clk_144)
            await Timer(CLK144_PERIOD_PS - SAMPLE_BEFORE_EDGE_PS, unit="ps")
            self.samples.append(int(self.dut.pullup_en.value))


@cocotb.test()
async def test_pullup_enable_follows_term_select_after_two_cycles(dut):
    """Attach and detach, cycle-exact from the port. `TermSelect` is driven
    at a falling edge; the next two rising edges R1 and R2 clock it through
    its first and second flop, and one sample is taken after each rising
    edge. `pullup_en` therefore reads `[old, new, new, new]`: not one cycle
    early (the sample after R1 is still `old`) and not late (the one after
    R2 is already `new`). The link asserts `TermSelect` to attach
    (`pullup_en` rises) and deasserts it to detach (`pullup_en` falls).

    `OpMode == 2'b01` (non-driving) disables the line drivers, not the
    pull-up -- a non-driving device is still attached -- so it is checked
    not to move `pullup_en` either."""
    await _start_test(dut)
    assert int(dut.pullup_en.value) == 1, (
        "TermSelect was held at 1 through reset; pullup_en should be 1"
    )

    samples = await _drive_then_sample_pullup_en(dut, dut.TermSelect, 0)
    assert samples == [1, 0, 0, 0], (
        f"detach: pullup_en {samples}, expected [1, 0, 0, 0]"
    )

    samples = await _drive_then_sample_pullup_en(dut, dut.TermSelect, 1)
    assert samples == [0, 1, 1, 1], (
        f"attach: pullup_en {samples}, expected [0, 1, 1, 1]"
    )

    await _drive_point(dut)
    dut.OpMode.value = 0b01
    samples = await _sample_pullup_en(dut, 4)
    assert samples == [1, 1, 1, 1], f"pullup_en moved under OpMode 2'b01: {samples}"
    dut.OpMode.value = 0b00
    await ClockCycles(dut.clk_utmi, 4)


@cocotb.test()
async def test_pullup_enable_through_reset_and_attach(dut):
    """`Reset` (active-high, asynchronous) drops `pullup_en` at once -- no
    `clk_144` edge is needed: it is read 0 before the end of the cycle in
    which `Reset` rose, with no rising edge in between -- and holds it low
    while asserted. On release it comes back by itself only if `TermSelect`
    is still 1, and not before four `clk_144` cycles have passed: the first
    rising edge after the release clocks the reset synchronizer's first
    flop, the second its second (releasing `rst_144_n`), the third
    `TermSelect`'s first flop and the fourth its second, so the six
    end-of-cycle samples after release read exactly `[0, 0, 0, 1, 1, 1]`. With
    `TermSelect` held at 0 through the same pulse the output stays 0 after
    release, and rises two cycles after `TermSelect` does -- the
    reset-then-attach sequence."""
    await _start_test(dut)
    assert int(dut.pullup_en.value) == 1

    async def pulse_reset_and_sample_release():
        """Assert `Reset` mid-cycle, check `pullup_en` has dropped before
        the next rising edge and stays low; release it mid-cycle and
        return the six end-of-cycle samples after the next six rising
        edges."""
        await _drive_point(dut)
        dut.Reset.value = 1
        # Read before the next rising edge: only an asynchronous assertion
        # can have dropped the output by here.
        await Timer(CLK144_PERIOD_PS // 2 - SAMPLE_BEFORE_EDGE_PS, unit="ps")
        assert int(dut.pullup_en.value) == 0, (
            "pullup_en did not drop within the cycle Reset was asserted"
        )
        assert await _sample_pullup_en(dut, 6) == [0] * 6, "pullup_en rose during reset"
        await _drive_point(dut)
        dut.Reset.value = 0
        return await _sample_pullup_en(dut, 6)

    # TermSelect still 1: back on the fourth cycle, neither earlier nor later.
    samples = await pulse_reset_and_sample_release()
    assert samples == [0, 0, 0, 1, 1, 1], (
        f"pullup_en after reset release with TermSelect = 1: {samples}"
    )

    # TermSelect held at 0: the output does not come back on release, and
    # rises two cycles after TermSelect does -- the reset-then-attach order.
    dut.TermSelect.value = 0
    await ClockCycles(dut.clk_144, 4)
    samples = await pulse_reset_and_sample_release()
    assert samples == [0] * 6, (
        f"pullup_en after reset release with TermSelect = 0: {samples}"
    )

    samples = await _drive_then_sample_pullup_en(dut, dut.TermSelect, 1)
    assert samples == [0, 1, 1, 1], f"attach after reset: {samples}"


@cocotb.test()
async def test_pullup_enable_is_held_through_suspend(dut):
    """`SuspendM` is active-low (Decision 4): `SuspendM == 0` commands the
    PHY into suspend and gates the line drivers, but a suspended device is
    still attached, so the pull-up stays on. `pullup_en` is sampled at every
    cycle of a suspend / resume sequence and must read 1 throughout, across
    the two-cycle `SuspendM` crossing in each direction.

    Paired with a positive control on the same stimulus, so a suspend that
    never reached the 144 MHz domain could not pass: while `SuspendM == 0`
    a packet offered to the TX port is acknowledged but never drives
    `tx_oe`/`tx_drive_en`, and after `SuspendM` returns to 1 the same
    packet is transmitted bit-exactly."""
    await _start_test(dut)
    assert int(dut.pullup_en.value) == 1
    scenario = scenarios.all_zeros_payload()
    data_bytes = scenarios.byte_stream_for_scenario(scenario)

    pullup = PullupEnableSampler(dut)
    pullup.start()
    try:
        dut.SuspendM.value = 0
        # Let the crossing settle before the first byte is offered, so the
        # driver gate is in place when the serializer starts.
        await ClockCycles(dut.clk_utmi, 4)
        suspended = DriverMonitor(dut)
        suspended.start()
        try:
            await _utmi_send_bytes(dut, data_bytes)
            await ClockCycles(dut.clk_144, BIT_STB_PERIOD_CYCLES * 40)
        finally:
            suspended.stop()
        assert not suspended.saw_oe, (
            "positive control failed: tx_oe asserted while SuspendM == 0, so the "
            "suspend stimulus did not reach the 144 MHz domain"
        )
        assert not suspended.saw_drive_en, "tx_drive_en asserted while SuspendM == 0"
        assert set(pullup.samples) == {1}, (
            f"pullup_en left 1 during suspend: {pullup.samples}"
        )

        dut.SuspendM.value = 1
        await ClockCycles(dut.clk_utmi, 4)
        resumed = DriverMonitor(dut)
        resumed.start()
        try:
            send = cocotb.start_soon(_utmi_send_bytes(dut, data_bytes))
            observed = await collect_tx_line_states(dut, dut.clk_144)
            await send
        finally:
            resumed.stop()
        assert resumed.saw_oe, "driving did not resume once suspend lifted"
        assert observed == scenario.states, (
            "packet was not transmitted correctly after resume"
        )
        assert set(pullup.samples) == {1}, (
            f"pullup_en left 1 across suspend/resume: {pullup.samples}"
        )
    finally:
        pullup.stop()


# ---------------------------------------------------------------------------
# 5. CDC structure: synchronizer depth, and one byte per TxReady.
# ---------------------------------------------------------------------------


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


@cocotb.test()
async def test_txready_is_exactly_one_utmi_cycle_per_byte(dut):
    """Decision 4's handshake semantics: one `TxReady` per byte consumed.
    A plain level synchronizer on the serializer's own `TxReady` would
    present it for 2-3 consecutive `clk_utmi` cycles (an 83.33 ns bit time
    against a 33.33 ns clock), so this checks the property that would
    break: exactly one acknowledge per byte, each exactly one cycle wide,
    and successive acknowledges no closer than the 8-bit-time byte
    interval (20 UTMI cycles)."""
    await _start_test(dut)
    scenario = scenarios.all_zeros_payload()
    data_bytes = scenarios.byte_stream_for_scenario(scenario)

    ack_times = []
    send = cocotb.start_soon(_utmi_send_bytes(dut, data_bytes, ack_times=ack_times))
    observed = await collect_tx_line_states(dut, dut.clk_144)
    await send

    assert observed == scenario.states, "packet was not transmitted correctly"
    assert len(ack_times) == len(data_bytes), (
        f"{len(ack_times)} TxReady acknowledges for {len(data_bytes)} bytes"
    )
    # One cycle wide: no two acknowledges on adjacent cycles.
    gaps = [b - a for a, b in zip(ack_times, ack_times[1:])]
    assert all(gap > 1 for gap in gaps), (
        f"TxReady asserted on consecutive clk_utmi cycles: {ack_times!r}"
    )
    # 8 FS bit times == 666.7 ns == 20 clk_utmi cycles; allow one cycle of
    # slack for where the crossing lands relative to the UTMI clock edge.
    assert all(gap >= 19 for gap in gaps), (
        f"acknowledges closer together than one byte interval: {gaps!r}"
    )


# ---------------------------------------------------------------------------
# 6. Negative control on the handshake crossing.
# ---------------------------------------------------------------------------


@cocotb.test()
async def test_negative_control_over_advancing_link_corrupts_packet(dut):
    """Negative control for the `TxReady` crossing (issue #52's "a mutated
    synchronizer depth or handshake" -- the depth half is pinned by
    `test_control_input_synchronizer_depth_is_two`).

    A link controller that advances **three** bytes per acknowledge is
    exactly what a mis-designed 144 -> 30 MHz `TxReady` crossing would
    cause: the serializer's `TxReady` level is asserted for one 83.33 ns FS
    bit time, i.e. 2.5 periods of the 33.33 ns UTMI clock, so a plain
    2-flop *level* synchronizer would present it on 2-3 consecutive UTMI
    cycles and a conforming link would hand over 2-3 bytes for the single
    byte actually consumed.

    Driven against the correct RTL, this must produce a packet that does
    **not** match the reference -- proving the loopback/bit-exact
    comparisons above can actually fail, rather than passing by
    construction."""
    clocks = await _start_test(dut)
    scenario = scenarios.max_length_bulk_payload()
    data_bytes = scenarios.byte_stream_for_scenario(scenario)

    wire = LoopbackWire(dut)
    rx = RxMonitor(dut)
    wire.start()
    rx.start()
    try:
        send = cocotb.start_soon(_utmi_send_bytes(dut, data_bytes, bytes_per_ack=3))
        observed = await collect_tx_line_states(dut, dut.clk_144)
        await send
        await ClockCycles(dut.clk_utmi, 60)
    finally:
        rx.stop()
        wire.stop()

    assert observed != scenario.states, (
        "negative control did not fail: an over-advancing link produced the "
        "reference packet anyway"
    )
    assert bytes(rx.bytes) != data_bytes, (
        "negative control did not fail: the loopback still delivered the "
        "reference byte stream"
    )

    # Positive control on the same stimulus: the conforming link (one byte
    # per acknowledge) does reproduce it exactly.
    await _start_test(dut, clocks=clocks)
    data_bytes, observed, rx2 = await _run_loopback(dut, scenario)
    assert observed == scenario.states
    assert bytes(rx2.bytes) == data_bytes


# ---------------------------------------------------------------------------
# 6b. `TxValid` rising as a packet ends (issue #1069).
# ---------------------------------------------------------------------------
#
# The serializer samples `TxValid` once per byte, on a bit-time edge. If it
# samples 0 (end of packet) and the next packet's `TxValid` arrives just
# after, no byte was taken, so no `TxReady` may answer it. These ports-only
# checks put the next packet's `TxValid` on every `clk_utmi` cycle around
# the end of the first packet, at every clock alignment.

# The alignment sweep needs the two clocks in an exact 4.8 ratio, which the
# whole-picosecond periods above are not: 6945 ps x 24 == 33336 ps x 5.
_SWEEP_CLK144_PS = 6945
_SWEEP_CLK_UTMI_PS = 33336
_SWEEP_ALIGNMENTS = 12  # `clk_utmi` starts 0..11 `clk_144` periods late

_SWEEP_FIRST_PACKETS = (
    bytes([0xD2]),
    bytes([0xFF]),
    bytes([0xC3, 0x00, 0x00, 0x00]),
    bytes([0xC3, 0xF8, 0xFF]),
)
_SWEEP_SECOND_PACKET = bytes([0x4B, 0x5A])

_SWEEP_MAX_GAP = 64  # clk_utmi cycles; ample for the packets to separate
# Gaps swept around the merged/separate boundary found at alignment 0.
_SWEEP_BELOW = 5
_SWEEP_ABOVE = 4


async def _run_back_to_back(dut, clocks, alignment, first, second, gap):
    """Send `first`, hold `TxValid` low for `gap` `clk_utmi` cycles, send
    `second`. Returns the new clock tasks, the line states of every packet
    seen on the pads, and the number of `clk_utmi` cycles with `TxReady`."""
    for task in clocks:
        task.cancel()
    dut.Reset.value = 1
    dut.clk_144.value = 0
    dut.clk_utmi.value = 0
    await Timer(100, unit="ns")
    clock_144 = cocotb.start_soon(
        Clock(dut.clk_144, _SWEEP_CLK144_PS, unit="ps",
              period_high=_SWEEP_CLK144_PS // 2).start()
    )
    if alignment:
        await Timer(alignment * _SWEEP_CLK144_PS, unit="ps")
    clock_utmi = cocotb.start_soon(
        Clock(dut.clk_utmi, _SWEEP_CLK_UTMI_PS, unit="ps",
              period_high=_SWEEP_CLK_UTMI_PS // 2).start()
    )
    # `Reset` must be released a fixed time after `clk_144` starts, not after
    # `clk_utmi` does: otherwise the serializer's bit strobe moves with
    # `clk_utmi` and all 12 alignments are the same run.
    await Timer((_SWEEP_ALIGNMENTS - alignment) * _SWEEP_CLK144_PS, unit="ps")
    await _reset_dut(dut)

    sent = []
    ready = []

    async def _collect_packets():
        while True:
            sent.append(await collect_tx_line_states(dut, dut.clk_144))

    async def _count_ready():
        while True:
            await RisingEdge(dut.clk_utmi)
            await ReadOnly()
            if dut.TxReady.value:
                ready.append(1)

    watchers = [cocotb.start_soon(_collect_packets()), cocotb.start_soon(_count_ready())]
    try:
        await _utmi_send_bytes(dut, first)
        await ClockCycles(dut.clk_utmi, gap)
        await _utmi_send_bytes(dut, second)
        # Longer than the second packet's tail (last byte, stuffing, EOP).
        await ClockCycles(dut.clk_utmi, 60)
        assert not int(dut.tx_oe.value), "transmitter still driving after the tail"
    finally:
        for task in watchers:
            task.cancel()
    return (clock_144, clock_utmi), sent, len(ready)


@cocotb.test()
async def test_txvalid_rising_as_a_packet_ends_loses_no_byte(dut):
    """Sweep the idle gap across the end of a first packet, at all 12
    `clk_144` / `clk_utmi` alignments. Each run must put on the pads either
    one packet holding both byte strings (the gap was too short to end the
    first) or the two packets, each starting with its own first byte, and
    must pulse `TxReady` exactly once per transmitted byte.

    The gaps swept are found, not written down: per first packet, bisect at
    alignment 0 for the shortest gap that gives two packets, then sweep
    around it. Every alignment must show both outcomes, so a window that
    stopped straddling the end of the packet fails the test."""
    clocks = await _start_clocks(dut)
    second = _SWEEP_SECOND_PACKET
    failures = []
    for first in _SWEEP_FIRST_PACKETS:
        merged, separate = 1, _SWEEP_MAX_GAP
        while separate - merged > 1:
            gap = (merged + separate) // 2
            clocks, sent, _ = await _run_back_to_back(dut, clocks, 0, first, second, gap)
            if len(sent) == 1:
                merged = gap
            else:
                separate = gap

        one = [packets.build_byte_stream(first + second)]
        two = [packets.build_byte_stream(first), packets.build_byte_stream(second)]
        for alignment in range(_SWEEP_ALIGNMENTS):
            counts = set()
            for gap in range(separate - _SWEEP_BELOW, separate + _SWEEP_ABOVE + 1):
                clocks, sent, acks = await _run_back_to_back(
                    dut, clocks, alignment, first, second, gap
                )
                counts.add(len(sent))
                if sent not in (one, two) or acks != len(first) + len(second):
                    failures.append(
                        f"first={first.hex()} alignment={alignment} gap={gap}: "
                        f"{len(sent)} packet(s), {[len(p) for p in sent]} line "
                        f"states, {acks} TxReady"
                    )
            assert counts == {1, 2}, (
                f"first={first.hex()} alignment={alignment}: the gaps swept "
                f"do not straddle the end of the packet ({counts!r})"
            )
    assert not failures, (
        f"{len(failures)} runs lost or invented a byte:\n" + "\n".join(failures)
    )


# ---------------------------------------------------------------------------
# 7. The pad-side receive interface: bit timing and the bit level come from
#    `rxd` (issue #866, spec/decision-records/0015).
# ---------------------------------------------------------------------------
#
# USB 2.0 section 7.1.4.1: "A differential input receiver must be used to
# accept the USB data signal", with the single-ended receivers in addition.
# `rxd` is the differential receiver's output (1 for J, `design/README.md`);
# `dp`/`dm` are the single-ended pair, which the receive path still reads
# for the J/K qualification of each sampled cell, SE0 and EOP, bus reset,
# suspend and `LineState`. Three things are checked at the ports:
#
#   (a) the pair on its own recovers nothing -- the data path listens to
#       `rxd` (`test_single_ended_pair_alone_recovers_nothing`);
#   (b) a packet is received exactly however the pair is displaced against
#       `rxd`, up to the skew the decision record tolerates: the measured
#       cases below, the 14 ns both-low interval of section 7.1.4.1, and a
#       sweep of +/- 1, 2 and 3 `clk_144` cycles;
#   (c) `rxd`'s level while the line is SE0, which the receiver does not
#       define, is not relied on: EOP is recognised whether `rxd` holds, or
#       reads K through the SE0 pair and re-anchors the sampler on exit.
#
# The stimulus is `usbfs.transceiver.SplitReceiverTransceiver`: `rxd`
# switches at the differential crossover (the start of each bit cell) and
# the pair switches `ReceiverSkew` later or earlier. Every test reads the
# driven `events` back and asserts the displacement it asked for was driven,
# so a model that quietly stopped displacing fails rather than passes.
#
# Measured cases: the four corners `docs/bit-sync-budget.md` section 7 names
# from `sim/receiver-edge-skew/records/20261221-193725-dbac1c8.md`, in ns
# against RXD's crossing (positive: the single-ended output switches after
# RXD), and the per-direction extremes of that record's widest stimulus
# (20 ns edges, 2.0 V crossover) over its 45 corners. The measurements end
# at 3.3 V receiver outputs with 50 fF; no level shifter or interconnect is
# in them. All are port-level, so they also run on the gate-level and
# SDF-annotated netlists (`flow/postlayout_verify_utmi_top.py`).

CLK144_PERIOD_NS = CLK144_PERIOD_PS / 1000.0  # 6.944 ns

# spec/decision-records/0015: each single-ended output may switch up to
# three clk_144 cycles after `rxd`, and no earlier than three cycles before
# it. Inside the RTL's own bounds (six cycles late, five early) by a cycle
# on each side, and above every measured offset (13.48 ns, 1.9 cycles).
SKEW_TOLERANCE_CYCLES = 3

# USB 2.0 section 7.1.4.1: the single-ended receivers may both read low
# (below VIH) for up to 14 ns (TFST) at a full-speed transition, and the
# receiver logic must not interpret that as an SE0.
TFST_NS = 14.0

_MEASURED_SKEW = {
    # Largest late offsets: RXDM 13.48 ns and RXDP 11.03 ns after RXD; the
    # pair reads both high for 16.2 ns (J -> K) and 16.4 ns (K -> J).
    "ss_n40c_3v00_e20_c2p0": ReceiverSkew(
        rxdp_fall=11.0304, rxdm_rise=-5.1939, rxdp_rise=-2.9572, rxdm_fall=13.4796),
    # Largest early offset: RXDM 6.40 ns before RXD in J -> K.
    "sf_n40c_3v00_e20_c2p0": ReceiverSkew(
        rxdp_fall=9.7985, rxdm_rise=-6.4043, rxdp_rise=-3.2702, rxdm_fall=12.9320),
    # The record's only both-low case: 2.56 ns, in both directions.
    "fs_100c_3v60_e20_c1p3": ReceiverSkew(
        rxdp_fall=-0.8153, rxdm_rise=1.7496, rxdp_rise=1.5315, rxdm_fall=-1.0331),
    "tt_27c_3v30_e20_c2p0": ReceiverSkew(
        rxdp_fall=6.6562, rxdm_rise=-4.2168, rxdp_rise=-2.7999, rxdm_fall=8.0737),
    "tt_27c_3v30_e4_c1p3": ReceiverSkew(
        rxdp_fall=2.2585, rxdm_rise=-0.6022, rxdp_rise=0.1426, rxdm_fall=3.0573),
}

_ENVELOPE_SKEW = {
    # Every offset of the 20 ns / 2.0 V stimulus lies between these two.
    "e20_c2p0_latest": ReceiverSkew(
        rxdp_fall=11.0304, rxdm_rise=-2.5733, rxdp_rise=-1.6655, rxdm_fall=13.4796),
    "e20_c2p0_earliest": ReceiverSkew(
        rxdp_fall=4.3700, rxdm_rise=-6.4043, rxdp_rise=-4.2972, rxdm_fall=5.0374),
}

# Both single-ended outputs read low for TFST_NS at every transition: the
# falling one switches with RXD, the rising one 14 ns later.
_TFST_SKEW = ReceiverSkew(rxdp_fall=0.0, rxdm_rise=TFST_NS,
                          rxdp_rise=TFST_NS, rxdm_fall=0.0)


def _rxactive_assertions(trace):
    """How many separate intervals of True the trace holds."""
    return sum(1 for prev, now in zip([False] + list(trace), trace) if now and not prev)


async def _receive_from_split_pair(dut, states, skew, rxd_se0="hold", idle_bit_times=4):
    """Drive one packet between idle intervals with the single-ended pair
    displaced by `skew` against `rxd`; return the stopped RX monitor and the
    transceiver (its `events` and `cell_starts` are the driven stimulus)."""
    tx = SplitReceiverTransceiver(dut.dp, dut.dm, dut.rxd, skew=skew, rxd_se0=rxd_se0)
    rx = RxMonitor(dut)
    rx.start()
    try:
        await tx.drive_idle(idle_bit_times)
        await tx.drive_states(states)
        await tx.drive_idle(idle_bit_times)
        await ClockCycles(dut.clk_utmi, 40)
    finally:
        rx.stop()
    return rx, tx


def _assert_packet_received(name, rx, data_bytes):
    assert bytes(rx.bytes) == data_bytes, f"{name}: byte mismatch, got {rx.bytes!r}"
    assert not rx.saw_error, f"{name}: unexpected RxError"
    intervals = _rxactive_assertions(rx.active_trace)
    assert intervals == 1, (
        f"{name}: RxActive formed {intervals} intervals, expected exactly one "
        "(a both-low interval taken for an EOP would end the packet early)")


def _cell_writes(tx, cell):
    """The driven writes that establish bit cell `cell`:
    `{signal: (time_ns, value)}`, signals that did not change left out."""
    return {signal: (t_ns, value) for t_ns, signal, value, c in tx.events if c == cell}


def _data_transitions(tx):
    """`(cell, writes)` for every driven J <-> K transition: the cells in
    which `rxd`, `dp` and `dm` all changed."""
    found = []
    for cell in range(len(tx.cell_starts)):
        writes = _cell_writes(tx, cell)
        if "rxd" in writes and "dp" in writes and "dm" in writes:
            found.append((cell, writes))
    return found


def _assert_displaced(tx, skew, name):
    """Every J <-> K transition of the driven stimulus moved each
    single-ended output by its `ReceiverSkew` offset against `rxd`."""
    transitions = _data_transitions(tx)
    for k, writes in transitions:
        for signal in ("dp", "dm"):
            t_ns, value = writes[signal]
            offset = t_ns - writes["rxd"][0]
            expected = skew.offset(signal, None, value)
            assert abs(offset - expected) < 0.002, (
                f"{name}: cell {k}, {signal} written {offset:.4f} ns from rxd, "
                f"expected {expected:.4f} ns"
            )
    assert transitions, f"{name}: the stimulus drove no J <-> K transition"


@cocotb.test()
async def test_single_ended_pair_alone_recovers_nothing(dut):
    """`rxd` is the recovery source: held at idle J, it delivers no
    transition, and a full packet on `dp`/`dm` alone is not received -- no
    SOP lock, no byte, no error. Paired with a positive control on each
    half: the same packet on `dp`/`dm` does reach the DUT (`LineState`
    reports K and SE0 as driven), and the same packet with `rxd` beside
    the pair is received byte-exact."""
    await _start_test(dut)
    scenario = scenarios.all_zeros_payload()
    data_bytes = scenarios.byte_stream_for_scenario(scenario)

    class LineStateSampler(Monitor):
        def __init__(self):
            super().__init__(dut)
            self.values = set()

        async def _run(self):
            while True:
                await RisingEdge(self.dut.clk_utmi)
                await ReadOnly()
                self.values.add(int(self.dut.LineState.value))

    dut.rxd.value = 1  # the differential receiver keeps reading idle J
    line = LineStateSampler()
    line.start()
    try:
        rx = await drive_and_receive(
            dut, scenario.states, transceiver=IdealTransceiver(dut.dp, dut.dm)
        )
    finally:
        line.stop()

    assert rx.bytes == [], f"a packet on dp/dm alone was received: {rx.bytes!r}"
    assert not rx.saw_active, "RxActive asserted with rxd held at J"
    assert not rx.saw_error, "RxError asserted with rxd held at J"
    # Positive control, stimulus half: the pair did carry the packet.
    assert {0b01, 0b00, 0b10} <= line.values, (
        f"LineState never saw the driven K / SE0 / J: {sorted(line.values)}"
    )

    # Positive control, receive half: the same states with `rxd` beside them.
    rx2 = await drive_and_receive(dut, scenario.states)
    _assert_packet_received("ideal receiver", rx2, data_bytes)


@cocotb.test()
async def test_rxd_level_in_se0_is_not_relied_on(dut):
    """While the line is SE0, D+ and D- are equal and the differential
    receiver defines no output. EOP is recognised from the single-ended
    pair at the recovered bit centres whether `rxd` holds its last data
    level through the SE0 pair (no re-anchor: the sampler free-runs from
    the last J/K transition), or reads K there and so toggles at both SE0
    edges (re-anchor on entry and on exit). Driven after a J and after a K
    data cell, since what `rxd` holds depends on which one came last."""
    await _start_test(dut)
    j_then_eop = scenarios.all_zeros_payload()  # ... J, SE0, SE0, J
    k_then_eop = packets.build("DATA0", payload=[0xFF])  # ... K, SE0, SE0, J
    assert [s.value for s in j_then_eop.states[-4:]] == ["J", "SE0", "SE0", "J"]
    assert [s.value for s in k_then_eop[-4:]] == ["K", "SE0", "SE0", "J"]

    for rxd_se0 in ("hold", 0, 1):
        for name, states, expected in (
            ("J before EOP", j_then_eop.states,
             scenarios.byte_stream_for_scenario(j_then_eop)),
            ("K before EOP", k_then_eop,
             bits_to_bytes(packets.raw_field_bits("DATA0", payload=[0xFF]))),
        ):
            rx, _tx = await _receive_from_split_pair(
                dut, states, ReceiverSkew(), rxd_se0=rxd_se0
            )
            _assert_packet_received(f"rxd in SE0 {rxd_se0!r}, {name}", rx, expected)


def _make_displaced_edges_test(name, skew):
    async def _test(dut):
        await _start_test(dut)
        # Every cell a transition: the densest exposure to the displacement.
        scenario = scenarios.all_zeros_payload()
        rx, tx = await _receive_from_split_pair(dut, scenario.states, skew)
        _assert_displaced(tx, skew, name)
        _assert_packet_received(name, rx, scenarios.byte_stream_for_scenario(scenario))

    _test.__name__ = f"test_displaced_edges_{name}"
    _test.__qualname__ = _test.__name__
    _test.__doc__ = (
        f"The single-ended pair displaced against `rxd` ({name}): "
        f"{skew.rxdp_fall:+.4f} / {skew.rxdm_rise:+.4f} ns in J -> K, "
        f"{skew.rxdp_rise:+.4f} / {skew.rxdm_fall:+.4f} ns in K -> J. Received "
        f"byte-exact, one RxActive interval, no RxError."
    )
    return _test


for _name, _skew in {**_MEASURED_SKEW, **_ENVELOPE_SKEW}.items():
    globals()[f"test_displaced_edges_{_name}"] = cocotb.test()(
        _make_displaced_edges_test(_name, _skew)
    )


@cocotb.test()
async def test_both_lines_low_at_a_transition_is_not_an_eop(dut):
    """USB 2.0 section 7.1.4.1: at a full-speed transition the single-ended
    receivers may both read low for up to 14 ns (TFST), and the receiver
    logic must not interpret that as an SE0. Here every transition of the
    packet holds both lines low for the full 14 ns -- the falling output
    switches with `rxd`, the rising one 14 ns later -- and the packet is
    still received byte-exact with one RxActive interval and no RxError: no
    early EOP, no dropped bit."""
    assert _TFST_SKEW.both_low_jk() == TFST_NS
    assert _TFST_SKEW.both_low_kj() == TFST_NS
    await _start_test(dut)
    scenario = scenarios.all_zeros_payload()
    rx, tx = await _receive_from_split_pair(dut, scenario.states, _TFST_SKEW)

    # The stimulus really held both lines low for 14 ns at every J <-> K
    # transition of the packet.
    transitions = _data_transitions(tx)
    # One per J <-> K transition, from the idle J into SYNC's first K on.
    driven = [LineState.J] + list(scenario.states)
    expected_count = sum(
        1 for a, b in zip(driven, driven[1:])
        if a != b and {a, b} <= {LineState.J, LineState.K}
    )
    assert len(transitions) == expected_count, (len(transitions), expected_count)
    for _k, writes in transitions:
        low = abs(writes["dm"][0] - writes["dp"][0])
        assert abs(low - TFST_NS) < 0.002, f"both-low interval {low} ns"

    _assert_packet_received("14 ns both-low at every transition", rx,
                            scenarios.byte_stream_for_scenario(scenario))


# Five ways the single-ended pair can sit against `rxd` at a displacement
# of `o` ns, each within the record's tolerance of three cycles at
# o = 3 x 6.944 ns. "late" and "early" move the whole pair one way.
# "threshold below the crossover" is the measured pattern of
# `sim/receiver-edge-skew` at a 2.0 V crossover: each output falls after
# `rxd` and rises before it, so the pair reads both high across the
# transition; "threshold above" is its 1.3 V crossover pattern (both low).
# "D+ threshold below, D- early" is two receivers that disagree: D+ as in
# the measured pattern, D- early both ways, so the pair is complementary
# again before the next cell's sample. It is the one recovery from `dp`
# cannot take (negative control, `test_usb_utmi_top_dp_recovery.py`): in
# the others the mis-timed `dp` sample lands where the pair reads SE1 or
# SE0, is not J/K, and is thrown away.
_DISPLACEMENT_PATTERNS = {
    "late": lambda o: ReceiverSkew(o, o, o, o),
    "early": lambda o: ReceiverSkew(-o, -o, -o, -o),
    "threshold below the crossover": lambda o: ReceiverSkew(o, -o, -o, o),
    "threshold above the crossover": lambda o: ReceiverSkew(-o, o, o, -o),
    "D+ threshold below, D- early": lambda o: ReceiverSkew(o, -o, -o, -o),
}


@cocotb.test()
async def test_single_ended_displacement_within_three_cycles_is_received(dut):
    """The skew `spec/decision-records/0015` tolerates: each single-ended
    output switching one, two and three `clk_144` cycles from `rxd` -- the
    pair late, early, and with the falling output late and the rising one
    early (the measured pattern) and the reverse -- is received byte-exact.
    Three cycles late leaves three before the RTL's own six-cycle bound,
    three early leaves two before its five-cycle bound. The
    "D+ threshold below, D- early" case at three cycles is the negative
    control's stimulus: with recovery from `dp` it is not received
    (`verification/test_usb_utmi_top_dp_recovery.py`)."""
    await _start_test(dut)
    scenario = scenarios.all_zeros_payload()
    data_bytes = scenarios.byte_stream_for_scenario(scenario)
    for cycles in range(1, SKEW_TOLERANCE_CYCLES + 1):
        for pattern, make_skew in _DISPLACEMENT_PATTERNS.items():
            skew = make_skew(cycles * CLK144_PERIOD_NS)
            name = f"{pattern}, {cycles} cycles"
            rx, tx = await _receive_from_split_pair(dut, scenario.states, skew)
            _assert_displaced(tx, skew, name)
            _assert_packet_received(name, rx, data_bytes)
