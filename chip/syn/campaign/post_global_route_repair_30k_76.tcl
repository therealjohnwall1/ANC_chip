# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-30k-76-repair-20261207. The only violation cluster was
# _28917_/Y slew plus capacitance, feeding _28918_/B1. An in-memory probe on
# that final database confirmed this upsizing clears every limit.
set swaps {
  {_28917_ sky130_fd_sc_hd__o311ai_1 sky130_fd_sc_hd__o311ai_2}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
