# Full digital wrapper, not a shuttle-specific padframe.
export DESIGN_NAME = tt_um_anchor
export PLATFORM = sky130hd
export SYNTH_HDL_FRONTEND = slang
export VERILOG_FILES = \
  /work/runs/rate-25k/initial/inputs/rtl/pkg/globals.sv \
  /work/runs/rate-25k/initial/inputs/rtl/sample_in.sv \
  /work/runs/rate-25k/initial/inputs/rtl/regfile.sv \
  /work/runs/rate-25k/initial/inputs/rtl/anti_noise.sv \
  /work/runs/rate-25k/initial/inputs/rtl/s_hat_fir.sv \
  /work/runs/rate-25k/initial/inputs/rtl/error_block.sv \
  /work/runs/rate-25k/initial/inputs/rtl/anchor_top.sv \
  /work/runs/rate-25k/initial/inputs/rtl/mmio_regs.sv \
  /work/runs/rate-25k/initial/inputs/rtl/serial_bridge.sv \
  /work/runs/rate-25k/initial/inputs/rtl/tt_um_anchor.sv
export SDC_FILE = /work/runs/rate-25k/initial/inputs/constraint.sdc
export VERILOG_DEFINES = -DANC_TAP_LEN=$(ANC_TAP_COUNT)

# Initial area-derived square floorplan. Optimization candidates override
# utilization/density explicitly and retain separate run directories.
export CORE_UTILIZATION ?= 40
export CORE_ASPECT_RATIO ?= 1
export CORE_MARGIN ?= 6
export PLACE_DENSITY ?= 0.60
export TNS_END_PERCENT = 100
