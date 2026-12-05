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
OpenROAD raised its effective placement-density target above the requested 0.60
when required by its minimum feasible density, without changing the 80%
core-utilization setting.

Result: routed and packaged, but rejected by the strict checker. Die area is
288,814.882225 um2 and final cell utilization is about 86%. DRC markers,
antenna violations, and fanout violations are zero; LVS matches. All TT/SS/FF
setup and hold checks pass, including SS setup +2.626610 ns and FF hold
+0.001777 ns. However, routed-SPEF analysis found 124 max-slew and 8
max-capacitance violations. The worst slew is 1.56 ns against a 1.49 ns limit
(about 4.7% over). `HARDWARE_CLEAN: NO`; this is retained as the seed-2 baseline.

### `runs/optimization-16k-80-s2-em10-20261204`

Changed one coherent electrical-repair factor: `SLEW_MARGIN=10` and
`CAP_MARGIN=10`. These direct estimated repairs to leave 10% headroom for final
routed-SPEF checks; they do not change library limits or suppress violations.
Seed, utilization, requested density, RTL, constraints, and tap counts remain
unchanged.

Result: routed and packaged, but still rejected. Violations decreased from 132
to 74 (68 slew and 6 capacitance), die area and all PVT timing passes were
retained, and DRC/LVS/antenna checks remained clean. Several remaining nets
were created or changed by post-repair antenna-diode insertion; the worst had
2.41 ns slew against a 1.50 ns limit. A read-only extracted-SPEF repair probe
then resized 24 instances, inserted no buffers, added 91 um2 of cell area, and
removed all 74 reported violations in memory. No database was overwritten.

### `runs/optimization-16k-80-s2-em10-xrepair-20261204`

Adds `chip/syn/campaign/post_detail_route_repair.tcl` as ORFS's
`POST_DETAIL_ROUTE_TCL`. The hook performs OpenRCX extraction, routed-RC
`repair_design` with the same 10% margins, incremental global routing, detailed
placement, and detailed routing. It rejects instance/net topology changes in
this first version. Final DRC, LVS, antenna, electrical, and PVT checks remain
authoritative.

Result: rejected on a hook integration error after the repair and placement
legalization succeeded. The routed-RC pass resized 24 instances and its
post-repair electrical report was empty; detailed placement converged to zero
violations. ORFS does not expose its enclosing stage's local `all_args` variable
to the hook, so the final reroute command could not be constructed. No final
layout was produced.

### `runs/optimization-16k-80-s2-em10-xrepair2-20261204`

Reconstructs detailed-route arguments directly from the documented ORFS
environment variables instead of reading `all_args`. All physical settings are
unchanged.

Result: electrical repair succeeded, but the candidate remains rejected. Final
routed-SPEF electrical violations are zero, DRC markers are zero, LVS matches,
and all PVT setup/hold checks pass. Die area is 288,814.882225 um2 and final
cell area is 236,414 um2. The repair reroute introduced 7 antenna violations;
`HARDWARE_CLEAN: NO`.

### Bounded electrical/antenna convergence probe

The hook now performs routed-RC electrical repair, antenna repair, and a second
routed-RC electrical pass. A separate probe confirmed that OpenRCX can extract
twice in one process. Saved-final-ODB probes were not representative of the
official pre-fill, in-process hook: one included fixed filler cells and the
pre-fill reload hit `DRT-1010` on existing non-orthogonal wires. The successful
official xrepair2 reroute did not have these reload artifacts. A fresh full
candidate is therefore required for meaningful integration validation.

### `runs/optimization-16k-80-s2-em10-converge-20261204`

Uses the bounded electrical/antenna convergence hook in the official
pre-fill, in-process detailed-route stage. All physical settings are unchanged.

Result: electrical and antenna checks both pass with zero violations, all PVT
checks pass, and LVS matches. The candidate is nevertheless rejected: final
KLayout reports 702 met3 minimum-area (`m3.6`) markers on tiny incremental-route
patches, and ODB has 1007 disconnected-net flags. The detailed router itself
reported zero DRVs. This is not a clean layout.

### `runs/optimization-16k-80-s2-em10-converge-cp-20261204`

Adds OpenROAD's `-clean_patches` option to every hook-driven detailed-route
pass, removing the residual patch wires before final DRC/connectivity checks.
No physical constraint or acceptance rule is changed.

Result: rejected with the same failure class: 713 met3 minimum-area markers and
891 disconnected-net flags despite zero electrical/antenna violations. Patch
cleanup does not address the post-custom-reroute antenna-ordering problem.

### `runs/optimization-16k-80-s2-em10-targeted-grt-20261205`

Replaces the post-DRT convergence hook with 24 guarded drive-strength swaps in
`POST_GLOBAL_ROUTE_TCL`. The swaps are derived from the routed-SPEF repair probe
and every expected source master is checked. Incremental global routing and
legalization happen before the normal detailed-route and antenna-repair stages.
A representative pre-DRT probe applied all 24 swaps and legalized to zero
violations without modifying the source ODB.

**Result: objective reached.** The complete flow finished and an independent
strict-checker invocation returned `HARDWARE_CLEAN: YES`. Electrical, antenna,
DRC, and disconnected-net violation counts are all zero; LVS matches. All PVT
setup/hold checks pass with zero violating endpoints.

| Measurement | Result |
| --- | ---: |
| Requested core utilization / placement density | 80% / 0.60 |
| Die area | 288,814.882225 um2 |
| Core area | 274,102.8864 um2 |
| Final standard-cell area | 236,444 um2 |
| Final standard-cell utilization | 86.26% |
| Disconnected-net flags | 0 |
| TT setup / hold slack | +21.720164 / +0.129501 ns |
| SS setup / hold slack | +2.424486 / +0.468759 ns |
| FF setup / hold slack | +28.775397 / +0.003659 ns |

The die is 12.25% smaller than the clean 70% candidate and 49.34% smaller than
the original 40% baseline. Final utilization exceeds the initial 80% setting
because CTS and physical repair add cells. FF hold remains positive but small;
this is measured-clean evidence, not physical signoff or a proven optimum. The
70% layout remains the fallback.

## Evidence policy

Use a new `runs/optimization-16k-80-*` directory for each candidate. Preserve
the clean 70% fallback and all rejected evidence. Commit only curated manifests,
acceptance/verdict files, canonical reports, and this campaign log; keep large
`work/` trees and layout databases local.
