# 16 kHz bound replay: verification review and remaining evidence tasks

This file records a review of the provenance-bound 16 kHz SPI replay in
`bound-16k-replay/`. It is evidence status, not an acceptance or signoff
decision. Scope remains digital simulation only.

## What was reviewed and re-verified (host, no new simulation)

Commands run from the repository root on `raspberrypi-desktop` (HEAD
`4dd4db2f7a4ece1e6bf78761f35cd855d8610680`):

```sh
python3 -m unittest scripts.test_functional_evidence -v
python3 -m unittest discover -s chip/dv/spi_campaign -p 'test_*.py' -v
python3 - <<'PY'
from pathlib import Path
from scripts import functional_evidence as fe
m = Path("runs/rate-16k/initial/manifest.json")
r = Path("runs/spi-throughput/bound-16k-replay/results.json")
print(fe.import_spi(m, fe.sha(m), r, fe.sha(r)))
PY
```

Results:

* `scripts.test_functional_evidence`: 14/14 pass. `chip.dv.spi_campaign`: 2/2
  pass. The tests remain fail-closed fixtures; the three-sample replay in the
  unit test is not coverage evidence.
* `import_spi(..., check="spi_throughput")` on the **actual 256-sample** bound
  replay returns `status=passed`, `method=spi_campaign_trace_replay_v1`,
  `rate_hz=16000`, `taps=32`, `seed=7`, `samples=256`, with the eight-item
  evidence list (five per-rate artifacts, manifest, report, build log).
* Locally computed digests match the values recorded in
  `bound-16k-replay/README.md`: manifest
  `8a55519bd31bdb03e8377833ecb96ddad54df3a46ac1947287270663aa99626c`, report
  `d4f66f5b341d1bacc5a82f2755b2bdc0331365c1d039ea14b6850330067be2a7`,
  build log `4b05eff4e81b181e667c60ebcfa5aade0f6b136e032788e383995bc407d673a5`.
* `trace.csv` has 256 data rows; 0 arithmetic errors, 0 deadline misses,
  max latency 1300 cycles against a 1562-cycle minimum slot (shortest slot;
  consecutive-floor slots alternate 1562/1563 at 16 kHz). The 576-cycle
  protocol minimum (6 mandatory frames x 96 core cycles) and 25 MHz /
  `clk/4` SCLK configuration are reported and checked.
* All 14 report source checksums (10 physical RTL files, `dv_globals.sv`,
  `run.py`, `spi_campaign_tb.sv`, `reference.py`) match the current checkout,
  and the physical RTL hashes match `runs/rate-16k/initial/manifest.json`
  `input_sha256`. The `span2ms` 2 ms filter span is preserved (32/32 taps at
  16 kHz); no tap or protocol changes were made.

### Caveats that must stay attached to this result

1. The replay passes, but it is **one rate, one tap configuration, one seed and
   one 256-sample trace**. `functional_evidence.md` requires the caller to
   enforce its own coverage and minimum-sample policy; the importer does not.
   This is not golden regression, RTL DV, broad stress, gate/equivalence,
   synthesis, physical signoff or silicon operation.
2. The manifest/report digests above were **calculated locally and recorded in
   the run README**, not supplied by an independently frozen inventory. They
   are integrity checks against what was supplied, not authenticity or proof
   that a simulator ran. A self-reported digest cannot satisfy the
   trust-boundary requirement on its own.
3. Provenance labels differ: the replay report records
   `source.commit=50bfe45...`, the physical manifest records
   `provenance.commit=7753cc2...`, and the current checkout is at `4dd4db2...`.
   Content hashes agree, so the binding is by hash, not by commit label. The
   report's `source.git_status` is
   `unavailable: Command '['git', 'status', '--short']' returned non-zero exit status 128`,
   so there is no clean-worktree attestation from that run. Do not claim a
   single-commit capture that was not made.
4. Instrumentation accounting differs by one frame per sample by construction:
   the CSV `spi_frames` column is sampled before the trailing `CMD(CLEAR_FLAGS)`
   write (`spi_campaign_tb.sv:255`), so it totals 13 frames/sample, while the
   `SPI_CAMPAIGN_DONE` line counts that trailing frame and prints 14.00. Both
   are consistent with their definitions; `results.json` uses the trace-based
   value. The importer only requires `spi_frames >= 6`, so this is a reporting
   nuance, not a throughput failure.
5. No new streaming interface, frame reduction, polling removal, bypass path
   or tap-policy relaxation was implemented. See the rate limitations below.

## Concrete remaining evidence tasks

Each task needs fresh, fully captured artifacts and a typed adapter; existing
helpers are diagnostics only.

1. **Independently frozen digests.** Publish the manifest/report/artifact
   SHA-256 set in an inventory outside the run (not the run's own README), then
   re-run `import_spi` using only those digests. Done when `status=passed` is
   obtained from digests that did not originate in the report being checked.
2. **Single-commit provenance.** Re-run the 16 kHz replay in the pinned
   container at one declared commit with a captured clean `git status --short`,
   or explicitly record a waiver stating that content hashes (not commit
   labels or worktree status) are the binding. Done when report, manifest and
   inventory agree on the commit/status story without retroactive claims.
3. **Full campaign at current frozen sources.** Re-capture authoritative
   `results.json`, per-rate logs, traces and build logs (256 samples, seed 7,
   all eight rates) from the same frozen source inventory as task 1/2. Keep the
   16 kHz pass and the measured 20-40 kHz failures / 45-50 kHz unsupported
   verdicts exactly as observed; ELIGIBLE is not SUPPORTED.
4. **Golden regression adapter.** No adapter exists; the historical golden
   gate JSON is a blocked diagnostic (false PASS, fatal-after-PASS, skipped
   simulations). Need a fresh golden run bound to the frozen source hashes and
   an adapter that reconstructs stimulus, verdict and artifacts.
5. **RTL DV adapter.** Need fresh RTL simulation evidence with per-sample
   traces and a typed adapter; compact host reports and unbound logs are not
   sufficient. The 3-sample importer fixture is not acceptance coverage.
6. **Broad multi-scenario stress adapter.** `inspect_host_stress` correctly
   returns `blocked`: `anchor_top` parallel-port stress is a datapath result,
   not full-wrapper throughput, and its original logs/config binding are
   unavailable. Need full-SPI multi-seed/multi-scenario coverage with captured
   configuration and artifacts, plus a caller-enforced coverage policy.
7. **Gate/equivalence and physical adapters.** Historical gate reports are
   blocked; `check_acceptance.py` still reports "no supported complete-signoff
   evidence adapter" for every required check. Need clean gate reruns and
   adapters that bind gate/STA/physical artifacts to the current frozen RTL.
   FPGA results in `runs/fpga-dv/` are Verilator testbenches, not board runs.
   No physical signoff may be inferred from this SPI simulation.

## Rate limitations (unchanged, from `README.md`)

| Rate | Taps | Verdict | Why |
| --- | --- | --- | --- |
| 16 kHz | 32/32 | pass (simulation only) | 1300 cycles < 1562-cycle slot |
| 20-40 kHz | 40-80 | fail: throughput | 0 arithmetic errors, but 256/256 deadline misses at 1300-1400 cycles vs 1250/1000/833/714/625 |
| 45-50 kHz | 90/100 | unsupported | 576-cycle hard protocol minimum exceeds the 555/500-cycle slot; not run |

20-50 kHz have measured or protocol failures. Fixing them would require a
different streaming interface and/or reduced polling, which is **out of scope
without user approval**. The 2 ms `span2ms` filter spans (32/40/50/60/70/80/90/100
taps) must be preserved in any future work; do not relabel observation-only
X/E bandwidth as full closed-loop support.
