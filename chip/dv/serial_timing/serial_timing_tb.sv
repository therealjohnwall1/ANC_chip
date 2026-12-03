`timescale 1ns/1ps

// Pin-level mode-0 master: MISO is sampled at the external rising edge, never
// after waiting for the DUT's synchronizer. No extra header/data turnaround.
module serial_timing_tb;
  logic clk = 0;
  always #20ns clk = ~clk;
  logic rst_n = 0;
  logic sclk = 0, cs_n = 1, sdi = 0;
  wire sdo;
  wire wr, rd;
  wire [6:0] addr;
  wire [15:0] wdata;
  logic [15:0] words [128];
  wire [15:0] rdata = words[addr];

  serial_bridge dut (.*);

  int writes = 0, reads = 0, frames = 0;
  logic last_wr = 0, last_rd = 0;
  logic expected_write;
  logic [6:0] expected_addr;
  logic mutate_on_read = 0;
  logic [22:0] write_queue [$];
  logic [15:0] sampled;
  int external_bits = 0;
  realtime last_sdo_change = 0;
  realtime last_sample = 0;
  realtime min_setup = 1e9;
  realtime min_hold = 1e9;

  always @(posedge sdo or negedge sdo) begin
    last_sdo_change = $realtime;
    if (!cs_n && !expected_write && external_bits >= 9) begin
      if ($realtime - last_sample < min_hold) min_hold = $realtime - last_sample;
    end
  end

  // This independent monitor, not a delayed BFM task, samples the physical pin.
  always @(posedge sclk) begin
    if (!cs_n) begin
      sampled = {sampled[14:0], sdo};
      if (external_bits >= 8 && !expected_write) begin
        if ($realtime - last_sdo_change < min_setup)
          min_setup = $realtime - last_sdo_change;
      end
      if (expected_write && sdo !== 0) $fatal(1, "MISO nonzero on write");
      last_sample = $realtime;
      external_bits++;
    end
  end

  always @(posedge clk) begin
    if (rst_n) begin
      if (wr && last_wr) $fatal(1, "wr wider than one cycle");
      if (rd && last_rd) $fatal(1, "rd wider than one cycle");
      if (wr && rd) $fatal(1, "simultaneous strobes");
      if (wr) begin
        logic [22:0] expected;
        if (write_queue.size() == 0) $fatal(1, "unexpected write");
        expected = write_queue.pop_front();
        if ({addr, wdata} !== expected)
          $fatal(1, "incorrect write: addr=%h data=%h", addr, wdata);
        words[addr] <= wdata;
        writes++;
      end
      if (rd) begin
        if (expected_write || addr !== expected_addr)
          $fatal(1, "incorrect read address %h, expected %h", addr, expected_addr);
        reads++;
        // Change the live source as soon as the transaction is observed.
        // All sixteen transmitted bits must still come from one snapshot.
        if (mutate_on_read) words[addr] <= ~words[addr];
      end
      last_wr <= wr;
      last_rd <= rd;
    end
  end

  task automatic transfer(input bit write_frame, input logic [6:0] a,
                          input logic [15:0] data, input time high_time,
                          input time low_time);
    logic [23:0] tx;
    int old_reads;
    tx = {write_frame, a, data};
    old_reads = reads;
    expected_write = write_frame;
    expected_addr = a;
    if (write_frame) write_queue.push_back({a, data});
    sampled = 0;
    external_bits = 0;
    cs_n = 0;
    for (int b = 23; b >= 0; b--) begin
      sdi = tx[b];
      #(low_time);
      sclk = 1;
      #(high_time);
      sclk = 0;
    end
    cs_n = 1;
    // Minimum two-clk CS-high gap; the next frame immediately follows.
    #80ns;
    if (external_bits != 24) $fatal(1, "not a 24-bit frame");
    // The write is consumed 2..3 clk after CS rises; allow the check to
    // happen during the next frame's initial low time, not by slowing SCLK.
    if (!write_frame) begin
      if (sampled !== data)
        $fatal(1, "read addr=%h got=%h expected=%h high=%0t low=%0t frame=%0d",
               a, sampled, data, high_time, low_time, frames);
      if (reads != old_reads + 1)
        $fatal(1, "incorrect read strobe count");
      if (min_setup < 39ns || min_hold < 79ns)
        $fatal(1, "insufficient MISO timing: setup=%0.3fns hold=%0.3fns",
               min_setup, min_hold);
    end
    frames++;
  endtask

  logic [15:0] patterns [40];
  initial begin
    for (int a = 0; a < 128; a++) words[a] = 16'(a * 16'h0193) ^ 16'h9635;
    patterns[0] = 16'h1234;
    patterns[1] = 16'hedcc;
    patterns[2] = 16'h0000;
    patterns[3] = 16'hffff;
    patterns[4] = 16'h8000;
    patterns[5] = 16'h7fff;
    patterns[6] = 16'h5555;
    patterns[7] = 16'haaaa;
    for (int b = 0; b < 16; b++) begin
      patterns[8+b] = 16'h0001 << b;
      patterns[24+b] = ~(16'h0001 << b);
    end
    #201ns;
    rst_n = 1;
    #200ns;
    // Sweep an entire clk period in 1ns steps. Additional +/-1ps positions
    // below bracket clk-coincident edges without depending on simulator races.
    for (int speed = 0; speed < 6; speed++) begin
      for (int phase = 0; phase < 40; phase++) begin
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
        #(phase * 1ns + 1ps);
        for (int p = 0; p < 40; p++) begin
          logic [6:0] a;
          a = 7'((p * 13 + phase) % 128);
          transfer(1, a, patterns[p], hi, lo);
          // The two-clk CS gap plus initial low phase allows the previous
          // commit to arrive before this header is decoded.
          transfer(0, a, patterns[p], hi, lo);
          transfer(0, a, patterns[p], hi, lo);
        end
      end
    end
    for (int side = 0; side < 2; side++) begin
      @(posedge clk);
      if (side == 0) #1ps;
      else #39999ps;
      for (int p = 0; p < 40; p++) begin
        words[7'h65] = patterns[p];
        mutate_on_read = 1;
        transfer(0, 7'h65, patterns[p], 80ns, 80ns);
        mutate_on_read = 0;
      end
    end
    #200ns;
    if (writes != 9600 || reads != 19280 || write_queue.size() != 0)
      $fatal(1, "incorrect final counts wr=%0d rd=%0d", writes, reads);
    $display("PASS serial timing: %0d frames, wr=%0d rd=%0d, min setup=%0.3fns hold=%0.3fns",
             frames, writes, reads, min_setup, min_hold);
    $finish;
  end

  initial #1s $fatal(1, "timeout");
endmodule
