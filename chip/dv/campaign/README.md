# Configurable ANC integrity campaign

This is **digital integrity and synthetic closed-loop evidence for `anchor_top`**.
It is not full SPI/MMIO throughput, a physical/acoustic prediction, or ASIC
signoff. The separate existing wrapper/DV/golden/physical checks remain required.
No existing RTL or runner is modified here.

## Dependencies and commands

Python 3.10+ (stdlib only), Verilator 5.x with `--binary`, a C++ compiler, and
`make`. No NumPy, fxpmath, waveform viewer, PDK, or physical tools are needed.
Commands below run from the repository root on the host or **inside** the
parent's EDA container with the repository mounted. Container launching is not
part of this runner. Set `ANC_CONTAINER_DIGEST` to the actual immutable image
digest when known; otherwise the report explicitly records it as unknown.

```sh
# Fast dependency-free tests, including independent replay of the COMMITTED
# 32-tap vectors, signed rounding ties, trace corruption detection, all tap
# lengths, exact rational schedules, and clipping classification.
python3 -m unittest discover -s tests -v

# Also build and run a real RTL smoke through unittest.
ANC_DV_RUN_RTL=1 python3 -m unittest discover -s tests -v

# Default baseline: 25 MHz, 16 kHz, 32 taps, seed12345, 4096 ACTIVE samples
# per scenario. Does not imply any sample-rate/tap-policy decision.
python3 chip/dv/campaign/run.py

# Selected 2 ms span: 32/40/50/60/70/80/90/100 taps across the eight rates.
python3 chip/dv/campaign/run.py --rate 50000 --taps 100
python3 chip/dv/campaign/run.py --matrix span2ms
# Optional fixed-cost reference, not the selected policy:
python3 chip/dv/campaign/run.py --matrix fixed32

# Short integrity/timing run, explicitly NOT convergence/attenuation acceptance.
python3 chip/dv/campaign/run.py --matrix span2ms --samples 256 --smoke

# More adaptation time or a selected subset:
python3 chip/dv/campaign/run.py --rate 50000 --taps 100 \
  --samples 8192 --scenarios tones,broadband --seed 42
```

The compile contract is `-DANC_TAP_LEN=N` for `globals::TAP_LEN`.
Supported counts are 32, 40, 50, 60, 70, 80, 90, 100. Non-32 builds are
**blocked**, not passed, if the shared RTL macro is absent. The harness asserts
the elaborated tap count and the unchanged arithmetic constants. `--matrix`
must be requested explicitly:

| Rate Hz | `fixed32` taps | `span2ms` taps |
| --- | --- | --- |
| 16000 | 32 | 32 |
| 20000 | 32 | 40 |
| 25000 | 32 | 50 |
| 30000 | 32 | 60 |
| 35000 | 32 | 70 |
| 40000 | 32 | 80 |
| 45000 | 32 | 90 |
| 50000 | 32 | 100 |

## What is exercised

`stress_tb.sv` instantiates the **actual** `anchor_top`. Only reference ADC
samples, priming samples, and S_hat coefficients come from files. Error samples
are computed during simulation from that RTL instance's output:

```
x_ADC -> RTL -> y_Q30 -> round/saturate Q1.15 DAC -> S(z) --+
                                                        |
x_ADC -> P(z) -------------------------------------- subtract -> error ADC -> RTL
```

Default primary coefficients in Q1.15 are `[0, 16384, 8192, -4096]`.
Default S/S_hat is `[16384, 4096, -2048, 0, ..., 32]`, with the last nonzero
tap at `N-1`. S_hat is loaded and read back through real coefficient ports.
P and S are deterministic **fixed discrete-index synthetic fixtures** across
rates. They are not a physically identical acoustic path resampled to each rate;
the matrix tests arithmetic, addressing, scheduling, and synthetic convergence.
The chosen feedback sign is `e = P(x) - S(y)`.

Each scenario starts with reset, an intentional error pulse before `x_f_valid`
(which must be gated off), S_hat loading/readback, and exactly **N mixed nonzero
priming samples without adaptation**. Every prime `y` and `x_f`, starting at
sample zero, is compared against an independently zero-initialized integer model.
Verilator random initialization is enabled. This depends on the parent's
startup-validity masking: a long zero flush cannot hide a broken startup rule.
`--prime-policy flush-zero` is available for older RTL. It skips arithmetic
comparison for the first N prime outputs, flushes2N+1 zeros, and compares the
remaining prime outputs. It is explicitly weaker evidence, always sets
`acceptance_eligible: false`, and must not be used to certify startup masking.

The active scenarios are:

* `tones`: 300 Hz and 1100 Hz, independent of the selected rate.
* `broadband`: seeded bounded uniform integer noise.
* `silence`: no active reference after priming, including decay of prime history.
* `impulses`: signed full-scale impulses spaced `N+7` samples apart.
* `amplitude`: four amplitude regions including a zero-input interval.
* `fullscale`: both ADC rails, adjacent codes, one-LSB offsets, plateaus and
  transitions. P is `[0,32767,32767,32767]`; S/S_hat starts with three32767s,
  ends with16384, and is otherwise zero. These intentionally overdrive the
  error ADC and Q2.14 filtered-reference range.
* `rounding`: S/S_hat is `[2048,0,...]` and x cycles through signed odd ADC
  codes, hitting positive and negative exact half-LSB ties at the Q2.14 boundary.
* `reset`: seeded broadband with a real transaction interrupted during an
  in-flight update, followed by reset, reload, N mixed primes, and more adaptation.
  Actual prior raw/filtered history is nonzero when reset is asserted.

The SV driver serializes reference -> both FIRs -> live plant -> error ->
weight completion. It never injects a reference while an update is active.
Monitors assert internal tap/address bounds, protocol phase, no duplicate
completion, reset status, and deadlines. These are checks of legal sustained
traffic plus the early-error/reset probes, **not** a claim that arbitrary
overlapping x/e pulses have backpressure (`adc_rdy`/`err_rdy` are always high).

The clock is exactly 40 ns. Active sample arrival times use consecutive
`floor(n * 25000000 / rate)` deadlines; e.g. fractional1562.5-cycle slots
alternate without accumulating drift. Each update must finish **before** the
next sample. Debug readback of every weight uses the asynchronous simulation
port with one precision-step settling per selector; this is instrumentation,
not an assumption that a real MCU can read N weights per sample.

## Independent reference and pass criteria

`reference.py` uses signed integer arithmetic and chronological histories, not
the RTL FSM, counters, ring addressing, or `golden/` implementation:

* Q1.15 input/coefficient, Q2.14 filtered reference, Q15.17 normalized step.
* 64-bit signed accumulation, round-to-nearest-even for filtered reference and
  weights, and positive quotient ties rounded up for the divider.
* S_hat includes `x[n]`; W uses **old weights** and starts at `x[n-1]`;
  energy/update starts at `x_f[n-1]`.
* Compare each sample's 64-bit `y`, `x_f`, `mu`, saturation flag, and **all**
  updated weights. Verify the plant and quantizers independently as well.
* Count ADC/DAC, filtered-reference, and coefficient clipping separately.
  Expected full-scale clipping is not an arithmetic mismatch and never excuses
  one. Clipping in ordinary bounded scenarios fails safety checks. Fullscale
  runs long enough to fill the window must actually hit ADC and x_f clipping.
* Only `tones` and `broadband` require attenuation: default >=6 dB over the
  final quarter, against the same window's un-cancelled P(x) energy. The
  residual is measured **before ADC clipping**, so clipping cannot fake a win.
  At least1024 active samples and a nonzero disturbance are required.
  Other scenarios have no attenuation requirement. Smoke mode explicitly
  records attenuation `not-run` and `acceptance_eligible: false`.

The unit tests cross-check this model against the existing **32-tap** committed
vectors without loading fxpmath. Those vectors are not reused as references at
other tap counts. Mutation tests corrupt y/x_f/mu/flags/weights/plant/index/timing
fields to check that the comparator fails.

## Artifacts and reproducibility

Default artifacts go in ignored `chip/dv/campaign/runs/<UTC>_<pid>/`. Use
`--out NEW_DIRECTORY` to choose another location. Existing directories are
rejected to avoid mixing runs. No generated traces, binaries, or large results
should be committed.

`results.json` includes scope/pass/fail/blocked, seed, rate, taps, clock, tap
policy, fixture coefficients, source commit/status/content and dirty-diff hashes,
source checksums, Python/Verilator/C++ version, supplied container digest,
exact build/run commands, cycle budgets/maximum processing latency, all error
categories, scenario-specific attenuation, clipping counts, and artifact hashes.
Sources used to compile are snapshotted under `sources/`, making a campaign
immune to concurrent RTL edits after its snapshot. Build logs retain all
warnings, and the runner does not downgrade Verilator's fatal-warning policy.
Builds default to two jobs and scenarios run sequentially with bounded timeouts.

Each case retains `x.txt`, `prime.txt`, `shat.mem`, `prime_trace.csv`,
`trace.csv`, and `simulation.log`. Trace integer columns include:

```
index,epoch,x_code,e_code,y_acc,xf,mu,mu_saturated,d_q15,e_q15,
y_q15,dac_clipped,adc_clipped,latency,slot_cycles,head,w0,...,wN-1
```

These permit additional independent golden comparisons without rerunning RTL.
A nonzero process exit or malformed/missing trace is a failure, never a pass.
Missing Verilator or the nonbaseline macro contract is blocked. The runner exits
0 only when all selected cases pass; configuration errors exit2, failures or
blocked cases exit1. Consult `results.json` and the logs, not just the exit code.
