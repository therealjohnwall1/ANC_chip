# Startup history campaign

Run all supported configurations:

```sh
bash chip/dv/startup_campaign/run.sh
```

Or select a subset, such as `bash chip/dv/startup_campaign/run.sh 32 100`.
Requires Verilator and a C++ compiler. Each invocation uses a unique temporary
build directory, not the existing DV runner's shared `obj_dir`.

This deterministic test poisons physical raw, secondary-FIR, and filtered
histories before reset. It compares every raw address and every valid/invalid
filtered-window selector against a zero-initialized integer reference starting
with the first sample, through more than two full raw-ring wraps, then after a
midstream reset without manually clearing storage. No reference priming samples
or adaptation pass are needed.

Secondary coefficients are `s_hat[0]=0.5`, `s_hat[TAP_LEN-1]=-0.25`, all others
zero. Samples make these products exactly divisible at the Q2.14 conversion, so
this test does not duplicate the RTL's rounding implementation. It checks
logical zero padding, window indexing, and `x_f_valid` being set after the first
result. Other campaign tests own broad arithmetic/adaptation and SPI coverage.

Verilator is two-state. Poisoning storage prevents a false pass from its usual
zero-initialized memories, but is not a claim of four-state simulation, formal
equivalence, synthesized behavior, or physical signoff.
