# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-40k-55-d70-20261205. _34477_/Y violated slew and
# capacitance and drove _34478_/D plus ANTENNA_32/DIODE; _35699_/Y violated
# slew and capacitance and drove _35711_/C. An in-memory probe on that final
# database confirmed these two upsizings clear every electrical limit.
set swaps {
  {_34477_ sky130_fd_sc_hd__o21ai_0 sky130_fd_sc_hd__o21ai_1}
  {_35699_ sky130_fd_sc_hd__o311ai_0 sky130_fd_sc_hd__o311ai_1}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
