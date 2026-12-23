// tp_pwm.sv — two pulse-width modulation (PWM) channels, 16-bit period and duty.
//
// Built only with TIQORA_PERIPH_PLUS defined (the general builds, not the
// Tiny Tapeout tile; docs/PERIPH.md). tp_periph decodes the registers:
//
//   offset  name      access  meaning
//   0x2C    PWM_CTRL  RW      bit 0 EN0, bit 1 EN1    channel runs
//                             bits 6:4  PRE           a tick is 2^PRE clocks
//                             bits 10:8 PIN0, bit 11 ROUTE0
//                             bits 14:12 PIN1, bit 15 ROUTE1
//                             (reset 0: both off, routed nowhere)
//   0x30    PWM0      RW      bits 15:0 TOP, bits 31:16 DUTY (channel 0)
//   0x34    PWM1      RW      the same for channel 1
//
// Contract, per channel:
//  * The period is TOP+1 ticks; the output is high for the first DUTY ticks
//    of each period (DUTY 0: always low; DUTY > TOP: always high). The
//    frequency is f_clk / 2^PRE / (TOP+1).
//  * Glitch-free update: a write to PWMn lands in a shadow register; the
//    channel takes it at the end of its current period, so every period is
//    whole and uses one TOP and one DUTY. While EN is 0 the channel holds
//    its counter at 0, its output low, and takes the shadow at once, so the
//    first period after EN rises already uses the values written.
//  * The output is registered: it changes one clock after the counter, with
//    no combinational path from the compare to the pin.
//  * The prescaler is shared and held at 0 while both channels are off, so
//    enabling channels from off starts them on a tick boundary.
//  * Pins: ROUTEn = 1 puts channel n on uo_out[PINn] IN PLACE OF that pin's
//    built-in function. The pin shows it only where GPIO_SEL selects the
//    function, as for every other function; GPIO pins are untouched. If both
//    channels name the same pin, channel 0 wins. At reset nothing is routed,
//    so every pin powers up exactly as on a chip without PWM.
//
// Cost: measured, see docs/PERIPH.md (syn/periph_area.sh).
`default_nettype none

module tp_pwm #(
    parameter int NCH = 2
) (
    input  wire  logic        clk,
    input  wire  logic        rst,
    input  wire  logic        ctrl_we,
    input  wire  logic [NCH-1:0] ch_we,
    input  wire  logic [31:0] wdata,
    output logic [15:0]       ctrl_q,
    output logic [32*NCH-1:0] ch_q,         // shadow {DUTY, TOP} per channel, for read-back
    output logic [7:0]        pin_mask,      // pins that show a channel
    output logic [7:0]        pin_val
);
    logic [NCH-1:0] en, out;
    logic [2:0]     pre;
    logic [3*NCH-1:0] pin;           // PINn in bits 3n+2:3n
    logic [NCH-1:0] route;
    logic [6:0]     pcnt;
    logic           tick;

    always_ff @(posedge clk) begin
        if (rst) begin
            en    <= '0;
            pre   <= 3'd0;
            route <= '0;
            pin   <= '0;
        end else if (ctrl_we) begin
            en  <= wdata[NCH-1:0];
            pre <= wdata[6:4];
            for (int i = 0; i < NCH; i++) begin
                pin[3*i +: 3] <= wdata[8 + 4*i +: 3];
                route[i] <= wdata[11 + 4*i];
            end
        end
    end
    always_comb begin
        ctrl_q = 16'd0;
        ctrl_q[NCH-1:0] = en;
        ctrl_q[6:4] = pre;
        for (int i = 0; i < NCH; i++) begin
            ctrl_q[8 + 4*i +: 3] = pin[3*i +: 3];
            ctrl_q[11 + 4*i]     = route[i];
        end
    end

    // shared prescaler: a tick ends every 2^PRE clocks, when the low PRE
    // bits of the count are all ones (every clock when PRE is 0)
    always_ff @(posedge clk) begin
        if (rst || en == '0) pcnt <= 7'd0;
        else                 pcnt <= pcnt + 7'd1;
    end
    assign tick = &(pcnt | ~((7'd1 << pre) - 7'd1));

    for (genvar i = 0; i < NCH; i++) begin : g_ch
        logic [15:0] top_s, duty_s, top_a, duty_a, cnt;
        always_ff @(posedge clk) begin
            if (rst) begin
                top_s  <= 16'd0;
                duty_s <= 16'd0;
            end else if (ch_we[i]) begin
                top_s  <= wdata[15:0];
                duty_s <= wdata[31:16];
            end
        end
        always_ff @(posedge clk) begin
            if (rst || !en[i]) begin
                cnt    <= 16'd0;
                top_a  <= rst ? 16'd0 : top_s;
                duty_a <= rst ? 16'd0 : duty_s;
                out[i] <= 1'b0;
            end else begin
                out[i] <= (cnt < duty_a);
                if (tick) begin
                    if (cnt == top_a) begin
                        cnt    <= 16'd0;
                        top_a  <= top_s;
                        duty_a <= duty_s;
                    end else begin
                        cnt <= cnt + 16'd1;
                    end
                end
            end
        end
        assign ch_q[32*i +: 32] = {duty_s, top_s};
    end

    // channel 0 is applied last, so it wins a shared pin
    always_comb begin
        pin_mask = 8'd0;
        pin_val  = 8'd0;
        for (int i = NCH - 1; i >= 0; i--)
            if (route[i]) begin
                pin_mask[pin[3*i +: 3]] = 1'b1;
                pin_val[pin[3*i +: 3]]  = out[i];
            end
    end
endmodule : tp_pwm
