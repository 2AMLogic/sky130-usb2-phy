"""cocotb testbench for the UTMI digital top (issue #52):
`rtl/usb_utmi_top.v`, which instantiates `rtl/usb_tx_serializer.v` and
`rtl/usb_rx_path.v` unmodified and adds the TX-side 30 <-> 144 MHz CDC that
`spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md`
("decision record #9") Decision 3 specifies.

Like `test_usb_rx.py` / `test_usb_tx.py` / `test_usbfs_loopback.py`, this
file is *input* to `klt functional-verification` (see
`request-usb-utmi_top.json`), not a pytest module.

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
serializer's pad outputs only ever change on a `clk_144` edge). When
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

from monitors import Monitor, RxMonitor, collect_tx_line_states
from usbfs import packets, scenarios
from usbfs.transceiver import IdealTransceiver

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
    `clk_144` edge (see the module docstring)."""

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
        rx = RxMonitor(dut)
        rx.start()
        try:
            tx = IdealTransceiver(dut.dp, dut.dm)
            await tx.drive_idle(4)
            await tx.drive_states(scenario.states)
            await tx.drive_idle(4)
            await ClockCycles(dut.clk_utmi, 40)
        finally:
            rx.stop()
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
