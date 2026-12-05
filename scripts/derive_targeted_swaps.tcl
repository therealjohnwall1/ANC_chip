# Read-only diagnostic for a packaged run. Loads the final routed database and
# its extracted SPEF, records every instance master, runs the same 10%-margin
# repair used by the optimization campaign, and prints guarded drive-strength
# swaps suitable for a pre-detailed-route targeted-repair hook.
#
# Nothing is written back to the database or results directory. Inserted or
# removed instances mean a pure swap hook is insufficient and must be reviewed.
source $::env(SCRIPTS_DIR)/load.tcl
load_design 6_final.odb 6_final.sdc
read_spef $::env(RESULTS_DIR)/6_final.spef

puts "SWAP_PROBE_BEFORE"
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_design_area

set block [ord::get_db_block]
set before_masters [dict create]
foreach inst [$block getInsts] {
  dict set before_masters [$inst getName] [[$inst getMaster] getName]
}
set before_inst_count [llength [$block getInsts]]
set before_net_count [llength [$block getNets]]

repair_design -verbose -cap_margin 10 -slew_margin 10 -match_cell_footprint

set after_inst_count [llength [$block getInsts]]
set after_net_count [llength [$block getNets]]
puts "SWAP_PROBE_COUNTS insts_before=$before_inst_count insts_after=$after_inst_count nets_before=$before_net_count nets_after=$after_net_count"

foreach inst [$block getInsts] {
  set name [$inst getName]
  set new [[$inst getMaster] getName]
  if {![dict exists $before_masters $name]} {
    puts "TARGETED_INSERTED {$name} {$new}"
    continue
  }
  set old [dict get $before_masters $name]
  if {$old ne $new} {
    puts "TARGETED_SWAP {$name} {$old} {$new}"
  }
}

puts "SWAP_PROBE_AFTER"
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_design_area
puts "SWAP_PROBE_COMPLETE"
