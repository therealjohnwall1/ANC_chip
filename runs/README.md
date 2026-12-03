# Reproducible implementation results

This directory holds the Anchor 25 MHz physical-design and sample-rate campaign.
See `chip/doc/pd_campaign.md` for scope, pending choices, and acceptance criteria,
and `.agents/skills/anc-area-integrity/SKILL.md` for the agent test/optimization
contract.

No completed physical-design result is claimed yet. Each run must distinguish
passed, failed, blocked and not-run checks. Baseline and optimized results must
remain distinguishable and include source, configuration, tool/PDK provenance,
commands, timing constraints, seeds, and final-artifact checksums.

Use area in square micrometers until a specific TinyTapeout tile envelope and
integration rules are selected. Do not infer tile counts from sampling rate.
