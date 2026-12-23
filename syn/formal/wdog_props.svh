// wdog_props.svh — spliced into a scratch copy of src/periph/tp_wdog.sv
// (syn/formal/run.sh). For every reachable state, any software stores:
// W1 (sticky): once EN is 1, only a reset clears it, and TO cannot change.
// W2 (ghost timer): a ghost count of clocks since the start or the last good
//    kick. The chip's reset rises exactly when that count has reached
//    2^(11+TO) or a wrong key was written while running, never otherwise.
// W3 (reset): once it rises it is held for exactly BITE clocks, during which
//    the watchdog is off with TO back at its reset value; FIRED is set by the
//    bite and cleared only by the external reset or a write of 1.
    logic        f_past_ok = 1'b0;
    always @(posedge clk) f_past_ok <= 1'b1;
    initial assume (rst);
    always @(*) if (!f_past_ok) assume (rst);

    logic [CW-1:0] f_since;
    logic [3:0]    f_held;
    wire  [CW-1:0] f_limit = {{(CW-1){1'b0}}, 1'b1} << (TOBASE + to);
    always @(posedge clk) begin
        if (rst || bite || !en || (kick_we && wdata == KEY)) f_since <= '0;
        else                                                 f_since <= f_since + 1'b1;
        if (rst) f_held <= 4'd0;
        else if (bite) f_held <= f_held + 4'd1;
        else f_held <= 4'd0;
    end

    always @(posedge clk) if (f_past_ok && !rst && !$past(rst)) begin
        // W1
        if ($past(en) && !$past(bite)) assert (en && to == $past(to));
        // W2: the cause of every bite, and every due bite happens
        if (!$past(bite)) begin
            assert (bite == ($past(en) && ($past(f_since) >= $past(f_limit)
                                           || ($past(kick_we) && $past(wdata) != KEY))));
        end
        // W3
        if ($past(bite)) assert (!en && to == TO_RESET);
        if (bite && !$past(bite)) assert (fired);
        if ($past(fired) && !fired) assert (!$past(bite) && $past(ctrl_we) && $past(wdata[1]));
    end
    always @(*) if (f_past_ok && !rst) begin
        assert (bite == (f_held < BITE && bite_cnt == BITE - f_held && bite_cnt != 0));
        // what makes it inductive
        if (!bite) begin
            assert (cnt == f_since);
            if (en) assert (cnt <= f_limit);
            else    assert (cnt == '0);
        end else if (f_held != 0) assert (cnt == '0 && !en);
    end
