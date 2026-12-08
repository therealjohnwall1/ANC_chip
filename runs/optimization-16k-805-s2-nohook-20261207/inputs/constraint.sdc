current_design tt_um_anchor

# Standalone digital-block integration contract. These are not pad/board delays.
create_clock -name core_clock -period 40.0 [get_ports clk]
set_clock_uncertainty -setup 0.5 [get_clocks core_clock]
set_clock_uncertainty -hold 0.2 [get_clocks core_clock]

# Conservatively constrain all non-clock ports, including SPI inputs.
# No blanket false-path or unconstrained-path waiver is used to obtain closure.
set_input_delay -clock core_clock -max 8.0 [all_inputs -no_clocks]
set_input_delay -clock core_clock -min 0.5 [all_inputs -no_clocks]
set_output_delay -clock core_clock -max 8.0 [all_outputs]
set_output_delay -clock core_clock -min 0.5 [all_outputs]
set_input_transition 0.2 [all_inputs -no_clocks]
set_load 0.005 [all_outputs]
