# Converge residual routed-SPEF electrical and antenna violations after the
# normal detailed-route antenna pass. Final ORFS extraction and the strict
# packaged checks remain authoritative.

proc anc_legalize_and_route {route_args} {
  global env
  global_route -start_incremental
  detailed_placement
  global_route -end_incremental \
    -congestion_report_file $::env(REPORTS_DIR)/congestion_post_extracted_repair.rpt
  check_placement -verbose
  log_cmd detailed_route {*}$route_args
  if {![design_is_routed]} {
    error "post-route incremental detailed routing left the design unrouted"
  }
}

proc anc_repair_antennas {route_args} {
  global env
  set max_iterations 5
  if {[env_var_exists_and_non_empty MAX_REPAIR_ANTENNAS_ITER_DRT]} {
    set max_iterations $::env(MAX_REPAIR_ANTENNAS_ITER_DRT)
  }
  set iteration 0
  while {[check_antennas] && $iteration < $max_iterations} {
    repair_antennas
    log_cmd detailed_route {*}$route_args
    incr iteration
  }
  if {![design_is_routed]} {
    error "post-route antenna repair left the design unrouted"
  }
  puts "POST_ROUTE_ANTENNA_PASS: iterations=$iteration"
}

proc anc_extracted_electrical_repair {pass route_args} {
  global env
  extract_parasitics
  set spef $::env(RESULTS_DIR)/5_2_route_${pass}_electrical.spef
  write_spef $spef
  read_spef $spef
  report_check_types -max_slew -max_capacitance -max_fanout -violators \
    > $::env(REPORTS_DIR)/5_route_${pass}_electrical_before.rpt
  set violations [expr {[sta::max_slew_violation_count]
                        + [sta::max_capacitance_violation_count]
                        + [sta::max_fanout_violation_count]}]
  if {$violations == 0} {
    puts "POST_ROUTE_ELECTRICAL_PASS: pass=$pass violations=0; no repair needed"
    return
  }

  set block [ord::get_db_block]
  set before_inst_count [llength [$block getInsts]]
  set before_net_count [llength [$block getNets]]
  repair_design -verbose -cap_margin $::env(CAP_MARGIN) \
    -slew_margin $::env(SLEW_MARGIN) -match_cell_footprint
  report_check_types -max_slew -max_capacitance -max_fanout -violators \
    > $::env(REPORTS_DIR)/5_route_${pass}_electrical_after.rpt
  if {([llength [$block getInsts]] != $before_inst_count) ||
      ([llength [$block getNets]] != $before_net_count)} {
    error "post-route electrical repair changed topology; reviewed netlist handling is required"
  }
  puts "POST_ROUTE_ELECTRICAL_PASS: pass=$pass repaired_violations=$violations"
  anc_legalize_and_route $route_args
}

# Reconstruct the enclosing detailed-route stage's arguments; hook sourcing does
# not expose its local all_args variable.
set repair_route_args ""
append_env_var repair_route_args dbProcessNode -db_process_node 1
append_env_var repair_route_args OR_SEED -or_seed 1
append_env_var repair_route_args OR_K -or_k 1
append_env_var repair_route_args VIA_IN_PIN_MIN_LAYER -via_in_pin_bottom_layer 1
append_env_var repair_route_args VIA_IN_PIN_MAX_LAYER -via_in_pin_top_layer 1
append_env_var repair_route_args DISABLE_VIA_GEN -disable_via_gen 0
append_env_var repair_route_args REPAIR_PDN_VIA_LAYER -repair_pdn_vias 1
append_env_var repair_route_args DETAILED_ROUTE_END_ITERATION -droute_end_iter 1
append repair_route_args " -verbose 1"
if {[env_var_exists_and_non_empty DETAILED_ROUTE_ARGS]} {
  set repair_route_args $::env(DETAILED_ROUTE_ARGS)
} else {
  lappend repair_route_args -drc_report_iter_step 5
}
# Incremental rerouting can leave sub-minimum-area patch wires even when the
# detailed router reports zero DRVs. Remove them before final connectivity/DRC.
lappend repair_route_args -clean_patches
set repair_route_args [concat [list \
  -output_drc $::env(REPORTS_DIR)/5_route_drc.rpt \
  -output_maze $::env(RESULTS_DIR)/maze.log] $repair_route_args]

define_process_corner -ext_model_index 0 X
set_extraction_rules_file $::env(RCX_RULES)
anc_extracted_electrical_repair initial $repair_route_args
anc_repair_antennas $repair_route_args
anc_extracted_electrical_repair post_antenna $repair_route_args
anc_repair_antennas $repair_route_args
puts "POST_ROUTE_REPAIR: bounded electrical/antenna convergence completed"
