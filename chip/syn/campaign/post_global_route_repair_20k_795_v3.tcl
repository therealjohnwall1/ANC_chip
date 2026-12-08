# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-20k-795-hook-20261207. The two-swap rebuild moved the whole
# residual cluster to the shared tap net driven by _29873_ (17 slew entries at
# its loads plus its own capacitance), still nor2_2. An in-memory probe on that
# final database confirms this upsizing clears every limit.
set swaps {
  {_29873_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
