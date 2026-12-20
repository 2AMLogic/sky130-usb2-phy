// usb_bit_destuffer.v -- bit destuffing (issue #13, block 3b), mirroring
// the TX path's stuffer. USB 2.0 Spec Rev 2.0 section 7.1.9: a '0' is
// inserted after every six consecutive '1's before NRZI encoding: this
// module removes it. A **seventh** consecutive '1' (i.e. a '1' where the
// mandatory stuffed '0' was required) is a bit-stuff violation and pulses
// `stuff_err` -- consumed by usb_rx_framer.v to assert `RxError` and abort
// the packet, rather than silently forwarding a corrupted byte stream (the
// acceptance criterion this module exists to satisfy). Mirrors
// verification/usbfs/stuffing.py's `destuff()`.
//
// Applied to every bit **from SOP lock through EOP** (`enable`, driven by
// usb_rx_framer.v's `rx_active`) -- per USB 2.0 Spec Rev 2.0 section 7.1.9,
// stuffing covers everything after SYNC through the end of CRC. SYNC's
// last bit is a `1` and the count starts there (spec/decision-records/
// 0010), so this module holds its run counter at ONE while `enable` is
// low and every packet's count opens at that value, mirroring
// verification/usbfs/packets.py's `destuff_field()`; an earlier revision
// held 0. Nothing leaks into it from outside the packet: the hold is
// re-applied every cycle the line is not locked, so idle time of any
// length contributes nothing and an earlier packet's run cannot carry
// into the next one. While `enable` is low every decoded bit still passes
// through untouched, so `usb_rx_framer.v` can search for the
// (never-stuffed) SYNC pattern on this module's output. SYNC's final 1 is
// counted, never forwarded: `rx_active` rises two clk_144 cycles after
// that bit's `data_strobe` (this module's pipeline, then the framer's
// register), the SYNC bits themselves were never enabled, and the next
// `data_strobe` is a recovered bit period later -- so the opening value
// is in place before the first post-SYNC bit is counted. Real destuffing
// (run counting, stuffed-0 removal, 7th-consecutive-1 violation
// detection) only applies while `enable` is high.
//
// This also fixes a real bug an earlier draft of this module had: without
// an enable/reset-on-idle gate, an indefinitely long idle (continuous
// decoded '1's, since NRZI of "no transitions" is all-ones) before SOP or
// after EOP eventually hits the same "six consecutive ones" pattern this
// module is built to flag -- a false-positive `stuff_err` with no real
// bit-stuff violation on the wire at all. Gating the run counter to only
// run while genuinely inside a locked packet (`enable` = `rx_active`)
// removes that false-positive path entirely: idle time, of any length,
// never accumulates into the run counter.
//
// Domain: 144 MHz recovery clock.
`default_nettype none

module usb_bit_destuffer (
    input  wire clk_144,
    input  wire rst_144_n,

    input  wire enable,      // usb_rx_framer.v's rx_active (SOP..EOP)

    input  wire data_strobe,
    input  wire data_bit,

    output reg  bit_valid,   // pulses for a genuine (non-stuffed) data bit
    output reg  out_bit,
    output reg  stuff_err    // pulses on a bit-stuff violation
);

    reg [2:0] ones_run;  // 0..6, held at 1 (SYNC's final 1) whenever !enable

    always @(posedge clk_144 or negedge rst_144_n) begin
        if (!rst_144_n) begin
            ones_run  <= 3'd1;
            bit_valid <= 1'b0;
            out_bit   <= 1'b0;
            stuff_err <= 1'b0;
        end else begin
            bit_valid <= 1'b0;
            stuff_err <= 1'b0;
            if (!enable) begin
                // Not SOP-locked: transparent pass-through, no run
                // counting, no stuffing errors possible (see header).
                ones_run <= 3'd1;
                if (data_strobe) begin
                    bit_valid <= 1'b1;
                    out_bit   <= data_bit;
                end
            end else if (data_strobe) begin
                if (ones_run == 3'd6) begin
                    // A stuffed 0 was mandatory here.
                    if (data_bit == 1'b1) begin
                        stuff_err <= 1'b1;  // violation: 7th consecutive 1
                        ones_run  <= 3'd0;
                    end else begin
                        ones_run  <= 3'd0;  // stuff bit consumed, not forwarded
                    end
                end else begin
                    bit_valid <= 1'b1;
                    out_bit   <= data_bit;
                    ones_run  <= (data_bit == 1'b1) ? (ones_run + 3'd1) : 3'd0;
                end
            end
        end
    end

endmodule

`default_nettype wire
