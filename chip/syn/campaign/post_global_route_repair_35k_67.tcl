# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-35k-67-d70-20261208. The only violation cluster was
# _29780_/Y slew plus capacitance, feeding _29781_/B. An in-memory probe on
# that final database confirms this upsizing clears every limit.
set swaps {
  {_29780_ sky130_fd_sc_hd__mux2i_1 sky130_fd_sc_hd__mux2i_2}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
