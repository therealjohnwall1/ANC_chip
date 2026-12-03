# Reproducible implementation results

This directory holds the Anchor 25 MHz physical-design and sample-rate campaign.
See `chip/doc/pd_campaign.md` for scope, pending choices, and acceptance criteria,
and `.agents/skills/anc-area-integrity/SKILL.md` for the agent test/optimization
contract.

Each run must distinguish passed, failed, blocked and not-run checks. Baseline
and optimized results must remain distinguishable and include source,
configuration, tool/PDK provenance, commands, timing constraints, seeds, and
final-artifact checksums.

## Initial physical results

All rows implement the full `tt_um_anchor` at 25 MHz, with both filters
preserving a 2 ms span. Cell/core/die areas are distinct. These are not area
optima or TinyTapeout-qualified submissions.

| Rate | W/S_hat taps | Package | Final cell area (µm²) | Core area (µm²) | Die area (µm²) | Physical outcome |
| --- | --- | --- | ---: | ---: | ---: | --- |
| 16 kHz | 32 / 32 | `rate-16k/initial/` | 241,739 | 549,287 | 570,093 | All physical checks pass; functional evidence not yet integrated |
| 25 kHz | 50 / 50 | `rate-25k/initial/` | 323,677 | 727,640 | 752,175 | All physical checks pass; functional evidence not yet integrated |
| 30 kHz | 60 / 60 | `rate-30k/initial/` | 339,717 | 768,304 | 792,251 | Timing/DRC/LVS pass; **2 electrical violations** remain |

`baseline-16k/initial-physical/` is an older, separately frozen baseline with an
SS hold violation, not the current 16 kHz result. Its data must not be substituted
for current-RTL evidence. Initial packages for the other rates remain in progress;
separate optimization agents are being assigned only after an initial result is
available.


Use area in square micrometers until a specific TinyTapeout tile envelope and
integration rules are selected. Do not infer tile counts from sampling rate.

`python3 scripts/check_acceptance.py <run>/acceptance.json` fails closed when
any required check is missing, unsuccessful, or lacks checksum-verified evidence.
Its schema is defined by `REQUIRED_CHECKS` in that script. The validator is not
an EDA tool: result adapters and reviewers must still interpret the underlying
reports. In particular, successful ORFS `drc`/`lvs` make targets alone are not
clean verdicts (the available decks can finish successfully with violations).
