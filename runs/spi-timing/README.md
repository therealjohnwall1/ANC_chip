# SPI timing verification

The corrected `serial_bridge` was exercised with masters that sample MISO at
true external SPI mode-0 rising edges, rather than at the late sample points in
the legacy benches. The bridge source SHA256 was
`b5262438b9882f9935c5e16cd1d876797d00c5f49597aef265b4bf7176202a26`.

Container: `localhost/anchor-eda:campaign`, image
`ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb`,
Verilator 5.054 built from pinned commit
`bbb60a403932a9f695cb6ff001ceb73de6ad9234`.

Reproduce:

```sh
containers/run.sh python3 chip/dv/serial_timing/run.py \
  timing wrapper legacy-serial legacy-wrapper --build-dir runs/spi-timing/work
```

`serial-tests.log` preserves the exact invocation and outputs. Build products
under `work/` are ignored.

| Check | Result |
| --- | --- |
| Targeted bridge phase/rate suite | PASS, 28,880 frames; reported minimum setup 40.001 ns and hold 80.001 ns |
| Full-wrapper SPI timing suite | PASS, 17,280 frames; reported minimum setup 40.001 ns and hold 80.000 ns |
| Existing serial-bridge DV | PASS |
| Existing full-wrapper golden DV | PASS, 8,192 outputs bit-exact and all final weights matched |

The phase/rate suite includes the advertised 6.25 MHz SCLK limit with a 25 MHz
core and asymmetric/slower timing. These are cycle-accurate digital simulations,
not silicon/FPGA propagation-delay measurements or closed-loop throughput
acceptance. The separate SPI-throughput campaign measures real interface limits.
