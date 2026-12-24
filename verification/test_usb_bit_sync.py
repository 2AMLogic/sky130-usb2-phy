"""cocotb testbench for the opt-in 4x falling-edge capture schedule of
`rtl/usb_bit_sync.v` (`FALLING_EDGE_CAPTURE = 1`, issue #841).

The default 12x path is covered by `test_usb_rx.py` through `usb_rx_path`;
this bench elaborates the sampler alone at the 4x schedule, on the 48 MHz
reference the schedule is written for (four cycles per 12 Mb/s bit). Input to
`klt functional-verification` (see `request-usb-bit-sync.json`), not a pytest
module.

---------------------------------------------------------------------
Edge indexing
---------------------------------------------------------------------
Rising edges are numbered R0, R1, ... from reset release and F_k is the
falling edge between R_k and R_{k+1}. For a line transition, R0 is the first
rising edge whose first synchronizer stage captures the new level. The
schedule under test is:

  - bit j (j = 0..6) is the line level the falling-edge two-flop
    synchronizer takes at F_{R0 + 4j + 1};
  - the strobe for bit j, with that captured level beside it, is asserted
    for the cycle starting at R_{R0 + 4j + 4}.

Every expectation below is written in those indices. R0 is derived from when
the bench drives the transition, never from a DUT internal: the sampler
records the driven line at every falling edge and the outputs at every rising
edge, so an expected value is `line_at_falling[edge]` for a stimulus-derived
edge, and each strobe is checked together with the data it carries.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge, Timer

CLK_PERIOD_PS = 20833  # 48 MHz reference; integer, so every edge lands on an exact time
CLK_HALF_PS = CLK_PERIOD_PS // 2
DELTA_PS = 1000  # a transition sits this far from the reference edge it straddles

J = (1, 0)
K = (0, 1)
SE0 = (0, 0)
SE1 = (1, 1)

# (bit_level, bit_is_jk) for each line state: dp, and dp ^ dm.
ENCODING = {J: (1, 1), K: (0, 1), SE0: (0, 0), SE1: (1, 0)}

RATIO = 4
MAX_CAPTURES = 7
REPORT_DELAY = RATIO  # strobe cycle = R0 + 4j + 4

ANCHOR_CYCLE = 29  # the rising reference edge the first transition straddles
SETTLE = 36  # cycles past the last capture the bench waits, to see nothing else

_clock_task = None


class Strobe:
    __slots__ = ("cycle", "level", "jk", "live_dp", "live_dm")

    def __init__(self, cycle, level, jk, live_dp, live_dm):
        self.cycle = cycle
        self.level = level
        self.jk = jk
        self.live_dp = live_dp
        self.live_dm = live_dm

    @property
    def dp_dm(self):
        """The captured pair, reconstructed as the consumer does."""
        return (self.level, self.level ^ self.jk)

    def __repr__(self):
        return f"Strobe(cycle={self.cycle}, dp/dm={self.dp_dm}, live=({self.live_dp},{self.live_dm}))"


class Sampler:
    """Records the outputs once per rising edge and the driven line once per
    falling edge. After rising edge R_k, `cycle` is k + 1, `live[k]` is
    dp_sync/dm_sync during R_k..R_{k+1} and `line_at_falling[k]` is the driven
    level at F_k."""

    def __init__(self, dut):
        self.dut = dut
        self.cycle = 0
        self.strobes = []
        self.live = {}
        self.edge = {}
        self.line_at_falling = {}
        self.rxd_at_falling = {}
        self._task = None

    def start(self):
        self._task = cocotb.start_soon(self._run())

    def stop(self):
        if self._task is not None:
            self._task.cancel()
            self._task = None

    async def _run(self):
        dut = self.dut
        while True:
            await RisingEdge(dut.clk_144)
            self.cycle += 1
            await ReadOnly()
            k = self.cycle - 1
            strobe = int(dut.bit_strobe.value)
            level = int(dut.bit_level.value)
            jk = int(dut.bit_is_jk.value)
            live_dp = int(dut.dp_sync.value)
            live_dm = int(dut.dm_sync.value)
            self.live[k] = (live_dp, live_dm)
            self.edge[k] = int(dut.edge_detect.value)
            if strobe:
                self.strobes.append(Strobe(k, level, jk, live_dp, live_dm))
            await FallingEdge(dut.clk_144)
            await ReadOnly()
            self.line_at_falling[k] = (int(dut.dp.value), int(dut.dm.value))
            self.rxd_at_falling[k] = int(dut.rxd.value)


def stop_clock():
    global _clock_task
    if _clock_task is not None:
        _clock_task.cancel()
        _clock_task = None


def start_clock(dut):
    global _clock_task
    stop_clock()
    _clock_task = cocotb.start_soon(
        Clock(dut.clk_144, CLK_PERIOD_PS, unit="ps", period_high=CLK_HALF_PS).start()
    )


def set_line(dut, state):
    dut.dp.value = state[0]
    dut.dm.value = state[1]
    # The differential receiver's output as an ideal copy of D+ (issue #866):
    # the bench expects the same schedule whether the sampler recovers from
    # `dp` (request-usb-bit-sync.json) or from `rxd`
    # (request-usb-bit-sync-rxd.json).
    dut.rxd.value = state[0]


async def setup(dut, line=J):
    """Reset the DUT with `line` on the pads; returns a running Sampler whose
    cycle 0 is the first rising edge after reset release."""
    start_clock(dut)
    set_line(dut, line)
    dut.rst_144_n.value = 0
    await ClockCycles(dut.clk_144, 3)
    await RisingEdge(dut.clk_144)
    await Timer(DELTA_PS, unit="ps")
    dut.rst_144_n.value = 1
    sampler = Sampler(dut)
    sampler.start()
    return sampler


async def await_rising(sampler, index):
    """Return once rising edge `index` has passed and the sampler has recorded
    it. The sampler's read-only pass for that edge runs in the same timestep,
    so a brief timer lets it finish before the caller reads the record."""
    while sampler.cycle <= index:
        await RisingEdge(sampler.dut.clk_144)
        await ReadOnly()
    await Timer(1, unit="ps")


async def transition_before_edge(dut, sampler, state, edge):
    """Drive `state` DELTA_PS before rising edge `edge`, making that edge the
    first to capture it. Returns R0 == edge."""
    await await_rising(sampler, edge - 1)
    await FallingEdge(dut.clk_144)
    await Timer(CLK_HALF_PS - DELTA_PS, unit="ps")
    set_line(dut, state)
    await await_rising(sampler, edge)
    return edge


async def transition_after_edge(dut, sampler, state, edge):
    """Drive `state` DELTA_PS after rising edge `edge`. That edge still captures
    the old level, so the next one is the first to capture the new level.
    Returns R0 == edge + 1."""
    await await_rising(sampler, edge)
    await Timer(DELTA_PS, unit="ps")
    set_line(dut, state)
    await await_rising(sampler, edge + 1)
    return edge + 1


async def transition_rxd_held(dut, sampler, state, edge):
    """Drive `state` on the single-ended pair DELTA_PS before rising edge
    `edge`, leaving `rxd` where the last J or K put it. While D+ and D- are
    equal the differential receiver defines no output, and one with
    hysteresis holds its previous level, which depends on whether a J or a
    K came last."""
    await await_rising(sampler, edge - 1)
    await FallingEdge(dut.clk_144)
    await Timer(CLK_HALF_PS - DELTA_PS, unit="ps")
    dut.dp.value = state[0]
    dut.dm.value = state[1]
    await await_rising(sampler, edge)
    return edge


async def run_to(sampler, cycle):
    """Let the sampler run through rising edge `cycle`, then stop it."""
    await await_rising(sampler, cycle)
    sampler.stop()
    return sampler


def schedule(r0, sampler, count=MAX_CAPTURES):
    """The capture schedule anchored at R0, read off the driven line:
    (R0 + 4j + 4, level at F_{R0 + 4j + 1}) for j < count."""
    return [
        (r0 + RATIO * j + REPORT_DELAY, sampler.line_at_falling[r0 + RATIO * j + 1])
        for j in range(count)
    ]


def check_strobes(sampler, expected, label):
    """Exactly the `expected` (cycle, captured dp/dm) strobes, in order."""
    got = [(s.cycle, s.dp_dm) for s in sampler.strobes]
    assert got == expected, (
        f"{label}: strobes (cycle, captured dp/dm) differ\n  expected: {expected}\n  got:      {got}"
    )


def check_encoding(strobes, states, label):
    got = [(s.level, s.jk) for s in strobes]
    want = [ENCODING[state] for state in states]
    assert got == want, f"{label}: (bit_level, bit_is_jk) differ\n  expected: {want}\n  got:      {got}"


def check_idle(sampler, through_cycle, label):
    assert sampler.strobes == [], (
        f"{label}: unexpected strobes {sampler.strobes} through cycle {through_cycle}"
    )


@cocotb.test()
async def test_strobes_wait_for_a_transition_after_reset(dut):
    sampler = await setup(dut, J)
    await await_rising(sampler, 20)
    check_idle(sampler, 20, "idle J after reset")
    sampler = await run_to(sampler, 60)
    check_idle(sampler, 60, "idle J after reset")
    assert sampler.live[0] == J and sampler.live[60] == J, "dp_sync/dm_sync must idle at J"
    assert not any(sampler.edge.values()), "no edge_detect on an idle line"


@cocotb.test()
async def test_line_active_at_reset_release_is_an_observed_transition(dut):
    """The synchronizers reset to J, so a line already at K when reset releases
    is seen as a J -> K transition and anchors the schedule at cycle 0."""
    sampler = await setup(dut, K)
    sampler = await run_to(sampler, RATIO * MAX_CAPTURES + SETTLE)
    check_strobes(sampler, schedule(0, sampler), "reset into K")
    check_encoding(sampler.strobes, [K] * MAX_CAPTURES, "reset into K")
    assert sampler.live[0] == J, "dp_sync/dm_sync leave reset at J"
    assert [k for k, v in sampler.edge.items() if v] == [1], "the level change pulses edge_detect at cycle 1"


@cocotb.test()
async def test_seven_captures_transition_before_rising_edge(dut):
    sampler = await setup(dut, J)
    await await_rising(sampler, ANCHOR_CYCLE - 8)
    check_idle(sampler, ANCHOR_CYCLE - 8, "idle before the transition")
    r0 = await transition_before_edge(dut, sampler, K, ANCHOR_CYCLE)
    assert r0 == ANCHOR_CYCLE
    sampler = await run_to(sampler, r0 + RATIO * MAX_CAPTURES + SETTLE)
    check_strobes(sampler, [(r0 + RATIO * j + REPORT_DELAY, K) for j in range(MAX_CAPTURES)], "stable K")
    check_encoding(sampler.strobes, [K] * MAX_CAPTURES, "stable K")
    assert len(sampler.strobes) == MAX_CAPTURES, "a stable line must stop after seven captures"
    assert [k for k, v in sampler.edge.items() if v] == [r0 + 1], "one edge_detect pulse, the cycle after R0"
    assert sampler.live[r0] == J and sampler.live[r0 + 1] == K, (
        "dp_sync/dm_sync are the rising-edge two-flop synchronizer: the new level at R0 + 1"
    )
    assert all((s.live_dp, s.live_dm) == K for s in sampler.strobes)


@cocotb.test()
async def test_seven_captures_transition_after_rising_edge(dut):
    """The same transition DELTA_PS after the reference edge is captured one
    edge later, so the whole schedule moves out by one cycle."""
    sampler = await setup(dut, J)
    await await_rising(sampler, ANCHOR_CYCLE - 8)
    check_idle(sampler, ANCHOR_CYCLE - 8, "idle before the transition")
    r0 = await transition_after_edge(dut, sampler, K, ANCHOR_CYCLE)
    assert r0 == ANCHOR_CYCLE + 1
    sampler = await run_to(sampler, r0 + RATIO * MAX_CAPTURES + SETTLE)
    check_strobes(sampler, [(r0 + RATIO * j + REPORT_DELAY, K) for j in range(MAX_CAPTURES)], "stable K")
    assert len(sampler.strobes) == MAX_CAPTURES, "a stable line must stop after seven captures"
    assert [k for k, v in sampler.edge.items() if v] == [r0 + 1]


@cocotb.test()
async def test_reanchor_reports_the_captured_level_not_the_live_one(dut):
    """A second transition lands while the first anchor's bit 0 is still in
    flight. Bit 0 is still reported, carrying the level taken at F_{R0 + 1}
    although dp_sync/dm_sync have already moved on to J; the new anchor then
    runs its own seven captures. `side` picks which side of a rising edge each
    transition straddles, and R0 of the new anchor follows from it."""
    for side in ("before", "after"):
        sampler = await setup(dut, J)
        place = transition_before_edge if side == "before" else transition_after_edge
        r0 = await place(dut, sampler, K, ANCHOR_CYCLE)
        # Keep K on the pads through F_{R0 + 1}, then return to J straddling
        # R0 + 2: the new anchor is R0 + 2 when driving before that edge and
        # R0 + 3 when driving after it.
        rp = await place(dut, sampler, J, r0 + 2)
        first = (r0 + REPORT_DELAY, sampler.line_at_falling[r0 + 1])
        assert first[1] == K, f"{side}: the bench must keep K on the pads through F_{{R0 + 1}}"
        assert rp == r0 + (2 if side == "before" else 3)
        sampler = await run_to(sampler, rp + RATIO * MAX_CAPTURES + SETTLE)
        check_strobes(sampler, [first] + schedule(rp, sampler), f"re-anchor ({side})")
        check_encoding(sampler.strobes, [K] + [J] * MAX_CAPTURES, f"re-anchor ({side})")
        assert len(sampler.strobes) == MAX_CAPTURES + 1
        first_strobe = sampler.strobes[0]
        assert first_strobe.dp_dm == K
        assert (first_strobe.live_dp, first_strobe.live_dm) == J, (
            f"{side}: live dp_sync/dm_sync at the report cycle should already be J: {first_strobe}"
        )


@cocotb.test()
async def test_edge_cycle_capture_is_dropped_once_it_holds_the_new_level(dut):
    """The same two transitions, with the second one landing in the first
    half of the cycle before its R0. The anchor's bit 0 is again in flight in
    the cycle the transition is detected in, but the level it took at
    F_{R0 + 1} is now already J: reported, it would sample the new cell
    beside the re-anchored schedule's own first capture (issue #1000), so
    it is dropped. Driven after F_{R0 + 1} instead, the same capture holds
    K and is reported, as the test above expects."""
    for side in ("after R_(R0 + 1)", "before R_(R0 + 2)"):
        label = f"edge-cycle capture ({side})"
        sampler = await setup(dut, J)
        await await_rising(sampler, ANCHOR_CYCLE - 8)
        r0 = await transition_before_edge(dut, sampler, K, ANCHOR_CYCLE)
        new_level_first = side.startswith("after")
        if new_level_first:
            rp = await transition_after_edge(dut, sampler, J, r0 + 1)
            head = []
        else:
            rp = await transition_before_edge(dut, sampler, J, r0 + 2)
            head = [(r0 + REPORT_DELAY, K)]
        assert rp == r0 + 2
        assert sampler.line_at_falling[r0 + 1] == (J if new_level_first else K), (
            f"{label}: the bench must place the transition on the named side of F_{{R0 + 1}}"
        )
        sampler = await run_to(sampler, rp + RATIO * MAX_CAPTURES + SETTLE)
        check_strobes(sampler, head + schedule(rp, sampler), label)
        check_encoding(sampler.strobes, ([K] if head else []) + [J] * MAX_CAPTURES, label)
        assert len(sampler.strobes) == len(head) + MAX_CAPTURES
        assert [(s.cycle, s.dp_dm) for s in sampler.strobes[:len(head)]] == head


@cocotb.test()
async def test_reanchor_drops_a_pending_capture(dut):
    """A transition one cycle after the anchor arrives before bit 0 has been
    taken. That pending sample would sit half a cycle after the new anchor, so
    it is dropped: the new cell gets exactly its own seven captures, with no
    duplicate and nothing off its schedule."""
    for side in ("before", "after"):
        sampler = await setup(dut, J)
        place = transition_before_edge if side == "before" else transition_after_edge
        r0 = await place(dut, sampler, K, ANCHOR_CYCLE)
        # Before an edge: drive J before R0 + 1. After an edge: drive J just
        # after R0, whose capture lands at R0 + 1.
        rp = await place(dut, sampler, J, r0 + 1 if side == "before" else r0)
        assert rp == r0 + 1
        sampler = await run_to(sampler, rp + RATIO * MAX_CAPTURES + SETTLE)
        check_strobes(sampler, schedule(rp, sampler), f"pending capture dropped ({side})")
        assert len(sampler.strobes) == MAX_CAPTURES
        assert sampler.strobes[0].cycle == rp + REPORT_DELAY == r0 + 1 + REPORT_DELAY
        assert all(s.cycle != r0 + REPORT_DELAY for s in sampler.strobes), (
            f"{side}: the pending bit 0 must not be reported"
        )


@cocotb.test()
async def test_se0_se0_j_after_j_is_reconstructed(dut):
    """EOP after a J: J -> SE0 -> SE0 -> J. J -> SE0 toggles dp and anchors;
    the two SE0 cells carry no dp transition, so the running schedule samples
    them, and SE0 -> J re-anchors."""
    sampler = await setup(dut, J)
    await await_rising(sampler, ANCHOR_CYCLE - 8)
    r0 = await transition_before_edge(dut, sampler, SE0, ANCHOR_CYCLE)
    rp = await transition_before_edge(dut, sampler, J, r0 + 2 * RATIO)
    assert rp == r0 + 2 * RATIO
    sampler = await run_to(sampler, rp + RATIO * MAX_CAPTURES + SETTLE)
    eop = [(r0 + REPORT_DELAY, SE0), (r0 + RATIO + REPORT_DELAY, SE0)]
    check_strobes(sampler, eop + schedule(rp, sampler), "SE0 SE0 J after J")
    check_encoding(sampler.strobes, [SE0, SE0] + [J] * MAX_CAPTURES, "SE0 SE0 J after J")
    assert [s.dp_dm for s in sampler.strobes][:3] == [SE0, SE0, J]
    assert len(sampler.strobes) == 2 + MAX_CAPTURES


@cocotb.test()
async def test_se0_se0_j_after_k_is_reconstructed(dut):
    """EOP after a K: K -> SE0 -> SE0 -> J. K -> SE0 toggles dm only, so it does
    not re-anchor; the schedule anchored at J -> K samples both SE0 cells."""
    sampler = await setup(dut, J)
    await await_rising(sampler, ANCHOR_CYCLE - 8)
    r0 = await transition_before_edge(dut, sampler, K, ANCHOR_CYCLE)
    await transition_before_edge(dut, sampler, SE0, r0 + RATIO)
    await await_rising(sampler, r0 + 3 * RATIO - 1)
    assert [k for k, v in sampler.edge.items() if v] == [r0 + 1], "K -> SE0 toggles no dp: no re-anchor"
    rp = await transition_before_edge(dut, sampler, J, r0 + 3 * RATIO)
    assert rp == r0 + 3 * RATIO
    sampler = await run_to(sampler, rp + RATIO * MAX_CAPTURES + SETTLE)
    head = [
        (r0 + REPORT_DELAY, K),
        (r0 + RATIO + REPORT_DELAY, SE0),
        (r0 + 2 * RATIO + REPORT_DELAY, SE0),
    ]
    check_strobes(sampler, head + schedule(rp, sampler), "SE0 SE0 J after K")
    check_encoding(sampler.strobes, [K, SE0, SE0] + [J] * MAX_CAPTURES, "SE0 SE0 J after K")
    assert [s.dp_dm for s in sampler.strobes][:4] == [K, SE0, SE0, J]
    assert len(sampler.strobes) == 3 + MAX_CAPTURES


@cocotb.test()
async def test_all_four_line_states_are_reconstructed(dut):
    """J -> K -> SE1 -> SE0 -> J, one cell apart. Each step toggles dp, so each
    cell re-anchors and reports exactly one capture. SE1 and J share
    bit_level and differ in bit_is_jk; K and SE0 likewise."""
    sampler = await setup(dut, J)
    await await_rising(sampler, ANCHOR_CYCLE - 8)
    r0 = await transition_before_edge(dut, sampler, K, ANCHOR_CYCLE)
    r1 = await transition_before_edge(dut, sampler, SE1, r0 + RATIO)
    r2 = await transition_before_edge(dut, sampler, SE0, r1 + RATIO)
    r3 = await transition_before_edge(dut, sampler, J, r2 + RATIO)
    assert (r1, r2, r3) == (r0 + RATIO, r0 + 2 * RATIO, r0 + 3 * RATIO)
    sampler = await run_to(sampler, r3 + RATIO * MAX_CAPTURES + SETTLE)
    head = [(r0 + REPORT_DELAY, K), (r1 + REPORT_DELAY, SE1), (r2 + REPORT_DELAY, SE0)]
    check_strobes(sampler, head + schedule(r3, sampler), "four line states")
    states = [K, SE1, SE0] + [J] * MAX_CAPTURES
    check_encoding(sampler.strobes, states, "four line states")
    assert [s.dp_dm for s in sampler.strobes] == [K, SE1, SE0] + [J] * MAX_CAPTURES
    assert [(s.level, s.jk) for s in (sampler.strobes[3], sampler.strobes[1])] == [ENCODING[J], ENCODING[SE1]]
    assert len(sampler.strobes) == 3 + MAX_CAPTURES


@cocotb.test()
async def test_jk_qualification_is_the_single_ended_pair_not_rxd(dut):
    """The J/K qualification of a captured cell is the single-ended pair at
    the capture, `dp ^ dm`, whatever `rxd` reads. While the line is SE0 or
    SE1 the differential receiver defines no output and holds the level of
    the J or K that came last, so under RECOVER_FROM_RXD the captured level
    is `rxd`'s and `rxd ^ dm` would call two of the four cases a data cell:
    J -> SE0 (`rxd` still 1 beside dm 0) and K -> SE1 (`rxd` still 0 beside
    dm 1). Driven after a J and after a K, one cell into a running schedule
    so the equal state is sampled: every such strobe carries `bit_is_jk` 0.
    `rxd` is read back at each capture to show it really differed from D+.
    With RECOVER_FROM_RXD = 0 the invariant holds trivially and is checked
    alone, since `dp` is then the anchor and two of the four transitions
    re-anchor on it."""
    recover_from_rxd = int(dut.RECOVER_FROM_RXD.value) != 0
    # (data state the schedule is anchored in, equal state that follows):
    # `rxd` holds the first through the second.
    for anchor, equal in ((K, SE1), (K, SE0), (J, SE1), (J, SE0)):
        label = f"{anchor} -> {equal} with rxd held"
        sampler = await setup(dut, J)
        await await_rising(sampler, ANCHOR_CYCLE - 8)
        r0 = await transition_before_edge(dut, sampler, K, ANCHOR_CYCLE)
        if anchor is J:
            r0 = await transition_before_edge(dut, sampler, J, r0 + RATIO)
        re = await transition_rxd_held(dut, sampler, equal, r0 + RATIO)
        assert re == r0 + RATIO
        pulses = [k for k, v in sampler.edge.items() if v]
        sampler = await run_to(sampler, r0 + RATIO * MAX_CAPTURES + SETTLE)
        first = 0
        if recover_from_rxd:
            # rxd did not move, so nothing re-anchored: the schedule
            # anchored at r0 runs its seven captures, bit 0 the data state,
            # bits 1 to 6 the equal state. With a J anchor the K anchor
            # before it still reports its bit 0, the cycle r0 falls on.
            assert [k for k, v in sampler.edge.items() if v] == pulses, (
                f"{label}: an equal state with rxd held must not re-anchor"
            )
            in_flight = [r0] if anchor is J else []
            want = in_flight + [c for c, _ in schedule(r0, sampler)]
            # Only the cycles: the pair is not reconstructed from the
            # outputs here, because in the equal state the captured level
            # is `rxd`'s, not D+'s.
            assert [s.cycle for s in sampler.strobes] == want, (
                f"{label}: strobe cycles differ: {[s.cycle for s in sampler.strobes]}"
            )
            first = len(in_flight)
            assert len(sampler.strobes) == first + MAX_CAPTURES
            assert sampler.strobes[first].dp_dm == anchor, f"{label}: bit 0 is the data state"
        for s in sampler.strobes:
            capture = s.cycle - REPORT_DELAY + 1
            dp, dm = sampler.line_at_falling[capture]
            assert s.jk == (dp ^ dm), (
                f"{label}: strobe at R{s.cycle} captured dp/dm ({dp},{dm}) with rxd "
                f"{sampler.rxd_at_falling[capture]} and reported bit_is_jk {s.jk}"
            )
        equal_strobes = [
            s for s in sampler.strobes
            if sampler.line_at_falling[s.cycle - REPORT_DELAY + 1][0]
            == sampler.line_at_falling[s.cycle - REPORT_DELAY + 1][1]
        ]
        assert equal_strobes, f"{label}: the equal state was never sampled"
        assert all(s.jk == 0 for s in equal_strobes), (
            f"{label}: an SE0 / SE1 cell was qualified as data: "
            f"{[(s.level, s.jk) for s in equal_strobes]}"
        )
        # The stimulus: `rxd` held the anchor's level through the equal
        # state (and so read the other way round from D+ in the J -> SE0
        # and K -> SE1 cases).
        held = 1 if anchor is J else 0
        assert all(
            sampler.rxd_at_falling[s.cycle - REPORT_DELAY + 1] == held
            for s in equal_strobes
        ), f"{label}: rxd did not hold {held} through the equal state"
