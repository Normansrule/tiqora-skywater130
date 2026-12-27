// wait_props.svh — formal properties of the Xpulse wait state machine in the
// nibble core (tp_ncore), spliced in by syn/formal/run.sh. Instruction words,
// load data, the timing unit's answers and its clock `t_now` are all free:
// the claims hold whatever the program and whatever the time does (including
// a TADJ jump or a wrap of the 32-bit clock).
// W1 Entry: the core enters TWAIT only from the XP clock of a TWAIT
//    instruction (custom-0, funct3 3) whose deadline is still ahead; one whose
//    deadline has passed (or is now) goes straight on to the next fetch.
// W2 Exit on the exact tick: in TWAIT the core moves on at the first clock
//    where signed(t_now - deadline) >= 0 (wrap-safe), and not one clock
//    sooner or later. The deadline is rs1 as handed to the timing unit
//    (t_rs1) on the XP clock.
// W3 Parked: while it waits, the instruction, the deadline, pc and the
//    ILLEGAL flag hold still, and nothing reaches the data bus or the timing
//    unit.
// W4 One operation at a time: the timing unit never sees an Xpulse
//    operation in the clock right after another, so a TADJ, which lands in
//    the clock after its own, has landed before any next instruction reads
//    the time, arms a deadline or waits (no instruction relies on another).
    logic f_past_ok = 1'b0;
    always @(posedge clk) f_past_ok <= 1'b1;
    initial assume (rst);
    always @(*) if (!f_past_ok) assume (rst);

    wire        f_is_wait = is_xp && f3 == tp_pkg::TF3_WAIT;
    logic [31:0] f_dl;                                       // the deadline taken on the XP clock
    always @(posedge clk) if (state == S_XP) f_dl <= t_rs1;
    wire        f_due  = ($signed(t_now - f_dl) >= 0);       // a different spelling from the RTL's
    wire        f_due_xp = ($signed(t_now - t_rs1) >= 0);

    logic       f_was_xpw, f_was_tw, f_was_due, f_was_xpdue, f_was_t;
    logic [31:2] f_pc;
    logic        f_ill;
    always @(posedge clk) begin
        f_was_xpw   <= !rst && state == S_XP && f_is_wait;
        f_was_t     <= !rst && t_valid;
        f_was_tw    <= !rst && state == S_TWAIT;
        f_was_due   <= f_due;
        f_was_xpdue <= f_due_xp;
        f_pc        <= pc;
        f_ill       <= illegal_q;
    end

    always @(*) if (f_past_ok && !rst) begin
        // W1
        if (f_was_xpw) assert (state == (f_was_xpdue ? S_FETCH : S_TWAIT));
        if (state == S_TWAIT) assert (f_was_xpw || f_was_tw);
        // W2
        if (f_was_tw) assert (state == (f_was_due ? S_FETCH : S_TWAIT));
        // W4
        if (f_was_t) assert (!t_valid);
        // W3
        if (state == S_TWAIT) begin
            assert (f_is_wait && mar == f_dl && !dmem_req && !t_valid);
            assert (pc == f_pc && illegal_q == f_ill);
        end
    end
