# Targeted repair for the 20k 79.75% point. The routed final database carried
# 149 slew + 5 capacitance violations, all on five high-fanout enable nets.
# In-memory probes on 6_final.odb+6_final.spef confirmed one guarded up-size per
# net clears them; the two nor2_2 nets land exactly at the 1.50 ns limit with
# nor2_4, so they use nor2_8. Rebuild is a fresh candidate directory.
set swaps {
  {_27621_ sky130_fd_sc_hd__inv_2 sky130_fd_sc_hd__inv_4}
  {_30119_ sky130_fd_sc_hd__nor2_1 sky130_fd_sc_hd__nor2_4}
  {_30258_ sky130_fd_sc_hd__nor3_1 sky130_fd_sc_hd__nor3_4}
  {_29822_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_8}
  {_29722_ sky130_fd_sc_hd__nor2_2 sky130_fd_sc_hd__nor2_8}
  {u_anchor.u_error_block.w_new_tap[3]$_SDFFE_PN0P_ sky130_fd_sc_hd__dfxtp_2 sky130_fd_sc_hd__dfxtp_4}
}
source /work/chip/syn/campaign/post_global_route_repair_apply.tcl
