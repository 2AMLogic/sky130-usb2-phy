// usb_rx_framer.v -- SOP/SYNC lock, EOP detection, deserialization, and
// bus reset / suspend detection (issue #13, blocks 4, 5, and 8).
//
// Domain: 144 MHz recovery clock.
//
// ---------------------------------------------------------------------
// SOP lock (block 4)
// ---------------------------------------------------------------------
// A 7-bit shift register holds the last 7 destuffed data bits
// (`usb_bit_destuffer.v`'s `bit_valid`/`out_bit`); with the current
// `out_bit` they form an 8-bit window, compared to
// the SYNC pattern whenever the search is on: no packet is being received
// and none has just been abandoned (next paragraph). USB transmits
// LSB-first (`verification/usbfs/bits.py`); SYNC's byte value is 0x80,
// whose LSB-first bit order is seven 0s then a 1
// (`verification/usbfs/pid.py`'s `SYNC_BYTE`). The window is
// `{sync_shreg, out_bit}` (the new bit enters the history's LSB, the
// oldest bit falls off its MSB), so the *oldest* bit of the 8-deep window
// sits at bit 7 and the *newest*, the current `out_bit`, at bit 0 -- so a matched SYNC window reads `8'h01` (bit7=0
// .. bit0=1). Bit-exact match against a live 8'h01 target, checked every
// valid bit, needs no separate "aligned to a byte boundary" bookkeeping,
// and a match can only land where the true SYNC field's last bit really
// was, which is exactly the boundary the PID byte needs to start
// deserializing from. Idle on its own (continuous decoded '1's, since no
// line transitions occur) cannot spell out this pattern; the ones of an
// idle that follows zeros can, which is the next paragraph.
//
// **After an abort the search waits (issue #1020).** A bit-stuff
// violation or a missing-EOP watchdog timeout drops `rx_active` while the
// transmitter may still be sending what is left of the packet, and that
// remainder is not idle: seven decoded zeros closed by a one, which
// unstuffed data makes readily, read as SYNC. Searched at once, the
// remainder raised a second `RxActive` no transmitter started -- ending
// in `RxError` where no EOP followed, or delivered as a second,
// error-free packet where one did. So the abort sets `sync_hold`: the
// match is masked and the shift register is held clear until the line
// shows that no packet is in progress any more. Either of two things
// releases it:
//
//   * an EOP -- an SE0 that qualifies by the duration rules below, then
//     J -- judged exactly as it is for the packet in progress, but
//     whether or not one is, since the packet it would have ended was
//     abandoned earlier. A transmitter that finishes its corrupted packet
//     releases the hold at its EOP, and the next packet, after the
//     inter-packet gap, is received. A bus reset's long SE0 ends in J and
//     releases the same way;
//   * or `SYNC_HOLD_IDLE_CYCLES` of unbroken idle J: for a transmitter
//     that never sends an EOP. The default is sixteen bit times at 12x,
//     144 MHz, which is more than twice the seven bit times bit stuffing
//     lets a packet go without a transition (USB 2.0 section 7.1.9), so
//     no conforming packet holds J that long. Nor does one corrupted in a
//     single bit: the longest run of ones that makes is two six-one runs
//     joined by a stuffed 0 read as a 1, thirteen bit times, fourteen
//     with the zero cell the run opens on. A remainder corrupted worse
//     than that can hold J for sixteen bit times and more, and this rule
//     does not tell it from idle: carrying a SYNC-like sequence after
//     such a run and before its EOP, it can still be locked on. Its EOP
//     is the release that case has to rely on.
//
// ---------------------------------------------------------------------
// Deserializer (block 5) and EOP detection (block 4)
// ---------------------------------------------------------------------
// Once SOP-locked (`rx_active`), destuffed bits are shifted LSB-first
// into a 7-bit history register; every 8th valid bit produces
// `rx_byte_valid` + `rx_byte`, the 8-bit window `{out_bit, byte_shreg}`:
// the arriving bit is the MSB and the oldest history bit the LSB. EOP (USB 2.0 section 7.1.9: two bit times
// of SE0 followed by one bit time of J) is **not** part of the
// bit-stuffed/NRZI-encoded stream at all (see
// `verification/usbfs/packets.py`'s `EOP_STATES`, appended *after* NRZI
// encoding) -- it is detected independently, directly from
// `usb_bit_sync.v`'s raw `dp_sync`/`dm_sync`.
//
// **EOP is qualified by the duration of its SE0, on every clk_144 cycle
// (issue #999).** While `rx_active`, the line returning to J ends an EOP
// when the SE0 run it ends was long enough; the run is `se0_run`, the
// consecutive-cycle counter the bus-reset detector below already keeps.
// The verdict is `line_eop`, formed without `rx_active` so that the SYNC
// hold (SOP lock, above) can read it after a packet is abandoned, and
// `eop_detected` is `rx_active && line_eop`.
// How long is enough follows from two numbers of the standard, quoted from
// usb.org's `usb_20.pdf` (sha256 `d39698a3...`):
//
//   * a receiver must accept an EOP whose SE0 is as short as 82 ns:
//     "A full-speed EOP may have the SE0 interval reduced to as little as
//     82 ns (TFEOPR)" (section 7.1.13.2.1), TFEOPR's 82 ns minimum in
//     Table 7-9, whose Note 13 reads "Must accept as valid EOP";
//   * at a differential transition both lines may sit below VIH for up to
//     14 ns (TFST), and "Logic in the receiver must ensure that that this
//     is not interpreted as an SE0" (section 7.1.4.1, Table 7-9).
//
// After the two-flop synchronizer a 14 ns interval is at most three cycles
// and an 82 ns one at least eleven (both hold at +/-2500 ppm, section
// 7.1.11). A transmitter sends 160 to 175 ns of SE0 (TFEOPT), so a packet
// that has crossed a cable or a hub is the short case.
//
// Duration alone does not separate them once the single-ended pair is
// displaced from the differential receiver, as each output may be by up
// to three clk_144 cycles (20.8 ns, spec/decision-records/0018; measured
// 13.48 ns after `rxd` and 6.40 ns before it, spec/decision-records/0015):
// the ends of an 82 ns SE0 moved toward each other by that window leave
// 40 ns, and the both-low of a transition moved apart by it is 56 ns.
// What does separate them is where the differential transition sits.
// `rxd_edge` (usb_bit_sync.v's `edge_detect`) marks it. The both-low a
// transition causes is centred on that crossover, so with the crossover
// inside the run neither half of the run is longer than 7 ns + the
// displacement, and on the side after it not longer than that plus the
// cycle the verdict is read in: three and four cycles as measured, four
// and five at the window, against the threshold of six. A true SE0 has
// `rxd` transitions at its ends only, which leaves the far side of the
// run at least 82 - 20.8 = 61 ns, eight cycles. So the run ends a
// packet when either half, on either side of the last `rxd_edge` inside
// it, is at least `EOP_SE0_MIN_CYCLES` cycles. A run with no `rxd_edge`
// in it is counted whole against `EOP_SE0_QUIET_MIN_CYCLES`: a pair
// displaced together shows TFST as it is, at most three cycles, and the
// shrunk 82 ns SE0 is five. Six and four: no run shorter than 27.8 ns
// ends a packet, and none does whose halves about an `rxd_edge` are both
// under six cycles. A both-low the pair shows only after its crossover
// (the falling output more than 7 ns late) is counted whole, so it ends a
// packet if the pair shows it for four cycles: TFST plus the rise's
// delay beyond the fall's. (The differential receiver defines no level in
// SE0, and this reads only its transitions, never its level: a receiver
// whose output holds, or reads K or J, through SE0 is treated the same.
// One whose output toggled inside a true SE0 would cut the run in two --
// hysteresis keeps it from doing that, spec/decision-records/0016.)
//
// On the 4x schedule (FALLING_EDGE_CAPTURE, 48 MHz) a cycle is 20.8 ns:
// 14 ns is at most one cycle and 82 ns at least three, and the 4x bench
// (verification/request-usb-rx-eop-4x.json) sets 3 and 2. Those separate
// the two where the pair switches with `rxd`; a displaced pair is covered
// at 144 MHz only, where a cycle is a twelfth of the SE0.
//
// What it replaces sampled the line once per recovered bit period
// (`bit_strobe`) and wanted SE0, SE0, J: two SE0 samples a bit period
// apart, which an SE0 shorter than about 125 ns cannot hold. The J that
// ended such an SE0 was decoded as data instead, and a good packet ended
// as a bit-stuff violation. That detector is kept, under
// `EOP_STROBE_QUALIFY`, as the negative control of this one and for no
// other purpose; `bit_strobe` is its input.
//
// The destuffed-bit pipeline (NRZI decode + destuff, ~2 clk_144 cycles)
// is far shorter than one recovered bit period (~12 cycles): the last
// data bit's strobe falls at the centre of the last bit cell, its byte is
// assembled about 21 ns later, and the earliest an EOP can be declared is
// 82 ns plus three cycles after that cell ends -- no race between the two
// paths. `rx_active` is low again, about three cycles after the SE0 -> J
// transition, before the terminating J's own strobe reaches the
// destuffer, so that J is not decoded as data.
//
// A bit-stuff violation (`usb_bit_destuffer.v`'s `stuff_err`) or a
// missing-EOP watchdog timeout both assert `rx_error` (sticky for the
// rest of the packet) and immediately abort deserialization
// (`rx_active` deasserts) rather than delivering a corrupted trailing
// byte -- the acceptance criterion "does not silently corrupt the byte
// stream." From that cycle the SYNC search waits for the remainder to be
// over (SOP lock, above).
//
// ---------------------------------------------------------------------
// Bus reset / suspend detection (block 8)
// ---------------------------------------------------------------------
// Free-running counters, independent of SOP/EOP framing state, watch for
// sustained SE0 (bus reset, USB 2.0 section 7.1.7.3) or sustained idle J
// (suspend, section 7.1.7.6) directly on `dp_sync`/`dm_sync`, at the
// thresholds `verification/usbfs/timing.py` names
// (`RESET_DETECT_MIN_NS` / `SUSPEND_DETECT_MIN_NS`). `se0_run` is the
// same counter the EOP detector reads; bus reset is 2.5 us of SE0 against
// an EOP's 82 to 175 ns, and its detection is unchanged by issue #999.
//
// **Design note, since the decision record's Decision 4 UTMI port table
// allocates no dedicated port for these:** per that table, `Reset` and
// `SuspendM` are both Link->PHY *inputs* (the link controller commands
// reset/suspend; it does not receive a PHY-sourced pin telling it the
// bus is in one). A real link controller derives "bus reset in progress"
// / "bus suspended" by watching `LineState` itself over time, exactly
// what this block does internally. Because issue #13 (block 8) names
// this detection as this repo's own job and an explicit acceptance
// criterion ("detected and reported"), this module exposes the detected
// conditions directly (`bus_reset_detected` / `suspend_detected`,
// carried to the UTMI domain by `usb_rx_cdc.v` alongside
// `RxActive`/`RxError`/`LineState`) as a documented extension beyond the
// literal port table, not a silently invented UTMI signal -- a future
// link-controller integration can either consume these directly or
// re-derive them from `LineState` with its own timer.
`default_nettype none

module usb_rx_framer #(
    parameter integer RESET_DETECT_CYCLES   = 360,     // 2.5 us @ 144 MHz
    parameter integer SUSPEND_DETECT_CYCLES = 432_000,  // 3 ms @ 144 MHz
    parameter integer MAX_PACKET_CYCLES     = 200_000,  // missing-EOP watchdog
    // Idle J, in clk_144 cycles, that releases the SYNC search after an
    // abort when no EOP comes (see header): sixteen bit times at 12x,
    // 144 MHz, read off the suspend detector's `j_run`.
    parameter integer SYNC_HOLD_IDLE_CYCLES = 192,
    // EOP's SE0, in clk_144 cycles (see header): the longer half, either
    // side of the last rxd transition inside the SE0, must reach
    // EOP_SE0_MIN_CYCLES; an SE0 with no rxd transition inside it must
    // reach EOP_SE0_QUIET_MIN_CYCLES. 6 and 4 at 12x, 144 MHz; 3 and 2 on
    // the 4x schedule, 48 MHz, where 14 ns is at most one cycle and 82 ns
    // at least three.
    parameter integer EOP_SE0_MIN_CYCLES    = 6,
    parameter integer EOP_SE0_QUIET_MIN_CYCLES = 4,
    // 1: the retired strobe-qualified detector (SE0, SE0, J at bit_strobe),
    // which misses an EOP shorter than about 125 ns. The negative control
    // of the duration-qualified one (issue #999); never set in the PHY.
    parameter integer EOP_STROBE_QUALIFY    = 0
) (
    input  wire clk_144,
    input  wire rst_144_n,

    // From usb_bit_sync.v.
    input  wire dp_sync,
    input  wire dm_sync,
    // Read only by the EOP_STROBE_QUALIFY detector.
    input  wire bit_strobe,
    // usb_bit_sync.v's edge_detect: the differential receiver's output
    // changed, one clk_144 cycle.
    input  wire rxd_edge,

    // From usb_nrzi_decoder.v -> usb_bit_destuffer.v.
    input  wire bit_valid,
    input  wire out_bit,
    input  wire stuff_err,

    // Deserialized byte + packet status, 144 MHz domain.
    output reg        rx_byte_valid,
    output reg  [7:0] rx_byte,
    output reg        rx_active,
    output reg        rx_error,

    // Block 8 -- see header.
    output reg         bus_reset_detected,
    output reg         suspend_detected
);

    // ---- SYNC pattern search ----
    localparam [7:0] SYNC_MATCH = 8'h01;

    // Set by an abort, cleared by an EOP or by sustained idle (below).
    reg  sync_hold;
    wire sync_search = !rx_active && !sync_hold;

    reg [6:0] sync_shreg;                          // previous seven bits
    wire [7:0] sync_window = {sync_shreg, out_bit};
    wire sync_match = bit_valid && sync_search && (sync_window == SYNC_MATCH);

    always @(posedge clk_144 or negedge rst_144_n) begin
        if (!rst_144_n) begin
            sync_shreg <= 7'h7F;  // the next bit alone cannot match
        end else if (sync_hold) begin
            // Nothing of the abandoned packet's remainder is kept.
            sync_shreg <= 7'h7F;
        end else if (bit_valid && !rx_active) begin
            sync_shreg <= sync_window[6:0];
        end
    end

    // ---- EOP detection ----
    localparam integer RUN_W = 20;  // >= ceil(log2(SUSPEND_DETECT_CYCLES+1))
    reg [RUN_W-1:0] se0_run, j_run;
    wire se0_now = ~dp_sync & ~dm_sync;
    wire j_now   = dp_sync & ~dm_sync;

    // line_eop: an EOP on the line, by whichever detector is built, read
    // also while no packet is in progress (the SYNC hold's release).
    // eop_detected: the same, for the packet in progress.
    wire eop_detected;
    wire line_eop;

    generate
        if (EOP_STROBE_QUALIFY != 0) begin : g_eop_strobe_qualify
            // The detector issue #999 retired: the line at each recovered
            // bit centre, the last three samples against (SE0, SE0, J).
            reg [1:0] eop_prev1, eop_prev2;  // {dp_sync,dm_sync} 1 / 2 strobes ago

            always @(posedge clk_144 or negedge rst_144_n) begin
                if (!rst_144_n) begin
                    eop_prev1 <= 2'b10;  // idle J
                    eop_prev2 <= 2'b10;
                end else if (bit_strobe) begin
                    eop_prev2 <= eop_prev1;
                    eop_prev1 <= {dp_sync, dm_sync};
                end
            end

            assign line_eop = bit_strobe && (eop_prev1 == 2'b00) && (eop_prev2 == 2'b00) &&
                              ({dp_sync, dm_sync} == 2'b10);
        end else begin : g_eop_duration_qualify
            // se0_run counts the clk_144 cycles the line has been SE0 and
            // is cleared the cycle it stops, so in the first cycle of J
            // after an SE0 it still holds that SE0's whole length. Where
            // the SE0's last rxd transition fell in it is kept beside it,
            // by three small counts that last as long as the run: the
            // cycles of SE0 before the run began are none, so se0_cycles
            // is the run's age, se0_age that age at the transition, and
            // se0_since the cycles after it. They stop at all ones, past
            // the 25 cycles of the longest SE0 a transmitter sends, and a
            // count that stopped reads long, which is the truth. They are
            // kept narrow on purpose: the verdict is read the cycle the
            // line returns to J and nothing may be registered first, so it
            // is combinational logic in the clk_144 cycle.
            localparam integer AGE_W = 5;

            reg [AGE_W-1:0] se0_cycles, se0_age, se0_since;
            reg             se0_edge_seen;

            always @(posedge clk_144 or negedge rst_144_n) begin
                if (!rst_144_n) begin
                    se0_cycles   <= {AGE_W{1'b0}};
                    se0_age      <= {AGE_W{1'b0}};
                    se0_since    <= {AGE_W{1'b0}};
                    se0_edge_seen <= 1'b0;
                end else if (!se0_now) begin
                    se0_cycles   <= {AGE_W{1'b0}};
                    se0_age      <= {AGE_W{1'b0}};
                    se0_since    <= {AGE_W{1'b0}};
                    se0_edge_seen <= 1'b0;
                end else begin
                    if (!(&se0_cycles)) begin
                        se0_cycles <= se0_cycles + 1'b1;
                    end
                    if (!(&se0_since)) begin
                        se0_since <= se0_since + 1'b1;
                    end
                    if (rxd_edge) begin
                        se0_age      <= se0_cycles;
                        se0_since    <= {AGE_W{1'b0}};
                        se0_edge_seen <= 1'b1;
                    end
                end
            end

            // The half before the transition is se0_age. The half after it
            // runs to the cycle the verdict is read in, the first of J: in
            // that cycle se0_since still counts, so the half is one more,
            // written as a compare against one less, which cannot overflow
            // at the count's ceiling (EOP_SE0_MIN_CYCLES is at least 1).
            wire se0_half_long_enough =
                (se0_age   >= EOP_SE0_MIN_CYCLES[AGE_W-1:0]) ||
                (se0_since >= EOP_SE0_MIN_CYCLES[AGE_W-1:0] - 1'b1);

            assign line_eop = j_now &&
                              (se0_edge_seen ? se0_half_long_enough
                               : (se0_run >= EOP_SE0_QUIET_MIN_CYCLES[RUN_W-1:0]));
        end
    endgenerate

    assign eop_detected = rx_active && line_eop;

    // ---- deserializer ----
    reg [7:1] byte_shreg;                          // previous seven bits
    reg [2:0] bit_count;
    wire [7:0] byte_window = {out_bit, byte_shreg};
    wire byte_complete = bit_valid && rx_active && (bit_count == 3'd7);

    // ---- missing-EOP watchdog ----
    // The counter is as wide as the limit (its unsigned bits) needs; the
    // 33-bit sum keeps a full-width limit from wrapping to zero. It reads at
    // most the limit up to the last active cycle: a clock at the limit takes
    // the abort branch, and the next SYNC restarts the count.
    localparam [32:0] WD_STATES = {1'b0, MAX_PACKET_CYCLES[31:0]} + 33'd1;
    localparam integer WD_W = (WD_STATES > 33'd1) ? $clog2(WD_STATES) : 1;
    reg [WD_W-1:0] active_cycles;
    wire watchdog_timeout = rx_active && (active_cycles >= MAX_PACKET_CYCLES[WD_W-1:0]);

    // The two ways a packet is abandoned, and with them the SYNC search
    // put on hold: a bit-stuff violation or the watchdog, each while
    // `rx_active` (see header, SOP lock). `line_eop` and `j_run` are the
    // free-running readings the release is taken from.
    wire packet_abandoned = rx_active && (stuff_err || watchdog_timeout);
    wire sync_hold_release = line_eop || (j_run >= SYNC_HOLD_IDLE_CYCLES[RUN_W-1:0]);

    always @(posedge clk_144 or negedge rst_144_n) begin
        if (!rst_144_n) begin
            sync_hold <= 1'b0;
        end else if (sync_hold_release) begin
            sync_hold <= 1'b0;
        end else if (packet_abandoned) begin
            sync_hold <= 1'b1;
        end
    end

    // ---- reset / suspend free-running counters ----
    // (se0_run and j_run are declared with the EOP detector above.)
    always @(posedge clk_144 or negedge rst_144_n) begin
        if (!rst_144_n) begin
            se0_run <= {RUN_W{1'b0}};
            j_run   <= {RUN_W{1'b0}};
            bus_reset_detected <= 1'b0;
            suspend_detected   <= 1'b0;
        end else begin
            se0_run <= se0_now ? (&se0_run ? se0_run : se0_run + 1'b1) : {RUN_W{1'b0}};
            j_run   <= j_now   ? (&j_run   ? j_run   : j_run   + 1'b1) : {RUN_W{1'b0}};
            bus_reset_detected <= (se0_run >= RESET_DETECT_CYCLES[RUN_W-1:0]);
            suspend_detected   <= (j_run   >= SUSPEND_DETECT_CYCLES[RUN_W-1:0]);
        end
    end

    // ---- main sequential state: rx_active / rx_error / byte output ----
    always @(posedge clk_144 or negedge rst_144_n) begin
        if (!rst_144_n) begin
            rx_active     <= 1'b0;
            rx_error      <= 1'b0;
            rx_byte_valid <= 1'b0;
            rx_byte       <= 8'h00;
            byte_shreg    <= 7'h00;
            bit_count     <= 3'd0;
            active_cycles <= {WD_W{1'b0}};
        end else begin
            rx_byte_valid <= 1'b0;

            if (rx_active) begin
                active_cycles <= active_cycles + 1'b1;
            end

            // The ways a packet ends other than on an error stand outside
            // the byte assembly's chain, so the EOP's verdict is not logic
            // between a data bit and the byte register. They cannot meet a
            // bit in one cycle: a bit arrives about ten cycles into its
            // cell and SE0, which no data bit is sampled in, is four cycles
            // or more before the EOP is declared; a strobe-qualified EOP is
            // declared on a strobe, whose bit reaches the destuffer later.
            if (sync_match) begin
                // SOP lock: enter active reception, fresh byte assembly.
                rx_active  <= 1'b1;
                rx_error   <= 1'b0;
                byte_shreg <= 7'h00;
                bit_count  <= 3'd0;
                active_cycles <= {WD_W{1'b0}};
            end else if (packet_abandoned) begin
                // Bit-stuff violation or watchdog: abandon with rx_error,
                // and hold the SYNC search (above).
                rx_active <= 1'b0;
                rx_error  <= 1'b1;
            end else begin
                if (bit_valid && rx_active) begin
                    byte_shreg <= byte_window[7:1];
                    if (byte_complete) begin
                        bit_count     <= 3'd0;
                        rx_byte_valid <= 1'b1;
                        rx_byte       <= byte_window;
                    end else begin
                        bit_count <= bit_count + 3'd1;
                    end
                end
                if (eop_detected || (bus_reset_detected && rx_active)) begin
                    rx_active <= 1'b0;
                end
            end
        end
    end

endmodule

`default_nettype wire
