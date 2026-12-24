"""Ideal DP/DM bus-functional model (cocotb). Layer 2: converts between
`LineState` sequences (`linestate.py`) and simulated DP/DM signals at USB
FS bit timing.

This module `import cocotb` at module scope and is only usable inside a
running cocotb simulation -- it is deliberately **not** imported by
`usbfs/__init__.py` or by `test_usbfs_model.py`, so the Layer 1/3 pytest
suite runs with no simulator installed. Import it explicitly from a cocotb
testbench (see `verification/test_usbfs_loopback.py`).

This is a *behavioral* model per spec/usb2-phy.md section 7: it drives and
samples logic-level 0/1 on whatever cocotb signal handles it is given, at
FS bit timing. It does not model driver output resistance, rise/fall
time, crossover voltage, or squelch thresholds -- see CLAUDE.md's
scope-discipline rule. The two adjustable non-ideality knobs
(`timing.TimingConfig`'s `freq_offset_ppm` / `bit_jitter_ns`) are the only
non-idealities modeled by `IdealTransceiver`, and both default to zero.

`SplitReceiverTransceiver` is the one other model here: it drives the
three receiver outputs of this PHY's pad-side receive interface -- the
differential receiver's `rxd` and the single-ended pair `dp`/`dm` -- from
one `LineState` sequence, with the single-ended pair's switching times
given as digital offsets against `rxd`'s. It is not an electrical model
either: the offsets are inputs, taken from the measured record
`sim/receiver-edge-skew` or from the tolerance a decision record states.
"""

from cocotb.triggers import ReadOnly, Timer
from cocotb.utils import get_sim_time

from .linestate import LineState, from_dpdm, to_dpdm
from .timing import TimingConfig


def _ns_to_timer(ns):
    # cocotb's Timer takes an int step count; use picoseconds so
    # non-integer-ns bit periods (83.33... ns nominal) don't get rounded
    # away to nothing.
    return Timer(round(ns * 1000), unit="ps")


async def _advance_ns(ns):
    """Wait `ns` of simulation time, or not at all when it rounds to less
    than a picosecond (cocotb rejects a zero Timer)."""
    ps = round(ns * 1000)
    if ps > 0:
        await Timer(ps, unit="ps")


class IdealTransceiver:
    """Drives and/or monitors a DP/DM pair. `drive_dp`/`drive_dm` are the
    cocotb signal handles this instance's `drive_*` methods write to;
    `sense_dp`/`sense_dm` (default: same as drive_*) are what
    `monitor_states()` reads. Separate handles let one instance drive a
    DUT's inputs while a second instance (or the same instance, for a
    pure loopback DUT) monitors the DUT's outputs -- see
    `test_usbfs_loopback.py` for both roles exercised in the same test.
    """

    def __init__(self, drive_dp, drive_dm, sense_dp=None, sense_dm=None, timing=None,
                 drive_rxd=None):
        self.drive_dp = drive_dp
        self.drive_dm = drive_dm
        self.sense_dp = sense_dp if sense_dp is not None else drive_dp
        self.sense_dm = sense_dm if sense_dm is not None else drive_dm
        self.timing = timing if timing is not None else TimingConfig()
        # The differential receiver's output, for a DUT whose receive path
        # takes it beside the single-ended pair (`rxd`, issue #866). The
        # ideal receiver copies D+: RXD reads 1 for J and 0 for K, and in
        # SE0 / SE1 it takes D+'s level, which is what a DUT that recovered
        # from `dp` alone always saw. None leaves the port to the testbench.
        self.drive_rxd = drive_rxd

    def _drive_state(self, state):
        dp, dm = to_dpdm(state)
        self.drive_dp.value = dp
        self.drive_dm.value = dm
        if self.drive_rxd is not None:
            self.drive_rxd.value = dp

    async def drive_states(self, states):
        """Drive one `LineState` per FS bit period, in order (including
        this instance's `timing` knobs)."""
        for state in states:
            self._drive_state(state)
            await _ns_to_timer(self.timing.next_bit_period_ns())

    async def drive_idle(self, bit_times=1):
        await self.drive_states([LineState.J] * bit_times)

    async def drive_state_for(self, state, ns):
        """Drive one `LineState` for a given time rather than a bit period
        (the timing knobs do not apply): an EOP's SE0 at a width that is
        not a whole number of bit cells, as a cable or a hub delivers it
        (USB 2.0 Table 7-9 lets a receiver see 82 ns)."""
        self._drive_state(state)
        await _ns_to_timer(ns)

    async def drive_reset(self, bit_times=1):
        """Hold SE0 -- USB 2.0 section 7.1.7.3 bus reset signaling. Bare
        line-driving primitive: this model does not itself assert any
        particular duration is "a reset" (that's the RX-path RTL's job to
        recognize); see `timing.RESET_DETECT_MIN_NS` for the device-side
        detection threshold this can be driven toward."""
        await self.drive_states([LineState.SE0] * bit_times)

    async def drive_suspend(self, bit_times=1):
        """Hold J (idle) -- USB 2.0 section 7.1.7.6 suspend signaling is
        continuous idle for >= `timing.SUSPEND_DETECT_MIN_NS`; see that
        constant's docstring for the same caveat as `drive_reset`."""
        await self.drive_idle(bit_times)

    async def sample_state(self):
        await ReadOnly()
        return from_dpdm(self.sense_dp.value, self.sense_dm.value)

    async def monitor_states(self, count):
        """Sample one `LineState` per *nominal* FS bit period (this
        instance's `timing.freq_offset_ppm`/`bit_jitter_ns` are not
        applied to the monitor's own sample clock -- they model the
        *driving* side's imperfection, which is what a fixed-nominal-rate
        observer, or a future RX-path RTL's recovered clock, needs to
        tolerate). The first sample lands at the bit-time midpoint, not
        on an edge."""
        await _ns_to_timer(self.timing.nominal_bit_period_ns() / 2)
        states = [await self.sample_state()]
        for _ in range(count - 1):
            await _ns_to_timer(self.timing.nominal_bit_period_ns())
            states.append(await self.sample_state())
        return states


class ReceiverSkew:
    """When each single-ended receiver output switches against the
    differential receiver's output, in nanoseconds -- one signed offset per
    line and direction, positive when the single-ended output switches after
    RXD. `rxdp_fall` is RXDP's offset when it falls (J -> K, and J -> SE0),
    `rxdp_rise` when it rises (K -> J, SE0 -> J); `rxdm_rise` is RXDM's when
    it rises (J -> K) and `rxdm_fall` when it falls (K -> J, K -> SE0). The
    names follow `sim/receiver-edge-skew`'s `off_dp_*` / `off_dm_*`.

    The pair reads both low (an SE0 indication) for `rxdm_rise - rxdp_fall`
    in J -> K and for `rxdp_rise - rxdm_fall` in K -> J, and both high (SE1)
    for the same differences the other way round, whenever the difference is
    positive -- the two intervals the record measures as `both_low_*` and
    `both_high_*`. All four offsets zero is the ideal receiver
    `IdealTransceiver` models."""

    __slots__ = ("rxdp_fall", "rxdp_rise", "rxdm_rise", "rxdm_fall")

    def __init__(self, rxdp_fall=0.0, rxdp_rise=0.0, rxdm_rise=0.0, rxdm_fall=0.0):
        self.rxdp_fall = rxdp_fall
        self.rxdp_rise = rxdp_rise
        self.rxdm_rise = rxdm_rise
        self.rxdm_fall = rxdm_fall

    def offset(self, line, old, new):
        if line == "dp":
            return self.rxdp_rise if new else self.rxdp_fall
        return self.rxdm_rise if new else self.rxdm_fall

    def both_low_jk(self):
        """The both-low interval of a J -> K transition, in ns."""
        return max(0.0, self.rxdm_rise - self.rxdp_fall)

    def both_low_kj(self):
        """The both-low interval of a K -> J transition, in ns."""
        return max(0.0, self.rxdp_rise - self.rxdm_fall)


class SplitReceiverTransceiver:
    """Drives the three receiver outputs of the pad-side receive interface
    from one `LineState` sequence: `drive_rxd`, the differential receiver's
    output, switches at the differential crossover -- the start of the bit
    cell carrying the new state -- and `drive_dp` / `drive_dm`, the
    single-ended pair, switch `skew` (a `ReceiverSkew`) later or earlier.

    `rxd_se0` is what the differential receiver's output does while the
    line is SE0 or SE1, where D+ and D- are equal and the receiver defines
    no value: `"hold"` (the default) leaves it where the last J or K put
    it, `0` and `1` read it as K and as J. The receive path must not depend
    on it.

    Every write is recorded in `self.events` as
    `(time_ns, signal, value, cell)`: the simulation time, `signal` one of
    `"rxd"`, `"dp"`, `"dm"`, the value written and the index of the bit cell
    the write belongs to (the cell whose state it establishes, also when an
    early offset puts the write before that cell starts), in the order
    driven, across every `drive_states` call. The start time of every bit
    cell driven, in the same order, is in `self.cell_starts` (ns). A test
    measures from these rather than re-deriving a transition time from bit
    arithmetic."""

    def __init__(self, drive_dp, drive_dm, drive_rxd, skew=None, rxd_se0="hold",
                 timing=None, initial=LineState.J):
        if initial not in (LineState.J, LineState.K):
            raise ValueError("initial must be J or K: the line starts from a data state")
        if rxd_se0 not in ("hold", 0, 1):
            raise ValueError('rxd_se0 must be "hold", 0 or 1')
        self.drive_dp = drive_dp
        self.drive_dm = drive_dm
        self.drive_rxd = drive_rxd
        self.skew = skew if skew is not None else ReceiverSkew()
        self.rxd_se0 = rxd_se0
        self.timing = timing if timing is not None else TimingConfig()
        self.initial = initial
        self.events = []
        self.cell_starts = []
        self._state = initial  # the line state and `rxd` level last driven
        self._rxd = 1 if initial is LineState.J else 0

    def _rxd_level(self, state, current):
        if state is LineState.J:
            return 1
        if state is LineState.K:
            return 0
        return current if self.rxd_se0 == "hold" else self.rxd_se0

    async def drive_states(self, states, period_ns=None):
        """Drive one `LineState` per FS bit period, in order (including this
        instance's `timing` knobs). The whole write schedule is computed
        first, so a single-ended output that leads RXD is written before the
        cell boundary it belongs to; for that the sequence starts after a
        lead equal to the largest early offset. `period_ns` holds every cell
        for that time instead of a bit period."""
        dp, dm = to_dpdm(self._state)
        rxd = self._rxd
        first_cell = len(self.cell_starts)
        events = []
        cell_starts = []
        t = 0.0
        for cell, state in enumerate(states):
            cell_starts.append(t)
            new_dp, new_dm = to_dpdm(state)
            new_rxd = self._rxd_level(state, rxd)
            if new_rxd != rxd:
                events.append((t, 0, "rxd", new_rxd, first_cell + cell))
            if new_dp != dp:
                events.append((t + self.skew.offset("dp", dp, new_dp), 1, "dp", new_dp,
                               first_cell + cell))
            if new_dm != dm:
                events.append((t + self.skew.offset("dm", dm, new_dm), 2, "dm", new_dm,
                               first_cell + cell))
            dp, dm, rxd = new_dp, new_dm, new_rxd
            self._state, self._rxd = state, new_rxd
            t += self.timing.next_bit_period_ns() if period_ns is None else period_ns

        lead = max(0.0, -min((e[0] for e in events), default=0.0))
        base = get_sim_time(units="ns")
        self.cell_starts.extend(base + lead + t_k for t_k in cell_starts)
        handles = {"rxd": self.drive_rxd, "dp": self.drive_dp, "dm": self.drive_dm}
        # Same-time writes go out together, RXD first, before any clock edge
        # the timestep might carry.
        for t_ev, _order, signal, value, cell in sorted(events):
            await _advance_ns(base + t_ev + lead - get_sim_time(units="ns"))
            handles[signal].value = value
            self.events.append((get_sim_time(units="ns"), signal, value, cell))
        await _advance_ns(base + t + lead - get_sim_time(units="ns"))

    async def drive_idle(self, bit_times=1):
        await self.drive_states([LineState.J] * bit_times)

    async def drive_state_for(self, state, ns):
        """Drive one `LineState` for a given time rather than a bit period
        (the timing knobs do not apply): an EOP's SE0 at a width that is
        not a whole number of bit cells, as a cable or a hub delivers it
        (USB 2.0 Table 7-9 lets a receiver see 82 ns)."""
        await self.drive_states([state], period_ns=ns)


__all__ = ["IdealTransceiver", "ReceiverSkew", "SplitReceiverTransceiver"]
