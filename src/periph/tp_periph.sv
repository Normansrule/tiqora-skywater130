// tp_periph.sv — GPIO and UART registers, at 0x3000_0000.
//
//   offset  name        access  meaning
//   0x00    GPIO_OUT    RW      value driven on uo_out[7:0] (pins in GPIO mode)
//   0x04    GPIO_IN     R       ui_in[7:0], synchronized
//   0x08    GPIO_SEL    RW      per pin: 1 = built-in function, 0 = GPIO_OUT
//                               (reset 0xFF: every pin shows its function)
//   0x0C    UART_DATA   W       send a byte (ignored while TX_BUSY)
//                       R       last received byte; reading clears
//                               RX_VALID and RX_OVERRUN
//   0x10    UART_STAT   R       bit 0 TX_BUSY, 1 RX_VALID, 2 RX_OVERRUN
//   0x14    UART_DIV    RW      clocks per bit, reset 434 (115,200 @ 50 MHz)
//   0x18    GPIO_SET    W       GPIO_OUT |=  value
//   0x1C    GPIO_CLR    W       GPIO_OUT &= ~value
//   0x20    GPIO_XOR    W       GPIO_OUT ^=  value
//
// With TIQORA_PERIPH_PLUS defined (the general builds; never the Tiny
// Tapeout tile, whose netlist syn/tile_identity.sh keeps byte-identical):
//
//   0x24    WDOG_CTRL   RW      watchdog: EN, FIRED, TO      (tp_wdog.sv)
//   0x28    WDOG_KICK   W       0xA5 restarts the timeout    (tp_wdog.sv)
//   0x2C    PWM_CTRL    RW      enables, prescaler, pins     (tp_pwm.sv)
//   0x30    PWM0        RW      {DUTY, TOP} of channel 0     (tp_pwm.sv)
//   0x34    PWM1        RW      {DUTY, TOP} of channel 1     (tp_pwm.sv)
//   0x38    SPI_CTRL    RW      SPI master: divider, mode, pins (tp_spi.sv)
//   0x3C    SPI_DATA    RW      start a transfer / last byte (tp_spi.sv)
//
// Without it those offsets read 0 and ignore writes. docs/PERIPH.md has the
// contract and the measured cost.
//
// With TIQORA_PERIPH_PLUS or TIQORA_MODES (every general build) the UART
// receiver also queues up to four bytes (docs/ROADMAP.md rank 5):
// UART_DATA reads the oldest and takes it off the queue, RX_VALID means at
// least one is waiting, UART_STAT bits 5:3 count them (RX_LEVEL, 0 to 4),
// and RX_OVERRUN means a byte landed while all four were full and was
// dropped (the four kept stay intact); reading UART_DATA clears it. A host
// can then send a short command while the processor sleeps in TWAIT.
//
// SET/CLR/XOR are the RP2040's trick: changing one pin is a single store,
// with no read-modify-write and no race against other code touching other
// pins. They cost a few gates.
//
// Every access completes in the clock it is issued, like the sync unit's
// registers.
`ifdef TIQORA_PERIPH_PLUS
`define TP_UART_RXQ
`elsif TIQORA_MODES
`define TP_UART_RXQ
`endif
`default_nettype none

module tp_periph #(
    // clocks per UART bit after reset: 434 = 115,200 baud at 50 MHz.
    // Simulation overrides it to keep bootloader tests short.
    parameter logic [11:0] DIV_RESET = 12'd434
) (
    input  wire  logic        clk,
    input  wire  logic        rst,
    // bus slave
    input  wire  logic        req,
    input  wire  logic [3:0]  addr,       // word offset
    input  wire  logic        we,
    input  wire  logic [31:0] wdata,
    output logic [31:0]       rdata,
    // pins
    input  wire  logic [7:0]  gpio_in,    // already synchronized
    output logic [7:0]        gpio_out,
    output logic [7:0]        gpio_sel,
    output logic              uart_tx,
`ifdef TIQORA_PERIPH_PLUS
    input  wire  logic        rst_ext,    // the external reset alone (the watchdog's)
    output logic              wdog_bite,  // tp_soc ORs it into every other reset
    output logic [7:0]        pwm_mask,   // pins whose function is a PWM channel or SPI
    output logic [7:0]        pwm_val,    // (PWM first, then SCK, then MOSI)
`endif
    input  wire  logic        uart_rx     // already synchronized
);
    localparam logic [3:0] R_OUT  = 4'd0;
    localparam logic [3:0] R_IN   = 4'd1;
    localparam logic [3:0] R_SEL  = 4'd2;
    localparam logic [3:0] R_DATA = 4'd3;
    localparam logic [3:0] R_STAT = 4'd4;
    localparam logic [3:0] R_DIV  = 4'd5;
    localparam logic [3:0] R_SET  = 4'd6;
    localparam logic [3:0] R_CLR  = 4'd7;
    localparam logic [3:0] R_XOR  = 4'd8;
`ifdef TIQORA_PERIPH_PLUS
    localparam logic [3:0] R_WCTL = 4'd9;
    localparam logic [3:0] R_KICK = 4'd10;
    localparam logic [3:0] R_PCTL = 4'd11;
    localparam logic [3:0] R_PWM0 = 4'd12;
    localparam logic [3:0] R_PWM1 = 4'd13;
    localparam logic [3:0] R_SCTL = 4'd14;
    localparam logic [3:0] R_SDAT = 4'd15;
`endif

    logic        wr, rd;
    assign wr = req &&  we;
    assign rd = req && !we;

    logic [11:0] div;
    logic        tx_busy, rx_valid, rx_overrun;
    logic [7:0]  rx_data;
`ifdef TP_UART_RXQ
    logic        u_valid, u_overrun;
    logic [7:0]  u_data;
`endif

    always_ff @(posedge clk) begin
        if (rst) begin
            gpio_out <= 8'h00;
            gpio_sel <= 8'hFF;
            div      <= DIV_RESET;
        end else if (wr) begin
            unique case (addr)
                R_OUT:   gpio_out <= wdata[7:0];
                R_SEL:   gpio_sel <= wdata[7:0];
                R_DIV:   div      <= wdata[11:0];
                R_SET:   gpio_out <= gpio_out |  wdata[7:0];
                R_CLR:   gpio_out <= gpio_out & ~wdata[7:0];
                R_XOR:   gpio_out <= gpio_out ^  wdata[7:0];
                default: ;
            endcase
        end
    end

    tp_uart u_uart (
        .clk       (clk),
        .rst       (rst),
        .div       (div),
        .tx_start  (wr && addr == R_DATA),
        .tx_data   (wdata[7:0]),
        .tx_busy   (tx_busy),
        .tx        (uart_tx),
        .rx        (uart_rx),
`ifdef TP_UART_RXQ
        .rx_ack    (u_valid),          // the queue takes each byte a clock after it lands
        .rx_data   (u_data),
        .rx_valid  (u_valid),
        .rx_overrun(u_overrun)         // never set: bytes land 10 bit times apart
`else
        .rx_ack    (rd && addr == R_DATA),
        .rx_data   (rx_data),
        .rx_valid  (rx_valid),
        .rx_overrun(rx_overrun)
`endif
    );
`ifdef TP_UART_RXQ
    // ---- four-byte receive queue, first in, first out ----
    logic [7:0] rxq [4];
    logic [1:0] rxq_wp, rxq_rp;
    logic [2:0] rx_level;
    wire rxq_pop  = rd && (addr == R_DATA) && (rx_level != 3'd0);
    wire rxq_push = u_valid && ((rx_level != 3'd4) || rxq_pop);  // a read frees a slot
    wire _unused_u_overrun = u_overrun;
    assign rx_data  = rxq[rxq_rp];
    assign rx_valid = (rx_level != 3'd0);
    always_ff @(posedge clk) begin
        if (rxq_push) rxq[rxq_wp] <= u_data;     // storage needs no reset
        if (rst) begin
            rxq_wp <= 2'd0; rxq_rp <= 2'd0; rx_level <= 3'd0; rx_overrun <= 1'b0;
        end else begin
            if (rxq_push) rxq_wp <= rxq_wp + 2'd1;
            if (rxq_pop)  rxq_rp <= rxq_rp + 2'd1;
            rx_level <= rx_level + {2'd0, rxq_push} - {2'd0, rxq_pop};
            if (u_valid && !rxq_push)        rx_overrun <= 1'b1;  // full: dropped
            else if (rd && addr == R_DATA)   rx_overrun <= 1'b0;
        end
    end
`endif

`ifdef TIQORA_PERIPH_PLUS
    logic [31:0]      wdog_rdata;
    logic [15:0]      pwm_ctrl;
    logic [63:0]      pwm_ch;
    logic [7:0]       ch_mask, ch_val, spi_mask, spi_val;
    logic [31:0]      spi_ctrl, spi_data;

    tp_wdog u_wdog (
        .clk       (clk),
        .rst       (rst_ext),
        .ctrl_we   (wr && addr == R_WCTL),
        .kick_we   (wr && addr == R_KICK),
        .wdata     (wdata[7:0]),
        .ctrl_rdata(wdog_rdata),
        .bite      (wdog_bite)
    );

    tp_pwm u_pwm (
        .clk     (clk),
        .rst     (rst),
        .ctrl_we (wr && addr == R_PCTL),
        .ch_we   ({wr && addr == R_PWM1, wr && addr == R_PWM0}),
        .wdata   (wdata),
        .ctrl_q  (pwm_ctrl),
        .ch_q    (pwm_ch),
        .pin_mask(ch_mask),
        .pin_val (ch_val)
    );

    tp_spi u_spi (
        .clk     (clk),
        .rst     (rst),
        .ctrl_we (wr && addr == R_SCTL),
        .data_we (wr && addr == R_SDAT),
        .wdata   (wdata),
        .pins_in (gpio_in),
        .ctrl_q  (spi_ctrl),
        .data_q  (spi_data),
        .pin_mask(spi_mask),
        .pin_val (spi_val)
    );

    // a PWM channel wins a pin it shares with SCK or MOSI
    assign pwm_mask = ch_mask | spi_mask;
    assign pwm_val  = (ch_mask & ch_val) | (~ch_mask & spi_mask & spi_val);
`endif

    always_comb begin
        unique case (addr)
            R_OUT:   rdata = {24'd0, gpio_out};
            R_IN:    rdata = {24'd0, gpio_in};
            R_SEL:   rdata = {24'd0, gpio_sel};
            R_DATA:  rdata = {24'd0, rx_data};
`ifdef TP_UART_RXQ
            R_STAT:  rdata = {26'd0, rx_level, rx_overrun, rx_valid, tx_busy};
`else
            R_STAT:  rdata = {29'd0, rx_overrun, rx_valid, tx_busy};
`endif
            R_DIV:   rdata = {20'd0, div};
`ifdef TIQORA_PERIPH_PLUS
            R_WCTL:  rdata = wdog_rdata;
            R_PCTL:  rdata = {16'd0, pwm_ctrl};
            R_PWM0:  rdata = pwm_ch[31:0];
            R_PWM1:  rdata = pwm_ch[63:32];
            R_SCTL:  rdata = spi_ctrl;
            R_SDAT:  rdata = spi_data;
`endif
            default: rdata = 32'd0;
        endcase
    end

    wire _unused = &{1'b0, wdata[31:12], 1'b0};
endmodule : tp_periph
`ifdef TP_UART_RXQ
`undef TP_UART_RXQ
`endif
