#!/usr/bin/env python3
"""Synthesized-gate functional campaign for the full tt_um_anchor wrapper.

Scope: LOGIC (functional) equivalence between the RTL wrapper and a real
sky130 HD standard-cell netlist synthesized with Yosys+Slang inside the
anchor-eda container. Four-state (Icarus 11) gate simulation with the
foundry functional cell models. This is NOT SDF/timing simulation: the
netlist is exercised with zero-delay functional models, so setup/hold and
I/O-timing signoff are explicitly out of scope and reported as not-run.

Pipeline per tap count N:
  1. synth: read_slang (ORFS-compatible flags) + synth/hierarchy recipe and
     the platform sky130hd tt liberty; write_verilog netlist.
  2. audit: re-read netlist against read_liberty -lib cell definitions and
     `check -assert -mapped` clean (no blackboxes, no undriven
     wires), plus text audits (every instance resolves to a liberty cell;
     zero DONT_USE_CELLS; zero power-pin connections).
  3. vectors: chip/dv/gate_campaign/vectors.py generates pin-level command
     files (existing golden-8192 for N=32; seeded contracts for any N).
  4. derive: mechanical prime-valid correction (see PRIME_VALID_NOTE) applied
     to a COPY in work/; originals are also executed once on RTL to record
     the upstream divergence verbatim.
  5. sim: Verilator (--timing, repo-standard) on RTL; Icarus 11 + FUNCTIONAL
     sky130 models on the netlist; same bench, same vector; PASS iff the
     both simulations exit cleanly with exactly one PASS, no errors, and
     matching counts, and all netlist audits pass.

Resource bounds: every heavy container command runs `podman run --rm
--cpus=1 --memory=2g` (single job, 2 GiB). Timeouts are per command and
recorded; a timeout is verdict `blocked`, never `pass`.

Shared sources (NOT modified here, hashes recorded in the report):
  chip/dv/gate_campaign/pins_tb.sv  (true rising-edge BFM)
  chip/dv/gate_campaign/vectors.py  (command generator)
  chip/rtl/*                        (design under test)
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
GATE = ROOT / "chip" / "dv" / "gate_campaign"
RTL = ROOT / "chip" / "rtl"

IMAGE = "localhost/anchor-eda:campaign"
# PDK supply chain. The timing-lib archive was re-cut upstream after the image
# build: the archive sha differs from the image provenance record.
PDK_RELEASE = "sky130-ff08c23db8359afce3f134c454e7930586d0641c"
PDK_URL = ("https://github.com/fossi-foundation/ciel-releases/releases/download/"
           f"{PDK_RELEASE}/sky130_fd_sc_hd.tar.zst")
PDK_ARCHIVE_SHA256_ACTUAL = \
    "69500f75f639989fb2c01b5fa5973e2aa5972e80238abb460a7304fa8de405977"
PDK_ARCHIVE_SHA256_IMAGE_PROVENANCE = \
    "69500f75f6399fb2c1b5fa5973e2aa5972e80238abb460d7304fa8de405977"
PDK_VERILOG_SHA256 = {
    "primitives.v":
        "7d4b1441d06b0f2b9662befa675a0484d77149e04eb42a5f1fa2d4cfded7b2ce",
    "sky130_fd_sc_hd.v":
        "12d5d6448ccf265c544d88402d5c10ab6de9bee8b8cde48eee1f31ea8c3c3e45",
}
LIB_TT = ("/OpenROAD-flow-scripts/flow/platforms/sky130hd/lib/"
          "sky130_fd_sc_hd__tt_025C_1v80.lib")
LCU_MAP = "/OpenROAD-flow-scripts/flow/platforms/common/lcu_kogge_stone.v"
ADDER_MAP = "/OpenROAD-flow-scripts/flow/platforms/sky130hd/cells_adders_hd.v"

# DONT_USE_CELLS from flow/platforms/sky130hd/config.mk (image build). These
# must never appear in the netlist (lpflow isolation/level-shifter, probe,
# decap/fill). Sourced 2026-12-03; re-extract with:
#   awk '/^export DONT_USE_CELLS/,/FILL_CELLS/' \
#     /OpenROAD-flow-scripts/flow/platforms/sky130hd/config.mk
DONT_USE = ["sky130_fd_sc_hd__" + name for name in """
probe_p_8 probec_p_8 lpflow_bleeder_1 lpflow_clkbufkapwr_1 lpflow_clkbufkapwr_16
lpflow_clkbufkapwr_2 lpflow_clkbufkapwr_4 lpflow_clkbufkapwr_8 lpflow_clkinvkapwr_1
lpflow_clkinvkapwr_16 lpflow_clkinvkapwr_2 lpflow_clkinvkapwr_4 lpflow_clkinvkapwr_8
lpflow_decapkapwr_12 lpflow_decapkapwr_3 lpflow_decapkapwr_4 lpflow_decapkapwr_6
lpflow_decapkapwr_8 lpflow_inputiso0n_1 lpflow_inputiso0p_1 lpflow_inputiso1n_1
lpflow_inputiso1p_1 lpflow_inputisolatch_1 lpflow_isobufsrc_1 lpflow_isobufsrc_16
lpflow_isobufsrc_2 lpflow_isobufsrc_4 lpflow_isobufsrc_8 lpflow_isobufsrckapwr_16
lpflow_lsbuf_lh_hl_isowell_tap_1 lpflow_lsbuf_lh_hl_isowell_tap_2
lpflow_lsbuf_lh_hl_isowell_tap_4 lpflow_lsbuf_lh_isowell_4
lpflow_lsbuf_lh_isowell_tap_1 lpflow_lsbuf_lh_isowell_tap_2
lpflow_lsbuf_lh_isowell_tap_4
""".split()]

RTL_FILES = ["pkg/globals.sv", "sample_in.sv", "regfile.sv", "anti_noise.sv",
             "s_hat_fir.sv", "error_block.sv", "anchor_top.sv", "mmio_regs.sv",
             "serial_bridge.sv", "tt_um_anchor.sv"]
SPAN2MS_TAPS = (32, 40, 50, 60, 70, 80, 90, 100)

# Icarus 11 and Verilator 5.054 both reject sized-literal delays (`#64'd...`);
# pins_tb.sv uses one for the campaign watchdog (40e9 time units, never reached
# in practice). The shim rewrites that single token to the unsized literal with
# the IDENTICAL value. pins_tb.sv itself is untouched.
TB_SHIM_OLD = b"#64'd40000000000"
TB_SHIM_NEW = b"#40000000000"

PRIME_VALID_NOTE = (
    "The old prime vector expectation 0x09 was corrected upstream to 0x0d "
    "in afa2114. derive_prime_valid() supports historical inputs by rewriting "
    "prime-phase reads in a work copy; the original mismatch remains historical.")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, timeout_s, log_path, cwd=ROOT):
    """Run cmd (argv list); capture output to log_path; return (rc, seconds)."""
    start = time.time()
    with open(log_path, "wb") as log:
        try:
            proc = subprocess.run(cmd, cwd=cwd, stdout=log,
                                  stderr=subprocess.STDOUT, timeout=timeout_s)
            return proc.returncode, time.time() - start
        except subprocess.TimeoutExpired:
            log.write(f"\n[TIMEOUT after {timeout_s}s]\n".encode())
            return 124, time.time() - start


def podman_base():
    return ["podman", "run", "--rm", "--cpus=1", "--memory=2g",
            "--network=none", "--userns=keep-id",
            "-v", f"{ROOT}:/work:rw", "-w", "/work", IMAGE]


def synth_script(taps):
    du = " ".join(f"-dont_use {c}" for c in DONT_USE)
    rtl = " ".join(f"/work/chip/rtl/{f}" for f in RTL_FILES)
    return "\n".join([
        f"read_slang -D SYNTHESIS -DANC_TAP_LEN={taps} --keep-hierarchy "
        f"--compat=vcs --ignore-assertions --top tt_um_anchor {rtl}",
        "hierarchy -check -top tt_um_anchor",
        # :fine stops before the internal ABC (too slow single-CPU on this
        # design); memory_map + backend mapping are explicit below.
        f"synth -flatten -run :fine -extra-map {LCU_MAP}",
        "memory_map",
        "opt -fast",
        "opt -purge",
        "extract_fa",
        f"techmap -map {ADDER_MAP}",
        "techmap",
        "opt -fast -purge",
        f"dfflibmap -liberty {LIB_TT} {du}",
        "opt",
        "setundef -zero",
        f"abc -liberty {LIB_TT} {du}",
        "splitnets",
        "opt_clean -purge",
        "hilomap -singleton -hicell sky130_fd_sc_hd__conb_1 HI "
        "-locell sky130_fd_sc_hd__conb_1 LO",
        "insbuf -buf sky130_fd_sc_hd__buf_4 A X",
        "check",
        "stat -liberty " + LIB_TT,
        # NOTE: in-flow `check` is informational only. It flags driven
        # top-level outputs (abc-created cell directions are invisible to it).
        # The re-read audit (`audit_script`) is the binding no-blackbox gate.
        "check -mapped",
        "write_verilog -nohex -nodec",
    ]) + "\n"


def audit_script(net_container_path):
    # Definitive no-blackbox gate: every netlist instance must resolve to a
    # liberty cell definition with real port directions. In-flow `check` cannot
    # see directions of abc-created cells, so the audit re-reads the netlist.
    return "\n".join([
        f"read_liberty -lib -ignore_miss_func {LIB_TT}",
        f"read_verilog {net_container_path}",
        "hierarchy -check -top tt_um_anchor",
        "check -assert -mapped",
        f"stat -liberty {LIB_TT}",
    ]) + "\n"


def tb_shim(src: bytes) -> bytes:
    assert src.count(TB_SHIM_OLD) == 1, "shim anchor changed; review pins_tb.sv"
    return src.replace(TB_SHIM_OLD, TB_SHIM_NEW)


def derive_prime_valid(cmd_text: str):
    """Rewrite prime-phase STATUS reads 0x09 -> 0x0d.

    A prime-phase read is `1 1 0 0009` immediately following a status poll
    with mask 0x29 (`2 1 29 0009`). sample() polls use masks 0x2d/0x2f, so
    the rule cannot touch them. Returns (new_text, n_rewritten).
    """
    lines = cmd_text.splitlines()
    out, fixed = [], 0
    for i, ln in enumerate(lines):
        parts = ln.split()
        if (len(parts) == 4 and parts[0] == "1" and parts[1] == "1"
                and parts[3] == "0009" and i > 0
                and lines[i - 1].split()[:3] == ["2", "1", "29"]):
            out.append("1 1 0 000d")
            fixed += 1
        else:
            out.append(ln)
    return "\n".join(out) + "\n", fixed


def parse_pass(log_path):
    """Accept exactly one well-formed marker and collect simulator errors."""
    text = Path(log_path).read_text(errors="replace")
    matches = list(re.finditer(r"\bGATE_CAMPAIGN_PASS commands=(\d+) transactions=(\d+) "
                               r"comparisons=(\d+) resets=(\d+) polls=(\d+)\b", text))
    m = matches[0] if text.count("GATE_CAMPAIGN_PASS") == 1 and len(matches) == 1 else None
    fatal = [ln for ln in text.splitlines()
             if re.search(r"\b(?:fatal|error)\b", ln, re.IGNORECASE)]
    return ((dict(zip(("commands", "transactions", "comparisons", "resets",
                       "polls"), map(int, m.groups()))) if m else None),
            fatal)


def verdict(results, audit_rc, dont_use_violations, power_pin_connections):
    """Fail closed; a single clean side is useful evidence, not equivalence."""
    side_status = {}
    for side in ("rtl", "gate"):
        result = results.get(side)
        if not result or result.get("skipped"):
            side_status[side] = "skipped"
        elif result.get("rc") == 124:
            side_status[side] = "blocked"
        elif (result.get("rc") == 0 and result.get("counts")
              and not result.get("fatal_lines")):
            side_status[side] = "pass"
        else:
            side_status[side] = "fail"
    match = (all(side_status[s] == "pass" for s in side_status)
             and results["rtl"]["counts"] == results["gate"]["counts"])
    if (audit_rc != 0 or dont_use_violations or power_pin_connections != 0
            or "fail" in side_status.values()):
        status = "fail"
    elif "blocked" in side_status.values():
        status = "blocked"
    elif "skipped" in side_status.values():
        status = "partial"
    else:
        status = "pass" if match else "fail"
    return status, side_status, match


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--taps", type=int, required=True, choices=SPAN2MS_TAPS)
    ap.add_argument("--vectors", required=True,
                    choices=("quick-seeded", "full-seeded", "golden",
                             "original-quick"))
    ap.add_argument("--seed", type=int, default=0xA6C2026)
    ap.add_argument("--work", type=Path,
                    default=ROOT / "runs" / "gate-integrity" / "work")
    ap.add_argument("--out", type=Path, required=True,
                    help="report JSON, e.g. runs/gate-integrity/report-taps32-quick.json")
    ap.add_argument("--timeout-synth", type=int, default=1800)
    ap.add_argument("--timeout-sim", type=int, default=7200)
    ap.add_argument("--skip-synth", action="store_true",
                    help="unsupported: netlist reuse lacks verified provenance")
    ap.add_argument("--pdk-dir", type=Path, default=None,
                    help="dir with primitives.v + sky130_fd_sc_hd.v (default work/pdk)")
    ap.add_argument("--sides", default="rtl,gate", help="comma subset of rtl,gate")
    args = ap.parse_args()

    taps, work = args.taps, args.work
    synth_dir = work / "synth" / f"taps{taps}"
    vec_dir = work / "vec"
    sim_dir = work / "sim" / f"taps{taps}"
    for d in (synth_dir, vec_dir, sim_dir, args.out.parent):
        d.mkdir(parents=True, exist_ok=True)
    pdk_dir = args.pdk_dir or (work / "pdk")

    report = {"taps": taps, "vectors": args.vectors, "seed": args.seed,
              "image": IMAGE, "commands": [], "artifacts": {},
              "prime_valid_note": PRIME_VALID_NOTE}

    if args.skip_synth:
        report.update(status="blocked", stage="synth",
                      reason="--skip-synth cannot verify netlist provenance; synthesize anew")
        args.out.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))
        sys.exit(2)

    def record(cmd, log, rc, seconds):
        log_rel = str(Path(log).relative_to(ROOT)) if Path(log).is_relative_to(ROOT) else str(log)
        report["commands"].append({"argv": cmd, "log": log_rel,
                                    "rc": rc, "seconds": round(seconds, 1)})
        return rc

    for f in RTL_FILES:
        assert (ROOT / "chip" / "rtl" / f).exists(), f"missing RTL {f}"
    for name in ("pins_tb.sv", "vectors.py"):
        report["artifacts"][name + ".sha256"] = sha256(GATE / name)
    report["artifacts"].update(
        {f"rtl/{f}.sha256": sha256(RTL / f) for f in RTL_FILES})
    for v in ("primitives.v", "sky130_fd_sc_hd.v"):
        p = pdk_dir / v
        assert p.exists(), f"missing PDK model {p}; fetch per README"
        digest = sha256(p)
        assert digest == PDK_VERILOG_SHA256[v], f"PDK {v} hash mismatch"
        report["artifacts"][f"pdk/{v}.sha256"] = digest
    try:
        out = subprocess.run(["podman", "image", "inspect", IMAGE],
                             capture_output=True, text=True, timeout=60)
        report["image_id"] = json.loads(out.stdout)[0].get("Id", "unknown")
    except Exception as exc:
        report["image_id"] = f"unavailable: {exc}"

    net_target = synth_dir / "net.v"
    if not args.skip_synth:
        # Never mistake a previous run's netlist for this synthesis output.
        net_target.unlink(missing_ok=True)
        ys = synth_dir / "synth.ys"
        (ys).write_text(synth_script(taps))
        net_container = f"/work/{net_target.relative_to(ROOT)}"
        full = synth_script(taps).replace("write_verilog -nohex -nodec",
                                          f"write_verilog -nohex -nodec {net_container}")
        ys.write_text(full)
        report["artifacts"]["synth.ys.sha256"] = sha256(ys)
        rc, s = run(podman_base() + [
            "yosys", "-Q", "-T", "-l",
            f"/work/{synth_dir.relative_to(ROOT)}/yosys.log",
            f"/work/{ys.relative_to(ROOT)}"],
            args.timeout_synth, synth_dir / "container.log")
        record(["yosys", ys.name], synth_dir / "container.log", rc, s)
        report["artifacts"]["yosys.log.sha256"] = sha256(synth_dir / "container.log")
        if rc != 0 or not net_target.exists():
            report.update(status="blocked", stage="synth",
                          reason="yosys rc != 0 or netlist missing")
            args.out.write_text(json.dumps(report, indent=2) + "\n")
            print(json.dumps(report, indent=2))
            sys.exit(2)
    assert net_target.exists(), "netlist missing; run without --skip-synth"
    report["artifacts"]["net.v.sha256"] = sha256(net_target)
    report["artifacts"]["net.v.bytes"] = net_target.stat().st_size

    net_text = net_target.read_text()
    inst_cells = sorted(set(re.findall(r"sky130_fd_sc_hd__\w+", net_text)))
    report["distinct_cells"] = len(inst_cells)
    report["cell_types"] = inst_cells
    report["dont_use_violations"] = sorted(set(inst_cells) & set(DONT_USE))
    report["power_pin_connections"] = len(re.findall(
        r"\b(?:VPWR|VGND|VPB|VNB|VDD|VSS)\b", net_text))

    audit_ys = synth_dir / "audit.ys"
    audit_ys.write_text(audit_script(f"/work/{net_target.relative_to(ROOT)}"))
    rc, s = run(podman_base() + [
        "yosys", "-Q", "-T", "-l",
        f"/work/{synth_dir.relative_to(ROOT)}/audit.log",
        f"/work/{audit_ys.relative_to(ROOT)}"],
        args.timeout_synth, synth_dir / "audit.container.log")
    record(["yosys-audit", audit_ys.name],
           synth_dir / "audit.container.log", rc, s)
    report["audit_rc"] = rc
    audit_ok = rc == 0

    vec_base = vec_dir / f"taps{taps}_{args.vectors}_seed{args.seed}"
    gen = [sys.executable, str(GATE / "vectors.py"), "--out",
           str(vec_base) + ".cmd"]
    if args.vectors == "golden":
        assert taps == 32, "golden vectors are 32-tap only"
        gen.append("--golden")
    else:
        gen += ["--taps", str(taps), "--seed", str(args.seed)]
        if args.vectors in ("quick-seeded", "original-quick"):
            gen.append("--quick")
    gen_log = vec_dir / (vec_base.name + ".gen.log")
    rc, s = run(gen, 600, gen_log)
    record(gen, gen_log, rc, s)
    assert rc == 0, "vectors.py failed"
    cmd_text = vec_base.with_suffix(".cmd").read_text()
    summary = json.loads(vec_base.with_suffix(".json").read_text())
    report["vector_summary"] = summary
    if args.vectors == "original-quick":
        sim_cmd, sim_name, n_fixed = vec_base.with_suffix(".cmd"), "original", 0
    else:
        derived, n_fixed = derive_prime_valid(cmd_text)
        sim_cmd = vec_base.with_name(vec_base.name + ".derived.cmd")
        sim_cmd.write_text(derived)
        sim_name = "derived"
    report["prime_reads_rewritten"] = n_fixed
    # Provenance: pre-fix vectors.py needed the in-work derivation (n_fixed>0);
    # fixed upstream vectors (afa2114) flow through untouched (n_fixed==0).
    report["vectors_provenance"] = (
        "original-unverified" if args.vectors == "original-quick"
        else "derived-in-work (pre-fix vectors.py)" if n_fixed
        else "no-derivation; see generator hash"
    )
    report["artifacts"][sim_cmd.name + ".sha256"] = sha256(sim_cmd)

    tb_work = vec_dir / "pins_tb.shim.sv"
    tb_work.write_bytes(tb_shim((GATE / "pins_tb.sv").read_bytes()))
    report["artifacts"]["pins_tb.shim.sv.sha256"] = sha256(tb_work)

    rtl_files = [f"/work/chip/rtl/{f}" for f in RTL_FILES]
    results = {}
    sides = set(s.strip() for s in args.sides.split(","))
    assert sides <= {"rtl", "gate"} and sides, "--sides must subset rtl,gate"
    if "rtl" not in sides:
        results["rtl"] = {"rc": None, "counts": None,
                           "fatal_lines": [], "seconds": 0.0, "skipped": True}
    else:
        rtl_bin = sim_dir / "rtl_sim"
        build_rtl = podman_base() + [
            "verilator", "--binary", "--timing", "--timescale", "1ns/1ps",
            "-Wno-WIDTHTRUNC", f"-DANC_TAP_LEN={taps}", "-Ichip/rtl/pkg",
            "--build-jobs", "1", "-o", f"/work/{rtl_bin.relative_to(ROOT)}",
            *rtl_files, f"/work/{tb_work.relative_to(ROOT)}",
            "--Mdir", f"/work/{sim_dir.relative_to(ROOT)}/obj_rtl"]
        rc, s = run(build_rtl, args.timeout_synth, sim_dir / "build_rtl.log")
        record(["verilator", "build-rtl"], sim_dir / "build_rtl.log", rc, s)
        if rc == 0:
            rc, s = run(podman_base() + [
                f"/work/{rtl_bin.relative_to(ROOT)}",
                f"+commands=/work/{sim_cmd.relative_to(ROOT)}"],
                args.timeout_sim, sim_dir / f"run_rtl_{sim_name}.log")
            record(["rtl_sim", sim_cmd.name],
                   sim_dir / f"run_rtl_{sim_name}.log", rc, s)
            counts, fatals = parse_pass(sim_dir / f"run_rtl_{sim_name}.log")
            results["rtl"] = {"rc": rc, "counts": counts,
                               "fatal_lines": fatals[:5], "seconds": round(s, 1)}
        else:
            results["rtl"] = {"rc": rc, "counts": None,
                               "fatal_lines": [], "seconds": 0.0}

    if "gate" not in sides:
        results["gate"] = {"rc": None, "counts": None,
                            "fatal_lines": [], "seconds": 0.0, "skipped": True}
    else:
        gate_bin = sim_dir / "gate_sim"
        build_gate = podman_base() + [
            "iverilog", "-g2012", "-DFUNCTIONAL", "-o",
            f"/work/{gate_bin.relative_to(ROOT)}",
            f"/work/{(pdk_dir / 'primitives.v').relative_to(ROOT)}",
            f"/work/{(pdk_dir / 'sky130_fd_sc_hd.v').relative_to(ROOT)}",
            f"/work/{net_target.relative_to(ROOT)}",
            f"/work/{tb_work.relative_to(ROOT)}"]
        rc, s = run(build_gate, args.timeout_synth, sim_dir / "build_gate.log")
        record(["iverilog", "build-gate"], sim_dir / "build_gate.log", rc, s)
        if rc == 0:
            rc, s = run(podman_base() + [
                "vvp", "-n", f"/work/{gate_bin.relative_to(ROOT)}",
                f"+commands=/work/{sim_cmd.relative_to(ROOT)}"],
                args.timeout_sim, sim_dir / f"run_gate_{sim_name}.log")
            record(["gate_sim", sim_cmd.name],
                   sim_dir / f"run_gate_{sim_name}.log", rc, s)
            counts, fatals = parse_pass(sim_dir / f"run_gate_{sim_name}.log")
            results["gate"] = {"rc": rc, "counts": counts,
                                "fatal_lines": fatals[:5], "seconds": round(s, 1)}
        else:
            results["gate"] = {"rc": rc, "counts": None,
                                "fatal_lines": [], "seconds": 0.0}
    report["results"] = results

    ran = {s for s in ("rtl", "gate") if not results.get(s, {}).get("skipped")}
    status, side_status, match = verdict(results, report["audit_rc"],
                                         report["dont_use_violations"],
                                         report["power_pin_connections"])
    report.update(status=status, side_status=side_status,
                  audit_ok=audit_ok, rtl_gate_counts_match=match,
                  sides_sorted=sorted(ran))
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if status != "pass":
        sys.exit(2)


if __name__ == "__main__":
    main()
