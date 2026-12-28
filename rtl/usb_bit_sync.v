// usb_bit_sync.v -- the digital half of clock/data recovery (issue #13,
// block 1 + block 2): input synchronization plus a 12x-oversampled
// transition-tracking bit/edge synchronizer.
//
// Domain: 144 MHz recovery clock (clk_144), per
// spec/decision-records/0001-clocking-cdc-jitter-metric-and-pvt-envelope.md
// Decision 1/2. Implements spec/architecture.md's "Bit / edge
// synchronization logic" block.
//
// ---------------------------------------------------------------------
// Block 1 -- input synchronization
// ---------------------------------------------------------------------
// Three pad-level inputs arrive here, each asynchronous to clk_144 (a real
// chip pin, not a locally-generated signal): `dp` and `dm`, the single-ended
// D+ and D- receivers' digitized outputs, and `rxd`, the differential
// receiver's output (1 for J, `design/README.md`). A 2-flop synchronizer
// resolves metastability on each before any edge-sensitive logic touches
// it -- standard practice, independent of the CDC discipline table in the
// decision record above (that table governs the 144<->30 MHz *UTMI-side*
// boundary only; this is the *pad-level* input synchronizer feeding the
// 144 MHz domain itself).
//
// This module deliberately does **not** consume a separate `squelch`
// input. `spec/usb2-phy.md` section 6 assigns SE0/EOP detection to the
// differential receiver's own single-ended thresholds ("used for SE0/EOP
// detection"), not to the squelch/envelope detector -- squelch's role in
// USB PHYs is primarily HS signal-presence detection, out of scope for
// this FS-only issue.
//
// Which input carries the data is `RECOVER_FROM_RXD`
// (spec/decision-records/0015-pad-side-receive-interface.md, issue #866):
//
//   RECOVER_FROM_RXD = 1   Bit timing (every transition that re-anchors
//                          the phase counter) and the bit level come from
//                          `rxd`, as USB 2.0 section 7.1.4.1 requires: "A
//                          differential input receiver must be used to
//                          accept the USB data signal". The single-ended
//                          pair keeps what section 6 assigns it, read from
//                          `dp_sync`/`dm_sync` by the blocks after this
//                          one: the J/K qualification of each sampled cell
//                          (`bit_is_jk`), SE0 and EOP, bus reset, suspend
//                          and `LineState`. This is the Sky130 receive path.
//
//   RECOVER_FROM_RXD = 0   (the default) Both come from `dp`, as they did
//                          before that record. During J/K data signalling
//                          dp and dm are complementary, so a dp toggle
//                          marks every J<->K transition -- but a
//                          single-ended threshold is not the differential
//                          crossover, so the recovered bit timing then
//                          moves with the edge direction by the skew the
//                          receivers measure (`docs/bit-sync-budget.md`,
//                          sections 7 and 8). The default keeps this module as a
//                          consumer reuses it; it is built only as the
//                          negative control of the RXD path.
//
// `rxd`'s level while the line is SE0 or SE1 is not defined by the
// receiver (D+ and D- are equal). Nothing here depends on it: a cell
// sampled in either state has `bit_is_jk` 0 and is not decoded, and the
// sampler either re-anchors on an `rxd` toggle at an SE0 edge or free-runs
// to the same bit centres.
//
// ---------------------------------------------------------------------
// Block 2 -- bit/edge synchronizer (hard resync on every NRZI transition)
// ---------------------------------------------------------------------
// A free-running mod-`OVERSAMPLE_RATIO` phase counter tracks position
// within the current bit cell. Every clk_144 cycle in which the
// synchronized recovery line -- `rxd` or `dp`, per `RECOVER_FROM_RXD` --
// changes value (an NRZI transition) the counter is **hard-reset** to the
// reference position (this is "re-align on every transition" from the
// issue body, not a filtered/PLL-style tracking loop). Between transitions
// the counter free-runs at the local 144 MHz rate. `bit_strobe` pulses
// once per recovered bit period, coincident with `bit_level` sampling the
// line at `CENTER_PHASE` cycles after the last transition -- nominally
// the centre of the bit cell (CENTER_PHASE=6 of a 12-cycle bit period).
// `bit_is_jk` is sampled in the same cycle, from the single-ended pair.
// In idle the counter free-runs and still strobes, at whatever phase the
// last transition left it in; a strobe due in the very cycle a transition
// is detected is dropped, because it would take the new level at the start
// of its cell and the re-anchored counter would sample that cell again at
// its centre (issue #1000). The next strobe is the re-anchored one.
//
// Worst-case drift budget: bit stuffing (`rtl/usb_bit_destuffer.v`)
// guarantees a transition at least every **seven** bit times (six
// consecutive '1' data bits, no NRZI transition, followed by a mandatory
// stuffed '0'). Because every transition performs a *hard* resync (not an
// accumulating/filtered correction), timing error does not compound
// across multiple bit periods -- each resync discards all prior phase
// error and re-anchors to the just-observed edge. The quantity that
// matters is therefore the error accumulated over at most this single
// 7-bit-time (84 oversampling-cycle) gap, not over the whole packet. See
// `docs/bit-sync-budget.md` for the full numeric derivation (quantization
// error, host/device frequency-offset contribution over that 7-bit-time
// window, the PLL's own 12-UI accumulated-jitter budget from Decision 1 of
// the decision record above, and the receiver skew of section 7) and the
// measured first-failing offset from the cocotb sweep.
//
// ---------------------------------------------------------------------
// Opt-in 4x mode (FALLING_EDGE_CAPTURE = 1, issue #841)
// ---------------------------------------------------------------------
// A second capture schedule for a reference clock four cycles per bit
// (48 MHz for 12 Mb/s), where both rising-edge sample phases of a 4-cycle
// cell fail a phase budget that reserves the wire-jitter allowance at each
// eye edge. Transition detection stays on rising edges and data capture
// moves to falling edges. OVERSAMPLE_RATIO and CENTER_PHASE do not apply:
// the schedule is fixed at four cycles. The port list is unchanged.
//
// Edge indices, with R0 the first rising edge whose first synchronizer
// stage captures the transition and F_k the falling edge between R_k and
// R_(k+1):
//
//   * A separate two-flop synchronizer clocked on falling edges samples the
//     recovery line. Its stage 1 takes the line at F_k and its output
//     carries that level after F_(k+1).
//   * Bit j (j = 0..6) is the line level taken at F_(R0 + 4j + 1), one and
//     a half cycles into the cell. It is held in the capture register at
//     F_(R0 + 4j + 3) and reported, with bit_strobe, for the cycle starting
//     at R_(R0 + 4j + 4).
//   * Every transition re-anchors the schedule and drops a capture still in
//     flight, so the new cell is never reported twice or off its own
//     schedule. A capture still in flight whose cycle is the one the
//     transition is detected in is reported when it took the level before
//     the transition and dropped when it already holds the new one, which
//     happens when the transition falls in the first half of the cycle
//     before R0 (issue #1000). The schedule stops after seven captures
//     (bit stuffing).
//   * bit_level / bit_is_jk keep the default path's encoding, so {dp, dm}
//     at a strobe is {bit_level, bit_level ^ bit_is_jk}; dp_sync / dm_sync
//     remain the rising-edge synchronizer's continuously updated output.
//     With RECOVER_FROM_RXD = 1 the captured level is `rxd`'s, which
//     equals dp's in J and K and is the receiver's own reading in SE0 and
//     SE1; `bit_is_jk` is still the captured single-ended pair, `dp ^ dm`,
//     taken from a D+ capture of its own, so an SE0 or SE1 cell is not
//     data whatever `rxd` holds there.
`default_nettype none

module usb_bit_sync #(
    parameter integer OVERSAMPLE_RATIO     = 12,  // Decision 1: 144 MHz / 12 Mbps
    parameter integer CENTER_PHASE         = 6,   // sample point, cycles after an edge
    parameter integer FALLING_EDGE_CAPTURE = 0,   // 1: 4x falling-edge capture schedule
    parameter integer RECOVER_FROM_RXD     = 0    // 1: timing and bit level from rxd
) (
    input  wire clk_144,
    input  wire rst_144_n,

    // Raw pad-level inputs (the receivers' digitized outputs), async:
    // the single-ended D+/D- pair and the differential receiver's output.
    input  wire dp,
    input  wire dm,
    input  wire rxd,

    // Synchronized, continuously-updated 144 MHz-domain single-ended line
    // levels. Consumed by usb_linestate.v (LineState[1:0]) and
    // usb_rx_framer.v (EOP / bus-reset / suspend detection, which need the
    // raw line state at every bit_strobe or every cycle, not just the
    // decoded bit stream).
    output wire dp_sync,
    output wire dm_sync,

    // Recovered bit stream: bit_level is the sampled recovery line -- the
    // line at the recovered bit-cell centre in the default mode, the
    // falling-edge capture in 4x mode; bit_strobe pulses for exactly one
    // clk_144 cycle once per recovered bit period, the same cycle bit_level
    // and bit_is_jk are valid. usb_nrzi_decoder.v consumes all three.
    //
    // bit_is_jk: true when the sampled cell is a valid differential J or K
    // state (dp_sync != dm_sync) as opposed to SE0 (both 0, EOP/reset
    // signaling) or SE1 (both 1, illegal). NRZI encoding is defined only
    // over J/K -- SE0's "no transition" during EOP's two SE0 bit times
    // must never be handed to usb_nrzi_decoder.v as if it were data (doing
    // so double-counts SE0 bit cells as spurious decoded '1's/'0's feeding
    // usb_bit_destuffer.v's six-consecutive-ones counter, a real bug an
    // earlier draft of this module had no guard against).
    output reg  bit_strobe,
    output reg  bit_level,
    output reg  bit_is_jk,

    // One-cycle pulse the cycle a transition (candidate bit boundary) is
    // detected on the synchronized recovery line. Diagnostic / available
    // for a future SOP-search optimization; not required for correct NRZI
    // decode (usb_rx_framer.v locks SOP from the destuffed bit stream).
    output wire edge_detect
);

    // ---- block 1: 2-flop input synchronizer ----
    reg dp_ff1, dp_ff2, dp_ff2_d;
    reg dm_ff1, dm_ff2;

    always @(posedge clk_144 or negedge rst_144_n) begin
        if (!rst_144_n) begin
            dp_ff1   <= 1'b1;  // idle bus level (J: dp=1, dm=0)
            dp_ff2   <= 1'b1;
            dp_ff2_d <= 1'b1;
            dm_ff1   <= 1'b0;
            dm_ff2   <= 1'b0;
        end else begin
            dp_ff1   <= dp;
            dp_ff2   <= dp_ff1;
            dp_ff2_d <= dp_ff2;
            dm_ff1   <= dm;
            dm_ff2   <= dm_ff1;
        end
    end

    assign dp_sync = dp_ff2;
    assign dm_sync = dm_ff2;

    // ---- opt-in RXD recovery: the differential receiver's synchronizer ----
    // rxd_sync / rxd_edge are the rising-edge pair the phase counter and the
    // centre sample read; fe_rxd_sync is the falling-edge synchronizer's
    // output the 4x capture reads. The three wires and the rxd_ff* registers
    // are undriven in the default mode, where the constant selects below
    // take the dp path and nothing reads them.
    wire rxd_sync, rxd_edge, fe_rxd_sync;
    reg rxd_ff1, rxd_ff2, rxd_ff2_d;

    generate
        if (RECOVER_FROM_RXD != 0) begin : g_recover_from_rxd

            always @(posedge clk_144 or negedge rst_144_n) begin
                if (!rst_144_n) begin
                    rxd_ff1   <= 1'b1;  // idle bus level (J: RXD = 1)
                    rxd_ff2   <= 1'b1;
                    rxd_ff2_d <= 1'b1;
                end else begin
                    rxd_ff1   <= rxd;
                    rxd_ff2   <= rxd_ff1;
                    rxd_ff2_d <= rxd_ff2;
                end
            end

            assign rxd_sync = rxd_ff2;
            assign rxd_edge = rxd_ff2 ^ rxd_ff2_d;

            if (FALLING_EDGE_CAPTURE != 0) begin : g_falling_edge_sync
                reg rxd_f1, rxd_f2;

                always @(negedge clk_144 or negedge rst_144_n) begin
                    if (!rst_144_n) begin
                        rxd_f1 <= 1'b1;
                        rxd_f2 <= 1'b1;
                    end else begin
                        rxd_f1 <= rxd;
                        rxd_f2 <= rxd_f1;
                    end
                end

                assign fe_rxd_sync = rxd_f2;
            end
        end
    endgenerate

    assign edge_detect = (RECOVER_FROM_RXD != 0) ? rxd_edge : (dp_ff2 ^ dp_ff2_d);

    // ---- block 2: hard-resync phase counter ----
    localparam integer PHASE_W = 4;  // OVERSAMPLE_RATIO <= 16 for this width

    reg [PHASE_W-1:0] phase;

    always @(posedge clk_144 or negedge rst_144_n) begin
        if (!rst_144_n) begin
            phase <= {PHASE_W{1'b0}};
        end else if (edge_detect) begin
            // This cycle *is* phase 0 (the edge); next cycle is phase 1.
            phase <= {{(PHASE_W-1){1'b0}}, 1'b1};
        end else if (phase == OVERSAMPLE_RATIO[PHASE_W-1:0] - 1'b1) begin
            phase <= {PHASE_W{1'b0}};
        end else begin
            phase <= phase + 1'b1;
        end
    end

    // A centre sample that coincides with a transition is not a sample
    // (issue #1000). In the cycle edge_detect is high the synchronized line
    // already carries the new level, so this strobe would report the first
    // cell after the transition at its start, and the counter the same
    // transition re-anchors reports that cell again CENTER_PHASE cycles
    // later at its centre: the first SYNC bit sampled twice, decoded as a
    // transition and then as no transition, so SYNC never matches and the
    // packet is lost without RxActive or RxError. Dropping the strobe loses
    // no cell: the re-anchored counter samples the new one at its centre,
    // and the level before the transition is the idle J, which is no
    // packet's cell.
    //
    // The two coincide only after an idle. Within a packet the counter was
    // anchored by a transition at most seven bit times ago, so when the
    // next one arrives it reads OVERSAMPLE_RATIO - 1, 0 or 1, never
    // CENTER_PHASE; the idle J a dropped strobe would have taken decodes
    // as a run of '1's the framer's SYNC match ignores either way.
    wire is_center = (phase == CENTER_PHASE[PHASE_W-1:0]) && !edge_detect;

    // ---- opt-in 4x mode: falling-edge capture schedule ----
    // fe_sel is high for the cycle whose falling edge loads the capture
    // register; fe_cap_dp / fe_cap_dm are that register's outputs, fe_cap_jk
    // the J/K qualification of the captured cell and fe_strobe the strobe
    // that reports it. All five are undriven in the default mode, where the
    // constant selects below take the rising-edge centre sample and nothing
    // reads them.
    wire fe_sel, fe_cap_dp, fe_cap_dm, fe_cap_jk, fe_strobe;

    generate
        if (FALLING_EDGE_CAPTURE != 0) begin : g_falling_edge_capture

            localparam integer FE_RATIO        = 4;
            localparam integer FE_MAX_CAPTURES = 7;

            // Two-flop input synchronizer on the falling edge.
            reg dp_f1, dp_f2, dm_f1, dm_f2;

            always @(negedge clk_144 or negedge rst_144_n) begin
                if (!rst_144_n) begin
                    dp_f1 <= 1'b1;  // idle bus level (J: dp=1, dm=0)
                    dp_f2 <= 1'b1;
                    dm_f1 <= 1'b0;
                    dm_f2 <= 1'b0;
                end else begin
                    dp_f1 <= dp;
                    dp_f2 <= dp_f1;
                    dm_f1 <= dm;
                    dm_f2 <= dm_f1;
                end
            end

            reg cap_dp, cap_dm, cap_is_new;

            // Loaded from the synchronizer output, which at F_(R0+4j+3) is
            // the recovery line's level taken at F_(R0+4j+1). cap_is_new
            // says whether the level being loaded is the one the rising-edge
            // synchronizer holds during this cycle, the cycle edge_detect
            // may be high in; fe_strobe below reads it only then.
            always @(negedge clk_144 or negedge rst_144_n) begin
                if (!rst_144_n) begin
                    cap_dp     <= 1'b1;
                    cap_dm     <= 1'b0;
                    cap_is_new <= 1'b0;
                end else if (fe_sel) begin
                    cap_dp     <= (RECOVER_FROM_RXD != 0) ? fe_rxd_sync : dp_f2;
                    cap_dm     <= dm_f2;
                    cap_is_new <= ((RECOVER_FROM_RXD != 0) ? fe_rxd_sync : dp_f2)
                                 == ((RECOVER_FROM_RXD != 0) ? rxd_sync  : dp_sync);
                end
            end

            assign fe_cap_dp = cap_dp;
            assign fe_cap_dm = cap_dm;

            // The J/K qualification of the captured cell is the
            // single-ended pair at the capture. With cap_dp carrying `rxd`,
            // whose level in SE0 and SE1 the receiver does not define, D+
            // is captured beside it rather than read off it.
            if (RECOVER_FROM_RXD != 0) begin : g_capture_pair
                reg cap_dp_se;

                always @(negedge clk_144 or negedge rst_144_n) begin
                    if (!rst_144_n) begin
                        cap_dp_se <= 1'b1;
                    end else if (fe_sel) begin
                        cap_dp_se <= dp_f2;
                    end
                end

                assign fe_cap_jk = cap_dp_se ^ cap_dm;
            end else begin : g_capture_level
                assign fe_cap_jk = cap_dp ^ cap_dm;
            end

            // Schedule counter, in the rising domain like edge_detect.
            reg       sel;     // the falling edge of this cycle captures
            reg       run;     // a transition has anchored the schedule
            reg [1:0] phase4;  // position within the four-cycle group
            reg [2:0] idx;     // captures taken for the current anchor

            always @(posedge clk_144 or negedge rst_144_n) begin
                if (!rst_144_n) begin
                    sel    <= 1'b0;
                    run    <= 1'b0;
                    phase4 <= 2'b00;
                    idx    <= 3'd0;
                end else if (edge_detect) begin
                    // edge_detect is high the cycle after R0, so this edge is
                    // R0 + 2: clear any capture still in flight from the old
                    // anchor and restart, so the next cycle's falling edge
                    // (F_(R0+3)) takes the level sampled at F_(R0+1).
                    sel    <= 1'b0;
                    run    <= 1'b1;
                    phase4 <= 2'b00;
                    idx    <= 3'd0;
                end else begin
                    sel    <= run && (phase4 == 2'b00) && (idx < FE_MAX_CAPTURES[2:0]);
                    phase4 <= (phase4 == FE_RATIO[1:0] - 2'b01) ? 2'b00 : (phase4 + 2'b01);
                    if (sel) begin
                        idx <= idx + 3'd1;
                    end
                end
            end

            // The strobe that reports a capture. One is in flight when a
            // transition is detected -- sel high in the cycle edge_detect
            // is, so that cycle's falling edge loads the register -- and it
            // took the level of two falling edges earlier, which is the new
            // cell's whenever the transition came before that edge.
            // Reported beside the re-anchored schedule's first capture it
            // samples the first cell after the transition twice (issue
            // #1000), so it is dropped when it holds the new level and
            // reported when it holds the old cell's.
            assign fe_strobe = sel && !(edge_detect && cap_is_new);
            assign fe_sel = sel;
        end
    endgenerate

    // Default: the recovery line's synchronized level at the bit-cell
    // centre -- dp_sync, or rxd_sync under RECOVER_FROM_RXD. 4x mode: the
    // falling-edge capture register, with the strobe the cycle after it is
    // loaded. bit_is_jk is always the single-ended pair: dp_sync ^ dm_sync,
    // or in 4x mode the pair captured with the level. The selects are
    // written in place: at the default parameters they fold away and leave
    // the default path's netlist as it was.
    always @(posedge clk_144 or negedge rst_144_n) begin
        if (!rst_144_n) begin
            bit_strobe <= 1'b0;
            bit_level  <= 1'b1;
            bit_is_jk  <= 1'b1;
        end else begin
            bit_strobe <= (FALLING_EDGE_CAPTURE != 0) ? fe_strobe : is_center;
            bit_level  <= (FALLING_EDGE_CAPTURE != 0) ? fe_cap_dp
                          : ((RECOVER_FROM_RXD != 0)   ? rxd_sync  : dp_sync);
            bit_is_jk  <= (FALLING_EDGE_CAPTURE != 0) ? fe_cap_jk : (dp_sync ^ dm_sync);
        end
    end

endmodule

`default_nettype wire
