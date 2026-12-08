# Targeted repair for the 30k 77% point, derived from routed-SPEF analysis of
# runs/optimization-30k-77-20261208. Two high-fanout nor2_2 drivers each fed
# ~17 violating load pins; upsize both. A second probe on the same final DB
# showed one residual pin, _28957_/B1, driven by _28956_ (a221oi_1), so that
# driver is upsized too. Every swap was confirmed in memory on that database.
set swaps {
  {_32767_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_33073_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_28956_ sky130_fd_sc_hd__a221oi_1 sky130_fd_sc_hd__a221oi_2}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
