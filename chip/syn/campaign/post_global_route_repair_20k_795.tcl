# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-20k-795-repair-20261207. The only violation cluster was
# the shared tap net driven by _29757_ (17 slew entries at its loads plus its
# own capacitance) with a marginal second capacitance at _29722_, both nor2_2.
# An in-memory probe on that final database confirms this upsizing clears every
# limit before the rebuild applies it.
set swaps {
  {_29757_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_29722_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
