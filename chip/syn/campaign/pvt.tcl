# Single-corner extracted STA on final ORFS results. Read-only: never
# global_connect, repair, route, estimate parasitics, or write the database.
# Invoke once per PVT corner with that corner's liberty in LIB_FILES and
# PVT_NAME set to tt, ss, or ff; see chip/doc/physical_reports.md. Each run
# reuses the single extracted 6_final.spef, so three corners are three PVT
# library points, NOT a full multi-corner max/min RC signoff.
source $::env(SCRIPTS_DIR)/load.tcl
if {![info exists ::env(PVT_NAME)]} {
  error "PVT_NAME is required: tt, ss, or ff"
}
set corner $::env(PVT_NAME)
if {$corner ni {tt ss ff}} {
  error "PVT_NAME must be one of tt, ss, ff"
}
set out $::env(REPORTS_DIR)
file mkdir $out
set fd [open $out/verify-pvt-$corner.tsv w]
proc field {key value} {
  global fd
  puts $fd "$key\t[string map [list \t " " \n " " \r " "] $value]"
  flush $fd
}
proc verdict {name status reason} {
  field $name.status $status
  field $name.reason $reason
}
proc hash_file {path} {
  return [lindex [exec sha256sum -- $path] 0]
}
field schema_version 1
field corner $corner
field lib_files $::env(LIB_FILES)
set index 0
foreach lib $::env(LIB_FILES) {
  # Failure here leaves an incomplete report, which the adapter blocks.
  field lib_${index}_sha256 [hash_file $lib]
  incr index
}
field lib_count $index
foreach {kind file} {odb 6_final.odb sdc 6_final.sdc spef 6_final.spef} {
  # Failure here leaves an incomplete report, which the adapter blocks.
  field ${kind}_sha256 [hash_file $::env(RESULTS_DIR)/$file]
}
load_design 6_final.odb 6_final.sdc
set block [ord::get_db_block]
field top [$block getName]
field tool_version [ord::openroad_version]
field timing_scope "single extracted 6_final.spef with $corner liberty ($::env(LIB_FILES)); one RC corner only, not full multi-corner max/min RC"
set clocks [all_clocks]
field clock_count [llength $clocks]
if {[llength $clocks] == 1} {
  field clock_period_ns [get_property [lindex $clocks 0] period]
} else {
  field clock_period_ns unknown
}
if {[catch {
  read_spef $::env(RESULTS_DIR)/6_final.spef
  report_parasitic_annotation -report_unannotated > $out/verify-pvt-$corner-parasitics.rpt
  set anc_root [expr {[info exists ::env(ANC_ROOT)] ? $::env(ANC_ROOT) : "/work"}]
  source $anc_root/chip/syn/campaign/parasitic_coverage.tcl
  classify_parasitics $out/verify-pvt-$corner-parasitics.rpt \
    $out/verify-pvt-$corner-parasitics-coverage.rpt
  report_checks -path_delay max -fields {slew cap input net fanout} \
    -format full_clock_expanded > $out/verify-pvt-$corner-setup.rpt
  report_checks -path_delay min -fields {slew cap input net fanout} \
    -format full_clock_expanded > $out/verify-pvt-$corner-hold.rpt
  foreach {name mode} {setup max hold min} {
    set slack [sta::worst_slack -$mode]
    set count [sta::endpoint_violation_count $mode]
    field $name.worst_slack_ns $slack
    field $name.violating_endpoints $count
    if {![string is double -strict $slack] || abs($slack) >= 1e20} {
      verdict $name blocked "no finite timed path"
    } elseif {$slack < 0 || $count != 0} {
      verdict $name failed "worst slack $slack ns; $count violating endpoints"
    } else {
      # The Python adapter additionally requires the per-corner parasitics
      # report and blocks on drivers lacking SPEF annotation.
      verdict $name passed "worst slack $slack ns; no violating endpoints; single-RC $corner scope only"
    }
  }
} msg]} {
  # Do not emit duplicate fields if timing aborted part-way through; the
  # incomplete report is intentionally rejected by the strict adapter.
  field timing_error $msg
}
field complete 1
close $fd
