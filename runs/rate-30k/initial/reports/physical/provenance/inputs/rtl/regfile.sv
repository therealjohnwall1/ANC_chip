// combinational-read FF register file (no SRAM macro)

module regfile #(
    parameter int DEPTH = 32,
    parameter int WIDTH = 16
) (
    input logic clk,
    input logic rst_n,

    input logic [$clog2(DEPTH)-1:0] rd_sel_a,
    output logic [WIDTH-1:0] rd_data_a,

    input logic [$clog2(DEPTH)-1:0] rd_sel_b,
    output logic [WIDTH-1:0] rd_data_b,

    input logic [$clog2(DEPTH)-1:0] rd_sel_c,
    output logic [WIDTH-1:0] rd_data_c,

    input logic [$clog2(DEPTH)-1:0] wr_sel,
    input logic [WIDTH-1:0] wr_data,
    input logic wr_en
);

  logic [WIDTH-1:0] mem[DEPTH];

  // Non-power-of-two depths leave unused address codes. Do not alias them to
  // valid coefficients: invalid reads return zero and invalid writes are ignored.
  // Widen before comparing so a power-of-two DEPTH is not truncated to zero.
  if ((1 << $clog2(DEPTH)) == DEPTH) begin : gen_full_addr_space
    assign rd_data_a = mem[rd_sel_a];
    assign rd_data_b = mem[rd_sel_b];
    assign rd_data_c = mem[rd_sel_c];
  end else begin : gen_partial_addr_space
    assign rd_data_a = (int'(rd_sel_a) < DEPTH) ? mem[rd_sel_a] : '0;
    assign rd_data_b = (int'(rd_sel_b) < DEPTH) ? mem[rd_sel_b] : '0;
    assign rd_data_c = (int'(rd_sel_c) < DEPTH) ? mem[rd_sel_c] : '0;
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      for (int k = 0; k < DEPTH; k++) mem[k] <= '0;
    end else if (wr_en && (int'(wr_sel) < DEPTH)) begin
      mem[wr_sel] <= wr_data;
    end
  end

endmodule
