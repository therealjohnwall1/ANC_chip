# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-35k-61-d70-20261206. The only violation clusters were
# _34659_/Y (feeding _34660_/B1) and _36355_/Y (feeding _36363_/C), each with
# slew plus capacitance. An in-memory probe on that final database confirmed
# these two upsizings clear every limit.
set swaps {
  {_34659_ sky130_fd_sc_hd__a311oi_1 sky130_fd_sc_hd__a311oi_2}
  {_36355_ sky130_fd_sc_hd__o21ai_0 sky130_fd_sc_hd__o21ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
