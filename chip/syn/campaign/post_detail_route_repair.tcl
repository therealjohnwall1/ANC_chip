# Repair residual routed-SPEF electrical violations, then legalize and
# incrementally reroute the affected nets. This hook runs after detailed-route
# antenna repair and before ORFS writes 5_2_route.odb. The measured candidate
# needs only drive-strength swaps, so reject topology changes rather than
# silently accepting an unreviewed netlist transformation.
set block [ord::get_db_block]
set before_inst_count [llength [$block getInsts]]
set before_nets [llength [$block getNets]]

# Use the same OpenRCX model as final_report.tcl so repair sees routed RC rather
# than optimistic global-route estimates. Final reporting extracts afresh from
# the saved routed database after this hook returns.
define_process_corner -ext_model_index 0 X
set_extraction_rules_file $::env(RCX_RULES)
extract_parasitics
write_spef $::env(RESULTS_DIR)/5_2_route_for_electrical_repair.spef
read_spef $::env(RESULTS_DIR)/5_2_route_for_electrical_repair.spef
report_check_types -max_slew -max_capacitance -max_fanout -violators \
  > $::env(REPORTS_DIR)/5_route_electrical_before_post_repair.rpt

repair_design -verbose -cap_margin $::env(CAP_MARGIN) \
  -slew_margin $::env(SLEW_MARGIN) -match_cell_footprint

report_check_types -max_slew -max_capacitance -max_fanout -violators \
  > $::env(REPORTS_DIR)/5_route_electrical_after_post_repair.rpt
if {([llength [$block getInsts]] != $before_inst_count) ||
    ([llength [$block getNets]] != $before_nets)} {
  error "post-route repair changed topology; reviewed incremental netlist handling is required"
}

# Cell dimensions may change even with matching footprints. Legalize and reroute
# all nets dirtied by resizing/placement using the same detailed-route arguments
# as the enclosing ORFS stage (all_args is in this source scope).
global_route -start_incremental
detailed_placement
global_route -end_incremental \
  -congestion_report_file $::env(REPORTS_DIR)/congestion_post_extracted_repair.rpt
check_placement -verbose
detailed_route {*}$all_args
if {![design_is_routed]} {
  error "post-route incremental detailed routing left the design unrouted"
}
puts "POST_ROUTE_REPAIR: extracted-RC electrical repair, legalization, and incremental routing completed"
