# Cumulative targeted repair for the 30k 77% point. Chain:
# runs/optimization-30k-77-20261208 (clusters at _32767_/_33073_ plus _28956_),
# runs/optimization-30k-77-hook-20261208 (moved to _32530_/_33056_).
# The last two were confirmed clear by an in-memory probe on the v1 rebuild's
# final database. Keep every earlier swap: dropping them changes the build.
set swaps {
  {_32767_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_33073_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_28956_ sky130_fd_sc_hd__a221oi_1 sky130_fd_sc_hd__a221oi_2}
  {_32530_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_33056_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
