# ANC optimization leaderboard

Objective: minimize die area for each `span2ms` configuration while keeping
`HARDWARE_CLEAN: YES`. This means explicit zero electrical/antenna/DRC counts,
one valid canonical LVS match, matching evidence hashes, and **no measured
failure in acceptance, base verification, or available PVT reports**. It does
not mean signoff-clean: blocked FEOL DRC, LVS binding, extracted-timing/PVT
coverage, and functional adapters remain unresolved.

Started 2026-12-04T11:50:26Z; nominal expiry 2026-12-09T11:50:26Z. Work resumed
2026-12-05 after a provider usage-limit pause. EDA jobs are serialized through
the repository queue (`containers/run.sh`). Current experiment: every rate has
advanced. Clean bests are 16k 80.5% (287,060), 20k 79.5% (359,784), 25k 67.9%
(446,825), 30k 77.75% (411,933), 35k 69% (660,961), and 40k 60.5% (773,089) µm².
The 30k 77.75% candidate is clean (SS setup +1.95, FF hold +0.0044); the
superseded six-swap 30k 77% v3 rebuild landed at 415,870 µm² with only 2
residual violations. 35k 69% is clean (SS setup +0.42, FF hold +0.011), so
69.5% is the next step and SS setup is nearly exhausted. 20k 79.75% passed
DRC/LVS/antenna and all PVT corners (SS setup +4.15, FF hold +0.0047) but
carried 154 electrical violations; the probe-confirmed six-swap repair failed
in rebuild because the guarded flop name resolves differently at 5_1_grt, so
the hook needs an escaped-name form. 25k 67.9% is clean with FF hold +0.0013 ns,
so 68% remains the PVT-hold wall. 40k 60.5% is clean with SS hold +0.0019 ns;
60.75% missed with 18 electrical violations on three drivers plus antenna
diodes. 16k 80.75% failed in global-route marker writing and 81% was rejected
at a 1,182-violation DRT wall.
Plan: `chip/doc/optimization_campaign.md`.

The table was revalidated with the strict checker on 2026-12-04. "Best" means
the smallest measured-clean candidate explored so far, not a proven optimum.

| Rate | Taps | Best clean run | Util / density | Die area (µm²) | Baseline die (µm²) | Reduction |
| ---: | ---: | --- | --- | ---: | ---: | ---: |
| 16 kHz | 32/32 | `runs/optimization-16k-805-s2-nohook-20261207` | 80.5% / 0.60 | 287,060.21 | 570,092.95 | 49.6% |
| 20 kHz | 40/40 | `runs/optimization-20k-795-hook-v5-20261207` | 79.5% / 0.65 | 359,784.03 | 706,776.49 | 49.1% |
| 25 kHz | 50/50 | `runs/optimization-25k-679-20261208` | 67.9% / 0.65 | 446,825.40 | 752,174.60 | 40.6% |
| 30 kHz | 60/60 | `runs/optimization-30k-7775-20261208` | 77.75% / 0.60 | 411,932.91 | 792,251.31 | 48.0% |
| 35 kHz | 70/70 | `runs/optimization-35k-69-d70-20261208` | 69% / 0.70 | 660,960.87 | 1,132,138.56 | 41.6% |
| 40 kHz | 80/80 | `runs/optimization-40k-605-d70-hook-20261208` | 60.5% / 0.70 | 773,089.36 | 1,163,345.60 | 33.5% |

The 10% electrical margins cleared all five previously dirty points at their
next utilization step, producing new clean bests for 20/25/30/35/40 kHz. Those
candidates were rebuilt at the same utilization with default placement.

The third utilization probe pushed 20 kHz to 68% and 25 kHz to 58% clean. Six
higher points missed only electrical limits (30 kHz 62%: one capacitance;
40 kHz 54%: two slew + one capacitance; 40 kHz 55% and 35 kHz 60% at density
0.70: five to seven slew/capacitance). In-memory probes confirmed that a single
guarded drive-strength swap per point clears the 30 kHz 62% and 40 kHz 54%
violations; both repaired rebuilds came back clean, and 20 kHz 70%, 25 kHz 60%,
and 30 kHz 64% also landed clean. The density-0.70 hold attempts passed FF hold;
the 40 kHz 55% repair is clean, while the 35 kHz 60% repair rebuilt with four
residual violations at a different driver. The three-swap 35 kHz 60% rebuild is
clean, as are 40 kHz 56% and 20 kHz 74% / 25 kHz 64%. A 16 kHz 85% seed-2
attempt failed CTS placement legality at both density 0.60 and 0.55, with the
identical eight overlaps; seed 1 at 85% also failed, with 18 padding violations
and a different overlap set. Placement density is not the lever there, so
utilization is being bisected. The 30 kHz 68% single-swap repair is clean, as
is 25 kHz 66%; 20 kHz 76% and 40 kHz 57% missed by one and four electrical
violations respectively and are staged for single-driver repairs.

Density-0.65 ties with the same die area are not treated as additional area
wins, but they break ties on hold slack. Selected density-0.65 runs: 20 kHz
(density-0.60 counterpart has a measured SS hold failure), 25 kHz (hold
+0.163 vs +0.126 ns), and 40 kHz (hold +0.145 vs +0.136 ns). The 30 kHz
density-0.60 run is retained because its hold is better (+0.134 vs +0.124 ns).
Placement is deterministic per (rate, utilization): a seed-1 retry at 25 kHz
68% produced the same `6_final.odb` checksum as the default seed, so seeds are
not a lever for recovering points that fail after legalization.

## Rejected candidates (retained, not deleted)

| Run | Floorplan | Rejection reason |
| --- | --- | --- |
| `runs/optimization-16k-50-20261204b` | 50% / 0.60 | FF hold −0.001424 ns / 1 endpoint |
| `runs/optimization-16k-80-s2-20261204` | 80% / 0.60, seed 2 | 124 slew + 8 capacitance violations; timing/DRC/LVS otherwise measured clean |
| `runs/optimization-16k-80-s2-em10-20261204` | 80% / 0.60, seed 2, 10% electrical margins | 68 slew + 6 capacitance violations; timing/DRC/LVS otherwise measured clean |
| `runs/optimization-16k-80-s2-em10-xrepair2-20261204` | 80% / 0.60, seed 2, extracted-RC repair | 7 antenna violations; electrical/timing/DRC/LVS otherwise measured clean |
| `runs/optimization-16k-80-s2-em10-xrepair-20261204` | 80% / 0.60, seed 2, post-route repair v1 | no layout: ORFS hook could not read enclosing `all_args`; repair and legalization had succeeded |
| `runs/optimization-16k-80-s2-em10-xrepair2-20261204` | 80% / 0.60, seed 2, post-route repair v2 | 7 antenna violations introduced by the post-DRT reroute; electrical 0, DRC 0, LVS match, PVT pass (die 288,815 µm²) |
| `runs/optimization-16k-80-s2-em10-converge-20261204` | 80% / 0.60, seed 2, electrical+antenna convergence | 702 met3 minimum-area markers and 1007 disconnected-net flags; electrical/antenna 0 (die 288,815 µm²) |
| `runs/optimization-16k-80-s2-em10-converge-cp-20261204` | 80% / 0.60, seed 2, convergence + clean patches | 713 met3 minimum-area markers and 891 disconnected-net flags; electrical/antenna 0 (die 288,815 µm²) |
| `runs/piserver-rate-20k-clean50` | 50% / 0.60 | FF hold −0.021294 ns / 1 endpoint |
| `runs/optimization-20k-59-20261204c` | 59% / 0.60 | SS hold −0.073071 ns / 1 endpoint |
| `runs/piserver-rate-25k` | 50% / 0.60 | 3 slew/cap violations |
| `runs/optimization-30k-55-20261204` | 55% / 0.60 | 3 slew/cap violations (smaller but not clean) |
| `runs/optimization-30k-53-20261204c` | 53% / 0.60 | 5 slew/cap violations (smaller but not clean) |
| `runs/piserver-rate-35k-clean50` | 50% / 0.60 | 9 slew/cap violations |
| `runs/piserver-rate-35k-clean55` | 55% / 0.60 | 1 slew + 1 capacitance violation |
| `runs/optimization-35k-56-20261204` | 56% / 0.60 | 2 slew/cap violations |
| `runs/piserver-rate-35k-clean57` | 57% / 0.60 | SS setup −1.525443 ns / 15 endpoints; FF hold −0.004663 ns / 2 endpoints |
| `runs/optimization-35k-58-d65-20261204d` | 58% / 0.65 | 3 slew/cap violations |
| `runs/optimization-35k-59-20261204c` | 59% / 0.60 | 21 slew/cap violations (smaller but not clean) |
| `runs/piserver-rate-35k-clean60` | 60% / 0.60 | 18 electrical violations and SS setup −0.222464 ns / 13 endpoints |
| `runs/optimization-40k-51-20261204c` | 51% / 0.60 | 10 slew/cap violations and FF hold −0.001022 ns / 1 endpoint |
| `runs/optimization-40k-52-20261204b` | 52% / 0.60 | 3 slew/cap violations |
| `runs/optimization-40k-55-20261204` | 55% / 0.60 | 3 slew/cap violations and SS hold −0.088555 ns / 2 endpoints |
| `runs/optimization-40k-55-repair-20261205` | 55% / 0.65 | FF hold −0.000646 ns / 1 endpoint; electrical/antenna/DRC clean (die 849,319 µm²) |
| `runs/optimization-35k-60-repair-20261205` | 60% / 0.65 | FF hold −0.009108 ns / 2 endpoints; electrical/antenna/DRC clean (die 758,589 µm²) |
| `runs/optimization-30k-62-repair-20261205` | 62% / 0.60 | 1 capacitance violation; antenna/DRC/LVS/timing clean (die 514,512 µm²) |
| `runs/optimization-40k-54-repair-20261205` | 54% / 0.65 | 2 slew + 1 capacitance violation; antenna/DRC/LVS/timing clean (die 864,844 µm²) |
| `runs/optimization-40k-55-d70-20261205` | 55% / 0.70 | 5 slew + 2 capacitance violations; antenna/DRC/LVS clean, FF/SS/TT hold pass (die 849,319 µm²) |
| `runs/optimization-35k-60-d70-20261205` | 60% / 0.70 | 3 slew + 2 capacitance violations; antenna/DRC/LVS clean, FF/SS/TT hold pass (die 758,589 µm²) |
| `runs/optimization-16k-85-s2-20261205` | 85% / 0.60, seed 2 | CTS detailed placement failed (DPL-0033: 16 violations, 8 overlaps); no layout |
| `runs/optimization-16k-85-s2-d55-20261205` | 85% / 0.55, seed 2 | Same CTS placement failure as the density-0.60 attempt (16 violations, 8 identical overlaps); no layout |
| `runs/optimization-35k-60-d70-hook-20261205` | 60% / 0.70, two-swap repair | 3 slew + 1 capacitance violation at `_33871_/Y` after rebuild; antenna/DRC/LVS/timing clean (die 758,589 µm²) |
| `runs/optimization-16k-85-s1-20261206` | 85% / 0.60, seed 1 | CTS detailed placement failed (DPL-0033: 18 padding violations); no layout |
| `runs/optimization-30k-68-repair-20261206` | 68% / 0.60 | 2 slew + 1 capacitance violation at `_29146_/Y`; antenna/DRC/LVS/timing clean (die 469,855 µm²) |
| `runs/optimization-16k-84-s2-20261206` | 84% / 0.60, seed 2 | Placement legalized, but global routing failed with congestion (GRT-0116); no layout |
| `runs/optimization-35k-61-d70-20261206` | 61% / 0.70 | 4 slew + 2 capacitance violations at `_34659_/Y` and `_36355_/Y`; antenna/DRC/LVS/timing clean (die 746,323 µm²) |
| `runs/optimization-20k-76-repair-20261206` | 76% / 0.65 | 1 capacitance violation at `_29381_/Y`; antenna/DRC/LVS/timing clean (die 376,014 µm²) |
| `runs/optimization-40k-57-d70-20261206` | 57% / 0.70 | 2 slew + 2 capacitance violations at `_35011_/Y` and `_35361_/Y`; antenna/DRC/LVS/timing clean (die 819,903 µm²) |
| `runs/optimization-25k-68-repair-20261206` | 68% / 0.65 | PVT hold failed: FF −0.001788 ns and SS −0.061472 ns, one endpoint each; electrical/antenna/DRC/LVS clean (die 446,184 µm²) |
| `runs/optimization-30k-70-repair-20261206` | 70% / 0.60 | 4 slew + 2 capacitance violations at `_29272_/Y` and `_29502_/Y`; antenna/DRC/LVS/timing clean (die 456,665 µm²) |
| `runs/optimization-20k-78-repair-20261206` | 78% / 0.65 | 5 slew + 2 capacitance violations at `_28383_/Y` and `_28368_/Y`; antenna/DRC/LVS/timing clean (die 366,564 µm²) |
| `runs/optimization-16k-82-s2-20261206` | 82% / 0.60, seed 2 | Global routing failed with congestion (GRT-0232); no layout |
| `runs/optimization-30k-70-hook-20261206` | 70% / 0.60, two-swap repair | 2 slew + 1 capacitance violation at `_28177_/Y` after rebuild; antenna/DRC/LVS/timing clean (die 456,665 µm²) |
| `runs/optimization-25k-68-d70-20261206` | 68% / 0.70 | Same PVT hold failure as density 0.65 (FF −0.001788 ns, SS −0.061472 ns, one endpoint each); density clamped to 0.72 in both; electrical/antenna/DRC/LVS clean (die 446,184 µm²) |
| `runs/optimization-40k-59-d70-20261206` | 59% / 0.70 | 1 slew + 1 capacitance violation at `_34737_/Y`; antenna/DRC/LVS/timing clean (die 792,474 µm²) |
| `runs/optimization-16k-81-s2-20261206` | 81% / 0.60, seed 2 | Aborted after 6.5 h: detailed routing stuck at 355 violations across 37 optimization iterations; no layout (effective placement density 0.84 at 80%) |
| `runs/optimization-20k-80-repair-20261206` | 80% / 0.65 | Detailed placement legality failed (DPL-0033: 13 overlaps + 13 padding); no layout |
| `runs/optimization-35k-63-d70-20261206` | 63% / 0.70 | 17 slew + 1 capacitance violation on shared net `_18275_`; antenna/DRC/LVS/timing clean (die 722,959 µm²) |
| `runs/optimization-25k-68-s1-20261206` | 68% / 0.65, seed 1 | Same PVT hold failure as the default seed; `6_final.odb` is byte-identical (GPL deterministic despite `-random_seed 1`); die 446,184 µm² |
| `runs/optimization-40k-60-d70-20261206` | 60% / 0.70 | 1 slew + 1 capacitance violation at `_34645_/Y`; antenna/DRC/LVS/timing clean (die 779,451 µm²) |
| `runs/optimization-20k-79-repair-20261206` | 79% / 0.65 | 3 slew + 1 capacitance violation at `_24880_/Y` feeding `_24881_/B`, `_25002_/A2`; antenna/DRC/LVS/timing clean (die 362,013 µm²) |
| `runs/optimization-40k-60-d70-hook-20261206` | 60% / 0.70, one-swap repair | 2 slew + 1 capacitance violation at `_34606_/Y` after rebuild; antenna/DRC/LVS/timing clean (die 779,451 µm²) |
| `runs/optimization-20k-79-repair-hook-20261206` | 79% / 0.65, one-swap repair | 1 capacitance violation at `_29430_/Y` after rebuild; antenna/DRC/LVS/timing clean (die 362,013 µm²) |
| `runs/optimization-35k-64-d70-20261206` | 64% / 0.70 | 17 slew + 1 capacitance violation on shared net driven by `_38913_/Y`; antenna/DRC/LVS/timing clean (die 711,821 µm²) |
| `runs/optimization-25k-675-repair-20261206` | 67.5% / 0.65 | 20 slew + 1 capacitance violation on shared net driven by `_31201_/Y`; antenna/DRC/LVS/timing clean (die 449,429 µm²) |
| `runs/optimization-30k-76-repair-20261207` | 76% / 0.60 | 2 slew + 1 capacitance violation at `_28917_/Y` feeding `_28918_/B1`; antenna/DRC/LVS/timing clean (die 421,240 µm²) |
| `runs/optimization-20k-795-repair-20261207` | 79.5% / 0.65 | 17 slew + 2 capacitance violations on one shared net driven by `_29757_/Y` (plus `_29722_/Y`); antenna/DRC/LVS/timing clean (die 359,784 µm²) |
| `runs/optimization-20k-795-hook-20261207` | 79.5% / 0.65, two-swap repair | Rebuild moved the cluster: 17 slew + 1 capacitance at `_29873_/Y` (single driver); antenna/DRC/LVS/timing clean (die 359,784 µm²) |
| `runs/optimization-40k-61-d70-20261207` | 61% / 0.70 | 5 slew + 2 capacitance violations at `_34992_/Y` (incl. `ANTENNA_18/DIODE`) and `_35085_/Y`, both `nor3_1`; antenna/DRC/LVS clean, but SS hold fails at one endpoint (-0.0197 ns), so this point is hold-infeasible (die 766,842 µm²) |
| `runs/optimization-40k-61-d70-hook-20261207` | 61% / 0.70, two-swap repair | Repair cleared most electrical but left 2 slew + 1 capacitance at `_35862_/Y`; SS hold fails at one endpoint (-0.0339 ns); die 766,842 µm² |
| `runs/optimization-30k-78-20261207` | 78% / 0.60 | 8 slew + 3 capacitance violations, plus SS setup failure at 15 endpoints (-1.328 ns) in a `buf_4` tap-index fanout chain; antenna/DRC/LVS clean (die 410,637 µm²) |
| `runs/optimization-40k-605-d70-20261207` | 60.5% / 0.70 | 2 slew + 2 capacitance violations at `_35882_/Y` (`o311ai_0`) and `_40974_/Y` (`nor2_2`); SS hold passes narrowly (+0.0065 ns); antenna/DRC/LVS clean (die 773,089 µm²) |
| `runs/optimization-35k-67-d70-20261208` | 67% / 0.70 | 2 slew + 1 capacitance violation at `_29780_/Y` (`mux2i_1`); antenna/DRC/LVS/timing clean (die 680,394 µm²) |
| `runs/optimization-16k-81-s2-nohook-20261208` | 81% / 0.60, seed 2, no hook | Aborted after 3 h: detailed routing stuck at 1,182 violations after 21 iterations; no layout (the hooked attempt also stalled) |
| `runs/optimization-35k-65-d70-20261207` | 65% / 0.70 | 2 slew + 1 capacitance violation at `_35959_/Y` (`a211oi_1`); antenna/DRC/LVS/timing clean (die 701,021 µm²) |
| `runs/optimization-20k-795-hook-v3-20261207` | 79.5% / 0.65, one-swap repair | Aborted after 2.8 h: detailed routing stuck at 4 violations through 60 stubborn-tile iterations. The hook mistakenly kept only the newest swap instead of the cumulative three, so this build is not the intended repair; no layout |
| `runs/optimization-16k-805-s2-20261207` | 80.5% / 0.60, seed 2 with 80% hook | Hook guard refused at GRT: expected `_26307_=nor2_2`, found `nor2_1` because margin repair chose different drives at this utilization; no layout |
| `runs/optimization-20k-795-hook-v4-20261207` | 79.5% / 0.65, three-swap cumulative repair | Rebuild moved the cluster to `_29822_/Y` (18 slew + 1 capacitance, incl. `ANTENNA_13/DIODE`) plus a marginal `_29570_/Y`; antenna/DRC/LVS/timing clean (die 359,784 µm²) |
| `runs/optimization-30k-77-20261208` | 77% / 0.60 | 35 slew + 2 capacitance violations on two shared nets driven by `_32767_/Y` and `_33073_/Y` (both `nor2_2`, ~17 loads) plus `_28957_/B1` driven by `_28956_` (`a221oi_1`); antenna/DRC/LVS/timing clean (die 415,870 µm²) |
| `runs/optimization-35k-67-d70-hook-20261208` | 67% / 0.70, one-swap repair | Rebuild cleared `_29780_` but moved the cluster: 4 slew + 2 capacitance at `_34773_/Y` (`o21ai_0`), `_29648_/Y` (`mux2i_1`) and `ANTENNA_17/DIODE`; antenna/DRC/LVS/timing clean (die 680,394 µm²) |
| `runs/optimization-30k-77-hook-20261208` | 77% / 0.60, three-swap repair | Rebuild cleared the first two clusters but moved the same structure to `_32530_/Y` and `_33056_/Y` (both `nor2_2`, ~16 `and2_1` loads): 34 slew + 2 capacitance; antenna/DRC/LVS/timing clean (die 415,870 µm²) |
| `runs/optimization-16k-8075-s2-nohook-20261208` | 80.75% / 0.60, seed 2, no hook | Global route failed after antenna-diode insertion with `ODB-0269 Unable to open  to write markers` (empty markers filename); no layout. The same flow routed 80.5% cleanly, so 80.75% is parked rather than declared a wall |
| `runs/optimization-20k-7975b-20261208` | 79.75% / 0.65, no hook | 154 electrical violations (149 slew + 5 capacitance) concentrated in high-fanout enable nets (`_30119_` `nor2_1`, `_30258_` `nor3_1`, `_29822_`/`_29722_` `nor2_2`, `_27621_` `inv_2`, and 12+ `and2_1` `w_new_tap` cells); DRC/antenna/LVS and all PVT corners measured clean (SS setup +4.15, FF hold +0.0047); die 358,675 µm², staged for multi-driver repair |
| `runs/optimization-20k-7975b-hook-20261208` | 79.75% / 0.65, six-swap repair v1 | Rebuild aborted at global route: `targeted repair cannot find instance u_anchor.u_error_block.w_new_tap[3]$_SDFFE_PN0P_`. The five flat driver swaps resolve, but ODB stores hierarchical names with escaped brackets (`u_anchor.u_error_block.w_new_tap\[3\]$_SDFFE_PN0P_`), so the flop entry needs the escaped form; probe running |
| `runs/optimization-30k-77-hook-v3-20261208` | 77% / 0.60, six-swap cumulative repair | Superseded by the clean 77.5% candidate (413,237 µm²) before its verdict; the rebuild moved the tap-decoder cluster once more and left 2 electrical violations (1 slew + 1 capacitance), DRC/antenna/LVS clean, die 415,870 µm² |

All area numbers come from packaged `acceptance.json`
(`geometry.die_area_um2`). No candidate is signoff or a proven optimum.

## Committed evidence scope

For each best run, Git contains only the curated acceptance/verdict/configuration
files and canonical reports needed to rerun `check_hardware_clean.py`. Large
`work/` trees, ODB/LVS databases, layouts, and rejected-run outputs remain local.
The inventory also records omitted raw evidence; its presence does not imply
those omitted files are committed.
