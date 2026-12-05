# Targeted drive-strength swaps derived from routed-SPEF analysis of
# runs/optimization-16k-80-s2-em10-20261204. Apply after global routing so the
# normal ORFS detailed-route and post-route antenna repair still run afterward.
# Guard every expected source master: a changed netlist must start a new run
# analysis rather than silently applying stale instance-specific repairs.
set swaps {
  {_21577_ sky130_fd_sc_hd__a31oi_1 sky130_fd_sc_hd__a31oi_2}
  {_24573_ sky130_fd_sc_hd__nor2_1 sky130_fd_sc_hd__nor2_4}
  {_25471_ sky130_fd_sc_hd__nand3_1 sky130_fd_sc_hd__nand3_2}
  {_25540_ sky130_fd_sc_hd__nand3_1 sky130_fd_sc_hd__nand3_2}
  {_26307_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_26343_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_26360_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_26394_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_26430_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_26447_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_26467_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_26531_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_26567_ sky130_fd_sc_hd__nor2_1 sky130_fd_sc_hd__nor2_2}
  {_26601_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_4}
  {_26652_ sky130_fd_sc_hd__nor2_1 sky130_fd_sc_hd__nor2_2}
  {_26713_ sky130_fd_sc_hd__nor2_1 sky130_fd_sc_hd__nor2_2}
  {_26715_ sky130_fd_sc_hd__nor2_1 sky130_fd_sc_hd__nor2_2}
  {_26716_ sky130_fd_sc_hd__nor2_1 sky130_fd_sc_hd__nor2_2}
  {_26723_ sky130_fd_sc_hd__nor2_1 sky130_fd_sc_hd__nor2_2}
  {_26724_ sky130_fd_sc_hd__nor2_1 sky130_fd_sc_hd__nor2_2}
}
# ODB retains backslashes in escaped Verilog names. Add these through [list]
# rather than embedding them in a nested Tcl list, which would consume them.
lappend swaps [list {u_anchor.u_anti_noise.y_n\[32\]$_SDFFE_PP0P_} sky130_fd_sc_hd__dfxtp_1 sky130_fd_sc_hd__dfxtp_2]
lappend swaps [list {u_anchor.u_error_block.w_new_tap\[14\]$_SDFFE_PN0P_} sky130_fd_sc_hd__dfxtp_1 sky130_fd_sc_hd__dfxtp_2]
lappend swaps [list {u_anchor.u_error_block.w_new_tap\[5\]$_SDFFE_PN0P_} sky130_fd_sc_hd__dfxtp_1 sky130_fd_sc_hd__dfxtp_2]
lappend swaps [list {u_anchor.u_error_block.w_new_tap\[6\]$_SDFFE_PN0P_} sky130_fd_sc_hd__dfxtp_1 sky130_fd_sc_hd__dfxtp_2]
set block [ord::get_db_block]
foreach swap $swaps {
  lassign $swap name expected replacement
  set inst [$block findInst $name]
  if {$inst == "NULL"} {
    error "targeted repair cannot find instance $name"
  }
  set actual [[$inst getMaster] getName]
  if {$actual != $expected} {
    error "targeted repair expected $name=$expected, got $actual"
  }
  replace_cell $name [get_lib_cells $replacement]
}

# Resizes change cell dimensions. Legalize and update only affected global
# routes; the normal detailed-route stage runs next in a fresh OpenROAD process.
global_route -start_incremental
detailed_placement
global_route -end_incremental \
  -congestion_report_file $::env(REPORTS_DIR)/congestion_post_targeted_repair.rpt
check_placement -verbose
write_guides $::env(RESULTS_DIR)/route.guide
puts "TARGETED_POST_GRT_REPAIR: applied [llength $swaps] guarded drive-strength swaps"
