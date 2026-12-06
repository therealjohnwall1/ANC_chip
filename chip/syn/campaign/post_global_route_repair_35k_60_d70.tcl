# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-35k-60-d70-20261205. _36341_/Y violated slew and
# capacitance and drove _36363_/A; _36049_/Y violated slew and capacitance.
# An in-memory probe on that final database confirmed these two upsizings
# clear every electrical limit.
set swaps {
  {_36341_ sky130_fd_sc_hd__o21ai_0 sky130_fd_sc_hd__o21ai_1}
  {_36049_ sky130_fd_sc_hd__o31ai_1 sky130_fd_sc_hd__o31ai_2}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
