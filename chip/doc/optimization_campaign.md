# ANC 5-day optimization objective (Dec 4 11:50Z → Dec 9 11:50Z)

## Objective

Minimize the physical area of every `span2ms` ANC configuration **as much as
possible**, while keeping every measured-clean guarantee from the clean-build
campaign. Tie-break on the worst diagnostic setup/hold slack without treating
blocked timing adapters as signoff. "Best" means the smallest clean point among
the candidates explored so far, not a proven optimum.

## Hard invariants (never relaxed)

- Clock 25 MHz / 40 ns SDC, `span2ms` taps (32/40/50/60/70/80/90/100 for
  16/20/25/30/35/40/45/50 kHz), full `tt_um_anchor` wrapper and all interfaces.
- No precision, rounding, saturation, window alignment, reset, SPI/MMIO, or
  coefficient-storage changes.
- No stream-interface change; 20–40 kHz SPI throughput failures remain a
  documented, separately-owned limitation.
- `check_hardware_clean.py` must report `HARDWARE_CLEAN: YES`: explicit zero
  electrical/antenna/DRC counts, one valid canonical LVS match, matching
  evidence hashes, and no measured failure in acceptance, base verification,
  or available PVT reports. Blocked adapters remain unresolved evidence.
- No signoff claim: FEOL DRC, bound LVS, extracted timing coverage, PVT library
  identity, and functional adapters remain open evidence gaps.

## Search space

Per configuration, sweep `CORE_UTILIZATION` and `PLACE_DENSITY` with
`scripts/pd_campaign.py` (one coherent floorplan factor per candidate). Proven
best clean points so far:

| Rate | Best clean floorplan | Packaged die area (µm²) |
| ---: | --- | ---: |
| 16 kHz | 80.5% / 0.60 | 287,060.21 |
| 20 kHz | 79.5% / 0.65 | 359,784.03 |
| 25 kHz | 67.9% / 0.65 | 446,825.40 |
| 30 kHz | 77.5% / 0.60 | 413,236.84 |
| 35 kHz | 68.5% / 0.70 | 665,709.13 |
| 40 kHz | 60.5% / 0.70 | 773,089.36 |

Rejected points are retained as evidence. In addition to electrical regressions,
these include measured timing failures: 16 kHz 50% failed FF hold; 20 kHz 50%
failed FF hold and 59% / 0.60 failed SS hold; 35 kHz 57% failed SS setup and FF
hold; and several 40 kHz points failed both electrical and PVT checks. See the
leaderboard for exact rejection reasons.

## Execution rules

- Every EDA invocation is containerized with the exact inspected image
  `8f6b11316e9a…`, offline (`--network=none`). Earlier candidates used
  `ANC_CPUS=2`, `ANC_MEMORY=6g`. Subsequent candidates use the repository EDA
  queue with `ANC_CPUS=auto`, `ANC_MEMORY=0` by default: one invocation at a
  time, sharing the host CPU/memory pool. The orchestration log records the
  resource policy for each candidate.
- Use `scripts/orchestrate_clean_candidate.sh RATE UTIL DENSITY RUN_DIR
  [POST_GLOBAL_ROUTE_TCL] [PLACE_SEED]` for a new candidate; it runs
  `final → drc → lvs → verify → PVT → abstract → package → gate →
  HARDWARE_VERDICT.txt`. If `final` was run separately, use
  `scripts/resume_clean_candidate.sh` with the **same** utilization/density and
  hook/seed arguments so `pd_campaign.py` resume checks pass. Targeted hooks are
  read-only derived swap lists under `chip/syn/campaign/`, applied after global
  route so the normal detailed route and antenna repair still run.
- New unique run directories under `runs/optimization-<rate>-<util>-<timestamp>`;
  never overwrite a clean baseline or a retained candidate.
- Compare candidates only from the same packaged `acceptance.json` metrics;
  keep a per-rate leaderboard in `runs/optimization-leaderboard.md`.
- Do not reset, clean, delete, or overwrite another agent's evidence. Commit
  only curated reports with user approval; keep large `work/` trees out of Git.
- Stop starting new candidates at the 5-day expiry; write a final report with
  the best clean candidate per rate and the explored range.

Execution snapshot: the optimization agent reached its provider usage limit on
2026-12-04. No EDA jobs were active at 18:08 UTC; the objective and expiry do
not themselves schedule background work. Resume requires an explicit session.

## Reporting

Every progress request shows the per-rate table: old DRVs, best clean util,
die area, current experimental point, and clean/not-clean status.
