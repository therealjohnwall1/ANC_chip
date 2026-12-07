# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-35k-65-d70-20261207. The only violation cluster was
# _35959_/Y slew plus capacitance, feeding _35960_/C1. An in-memory probe on
# that final database confirmed this upsizing clears every limit.
set swaps {
  {_35959_ sky130_fd_sc_hd__a211oi_1 sky130_fd_sc_hd__a211oi_2}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
