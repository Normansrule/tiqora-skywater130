// pwm_props.svh — spliced into a scratch copy of src/periph/tp_pwm.sv
// (syn/formal/run.sh). For every reachable state, any software stores:
// P1 (glitch-free): a running channel changes its period and duty only on
//    the clock its counter wraps to 0, so every period is whole.
// P2 (shape): the counter of a running channel never passes its period, and
//    the output is the compare of the previous clock (high while the count
//    is below DUTY), low while the channel is off.
// P3 (pins): at reset nothing is routed and no channel runs, so the pins
//    are the chip's own; a routed pin shows its channel (channel 0 on a
//    shared pin).
    logic f_past_ok = 1'b0;
    always @(posedge clk) f_past_ok <= 1'b1;
    initial assume (rst);
    always @(*) if (!f_past_ok) assume (rst);

    always @(posedge clk) if (f_past_ok && !rst && !$past(rst)) begin
        if ($past(en[0]) && en[0] && (g_ch[0].top_a != $past(g_ch[0].top_a) || g_ch[0].duty_a != $past(g_ch[0].duty_a)))
            assert (g_ch[0].cnt == 16'd0 && $past(g_ch[0].cnt) == $past(g_ch[0].top_a) && $past(tick));
        if ($past(en[1]) && en[1] && (g_ch[1].top_a != $past(g_ch[1].top_a) || g_ch[1].duty_a != $past(g_ch[1].duty_a)))
            assert (g_ch[1].cnt == 16'd0 && $past(g_ch[1].cnt) == $past(g_ch[1].top_a) && $past(tick));
        if ($past(en[0])) assert (out[0] == ($past(g_ch[0].cnt) < $past(g_ch[0].duty_a)));
        else              assert (!out[0]);
        if ($past(en[1])) assert (out[1] == ($past(g_ch[1].cnt) < $past(g_ch[1].duty_a)));
        else              assert (!out[1]);
    end
    always @(posedge clk) if (f_past_ok && !rst && !$past(rst)) begin
        // a channel off for a clock has its counter at 0; both off, the prescaler too
        if (!$past(en[0])) assert (g_ch[0].cnt == 16'd0 && g_ch[0].top_a == $past(g_ch[0].top_s));
        if (!$past(en[1])) assert (g_ch[1].cnt == 16'd0 && g_ch[1].top_a == $past(g_ch[1].top_s));
        if ($past(en) == '0) assert (pcnt == 7'd0);
    end
    always @(posedge clk) if (f_past_ok && $past(rst)) begin
        assert (pin_mask == 8'd0 && en == '0 && out == '0);
    end
    always @(*) if (f_past_ok && !rst) begin
        assert (g_ch[0].cnt <= g_ch[0].top_a || !en[0]);
        assert (g_ch[1].cnt <= g_ch[1].top_a || !en[1]);
        if (route[0]) assert (pin_mask[pin[2:0]] && pin_val[pin[2:0]] == out[0]);
        if (route[1] && !(route[0] && pin[2:0] == pin[5:3])) assert (pin_mask[pin[5:3]] && pin_val[pin[5:3]] == out[1]);
        assert ((pin_mask & ~(({7'd0, route[0]} << pin[2:0]) | ({7'd0, route[1]} << pin[5:3]))) == 8'd0);
    end
