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
| routed_connectivity | passed | full-layout KLayout extraction matches the final netlist; geometric connectivity established through the extractor |
| extracted_setup | passed | worst slack 22.533994863442008 ns; no violating endpoints; loaded model scope only |
| extracted_hold | passed | worst slack 0.13832602121924917 ns; no violating endpoints; loaded model scope only |
| unconstrained_paths | passed | all OpenSTA check_setup checks clear |
| electrical | passed | zero max slew/capacitance/fanout violations under loaded library/SDC limits |
| antenna | passed | zero violating nets under loaded LEF antenna rules |
| drc | passed | 0 actual markers in KLayout database; available deck only |
| lvs | passed | KLayout deck conclusively reports matching netlists |
| pvt_setup_tt | passed | worst slack 22.533994863442008 ns; no violating endpoints; single-RC tt scope only |
| pvt_hold_tt | passed | worst slack 0.13832602121924917 ns; no violating endpoints; single-RC tt scope only |
| pvt_setup_ss | passed | worst slack 4.940172855068485 ns; no violating endpoints; single-RC ss scope only |
| pvt_hold_ss | passed | worst slack 0.3988527399028266 ns; no violating endpoints; single-RC ss scope only |
| pvt_setup_ff | passed | worst slack 28.442392357490935 ns; no violating endpoints; single-RC ff scope only |
| pvt_hold_ff | passed | worst slack 0.010416889867760222 ns; no violating endpoints; single-RC ff scope only |

See `acceptance.json` for metrics, scope and evidence checksums.
See `reports/physical/inventory.json` for all packaged files and raw-source hashes.
