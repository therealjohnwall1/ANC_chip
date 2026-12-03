# 16 kHz SPI replay with provenance

The container run at source commit `50bfe45` used:

```
containers/run.sh python3 chip/dv/spi_campaign/run.py --samples 256 --rates 16 --out runs/spi-throughput/bound-16k-replay
```

The 32-tap, 256-sample simulation passed. `scripts.functional_evidence.import_spi`
replayed its trace and final weights against the pinned integer model, verified
deadlines and captured hashes, and matched the RTL hashes to
`runs/rate-16k/initial/manifest.json`.

For that local check, the manifest SHA-256 was
`8a55519bd31bdb03e8377833ecb96ddad54df3a46ac1947287270663aa99626c`
and the report SHA-256 was
`d4f66f5b341d1bacc5a82f2755b2bdc0331365c1d039ea14b6850330067be2a7`.
These digests were calculated locally, not provided by an independently frozen
inventory. The check is simulation evidence, not acceptance or physical signoff.
The build log is retained; generated executables and other build products are not.
