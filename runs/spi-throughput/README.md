# Full SPI closed-loop throughput

Measured with 256 samples per eligible configuration, seed 7, the full
`tt_um_anchor`, a 25 MHz core, and SCLK at the legal maximum 6.25 MHz. Each
sample writes X, polls output-ready, reads all four Y words, computes error from
the actually-read Y through the integer plant, writes E, polls update-done and
clears flags. The independent integer model checks every Y and the final weights.
This is not observation-only X/E bandwidth.

Reproduce from the repository root:

```sh
python3 -m unittest discover -s chip/dv/spi_campaign -p 'test_*.py' -v
containers/run.sh python3 chip/dv/spi_campaign/run.py \
  --samples 256 --out runs/spi-throughput/provenance-full
```

The second command intentionally exits 1 when measured throughput fails. Its
`results.json`, per-rate logs and traces are the authoritative result.

| Sample rate | Taps W/S_hat | Verdict | Arithmetic errors | Missed deadlines | Maximum cycles / minimum budget |
| --- | --- | --- | --- | --- | --- |
| 16 kHz | 32 / 32 | **pass** | 0 | 0 / 256 | 1300 / 1562 |
| 20 kHz | 40 / 40 | **fail: throughput** | 0 | 256 / 256 | 1300 / 1250 |
| 25 kHz | 50 / 50 | **fail: throughput** | 0 | 256 / 256 | 1300 / 1000 |
| 30 kHz | 60 / 60 | **fail: throughput** | 0 | 256 / 256 | 1400 / 833 |
| 35 kHz | 70 / 70 | **fail: throughput** | 0 | 256 / 256 | 1400 / 714 |
| 40 kHz | 80 / 80 | **fail: throughput** | 0 | 256 / 256 | 1400 / 625 |
| 45 kHz | 90 / 90 | **unsupported** | not run | — | 576-cycle lower bound / 555 |
| 50 kHz | 100 / 100 | **unsupported** | not run | — | 576-cycle lower bound / 500 |

The six mandatory X/Y/E frames alone require at least 576 core cycles. STATUS
polling and flag clearing bring measured cost to approximately 1300–1400 cycles.
The overall JSON status is therefore **fail**, not a claim that the ANC arithmetic
is broken. Only 16 kHz currently meets full-interface throughput.

Parallel `anchor_top` datapath latency meets every target through 50 kHz; that
separate result does not imply the SPI pins can sustain those rates. No protocol
changes or bypass paths are claimed.

`evidence-gaps.md` records the re-verification of the 16 kHz bound replay,
its provenance/coverage caveats, and the concrete remaining evidence tasks.
It is simulation evidence status, not acceptance or signoff.

Container: `localhost/anchor-eda:campaign`, image ID
`ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb`.
The result records source commit, source-content hashes, tool versions, exact
commands and artifact hashes. The C++ budget oracle agrees with the Python
rational cycle calculations for all eight configurations.
