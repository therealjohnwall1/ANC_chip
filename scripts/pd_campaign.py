#!/usr/bin/env python3
"""Run a provenance-captured, containerized Anchor physical-design candidate."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
RATES = (16000, 20000, 25000, 30000, 35000, 40000, 45000, 50000)
TARGETS = ("synth", "floorplan", "place", "cts", "route", "final", "drc", "lvs")


def taps_for(rate, policy):
    if rate not in RATES:
        raise ValueError(f"unsupported rate: {rate}")
    if policy == "fixed32":
        return 32
    if policy == "span2ms":
        return rate // 500
    raise ValueError(f"unknown tap policy: {policy}")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def sources():
    paths = list((ROOT / "chip/rtl").rglob("*.sv"))
    paths += list((ROOT / "chip/syn/campaign").rglob("*"))
    paths += list((ROOT / "containers").rglob("*"))
    paths += [Path(__file__)]
    return {str(p.relative_to(ROOT)): digest(p) for p in sorted(paths) if p.is_file()}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rate", type=int, choices=RATES, default=16000)
    parser.add_argument("--tap-policy", choices=("fixed32", "span2ms"), required=True)
    parser.add_argument("--run-dir", required=True, help="new repository-local run directory")
    parser.add_argument("--target", choices=TARGETS, default="synth")
    parser.add_argument("--utilization", type=float, default=40.0)
    parser.add_argument("--density", type=float, default=0.60)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--place-seed", type=int, default=None,
                        help="optional GPL_RANDOM_SEED for placement")
    parser.add_argument("--post-global-route-tcl", default=None,
                        help="optional repository-relative TCL sourced after global route")
    args = parser.parse_args(argv)
    if not 0 < args.utilization < 100 or not 0 < args.density <= 1:
        parser.error("utilization must be (0,100), density must be (0,1]")
    out = (ROOT / args.run_dir).resolve()
    if not out.is_relative_to(ROOT / "runs") or out == ROOT / "runs":
        parser.error("--run-dir must be a child of runs/")
    hook_rel = None
    if args.post_global_route_tcl:
        hook = (ROOT / args.post_global_route_tcl).resolve()
        if not hook.is_file() or not hook.is_relative_to(ROOT):
            parser.error("--post-global-route-tcl must be an existing repository file")
        hook_rel = str(hook.relative_to(ROOT))
    count = taps_for(args.rate, args.tap_policy)
    config = dict(
        top="tt_um_anchor", platform="sky130hd", clock_hz=25000000,
        sample_hz=args.rate, tap_policy=args.tap_policy, w_taps=count,
        shat_taps=count, core_utilization_percent=args.utilization,
        place_density=args.density,
        minimum_cycles_per_sample=25000000 // args.rate,
        tile_count=None,
        tile_note="No shuttle-specific tile envelope has been selected.",
    )
    if args.place_seed is not None:
        config["place_seed"] = args.place_seed
    if hook_rel:
        config["post_global_route_tcl"] = hook_rel
    manifest_path = out / "manifest.json"
    image = os.environ.get("ANC_IMAGE", "localhost/anchor-eda:campaign")
    image_info = json.loads(capture("podman", "image", "inspect", image))[0]
    provenance = dict(
        commit=capture("git", "rev-parse", "HEAD"),
        source_sha256=sources(),
        image_id=image_info["Id"],
        image_repo_digests=image_info.get("RepoDigests", []),
    )
    if manifest_path.exists():
        if not args.resume:
            parser.error("run already exists; choose a new directory or use --resume")
        previous = json.loads(manifest_path.read_text())
        if (previous["configuration"] != config
                or previous["provenance"]["image_id"] != image_info["Id"]):
            parser.error("resume refused: image or configuration changed")
        manifest = previous
    else:
        out.mkdir(parents=True, exist_ok=True)
        manifest = dict(
            started_utc=datetime.now(timezone.utc).isoformat(),
            configuration=config, provenance=provenance, invocations=[],
        )
    rel = out.relative_to(ROOT)
    container_out = f"/work/{rel}"
    inputs = out / "inputs"
    if not manifest["invocations"]:
        inputs.mkdir(exist_ok=True)
        shutil.copytree(ROOT / "chip/rtl", inputs / "rtl", dirs_exist_ok=True)
        shutil.copy2(ROOT / "chip/syn/campaign/constraint.sdc", inputs / "constraint.sdc")
        make_config = (ROOT / "chip/syn/campaign/config.mk").read_text()
        make_config = make_config.replace("/work/chip/rtl", f"{container_out}/inputs/rtl")
        make_config = make_config.replace(
            "/work/chip/syn/campaign/constraint.sdc", f"{container_out}/inputs/constraint.sdc"
        )
        extras = []
        if args.place_seed is not None:
            extras.append(f"export GPL_RANDOM_SEED ?= {args.place_seed}")
        if hook_rel:
            extras.append(f"export POST_GLOBAL_ROUTE_TCL ?= /work/{hook_rel}")
        if extras:
            make_config = make_config.rstrip("\n") + "\n" + "\n".join(extras) + "\n"
        (inputs / "config.mk").write_text(make_config)
        manifest["input_sha256"] = {
            str(p.relative_to(out)): digest(p) for p in sorted(inputs.rglob("*")) if p.is_file()
        }
    elif any(not (out / p).is_file() or digest(out / p) != want
             for p, want in manifest["input_sha256"].items()):
        parser.error("resume refused: captured input snapshot was modified")
    flow_args = [
        "make", "-C", "/OpenROAD-flow-scripts/flow",
        f"DESIGN_CONFIG={container_out}/inputs/config.mk",
        f"WORK_HOME={container_out}/work", "FLOW_VARIANT=base",
        f"ANC_TAP_COUNT={count}", f"CORE_UTILIZATION={args.utilization}",
        f"PLACE_DENSITY={args.density}", args.target,
    ]
    # Invoke the exact inspected image, even if the human-readable tag moves.
    command = [str(ROOT / "containers/run.sh"), *flow_args]
    invocation = dict(
        target=args.target, command=command, status="running",
        started_utc=datetime.now(timezone.utc).isoformat(),
    )
    manifest["invocations"].append(invocation)
    write_json(manifest_path, manifest)
    env = dict(os.environ, ANC_IMAGE=image_info["Id"])
    with (out / "toolchain.log").open("w") as log:
        probe = (
            "yosys -V; openroad -version; sta -version; verilator --version; "
            "klayout -v; python3 -m pip freeze; dpkg-query -W; "
            "find /OpenROAD-flow-scripts/flow/platforms/sky130hd "
            "-type f -exec sha256sum {} +"
        )
        probe_rc = subprocess.run(
            [str(ROOT / "containers/run.sh"), "bash", "-ec", probe],
            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
        ).returncode
    if probe_rc:
        invocation.update(status="failed", exit_code=probe_rc, reason="toolchain probe failed")
        write_json(manifest_path, manifest)
        return probe_rc
    number = len(manifest["invocations"])
    log_path = out / f"{number:02d}-{args.target}.log"
    invocation["log"] = str(log_path.relative_to(ROOT))
    print(f"Running {args.target}: {rel} ({count} taps, {args.rate} Hz)", flush=True)
    with log_path.open("w") as log:
        result = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    invocation.update(
        status="passed" if result.returncode == 0 else "failed",
        exit_code=result.returncode, finished_utc=datetime.now(timezone.utc).isoformat(),
    )
    # Flow exit status is explicitly not the combined physical signoff verdict.
    manifest["physical_signoff"] = "not-established"
    write_json(manifest_path, manifest)
    print(f"Flow target {invocation['status']}; log: {log_path.relative_to(ROOT)}", flush=True)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
