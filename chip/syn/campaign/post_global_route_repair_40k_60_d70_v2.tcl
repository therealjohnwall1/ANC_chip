# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-40k-60-d70-20261206 and its first repaired rebuild
# runs/optimization-40k-60-d70-hook-20261206. The first upsizing cleared the
# original _34645_ cluster; the rebuild then exposed one residual cluster at
# _34606_/Y (slew plus capacitance). An in-memory probe on the rebuild
# confirmed the second upsizing clears it as well.
set swaps {
  {_34645_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
  {_34606_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
