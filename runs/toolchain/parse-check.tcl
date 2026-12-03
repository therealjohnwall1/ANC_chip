set files {/work/chip/syn/campaign/verify.tcl /work/chip/syn/campaign/pvt.tcl /work/chip/syn/campaign/parasitic_coverage.tcl}
foreach f $files {
  set h [open $f r]
  set s [read $h]
  close $h
  if {![info complete $s]} {
    puts stderr "incomplete Tcl: $f"
    exit 1
  }
  puts "Tcl syntax complete: $f"
}
exit 0
