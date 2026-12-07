# Read-only probe: v2 swap after the first repair rebuild shifted the cluster.
source $::env(SCRIPTS_DIR)/load.tcl
load_design 6_final.odb 6_final.sdc
read_spef $::env(RESULTS_DIR)/6_final.spef
puts "SWAP_ONLY_BEFORE"
report_check_types -max_slew -max_capacitance -max_fanout -violators
replace_cell _28177_ [get_lib_cells sky130_fd_sc_hd__o311ai_1]
puts "SWAP_ONLY_AFTER"
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_design_area
puts "SWAP_ONLY_COMPLETE"
