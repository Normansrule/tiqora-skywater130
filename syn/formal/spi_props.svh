// spi_props.svh — spliced into a scratch copy of src/periph/tp_spi.sv
// (syn/formal/run.sh). For every reachable state, any software stores and
// any MISO level:
// S1 (locked): the divider, mode and pins never change during a transfer,
//    and a transfer starts only from a store to SPI_DATA while idle.
// S2 (clock): during a transfer SCK is p[0] ^ CPOL ^ CPHA in half period p
//    and changes only on the clock a half period ends; between transfers
//    it is CPOL (one clock after CPOL is written); a transfer ends only
//    after its sixteenth half period.
// S3 (data): MOSI shows bit 7 - p/2 of the byte stored, low between
//    transfers; at the end of each odd half period the bit shifted in is
//    the synchronised MISO of that clock.
// S4 (pins): at reset nothing is routed; with EN, SCK is on its pin and
//    MOSI on its own (SCK wins a shared pin); without EN, no pin.
    logic f_past_ok = 1'b0;
    always @(posedge clk) f_past_ok <= 1'b1;
    initial assume (rst);
    always @(*) if (!f_past_ok) assume (rst);
    // tp_periph decodes one register per store
    always @(*) assume (!(ctrl_we && data_we));

    logic [7:0] f_tx;                      // the byte of the transfer in progress
    always @(posedge clk) if (!busy && data_we) f_tx <= wdata[7:0];

    always @(posedge clk) if (f_past_ok && !rst && !$past(rst)) begin
        // S1
        if ($past(busy)) assert (div == $past(div) && cpol == $past(cpol) && cpha == $past(cpha) && en == $past(en)
                                 && sck_pin == $past(sck_pin) && mosi_pin == $past(mosi_pin) && miso_pin == $past(miso_pin));
        if (busy && !$past(busy)) assert ($past(data_we) && phase == 4'd0 && hcnt == div);
        // S2
        if (busy && $past(busy) && sck != $past(sck)) assert ($past(last));
        if (busy && $past(busy) && phase != $past(phase)) assert ($past(last) && phase == $past(phase) + 4'd1);
        if (!busy && $past(busy)) assert ($past(last) && $past(phase) == 4'd15);
        if (!busy && !$past(busy)) assert (sck == $past(cpol) && !mosi);
        if (!busy && $past(busy)) assert (sck == cpol && !mosi);
        // S3
        if ($past(busy) && $past(last) && $past(phase[0])) assert (sh == {$past(sh[6:0]), $past(miso)});
    end
    always @(*) if (f_past_ok && !rst && busy) begin
        assert (hcnt <= div);
        assert (sck == (phase[0] ^ cpol ^ cpha));
        assert (mosi == f_tx[3'd7 - phase[3:1]]);
        // (for induction) the bits still to send sit at the top of the shift
        // register, above the bits already received
        assert (mosi == sh[7] && (sh >> phase[3:1]) == (f_tx & (8'hFF >> phase[3:1])));
    end
    always @(posedge clk) if (f_past_ok && $past(rst)) begin
        assert (pin_mask == 8'd0 && !en && !busy);
    end
    // S4
    always @(*) if (f_past_ok && !rst) begin
        if (!en) assert (pin_mask == 8'd0);
        if (en) begin
            assert (pin_mask == ((8'd1 << sck_pin) | (8'd1 << mosi_pin)));
            assert (pin_val[sck_pin] == sck);
            if (mosi_pin != sck_pin) assert (pin_val[mosi_pin] == mosi);
            assert ((pin_val & ~pin_mask) == 8'd0);
        end
    end
