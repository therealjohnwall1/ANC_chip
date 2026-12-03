# Anchor physical-design and sample-rate campaign

## Goal and decisions

Implement and verify the complete `tt_um_anchor` digital block in Sky130 HD at
25 MHz, minimize the passing floorplan, and compare sample rates of 16, 20, 25,
30, 35, 40, 45, and 50 kHz. Package the tools in Podman, retain reproducible
results in `runs/`, commit reviewable milestones, and integrate to local `main`
after verification. Remote push and external publication are not part of this
authorization.

This is a standalone digital block, not an approved TinyTapeout shuttle
submission, analog front end, or fabricated-chip measurement.

### Confirmed sample-rate policy

Sample rate by itself does not determine hardware area in this externally
sample-driven core. The user explicitly selected a preserved **2 ms span for
both W and S_hat** at every rate. The fixed-32 column below is a reference
comparison only, not the selected campaign.

| Rate (kHz) | Fixed-tap policy | Preserved 2 ms W/S_hat span |
| --- | --- | --- |
| 16 | 32 / 32 | 32 / 32 |
| 20 | 32 / 32 | 40 / 40 |
| 25 | 32 / 32 | 50 / 50 |
| 30 | 32 / 32 | 60 / 60 |
| 35 | 32 / 32 | 70 / 70 |
| 40 | 32 / 32 | 80 / 80 |
| 45 | 32 / 32 | 90 / 90 |
| 50 | 32 / 32 | 100 / 100 |

The selected policy is `span2ms`. Do not optimize area by reducing taps or
shortening either filter's acoustic span. A rate's sample-processing budget is
the shortest interval in a rational 25 MHz / sample-rate cadence, not a rounded-up
period. Report full SPI transaction throughput separately from parallel datapath
latency. Synthetic discrete-index plant fixtures test digital behavior; they are
not rate-resampled physical-acoustic predictions.

## Completion checklist

- [x] Inventory and preserve existing branch work; record baseline.
- [x] Create shared optimization skill in
  `.agents/skills/anc-area-integrity/SKILL.md`.
- [x] Pin container tools/PDK and provide project-local entry points.
- [x] Execute golden, existing DV, sustained closed-loop and throughput checks.
  Parallel datapath meets all rate budgets; full SPI feedback only sustains16kHz.
- [x] Support selected tap counts without power-of-two assumptions.
- [x] Complete the initial 25 MHz full-wrapper physical implementation.
- [ ] Establish initial designs for all confirmed rate configurations.
  Packaged and committed: 16, 25 and 30 kHz. 30 kHz has two electrical violations.
- [ ] Assign one implementation agent per rate, then separate area-optimization
  agents once each initial design exists.
- [ ] Retain comparable baseline/candidate reports and final layout artifacts.
- [ ] Check timing, connectivity, floorplan legality, electrical/antenna checks,
  DRC, LVS, and synthesized behavior; distinguish blocked/missing checks.
- [ ] Review integrated diff, rerun release checks, and merge to local `main`.

## Baseline inventory

At campaign start, branch `livetest_c` is at `18679e7`; `main` is at `ef92439`.
The current branch contains all six FPGA-branch commits and nine additional
live-demo commits. `main` is an ancestor (15 commits behind), not a divergent
history. The working tree was clean.

At the user's subsequent explicit request, local `main` was fast-forwarded to
include that history and the campaign setup. Campaign implementation now proceeds
with milestone commits on local `main`. No remote push has been performed.

The existing `chip/syn/config.mk` targets only `anchor_top`; its SDC uses a
relaxed 100 ns clock. Neither is evidence of full-wrapper 25 MHz closure.
The host has Podman and a cached `docker.io/openroad/orfs:latest` image; its
contents and digests have been inventoried. The container recipe pins the base
digest and builds a current simulator; see `containers/README.md`. Initial
full-wrapper synthesis succeeded at the 40 ns constraint and its evidence is
under `runs/baseline-16k/initial-physical/`. This is not timing/signoff acceptance.

## Acceptance and reporting rules

Follow the shared optimization skill. An implementation result must identify its
source/configuration, container/PDK, commands, timing assumptions and tool reports.
Keep cell, core and die areas distinct. Do not turn area into a TinyTapeout tile
count without choosing and citing a shuttle's tile geometry/integration rules.

Existing scripted golden-vector replay proves deterministic arithmetic, not
closed-loop cancellation by itself. New feedback tests must derive error from
the actual RTL output. Physical verification is limited by the decks available
in the selected open PDK; an exported GDS is not automatically signoff-clean.

Agents must report blockers instead of weakening constraints or claiming
unavailable checks passed. Parent integration owns common-source changes,
milestone commits and the final local-main merge.
