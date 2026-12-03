# Functional evidence import (simulation only)

`scripts/functional_evidence.py` supplies narrowly typed importers, not a
signoff decision or a replacement for `check_acceptance.py`. Call:

```python
import_spi(manifest_path, manifest_sha256, report_path, report_sha256,
           check="spi_throughput", source_root=repository_root)
inspect_historical_gate(report_path, report_sha256)
inspect_host_stress(report_path, report_sha256, rate_hz)
```

Each returns a JSON-serializable `anc.functional-evidence.v1` object with
`check`, `status` (`passed`, `failed`, `blocked`), `reason`, and simulation
`scope`. A successful SPI result additionally gives the method, rate, taps,
seed, sample count, and immutable report, manifest, build-log and simulation
artifact path/digest pairs. Paths are the supplied local paths, not the
report-relative paths expected by the current acceptance checker. A caller
must package artifacts and revalidate paths and digests if moving them.

Both expected manifest/report digests must come from an independently frozen
inventory, not from untrusted reports. The SPI importer supports only the
existing `spi_campaign` model and `spi_throughput` or `closed_loop` check names.
It compares all ten physical frozen RTL files with the simulation source hashes
and actual source files, validates the frozen physical config and constraint
hashes and per-rate span2ms configuration, validates artifact hashes and build
and simulation commands/logs, then independently replays every trace row and
final weights with the pinned integer reference model. It reconstructs seed,
stimulus, secondary path, cadence and deadline. The build entry for the selected
tap count must include `log_sha256` for `.build/tN/build.log`; the report's
`source.checksums` must include `chip/dv/campaign/reference.py`. Existing SPI
reports lack these fields and are therefore blocked even at 16 kHz. They must
not be retroactively asserted to have captured this missing provenance.

The passing result is **only this particular SPI simulation**: even if named
`closed_loop`, it does not establish the full multi-scenario stress coverage,
golden regression, synthesized behavior, or physical chip operation. The caller
must enforce its own coverage and minimum sample-count policy. Three samples
in the unit test are only an importer fixture, not acceptance coverage.
The importer never accepts a bare trace as verified, a gate JSON as an SPI
report, or an older golden/RTL log as bound to a new physical implementation.
The historical stress and gate helpers are diagnostics, not positive
acceptance adapters. Gate JSON's false PASS/fatal and skipped simulations are
explicitly blocked. Additional adapters and fresh, fully captured runs are
needed for golden, RTL DV, broad stress, and gate/equivalence evidence.

Hashes establish integrity against the supplied inventory, not authenticity or
proof that a simulator actually ran. This interface assumes a trustworthy
runner and independently frozen provenance; it cannot detect a party that
fabricates a complete internally consistent run and inventory. It neither
validates physical signoff nor overrides the conservative acceptance checker.

Run host tests with `python3 -m unittest scripts.test_functional_evidence -v`.
