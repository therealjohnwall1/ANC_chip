# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-30k-70-repair-20261206 and its first repair rebuild
# runs/optimization-30k-70-hook-20261206. The first two upsizings cleared the
# original two clusters; the rebuild then exposed one residual cluster at
# _28177_/Y (feeding _28178_/B1). An in-memory probe on the rebuild confirmed
# the third upsizing clears it as well.
set swaps {
  {_29272_ sky130_fd_sc_hd__o311ai_1 sky130_fd_sc_hd__o311ai_2}
  {_29502_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
  {_28177_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
