# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-40k-54-repair-20261205. _34738_/Y violated slew and
# capacitance, and _34750_/C (driven by _34738_/Y) violated slew. An in-memory
# probe on that final database confirmed this single upsizing clears all three.
set swaps {
  {_34738_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
