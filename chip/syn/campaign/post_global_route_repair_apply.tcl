# Apply a guarded drive-strength swap list supplied by a per-candidate hook,
# then legalize and update only affected global routes. The normal detailed
# route and post-route antenna repair stages run afterward in a fresh OpenROAD
# process. Every expected source master is checked: a changed netlist must
# start a new candidate analysis rather than silently applying stale repairs.
if {![info exists swaps]} {
  error "targeted repair hook did not define a swaps list"
}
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
global_route -start_incremental
detailed_placement
global_route -end_incremental \
  -congestion_report_file $::env(REPORTS_DIR)/congestion_post_targeted_repair.rpt
check_placement -verbose
write_guides $::env(RESULTS_DIR)/route.guide
puts "TARGETED_POST_GRT_REPAIR: applied [llength $swaps] guarded drive-strength swaps"
