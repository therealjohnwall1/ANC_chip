// No hierarchy references, force/deposit, or package imports: the same bench
// drives the RTL and the flattened standard-cell netlist through real TT pins.
module pins_tb;
  timeunit 1ns;
  timeprecision 1ps;
  reg clk = 0;
  always #20 clk = ~clk;  // 25 MHz, not the legacy bench's 50 MHz
  reg rst_n = 0, ena = 1;
  reg sclk = 0, cs_n = 1, sdi = 0;
  wire [7:0] ui_in = {5'b0, sdi, cs_n, sclk};
  wire [7:0] uo_out, uio_out, uio_oe;
  tt_um_anchor dut (
    .clk(clk), .rst_n(rst_n), .ena(ena), .ui_in(ui_in),
    .uo_out(uo_out), .uio_in(8'h00), .uio_out(uio_out), .uio_oe(uio_oe)
  );

  integer fd, scanned, op, address, data, expected, line = 0;
  integer transactions = 0, comparisons = 0, resets = 0, polls = 0;
  reg done = 0;
  integer i, tries;
  reg [15:0] value;
  string commands;

  // Change async SPI inputs at clk falling edges, never in the DUT's sampling
  // region. Mode 0: capture MISO at the external SCLK rising edge, before the
  // slave's synchronized rising edge can change its data-phase counter.
  task automatic bit_xfer(input reg tx, output reg rx);
    sdi = tx;
    repeat (4) @(negedge clk);
    rx = uo_out[0];
    sclk = 1;
    repeat (4) @(negedge clk);
    sclk = 0;
    repeat (4) @(negedge clk);
  endtask

  task automatic transfer(input reg wr, input [6:0] addr,
                          input [15:0] payload, output reg [15:0] result);
    reg rx;
    cs_n = 0;
    repeat (4) @(negedge clk);
    bit_xfer(wr, rx);
    for (integer k = 6; k >= 0; k = k - 1) bit_xfer(addr[k], rx);
    for (integer k = 15; k >= 0; k = k - 1) begin
      bit_xfer(wr ? payload[k] : 1'b0, rx);
      result[k] = rx;
    end
    cs_n = 1;
    repeat (6) @(negedge clk);
    transactions = transactions + 1;
  endtask

  // Four-state simulators propagate real unknowns here. Verilator is explicitly
  // NOT credited as four-state evidence.
  always @(negedge clk) begin
    if (line > 0) begin
      if (uio_out !== 8'h00 || uio_oe !== 8'h00 || uo_out[7:6] !== 2'b00)
        $fatal(1, "constant TT outputs violated at command %0d", line);
      if ((^uo_out) === 1'bx)
        $fatal(1, "unknown external output after reset at command %0d: %h", line, uo_out);
    end
  end

  initial begin
    if (!$value$plusargs("commands=%s", commands)) $fatal(1, "missing +commands");
    fd = $fopen(commands, "r");
    if (!fd) $fatal(1, "cannot open command file");
    // Synchronizers intentionally have no reset. Give their real input levels
    // time to propagate before requiring known external outputs.
    repeat (8) @(negedge clk);
    while (!done && !$feof(fd)) begin
      scanned = $fscanf(fd, "%d %h %h %h\n", op, address, data, expected);
      if (scanned != 4) $fatal(1, "malformed command after %0d", line);
      line = line + 1;
      case (op)
        0: transfer(1, address[6:0], data[15:0], value);
        1: begin
          transfer(0, address[6:0], 0, value);
          comparisons = comparisons + 1;
          if (value !== expected[15:0])
            $fatal(1, "command %0d read[%h]=%h expected=%h",
                   line, address[6:0], value, expected[15:0]);
        end
        2: begin
          tries = 0;
          value = 0;
          // Every poll checks the complete masked status, including fault=0.
          while ((value & data[15:0]) !== expected[15:0] && tries < 32) begin
            transfer(0, address[6:0], 0, value);
            tries = tries + 1;
          end
          polls = polls + tries;
          if ((value & data[15:0]) !== expected[15:0])
            $fatal(1, "command %0d status timeout got=%h mask=%h expected=%h",
                   line, value, data[15:0], expected[15:0]);
          comparisons = comparisons + 1;
        end
        3, 4: begin
          // Both reset sources are exercised after real nonzero adaptation.
          cs_n = 1;
          sclk = 0;
          sdi = 0;
          if (op == 3) rst_n = 0;
          else ena = 0;
          repeat (8) @(negedge clk);
          if (uo_out !== 0) $fatal(1, "reset outputs not zero: %h", uo_out);
          rst_n = 1;
          ena = 1;
          repeat (8) @(negedge clk);
          resets = resets + 1;
        end
        5: repeat (data) @(negedge clk);
        6: $display("checkpoint %0d commands=%0d comparisons=%0d", data, line, comparisons);
        7: done = 1;
        default: $fatal(1, "invalid command %0d", op);
      endcase
    end
    if (!done) $fatal(1, "missing explicit end command");
    else begin
      $display("GATE_CAMPAIGN_PASS commands=%0d transactions=%0d comparisons=%0d resets=%0d polls=%0d",
               line, transactions, comparisons, resets, polls);
      $fclose(fd);
      $finish;
    end
  end

  initial begin
    #64'd40000000000;
    $fatal(1, "campaign watchdog timeout");
  end
endmodule
