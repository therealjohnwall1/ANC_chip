// Actual anchor_top, serialized at rational 25 MHz / sample-rate deadlines.
// Only x and S_hat are files. e is computed here from *this RTL's* y.
module stress_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import globals::*;

  logic clk = 0;
  always #20 clk = ~clk;
  logic rst_n = 0;
  logic adc_valid = 0, err_valid = 0;
  logic [11:0] adc_data = 2048, err_data = 2048;
  logic adc_rdy, err_rdy, x_n_new, y_n_ready, w_n_updated;
  logic mu_saturated, x_f_ready, x_f_valid;
  sample_t x_n, x_tap_out, w_rd_data, sh_wr_data, sh_rd_data;
  logic [$clog2(HIST_DEPTH)-1:0] head_idx;
  accum_t y_n;
  logic [$clog2(TAP_LEN)-1:0] w_rd_sel = 0, sh_wr_sel = 0, sh_rd_sel = 0;
  logic sh_wr_en = 0;
  anchor_top dut (.*);

  longint cycle = 0;
  always @(posedge clk) cycle <= cycle + 1;
  longint x_plant[4], y_plant[TAP_LEN];
  logic [15:0] shat[TAP_LEN];
  int rate, samples, expected_taps, boundary, reset_at, fd, stim_fd, prime_fd;
  int prime_count, prime_codes[2*TAP_LEN+1], prime_input;
  string stim_path, shat_path, trace_path, prime_path, prime_trace_path;
  longint slot_index = 0, next_start;
  int epoch = 0;
  bit in_transaction = 0, updating = 0, priming = 0;

  function automatic longint rne(input longint value, input int shift);
    longint q, rem_bits, half;
    q = value >>> shift;
    rem_bits = value - (q <<< shift);
    half = 64'sd1 <<< (shift - 1);
    return q + longint'((rem_bits > half) || ((rem_bits == half) && ((q & 1) != 0)));
  endfunction

  function automatic longint clip16(input longint value);
    if (value > 32767) return 32767;
    if (value < -32768) return -32768;
    return value;
  endfunction

  function automatic longint p_coef(input int k);
    if (k == 0) return 0;
    if (boundary != 0) return 32767;
    case (k)
      1: return 16384;
      2: return 8192;
      default: return -4096;
    endcase
  endfunction

  // Observe public protocol and actual internal address generators, including
  // non-power-of-two holes. Do not suppress or mask invalid indexes.
  always @(negedge clk) begin
    if (rst_n) begin
      assert (int'(dut.w_tap_sel) < TAP_LEN) else $fatal(1, "W read index");
      assert (int'(dut.upd_tap_idx) < TAP_LEN) else $fatal(1, "update index");
      assert (int'(dut.u_s_hat_fir.sh_scan) < TAP_LEN) else $fatal(1, "S_hat index");
      assert (int'(dut.u_s_hat_fir.win_idx) <= TAP_LEN) else $fatal(1, "xf window index");
      if (adc_valid)
        assert (!updating) else $fatal(1, "driver sent x while updating");
      if (err_valid && x_f_valid)
        assert (in_transaction && !priming && !updating)
          else $fatal(1, "driver sent error outside legal update phase");
      if (w_n_updated)
        assert (updating) else $fatal(1, "unexpected/duplicate update completion");
    end
  end

  // adc accepted on the next rising edge; observe all completion pulses at
  // settled falling edges (no active-region/NBA races or missed simultaneous FIRs).
  task automatic firs(input int code, output longint start_cycle,
                      output longint actual_y, output int actual_xf);
    bit got_y, got_xf;
    got_y = 0;
    got_xf = 0;
    assert (!in_transaction && !updating) else $fatal(1, "overlapping sample");
    in_transaction = 1;
    adc_data = 12'(code);
    adc_valid = 1;
    start_cycle = cycle + 1;
    @(negedge clk);
    adc_valid = 0;
    while (!(got_y && got_xf)) begin
      if (y_n_ready) begin
        assert (!got_y) else $fatal(1, "duplicate y");
        got_y = 1;
        actual_y = y_n;
      end
      if (x_f_ready) begin
        assert (!got_xf) else $fatal(1, "duplicate xf");
        got_xf = 1;
        actual_xf = int'($signed(dut.u_s_hat_fir.xf_line[0]));
      end
      if (cycle - start_cycle >= (64'sd25_000_000 / longint'(rate)))
        $fatal(1, "FIR deadline missed");
      if (!(got_y && got_xf)) @(negedge clk);
    end
  endtask

  task automatic begin_update(input int code);
    assert (x_f_valid) else $fatal(1, "update before xf valid");
    // Need a fresh falling edge to avoid monitor/driver ordering ambiguity.
    @(negedge clk);
    err_data = 12'(code);
    err_valid = 1;
    @(negedge clk);
    err_valid = 0;
    updating = 1;
  endtask

  task automatic reset_and_prime();
    longint start_cycle, dummy_y;
    int dummy_xf;
    rst_n = 0;
    adc_valid = 0;
    err_valid = 0;
    sh_wr_en = 0;
    in_transaction = 0;
    updating = 0;
    repeat (4) @(negedge clk);
    assert (!x_f_valid && !w_n_updated && !y_n_ready) else $fatal(1, "reset status");
    rst_n = 1;
    // Deliberate early e while xf invalid: top must gate this away.
    err_valid = 1;
    err_data = 4095;
    repeat (2) @(negedge clk);
    err_valid = 0;
    for (int k = 0; k < TAP_LEN; k++) begin
      sh_wr_sel = $clog2(TAP_LEN)'(k);
      sh_wr_data = sample_t'(shat[k]);
      sh_wr_en = 1;
      @(negedge clk);
      sh_wr_en = 0;
      sh_rd_sel = $clog2(TAP_LEN)'(k);
      w_rd_sel = $clog2(TAP_LEN)'(k);
      @(negedge clk);
      assert (sh_rd_data === sample_t'(shat[k])) else $fatal(1, "S_hat readback");
      assert (w_rd_data === 0) else $fatal(1, "weights not reset");
    end
    for (int k = 0; k < 4; k++) x_plant[k] = 0;
    for (int k = 0; k < TAP_LEN; k++) y_plant[k] = 0;
    // Default: exactly N mixed nonzero references. The independent checker
    // checks xf starting at the FIRST prime sample against zero-init history.
    // Thus a 2-state simulator cannot hide stale-history contamination behind
    // a long zero flush. An explicit legacy flush-zero mode is also available.
    priming = 1;
    for (int k = 0; k < prime_count; k++) begin
      firs(prime_codes[k], start_cycle, dummy_y, dummy_xf);
      $fwrite(prime_fd, "%0d,%0d,%0d,%0d,%0d,%0d\n",
              epoch, k, prime_codes[k], dummy_y, dummy_xf, head_idx);
      for (int m = 3; m > 0; m--) x_plant[m] = x_plant[m-1];
      x_plant[0] = (longint'(prime_codes[k]) - 2048) * 16;
      in_transaction = 0;
      @(negedge clk);
    end
    priming = 0;
    assert (x_f_valid) else $fatal(1, "prime did not arm xf");
    next_start = cycle + 1;
    slot_index = 0;
  endtask

  initial begin : run
    int code, actual_xf, e_code, adc_clip, dac_clip, scanned;
    longint start_cycle, actual_y, d_acc, s_acc, d_q15, e_q15, y_raw, y_q15;
    longint adc_raw, latency, slot_cycles, mu_observed;
    if (!$value$plusargs("rate=%d", rate)) rate = 16000;
    if (!$value$plusargs("samples=%d", samples)) samples = 4096;
    if (!$value$plusargs("expected_taps=%d", expected_taps)) expected_taps = 32;
    if (!$value$plusargs("boundary=%d", boundary)) boundary = 0;
    if (!$value$plusargs("reset_at=%d", reset_at)) reset_at = -1;
    if (!$value$plusargs("stim=%s", stim_path)) $fatal(1, "missing stim");
    if (!$value$plusargs("shat=%s", shat_path)) $fatal(1, "missing shat");
    if (!$value$plusargs("trace=%s", trace_path)) $fatal(1, "missing trace");
    if (!$value$plusargs("prime=%s", prime_path)) $fatal(1, "missing prime");
    if (!$value$plusargs("prime_trace=%s", prime_trace_path)) $fatal(1, "missing prime_trace");
    if (!$value$plusargs("prime_count=%d", prime_count)) $fatal(1, "missing prime_count");
    assert (prime_count >= TAP_LEN && prime_count <= 2*TAP_LEN+1) else $fatal(1, "prime count");
    assert (TAP_LEN == expected_taps) else $fatal(1, "ANC_TAP_LEN compile contract ignored");
    assert (WORD_LEN == 16 && INPUT_WIDTH == 12 && ACCUM_LEN == 64 &&
            XF_FRAC == 14 && STEP_FRAC == 17 && LR_RAW == 3277 && EPS_RAW == 84 &&
            LR_FRAC == 15 && EPS_FRAC == 23)
      else $fatal(1, "arithmetic contract changed");
    $readmemh(shat_path, shat);
    stim_fd = $fopen(stim_path, "r");
    fd = $fopen(trace_path, "w");
    prime_fd = $fopen(prime_trace_path, "w");
    prime_input = $fopen(prime_path, "r");
    if (stim_fd == 0 || fd == 0 || prime_fd == 0 || prime_input == 0) $fatal(1, "file open failed");
    for (int k = 0; k < prime_count; k++) begin
      scanned = $fscanf(prime_input, "%d\n", prime_codes[k]);
      if (scanned != 1) $fatal(1, "bad prime stimulus");
    end
    $fclose(prime_input);
    $fwrite(prime_fd, "epoch,index,x_code,y_acc,xf,head\n");
    $fwrite(fd, "index,epoch,x_code,e_code,y_acc,xf,mu,mu_saturated,d_q15,e_q15,y_q15,dac_clipped,adc_clipped,latency,slot_cycles,head");
    for (int k = 0; k < TAP_LEN; k++) $fwrite(fd, ",w%0d", k);
    $fwrite(fd, "\n");
    @(negedge clk);
    reset_and_prime();
    for (int n = 0; n < samples; n++) begin
      if (n == reset_at) begin
        // Abort a real in-flight divider/update, not just an idle reset.
        firs(4095, start_cycle, actual_y, actual_xf);
        begin_update(4095);
        repeat (5) @(negedge clk);
        epoch++;
        reset_and_prime();
      end
      while (cycle + 1 < next_start) @(negedge clk);
      assert (cycle + 1 == next_start) else $fatal(1, "sample schedule slipped");
      scanned = $fscanf(stim_fd, "%d\n", code);
      if (scanned != 1 || code < 0 || code > 4095) $fatal(1, "bad stimulus");
      firs(code, start_cycle, actual_y, actual_xf);
      for (int k = 3; k > 0; k--) x_plant[k] = x_plant[k-1];
      x_plant[0] = (longint'(code) - 2048) * 16;
      y_raw = rne(actual_y, 15);
      y_q15 = clip16(y_raw);
      dac_clip = int'(y_raw != y_q15);
      for (int k = TAP_LEN-1; k > 0; k--) y_plant[k] = y_plant[k-1];
      y_plant[0] = y_q15;
      d_acc = 0;
      s_acc = 0;
      for (int k = 0; k < 4; k++) d_acc += p_coef(k) * x_plant[k];
      for (int k = 0; k < TAP_LEN; k++) s_acc += longint'($signed(shat[k])) * y_plant[k];
      d_q15 = rne(d_acc, 15);
      e_q15 = d_q15 - rne(s_acc, 15);
      adc_raw = rne(e_q15, 4);
      adc_clip = int'(adc_raw < -2048 || adc_raw > 2047);
      if (adc_raw < -2048) adc_raw = -2048;
      if (adc_raw > 2047) adc_raw = 2047;
      e_code = int'(adc_raw + 2048);
      begin_update(e_code);
      while (!w_n_updated) begin
        @(negedge clk);
        if (cycle - start_cycle >= (64'sd25_000_000 / longint'(rate)))
          $fatal(1, "update deadline missed");
      end
      latency = cycle - start_cycle + 1;
      mu_observed = longint'($signed(dut.u_error_block.mu_q));
      slot_cycles = ((slot_index+1)*64'sd25_000_000/longint'(rate)) -
                    (slot_index*64'sd25_000_000/longint'(rate));
      assert (latency < slot_cycles) else $fatal(1, "sample missed next deadline");
      $fwrite(fd, "%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",
              n, epoch, code, e_code, actual_y, actual_xf, mu_observed,
              mu_saturated, d_q15, e_q15, y_q15, dac_clip, adc_clip,
              latency, slot_cycles, head_idx);
      // Simulation-only inspection of the asynchronous debug port. Settle one
      // simulator precision step per address, NOT one real clock per tap: this
      // is arithmetic evidence, not a claim that an MCU can read all weights
      // between samples (nor a claim about SPI/MMIO bandwidth).
      for (int k = 0; k < TAP_LEN; k++) begin
        w_rd_sel = $clog2(TAP_LEN)'(k);
        #1ps;
        $fwrite(fd, ",%0d", $signed(w_rd_data));
      end
      @(negedge clk);
      updating = 0;  // completion pulse has now cleared
      $fwrite(fd, "\n");
      $fflush(fd);
      in_transaction = 0;
      slot_index++;
      next_start += slot_cycles;
      assert (cycle + 1 <= next_start) else $fatal(1, "readback exceeded slot");
    end
    $fclose(fd);
    $fclose(prime_fd);
    $fclose(stim_fd);
    $display("CAMPAIGN_PASS taps=%0d rate=%0d samples=%0d cycles=%0d", TAP_LEN, rate, samples, cycle);
    $finish;
  end
endmodule
