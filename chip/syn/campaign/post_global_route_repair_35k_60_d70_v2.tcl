# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-35k-60-d70-20261205 and its two-swap rebuild
# runs/optimization-35k-60-d70-hook-20261205. The first two upsizings cleared
# the original five violations; the rebuild then exposed a four-violation
# cluster at _33871_/Y. An in-memory probe on the rebuild confirmed the third
# upsizing clears that cluster as well.
set swaps {
  {_36341_ sky130_fd_sc_hd__o21ai_0 sky130_fd_sc_hd__o21ai_1}
  {_36049_ sky130_fd_sc_hd__o31ai_1 sky130_fd_sc_hd__o31ai_2}
  {_33871_ sky130_fd_sc_hd__o21ai_0 sky130_fd_sc_hd__o21ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
