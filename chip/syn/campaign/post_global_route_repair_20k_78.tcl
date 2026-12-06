# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-20k-78-repair-20261206. The violation clusters were
# _28383_/Y (feeding ANTENNA_7/DIODE and a DFF D pin) and _28368_/Y (feeding a
# DFF D pin), each with slew plus capacitance. An in-memory probe on that final
# database confirmed these two upsizings clear every limit.
set swaps {
  {_28383_ sky130_fd_sc_hd__o21ai_0 sky130_fd_sc_hd__o21ai_1}
  {_28368_ sky130_fd_sc_hd__o21ai_0 sky130_fd_sc_hd__o21ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
