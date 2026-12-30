"""Data-edge jitter tolerance of the FS receive path (issue #1005):
`rtl/usb_rx_path.v` with its data edges placed at chosen offsets from the
ideal bit grid (`verification/request-usb-rx-jitter.json`). Input to `klt
functional-verification`, not a pytest module; the helpers come from
`test_usb_rx`, imported for them alone.

---------------------------------------------------------------------
The limits, quoted
---------------------------------------------------------------------
Read on 2026-12-25 from usb.org's `usb_20_20250603.zip`, member
`usb_20.pdf` (sha256
d39698a33486c399124af92bd02e4f978fd9a836b5cf4e52e6e4633eb1d89f61):

  - Table 7-9, "Receiver Jitter:", "To Next Transition  TJR1" -18.5 ns
    to 18.5 ns and "For Paired Transitions  TJR2" -9 ns to 9 ns, "Note 8;
    Figure 7-51" (Note 8: "Measured at crossover point of differential
    data signals."). Figure 7-51 marks them as N * TPERIOD + TxJR1 between
    consecutive transitions and N * TPERIOD + TxJR2 between paired ones.
  - section 7.1.15.1: "Data receivers are required to decode differential
    data transitions that occur in a window plus and minus a nominal
    quarter bit cell from the nominal (centered) data edge position." ...
    "This requirement is derived in Table 7-4 and Table 7-5.  The tables
    assume a worst-case topology of five hubs between the host and device
    and the worst-case number of seven bits between transitions.  The
    derived numbers are rounded up for ease of specification."
  - Table 7-4 (full speed): "Receiver Jitter Budget" 20.0 ns next
    transition, 12.0 ns paired.

The quarter bit cell (20.83 ns) is read here as the rounded-up form of the
20.0 ns of Table 7-4, a bound on the time *between* two transitions, as
Table 7-9 states it. It is the widest next-transition figure in the text,
so it is driven beside TJR1. Read instead as each edge independently
displaced a quarter bit from a fixed grid, it would let a one-bit cell be
41.67 ns, which changes the interval by more than twice TJR1; this
receiver does not take that cell (`docs/bit-sync-budget.md`, section 9).

---------------------------------------------------------------------
Method
---------------------------------------------------------------------
Every data transition (SYNC through the last stuffed data cell) is written
at `k * TPERIOD + d`, `k` its bit cell and `d` its displacement, from one
pattern repeating over the transitions in order. Nothing accumulates, so
each interval is N * TPERIOD plus a known difference. `dp` and `dm` switch
with `rxd` (no receiver skew), so the sampler's condition on the recovery
line is what is measured. The EOP's SE0 and J stay on the grid: TJR is a
data-transition figure and the EOP has its own limits. Every test reads the
`rxd` transitions back from the pin and checks each against its intended
time.
"""

import cocotb
from cocotb.triggers import ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

from monitors import RxMonitor
from test_usb_rx import (
    CLK144_PERIOD_NS_NOMINAL,
    EOP_SWEEP_OFFSETS_PPM,
    EOP_SWEEP_PHASES,
    BusResetMonitor,
    _align_to_phase,
    _assert_received,
    _device_clock_periods,
    _packet_failure,
    start_test,
)
from usbfs import scenarios
from usbfs.linestate import LineState, to_dpdm
from usbfs.packets import EOP_STATES
from usbfs.timing import TimingConfig

TJR1_NS = 18.5  # Table 7-9, to next transition
TJR2_NS = 9.0  # Table 7-9, paired transitions
BUDGET_PAIRED_NS = 12.0  # Table 7-4, receiver budget, paired transitions
QUARTER_BIT_NS = 1000.0 / 12.0 / 4.0  # section 7.1.15.1

_NEXT_LIMITS_NS = (TJR1_NS, QUARTER_BIT_NS)
_STUFFED_RUN_BITS = 7

# Readback tolerance: writes are on the 1 ps grid.
_READBACK_TOL_PS = 2


def _patterns():
    """`(name, displacements_ns, next_ns, paired_ns)`: displacement pattern
    repeating over the data transitions, the next-transition difference it
    reaches and the largest paired one.

    - `on grid`: the control.
    - `alternating`: +J/2, -J/2 and its opposite, so each interval is J
      short or J long in one and the reverse in the other. Every one-bit
      cell, and every seven-bit run, is shortened at both ends.
    - `paired`: J and TJR2 at once, in all four rotations, so that each
      transition takes each place in the pattern. The 12 ns of Table 7-4's
      paired budget is driven the same way beside the quarter bit."""
    out = [("on grid", (0.0,), 0.0, 0.0)]
    for j in _NEXT_LIMITS_NS:
        h = j / 2
        for sign in (1, -1):
            out.append((f"alternating {sign * h:+.2f} ns", (sign * h, -sign * h), j, 0.0))
    for j, p in ((TJR1_NS, TJR2_NS), (QUARTER_BIT_NS, BUDGET_PAIRED_NS)):
        h = j / 2
        base = (h, -h, h - p, -h + p)
        for r in range(4):
            out.append((f"next {j:.2f} / paired {p:.0f} ns, rotation {r}",
                        base[r:] + base[:r], j, p))
    return out


def _scenarios():
    """A transition in every bit cell, and one with seven-bit runs."""
    return [scenarios.all_zeros_payload(n_bytes=2), scenarios.all_ones_payload(n_bytes=2)]


def _data_transitions(states):
    """Bit-cell indices of the J/K transitions before the EOP, from idle J."""
    out, prev = [], LineState.J
    for k, state in enumerate(states[:-len(EOP_STATES)]):
        if state != prev:
            out.append(k)
        prev = state
    return out


def _pattern_displacements(states, pattern):
    return {k: pattern[i % len(pattern)] for i, k in enumerate(_data_transitions(states))}


class _EdgeRecorder:
    """Simulation time (ps) of every change of `rxd`, read from the pin."""

    def __init__(self, signal):
        self.signal = signal
        self.times = []
        self._task = None

    def start(self):
        self._task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await self.signal.value_change
            self.times.append(round(get_sim_time(units="ps")))

    def stop(self):
        self._task.cancel()


async def _wait_until_ps(t_ps):
    now = round(get_sim_time(units="ps"))
    assert t_ps >= now, f"write scheduled {now - t_ps} ps in the past"
    if t_ps > now:
        await Timer(t_ps - now, unit="ps")


def _set_line(dut, state):
    dp, dm = to_dpdm(state)
    dut.dp.value = dp
    dut.dm.value = dm
    dut.rxd.value = dp


async def _receive_jittered(dut, states, disp_ns, phase, *, bit_ps, clk_ps, frac=None):
    """Drive one packet whose data transition in bit cell `k` is displaced
    by `disp_ns[k]`, and return `(rx monitor, reset monitor, EOP stamps,
    driven)`, `driven` being `{cell: (time_ps, time on the grid_ps)}` of
    the transitions read back from `rxd`.

    The first transition is at oversampling phase `phase` (as
    `test_usb_rx._receive_at_phase`, after the same EOP preamble); the grid
    is placed so that it is, whatever its displacement. With `frac =
    (cell, f)` the transition in that cell is instead put the fraction `f`
    of a clk_144 period after a rising edge."""
    transitions = _data_transitions(states)
    offsets = [k * bit_ps + round(disp_ns.get(k, 0.0) * 1000) for k in range(len(states))]

    mon, rst = RxMonitor(dut, packet_errors_only=True), BusResetMonitor(dut)
    rec = _EdgeRecorder(dut.rxd)
    mon.start()
    rst.start()
    try:
        _set_line(dut, LineState.J)
        await Timer(4 * bit_ps, unit="ps")
        await _align_to_phase(dut, 0, clk_ps)
        for state in EOP_STATES:
            _set_line(dut, state)
            await Timer(bit_ps, unit="ps")
        await _align_to_phase(dut, phase, clk_ps)
        t_first = round(get_sim_time(units="ps"))
        first = transitions[0]
        if frac is not None:
            await RisingEdge(dut.clk_144)
            t_rise = round(get_sim_time(units="ps"))
            cell, f = frac
            target = round(f * clk_ps)
            t_first = t_rise + 2 * clk_ps + (target - (offsets[cell] - offsets[first])) % clk_ps
        base = t_first - offsets[first]
        rec.start()
        for k, state in enumerate(states):
            # EOP_STATES' transitions are not in `disp_ns`: they stay on
            # the grid.
            await _wait_until_ps(base + offsets[k])
            _set_line(dut, state)
        t_j = base + offsets[len(states) - 1]
        await _wait_until_ps(base + len(states) * bit_ps)
        t_end = round(get_sim_time(units="ps"))
        await ReadOnly()
        rec.stop()
        await Timer(4 * bit_ps, unit="ps")
        for _ in range(30):
            await RisingEdge(dut.clk_utmi)
    finally:
        rst.stop()
        mon.stop()

    # Read back: the pin's changes before the EOP are the data transitions,
    # in order, each at its intended time.
    eop_start = base + offsets[len(states) - len(EOP_STATES)]
    data_times = [t for t in rec.times if t < eop_start]
    assert len(data_times) == len(transitions), (
        f"read back {len(data_times)} data transitions, drove {len(transitions)}"
    )
    driven = {}
    for k, t in zip(transitions, data_times):
        intended = base + offsets[k]
        assert abs(t - intended) <= _READBACK_TOL_PS, (
            f"cell {k}: transition at {t} ps, intended {intended} ps"
        )
        driven[k] = (t, base + k * bit_ps)
    return mon, rst, (t_j / 1000, t_end / 1000), driven


def _interval_errors(driven, step):
    """`{(bits, error_ps)}` over transitions `step` apart: the bit cells
    between them and how far the driven interval is from that many."""
    cells = sorted(driven)
    out = []
    for a, b in zip(cells, cells[step:]):
        (ta, ga), (tb, gb) = driven[a], driven[b]
        out.append((b - a, (tb - ta) - (gb - ga)))
    return out


@cocotb.test()
async def test_jitter_inside_the_limits_is_received(dut):
    """Every displacement pattern, at every oversampling phase, at nominal
    rate and both ends of the +/-2500 ppm tolerance (host and device offset
    in opposite directions), over both packets: byte-exact, one `RxActive`
    interval, no `RxError`, no `BusReset`."""
    patterns = _patterns()
    received = 0
    for host_ppm, device_ppm in EOP_SWEEP_OFFSETS_PPM:
        clk144_ns, clk_utmi_ns = await _device_clock_periods(device_ppm)
        await start_test(dut, clk144_ns, clk_utmi_ns)
        clk_ps = round(clk144_ns * 1000)
        bit_ps = round(TimingConfig(freq_offset_ppm=host_ppm).nominal_bit_period_ns() * 1000)
        for scenario in _scenarios():
            expected = scenarios.byte_stream_for_scenario(scenario)
            for name, pattern, next_ns, paired_ns in patterns:
                disp = _pattern_displacements(scenario.states, pattern)
                for phase in range(EOP_SWEEP_PHASES):
                    what = (f"{name}, {scenario.name}, phase {phase}/12, host "
                            f"{host_ppm:+.0f} ppm, clk_144 {device_ppm:+.0f} ppm")
                    mon, rst, stamps, driven = await _receive_jittered(
                        dut, scenario.states, disp, phase, bit_ps=bit_ps, clk_ps=clk_ps
                    )
                    nexts = _interval_errors(driven, 1)
                    pairs = _interval_errors(driven, 2)
                    for values, limit in ((nexts, next_ns), (pairs, paired_ns)):
                        worst = max(abs(e) for _bits, e in values) / 1000
                        assert abs(worst - limit) <= 0.005, (
                            f"{what}: drove {worst} ns of jitter, meant {limit} ns"
                        )
                    runs = {1}
                    if scenario.name == "all_ones_payload":
                        runs.add(_STUFFED_RUN_BITS)
                    assert runs <= {b for b, _e in nexts}, f"{what}: run lengths missing"
                    _assert_received(_packet_failure(mon, expected), rst, mon, stamps, what,
                                     clk144_ns)
                    received += 1
    wanted = len(EOP_SWEEP_OFFSETS_PPM) * len(_scenarios()) * len(patterns) * EOP_SWEEP_PHASES
    assert len(patterns) == 13 and wanted == 936, f"sweep is {wanted} cases"
    assert received == wanted, f"{received} of {wanted} cases driven"
    dut._log.info(f"jitter: {received} cases inside the limits received")


@cocotb.test()
async def test_stuffed_run_is_shortened_and_lengthened(dut):
    """The alternating pattern and its opposite give the seven-bit run of
    `all_ones_payload` and its one-bit cells both the short and the long
    interval, measured from the pin."""
    await start_test(dut)
    scenario = scenarios.all_ones_payload(n_bytes=2)
    seen = set()
    for sign in (1, -1):
        h = sign * QUARTER_BIT_NS / 2
        disp = _pattern_displacements(scenario.states, (h, -h))
        for phase in range(EOP_SWEEP_PHASES):
            _mon, _rst, _stamps, driven = await _receive_jittered(
                dut, scenario.states, disp, phase,
                bit_ps=round(TimingConfig().nominal_bit_period_ns() * 1000),
                clk_ps=round(CLK144_PERIOD_NS_NOMINAL * 1000),
            )
            seen |= {(b, round(e / 1000, 1)) for b, e in _interval_errors(driven, 1)}
    j = round(QUARTER_BIT_NS, 1)
    for bits in (1, _STUFFED_RUN_BITS):
        for err in (-j, j):
            assert (bits, err) in seen, f"no {bits}-bit interval off by {err} ns: {sorted(seen)}"


# ---------------------------------------------------------------------------
# The bound: how short a one-bit cell may be.
# ---------------------------------------------------------------------------

_SHORT_CELL_INDEX = 20  # a data transition well inside the packet
# Where the opening edge sits after a rising edge, in clk_144 periods: 24
# evenly spaced positions and one 7 ps either side of the edge itself, where
# the widest and the narrowest bound lie.
_SUBCYCLE_POSITIONS = (0.001, *((i + 0.5) / 24 for i in range(24)), 0.999)
_BOUND_WIDTHS_NS = tuple(52.0 - 0.25 * i for i in range(49))  # 52 .. 40 ns


async def _short_cell(dut, scenario, width_ns, phase, f):
    """Receive the packet with one one-bit cell `width_ns` wide, shortened
    equally at both ends, its opening edge `f` of a clk_144 period after a
    rising edge. Returns the failure, or None."""
    bit_ps = round(TimingConfig().nominal_bit_period_ns() * 1000)
    clk_ps = round(CLK144_PERIOD_NS_NOMINAL * 1000)
    transitions = _data_transitions(scenario.states)
    a, b = transitions[_SHORT_CELL_INDEX], transitions[_SHORT_CELL_INDEX + 1]
    assert b == a + 1, "not a one-bit cell"
    shrink = (bit_ps / 1000 - width_ns) / 2
    mon, _rst, _stamps, driven = await _receive_jittered(
        dut, scenario.states, {a: shrink, b: -shrink}, phase,
        bit_ps=bit_ps, clk_ps=clk_ps, frac=(a, f),
    )
    measured = (driven[b][0] - driven[a][0]) / 1000
    assert abs(measured - width_ns) <= 0.005, f"cell driven {measured} ns, meant {width_ns}"
    return _packet_failure(mon, scenarios.byte_stream_for_scenario(scenario))


@cocotb.test()
async def test_one_bit_cell_bound(dut):
    """Sweep one one-bit cell from 52 to 40 ns, at nominal rate, over the
    positions of its opening edge within a clk_144 period. The sampler takes the level of
    the sixth edge after the one that first captured the transition, 6 to 7
    cycles after it, so a cell wider than 7 cycles (48.6 ns) is taken at
    every position and one of 6 (41.7 ns) or less at none."""
    await start_test(dut)
    scenario = scenarios.all_zeros_payload(n_bytes=2)
    n = len(_SUBCYCLE_POSITIONS)
    passes = {}
    for width in _BOUND_WIDTHS_NS:
        results = [await _short_cell(dut, scenario, width, 0, f) is None for f in _SUBCYCLE_POSITIONS]
        passes[width] = sum(results)
    total = len(passes) * n
    assert total == 49 * 26, f"sweep is {total} cases"

    everywhere = [w for w in _BOUND_WIDTHS_NS if passes[w] == n]
    nowhere = [w for w in _BOUND_WIDTHS_NS if passes[w] == 0]
    somewhere = [w for w in _BOUND_WIDTHS_NS if passes[w] > 0]
    failing = [w for w in _BOUND_WIDTHS_NS if passes[w] < n]
    assert everywhere and nowhere and failing, "the sweep did not bracket the bound"
    narrowest_everywhere = min(w for w in everywhere if all(x < w for x in failing))
    widest_failing = max(failing)
    narrowest_somewhere = min(somewhere)
    widest_nowhere = max(nowhere)
    dut._log.info(
        f"bound: received at every position down to {narrowest_everywhere} ns; "
        f"widest cell lost anywhere {widest_failing} ns; narrowest received anywhere "
        f"{narrowest_somewhere} ns; widest lost everywhere {widest_nowhere} ns"
    )
    cycle = CLK144_PERIOD_NS_NOMINAL
    assert 7 * cycle - 0.5 <= narrowest_everywhere <= 7 * cycle + 0.5, narrowest_everywhere
    assert 6 * cycle - 0.5 <= widest_nowhere <= 6 * cycle + 0.5, widest_nowhere
    # The margin that leaves a one-bit cell covers every figure of the text.
    bit = TimingConfig().nominal_bit_period_ns()
    assert bit - narrowest_everywhere > QUARTER_BIT_NS


@cocotb.test()
async def test_one_bit_cell_past_the_bound_is_lost(dut):
    """Negative control: a 40 ns cell, shorter than 6 cycles at every rate,
    is not received byte-exact at any phase, while the same packet with
    that cell 64 ns (TJR1 short) is."""
    await start_test(dut)
    scenario = scenarios.all_zeros_payload(n_bytes=2)
    tried = 0
    for phase in range(EOP_SWEEP_PHASES):
        f = (phase + 0.5) / EOP_SWEEP_PHASES
        control = await _short_cell(dut, scenario, 1000 / 12 - TJR1_NS, phase, f)
        assert control is None, f"control, phase {phase}/12: {control}"
        failure = await _short_cell(dut, scenario, 40.0, phase, f)
        assert failure is not None, f"negative control did not fail at phase {phase}/12"
        tried += 1
    assert tried == EOP_SWEEP_PHASES
