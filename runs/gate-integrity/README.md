# Gate-level integrity results

These are real Sky130 HD standard-cell netlists exercised through the same
TinyTapeout pins as RTL. The gate side uses Icarus four-state simulation and
functional cell models; it is not SDF timing, extracted STA, DRC/LVS, analog, or
silicon evidence. `chip/dv/gate_campaign/README.md` describes reproduction,
synthesis audits, exact command/hash capture, and provenance.

## Corrected reruns (2026-12-03, fail-closed runner)

All formerly provisional cases were rerun from source with the corrected bench
and runner (`f094db6`) and the upstream-fixed `vectors.py` (`afa2114`). Image
`localhost/anchor-eda:campaign` was built from `containers/Containerfile`; PDK
functional models were hash-verified into the git-ignored work dir. The podman
graph-driver warning was scoped away with a vfs `CONTAINERS_STORAGE_CONF`,
**not** by filtering error lines in the runner.

| Case | Report | Verdict | Bound evidence |
| --- | --- | --- | --- |
| 32-tap quick seeded | `report-taps32-quick-corrected.json` | **pass** | RTL + gate rc 0, exactly one `GATE_CAMPAIGN_PASS` each, identical 988 comparisons / 1807 commands / 1818 transactions / 2 resets / 112 polls, zero fatal lines, audit rc 0, zero DONT_USE_CELLS, zero power pins |
| 32-tap full seeded | `report-taps32-full-corrected.json` | **pass** | same conditions, 3,162 comparisons / 5,059 commands / 5,344 transactions / 2 resets / 934 polls |
| 50-tap full seeded | `report-taps50-full-corrected.json` | **pass** | same conditions, 3,574 comparisons / 5,811 commands / 6,096 transactions / 2 resets / 970 polls, 75 distinct cells |
| 32-tap existing 8,192 golden stream | `report-taps32-golden-corrected.json` | **pass** | same conditions, 49,484 comparisons / 74,318 commands / 82,492 transactions / 1 reset / 24,608 polls; gate sim 4,933.6 s |

`prime_reads_rewritten` is 0 and `vectors_provenance` is
`no-derivation; see generator hash` in every corrected report: the current
generator already emits `0x0d`, so no in-work mechanical rewrite was applied.
The historical reports recorded different `pins_tb.sv` / `vectors.py` hashes
than the committed files; RTL source hashes match.

## Historical records (not clean passes)

| Case | RTL result | Gate result | Status |
| --- | --- | --- | --- |
| 32-tap quick seeded | 988 comparisons reported, `%Fatal` after PASS | 988 comparisons reported | **Provisional: RTL fatal after PASS** — superseded by corrected pass |
| 32-tap full seeded | 3,162 comparisons reported, `%Fatal` after PASS | 3,162 comparisons reported | **Provisional** — superseded by corrected pass |
| 50-tap full seeded | 3,574 comparisons reported, `%Fatal` after PASS | 3,574 comparisons reported | **Provisional** — superseded by corrected pass |
| 32-tap original prime expectation | Fails at first prime status read | Nonzero exit; mismatch details not retained | **Expected-status bug, fixed upstream** |
| 32-tap existing 8,192 golden stream | PASS marker reported, `%Fatal` after PASS | Not run | **Provisional, partial** — superseded by corrected pass |
| 100-tap gate simulation | — | Interrupted during migration; not run to completion | **Not run — fresh rerun required** |
| 40/60/70/80/90-tap quicks | — | Not run | **Pending** |

The historical "Running" label for the 100-tap case was left over from a job
that was stopped during workspace migration. No verdict, partial pass, or
in-flight evidence should be inferred from it.

`report-taps32-quick-infra-warning.json` is a corrected-run artifact that the
podman storage warning turned into `fail` (both simulations were otherwise clean
with identical counts). It is retained to show why the environment fix matters.

`afa2114` fixes the vector expectation: after a completed ready poll,
`x_f_valid=1`, so STATUS `0x0d` is correct on every prime read. The original
failure is retained in `report-taps32-orig.json`; it is not treated as a
hardware defect or rewritten into a passing result. Historical JSON verdicts
were produced by a runner that did not reject fatal output after a PASS marker
or require both simulations. They are retained unchanged as historical records,
not clean passes. `python3 -m unittest tests.test_gate_campaign -v` now includes
`HistoricalReportAdjudicationTests`, which re-adjudicates each historical report
with the fail-closed rule: all four old "pass" records become `fail`.

Run host checks:

```sh
python3 -m unittest tests.test_gate_campaign -v
```

Heavy intermediate netlists, binaries and full logs are not committed; report
JSON files retain the original recorded commands, hashes, counts and verdicts.
