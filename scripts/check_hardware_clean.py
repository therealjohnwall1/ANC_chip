#!/usr/bin/env python3
"""Fail-closed measured-hardware verdict for a packaged physical candidate.

This is deliberately not a signoff claim. Missing FEOL DRC coverage, immutable
LVS execution binding, extracted-timing coverage, and functional evidence remain
evidence gaps. Any measured failure, missing required evidence, contradictory
report, or evidence-hash mismatch makes the candidate not hardware-clean.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

import io
import xml.etree.ElementTree as ET


LVS_SUCCESS = re.compile(r"^INFO : Congratulations! Netlists match\.\s*$", re.M)
LVS_MISMATCH = re.compile(r"^ERROR\s*:\s*Netlists don't match\s*$", re.M)
LVS_ERRORS = re.compile(r"^\s*(?:ERROR\b|\[ERROR\b|FATAL\b|Traceback\b)", re.M)
LVS_CONVERGENCE = re.compile(r"^WARNING: converge_merge did not stabilize", re.M)
TIMING_CORNERS = ("tt", "ss", "ff")


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def integer(value, label, errors):
    try:
        return int(value)
    except (TypeError, ValueError):
        errors.append(f"{label}: expected an integer, got {value!r}")
        return None


def evaluate(run):
    root = Path(run).resolve()
    errors = []
    try:
        acc = json.loads((root / "acceptance.json").read_text())
        checks = acc["checks"]
        inventory_data = json.loads((root / "reports/physical/inventory.json").read_text())
        inventory = {}
        for item in inventory_data:
            path = item["path"]
            if path in inventory and inventory[path] != item["sha256"]:
                raise ValueError(f"conflicting inventory hashes for {path}")
            inventory[path] = item["sha256"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        return [f"run: {run}", f"evidence_error: {error}", "HARDWARE_CLEAN: NO"], False

    def evidence_hashes(relative):
        expected = set()
        for check in checks.values():
            for item in check.get("evidence", []):
                if item.get("path") == relative:
                    expected.add(item.get("sha256"))
        return expected

    def read_evidence(relative, *, require_acceptance=False):
        path = root / relative
        if not path.is_file():
            errors.append(f"missing required evidence: {relative}")
            return ""
        actual = digest(path)
        expected = evidence_hashes(relative)
        if relative not in inventory:
            errors.append(f"evidence absent from inventory: {relative}")
        elif actual != inventory[relative]:
            errors.append(f"inventory hash mismatch: {relative}")
        if require_acceptance and not expected:
            errors.append(f"evidence absent from acceptance report: {relative}")
        if None in expected or len(expected) > 1:
            errors.append(f"missing or contradictory acceptance hashes: {relative}")
        elif expected and actual not in expected:
            errors.append(f"acceptance hash mismatch: {relative}")
        return path.read_text(errors="replace")

    verify_path = "reports/physical/raw/reports/verify.tsv"
    electrical_path = "reports/physical/raw/reports/verify-electrical.rpt"
    drc_path = "reports/physical/raw/reports/6_drc.lyrdb"
    lvs_path = "reports/physical/raw/logs/6_lvs.log"

    verify_text = read_evidence(verify_path, require_acceptance=True)
    verify = {}
    try:
        # Parse the already hash-checked text with the same strict two-column
        # rules as physical_reports.read_verification().
        verify = {}
        for line in verify_text.splitlines():
            parts = line.split("\t")
            if len(parts) != 2 or not parts[0] or parts[0] in verify:
                raise ValueError("malformed/duplicate verification field")
            verify[parts[0]] = parts[1]
        if verify.get("schema_version") != "1" or verify.get("complete") != "1":
            raise ValueError("unsupported or incomplete verification report")
    except ValueError as error:
        errors.append(f"{verify_path}: {error}")

    electrical_text = read_evidence(electrical_path)
    elec_count = len(re.findall(r"\(VIOLATED\)", electrical_text))
    for key in ("electrical.slew", "electrical.capacitance", "electrical.fanout"):
        if integer(verify.get(key), key, errors) != 0:
            errors.append(f"{key}: expected zero, got {verify.get(key)!r}")
    if elec_count != 0:
        errors.append(f"electrical report contains {elec_count} violations")
    if checks.get("electrical", {}).get("status") != "passed":
        errors.append("acceptance electrical status is not passed")

    antenna_count = integer(verify.get("antenna_violations"), "antenna_violations", errors)
    if antenna_count != 0:
        errors.append(f"antenna_violations: expected zero, got {antenna_count!r}")
    if checks.get("antenna", {}).get("status") != "passed":
        errors.append("acceptance antenna status is not passed")

    drc_text = read_evidence(drc_path, require_acceptance=True)
    drc_count = None
    try:
        tree = ET.parse(io.StringIO(drc_text))
        root_xml = tree.getroot()
        if root_xml.tag != "report-database":
            raise ValueError("not a KLayout report database")
        items = root_xml.find("items")
        if items is None or root_xml.find("cells") is None or root_xml.find("categories") is None:
            raise ValueError("missing KLayout report database sections")
        if any(item.tag != "item" for item in items):
            raise ValueError("unknown item representation")
        for item in items:
            if not item.findtext("cell") or not item.findtext("category") or item.find("values") is None:
                raise ValueError("malformed marker")
        drc_count = len(items)
    except (ET.ParseError, ValueError) as error:
        errors.append(f"{drc_path}: {error}")
    if drc_count != 0:
        errors.append(f"DRC marker count is {drc_count if drc_count is not None else 'unknown'}")
    acceptance_drc_count = integer(checks.get("drc", {}).get("marker_count"), "acceptance DRC marker_count", errors)
    if acceptance_drc_count != drc_count:
        errors.append("acceptance and canonical DRC marker counts differ")

    lvs_text = read_evidence(lvs_path, require_acceptance=True)
    success = LVS_SUCCESS.findall(lvs_text)
    lvs_ok = True
    if LVS_MISMATCH.search(lvs_text):
        errors.append("LVS explicitly reports a netlist mismatch")
        lvs_ok = False
    if LVS_ERRORS.search(lvs_text):
        errors.append("LVS log contains an error")
        lvs_ok = False
    if len(success) != 1:
        errors.append(f"LVS requires exactly one positive verdict, found {len(success)}")
        lvs_ok = False
    if LVS_CONVERGENCE.search(lvs_text):
        errors.append("LVS device folding did not converge")
        lvs_ok = False

    for name, check in sorted(checks.items()):
        if check.get("status") == "failed":
            errors.append(f"acceptance measured failure {name}: {check.get('reason', 'no reason')}")

    for key, value in sorted(verify.items()):
        if key.endswith(".status") and value == "failed":
            errors.append(f"base verification measured failure: {key}")

    for corner in TIMING_CORNERS:
        relative = f"reports/physical/raw/reports/verify-pvt-{corner}.tsv"
        if not (root / relative).is_file():
            continue
        text = read_evidence(relative, require_acceptance=True)
        try:
            fields = {}
            for line in text.splitlines():
                parts = line.split("\t")
                if len(parts) != 2 or not parts[0] or parts[0] in fields:
                    raise ValueError("malformed/duplicate PVT field")
                fields[parts[0]] = parts[1]
            if fields.get("schema_version") != "1" or fields.get("complete") != "1":
                raise ValueError("unsupported or incomplete PVT report")
            for kind in ("setup", "hold"):
                if fields.get(f"{kind}.status") == "failed":
                    errors.append(f"PVT {corner} measured {kind} failure: {fields.get(f'{kind}.reason', 'no reason')}")
        except ValueError as error:
            errors.append(f"{relative}: {error}")

    clean = not errors and lvs_ok
    try:
        display_root = str(root.relative_to(Path.cwd()))
    except ValueError:
        display_root = str(root)
    lines = [
        f"run: {display_root}",
        f"electrical_status: {checks.get('electrical', {}).get('status')}",
        f"electrical_violations: {elec_count}",
        f"antenna_status: {checks.get('antenna', {}).get('status')}",
        f"antenna_violations: {antenna_count if antenna_count is not None else 'unknown'}",
        f"drc_marker_count: {drc_count if drc_count is not None else 'unknown'}",
        f"lvs_netlists_match_log: {lvs_path if success and lvs_ok else 'no valid positive verdict'}",
        f"physical_signoff: {acc.get('physical_signoff')}",
    ]
    lines.extend(f"evidence_error: {error}" for error in errors)
    lines.append(f"HARDWARE_CLEAN: {'YES' if clean else 'NO'}")
    lines.append("note: measured-clean only; FEOL DRC, bound LVS, blocked timing/PVT coverage and functional checks remain separate evidence gaps.")
    return lines, clean


def main():
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} RUN_DIR", file=sys.stderr)
        return 2
    lines, clean = evaluate(sys.argv[1])
    print("\n".join(lines))
    return 0 if clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
