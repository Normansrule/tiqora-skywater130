// tp_wdog.sv — watchdog: software kicks it, or the chip resets itself.
//
// Built only with TIQORA_PERIPH_PLUS defined (the general builds, not the
// Tiny Tapeout tile; docs/PERIPH.md). tp_periph decodes the two registers:
//
//   offset  name       access  meaning
//   0x24    WDOG_CTRL  RW      bit 0 EN     write 1 to start; sticky until reset
//                              bit 1 FIRED  the last reset came from the watchdog;
//                                           write 1 to clear
//                              bits 7:4 TO  timeout = 2^(11+TO) clocks; writable
//                                           only while EN is 0 (reset 15)
//   0x28    WDOG_KICK  W       0xA5 in bits 7:0 restarts the timeout. Any other
//                              value, while EN is 1, resets the chip at once
//                       R       0
//
// Contract:
//  * Disabled at reset. Writing EN=1 starts the count from 0, with the TO
//    written in the same store. Once EN is 1 nothing but a reset clears it,
//    and TO is frozen, so code that has run away cannot stop the watchdog or
//    lengthen its timeout.
//  * The count is in core clocks, not timing-unit ticks. Software can move
//    the timebase (TADJ steps it, TRATE trims its rate), so a watchdog on
//    ticks could be stalled by the very code it is watching. Clocks cannot.
//    TO 0 is 2,048 clocks (41 us at 50 MHz), TO 15 is 2^26 (1.34 s).
//  * Expiry: the count reaches 2^(11+TO) clocks after the kick or the start,
//    and on the next clock `bite` rises for BITE clocks. A bad kick key does
//    the same at once. tp_soc ORs `bite` into the reset of everything except
//    this module and the pin straps (BOOT and the QSPI read latency, which it
//    latched at the last external reset), so the chip restarts the way it
//    powered up: same boot source, the QSPI wake-up sequence (safe from any
//    memory state, make wake), every register at its reset value.
//  * FIRED survives the watchdog's own reset and is cleared only by the
//    external reset or by writing 1 to it, so the restarted program can tell
//    why it restarted. During `bite` the module itself returns to disabled
//    with TO 15, and ignores writes.
//  * Only `rst` (the external reset pin) resets this module.
//
// Cost: measured, see docs/PERIPH.md (syn/periph_area.sh).
`default_nettype none

module tp_wdog #(
    parameter int          TOBASE = 11,      // TO 0 = 2^TOBASE clocks
    parameter logic [3:0]  TO_RESET = 4'd15,
    parameter logic [3:0]  BITE = 4'd15,     // clocks the reset is held
    parameter logic [7:0]  KEY = 8'hA5
) (
    input  wire  logic        clk,
    input  wire  logic        rst,          // external reset only
    input  wire  logic        ctrl_we,
    input  wire  logic        kick_we,
    input  wire  logic [7:0]  wdata,
    output logic [31:0]       ctrl_rdata,
    output logic              bite
);
    localparam int CW = TOBASE + 16;         // count reaches bit TOBASE+15

    logic          en, fired;
    logic [3:0]    to, bite_cnt;
    logic [CW-1:0] cnt;
    logic          expire, bad_kick;

    assign bite     = (bite_cnt != 4'd0);
    assign expire   = en && cnt[TOBASE + {28'd0, to}];
    assign bad_kick = en && kick_we && (wdata != KEY);

    always_ff @(posedge clk) begin
        if (rst) begin
            en       <= 1'b0;
            fired    <= 1'b0;
            to       <= TO_RESET;
            bite_cnt <= 4'd0;
            cnt      <= '0;
        end else if (bite) begin
            bite_cnt <= bite_cnt - 4'd1;
            en       <= 1'b0;
            to       <= TO_RESET;
            cnt      <= '0;
        end else if (expire || bad_kick) begin
            bite_cnt <= BITE;
            fired    <= 1'b1;
        end else begin
            if (ctrl_we) begin
                if (wdata[1]) fired <= 1'b0;
                if (!en) to <= wdata[7:4];
                if (wdata[0]) en <= 1'b1;
            end
            if (!en || (kick_we && wdata == KEY)) cnt <= '0;
            else                                  cnt <= cnt + 1'b1;
        end
    end

    assign ctrl_rdata = {24'd0, to, 2'b00, fired, en};
endmodule : tp_wdog
