# 16 kHz / 80% core-utilization optimization

Branch: `optimize/16k-80-utilization`

## Objective and invariants

Implement the 16 kHz `span2ms` configuration with an initial
`CORE_UTILIZATION` of 80% while retaining `PLACE_DENSITY=0.60`, the full
`tt_um_anchor` wrapper, 32/32 W/S_hat taps, the 25 MHz / 40 ns constraints, and
all existing arithmetic and interface behavior.

A candidate reaches the objective only when the complete orchestrated flow
finishes and the strict `scripts/check_hardware_clean.py` checker reports
`HARDWARE_CLEAN: YES`. A completed make target is not sufficient. This remains
a measured-clean result, not physical signoff: existing FEOL DRC, LVS binding,
parasitic/PVT coverage, and functional-evidence limitations still apply.

## Clean fallback

`runs/optimization-16k-70-20261204a` is retained unchanged as the known-clean
fallback:

| Measurement | 70% result |
| --- | ---: |
| Requested core utilization / placement density | 70% / 0.60 |
| Die area | 329,120.2161 um2 |
| Core area | 312,925.120 um2 |
| Final standard-cell area | 236,886 um2 |
| Final standard-cell utilization | 75.70% |
| Strict verdict | `HARDWARE_CLEAN: YES` |
| SS setup / hold slack | +3.755332 / +0.244978 ns |
| FF setup / hold slack | +28.227789 / +0.023763 ns |

The small positive FF hold margin makes hold closure a specific risk at 80%.
Placement congestion, routing DRC, and extracted electrical violations are also
expected risks. No timing, electrical, or acceptance check may be relaxed.

## Experiment log

### `runs/optimization-16k-80-20261204`

Command:

```sh
bash scripts/orchestrate_clean_candidate.sh \
  16000 80 0.6 runs/optimization-16k-80-20261204
```

Result: rejected before detailed routing. Global placement reached 82%
utilization and CTS increased it to 86%. Global routing then failed with
`GRT-0116`: 23 total congestion overflows, concentrated on met2 and met4. No
final layout or clean verdict was produced. The candidate is retained locally
as the default-placement-seed comparison.

### `runs/optimization-16k-80-s2-20261204`

Changed one coherent factor: `GPL_RANDOM_SEED=2` in the captured input config.
Utilization, requested density, RTL, constraints, and tap counts are unchanged.
The candidate is running with the repository EDA queue and shared host
resources. OpenROAD may raise its effective placement-density target above the
requested 0.60 when required by its minimum feasible density. That lower-bound
adjustment is recorded in the flow log and does not change the 80%
core-utilization setting.

## Evidence policy

Use a new `runs/optimization-16k-80-*` directory for each candidate. Preserve
the clean 70% fallback and all rejected evidence. Commit only curated manifests,
acceptance/verdict files, canonical reports, and this campaign log; keep large
`work/` trees and layout databases local.
