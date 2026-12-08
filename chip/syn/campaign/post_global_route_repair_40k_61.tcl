# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-40k-61-d70-20261207. Two nor3_1 drivers each violated slew
# and capacitance on a shared tap net; the first also fed ANTENNA_18/DIODE.
# An in-memory probe on that final database confirms nor3_2 on both clears
# every limit without escalating either driver.
set swaps {
  {_34992_ sky130_fd_sc_hd__nor3_1 sky130_fd_sc_hd__nor3_2}
  {_35085_ sky130_fd_sc_hd__nor3_1 sky130_fd_sc_hd__nor3_2}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
