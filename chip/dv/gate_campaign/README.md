# Gate functional campaign (synthesized netlist, logic only)

Behavioral equivalence between the RTL `tt_um_anchor` wrapper and a real
Sky130 HD standard-cell netlist, simulated pin-for-pin through `pins_tb.sv`.
This campaign covers **logic function only, with zero-delay functional cell
models**. It is not SDF-annotated timing simulation: setup/hold, clock-tree,
and I/O timing signoff are **not run** here (see `chip/syn/campaign/` and the
parent physical workers for extracted-timing work).

## What is new here vs the two existing files

- `pins_tb.sv` — shared true rising-edge bench.
- `vectors.py` — shared command generator (not modified).
- `run_gate.py` — synthesis + audit + vector-derivation + dual-sim orchestrator.
- `README.md` (this file) — **new**: scope, commands, findings.
- `tests/test_gate_campaign.py` — **new**: fast host-only unit tests.

## Prerequisites

- Host: Python 3.10+ (stdlib only), `podman`.
- Container image `localhost/anchor-eda:campaign` (Yosys 0.68+Slang,
  Verilator 5.054, Icarus 11.0, ORFS platform libs).
- PDK functional models `work/pdk/{primitives.v,sky130_fd_sc_hd.v}` fetched
  once from the ciel release (see Supply chain) and hash-pinned in
  `run_gate.py` (`PDK_VERILOG_SHA256`).

## Workspace dependency setup (verified 2026-12-03)

The campaign image is not preloaded in this workspace. It is built from the
repo's pinned Containerfile (ORFS base, Icarus 11, Verilator 5.054 built from
`bbb60a4`), and the PDK functional models are installed into the git-ignored
work area:

```sh
podman build -f containers/Containerfile -t localhost/anchor-eda:campaign .

# PDK archive: sha256 69500f75f639989fb2c01b5fa7347aa5972e80238abb4460a7304fa8de405977
curl -sSL -o /tmp/sky130_fd_sc_hd.tar.zst \
  https://github.com/fossi-foundation/ciel-releases/releases/download/\
sky130-ff08c23db8359afce3f134c454e7930586d0641c/sky130_fd_sc_hd.tar.zst
sha256sum /tmp/sky130_fd_sc_hd.tar.zst
mkdir -p runs/gate-integrity/work/pdk
for v in primitives.v sky130_fd_sc_hd.v; do
  tar --zstd -xOf /tmp/sky130_fd_sc_hd.tar.zst \
    "sky130A/libs.ref/sky130_fd_sc_hd/verilog/$v" \
    > "runs/gate-integrity/work/pdk/$v"
done
sha256sum runs/gate-integrity/work/pdk/*.v   # must equal PDK_VERILOG_SHA256
```

**Podman storage warning is verdict-poisoning.** This host's podman database
uses `vfs` while the default config selects `overlay`, so every `podman run`
emits `level=error msg="User-selected graph driver ... overwritten by vfs"`.
The runner merges stderr into the simulation logs and `parse_pass()` treats any
`level=error` line as a fatal simulator error, so an otherwise clean equivalence
run is recorded as `fail`. Fix the storage config, or scope a vfs config to the
run without touching shared podman state:

```sh
cat >/tmp/podman-storage.conf <<'EOF'
[storage]
driver="vfs"
graphroot="/home/mechanism/.local/share/containers/storage"
runroot="/run/user/1000/containers"
EOF
CONTAINERS_STORAGE_CONF=/tmp/podman-storage.conf python3 \
  chip/dv/gate_campaign/run_gate.py --taps 32 --vectors quick-seeded \
  --out runs/gate-integrity/report-taps32-quick-corrected.json
```

Do not "fix" this by filtering error lines in `parse_pass()`; that would weaken
the fail-closed rule. A run that hits the warning without the override is kept
as `report-taps32-quick-infra-warning.json`.

## Commands (repo root)

```sh
# 32-tap quick contract, RTL + gate (about 15 min, mostly the gate sim)
python3 chip/dv/gate_campaign/run_gate.py --taps 32 \
  --vectors quick-seeded --out runs/gate-integrity/report-taps32-quick.json

# Full seeded contract for a non-power-of-two tap count
python3 chip/dv/gate_campaign/run_gate.py --taps 50 \
  --vectors full-seeded --out runs/gate-integrity/report-taps50-full.json

# Existing 8192 golden vectors, 32 taps (RTL oracle; gate attempted, see
# report for the verdict within the sim timeout)
python3 chip/dv/gate_campaign/run_gate.py --taps 32 \
  --vectors golden --out runs/gate-integrity/report-taps32-golden.json

# Original (un-derived) quick vectors on RTL only, to record the upstream
# prime-valid divergence verbatim
python3 chip/dv/gate_campaign/run_gate.py --taps 32 \
  --vectors original-quick --out runs/gate-integrity/report-taps32-orig.json

# Fast host-only checks (no container, no EDA)
python3 -m unittest tests.test_gate_campaign -v
```

Every heavy container step runs single-job with a 2 GiB cap:
`podman run --rm --cpus=1 --memory=2g --network=none ...`.
Exact argv, logs, durations, and sha256 of every input/output are recorded
in the per-run report JSON. Bulk intermediates (netlists, sim binaries,
full yosys logs) live in `runs/gate-integrity/work/` (git-ignored) with
hashes in the report; compact transcripts + reports are committed.

## Result layout

- `runs/gate-integrity/report-*.json` — historical reports (see their README
  for limitations); new verdicts include `pass`/`fail`/`blocked`/`partial`.
- `runs/gate-integrity/work/synth/taps<N>/` — `synth.ys`, `yosys.log`,
  `net.v`, `audit.ys`, `audit.log`.
- `runs/gate-integrity/work/vec/` — generated `.cmd`/`.json`, derived copies,
  `pins_tb.shim.sv`.
- `runs/gate-integrity/work/sim/taps<N>/` — build/run transcripts.

A `pass` requires ALL of: liberty re-read audit `check -assert -mapped`
clean, zero `DONT_USE_CELLS`, zero power-pin connections, and both the
Verilator RTL sim and Icarus gate sim exiting zero with exactly one
`GATE_CAMPAIGN_PASS`, no fatal/error lines, and identical counts on the same
vector. A skipped side is partial, never a pass. `--skip-synth` is blocked
because existing netlists do not have verified source/tool provenance.

## Known findings (adjudication pending with parent)

1. **Prime-valid expectation (RESOLVED upstream, `afa2114`).** `prime()` used
   to expect `STATUS==0x09` for every prime sample but the last, yet the DUT
   drives the live `x_f_valid` level. Adjudication: the vector expectation was
   the bug, not the hardware — a passing prime poll proves `S_ROUND` completed,
   so `0x0d` is correct on every prime read. `vectors.py` now emits `0x0d`
   unconditionally (with regression test `PrimeStatusVectorTests`). Reports
   with `vectors_provenance: derived-in-work` used the old vectors plus the
   mechanical `derive_prime_valid` rewrite (exact rule + count in each report)
   but are provisional for other reasons; `no-derivation; see generator hash`
   means no correction was applied, not that the generator version is proven.
   Consult the recorded generator hash. No RTL
   change was made.
2. **Watchdog literal shim.** Icarus 11 and Verilator 5.054 both reject the
   sized-literal delay `#64'd40000000000` (`pins_tb.sv:126`); the runner
   compiles a work/ copy with the single token rewritten to `#40000000000`
   (identical 40e9-unit value, never reached). `pins_tb.sv` untouched.
3. **Icarus 11 package-typedef limitation.** Icarus cannot bind package
   parameters in typedef ranges (`globals.sv`), so the RTL side runs on
   Verilator (repo-standard, 2-state — the bench itself notes Verilator is
   not four-state evidence). The gate side is fully four-state including the
   bench's unknown-output monitor. Minimal repro is logged in the campaign
   notes.
4. **PDK archive re-cut.** The ciel tarball's sha256 differs from the image
   build-time provenance. The runner checks the functional model file hashes;
   the archive itself is not retained here.
5. **In-flow yosys `check` vs re-read audit.** In-flow `check` flags driven
   top-level outputs (abc-created cell directions invisible to it); the
   runner's gate is a re-read audit (`read_liberty -lib` + netlist +
   `check -assert -mapped`).

## Non-goals / not-run

Place/route, CTS, extraction, SDF timing sim, DRC/LVS, acoustic or analog
behavior, shuttle-tile math. Those belong to the parent physical workers.
