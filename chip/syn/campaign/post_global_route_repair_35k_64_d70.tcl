# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-35k-64-d70-20261206. The only violation cluster was the
# shared tap-decoder net driven by _38913_/Y, with 16 downstream and2 B pins
# at the slew limit. An in-memory probe on that final database confirmed one
# nor2 upsizing clears every limit.
set swaps {
  {_38913_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
