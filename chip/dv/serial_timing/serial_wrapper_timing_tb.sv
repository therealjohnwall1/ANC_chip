`timescale 1ns/1ps

// Full wrapper and real MMIO/coefficient storage, with a physically sampled BFM.
module serial_wrapper_timing_tb;
  import globals::*;
  logic clk = 0;
  always #20ns clk = ~clk;
  logic rst_n = 0;
  logic sclk = 0, cs_n = 1, sdi = 0;
  wire [7:0] ui_in = {5'b0, sdi, cs_n, sclk};
  wire [7:0] uo_out, uio_out, uio_oe;
  wire sdo = uo_out[0];
  tt_um_anchor dut (
      .clk(clk), .rst_n(rst_n), .ena(1'b1), .ui_in(ui_in),
      .uo_out(uo_out), .uio_in(8'b0), .uio_out(uio_out), .uio_oe(uio_oe)
  );

  logic [15:0] sampled;
  int external_bits = 0, frames = 0;
  bit write_frame;
  realtime last_sdo_change = 0, last_sample = 0;
  realtime min_setup = 1e9, min_hold = 1e9;

  always @(posedge sdo or negedge sdo) begin
    last_sdo_change = $realtime;
    if (!cs_n && !write_frame && external_bits >= 9) begin
      if ($realtime - last_sample < min_hold) min_hold = $realtime - last_sample;
    end
  end

  always @(posedge sclk) begin
    if (!cs_n) begin
      sampled = {sampled[14:0], sdo};
      if (!write_frame && external_bits >= 8) begin
        if ($realtime - last_sdo_change < min_setup)
          min_setup = $realtime - last_sdo_change;
      end
      if (write_frame && sdo !== 0) $fatal(1, "wrapper MISO nonzero on write");
      last_sample = $realtime;
      external_bits++;
    end
  end

  task automatic transfer(input bit rw, input logic [6:0] a,
                          input logic [15:0] data, input time hi, input time lo);
    logic [23:0] tx;
    tx = {rw, a, data};
    write_frame = rw;
    sampled = 0;
    external_bits = 0;
    cs_n = 0;
    for (int b = 23; b >= 0; b--) begin
      sdi = tx[b];
      #(lo);
      sclk = 1;
      #(hi);
      sclk = 0;
    end
    cs_n = 1;
    #80ns;
    if (external_bits != 24) $fatal(1, "wrapper not a 24-bit frame");
    if (!rw && sampled !== data)
      $fatal(1, "wrapper addr=%h got=%h expected=%h high=%0t low=%0t frame=%0d",
             a, sampled, data, hi, lo, frames);
    if (!rw && (min_setup < 39ns || min_hold < 79ns))
      $fatal(1, "insufficient wrapper MISO timing: setup=%0.3fns hold=%0.3fns",
             min_setup, min_hold);
    frames++;
  endtask

  function automatic logic [15:0] pattern(input int p);
    case (p)
      0: return 16'h1234;
      1: return 16'hedcc;
      2: return 16'h0000;
      3: return 16'hffff;
      4: return 16'h8000;
      5: return 16'h7fff;
      6: return 16'h5555;
      7: return 16'haaaa;
      default: return p < 24 ? (16'h0001 << (p-8)) : ~(16'h0001 << (p-24));
    endcase
  endfunction

  initial begin
    #201ns;
    rst_n = 1;
    #200ns;
    for (int speed = 0; speed < 6; speed++) begin
      for (int phase = 0; phase < 8; phase++) begin
        time hi, lo;
        case (speed)
          0: begin hi = 80ns; lo = 80ns; end
          1: begin hi = 81ns; lo = 81ns; end
          2: begin hi = 100ns; lo = 140ns; end
          3: begin hi = 160ns; lo = 80ns; end
          4: begin hi = 80ns; lo = 240ns; end
          5: begin hi = 320ns; lo = 320ns; end
          default: $fatal(1, "invalid speed");
        endcase
        @(negedge clk);
        case (phase)
          0: #1ps;
          1: #1ns;
          2: #7ns;
          3: #19999ps;
          4: #20001ps;
          5: #27ns;
          6: #39ns;
          7: #39999ps;
          default: $fatal(1, "invalid phase");
        endcase
        for (int p = 0; p < 40; p++) begin
          int index;
          logic [15:0] value;
          index = p % TAP_LEN;
          value = pattern(p);
          transfer(1, 7'h10, 16'(index), hi, lo);
          transfer(1, 7'h11, value, hi, lo);
          // Consecutive writes must increment/wrap at TAP_LEN.
          transfer(1, 7'h11, ~value, hi, lo);
          transfer(1, 7'h10, 16'(index), hi, lo);
          transfer(0, 7'h11, value, hi, lo);
          transfer(0, 7'h11, value, hi, lo);  // reads must NOT increment
          transfer(1, 7'h10, 16'((index + 1) % TAP_LEN), hi, lo);
          transfer(0, 7'h11, ~value, hi, lo);
          transfer(0, 7'h11, ~value, hi, lo);
        end
      end
    end
    $display("PASS wrapper SPI timing: %0d frames, min setup=%0.3fns hold=%0.3fns",
             frames, min_setup, min_hold);
    $finish;
  end

  initial #1s $fatal(1, "timeout");
endmodule
