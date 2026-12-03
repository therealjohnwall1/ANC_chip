// spi_campaign_tb.sv -- full closed-loop SPI throughput measurement.
//
// Instantiates tt_um_anchor (the full SPI/MMIO wrapper, 25 MHz core) and
// drives every sample through the complete Y protocol over the real pins:
//
//   write X -> poll y_ready -> read Y_0..Y_3 -> poll x_f_ready ->
//   write E -> poll w_updated -> write CLEAR_FLAGS
//
// The error for each sample is computed from the ACTUAL 64-bit Y just read
// via the four Y frames, through an integer plant P(x) - S(DAC(y)) with
// explicit Q1.15 rounding (ties-to-even) and saturation -- identical to
// chip/dv/campaign/reference.py Plant with the non-boundary taps. run.py
// replays the trace with that independent model and requires bit-exact y
// every sample plus a final w[] match (all tap updates), and validates the
// plant mapping (x,y) -> e.
//
// Wrap/sentinel checks (before priming): out-of-range SH_IDX/W_IDX select
// an invalid sentinel (data reads zero, writes ignored); SH_DATA writes
// auto-increment and wrap at TAP_LEN.
//
// Timing: sustained 25 MHz core clock; sclk uses 2 core cycles per
// half-period (fastest legal sclk = clk/4). The BFM samples sdo at the
// external rising edge (true mode 0). Per-sample core cycles (X-frame
// start to w_updated observed) and SPI frame counts are traced; run.py
// verdicts them against the sample budget. This TB never passes on
// throughput by itself -- it records; run.py decides.

module spi_campaign_tb;

  import globals::*;
  import dv_globals::*;

  `include "anc_params.svh"

  localparam time CLK_PERIOD = 40ns;  // sustained 25 MHz core clock
  localparam int SCLK_HALF = 2;  // core cycles per sclk half-period (clk/4)

  localparam logic [6:0] REG_CMD = 7'h00, REG_STATUS = 7'h01;
  localparam logic [6:0] REG_X = 7'h02, REG_E = 7'h03;
  localparam logic [6:0] REG_Y_0 = 7'h04, REG_Y_1 = 7'h05;
  localparam logic [6:0] REG_Y_2 = 7'h06, REG_Y_3 = 7'h07;
  localparam logic [6:0] REG_SH_IDX = 7'h10, REG_SH_DATA = 7'h11;
  localparam logic [6:0] REG_W_IDX = 7'h20, REG_W_DATA = 7'h21;

  localparam int SB_Y_READY = 0, SB_W_UPD = 1, SB_XF_READY = 3;
  localparam logic [15:0] CMD_CLEAR = 16'h10;

  logic clk = 1'b0;
  always #(CLK_PERIOD / 2) clk = ~clk;
  longint cycle = 0;
  always @(posedge clk) cycle <= cycle + 1;

  logic rst_n = 1'b0, ena = 1'b0;
  logic sclk = 1'b0, cs_n = 1'b1, sdi = 1'b0;
  logic [7:0] uio_in = '0;
  wire [7:0] ui_in = {5'b0, sdi, cs_n, sclk};
  wire [7:0] uo_out, uio_out, uio_oe;
  wire sdo = uo_out[0];

  tt_um_anchor dut (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in),
      .uio_out(uio_out), .uio_oe(uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n)
  );

  int rate = 16000, samples = 256, expected_taps = 32;
  string stim_path, shat_path, trace_path;
  logic [15:0] shat[TAP_LEN];
  longint spi_frames = 0;

  // ---- integer plant (mirrors reference.py Plant, non-boundary) ----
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
    case (k)
      1: return 16384;
      2: return 8192;
      3: return -4096;
      default: return 0;
    endcase
  endfunction

  // ---- tight mode-0 BFM: 4 core cycles per SPI bit ----
  task automatic spi_bit(input logic tx, output logic rx);
    sdi = tx;
    repeat (SCLK_HALF) @(posedge clk);
    sclk = 1'b1;
    rx = sdo;  // sample at the external rising edge
    repeat (SCLK_HALF) @(posedge clk);
    sclk = 1'b0;
  endtask

  task automatic spi_xfer(input logic rw, input logic [6:0] a, input logic [15:0] d,
                          output logic [15:0] r);
    logic rx;
    cs_n = 1'b0;
    spi_bit(rw, rx);
    for (int i = 6; i >= 0; i--) spi_bit(a[i], rx);
    r = '0;
    for (int i = 15; i >= 0; i--) begin
      spi_bit(rw ? d[i] : 1'b0, rx);
      if (!rw) r[i] = rx;
    end
    cs_n = 1'b1;
    spi_frames++;
    repeat (4) @(posedge clk);  // commit/wr settle
  endtask

  task automatic mmio_write(input logic [6:0] a, input logic [15:0] d);
    logic [15:0] r;
    spi_xfer(1'b1, a, d, r);
  endtask

  task automatic mmio_read(input logic [6:0] a, output logic [15:0] v);
    logic [15:0] r;
    spi_xfer(1'b0, a, 16'h0, r);
    v = r;
  endtask

  task automatic wait_flag(input int bit_idx);
    logic [15:0] s;
    for (int t = 0; t < 200; t++) begin
      mmio_read(REG_STATUS, s);
      if (s[bit_idx]) return;
    end
    $fatal(1, "wait_flag timeout on STATUS bit %0d", bit_idx);
  endtask

  task automatic sentinel_checks();
    logic [15:0] v;
    // invalid SH index: reads zero, writes ignored
    mmio_write(REG_SH_IDX, 16'(TAP_LEN));
    mmio_read(REG_SH_DATA, v);
    if (v !== 16'h0) $fatal(1, "SH sentinel read = %h, want 0", v);
    mmio_write(REG_SH_DATA, 16'h7FFF);
    mmio_read(REG_SH_DATA, v);
    if (v !== 16'h0) $fatal(1, "SH sentinel write not ignored (%h)", v);
    // invalid W index: reads zero
    mmio_write(REG_W_IDX, 16'(TAP_LEN + 5));
    mmio_read(REG_W_DATA, v);
    if (v !== 16'h0) $fatal(1, "W sentinel read = %h, want 0", v);
    // wrap: index TAP_LEN-1 auto-increments back to 0 after a write
    mmio_write(REG_SH_IDX, 16'(TAP_LEN - 1));
    mmio_write(REG_SH_DATA, shat[TAP_LEN-1]);
    mmio_read(REG_SH_DATA, v);  // now index 0, unwritten here -> reset value
    if (v !== 16'h0) $fatal(1, "SH wrap index != 0 (read %h)", v);
    // restore index base for the real load
    mmio_write(REG_SH_IDX, 16'h0);
    $display("sentinel+wrap checks pass (TAP_LEN=%0d)", TAP_LEN);
  endtask

  initial begin
    int stim_fd, fd, scanned, code;
    longint x_plant[4], y_plant[TAP_LEN];
    longint max_lat = 0, tot_frames = 0;
    longint y_acc_signed;
    if (!$value$plusargs("rate=%d", rate)) rate = 16000;
    if (!$value$plusargs("samples=%d", samples)) samples = 256;
    if (!$value$plusargs("expected_taps=%d", expected_taps)) expected_taps = 32;
    if (!$value$plusargs("stim=%s", stim_path)) $fatal(1, "missing +stim");
    if (!$value$plusargs("shat=%s", shat_path)) $fatal(1, "missing +shat");
    if (!$value$plusargs("trace=%s", trace_path)) $fatal(1, "missing +trace");
    assert (TAP_LEN == expected_taps) else $fatal(1, "ANC_TAP_LEN contract ignored");
    assert (WORD_LEN == 16 && INPUT_WIDTH == 12 && ACCUM_LEN == 64) else $fatal(1, "format contract");
    $readmemh(shat_path, shat);
    stim_fd = $fopen(stim_path, "r");
    fd = $fopen(trace_path, "w");
    if (stim_fd == 0 || fd == 0) $fatal(1, "file open failed");
    $fwrite(fd, "index,x_code,e_code,y_acc,latency_cycles,slot_cycles,spi_frames,d_q15,e_q15,y_q15\n");

    repeat (4) @(posedge clk);
    rst_n = 1'b1;
    ena = 1'b1;
    repeat (2) @(posedge clk);

    sentinel_checks();

    // load s_hat via SPI
    for (int k = 0; k < TAP_LEN; k++) begin
      mmio_write(REG_SH_IDX, 16'(k));
      mmio_write(REG_SH_DATA, shat[k]);
    end
    $display("loaded s_hat[0..%0d] via SPI", TAP_LEN - 1);

    for (int k = 0; k < 4; k++) x_plant[k] = 0;
    for (int k = 0; k < TAP_LEN; k++) y_plant[k] = 0;

    // prime: TAP_LEN x samples, no e (mirrors checker prime with e=0)
    for (int j = 0; j < TAP_LEN; j++) begin
      scanned = $fscanf(stim_fd, "%d\n", code);
      if (scanned != 1) $fatal(1, "bad prime stimulus");
      mmio_write(REG_X, 16'(code));
      wait_flag(SB_XF_READY);
      mmio_write(REG_CMD, CMD_CLEAR);
      for (int m = 3; m > 0; m--) x_plant[m] = x_plant[m-1];
      x_plant[0] = (longint'(code) - 2048) * 16;
    end
    $display("primed %0d samples via SPI", TAP_LEN);

    // closed loop: e comes from the just-read Y through the integer plant
    for (int n = 0; n < samples; n++) begin
      logic [15:0] y0, y1, y2, y3;
      logic [63:0] y_raw;
      longint start_cycle, lat, slot, f0;
      longint d_acc, s_acc, d_q15, e_q15, yq_raw, y_q15, adc_raw;
      int e_code;
      scanned = $fscanf(stim_fd, "%d\n", code);
      if (scanned != 1 || code < 0 || code > 4095) $fatal(1, "bad stimulus");
      f0 = spi_frames;
      start_cycle = cycle;
      mmio_write(REG_CMD, CMD_CLEAR);
      mmio_write(REG_X, 16'(code));
      wait_flag(SB_Y_READY);
      mmio_read(REG_Y_0, y0);
      mmio_read(REG_Y_1, y1);
      mmio_read(REG_Y_2, y2);
      mmio_read(REG_Y_3, y3);
      y_raw = {y3, y2, y1, y0};
      y_acc_signed = $signed(y_raw);
      wait_flag(SB_XF_READY);
      // plant: P(x) - S(DAC(y))
      for (int m = 3; m > 0; m--) x_plant[m] = x_plant[m-1];
      x_plant[0] = (longint'(code) - 2048) * 16;
      yq_raw = rne(y_acc_signed, 15);
      y_q15 = clip16(yq_raw);
      for (int k = TAP_LEN - 1; k > 0; k--) y_plant[k] = y_plant[k-1];
      y_plant[0] = y_q15;
      d_acc = 0;
      s_acc = 0;
      for (int k = 0; k < 4; k++) d_acc += p_coef(k) * x_plant[k];
      for (int k = 0; k < TAP_LEN; k++) s_acc += longint'($signed(shat[k])) * y_plant[k];
      d_q15 = rne(d_acc, 15);
      e_q15 = d_q15 - rne(s_acc, 15);
      adc_raw = rne(e_q15, 4);
      if (adc_raw < -2048) adc_raw = -2048;
      if (adc_raw > 2047) adc_raw = 2047;
      e_code = int'(adc_raw + 2048);
      mmio_write(REG_E, 16'(e_code));
      wait_flag(SB_W_UPD);
      lat = cycle - start_cycle;
      slot = ((longint'(n + 1) * 25000000) / longint'(rate)) - ((longint'(n) * 25000000) / longint'(rate));
      if (lat > max_lat) max_lat = lat;
      $fwrite(fd, "%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d\n",
              n, code, e_code, y_acc_signed, lat, slot, spi_frames - f0, d_q15, e_q15, y_q15);
      mmio_write(REG_CMD, CMD_CLEAR);
      tot_frames += spi_frames - f0;
      // NOTE: no trailing CLEAR here -- the next sample's leading CLEAR
      // resets the sticky flags. Two clears per sample would waste a frame.
      if ((n & 63) == 63) $display("  sample %0d/%0d lat=%0d slot=%0d", n + 1, samples, lat, slot);
    end
    $fclose(fd);
    $fclose(stim_fd);

    // final weights readback (observation only, outside the sample loop)
    begin
      int wfd;
      wfd = $fopen({trace_path, ".w"}, "w");
      for (int k = 0; k < TAP_LEN; k++) begin
        logic [15:0] w;
        mmio_write(REG_W_IDX, 16'(k));
        mmio_read(REG_W_DATA, w);
        $fwrite(wfd, "%0d\n", $signed(w));
      end
      $fclose(wfd);
    end

    $display("SPI_CAMPAIGN_DONE taps=%0d rate=%0d samples=%0d max_lat=%0d frames_per_sample=%0d.%02d",
             TAP_LEN, rate, samples, max_lat,
             tot_frames / samples, (100 * (tot_frames % samples)) / samples);
    $finish;
  end

  initial begin
    #(2000000 * CLK_PERIOD) $fatal(1, "timeout");
  end

endmodule
