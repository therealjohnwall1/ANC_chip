#!/usr/bin/env python3
"""Fail closed on missing or unsuccessful implementation acceptance evidence."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


REQUIRED_CHECKS = (
    "golden", "rtl_dv", "closed_loop", "datapath_throughput",
    "spi_throughput", "synthesized_behavior", "floorplan",
    "power_connectivity", "routed_connectivity", "extracted_setup",
    "extracted_hold", "unconstrained_paths", "electrical",
    "antenna", "drc", "lvs",
    # Campaign acceptance includes every declared PVT point. These are three
    # libraries over the selected extracted RC model, not full max/min RC.
    "pvt_setup_tt", "pvt_hold_tt", "pvt_setup_ss", "pvt_hold_ss",
    "pvt_setup_ff", "pvt_hold_ff",
)
STATUSES = {"passed", "failed", "blocked", "not-run"}
ARTIFACTS = ("gds", "def", "lef", "netlist", "sdc", "spef", "cdl")
RATES = {16000, 20000, 25000, 30000, 35000, 40000, 45000, 50000}


def assess(report, root):
    """Evidence paths are relative to the report directory and cannot escape it."""
    issues = []
    checks = report.get("checks", {})
    if not isinstance(checks, dict):
        checks = {}
    config = report.get("configuration")
    if not isinstance(config, dict):
        config = {}
    rate = config.get("sample_hz")
    if (type(rate) is not int or rate not in RATES or
            config.get("tap_policy") != "span2ms" or
            config.get("w_taps") != (rate // 500 if type(rate) is int else None) or
            config.get("shat_taps") != (rate // 500 if type(rate) is int else None)):
        issues.append("configuration: expected supported rate and matching span2ms W/S_hat taps")
    if (config.get("top") != "tt_um_anchor" or config.get("platform") != "sky130hd"
            or config.get("clock_hz") != 25000000):
        issues.append("configuration: wrong top, platform or clock")
    if report.get("physical_signoff") != "established":
        issues.append("physical_signoff: not established")
    if report.get("provenance_issues") != []:
        issues.append("provenance: missing or unresolved issues")

    def verify_file(item, label):
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not isinstance(item.get("sha256"), str):
            issues.append(f"{label}: needs path and SHA-256")
            return
        relative = Path(item["path"])
        if relative.is_absolute() or ".." in relative.parts:
            issues.append(f"{label}: unsafe path")
            return
        path = root / relative
        if any((root / Path(*relative.parts[:i])).is_symlink()
               for i in range(1, len(relative.parts) + 1)):
            issues.append(f"{label}: symlink not permitted")
        elif not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
            issues.append(f"{label}: evidence missing or outside report directory")
        elif not path.stat().st_size or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            issues.append(f"{label}: checksum mismatch or empty file")

    artifacts = report.get("artifacts")
    if not isinstance(artifacts, dict):
        artifacts = {}
    for kind in ARTIFACTS:
        item = artifacts.get(kind)
        if not isinstance(item, dict) or item.get("status") != "packaged":
            issues.append(f"artifact {kind}: missing or not packaged")
        else:
            verify_file(item, f"artifact {kind}")
    for name in REQUIRED_CHECKS:
        check = checks.get(name)
        if not isinstance(check, dict):
            issues.append(f"{name}: missing check")
            continue
        status = check.get("status")
        if status not in STATUSES:
            issues.append(f"{name}: invalid status {status!r}")
            continue
        if status != "passed":
            issues.append(f"{name}: {status}: {check.get('reason', 'no reason recorded')}")
            continue
        evidence = check.get("evidence", [])
        if not isinstance(evidence, list) or not evidence:
            issues.append(f"{name}: passed without evidence")
            continue
        for item in evidence:
            verify_file(item, name)
        # A digest proves integrity, not what was checked, which inputs were
        # used, or whether the result is positive. No complete-signoff adapter
        # exists yet; do not accept self-declared or generic typed evidence.
        issues.append(f"{name}: no supported complete-signoff evidence adapter")
    if report.get("clock_hz") != 25000000:
        issues.append("clock_hz must be 25000000")
    if report.get("top") != "tt_um_anchor":
        issues.append("top must be tt_um_anchor")
    # Hash-verified reports support, but cannot substitute for, interpreting
    # actual tool results. Individual check adapters must establish their verdict.
    return issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args(argv)
    report = json.loads(args.report.read_text())
    issues = assess(report, args.report.parent)
    print(json.dumps({"status": "failed" if issues else "passed", "issues": issues}, indent=2))
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
