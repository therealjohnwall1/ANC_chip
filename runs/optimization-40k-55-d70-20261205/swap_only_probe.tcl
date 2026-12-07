# Read-only probe: upsize the two drivers whose outputs feed every flagged pin.
source $::env(SCRIPTS_DIR)/load.tcl
load_design 6_final.odb 6_final.sdc
read_spef $::env(RESULTS_DIR)/6_final.spef
puts "SWAP_ONLY_BEFORE"
report_check_types -max_slew -max_capacitance -max_fanout -violators
replace_cell _34477_ [get_lib_cells sky130_fd_sc_hd__o21ai_1]
replace_cell _35699_ [get_lib_cells sky130_fd_sc_hd__o311ai_1]
puts "SWAP_ONLY_AFTER"
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_design_area
puts "SWAP_ONLY_COMPLETE"
