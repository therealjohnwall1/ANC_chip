// Check logical zero padding without relying on simulator-initialized storage.
// Poison the physical histories, then compare every visible raw/filtered entry
// from the first sample, through ring wraps, and after a dirty midstream reset.
module startup_tb;
  import globals::*;

  localparam int HW = $clog2(HIST_DEPTH);
  localparam int TW = $clog2(TAP_LEN);
  logic clk = 0, rst_n = 0, data_valid = 0;
  logic [INPUT_WIDTH-1:0] data_in = 0;
  sample_t x_n, x_tap_out, sh_rd_data;
  logic x_n_new, x_f_ready, x_f_valid;
  logic [HW-1:0] head_idx, x_tap_sel = 0;
  logic [TW-1:0] tap_idx = 0, sh_wr_sel = 0, sh_rd_sel = 0;
  sample_t sh_wr_data = 0;
  logic sh_wr_en = 0;
  xf_t x_fn_tap;

  sample_in si (
      .clk, .rst_n, .data_rdy(1'b1), .data_valid, .data_in,
      .x_n, .x_n_new, .head_idx, .x_tap_sel, .x_tap_out
  );
  s_hat_fir sf (
      .clk, .rst_n, .x_n_new, .x_n, .tap_idx, .x_fn_tap,
      .x_f_ready, .x_f_valid, .sh_wr_sel, .sh_wr_data, .sh_wr_en,
      .sh_rd_sel, .sh_rd_data
  );

  sample_t raw_model[HIST_DEPTH], x_model[TAP_LEN];
  xf_t xf_model[TAP_LEN+1];
  int model_head;
  always #5 clk = ~clk;

  task automatic check_raw();
    for (int k = 0; k < HIST_DEPTH; k++) begin
      x_tap_sel = HW'(k);
      #1;
      if (x_tap_out !== raw_model[k])
        $fatal(1, "raw k=%0d got=%0d expected=%0d", k, x_tap_out, raw_model[k]);
    end
  endtask

  task automatic check_xf();
    for (int k = 0; k < (1 << TW); k++) begin
      tap_idx = TW'(k);
      #1;
      if (k < TAP_LEN) begin
        if (x_fn_tap !== xf_model[k+1])
          $fatal(1, "xf k=%0d got=%0d expected=%0d", k, x_fn_tap, xf_model[k+1]);
      end else if (x_fn_tap !== 0)
        $fatal(1, "invalid xf k=%0d got=%0d", k, x_fn_tap);
    end
  endtask

  task automatic reset_and_load();
    @(negedge clk);
    rst_n = 0;
    data_valid = 0;
    sh_wr_en = 0;
    repeat (2) @(negedge clk);
    for (int k = 0; k < HIST_DEPTH; k++) raw_model[k] = 0;
    for (int k = 0; k < TAP_LEN; k++) x_model[k] = 0;
    for (int k = 0; k <= TAP_LEN; k++) xf_model[k] = 0;
    model_head = 0;
    check_raw();
    check_xf();
    if (x_f_valid !== 0) $fatal(1, "valid after reset");
    @(negedge clk);
    rst_n = 1;
    for (int k = 0; k < TAP_LEN; k++) begin
      @(negedge clk);
      sh_wr_sel = TW'(k);
      sh_wr_data = (k == 0) ? 16'sd16384 : ((k == TAP_LEN-1) ? -16'sd8192 : 16'sd0);
      sh_wr_en = 1;
      @(negedge clk);
      sh_wr_en = 0;
    end
  endtask

  task automatic sample_one(input int q);
    sample_t norm;
    accum_t v;
    @(negedge clk);
    data_in = INPUT_WIDTH'((q * 198 + 4090) & 4095);
    data_valid = 1;
    norm = sample_t'({~data_in[INPUT_WIDTH-1], data_in[INPUT_WIDTH-2:0],
                      {(WORD_LEN-INPUT_WIDTH){1'b0}}});
    raw_model[model_head] = norm;
    model_head = (model_head + 1) % HIST_DEPTH;
    for (int k = TAP_LEN-1; k > 0; k--) x_model[k] = x_model[k-1];
    x_model[0] = norm;
    for (int k = TAP_LEN; k > 0; k--) xf_model[k] = xf_model[k-1];
    v = accum_t'(x_model[0]) * 64'sd16384 - accum_t'(x_model[TAP_LEN-1]) * 64'sd8192;
    // Inputs are multiples of 32, so these coefficient products divide exactly.
    // The expected values do not depend on copying RTL's quantization algorithm.
    xf_model[0] = xf_t'(v >>> 16);
    @(negedge clk);
    data_valid = 0;
    wait (x_f_ready);
    @(negedge clk);
    if (x_f_valid !== 1) $fatal(1, "valid missing after first output");
    if (head_idx !== HW'(model_head)) $fatal(1, "head mismatch");
    check_raw();
    check_xf();
    if (sf.xf_line[0] !== xf_model[0])
      $fatal(1, "new xf mismatch q=%0d got=%0d expected=%0d", q, sf.xf_line[0], xf_model[0]);
  endtask

  initial begin
    #1;
    for (int k = 0; k < HIST_DEPTH; k++) si.hist[k] = sample_t'(32'h5a5a + k);
    for (int k = 0; k < TAP_LEN; k++) sf.x_line[k] = sample_t'(32'h6b6b + k);
    for (int k = 0; k <= TAP_LEN; k++) sf.xf_line[k] = xf_t'(32'h7c7c + k);
    reset_and_load();
    for (int q = 0; q < 2 * HIST_DEPTH + 3; q++) sample_one(q);
    reset_and_load();
    for (int q = 0; q < TAP_LEN + 3; q++) sample_one(q + 57);
    $display("PASS startup padding, dirty history, midstream reset, raw wraps, xf windows/invalid indices TAP_LEN=%0d",
             TAP_LEN);
    $finish;
  end

  initial begin
    #10000000;
    $fatal(1, "timeout");
  end
endmodule
