# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-30k-62-repair-20261205. The only measured violation was
# _32871_/Y capacitance. An in-memory probe on that final database confirmed
# this single upsizing clears every electrical limit.
set swaps {
  {_32871_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
