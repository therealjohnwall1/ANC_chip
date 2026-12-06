# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-20k-76-repair-20261206. The only violation was a
# capacitance limit at _29381_/Y. An in-memory probe on that final database
# confirmed this upsizing clears it.
set swaps {
  {_29381_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
