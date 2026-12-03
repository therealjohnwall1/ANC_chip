# Physical evidence reports: packaging adapter contracts

> Current strict-gate limitation: complete acceptance is deliberately
> unavailable. A hashed file and a self-declared verdict are not typed
> execution evidence. No complete-signoff or functional evidence adapter is
> implemented, so the gate rejects even otherwise passing checks. Do not
> change `physical_signoff` to `established` to bypass this limitation.
>
> A clean cached DRC database is blocked for complete DRC because FEOL is
> disabled. A positive LVS log is blocked because it is not bound by its own
> execution to the GDS, concatenated schematic and library CDL, deck, tool,
> exit code, and result. ODB diagnostics cannot repair that absence.
> PVT reports are blocked even with the expected liberty hashes until the
> library actually loaded into STA is independently established. Extracted
> timing requires both annotation summaries, zero partial annotations, and
> currently zero unannotated drivers: the old fanout classification does not
> prove input, output, and clock sink coverage. Failures remain failures.
>
> The historical descriptions below describe the earlier narrower adapter
> and are superseded wherever they claim these blocked checks pass. The
> observed 30 kHz electrical violations and 25/30 kHz SPI throughput failures
> are not acceptance passes. No new physical runs are implied.

Strict, narrow assessment of one ORFS physical run of the full
`tt_um_anchor` wrapper in Sky130 HD at 25 MHz (40 ns). The adapter
(`scripts/physical_reports.py`, driven by `chip/syn/campaign/verify.tcl` and
the optional `chip/syn/campaign/pvt.tcl`) packages reports and artifacts and
assigns pass/fail/blocked/not-run verdicts. It runs no EDA itself and needs
only the Python standard library.

This is a standalone digital-block assessment, not shuttle acceptance, audio
performance evidence, or silicon measurement. Physical signoff is
not established by this adapter; `acceptance.json` always records
`"physical_signoff": "not-established"`.

## Files and responsibilities

| File | Role |
| --- | --- |
| `chip/syn/campaign/verify.tcl` | Read-only OpenROAD verification of final results. Hashes `6_final.odb/sdc/spef` (fatal if absent), plus `6_final.gds/cdl` (non-fatal LVS binding), checks floorplan/power/routed-diagnostics/extracted-STA/electrical/antenna, writes `verify.tsv`. |
| `chip/syn/campaign/pvt.tcl` | Optional read-only single-corner extracted STA per PVT corner (`PVT_NAME=tt\|ss\|ff`), writes `verify-pvt-<corner>.tsv`. Same SPEF, one RC corner; not full multi-corner max/min RC. |
| `chip/syn/campaign/parasitic_coverage.tcl` | Classifies every unannotated driver by final-netlist fanout; timed/unknown drivers are never waived. |
| `scripts/physical_reports.py` | Read-only packager/assessor. Copies raw reports, final artifacts, and provenance; parses KLayout DRC/LVS databases and logs; enforces hash binding; emits `acceptance.json`, `reports/physical/summary.md`, `inventory.json`. |
| `scripts/test_physical_reports.py` | 26 runnable stdlib unit tests over synthetic fixtures. No EDA, no container, no real artifacts. |
| `scripts/check_acceptance.py` | Separate fail-closed gate over `acceptance.json`. Packaging success is not acceptance. |

Only the four owned files above (plus this doc) may change under this
assignment; the runner (`scripts/pd_campaign.py`), the gate, the flow, the
container, and the RTL are out of scope.

## Exact invocations (repository root)

Unit tests (no container):

```sh
python3 scripts/test_physical_reports.py
python3 -m unittest scripts.test_physical_reports
```

Read-only verification inside the pinned container
(`localhost/anchor-eda:campaign`, image ID
`ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb`;
run only after `final`, `drc`, and `lvs` targets exist for the run):

```sh
R=run-dir # e.g. runs/baseline-16k/initial-physical
C=/work/$R/inputs/config.mk
W=/work/$R/work
containers/run.sh make -C /OpenROAD-flow-scripts/flow \
  DESIGN_CONFIG=$C WORK_HOME=$W FLOW_VARIANT=base \
  run RUN_SCRIPT=/work/chip/syn/campaign/verify.tcl RUN_LOG_NAME_STEM=verify

# Generate the CDL and run layout checks before packaging. Running verify again
# after this step also binds its GDS/CDL hashes to the completed LVS inputs.
containers/run.sh make -C /OpenROAD-flow-scripts/flow \
  DESIGN_CONFIG=$C WORK_HOME=$W FLOW_VARIANT=base drc lvs
containers/run.sh make -C /OpenROAD-flow-scripts/flow \
  DESIGN_CONFIG=$C WORK_HOME=$W FLOW_VARIANT=base \
  run RUN_SCRIPT=/work/chip/syn/campaign/verify.tcl RUN_LOG_NAME_STEM=verify
```

Optional per-corner PVT STA (one invocation per corner; `LIB_FILES` selects
that corner's Ciel liberty, `PVT_NAME` names the outputs):

```sh
for PVT in tt ss ff; do
  case $PVT in
    tt) LIB=sky130_fd_sc_hd__tt_025C_1v80.lib ;;
    ss) LIB=sky130_fd_sc_hd__ss_100C_1v60.lib ;;
    ff) LIB=sky130_fd_sc_hd__ff_n40C_1v95.lib ;;
  esac
  containers/run.sh make -C /OpenROAD-flow-scripts/flow \
    DESIGN_CONFIG=$C WORK_HOME=$W FLOW_VARIANT=base \
    LIB_FILES=/opt/anchor-pdk/timing/$LIB \
    PVT_NAME=$PVT \
    run RUN_SCRIPT=/work/chip/syn/campaign/pvt.tcl RUN_LOG_NAME_STEM=verify-pvt-$PVT
done
```

Package and assess (host, stdlib only), then gate:

```sh
python3 scripts/physical_reports.py --run-dir $R [--variant base]
python3 scripts/check_acceptance.py $R/acceptance.json
```

Packaging exit 0 means packaging succeeded. Only `check_acceptance.py` exit 0
means the evidence passes; functional checks stay `not-run` until the campaign
owner integrates golden/RTL/closed-loop/throughput evidence.

## Check contracts

`verify.tsv` fields are strict `key\tvalue` lines (`schema_version 1`,
`complete 1` required; duplicate keys rejected). Every verdict needs the ODB,
SDC, and SPEF hashes to match the packaged final files, `top tt_um_anchor`,
and exactly one 40 ns clock; otherwise every check is `blocked`.

- `floorplan`: die/core bounds, cells placed inside core, signal pins placed
  inside die, `check_placement` clear. Otherwise `failed` (geometry) or
  `blocked` (checker/API error).
- `power_connectivity`: typed supply nets must all pass `check_power_grid`
  with no null supply ITerms and both POWER and GROUND nets present.
- `routed_connectivity`: ODB `design_is_routed`/disconnected flags are
  negative evidence only (`failed` when negative). A `passed` verdict
  requires a positive full-layout LVS match **bound** to the packaged
  `6_final.gds`/`6_final.cdl` (see LVS section). Wire presence alone never
  passes. A positive LVS that is not bound stays `blocked`.
- `extracted_setup` / `extracted_hold`: worst slack and violating-endpoint
  counts from the final SPEF/SDC, **plus** mandatory SPEF-annotation
  coverage: `verify-parasitics.rpt` must exist. Every unannotated driver is
  classified by `parasitic_coverage.tcl` against the final netlist. External
  input ports and outputs with zero input loads are documented and do not block;
  all timed fanout must be annotated. Unknown drivers/nets, timed unannotated
  fanout, a count mismatch, or a missing/malformed coverage report blocks the
  checks. Partial annotations are disclosed, never silently accepted as full;
  proven violations stay `failed` regardless of coverage state.
- `unconstrained_paths` (`check_setup`), `electrical` (slew/capacitance/
  fanout violators), `antenna` (LEF-rule violations): direct pass/fail from
  the loaded collateral; `blocked` when rules or APIs are unavailable.
- `drc`: counts actual markers (`<item>` elements) in the KLayout report
  database `6_drc.lyrdb`. Zero markers pass; any markers fail; a missing
  database is `not-run`; malformed/unsupported databases `block`. Counts are
  never filtered, waived, or excerpted.
- `lvs`: exactly one `INFO : Congratulations! Netlists match.` line, no
  `ERROR`/`FATAL`/traceback lines, and no `converge_merge did not
  stabilize` warning. Anything else is `failed` (explicit mismatch) or
  `blocked`.
- `pvt_setup_<corner>` / `pvt_hold_<corner>` (tt/ss/ff): same binding and
  annotation rules as base extracted STA, read from
  `verify-pvt-<corner>.tsv` plus `verify-pvt-<corner>-parasitics.rpt`.
  Absent corner files are `not-run`, never a pass. Scope is labeled
  single-SPEF/single-RC per corner (see PVT section).
- Functional checks (`golden`, `rtl_dv`, `closed_loop`,
  `datapath_throughput`, `spi_throughput`, `synthesized_behavior`) are always
  `not-run` from this adapter; the campaign gatekeeper integrates them.

Metrics come only from `1_2_yosys.json` / `6_report.json` (finite,
positive areas/counts; duplicate JSON keys and non-finite sentinels
rejected). Packaging refuses to overwrite an existing
`acceptance.json`/`artifacts`/`reports/physical` tree and rejects manifest
tap-policy mismatches or modified frozen inputs.

## DRC deck coverage (no masking, limits labeled)

The cached ORFS Sky130 deck (`platforms/sky130hd/drc/sky130hd.lydrc`,
sha256 `029722ea…772f`) is configured `FEOL = false`, `BEOL = true`,
`OFFGRID = true` with `backend_flow = AL`. A zero-marker result therefore
covers BEOL plus manufacturing grid/angle rules only; FEOL is **not**
checked. Every DRC verdict carries the scope
`"Available ORFS deck, not foundry signoff; inspect deck options"`, and
`acceptance.json` limitations repeat the FEOL exclusion. Review the deck
options per run from the packaged `toolchain.log` platform file hashes plus
the deck sha above; any deck change requires re-verification, never a
quiet re-label.

## LVS verdict and routed-connectivity evidence

The flow LVS target compares `$(RESULTS_DIR)/6_final.gds` against
`objects/6_final_concat.cdl` (which is `results/6_final.cdl` concatenated
with the platform `cdl/sky130hd.cdl`), using the cached deck
(`platforms/sky130hd/lvs/sky130hd.lylvs`, sha256 `d2d231d7…8b90`). The deck
connects LI through M5 (plus vias) and extracts MOS devices, joining
nets across that full metal stack.

A passing verdict is therefore geometric connectivity evidence, not wire
presence: an open signal net extracts as two separate nets and mismatches
the schematic netlist, so `Netlists match` proves every schematic net is
continuously connected in the layout **as seen by this extractor**. The
adapter upgrades `routed_connectivity` to `passed` only when all of the
following hold:

1. `verify.tsv` reports no unrouted/disconnected nets (negative ODB evidence
   clean — a failure here stays `failed` even with a passing LVS),
2. exactly one positive KLayout verdict with no errors and converged device
   folding,
3. `verify.tsv`'s `gds_sha256`/`cdl_sha256` match the packaged final
   `6_final.gds`/`6_final.cdl` (non-empty), binding the verdict to this
   run's final layout and netlist (platform CDL half is hashed in
   `toolchain.log`).

The verdict scope records the limits: single extraction corner, fidelity of
the available (non-foundry) deck, and no DRC/electrical signoff implied.
Wire-presence or ODB flags alone never pass. `.odb`/`.db` files are hashed
but intentionally not packaged (not portable evidence artifacts).

## PVT STA: three single-RC corners, not full max/min RC

Supplementary libraries installed from the pinned FOSSi Ciel release
(`sky130-ff08c23db8359afce3f134c454e7930586d0641c`, archive sha256
`69500f75…405977`) live at `/opt/anchor-pdk/timing`:

| Corner file | Operating point |
| --- | --- |
| `sky130_fd_sc_hd__tt_025C_1v80.lib` | 25 °C, 1.80 V |
| `sky130_fd_sc_hd__ss_100C_1v60.lib` | 100 °C, 1.60 V |
| `sky130_fd_sc_hd__ff_n40C_1v95.lib` | −40 °C, 1.95 V |

Compatibility against the platform collateral was checked read-only in the
pinned container **before** use, and must be re-checked if any library,
LEF, or netlist changes:

- Identical cell-name sets (452 cells each) across the platform TT liberty
  and all three Ciel liberties (`diff` of sorted cell lists: empty).
- Identical pin-statement histograms between platform TT and Ciel TT
  (`diff`: empty); sampled `sky130_fd_sc_hd__dfxtp_1` exposes
  `CLK D Q` plus `VGND VNB VPB VPWR` in all four libraries.
- Area and pin geometry still come from the unchanged platform LEF
  (`sky130_fd_sc_hd_merged.lef`); only delay/power values vary by corner,
  as intended. The TT corner should sanity-track the base STA.
- Binding proof for the cells actually used: a corner run links
  `6_final.odb` against that corner's liberty, so link success plus the
  per-run used-cell check below is the compatibility evidence.
  Before citing PVT, list cells in the final netlist and confirm each is
  in the corner liberty, e.g.
  `grep -oE 'sky130_fd_sc_hd__[a-z0-9_]+' <results>/6_final.v | sort -u`.

Each PVT run re-reads the **same single extracted** `6_final.spef`, so the
three corners vary PVT libraries only — one RC corner, not full
multi-corner max/min RC extraction. Every PVT verdict and this doc's scope
strings say so explicitly; label any downstream use the same way.

## Current status and limits

- The parent's initial full-wrapper run is still resolving route
  violations: no physical build exists for this assignment, so no
  `verify.tsv`, DRC/LVS, or PVT evidence has been produced or packaged
  here. All physical checks are `not-run`/`blocked` until integrated.
- Functional checks remain `not-run` until the campaign owner integrates
  them; `check_acceptance.py` fails closed on them by design.
- Tcl scripts were reviewed against the pinned container's live APIs
  (`read_liberty -corner`, `read_spef -corner`, `report_checks`,
  `report_parasitic_annotation`, `sta::worst_slack`,
  `sta::endpoint_violation_count`, slew/capacitance/fanout counters) but
  have not been executed end-to-end; first integrated run owns any API
  drift.
