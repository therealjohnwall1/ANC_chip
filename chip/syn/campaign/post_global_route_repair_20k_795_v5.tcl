# Cumulative targeted repair for the 20k 79.5% point. Derived from the chain:
# runs/optimization-20k-795-repair-20261207 (cluster at _29757_ + _29722_),
# runs/optimization-20k-795-hook-20261207 (moved to _29873_),
# runs/optimization-20k-795-hook-v4-20261207 (moved to _29822_ + _29570_).
# Every swap was confirmed by an in-memory probe on the corresponding final
# database. Keep every earlier swap: dropping them changes the build.
set swaps {
  {_29757_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_29722_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_29873_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_29822_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_29570_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
