#!/usr/bin/env bash
# No host EDA installation, privileged mode, devices, or network required.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${ANC_IMAGE:-localhost/anchor-eda:campaign}"
case "${1:-}" in
  build)
    shift
    exec podman build --pull=never -f "$ROOT/containers/Containerfile" \
      -t "$IMAGE" "$@" "$ROOT"
    ;;
  inspect)
    exec podman image inspect "$IMAGE"
    ;;
  "")
    echo "usage: containers/run.sh build | inspect | COMMAND [ARGS...]" >&2
    exit 2
    ;;
esac
exec podman run --rm --network=none \
  --userns=keep-id --user "$(id -u):$(id -g)" \
  --cpus="${ANC_CPUS:-2}" --memory="${ANC_MEMORY:-8g}" --pids-limit=4096 \
  -e HOME=/tmp -e NUM_CORES="${ANC_CPUS:-2}" \
  -v "$ROOT:/work:rw" -w /work "$IMAGE" "$@"
