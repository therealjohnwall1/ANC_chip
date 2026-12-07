# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-25k-675-repair-20261206. The only violation cluster was the
# shared net driven by _31201_/Y, with many downstream pins at the slew limit.
# An in-memory probe on that final database confirmed one nor2 upsizing clears
# every limit.
set swaps {
  {_31201_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
