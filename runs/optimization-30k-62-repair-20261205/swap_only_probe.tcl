# Read-only probe: apply only the guarded swap needed by the measured
# capacitance violation, then re-check electrical limits on the fixed SPEF.
source $::env(SCRIPTS_DIR)/load.tcl
load_design 6_final.odb 6_final.sdc
read_spef $::env(RESULTS_DIR)/6_final.spef
puts "SWAP_ONLY_BEFORE"
report_check_types -max_slew -max_capacitance -max_fanout -violators
replace_cell _32871_ [get_lib_cells sky130_fd_sc_hd__nor2_4]
puts "SWAP_ONLY_AFTER"
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_design_area
puts "SWAP_ONLY_COMPLETE"
