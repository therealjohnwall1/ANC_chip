# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-40k-60-d70-20261206. The only violation cluster was
# _34645_/Y slew plus capacitance. An in-memory probe on that final database
# confirmed this upsizing clears every limit.
set swaps {
  {_34645_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
