#!/usr/bin/env bash
# Orchestrate a bounded, provenance-captured physical candidate and evaluate it
# for measured hardware violations. Usage:
#   orchestrate_clean_candidate.sh RATE UTILIZATION DENSITY RUN_DIR \
#     [POST_GLOBAL_ROUTE_TCL] [PLACE_SEED]
set -u

RATE="${1:?rate}"
UTIL="${2:?utilization}"
DENS="${3:?density}"
RUN_DIR="${4:?run dir}"
POST_GRT="${5:-}"
SEED="${6:-}"

cd /home/mechanism/projects/ANC_chip
export ANC_CPUS="${ANC_CPUS:-auto}"
export ANC_MEMORY="${ANC_MEMORY:-0}"
export ANC_IMAGE=8f6b11316e9a5bda65fea46e7631454f1f3a3f6806204639e04de1ccb95682ad
R="$(realpath -m --relative-to="$PWD" "$RUN_DIR")"
case "$R" in
  runs/*) ;;
  *) printf 'run directory must be beneath runs/: %s\n' "$R" >&2; exit 2 ;;
esac
C="/work/$R/inputs/config.mk"
W="/work/$R/work"
LOG="$R/orchestration.log"
mkdir -p "$R"
command -v flock >/dev/null || { printf 'flock is required\n' >&2; exit 2; }
exec 9>"$R/.clean-build.lock"
flock -n 9 || { printf 'another clean-build process owns %s\n' "$R" >&2; exit 2; }

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$LOG"; }
stage() {
  local name="$1"; shift
  say "START $name: $*"
  "$@" >"$R/stage-$name.stdout.log" 2>&1
  local rc=$?
  printf '%s\n' "$rc" >"$R/stage-$name.exit"
  say "END   $name: exit=$rc"
  return "$rc"
}

EXTRA=()
[[ -n "$POST_GRT" ]] && EXTRA+=(--post-global-route-tcl "$POST_GRT")
[[ -n "$SEED" ]] && EXTRA+=(--place-seed "$SEED")
COMMON=(python3 scripts/pd_campaign.py --rate "$RATE" --tap-policy span2ms --run-dir "$R" --utilization "$UTIL" --density "$DENS" "${EXTRA[@]}")

say "BEGIN clean-build candidate rate=$RATE util=$UTIL density=$DENS image=$ANC_IMAGE cpus=$ANC_CPUS memory=$ANC_MEMORY"

stage final "${COMMON[@]}" --target final || exit "$?"
stage drc "${COMMON[@]}" --resume --target drc || exit "$?"
stage lvs "${COMMON[@]}" --resume --target lvs || exit "$?"

stage verify containers/run.sh make -C /OpenROAD-flow-scripts/flow \
  DESIGN_CONFIG="$C" WORK_HOME="$W" FLOW_VARIANT=base \
  run RUN_SCRIPT=/work/chip/syn/campaign/verify.tcl RUN_LOG_NAME_STEM=verify || say "WARN verify"

for PVT in tt ss ff; do
  case "$PVT" in
    tt) LIB=sky130_fd_sc_hd__tt_025C_1v80.lib ;;
    ss) LIB=sky130_fd_sc_hd__ss_100C_1v60.lib ;;
    ff) LIB=sky130_fd_sc_hd__ff_n40C_1v95.lib ;;
  esac
  stage "pvt-$PVT" containers/run.sh make -C /OpenROAD-flow-scripts/flow \
    DESIGN_CONFIG="$C" WORK_HOME="$W" FLOW_VARIANT=base \
    LIB_FILES="/opt/anchor-pdk/timing/$LIB" PVT_NAME="$PVT" \
    run RUN_SCRIPT=/work/chip/syn/campaign/pvt.tcl RUN_LOG_NAME_STEM="verify-pvt-$PVT" \
    || say "WARN pvt-$PVT"
done

stage generate-abstract containers/run.sh make -C /OpenROAD-flow-scripts/flow \
  DESIGN_CONFIG="$C" WORK_HOME="$W" FLOW_VARIANT=base generate_abstract || say "WARN abstract"
stage package python3 scripts/physical_reports.py --run-dir "$R" || exit "$?"
stage gate python3 scripts/check_acceptance.py "$R/acceptance.json" || say "WARN acceptance not established; inspect failed and blocked checks"

python3 scripts/check_hardware_clean.py "$R" >"$R/HARDWARE_VERDICT.txt" 2>&1
verdict_rc=$?
say "DONE $(tr '\n' ' ' <"$R/HARDWARE_VERDICT.txt")"
exit "$verdict_rc"
