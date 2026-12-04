# Anchor EDA container

From the repository root:

```sh
containers/run.sh build
containers/run.sh python3 -m scripts.verify_convention
containers/run.sh chip/dv/run_golden.sh demo
containers/run.sh ./run.sh full
python3 scripts/pd_campaign.py --rate 16000 --tap-policy fixed32 \
  --run-dir runs/baseline-16k/physical --target synth
```

The base ORFS image is pinned by digest, and the campaign Python dependencies
are pinned in `requirements.txt`. Verilator 5.054 is built from its pinned
upstream commit because Ubuntu 22.04's simulator predates `--binary`/`--timing`.
Ubuntu packages are resolved at image build
time, not from a snapshot mirror; record the resulting image ID and `dpkg-query`
output in each run's provenance. Reusing that exact built image is stronger
reproducibility than rebuilding its mutable apt dependencies.

Runtime has no network, elevated privileges or hardware access. Only the
repository is mounted. EDA invocations are serialized by the host-side
`runs/.eda-queue.lock` flock, then share the host CPU and memory pool without a
per-container quota. `NUM_CORES` follows the online host CPU count so OpenROAD
can use the available cores. Set `ANC_CPUS` to a positive integer to restore a
CPU quota and matching OpenROAD thread count, or `ANC_MEMORY` to a Podman memory
limit such as `8g` for a memory cap. `ANC_QUEUE_LOCK` can coordinate a different
set of repositories; `ANC_IMAGE` still selects the image.

The flow includes the PDK collateral supplied by the pinned ORFS image, not
an automatically updated host PDK. Record hashes of the actual libraries and
verification decks used. Installed tools do not imply every signoff deck is
available or validated. See `chip/doc/pd_campaign.md` for acceptance criteria.

Additional TT/SS/FF timing libraries are installed under `/opt/anchor-pdk/timing`
from a SHA-256-verified FOSSi Ciel release asset. Their provenance is retained
inside the image. These are supplementary PVT models: compatibility with the
ORFS physical collateral and the RC-analysis assumptions must be checked before
using them as acceptance evidence. The existing platform's typical library,
LEF/GDS/CDL, extraction rules, and DRC/LVS decks are not silently replaced.

`scripts/pd_campaign.py` runs on the host using only Python's standard library
and Podman. It records the exact image ID, source/configuration hashes, tool
inventory and platform file hashes, and invokes EDA only inside the container.
Further stages use the same arguments with `--resume --target floorplan` (or
`place`, `cts`, `route`, `final`, `drc`, `lvs`). Runs capture their RTL/constraints
in `inputs/` before synthesis. Resume uses those frozen inputs and rejects a
modified snapshot, image or configuration; start a new candidate for new RTL.
Raw ORFS intermediates are ignored under `runs/**/work/`. Final report/artifact
packaging and physical acceptance are separate from a successful make target.
