# Measured-hardware-clean campaign

Scope: every rate/tap configuration in the 2 ms (`span2ms`) campaign that has a
physical implementation. `HARDWARE_CLEAN: YES` is a **measured-clean verdict,
not physical signoff**. The checker requires:

- zero electrical slew/capacitance/fanout violations in both `verify.tsv` and
  `verify-electrical.rpt`, with `electrical.status == passed`;
- zero antenna violations with `antenna.status == passed`;
- zero markers in the available-technology DRC database (FEOL coverage remains
  a separate blocked evidence item);
- exactly one positive verdict and no mismatch/error/convergence diagnostic in
  the canonical, hash-checked `reports/physical/raw/logs/6_lvs.log`;
- no measured `failed` check in `acceptance.json`, `verify.tsv`, or an available
  PVT report, including setup/hold failures; and
- matching acceptance/inventory SHA-256 hashes for every consumed canonical
  evidence file. Missing or contradictory evidence fails closed.

A `blocked` or `not-run` signoff adapter remains an evidence gap; it is not
reported as a pass. `physical_signoff` and `check_acceptance.py` therefore stay
fail-closed even when the narrower measured-clean verdict is `YES`.

## Baseline and clean-build verdicts

These rows were re-evaluated with the strict checker on 2026-12-04. Later
area-optimization results are indexed in `runs/optimization-leaderboard.md`.

| Configuration | Run | Measured result | Hardware-clean |
| --- | --- | --- | --- |
| 16 kHz / 32+32 | `runs/rate-16k/initial` | 0 electrical DRVs | yes |
| 20 kHz / 40+40 initial | `runs/piserver-rate-20k` | 17 electrical DRVs | **no** |
| 20 kHz / 40+40 clean50 | `runs/piserver-rate-20k-clean50` | 0 electrical DRVs; FF hold −0.021294 ns / 1 endpoint | **no** |
| 25 kHz / 50+50 initial | `runs/rate-25k/initial` | 0 electrical DRVs | yes |
| 25 kHz / 50+50 area candidate | `runs/piserver-rate-25k` | 3 electrical DRVs | **no** |
| 25 kHz / 50+50 clean45 | `runs/piserver-rate-25k-clean45` | no measured failed check | yes |
| 30 kHz / 60+60 initial | `runs/rate-30k/initial` | 2 electrical DRVs | **no** |
| 30 kHz / 60+60 area candidate | `runs/piserver-rate-30k` | no measured failed check | yes |
| 35 kHz / 70+70 initial | `runs/piserver-rate-35k` | 18 electrical DRVs | **no** |
| 35 kHz / 70+70 clean50 | `runs/piserver-rate-35k-clean50` | 9 electrical DRVs | **no** |
| 40 kHz / 80+80 initial | `runs/piserver-rate-40k` | 7 electrical DRVs | **no** |
| 40 kHz / 80+80 clean50 | `runs/piserver-rate-40k-clean50` | no measured failed check | yes |

## Floorplan findings

The 50%-utilization 30 kHz candidate removed its two electrical violations and
reduced die area by about 20%. The initial and candidate runs used different
container images, so this is not a controlled same-toolchain attribution to
utilization alone. The 25 kHz 50% candidate introduced three violations where
its 40% baseline had none; utilization must be swept per configuration.

The first 20 kHz 50% candidate removed its electrical violations but exposed an
FF hold failure on the SPI synchronizer path. It is not a valid clean baseline.
Later optimization candidates are compared only after the same strict verdict.

## Execution and recovery

`scripts/orchestrate_clean_candidate.sh RATE UTIL DENSITY RUN_DIR` runs
`final → drc → lvs → verify → PVT(tt/ss/ff) → generate_abstract → package →
acceptance gate → HARDWARE_VERDICT.txt`. It forwards the same utilization and
density to every `pd_campaign.py --resume` invocation.

`scripts/resume_clean_candidate.sh` uses the same arguments when `final` was run
separately. Both drivers normalize the run path beneath `runs/`, hold a per-run
`flock`, use 2 CPUs / 6 GiB and exact image
`8f6b11316e9a5bda65fea46e7631454f1f3a3f6806204639e04de1ccb95682ad`, and return
the hardware checker's nonzero status for a dirty or invalid verdict.

An interrupted package can still require manual recovery because
`physical_reports.py` preserves existing package paths instead of overwriting
them. Do not delete a partial package unless its replacement evidence has been
reviewed and retained.

## Separate evidence blockers and coverage limits

- FEOL DRC: the exact pinned image `ce7719db…` is absent; only an incomplete
  BEOL/off-grid deck is available for these candidates.
- LVS/timing/PVT signoff adapters remain blocked on immutable execution binding,
  unannotated drivers, and unproven loaded-liberty identity. Positive diagnostic
  slack with a blocked adapter is not signoff.
- Full-feedback SPI throughput fails at 20–40 kHz (256/256 deadline misses).
  A new streaming interface is out of scope without explicit approval.
- The 100-tap gate simulation and several other tap-count gate campaigns remain
  unrun. Functional checks are not integrated into these physical acceptances.

See `chip/doc/optimization_campaign.md` for the area-search objective and
`runs/optimization-leaderboard.md` for the best strictly measured-clean point
found per rate. Neither document claims an optimum or tapeout readiness.
