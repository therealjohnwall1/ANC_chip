# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-30k-70-repair-20261206. The only violation clusters were
# _29272_/Y (feeding _29273_/B1) and _29502_/Y (feeding _29503_/B1), each with
# slew plus capacitance. An in-memory probe on that final database confirmed
# these two upsizings clear every limit.
set swaps {
  {_29272_ sky130_fd_sc_hd__o311ai_1 sky130_fd_sc_hd__o311ai_2}
  {_29502_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
