#!/usr/bin/env bash
# Run from any directory; all builds are private and removed on exit.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)"
BUILD_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/anc-startup.XXXXXX")"
trap 'rm -rf -- "$BUILD_ROOT"' EXIT

if (($# == 0)); then
  set -- 32 40 50 60 70 80 90 100
fi

for taps in "$@"; do
  case "$taps" in
    32|40|50|60|70|80|90|100) ;;
    *) echo "unsupported campaign tap count: $taps" >&2; exit 2 ;;
  esac
  echo "=== poisoned-history startup ANC_TAP_LEN=$taps ==="
  verilator --binary -j 2 --timing --timescale 1ns/1ps --top-module startup_tb \
    --Mdir "$BUILD_ROOT/tap-$taps" -DANC_TAP_LEN="$taps" \
    "$ROOT/chip/rtl/pkg/globals.sv" "$ROOT/chip/rtl/sample_in.sv" \
    "$ROOT/chip/rtl/regfile.sv" "$ROOT/chip/rtl/s_hat_fir.sv" \
    "$ROOT/chip/dv/startup_campaign/startup_tb.sv"
  "$BUILD_ROOT/tap-$taps/Vstartup_tb"
done
