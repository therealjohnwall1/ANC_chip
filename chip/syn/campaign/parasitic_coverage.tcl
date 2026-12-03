# Classify unannotated drivers by actual final-netlist fanout. Input ports and
# zero-fanout outputs need no SPEF data-path RC. Missing drivers/nets and every
# output with a real input load remain failures, never silently waived.
proc classify_parasitics {report_path output_path} {
  set infile [open $report_path r]
  set outfile [open $output_path w]
  array set counts {input_port 0 no_load 0 unknown_driver 0 unknown_net 0 timed_fanout 0}
  set residual {}
  while {[gets $infile line] >= 0} {
    set driver [string trim $line]
    if {$driver eq "" || [string match "Found *" $driver]} {continue}
    unset -nocomplain kind
    if {[llength [get_ports -quiet $driver]]} {
      set kind input_port
    } else {
      set pins [get_pins -quiet $driver]
      set nets [get_nets -quiet -of_objects $pins]
      if {![llength $pins]} {
        set kind unknown_driver
        lappend residual "unknown_driver $driver"
      } elseif {![llength $nets]} {
        set kind unknown_net
        lappend residual "unknown_net $driver"
      } else {
        set loads [get_pins -quiet -of_objects $nets -filter {direction == input}]
        if {![llength $loads]} {
          set kind no_load
        } else {
          set kind timed_fanout
          lappend residual "timed_fanout $driver loads=[get_object_name $loads]"
        }
      }
    }
    incr counts($kind) 1
  }
  close $infile
  foreach kind {input_port no_load unknown_driver unknown_net timed_fanout} {
    puts $outfile "$kind $counts($kind)"
  }
  puts $outfile "complete 1"
  foreach item $residual {puts $outfile $item}
  close $outfile
}
