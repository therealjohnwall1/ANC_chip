# 16 kHz FEOL DRC attempt — BLOCKED (pinned image unavailable)

Status: **blocked**. No DRC, no control run, and no layout check was executed.
This is not foundry signoff, not a clean DRC result, and not evidence that FEOL
rules pass. The committed experiment's own fail-closed guard stopped it before
any container started.

## What was requested and what happened

The task was to continue physical verification by running the committed,
FEOL-enabled ORFS DRC experiment (`scripts/full_drc.py`) on the packaged
16 kHz layout (`runs/rate-16k/initial/artifacts/6_final.gds.gz`, 32/32 taps,
`span2ms`, 25 MHz, 16 kHz), only if the exact pinned image was locally cached.

The pinned image ID required by the committed script and documentation is
`ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb`
(`localhost/anchor-eda:campaign` at build time). On this host:

- `podman image inspect --format '{{.Id}}' <pinned-id>` exits 125 with
  `image not known`, so the script's identity check cannot pass.
- `podman images -a --no-trunc` lists over 160 images (161 at evidence capture
  on host `raspberrypi-desktop`), including `docker.io/openroad/orfs:latest`
  (`sha256:4553cd3…e007`) but not the pinned image. A different ORFS image is
  **not** a substitute: the script resolves and requires the exact ID by design.
- A read-only search of the local Podman store metadata
  (`vfs-images/`, `vfs-layers/`, `libpod/`) found no record of the pinned ID.
- Nothing was deleted, reset, rebuilt, retagged, or pulled. No container ran.

The script was invoked once with a fresh output directory so that its own
status record would be retained. It created the directory, failed at the image
identity check, and wrote `summary.json` with
`"status": "blocked"`, `"controls": "not-run"`, `"layout": "not-run"`,
exit status 1. `podman` also emits a pre-existing warning that the configured
graph driver `overlay` was overridden by `vfs` from the store database; that
warning was not modified and no storage cleanup was attempted.

## Retained evidence in this directory

| File | Meaning |
| --- | --- |
| `summary.json` | Committed script's fail-closed result: blocked, no checks run. |
| `invocation.stdout.log` | Exact stdout/exit of the committed script invocation. |
| `toolchain-inspect.log` | Host/tool/image inspection commands and outputs, including the missing-ID error and store metadata search. |
| `unittest.log` | `python3 -m unittest discover -s tests -p test_full_drc.py -v` — 5 tests, OK. These are script unit tests, not DRC evidence. |
| `input-inventory.json` | Commit, script/test hashes, compressed GDS hash, declared image ID, and the 12 manifest-verified frozen inputs. |
| `README.md` | This status and recovery note. |

Source facts: repository commit `4dd4db2f7a4ece1e6bf78761f35cd855d8610680`
(clean working tree at inspection time); compressed GDS SHA-256
`d8a8dd019673255125cd85dc0194a33f93818c88c423521f61e5987039060518`
(3,093,252 bytes); manifest configuration `top=tt_um_anchor`, 25 MHz, 16 kHz,
`tap_policy=span2ms`, `w_taps=32`, `shat_taps=32`. Tap policy and layout were
not changed. The 2 ms spans remain preserved.

## Safe, reproducible path to unblock

The runtime is intentionally offline (`--network=none`, `--pull=never`), so the
image cannot be fetched during the run. Restore the **exact** image into the
existing Podman store; do not delete or reset storage and do not weaken the
identity check.

1. On the host that retains the image (the host where the earlier run was
   interrupted, or any host holding the archive), confirm and export it:

   ```sh
   podman image inspect --format '{{.Id}}' ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb
   # must print sha256:ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb
   podman save --format oci-archive \
     -o anchor-eda-campaign.oci.tar \
     ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb
   ```

   (An equivalent trusted `podman image scp` of the same ID is also fine.)
2. Transfer the archive to this host and load it into the existing store;
   then re-verify the resolved ID. Do not retag a different image as pinned.

   ```sh
   podman load -i anchor-eda-campaign.oci.tar
   podman image inspect --format '{{.Id}}' ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb
   # must print sha256:ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb
   ```

   Rebuilding from `containers/Containerfile` is *not* a safe shortcut: apt
   dependencies are resolved at build time, the committed recipe may produce a
   different digest, and the script must refuse any mismatch. If a rebuild is
   the only route, do it in an isolated rootless store, record the new ID, and
   escalate for a new pin rather than editing `IMAGE`, the digests, or the deck.
3. Re-run the committed checks from the repository root with a **new** output
   directory (never reuse this blocked directory):

   ```sh
   python3 -m unittest discover -s tests -p test_full_drc.py -v
   python3 scripts/full_drc.py --output runs/full-drc/pi-16k-feol-20261203-rerun
   ```

   The script controls CPU/memory (`--cpus=2`, `--memory=6g`), disables network,
   pins the image, checks both deck digests, runs deterministic negative/
   positive controls, then reuses the packaged 16 kHz GDS. Keep its full output
   tree and do not waive a failed control or real markers.

## Interpretation limits

Exit 0 (`completed-not-signoff`) would mean only that the deck's controls
behaved as expected and this deck reported no markers on the packaged layout.
The ORFS deck still documents unimplemented rules, named-cell exceptions and
conditionals; this experiment neither repairs nor hides them. It is not
foundry signoff, not a shuttle acceptance claim, and not analog/audio evidence.
LVS, electrical, antenna, timing and functional verification remain separate
evidence and are outside this run.
