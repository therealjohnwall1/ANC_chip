# Final selection — 16 kHz ANC configuration

Date: 2026-12-08. Decision: the campaign's final, selected physical
configuration is the **16 kHz / 32-tap measured-clean candidate**. All other
sample rates remain in this repository as separate, exploratory configurations —
their configs, hooks, code and evidence are retained, not deleted.

## Selected configuration

| Field | Value |
| --- | --- |
| Run | `runs/optimization-16k-805-s2-nohook-20261207` |
| Top / platform | `tt_um_anchor` / Sky130 HD |
| Sample rate | 16 kHz, `span2ms` tap policy |
| Taps (W, S_hat) | 32 / 32 |
| Clock | 25 MHz / 40 ns SDC |
| Core utilization / density / seed | 80.5% / 0.60 / 2 |
| Core area | 271,719.35 µm² |
| Die area | **287,060.21 µm²** (30,911 instances) |
| Baseline die area | 570,092.95 µm² |
| Reduction vs baseline | **49.65%** |
| Verdict | `HARDWARE_CLEAN: YES` |
| Provenance commit | `e8b7bca119aea0cbb912eaba131379a23f537c3d` |

Evidence bound in Git for this run: `HARDWARE_VERDICT.txt`, `acceptance.json`,
`manifest.json`, `orchestration.log`, `inputs/`, and
`reports/physical/raw/{logs,reports}` (LVS log, DRC lyrdb, electrical report,
PVT TT/SS/FF, verify.tsv, inventory, summary).

## Why 16 kHz

- Smallest die of every rate explored: 287,060 µm², roughly 0.36–0.37× the
  35 kHz and 40 kHz bests.
- It is the **only** rate with a validated real-time full-SPI path. Full SPI
  feedback misses deadlines at 20 kHz and above (256/256 deadline misses, zero
  arithmetic errors) — an interface limitation, documented and deliberately
  not worked around by relaxing checks.
- It reached 80.5% utilization **without** the targeted repair hook, so it does
  not depend on a per-run ECO list to stay clean.

## Scope of the claim (read before reuse)

`HARDWARE_CLEAN: YES` is a **measured-clean** result, not tapeout signoff.
`acceptance.json` records `status: partial` and
`physical_signoff: not-established`. Still open:

- FEOL DRC unverified (available deck is BEOL/off-grid only; the pinned-image
  FEOL experiment is blocked).
- LVS binding blocked (match log exists, immutable execution binding does not).
- Extracted-timing and PVT library identity unproven.
- Routed-connectivity, unconstrained-paths and functional adapters not-run.
- No acoustic/analog validation of any kind: no microphone, speaker, converter
  or duct measurements exist. Cancellation quality in dB is currently a Python
  model claim only.

No shuttle tile envelope has been selected, so this die area is not a tile
count and not a price.

## Other sample rates — retained, separate, not selected

Their configs, per-run repair hooks (`chip/syn/campaign/post_global_route_repair_*.tcl`),
scripts and curated evidence stay in `main` so the explored range is auditable.
Best measured-clean points at the time of this decision:

| Rate | Best run | Util / density | Die µm² | Reduction |
| --- | --- | --- | ---: | ---: |
| 20 kHz | `optimization-20k-795-hook-v5-20261207` | 79.5% / 0.65 | 359,784 | 49.1% |
| 25 kHz | `optimization-25k-679-20261208` | 67.9% / 0.65 | 446,825 | 40.6% |
| 30 kHz | `optimization-30k-7775-20261208` | 77.75% / 0.60 | 411,933 | 48.0% |
| 35 kHz | `optimization-35k-69-d70-20261208` | 69% / 0.70 | 660,961 | 41.6% |
| 40 kHz | `optimization-40k-605-d70-hook-20261208` | 60.5% / 0.70 | 773,089 | 33.5% |
| 45 / 50 kHz | no clean best | — | — | — |

Areas are from each run's packaged `acceptance.json`
(`geometry.die_area_um2`). Per campaign policy, large `work/` trees, ODB/LVS
databases and layouts remain local and are intentionally not committed.

## Campaign state at this decision

- Optimization sweep stopped by user direction on 2026-12-08; all agents, the
  detached batch loop and the `anc-migration` tmux session were terminated.
- Campaign expiry was 2026-12-09 11:50 UTC; no candidates were started after
  the stop.
- The 16 kHz quality-measurement track (dB attenuation on real RTL/routed
  netlists) exists as code on branch
  `feature/anc-quality-16k-baseline` (worktree
  `/home/mechanism/projects/ANC_chip-quality`). No simulations were executed:
  the EDA slot was never free. That branch is **not** part of this selection.
