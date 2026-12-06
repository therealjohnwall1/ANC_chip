# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-40k-57-d70-20261206. The only violation cluster was
# _35011_/Y and _35361_/Y slew plus capacitance. An in-memory probe on that
# final database confirmed these two upsizings clear every limit.
set swaps {
  {_35011_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
  {_35361_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
