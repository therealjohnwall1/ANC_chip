# Read-only verification of final ORFS results. Invoke with the ORFS `run`
# target; see chip/doc/physical_reports.md. Never global_connect, repair, route,
# estimate parasitics, or write the loaded database from this script.
source $::env(SCRIPTS_DIR)/load.tcl
set out $::env(REPORTS_DIR)
file mkdir $out
set fd [open $out/verify.tsv w]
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
proc bounds {shape} {
  # New ODB core/die geometry is a polygon; old versions return a Rect.
  if {![catch {$shape getEnclosingRect} rect]} { set shape $rect }
  return [list [$shape xMin] [$shape yMin] [$shape xMax] [$shape yMax]]
}
proc inside {outer inner} {
  lassign $outer x0 y0 x1 y1
  lassign $inner a0 b0 a1 b1
  return [expr {$a0 >= $x0 && $b0 >= $y0 && $a1 <= $x1 && $b1 <= $y1
                && $a1 > $a0 && $b1 > $b0}]
}
field schema_version 1
foreach {kind file} {odb 6_final.odb sdc 6_final.sdc spef 6_final.spef} {
  # Failure here leaves an incomplete report, which the adapter blocks.
  field ${kind}_sha256 [hash_file $::env(RESULTS_DIR)/$file]
}
# LVS input binding (non-fatal): the Python adapter upgrades routed
# connectivity only when a positive full-layout LVS match is bound to the
# packaged final GDS/CDL. Missing hashes leave that binding unavailable
# without invalidating the rest of this report.
foreach {kind file} {gds 6_final.gds cdl 6_final.cdl} {
  if {[catch {field ${kind}_sha256 [hash_file $::env(RESULTS_DIR)/$file]}]} {
    field ${kind}_sha256 missing
  }
}
load_design 6_final.odb 6_final.sdc
set block [ord::get_db_block]
field top [$block getName]
field tool_version [ord::openroad_version]
set timing_scope "ORFS loaded libraries; final extracted SPEF; platform RC rules"
if {[info exists ::env(CORNERS)]} { append timing_scope "; corners=$::env(CORNERS)" }
field timing_scope $timing_scope
set clocks [all_clocks]
field clock_count [llength $clocks]
if {[llength $clocks] == 1} {
  field clock_period_ns [get_property [lindex $clocks 0] period]
} else {
  field clock_period_ns unknown
}

if {[catch {
  set die [bounds [$block getDieArea]]
  set core [bounds [$block getCoreArea]]
  set dbu [$block getDbUnitsPerMicron]
  lassign $die dx0 dy0 dx1 dy1
  lassign $core cx0 cy0 cx1 cy1
  field die_area_um2 [expr {double($dx1-$dx0)*($dy1-$dy0)/$dbu/$dbu}]
  field core_area_um2 [expr {double($cx1-$cx0)*($cy1-$cy0)/$dbu/$dbu}]
  field instance_count [llength [$block getInsts]]
  set failures 0
  if {![inside $die $core] || ![llength [$block getInsts]]} { incr failures }
  foreach inst [$block getInsts] {
    if {![$inst isPlaced] || ![inside $core [bounds [$inst getBBox]]]} {
      puts "VERIFY: instance outside core or unplaced: [$inst getName]"
      incr failures
    }
  }
  set pins 0
  foreach term [$block getBTerms] {
    if {[$term getSigType] in {POWER GROUND}} { continue }
    if {![llength [$term getBPins]]} { incr failures }
    foreach pin [$term getBPins] {
      incr pins
      if {[$pin getPlacementStatus] ni {PLACED FIRM FIXED LOCKED COVER}
          || ![llength [$pin getBoxes]]} { incr failures }
      foreach box [$pin getBoxes] {
        if {![inside $die [bounds $box]] || [$box getTechLayer] == "NULL"} {
          incr failures
        }
      }
    }
  }
  if {!$pins} { incr failures }
  field signal_pin_shapes $pins
  field geometry_failures $failures
  if {$failures} {
    verdict floorplan failed "$failures geometry/pin-placement failures"
  } elseif {[catch {check_placement -verbose -report_file_name $out/verify-placement.json} msg]} {
    if {[string match "*DPL-0033*" $msg] || [string match "*DPL-33*" $msg]} {
      verdict floorplan failed "OpenROAD detailed placement violations: $msg"
    } else {
      verdict floorplan blocked "placement checker error: $msg"
    }
  } else {
    verdict floorplan passed "positive die/core bounds, cells inside core, placed pins inside die, check_placement completed"
  }
} msg]} {
  verdict floorplan blocked "geometry/placement API error: $msg"
}

if {[catch {
  set nets 0
  set types {}
  set failures 0
  foreach term [$block getITerms] {
    if {[$term getSigType] in {POWER GROUND} && [$term getNet] == "NULL"} {
      incr failures
    }
  }
  foreach net [$block getNets] {
    if {[$net getSigType] ni {POWER GROUND}} { continue }
    incr nets
    lappend types [$net getSigType]
    if {![check_power_grid -net [$net getName] -error_file $out/verify-power-$nets.rpt]} {
      incr failures
    }
  }
  field supply_net_count $nets
  if {"POWER" ni $types || "GROUND" ni $types} {
    verdict power_connectivity blocked "database lacks both supply and ground nets"
  } elseif {$failures} {
    verdict power_connectivity failed "$failures disconnected grids/supply pins"
  } else {
    verdict power_connectivity passed "all typed supply nets pass check_power_grid; no null supply ITerms"
  }
} msg]} {
  verdict power_connectivity blocked "power connectivity API error: $msg"
}

# `design_is_routed` is only a wire-presence test in OpenROAD 26Q3.
# It cannot establish that all pin shapes are geometrically connected.
if {[catch {
  set flagged 0
  foreach net [$block getNets] {
    if {[$net getSigType] in {POWER GROUND}} { continue }
    if {[$net isDisconnected]} { incr flagged }
  }
  field disconnected_net_flags $flagged
  if {![design_is_routed -verbose] || $flagged} {
    verdict routed_connectivity failed "unrouted nets or ODB disconnected flags"
  } else {
    verdict routed_connectivity blocked "wire presence is not geometric routed connectivity proof"
  }
} msg]} {
  verdict routed_connectivity blocked "routed diagnostics API error: $msg"
}

if {[catch {
  set rules 0
  foreach layer [[ord::get_db_tech] getLayers] {
    if {[$layer hasDefaultAntennaRule]} { incr rules }
  }
  field antenna_rule_layers $rules
  if {!$rules} {
    verdict antenna blocked "no LEF antenna rules"
  } else {
    set violations [check_antennas -verbose -report_file $out/verify-antenna.rpt]
    field antenna_violations $violations
    if {![string is integer -strict $violations] || $violations < 0} {
      verdict antenna blocked "unknown antenna checker return value"
    } elseif {$violations} {
      verdict antenna failed "$violations violating nets under loaded LEF rules"
    } else {
      verdict antenna passed "zero violating nets under loaded LEF antenna rules"
    }
  }
} msg]} {
  verdict antenna blocked "antenna API error: $msg"
}

if {[catch {
  read_spef $::env(RESULTS_DIR)/6_final.spef
  report_parasitic_annotation -report_unannotated > $out/verify-parasitics.rpt
  set anc_root [expr {[info exists ::env(ANC_ROOT)] ? $::env(ANC_ROOT) : "/work"}]
  source $anc_root/chip/syn/campaign/parasitic_coverage.tcl
  classify_parasitics $out/verify-parasitics.rpt $out/verify-parasitics-coverage.rpt
  report_checks -path_delay max -fields {slew cap input net fanout} \
    -format full_clock_expanded > $out/verify-setup.rpt
  report_checks -path_delay min -fields {slew cap input net fanout} \
    -format full_clock_expanded > $out/verify-hold.rpt
  report_checks -unconstrained > $out/verify-unconstrained.rpt
  foreach {name mode} {extracted_setup max extracted_hold min} {
    set slack [sta::worst_slack -$mode]
    set count [sta::endpoint_violation_count $mode]
    field $name.worst_slack_ns $slack
    field $name.violating_endpoints $count
    if {![string is double -strict $slack] || abs($slack) >= 1e20} {
      verdict $name blocked "no finite timed path"
    } elseif {$slack < 0 || $count != 0} {
      verdict $name failed "worst slack $slack ns; $count violating endpoints"
    } else {
      # The Python adapter additionally requires verify-parasitics.rpt and
      # blocks extracted timing when drivers lack SPEF annotation.
      verdict $name passed "worst slack $slack ns; no violating endpoints; loaded model scope only"
    }
  }
  if {[check_setup -verbose > $out/verify-check-setup.rpt]} {
    verdict unconstrained_paths passed "all OpenSTA check_setup checks clear"
  } else {
    verdict unconstrained_paths failed "OpenSTA check_setup reports constraint/clock/loop problems"
  }
  report_check_types -max_slew -max_capacitance -max_fanout -violators \
    > $out/verify-electrical.rpt
  set total 0
  foreach {label command} {
    slew sta::max_slew_violation_count
    capacitance sta::max_capacitance_violation_count
    fanout sta::max_fanout_violation_count
  } {
    set count [$command]
    field electrical.$label $count
    incr total $count
  }
  if {$total} {
    verdict electrical failed "$total slew/capacitance/fanout violations"
  } else {
    verdict electrical passed "zero max slew/capacitance/fanout violations under loaded library/SDC limits"
  }
} msg]} {
  # Do not emit duplicate fields if timing aborted part-way through; the
  # incomplete report is intentionally rejected by the strict adapter.
  field timing_error $msg
}
field complete 1
close $fd
