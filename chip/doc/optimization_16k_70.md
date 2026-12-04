# 16 kHz / 70% core-utilization optimization

Branch: `optimize/16k-70-utilization`

## Objective and invariants

Produce the smallest practical 16 kHz `span2ms` implementation with an initial
`CORE_UTILIZATION` of 70% while retaining `PLACE_DENSITY=0.60`, the full
`tt_um_anchor` wrapper, 32/32 W/S_hat taps, the 25 MHz / 40 ns constraints, and
all existing arithmetic and interface behavior.

A candidate reaches the objective only when the complete orchestrated flow
finishes and the strict `scripts/check_hardware_clean.py` checker reports
`HARDWARE_CLEAN: YES`. This remains a measured-clean result, not physical
signoff: the existing FEOL DRC, LVS binding, parasitic/PVT coverage, and
functional-evidence limitations still apply.

## Starting evidence

| Candidate | Requested util / density | Die area (um2) | Strict result |
| --- | --- | ---: | --- |
| `runs/optimization-16k-55-20261204c` | 55% / 0.60 | 416,896.205625 | clean |
| `runs/optimization-16k-50-20261204b` | 50% / 0.60 | 457,787.56 | FF hold failure |

The 55% candidate is retained unchanged as the fallback. Its final standard-cell
area is larger than the synthesis area because placement, CTS, and timing/DRV
repair add cells; therefore 70% is the requested floorplan utilization, not a
promise that final cell utilization will be exactly 70%.

## Experiment log

### `runs/optimization-16k-70-20261204`

The first invocation was interrupted by the user before the EDA flow began.
The incomplete directory is retained locally and is not a candidate result.

### `runs/optimization-16k-70-20261204a`

Command:

```sh
bash scripts/orchestrate_clean_candidate.sh \
  16000 70 0.6 runs/optimization-16k-70-20261204a
```

Synthesis and floorplanning completed. OpenROAD reported a 312,925.120 um2 core
and a 0.75 minimum feasible placement density after the initial setup repair.
Its density lower-bound logic consequently overrides the requested 0.60
placement target; this is required for legal placement and does not change the
70% core-utilization setting.

The first detailed-route invocation saturated its two-CPU quota (about 197% CPU)
while using only about 1.5 GiB of its 6 GiB memory allowance. At the user's
request it was paused and the execution infrastructure was changed to a shared
resource queue. The unfinished route was relaunched because its existing
OpenROAD process was started with `-threads 2`; the completed stages were reused.
The resumed flow and all subsequent DRC/LVS/verification/package stages passed.

**Result: objective reached.** The strict checker independently returned
`HARDWARE_CLEAN: YES` with zero electrical and antenna violations, zero DRC
markers, and a canonical LVS match.

| Measurement | Result |
| --- | ---: |
| Requested core utilization / placement density | 70% / 0.60 |
| Die area | 329,120.2161 um2 |
| Core area | 312,925.120 um2 |
| Final standard-cell area | 236,886 um2 |
| Final standard-cell utilization | 75.70% |
| TT setup / hold slack | +22.481026 / +0.157209 ns |
| SS setup / hold slack | +3.755332 / +0.244978 ns |
| FF setup / hold slack | +28.227789 / +0.023763 ns |

The die is 21.05% smaller than the previous clean 55% candidate and 42.27%
smaller than the original 40% baseline. Final utilization exceeds the initial
70% setting because CTS and physical repair add cells. The FF hold margin is
positive but small; it must not be described as signoff margin.

## Validation

`python3 -m pytest scripts -q` completed with 72 passed before and after the
queue change. Both shell drivers and `containers/run.sh` pass `bash -n`. A
default container probe reported `NUM_CORES=16`, `cpu.max=max`, and
`memory.max=max`. No RTL, constraints, tap counts, or acceptance rules have been
changed.

## Reproduction and evidence policy

Use a new `runs/optimization-16k-70-*` directory for each candidate. Do not
overwrite the clean 55% fallback or rejected evidence. Commit only curated
manifests, acceptance/verdict files, canonical reports, and this campaign log;
keep large `work/` trees and layout databases local.
