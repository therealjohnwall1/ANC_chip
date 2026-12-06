# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-20k-79-repair-20261206. The only violation cluster was
# _24880_/Y slew plus capacitance, with downstream pins _24881_/B and
# _25002_/A2 at the slew limit. An in-memory probe on that final database
# confirmed this upsizing clears every limit.
set swaps {
  {_24880_ sky130_fd_sc_hd__a2111oi_0 sky130_fd_sc_hd__a2111oi_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
