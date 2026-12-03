# Original 16 kHz / 32-tap full-wrapper baseline

**Complete layout with measured checks; not a release candidate.** This frozen
run captures the original RTL before tap parameterization, deterministic startup
masking, and the corrected SPI read cadence. It is comparison evidence for
optimization, not a claim that current RTL has passed full acceptance.

| Measurement | Result |
| --- | --- |
| Top | `tt_um_anchor` (SPI + MMIO + ANC) |
| Clock constraint | 25 MHz / 40 ns |
| W / S_hat taps | 32 / 32 |
| Mapped synthesis instances | 16,297 |
| Synthesis cell area | 220,066.0608 µm² |
| Final standard-cell area | 241,468 µm² |
| Core / die area | 546,250.1472 / 568,108.9129 µm² |
| Final detailed-routing violations | 0 |
| DRC markers in available ORFS deck | 0 (BEOL/off-grid; FEOL excluded by deck) |
| KLayout LVS | Pass, bound to final GDS/CDL |
| Floorplan / power / electrical / antenna | Pass |
| LVS-derived routed connectivity | Pass |
| TT setup / hold | +22.105244 / +0.081953 ns |
| SS setup / hold | +2.922850 / **−0.117204 ns, 1 endpoint** |
| FF setup / hold | +28.071477 / +0.000606 ns |

Timing uses each named Liberty with the same extracted SPEF: three PVT points
over one RC model, not full max/min RC or foundry signoff. Every unannotated
driver was classified: 13 external inputs and 373 zero-fanout outputs; zero
unknown drivers/nets and zero unannotated timed fanout. The very small FF hold
margin is reported without implying physical robustness.

`acceptance.json` intentionally fails: the SS hold check fails, and functional
checks are not linked to this older frozen source merely because newer RTL
passes newer tests. `acceptance-gate.log` is the actual gate output.

The package includes GDS (gzip), DEF, LEF, gate-level Verilog, CDL, SDC, SPEF
(gzip), all raw physical reports/logs, source/config hashes and artifact
checksums. `manifest.json` records the bootstrap image; verification used the
later pinned campaign image `ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb`.

The sibling `../dv/` logs establish the original golden-model checks only.
They do not establish gate-level behavior, full SPI throughput, or silicon
performance. Tile counts remain planning estimates only; see
`chip/doc/tile_envelope.md`.
