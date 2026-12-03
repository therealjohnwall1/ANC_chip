# Gate-level integrity results

These are real Sky130 HD standard-cell netlists exercised through the same
TinyTapeout pins as RTL. The gate side uses Icarus four-state simulation and
functional cell models; it is not SDF timing, extracted STA, DRC/LVS, analog, or
silicon evidence. `chip/dv/gate_campaign/README.md` describes reproduction,
synthesis audits, exact command/hash capture, and provenance.

| Case | RTL result | Gate result | Status |
| --- | --- | --- | --- |
| 32-tap quick seeded | 988 comparisons reported | 988 comparisons reported | **Provisional: RTL fatal after PASS** |
| 32-tap full seeded | 3,162 comparisons reported | 3,162 comparisons reported | **Provisional: RTL fatal after PASS** |
| 50-tap full seeded | 3,574 comparisons reported | 3,574 comparisons reported | **Provisional: RTL fatal after PASS** |
| 32-tap original prime expectation | Fails at first prime status read | Nonzero exit; mismatch details not retained | **Expected-status bug, fixed upstream** |
| 32-tap existing 8,192 golden stream | PASS marker reported | Not run | **Provisional, partial** |
| 100-tap gate simulation | — | Running | **Pending** |
| 40/60/70/80/90-tap quicks | — | Not run | **Pending** |

`afa2114` fixes the vector expectation: after a completed ready poll,
`x_f_valid=1`, so STATUS `0x0d` is correct on every prime read. The original
failure is retained in `report-taps32-orig.json`; it is not treated as a hardware
defect or rewritten into a passing result. Historical JSON verdicts were
produced by a runner that did not reject fatal output after a PASS marker or
require both simulations. They are retained unchanged as historical records,
not clean passes; reruns with the corrected bench and runner are required.
Per-report source hashes and vector provenance remain explicit.

Run host checks:

```sh
python3 -m unittest tests.test_gate_campaign -v
```

Heavy intermediate netlists, binaries and full logs are not committed; report
JSON files retain the original recorded commands, hashes, counts and verdicts.
