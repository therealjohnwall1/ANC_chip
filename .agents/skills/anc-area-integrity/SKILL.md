---
name: anc-area-integrity
description: Minimize Anchor ANC ASIC area at 25 MHz across sample rates while preserving arithmetic, acoustic filter span, throughput, and physical integrity. Use for per-rate implementation, physical design, or area optimization.
---

# Minimize area without weakening the design

Read `chip/doc/pd_campaign.md`, the selected configuration, and the baseline
reports before editing or running a candidate. This is a standalone Sky130 HD
implementation of `tt_um_anchor`, not a claim of TinyTapeout shuttle acceptance.

## Establish an honest comparison

- Clock: 25 MHz (40 ns). Sample-rate points: 16, 20, 25, 30, 35, 40,
  45, and 50 kHz. An input sample's processing must finish within its budget.
- The user confirmed a preserved 2 ms span: use 32, 40, 50, 60, 70, 80,
  90, and 100 taps respectively for both W and S_hat (`span2ms`).
  Fixed-32 results are optional reference data, not the selected campaign.
  Do not silently change policy or compare unlike spans.
- The core is externally sample-driven: a sample-rate label alone need not
  increase gate area. Measure any increase; never invent a tile cost.
- Use the full SPI/MMIO wrapper as the ASIC top. Do not shrink area by
  removing interfaces, observability, reset semantics, or coefficient storage.
- Preserve 12-bit offset-binary inputs, Q1.15 samples/coefficients, Q2.14
  filtered reference, Q15.17 normalized step, 64-bit accumulation, rounding,
  saturation, and the secondary-path estimate loading interface.
- Preserve window alignment: S_hat includes x[n]; W and the update window
  start at x[n-1] and x_f[n-1]. Output uses old weights, not this sample's
  updated weights. Report any intentional algorithm change for approval first.
- Non-power-of-two tap counts must not access invalid memory entries.
  Priming must eliminate unknown history before adaptation is enabled.

## Optimize with evidence

1. Reproduce the unoptimized configuration and save an immutable baseline.
2. Inspect mapped cell area, storage, multipliers/divider, critical paths,
   utilization, pin constraints, congestion, and power-grid overhead.
3. Prefer equivalent width/sign simplification, redundant-logic removal,
   resource sharing when the deadline allows it, and measured synthesis or
   floorplan tuning. Do not infer resource sharing from Python model reuse.
4. Change one coherent factor at a time. Keep the best passing candidate;
   retain rejected candidates' metrics and failure reasons.
5. Sweep floorplan dimensions/utilization with real physical runs. A smaller
   synthesized cell area is not a smaller verified die.
6. Never relax timing/I/O constraints, hide paths, suppress violations, reduce
   precision/taps, change process corners, or disable tests to report a win.
7. Bound CPU, memory, and physical-run concurrency; do not start nested agents
   unless the parent explicitly assigns that responsibility.

## Required evidence

Run the repository's applicable golden, RTL, SPI/MMIO, and closed-loop tests.
Use deterministic seeds and include tones, broadband noise, silence, impulses,
amplitude changes, full-scale boundaries, ring-buffer wrap, reset/priming, and
sustained input at the configured sample rate. The closed-loop plant must use
the RTL output to generate error feedback. Report bit-exact checks separately
from scenario-specific attenuation and throughput.

Validate synthesized behavior with equivalence and/or documented gate-level
tests. For physical acceptance require routed connectivity, legal placement,
connected power, extracted setup/hold timing at declared corners, and electrical,
antenna, DRC, and LVS checks supported by the actual tool/PDK decks. State which
checks are unavailable. Digital slew/capacitance and routed-net checks do not
establish analog audio performance, crosstalk signoff, or silicon measurements.

## Report and hand off

- Work only in the assigned configuration/candidate scope. Coordinate common
  RTL/infrastructure changes with the parent; do not overwrite other agents.
- Write results under `runs/` with source commit and dirty-source hash, container
  digest, PDK/tool versions, top, clock, sample rate, tap policy/count, seeds,
  exact commands, constraints, report paths, and artifact checksums.
- Report cell area, core area, die area, utilization, timing/slacks, maximum
  cycles/sample, throughput, and physical-check status separately.
- A tile estimate needs a cited shuttle tile geometry and usable-area rules.
  Without them, report area in square micrometers and label tile count unknown.
- Use pass/fail/blocked/not-run explicitly. Missing evidence is not a pass.
- Do not call an unverified candidate optimal. State the explored search range
  and choose the smallest fully passing candidate in that range.
- Return a concise baseline-versus-candidate table and reproducible instructions.
  Do not push, merge main, or publish externally from a child assignment.
