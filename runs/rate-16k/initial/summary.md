# Initial 16 kHz / 32-tap physical implementation

Frozen full-`tt_um_anchor` layout at 25 MHz with the confirmed 2 ms span:
W = S_hat = 32 taps. Initial core utilization is 40% and placement
 density is 0.60. This is not an area-optimized or TinyTapeout-qualified result.

| Measurement | Value |
| --- | ---: |
| Synthesis standard-cell area | 220848.000 µm² |
| Final standard-cell area | 241739.000 µm² |
| Core area | 549286.8096 µm² |
| Die area | 570092.9520 µm² |

## Physical checks

| Check | Status |
| --- | --- |
| `antenna` | **passed** |
| `drc` | **passed** |
| `electrical` | **passed** |
| `extracted_hold` | **passed** |
| `extracted_setup` | **passed** |
| `floorplan` | **passed** |
| `lvs` | **passed** |
| `power_connectivity` | **passed** |
| `pvt_hold_ff` | **passed** |
| `pvt_hold_ss` | **passed** |
| `pvt_hold_tt` | **passed** |
| `pvt_setup_ff` | **passed** |
| `pvt_setup_ss` | **passed** |
| `pvt_setup_tt` | **passed** |
| `routed_connectivity` | **passed** |
| `unconstrained_paths` | **passed** |

## Timing

All three PVT points use the same extracted SPEF (one RC model), not a full
multi-corner max/min RC signoff. Timed fanout is fully annotated; external inputs
and zero-fanout outputs are explicitly classified.

| Corner | Setup report | Hold report |
| --- | --- | --- |
| TT | +22.507700 | +0.159340 |
| SS | worst slack 3.876415742563254 ns; no violating endpoints; single-RC ss scope only | worst slack 0.24890945564764363 ns; no violating endpoints; single-RC ss scope only |
| FF | worst slack 28.562031770365017 ns; no violating endpoints; single-RC ff scope only | worst slack 0.024471814156654028 ns; no violating endpoints; single-RC ff scope only |

The acceptance gate intentionally remains nonzero for the six functional checks
that the physical packager does not own. See `acceptance.json`, `acceptance-gate.log`, and `reports/physical/summary.md`.

`artifacts/` contains GDS.gz, DEF.gz, SPEF.gz, gate-level Verilog, CDL, SDC,
and the generated LEF abstract. `reports/physical/` preserves raw reports,
provenance, and checksum inventory. The available DRC deck covers BEOL/off-grid
rules and excludes FEOL; LVS matching does not establish analog or silicon
performance. Functional acceptance and area optimization are separate work.
