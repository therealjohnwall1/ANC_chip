# Targeted drive-strength swap derived from routed-SPEF analysis of
# runs/optimization-30k-68-repair-20261206. The only violation cluster was
# _29146_/Y slew and capacitance plus _29147_/B1 slew, both fed by _29146_/Y.
# An in-memory probe on that final database confirmed this upsizing clears it.
set swaps {
  {_29146_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
