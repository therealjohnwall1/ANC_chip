# Physical evidence assessment

**Partial evidence only; physical signoff is not established.**

| Check | Status | Reason |
| --- | --- | --- |
| golden | not-run | functional evidence must be integrated by campaign owner |
| rtl_dv | not-run | functional evidence must be integrated by campaign owner |
| closed_loop | not-run | functional evidence must be integrated by campaign owner |
| datapath_throughput | not-run | functional evidence must be integrated by campaign owner |
| spi_throughput | not-run | functional evidence must be integrated by campaign owner |
| synthesized_behavior | not-run | functional evidence must be integrated by campaign owner |
| floorplan | passed | positive die/core bounds, cells inside core, placed pins inside die, check_placement completed |
| power_connectivity | passed | all typed supply nets pass check_power_grid; no null supply ITerms |
| routed_connectivity | blocked | No exposed geometric routed-connectivity checker; wire-presence/ODB flags alone are insufficient |
| extracted_setup | blocked | 952 drivers lack extracted parasitics; timed input/output/clock sink coverage is unproven |
| extracted_hold | blocked | 952 drivers lack extracted parasitics; timed input/output/clock sink coverage is unproven |
| unconstrained_paths | passed | all OpenSTA check_setup checks clear |
| electrical | passed | zero max slew/capacitance/fanout violations under loaded library/SDC limits |
| antenna | passed | zero violating nets under loaded LEF antenna rules |
| drc | blocked | 0 actual markers in KLayout database; available deck only |
| lvs | blocked | positive LVS log lacks immutable execution and input binding |
| pvt_setup_tt | blocked | PVT tt: loaded liberty identity not proven |
| pvt_hold_tt | blocked | PVT tt: loaded liberty identity not proven |
| pvt_setup_ss | blocked | PVT ss: loaded liberty identity not proven |
| pvt_hold_ss | failed | worst slack -0.061472384478237906 ns; 1 violating endpoints |
| pvt_setup_ff | blocked | PVT ff: loaded liberty identity not proven |
| pvt_hold_ff | failed | worst slack -0.0017879587205745094 ns; 1 violating endpoints |

See `acceptance.json` for metrics, scope and evidence checksums.
See `reports/physical/inventory.json` for all packaged files and raw-source hashes.
