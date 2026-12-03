# ANC core integrity evidence

These compact reports preserve completed host-Verilator checks of the new
`chip/dv/campaign/` suite. Generated builds and per-sample traces are intentionally
not committed. Reports retain their original result-file SHA256, source-content
hashes/checksums, tool versions, exact campaign invocations/build flags, and
per-rate outcomes. Original artifact locations identify the isolated worker checkout;
rerunning the commands creates fresh results rather than depending on that path.

Reproduce from the repository root, using Python stdlib plus Verilator5.x,
`make`, and a C++ compiler:

```sh
ANC_DV_RUN_RTL=1 python3 -m unittest discover -s tests -v
python3 chip/dv/campaign/run.py --matrix span2ms --samples 256 --smoke
python3 chip/dv/campaign/run.py --matrix span2ms
```

Clock is25MHz; rates16/20/25/30/35/40/45/50kHz use32/40/50/60/70/80/90/100
taps in the span2ms matrix. The user confirmed this policy **after these
campaigns started**. Original report metadata saying approval was pending is
historical and has not been rewritten. The current approved mapping matches
the tested matrix; the default remains16kHz/32taps. P/S fixtures have fixed
discrete-index taps, not a common physical acoustic path resampled across rates.
Throughput is for actual `anchor_top` parallel ports, not the SPI/MMIO wrapper.

Every case checks live RTL-output-derived error feedback, every updated
coefficient, startup from the first of N mixed primes, and processing deadlines.
Full-scale clipping is counted separately from arithmetic mismatch; attenuation
acceptance applies only to tones/broadband. Smoke explicitly skips convergence.

Matrix reports pin snapshots before a nonfunctional cleanup that explicitly
extended the TB rate operands to64bits, added LR/EPS fractional-format asserts,
and restored Verilator's strict fatal-warning default. Earlier matrix builds
retained four benign implicit-width-extension warnings. The final strict source
is separately checked by the unittest RTL integration and strict100-tap lint;
no matrix result is relabeled as having run on a different source snapshot.

No physical builds, gate-level/equivalence, existing DV runners, wrapper
throughput, or container execution were performed by this worker. Host
`fxpmath` was absent; neither this suite nor independent replay of the committed
32-tap vectors needs it.
