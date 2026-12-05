# Full digital wrapper, not a shuttle-specific padframe.
export DESIGN_NAME = tt_um_anchor
export PLATFORM = sky130hd
export SYNTH_HDL_FRONTEND = slang
export VERILOG_FILES = \
  /work/chip/rtl/pkg/globals.sv \
  /work/chip/rtl/sample_in.sv \
  /work/chip/rtl/regfile.sv \
  /work/chip/rtl/anti_noise.sv \
  /work/chip/rtl/s_hat_fir.sv \
  /work/chip/rtl/error_block.sv \
  /work/chip/rtl/anchor_top.sv \
  /work/chip/rtl/mmio_regs.sv \
  /work/chip/rtl/serial_bridge.sv \
  /work/chip/rtl/tt_um_anchor.sv
export SDC_FILE = /work/chip/syn/campaign/constraint.sdc
export VERILOG_DEFINES = -DANC_TAP_LEN=$(ANC_TAP_COUNT)

# Initial area-derived square floorplan. Optimization candidates override
# utilization/density explicitly and retain separate run directories.
export CORE_UTILIZATION ?= 40
export CORE_ASPECT_RATIO ?= 1
export CORE_MARGIN ?= 6
export PLACE_DENSITY ?= 0.60
# Perturb high-utilization placement without changing the die or constraints.
export GPL_RANDOM_SEED ?= 2
# Leave headroom for routed-SPEF electrical checks after estimated repairs.
export SLEW_MARGIN ?= 10
export CAP_MARGIN ?= 10
export POST_DETAIL_ROUTE_TCL ?= /work/chip/syn/campaign/post_detail_route_repair.tcl
export TNS_END_PERCENT = 100
