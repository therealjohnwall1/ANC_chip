#!/usr/bin/env python3
"""Run targeted pin-timing DV and existing golden DV in private build dirs."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[3]
RTL = ROOT / "chip/rtl"
DV = ROOT / "chip/dv"
FULL = [
    "regfile", "sample_in", "anti_noise", "error_block", "s_hat_fir",
    "anchor_top", "mmio_regs", "serial_bridge", "tt_um_anchor",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="*", default=["timing"],
                        choices=["timing", "wrapper", "legacy-serial", "legacy-wrapper"])
    parser.add_argument("--bridge", type=Path, default=RTL / "serial_bridge.sv")
    parser.add_argument("--build-dir", type=Path,
                        help="Keep build/log artifacts here (default: temporary directory)")
    args = parser.parse_args()
    build = args.build_dir or Path(tempfile.mkdtemp(prefix="anc-serial-timing-"))
    build = build.resolve()
    build.mkdir(parents=True, exist_ok=True)
    bridge = args.bridge.resolve()
    print(f"bridge={bridge} sha256={hashlib.sha256(bridge.read_bytes()).hexdigest()}", flush=True)
    print(f"build={build}", flush=True)
    subprocess.run(["verilator", "--version"], check=True)
    for target in args.targets:
        full = target in ("wrapper", "legacy-wrapper")
        legacy = target.startswith("legacy-")
        top = ("tt_um_anchor_tb" if full else "serial_bridge_tb") if legacy else (
            "serial_wrapper_timing_tb" if full else "serial_timing_tb")
        sources = [RTL / "pkg/globals.sv", DV / "pkg/dv_globals.sv"]
        sources += [bridge if name == "serial_bridge" else RTL / f"{name}.sv"
                    for name in (FULL if full else ["serial_bridge"])]
        sources += [DV / f"{top}.sv" if legacy else Path(__file__).parent / f"{top}.sv"]
        work = build / target
        work.mkdir(parents=True, exist_ok=True)
        command = [
            "verilator", "--binary", "--timing", "--timescale", "1ns/1ps",
            "--top-module", top, "--Mdir", str(work / "obj"),
            "-j", "2", "-Wno-fatal", "--no-sched-zero-delay", f"-I{DV}", "-o", "sim",
            *map(str, sources),
        ]
        print(" ".join(command), flush=True)
        with (work / "build.log").open("w") as log:
            result = subprocess.run(command, cwd=work, stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            print((work / "build.log").read_text())
            raise SystemExit(result.returncode)
        if target == "legacy-wrapper":
            for path in DV.glob("anc_*.mem"):
                shutil.copyfile(path, work / path.name)
        with (work / "run.log").open("w") as log:
            result = subprocess.run([str(work / "obj/sim")], cwd=work,
                                    stdout=log, stderr=subprocess.STDOUT)
        print((work / "run.log").read_text(), flush=True)
        if result.returncode:
            raise SystemExit(f"{target} failed ({result.returncode}); logs: {work}")


if __name__ == "__main__":
    main()
