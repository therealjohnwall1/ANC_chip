# Full digital wrapper, not a shuttle-specific padframe.
export DESIGN_NAME = tt_um_anchor
export PLATFORM = sky130hd
export SYNTH_HDL_FRONTEND = slang
export VERILOG_FILES = \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/pkg/globals.sv \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/sample_in.sv \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/regfile.sv \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/anti_noise.sv \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/s_hat_fir.sv \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/error_block.sv \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/anchor_top.sv \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/mmio_regs.sv \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/serial_bridge.sv \
  /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/rtl/tt_um_anchor.sv
export SDC_FILE = /work/runs/optimization-40k-60-d70-hook-v2-20261207/inputs/constraint.sdc
export VERILOG_DEFINES = -DANC_TAP_LEN=$(ANC_TAP_COUNT)

# Initial area-derived square floorplan. Optimization candidates override
# utilization/density explicitly and retain separate run directories.
export CORE_UTILIZATION ?= 40
export CORE_ASPECT_RATIO ?= 1
export CORE_MARGIN ?= 6
export PLACE_DENSITY ?= 0.60
# Leave headroom for routed-SPEF electrical checks after estimated repairs.
# The 16 kHz 80% candidate used seed 2 plus a targeted post-GRT swap hook;
# both are removed here so other rates keep their known default placement.
export SLEW_MARGIN ?= 10
export CAP_MARGIN ?= 10
export TNS_END_PERCENT = 100
export POST_GLOBAL_ROUTE_TCL ?= /work/chip/syn/campaign/post_global_route_repair_40k_60_d70_v2.tcl
