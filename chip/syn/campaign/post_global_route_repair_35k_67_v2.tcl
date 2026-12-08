# Cumulative targeted repair for the 35k 67% point. The first repair rebuild
# (runs/optimization-35k-67-d70-hook-20261208) applied _29780_ mux2i_1 ->
# mux2i_2 and moved the violation cluster to _34773_ (o21ai_0) and _29648_
# (mux2i_1). Both were confirmed clear by an in-memory probe on that rebuild's
# final database. Keep the original swap: dropping it changes the build.
set swaps {
  {_29780_ sky130_fd_sc_hd__mux2i_1 sky130_fd_sc_hd__mux2i_2}
  {_34773_ sky130_fd_sc_hd__o21ai_0 sky130_fd_sc_hd__o21ai_1}
  {_29648_ sky130_fd_sc_hd__mux2i_1 sky130_fd_sc_hd__mux2i_2}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
