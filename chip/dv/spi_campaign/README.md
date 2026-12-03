# SPI throughput campaign (full closed-loop over tt_um_anchor)

Full SPI/MMIO closed-loop throughput at 25 MHz across the preserved 2 ms
span (`span2ms`: 16/20/25/30/35/40/45/50 kHz -> 32/40/50/60/70/80/90/100 taps).

## What counts as "full interface support"

Each sample uses the complete Y protocol over the real SPI pins:

```
write X -> poll STATUS(y_ready) -> read Y_0..Y_3 -> poll STATUS(x_f_ready)
  -> write E -> poll STATUS(w_updated) -> write CMD(CLEAR_FLAGS)
```

* `X`/`E` are 12-bit offset-binary writes; `Y_0..Y_3` reassemble the actual
  64-bit accumulator `y_n`.
* The error `E` for every sample is computed in the testbench from that
  sample's **actually read** `Y` through an integer plant
  (`P(x) - S(DAC(y))` with `Q1.15` rounding/saturation, ties-to-even),
  not from a precomputed golden `e` vector.
* An independent integer scoreboard (`run.py`, mirroring
  `chip/dv/campaign/reference.py` arithmetic) replays the recorded
  `(x, e)` stream and requires bit-exact `y_acc` every sample plus a
  final `w[]` match, for **all** tap updates.
* Coefficient wrap/sentinel behavior is exercised over SPI: out-of-range
  `SH_IDX`/`W_IDX` select an invalid sentinel (data reads return zero,
  writes are ignored), and `SH_DATA` writes auto-increment with wrap at
  `TAP_LEN` (not at the address width).
* Clock is a sustained 25 MHz core clock; `sclk` toggles with 2 core
  cycles per half-period (`sclk = clk/4 = 6.25 MHz`, the fastest legal
  rate), and the BFM samples `sdo` at the external rising edge (true
  mode-0 behavior per the corrected `serial_bridge`).

A mode that skips the four `Y` reads (e.g. X/E observation-only
bandwidth) must be labeled exactly that -- it is **not** full interface
support.

## Protocol minimum vs sample budget

One SPI frame is 24 `sclk` bits. At `sclk = clk/4` one bit costs 4 core
cycles, so one frame costs >= 96 core cycles. The full-Y protocol needs
at minimum `X + 4xY + E = 6` frames with zero polling overhead:

    protocol minimum = 6 x 96 = 576 core cycles/sample

Sample budgets at 25 MHz use consecutive `floor(n*25e6/rate)` deadlines
(no cumulative truncation). The shortest slot per rate:

| rate | taps | min slot | Zero-polling lower-bound eligibility |
| --- | --- | --- | --- |
| 16 kHz | 32 | 1562 | eligible |
| 20 kHz | 40 | 1250 | eligible |
| 25 kHz | 50 | 1000 | eligible |
| 30 kHz | 60 | 833 | eligible |
| 35 kHz | 70 | 714 | eligible |
| 40 kHz | 80 | 625 | eligible |
| 45 kHz | 90 | 555 | **unsupported** (576 > 555, before any polling) |
| 50 kHz | 100 | 500 | **unsupported** (576 > 500, before any polling) |

Eligibility is not measured throughput support. The current complete protocol
uses STATUS polling and CLEAR_FLAGS in addition to the six Y/X/E frames. The
measured results in `runs/spi-throughput/` are the acceptance authority.

45/50 kHz are reported as `unsupported`, not passed. Measured per-sample
costs include STATUS polling and datapath latency, so they exceed 576;
the verdict for fitting rates compares the **measured** max latency
against the budget.

## Layout

* `spi_campaign_tb.sv` -- Verilator `--timing` testbench around
  `tt_um_anchor` implementing the protocol above, the integer plant, and
  wrap/sentinel checks. Emits one CSV trace row per sample.
* `spi_campaign.cpp` -- standalone budget oracle: prints the
  protocol-minimum vs per-rate budget table. `run.py` cross-checks its
  own budget math against this binary.
* `run.py` -- builds (per-tap `-DANC_TAP_LEN`), runs, and checks all
  rates; writes compact `results.json` plus per-rate logs/traces.
* `.gitignore` -- build/run artifacts.

## Run

```sh
python3 chip/dv/spi_campaign/run.py --samples 256 --out runs/spi-throughput
python3 chip/dv/spi_campaign/run.py --samples 64 --rates 16,25,40 --out runs/spi-smoke
```

Verilator 5.054 on the host, or the pinned container image, with
`--binary --timing`. No physical build is required or claimed.
