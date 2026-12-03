#!/usr/bin/env bash
set -euo pipefail
# ORFS supplies its own tool locations; keep the campaign's Python first.
source /OpenROAD-flow-scripts/env.sh
export PATH="/opt/anchor-venv/bin:/opt/anchor-verilator/bin:$PATH"
export PYTHONPATH="/work:/work/chip/dv${PYTHONPATH:+:$PYTHONPATH}"
export MPLBACKEND=Agg
exec "$@"
