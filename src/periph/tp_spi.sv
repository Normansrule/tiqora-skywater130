// tp_spi.sv — serial peripheral interface (SPI) master: 8-bit transfers,
// all four clock modes, a programmable clock divider.
//
// Built only with TIQORA_PERIPH_PLUS defined (the general builds, not the
// Tiny Tapeout tile; docs/PERIPH.md). tp_periph decodes the registers:
//
//   offset  name      access  meaning
//   0x38    SPI_CTRL  RW      bits 7:0   DIV       SCK half period = DIV+1 clocks
//                             bit 8      CPOL      SCK level between transfers
//                             bit 9      CPHA      0: sample on the first edge
//                             bit 10     EN        show SCK and MOSI on the pins
//                             bits 14:12 SCK_PIN   uo_out pin for SCK
//                             bits 18:16 MOSI_PIN  uo_out pin for MOSI
//                             bits 22:20 MISO_PIN  ui_in pin read as MISO
//                       R     bit 31     BUSY      a transfer is running
//                             (reset 0x00000003: DIV 3, mode 0, not on the pins)
//   0x3C    SPI_DATA  W       bits 7:0 start a transfer of this byte (ignored
//                             while BUSY)
//                       R     bits 7:0 the byte received by the last transfer
//                             (valid once BUSY is 0); bit 31 BUSY
//
// Contract:
//  * A transfer is 16 half periods of DIV+1 clocks each, most significant
//    bit first: f_SCK = f_clk / (2 (DIV+1)), 25 MHz down to 97.7 kHz at
//    50 MHz. It starts on the clock after the store to SPI_DATA; BUSY reads
//    1 from that clock until the clock after the last half period ends.
//  * SCK in half period p (0..15) is p[0] ^ CPOL ^ CPHA, and CPOL between
//    transfers, which is the SPI mode table: CPHA 0 has its first edge in
//    the middle of bit 7, CPHA 1 at its start. MOSI shows bit 7 from the
//    first half period and changes to the next bit at the start of each
//    even half period (the edges on which the slave shifts in either mode);
//    between transfers MOSI is low. SCK and MOSI are registered: each
//    changes only on a clock edge, with no combinational path to the pin.
//  * MISO is read from ui_in[MISO_PIN] through the capture unit's two-flop
//    synchroniser (the same synchronised levels GPIO_IN reads), at the end
//    of each odd half period, i.e. the value the pin had 2 clocks before the
//    slave's shift edge. A slave whose output settles within
//    2 (DIV+1) - 2 clocks of its shift edge is read correctly: any DIV >= 1
//    with a slave faster than 40 ns at 50 MHz. DIV 0 (25 MHz) only writes.
//  * A store to SPI_CTRL while BUSY is ignored, so a transfer always runs in
//    the mode and at the rate it started with.
//  * Pins: EN = 1 shows SCK on uo_out[SCK_PIN] and MOSI on uo_out[MOSI_PIN]
//    IN PLACE OF those pins' built-in functions, where GPIO_SEL selects the
//    function, like a PWM channel; GPIO pins are untouched. A PWM channel
//    routed to the same pin wins; SCK wins over MOSI. The chip select is any
//    GPIO pin, driven by software. At reset nothing is routed, so every pin
//    powers up exactly as on a chip without SPI.
//
// Cost: measured, see docs/PERIPH.md (syn/periph_area.sh).
`default_nettype none

module tp_spi #(
    parameter logic [7:0] DIV_RESET = 8'd3
) (
    input  wire  logic        clk,
    input  wire  logic        rst,
    input  wire  logic        ctrl_we,
    input  wire  logic        data_we,
    input  wire  logic [31:0] wdata,
    input  wire  logic [7:0]  pins_in,       // ui_in, already synchronised
    output logic [31:0]       ctrl_q,
    output logic [31:0]       data_q,
    output logic [7:0]        pin_mask,      // pins that show SCK or MOSI
    output logic [7:0]        pin_val
);
    logic [7:0] div, hcnt, sh;
    logic       cpol, cpha, en, busy, sck, mosi;
    logic [2:0] sck_pin, mosi_pin, miso_pin;
    logic [3:0] phase;                       // half period 0..15
    logic       miso, last;

    assign miso = pins_in[miso_pin];
    assign last = (hcnt == 8'd0);            // this clock ends the half period

    always_ff @(posedge clk) begin
        if (rst) begin
            div      <= DIV_RESET;
            cpol     <= 1'b0;
            cpha     <= 1'b0;
            en       <= 1'b0;
            sck_pin  <= 3'd0;
            mosi_pin <= 3'd0;
            miso_pin <= 3'd0;
        end else if (ctrl_we && !busy) begin
            div      <= wdata[7:0];
            cpol     <= wdata[8];
            cpha     <= wdata[9];
            en       <= wdata[10];
            sck_pin  <= wdata[14:12];
            mosi_pin <= wdata[18:16];
            miso_pin <= wdata[22:20];
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            busy  <= 1'b0;
            phase <= 4'd0;
            hcnt  <= 8'd0;
            sh    <= 8'd0;
            sck   <= 1'b0;
            mosi  <= 1'b0;
        end else if (!busy) begin
            sck  <= cpol;
            mosi <= 1'b0;
            if (data_we) begin
                busy  <= 1'b1;
                phase <= 4'd0;
                hcnt  <= div;
                sh    <= wdata[7:0];
                sck   <= cpol ^ cpha;        // half period 0
                mosi  <= wdata[7];
            end
        end else if (!last) begin
            hcnt <= hcnt - 8'd1;
        end else begin
            hcnt  <= div;
            phase <= phase + 4'd1;
            sck   <= ~phase[0] ^ cpol ^ cpha; // the next half period's level
            if (phase[0]) begin               // an odd half period ends: shift
                sh   <= {sh[6:0], miso};
                mosi <= sh[6];
            end
            if (phase == 4'd15) begin
                busy <= 1'b0;
                sck  <= cpol;
                mosi <= 1'b0;
            end
        end
    end

    assign ctrl_q = {busy, 8'd0, miso_pin, 1'b0, mosi_pin, 1'b0, sck_pin, 1'b0, en, cpha, cpol, div};
    assign data_q = {busy, 23'd0, sh};

    // SCK is applied last, so it wins a pin both name
    always_comb begin
        pin_mask = 8'd0;
        pin_val  = 8'd0;
        if (en) begin
            pin_mask[mosi_pin] = 1'b1;
            pin_val[mosi_pin]  = mosi;
            pin_mask[sck_pin]  = 1'b1;
            pin_val[sck_pin]   = sck;
        end
    end
    wire _unused = &{1'b0, wdata[31:23], wdata[19], wdata[15], wdata[11], 1'b0};
endmodule : tp_spi
