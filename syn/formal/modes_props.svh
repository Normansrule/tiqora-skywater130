// modes_props.svh — the CPU/GPU/TPU mode switch in the nibble core (tp_ncore
// built with TIQORA_MODES), spliced in by syn/formal/run.sh. Instructions,
// memory and timing-unit answers are free.
// K1 Reset gives CPU mode; the mode is always CPU, GPU or TPU (0..2), and it changes only on the
//    execute (XP) clock of an MSET, to MSET's immediate.
// K2 A GPU instruction reaches its execute clock only in GPU mode, a TPU
//    instruction only in TPU mode (and only TMAC..TSET with funct7 0), so the
//    accumulator can only move in TPU mode.
// K3 A GPU or TPU instruction decoded in any other mode is skipped: the core
//    latches ILLEGAL and goes to the next fetch, with no execute clock.
    logic f_past_ok = 1'b0;
    always @(posedge clk) f_past_ok <= 1'b1;
    initial assume (rst);
    always @(*) if (!f_past_ok) assume (rst);
    logic [1:0] f_mode;
    logic       f_set, f_bad, f_wasrst;
    logic [1:0] f_imm;
    always @(posedge clk) begin
        f_mode <= mode;
        f_wasrst <= rst;
        f_set  <= !rst && state == S_XP && is_mx && f3 == tp_pkg::MF3_SET;
        f_imm  <= ir[21:20];
        f_bad  <= !rst && state == S_PASS && !second && last &&
                  ((is_gpu && mode != tp_pkg::MODE_GPU) || (is_tpu && mode != tp_pkg::MODE_TPU));
    end
    always @(*) if (f_past_ok && !rst) begin
        assert (mode <= 2'd2);
        if (f_wasrst) assert (mode == tp_pkg::MODE_CPU);          // reset starts in CPU mode
        else if (f_set) assert (mode == f_imm); else assert (mode == f_mode);
        if (state == S_XP && is_gpu) assert (mode == tp_pkg::MODE_GPU && f7 == 7'h00);
        if (state == S_XP && is_tpu) assert (mode == tp_pkg::MODE_TPU && f7 == 7'h00 && f3 <= tp_pkg::UF3_SET);
        if (f_bad) assert (illegal_q && state == S_FETCH);
    end
