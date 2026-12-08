# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-40k-605-d70-20261207. Only _35882_ (slew + capacitance,
# feeding _35883_/D) and _40974_ (marginal capacitance) violated. An in-memory
# probe on that final database confirms these upsizings clear every limit.
set swaps {
  {_35882_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
  {_40974_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
