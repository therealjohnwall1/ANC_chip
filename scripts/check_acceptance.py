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


def assess(report, root):
    """Evidence paths are relative to the report directory and cannot escape it."""
    issues = []
    checks = report.get("checks", {})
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
        if not evidence:
            issues.append(f"{name}: passed without evidence")
        for item in evidence:
            if not isinstance(item, dict) or not item.get("path") or not item.get("sha256"):
                issues.append(f"{name}: evidence needs path and SHA-256")
                continue
            path = (root / item["path"]).resolve()
            if not path.is_relative_to(root.resolve()) or not path.is_file():
                issues.append(f"{name}: evidence missing or outside report directory")
            elif hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                issues.append(f"{name}: evidence checksum mismatch: {item['path']}")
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
