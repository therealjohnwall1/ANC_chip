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
# The mounted .git file can refer to a host-only clone. Supply non-secret
# provenance from the host instead of failing inside the container.
SOURCE_COMMIT="$(git -C "$ROOT" rev-parse HEAD)"

# Serialize EDA invocations through a host-side queue, then let the active job
# use the shared host CPU/memory pool. Set ANC_CPUS to a positive integer to
# restore a CPU quota, ANC_MEMORY to a Podman memory limit for a memory cap, or
# ANC_QUEUE_LOCK to coordinate a different set of repositories.
CPUS="${ANC_CPUS:-auto}"
MEMORY="${ANC_MEMORY:-0}"
if [[ "$CPUS" == auto ]]; then
  NUM_CORES="$(getconf _NPROCESSORS_ONLN)"
  CPU_ARGS=()
elif [[ "$CPUS" =~ ^[1-9][0-9]*$ ]]; then
  NUM_CORES="$CPUS"
  CPU_ARGS=(--cpus="$CPUS")
else
  echo "ANC_CPUS must be auto or a positive integer" >&2
  exit 2
fi
if [[ "$MEMORY" == 0 ]]; then
  MEMORY_ARGS=()
else
  MEMORY_ARGS=(--memory="$MEMORY")
fi
QUEUE_LOCK="${ANC_QUEUE_LOCK:-$ROOT/runs/.eda-queue.lock}"
mkdir -p "$(dirname "$QUEUE_LOCK")"
exec 9>"$QUEUE_LOCK"
flock 9
exec podman run --rm --network=none \
  --userns=keep-id --user "$(id -u):$(id -g)" \
  "${CPU_ARGS[@]}" "${MEMORY_ARGS[@]}" --pids-limit=4096 \
  -e HOME=/tmp -e NUM_CORES="$NUM_CORES" \
  -e ANC_SOURCE_COMMIT="$SOURCE_COMMIT" \
  -e ANC_CONTAINER_DIGEST="$IMAGE" \
  -v "$ROOT:/work:rw" -w /work "$IMAGE" "$@"
