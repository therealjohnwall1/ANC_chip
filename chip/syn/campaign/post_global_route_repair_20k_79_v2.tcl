# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-20k-79-repair-20261206 and its first repaired rebuild
# runs/optimization-20k-79-repair-hook-20261206. The first upsizing cleared the
# original _24880_ cluster; the rebuild then exposed one residual capacitance
# cluster at _29430_/Y. An in-memory probe on the rebuild confirmed the second
# upsizing clears it as well.
set swaps {
  {_24880_ sky130_fd_sc_hd__a2111oi_0 sky130_fd_sc_hd__a2111oi_1}
  {_29430_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
