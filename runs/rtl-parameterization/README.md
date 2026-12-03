# Safe tap-length parameterization

## Scope and implementation

The RTL supports `-DANC_TAP_LEN=N` for `N = 32, 40, 50, 60, 70, 80, 90, 100`;
omitting the define selects 32. Apply the same define to every compilation unit.
`HIST_DEPTH` remains `1 << $clog2(TAP_LEN + 1)`. The change preserves fixed-point
formats, accumulation, quantization, sample windows, pipeline sequencing, and
the existing ports.

The implementation has two separable logical changes:

1. **Tap-count/address safety:** `globals.sv` selects the tap count,
   `anti_noise.sv` sizes ring subtraction to the history address width,
   `regfile.sv` guards unused non-power-of-two address codes, `s_hat_fir.sv`
   explicitly widens `tap_idx + 1` and guards invalid taps, and `mmio_regs.sv`
   wraps SH write auto-increment at `TAP_LEN`.
2. **Startup integrity, explicitly added to this assignment by the parent:**
   `sample_in.sv` adds one resettable `hist_full` flag and masks unwritten ring
   entries using the existing head pointer. `s_hat_fir.sv` adds saturating
   `x_count` and `xf_count` and masks unwritten raw/filtered entries to zero.
   The storage arrays themselves are still not reset. This defines previously
   uninitialized startup/reset history as zero padding, matching the golden
   model; fully initialized behavior and `x_f_valid` first-result timing are
   unchanged.

Startup validity adds
`1 + $clog2(TAP_LEN + 1) + $clog2(TAP_LEN + 2)` resettable bits: 13 for
32/40/50/60 taps and 15 for 70/80/90/100 taps, plus small counters/comparators/
muxes. MMIO also stores an invalid index sentinel; at 32 taps this adds one bit
per index register. No mapped cell-area or physical-area result is claimed.

All chip RTL files and their corresponding FPGA copies are identical. No
existing test, vector generator, golden source, or PD/container configuration
was changed by this assignment.

## Index and priming contract

- Direct coefficient-memory reads outside its depth return zero; writes are
  ignored. Power-of-two memories retain direct reads, since every address code
  is valid.
- MMIO validates the full 16-bit SH_IDX/W_IDX value. Values `>= TAP_LEN` select
  a persistent invalid sentinel: DATA reads return zero and SH_DATA writes are
  ignored until a valid index is explicitly written. Forwarded selectors are
  clamped to address zero, but validity suppresses readback/writes, so there is
  no aliasing corruption.
- Only SH_DATA **writes** auto-increment, with `TAP_LEN-1 -> 0`. Neither SH_DATA
  nor W_DATA reads increment: the SPI bridge captures combinational read data
  after the read strobe. Changing that would change the current protocol.
- Invalid filtered-window tap selectors return zero without reading an
  out-of-range entry or wrapping `tap_idx + 1` to entry zero.
- Histories logically start at zero after synchronous reset. Load S_hat before
  processing. Keep error-valid low during deliberate priming, if used; no
  `2*TAP_LEN` flush is required with the validity masks.
- `x_f_valid` still means that at least one filtered result exists, not that a
  whole tap window contains actual input samples. Send error after this
  sample's `x_f_ready`, and wait for `w_n_updated` before the next reference,
  preserving old-weight output and the existing shifted update window.

## Reproduce

From the repository root, run the default tests **sequentially** because they
share `chip/dv/obj_dir`:

```sh
for tb in sample_in anti_noise regfile error_block s_hat_fir anc mmio serial tt_um; do
  chip/dv/run_tb.sh "$tb" || exit
done
chip/dv/run_golden.sh
bash chip/dv/startup_campaign/run.sh
```

The golden model requires `fxpmath>=0.4.10`. For this execution it was installed
into a temporary Python import directory, not into the project or golden
sources:

```sh
python3 -m pip install --target "$DELTA_SCRATCH_DIR/python-deps" --no-deps 'fxpmath>=0.4.10'
PYTHONPATH="$DELTA_SCRATCH_DIR/python-deps${PYTHONPATH:+:$PYTHONPATH}" chip/dv/run_golden.sh
```

Full-wrapper lint command, repeated for each supported tap count:

```sh
verilator --lint-only --top-module tt_um_anchor \
  --Mdir "$DELTA_SCRATCH_DIR/lint-$N" -DANC_TAP_LEN="$N" \
  chip/rtl/pkg/globals.sv chip/rtl/*.sv
```

The startup runner uses private temporary `--Mdir` paths, two build jobs, and no
trace output. It does not collide with the legacy runner. Its deterministic
poison patterns, sample formula, coefficient values, and independent exact
integer reference are retained in `chip/dv/startup_campaign/startup_tb.sv`.

## Evidence and limits

`environment.txt` records the source commit, RTL dirty-diff hash, source
checksums, and tool/dependency versions. Per-test `.log` files retain complete
stdout/stderr, not trimmed summaries. `default-results.txt` contains process
exit results. Waveforms and build directories are deliberately excluded here.

The first exploratory guarded-read implementation exposed the existing
`s_hat_fir_tb.sv` same-delta read-after-selector assignment: line 70 changes the
selector and line 71 immediately samples combinational readback. Pristine RTL
passed in the same simulator. Keeping direct reads for full power-of-two
address spaces removed the redundant guards and restored the existing test
without editing it. This scheduling-sensitive test pattern remains a follow-up.

These checks are RTL simulation and lint evidence, not synthesis equivalence,
four-state simulation, gate-level testing, throughput closure, or physical
signoff. Verilator's two-state default is not taken as proof that uninitialized
storage is harmless: the startup test explicitly poisons storage and exercises
dirty midstream reset. Broad adaptive/closed-loop and SPI tap sweeps are owned
by separate campaign assignments; their results are not claimed here.
