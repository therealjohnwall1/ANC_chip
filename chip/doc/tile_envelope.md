# Tile-envelope reference (planning only)

The campaign implements a standalone Sky130 HD digital block, not a completed
TinyTapeout submission. Its primary area metric remains measured cell/core/die
area in µm².

For an optional planning comparison, the official
[TinyTapeout `tt-support-tools` tile table](https://github.com/TinyTapeout/tt-support-tools/blob/3e79f13afa7d8e6b6727d669e952483dae58d17b/tile_sizes.yaml),
retrieved from that exact commit, lists these outer envelopes:

| Tiles | Width × height (µm) | Outer area (µm²) |
| --- | --- | --- |
| 1×1 | 161.00 × 111.52 | 17,951.52 |
| 1×2 | 161.00 × 225.76 | 36,347.36 |
| 2×2 | 334.88 × 225.76 | 75,614.9248 |
| 3×2 | 508.76 × 225.76 | 114,857.6576 |
| 4×2 | 682.64 × 225.76 | 154,113.1264 |
| 6×2 | 1030.40 × 225.76 | 232,623.104 |
| 8×2 | 1378.16 × 225.76 | 311,133.0816 |
| 3×4 | 508.76 × 511.36 | 260,158.3136 |
| 4×4 | 682.64 × 511.36 | 349,074.7904 |
| 5×4 | 856.52 × 511.36 | 437,990.0672 |

These are **not** equivalent to the usable core of this standalone OpenROAD
flow. Selecting a tile requires actual shuttle compatibility, dimensions, pin
placement, power-grid integration and permitted metal layers. A bounding box
that fits numerically is only a lower-bound planning estimate and is never
signoff evidence. Different shuttle generations or integration templates must
be checked independently.

The source is documentation, not a change to the campaign's target or an
instruction to import an unrelated integration flow.
