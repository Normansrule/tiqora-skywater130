// qspi_props.svh — formal properties of the QSPI controller (qspi_ctrl),
// spliced in by syn/formal/run.sh. The claims are made at the pins, against a
// ghost memory that only watches chip select, sck and the four data lines:
// it counts sck rising edges since chip select fell, reads the command and
// address the controller clocked out, and tracks where a flash in continuous
// read mode is positioned (two nibbles a byte, after the dummy clocks).
// Q1 Bus: the two chip selects are never low together, sck only toggles with
//    a chip selected, and chip select stays high at least CS_HIGH clocks
//    between transactions (wake-up steps included).
// Q2 Drive: the controller drives all four lines while it clocks out a
//    command or address and on RAM write data, and never drives them once a
//    flash or a RAM read is past its first eight nibbles (the memory's turn).
// Q3 Flash read: the word returned is the eight nibbles the flash sent while
//    positioned at the requested address, after mode 0xA0 and the dummy
//    clocks (DUMMY_FLASH + rd_latency); this holds for streamed fetches too,
//    so a sequential fetch that skips the preamble can never misalign.
// Q4 RAM: a read sends 0xEB + address, waits DUMMY_RAM + rd_latency clocks,
//    returns the next eight nibbles; a write sends 0x38 + the address of the
//    first byte it touches and exactly the bytes the byte enables select.
// Requester contract (from the header): inputs hold still from the clock a
// request is taken until the answer; byte enables are those of a byte, an
// aligned half or a word (tp_ncore's only stores); addresses are word aligned (tp_bus
// sends imem/dmem addresses with the low two bits clear); rd_latency is
// fixed after reset. The wake-up sequence's bit pattern is left to simulation.
    logic f_past_ok = 1'b0;
    always @(posedge clk) f_past_ok <= 1'b1;
    initial assume (rst);
    always @(*) if (!f_past_ok) assume (rst);

    // ---- environment
    logic [2:0] f_lat;
    always @(posedge clk) f_lat <= rd_latency;
    always @(*) if (f_past_ok) assume (rd_latency == f_lat);
    always @(*) assume (addr[1:0] == 2'b00);
    logic        f_we, f_dev;
    logic [23:0] f_a;
    logic [31:0] f_wd;
    logic [3:0]  f_be;
    always @(posedge clk) if (state == Q_IDLE && req) begin
        f_a <= addr; f_we <= we; f_dev <= dev; f_wd <= wdata; f_be <= be;
    end
    // a store's byte enables: one byte, an aligned half, or the whole word
    always @(*) assume (be == 4'b0001 || be == 4'b0010 || be == 4'b0100 || be == 4'b1000 ||
                        be == 4'b0011 || be == 4'b1100 || be == 4'b1111);
    wire [1:0]  f_bs = be[0] ? 2'd0 : be[1] ? 2'd1 : be[2] ? 2'd2 : 2'd3;   // first byte written
    wire [2:0]  f_bn = {2'b0, be[0]} + {2'b0, be[1]} + {2'b0, be[2]} + {2'b0, be[3]};
    wire [31:0] f_bb = wdata >> {f_bs, 3'b000};                             // bytes from there up
    wire f_held = !rst && ((state != Q_IDLE && !waking) || rvalid);
    always @(*) if (f_past_ok && f_held)
        assume (addr == f_a && we == f_we && dev == f_dev && wdata == f_wd && be == f_be);

    // ---- the ghost memory, at the pins
    localparam logic [3:0] F_DF = DUMMY_FLASH[3:0];
    localparam logic [3:0] F_DR = DUMMY_RAM[3:0];
    wire        f_any  = !cs_flash_n || !cs_ram_n;
    wire  [4:0] f_dfl  = 5'd8 + {1'b0, F_DF} + {2'b0, f_lat};      // flash data starts at this rise
    logic [4:0] f_cnt;                                             // sck rises since chip select fell
    logic [31:0] f_cmd, f_rx, f_wdp;
    logic [23:0] f_pos;                                            // flash: next byte it will send
    logic        f_half;                                           // ... and the nibble within it
    logic [2:0]  f_high;                                           // clocks with both selects high
    wire  [31:0] f_w = {f_cmd[27:0], sd_out};
    always @(posedge clk) begin
        if (rst) f_high <= 3'd7;
        else if (!f_any) f_high <= (f_high == 3'd7) ? 3'd7 : f_high + 3'd1;
        else f_high <= 3'd0;
        if (sck) f_rx <= {f_rx[27:0], sd_in};
        if (rst || !f_any || waking) begin
            f_cnt <= 5'd0; f_cmd <= 32'd0; f_wdp <= 32'd0; f_half <= 1'b0;
        end else if (sck) begin
            if (f_cnt != 5'd31) f_cnt <= f_cnt + 5'd1;
            if (f_cnt < 5'd8) f_cmd <= f_w;
            if (f_cnt == 5'd7) begin f_pos <= f_w[31:8]; f_half <= 1'b0; end
            if (!cs_flash_n && f_cnt >= f_dfl) begin
                f_half <= !f_half;
                if (f_half) f_pos <= f_pos + 24'd1;
            end
            if (!cs_ram_n && f_cnt >= 5'd8) f_wdp <= {f_wdp[27:0], sd_out};
        end
    end

    // what the controller should be doing for the request it holds
    wire  [4:0]  f_dx   = cur_we ? 5'd0 : {1'b0, (cur_dev ? F_DR : F_DF)} + {2'b0, f_lat};
    wire  [3:0]  f_n    = cur_we ? {wr_bytes, 1'b0} : 4'd8;
    wire  [5:0]  f_k    = {2'b0, f_n} - {2'b0, nib_cnt};            // data nibbles done
    wire  [63:0] f_pw0  = {32'd0, prefix_word};
    wire  [63:0] f_wp0  = {32'd0, wr_payload};
    wire  [63:0] f_rx0  = {32'd0, f_rx};
    wire  [31:0] f_swap = {f_rx[7:0], f_rx[15:8], f_rx[23:16], f_rx[31:24]};
    wire  [24:0] f_nib  = {f_pos, f_half};                          // flash position in nibbles
    wire  [5:0]  f_done = 6'd8 - {2'b0, nib_cnt};
    wire  [4:0]  f_rdd  = 5'd8 + {1'b0, F_DR} + {2'b0, f_lat};

    always @(*) if (f_past_ok && !rst) begin
        // Q1
        assert (!(!cs_flash_n && !cs_ram_n));
        if (sck) assert (f_any);
        if (f_any && f_high != 3'd0) assert (f_high >= CS_HIGH[2:0]);
        // Q2
        if (!waking && sck && f_any && f_cnt < 5'd8) assert (sd_oe == 4'b1111);
        if (!waking && !cs_flash_n && f_cnt >= 5'd8) assert (sd_oe == 4'b0000);
        if (!waking && !cs_ram_n && f_cnt >= 5'd8 && f_cmd[31:24] == RAM_READ) assert (sd_oe == 4'b0000);
        if (!waking && !cs_ram_n && sck && f_cnt >= 5'd8 && f_cmd[31:24] == RAM_WRITE) assert (sd_oe == 4'b1111);
        // Q3 and Q4, on the clock the answer is given
        if (rvalid && !f_dev && !f_we) begin
            assert (!cs_flash_n && f_cmd[7:0] == FLASH_MODE && f_cnt >= f_dfl);
            assert (f_nib == {f_a + 24'd4, 1'b0});
            assert (rdata == f_swap);
        end
        if (rvalid && f_dev && !f_we) begin
            assert (f_cmd == {RAM_READ, f_a} && f_cnt == f_rdd + 5'd8);
            assert (rdata == f_swap);
        end
        if (rvalid && f_dev && f_we) begin                  // from be alone, not the RTL's table
            assert (f_cmd == {RAM_WRITE, f_a[23:2], f_bs} && f_cnt == 5'd8 + {1'b0, f_bn, 1'b0});
            assert (f_wdp == {32'd0, f_bb[7:0], f_bb[15:8], f_bb[23:16], f_bb[31:24]} >> (6'd32 - {f_bn, 3'b000}));
        end

        // ---- what makes it inductive: each state against the ghost
        assert (state <= Q_WGAP && wstep <= 3'd5);
        if (rvalid) assert (state == Q_IDLE);
        if (waking) assert (!stream_open && !rvalid);
        if (stream_open) assert (!cs_flash_n && cs_ram_n && f_cmd[7:0] == FLASH_MODE && f_cnt >= f_dfl);
        if (state == Q_IDLE) begin
            assert (sck == 1'b0 && phase == 1'b0 && cs_ram_n && cs_flash_n == !stream_open);
            if (stream_open) assert (f_nib == {next_seq_addr, 1'b0});
        end
        if (state == Q_DESEL || state == Q_PREFIX || state == Q_DUMMY || state == Q_DATA || state == Q_END)
            assert (cur_dev == f_dev && cur_we == f_we);
        if (state == Q_DESEL) begin
            assert (cs_flash_n && cs_ram_n && !sck && !phase && !stream_open);
            assert (desel_cnt <= CS_HIGH[2:0] && f_high >= CS_HIGH[2:0] - desel_cnt);
            assert (dummy_cnt == f_dx[3:0]);
        end
        if (state == Q_PREFIX || state == Q_DUMMY || state == Q_DATA || state == Q_END)
            assert (cs_flash_n == cur_dev && cs_ram_n == !cur_dev);
        if (state == Q_PREFIX || state == Q_DUMMY || state == Q_DATA || state == Q_WSHIFT)
            assert (sck == phase);
        if (state == Q_PREFIX) begin
            assert (nib_cnt >= 4'd1 && nib_cnt <= 4'd8 && !stream_open);
            assert (f_cnt == 5'd8 - {1'b0, nib_cnt} && dummy_cnt == f_dx[3:0]);
            assert (tx == prefix_word << {f_done[3:0], 2'b00});
            assert (f_cmd == (f_pw0 >> {nib_cnt, 2'b00}) && f_wdp == 32'd0);
        end
        if (state == Q_DUMMY) begin
            assert (dummy_cnt >= 4'd1 && {1'b0, dummy_cnt} <= f_dx && !cur_we && !stream_open);
            assert (f_cnt == 5'd8 + f_dx - {1'b0, dummy_cnt} && f_cmd == prefix_word);
            if (!cur_dev) assert (f_nib == {addr, 1'b0});
        end
        if (state == Q_DATA) begin
            assert (nib_cnt >= 4'd1 && nib_cnt <= f_n);
            if (!cur_we) assert (rx == (f_rx0 & ((64'd1 << {f_done, 2'b00}) - 64'd1)));
            if (!cur_dev && !cur_we)
                assert (f_cnt >= f_dfl && f_cmd[7:0] == FLASH_MODE && f_nib == {addr, 1'b0} + {19'd0, f_done});
            else begin
                assert (!stream_open && f_cmd == prefix_word);
                assert (f_cnt == 5'd8 + f_dx + {1'b0, f_k[3:0]});
            end
            if (cur_we) begin
                assert (tx == wr_payload << {f_k[3:0], 2'b00});
                if (cur_dev) assert (f_wdp == f_wp0 >> (6'd32 - {f_k[3:0], 2'b00}));
            end
        end
        if (state == Q_END) begin
            assert (nib_cnt == 4'd0 && !sck && !phase && (cur_dev || cur_we) && !stream_open);
            assert (f_cmd == prefix_word && f_cnt == 5'd8 + f_dx + {1'b0, f_n});
            if (!cur_we) assert (rx == f_rx);
            if (cur_we && cur_dev) assert (f_wdp == f_wp0 >> (6'd32 - {f_n, 2'b00}));
        end
        if (state == Q_WLOAD) begin
            assert (!sck && !phase);
            if (!f_any) assert (f_high >= CS_HIGH[2:0]);
        end
        if (state == Q_WSHIFT) assert (nib_cnt >= 4'd1 && cs_flash_n == !w_flash && cs_ram_n == w_flash);
        if (state == Q_WGAP) begin
            assert (cs_flash_n && cs_ram_n && !sck && !phase);
            assert (desel_cnt <= CS_HIGH[2:0] && f_high >= CS_HIGH[2:0] - desel_cnt);
        end
    end
