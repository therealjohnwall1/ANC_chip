#!/usr/bin/env python3
"""Package an ORFS run and assess physical evidence, without running EDA.

See chip/doc/physical_reports.md for the deliberately narrow adapter contracts.
Only the Python standard library is required.
"""

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sys
import xml.etree.ElementTree as ET

try:
    from .check_acceptance import REQUIRED_CHECKS
except ImportError:
    from check_acceptance import REQUIRED_CHECKS


SCHEMA_VERSION = 1
FINAL_FILES = {
    "gds": ("6_final.gds", "6_final.gds.gz"),
    "def": ("6_final.def", "6_final.def.gz"),
    "lef": ("6_final.lef", "tt_um_anchor.lef"),
    "netlist": ("6_final.v",),
    "sdc": ("6_final.sdc",),
    "spef": ("6_final.spef", "6_final.spef.gz"),
    "cdl": ("6_final.cdl",),
}
PVT_CORNERS = ("tt", "ss", "ff")
# Summary lines printed by this container's OpenSTA
# report_parasitic_annotation (verified against the pinned binary).
PARASITIC_UNANNOTATED = re.compile(r"^Found\s+(\d+)\s+unannotated drivers\.\s*$", re.M)
PARASITIC_PARTIAL = re.compile(r"^Found\s+(\d+)\s+partially unannotated drivers\.\s*$", re.M)
METRICS = {
    "synthesis_cell_area_um2": ("1_synth.json", "synth__design__instance__area"),
    "synthesis_instance_count": ("1_synth.json", "synth__design__instance__count"),
    "final_cell_area_um2": ("6_report.json", "finish__design__instance__area__stdcell"),
    "setup_worst_slack_ns": ("6_report.json", "finish__timing__setup__ws"),
    "hold_worst_slack_ns": ("6_report.json", "finish__timing__hold__ws"),
    "setup_violating_endpoints": (
        "6_report.json", "finish__timing__drv__setup_violation_count"),
    "hold_violating_endpoints": (
        "6_report.json", "finish__timing__drv__hold_violation_count"),
}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_path(root, relative):
    """Reject traversal, absolute paths and symlinks, including internal aliases."""
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"unsafe relative path: {relative}")
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"symlink not permitted: {path}")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"path escapes root: {path}")
    return path


def strict_json(path, *, allowed_conflicts=()):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result and result[key] != value and key not in allowed_conflicts:
                raise ValueError(f"conflicting duplicate JSON key: {key}")
            # Some ORFS metric emitters repeat an identical summary field.
            # Preserve the raw file, but accept only identical duplicates.
            result[key] = value
        return result

    def invalid(value):
        raise ValueError(f"non-finite JSON value: {value}")

    return json.loads(path.read_text(), object_pairs_hook=pairs, parse_constant=invalid)


def number(value, *, count=False):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError(f"expected a finite number, got {value!r}")
    value = float(value)
    if not math.isfinite(value) or abs(value) >= 1e20:
        raise ValueError("non-finite/sentinel metric")
    if count and (value < 0 or not value.is_integer()):
        raise ValueError("expected nonnegative integer count")
    return int(value) if count else value


def check(status, reason, paths=(), **details):
    return dict(status=status, reason=reason, _paths=list(paths), **details)


def drc_report(path):
    """Count KLayout report database ITEMS, not values, lines, or make exits."""
    if not path.exists():
        return check("not-run", "KLayout DRC report database missing")
    try:
        root = ET.parse(path).getroot()
        if root.tag != "report-database":
            raise ValueError("not a KLayout report database")
        items = root.find("items")
        if items is None or root.find("cells") is None or root.find("categories") is None:
            raise ValueError("missing KLayout report database sections")
        if any(item.tag != "item" for item in items):
            raise ValueError("unknown item representation")
        for item in items:
            if not item.findtext("cell") or not item.findtext("category"):
                raise ValueError("marker lacks cell/category")
            if item.find("values") is None:
                raise ValueError("marker lacks values section")
        count = len(items)
    except (ET.ParseError, ValueError) as error:
        return check("blocked", f"malformed/unsupported DRC report: {error}", [path])
    return check("failed" if count else "passed",
                 f"{count} actual markers in KLayout database; available deck only",
                 [path], marker_count=count,
                 scope="Available ORFS deck, not foundry signoff; inspect deck options")


def lvs_report(path):
    """Exact positive verdict from the cached ORFS Sky130 KLayout deck."""
    if not path.exists():
        return check("not-run", "KLayout LVS log missing")
    text = path.read_text()
    failed = re.search(r"^ERROR\s*:\s*Netlists don't match\s*$", text, re.M)
    errors = re.search(r"^\s*(?:ERROR\b|\[ERROR\b|FATAL\b|Traceback\b)", text, re.M)
    success = re.findall(r"^INFO : Congratulations! Netlists match\.\s*$", text, re.M)
    if failed:
        return check("failed", "KLayout explicitly reports a netlist mismatch", [path])
    if errors or len(success) != 1:
        return check("blocked", "LVS needs exactly one positive verdict and no errors", [path])
    if re.search(r"^WARNING: converge_merge did not stabilize", text, re.M):
        return check("blocked", "LVS device folding did not converge", [path])
    return check("passed", "KLayout deck conclusively reports matching netlists", [path],
                 scope="Available ORFS comparison/extraction deck only")


def read_verification(path):
    fields = {}
    for line in path.read_text().splitlines():
        parts = line.split("\t")
        if len(parts) != 2 or not parts[0] or parts[0] in fields:
            raise ValueError("malformed/duplicate verification field")
        fields[parts[0]] = parts[1]
    if fields.get("schema_version") != "1" or fields.get("complete") != "1":
        raise ValueError("unsupported or incomplete verification report")
    return fields


def parse_parasitics(path):
    """Return (unannotated, partial_or_None) drivers from a STA annotation report.

    Raises FileNotFoundError when the report is absent and ValueError when it
    is empty or lacks this container's OpenSTA summary lines.
    """
    if not path.exists():
        raise FileNotFoundError(f"parasitic annotation report missing: {path}")
    text = path.read_text()
    if not text.strip():
        raise ValueError(f"empty parasitic annotation report: {path}")
    unannotated = PARASITIC_UNANNOTATED.search(text)
    if unannotated is None:
        raise ValueError(f"annotation summary not found in: {path}")
    partial = PARASITIC_PARTIAL.search(text)
    return int(unannotated.group(1)), int(partial.group(1)) if partial else None


def read_fanout_coverage(path):
    """Read checked fanout classification from parasitic_coverage.tcl."""
    allowed = {"input_port", "no_load", "unknown_driver", "unknown_net", "timed_fanout"}
    fields = {}
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) != 2 or parts[0] not in allowed | {"complete"} or parts[0] in fields:
            raise ValueError("malformed/duplicate fanout coverage field")
        fields[parts[0]] = parts[1]
    if fields.get("complete") != "1" or set(fields) != allowed | {"complete"}:
        raise ValueError("incomplete fanout coverage report")
    for name in allowed:
        if not fields[name].isdigit():
            raise ValueError(f"invalid fanout count: {name}")
        fields[name] = int(fields[name])
    return fields


def apply_parasitics(checks, names, report_path, tsv_path):
    """Block passed extracted-timing checks when SPEF coverage is unproven.

    Only downgrades `passed` verdicts: a proven violation stays `failed`, and
    missing/unproven coverage can never manufacture a pass. Appends the
    annotation report to the evidence paths when it exists.
    """
    for name in names:
        entry = checks[name]
        if report_path.is_file() and report_path not in entry["_paths"]:
            entry["_paths"].append(report_path)
        if entry["status"] != "passed":
            continue
        try:
            unannotated, partial = parse_parasitics(report_path)
        except (FileNotFoundError, ValueError, OSError) as error:
            checks[name] = check("blocked", f"SPEF annotation unverified: {error}",
                                  entry["_paths"])
            continue
        if unannotated:
            coverage_path = report_path.with_name(report_path.stem + "-coverage.rpt")
            if coverage_path.is_file() and coverage_path not in entry["_paths"]:
                entry["_paths"].append(coverage_path)
            try:
                coverage = read_fanout_coverage(coverage_path)
                unresolved = coverage["unknown_driver"] + coverage["unknown_net"] + coverage["timed_fanout"]
                accounted = coverage["input_port"] + coverage["no_load"]
                if unresolved or accounted != unannotated:
                    raise ValueError(
                        f"{unresolved} unresolved timed/unknown drivers; "
                        f"{accounted}/{unannotated} input-port/zero-fanout entries classified")
                entry["scope"] = (entry.get("scope", "")
                                  + f"; all timed fanout annotated; {coverage['input_port']} input ports "
                                  + f"and {coverage['no_load']} zero-fanout outputs need no data-path SPEF").strip("; ")
            except (FileNotFoundError, ValueError, OSError) as error:
                checks[name] = check(
                    "blocked", f"{unannotated} drivers lack extracted parasitics and "
                    f"timed-fanout coverage is unproven: {error}", entry["_paths"])
        elif partial:
            entry["scope"] = (entry.get("scope", "")
                                + f"; {partial} partially-unannotated drivers (see report)").strip("; ")
        elif partial is None:
            entry["scope"] = (entry.get("scope", "")
                                + "; partial-annotation summary not reported").strip("; ")


def lvs_binding(data, results):
    """True when verify.tsv hashes match the packaged final GDS/CDL inputs.

    The flow LVS target compares GDS_FINAL_FILE against the concatenated CDL
    (results/6_final.cdl plus the platform CDL hashed in toolchain.log), so a
    positive verdict is full-layout evidence only when bound to those files.
    """
    for kind, filename in (("gds", "6_final.gds"), ("cdl", "6_final.cdl")):
        source = safe_path(results, filename)
        if (data.get(f"{kind}_sha256") in (None, "missing")
                or not source.is_file() or source.stat().st_size == 0
                or digest(source) != data[f"{kind}_sha256"]):
            return False
    return True


def verification_checks(path, results, lvs_status):
    names = ("floorplan", "power_connectivity", "routed_connectivity",
             "extracted_setup", "extracted_hold", "unconstrained_paths",
             "electrical", "antenna")
    output = {name: check("not-run", "explicit OpenROAD verification not run")
              for name in names}
    geometry = {}
    if not path.exists():
        return output, geometry
    try:
        data = read_verification(path)
        for kind, filename in (("odb", "6_final.odb"), ("sdc", "6_final.sdc"),
                               ("spef", "6_final.spef")):
            source = safe_path(results, filename)
            if not source.is_file() or digest(source) != data.get(f"{kind}_sha256"):
                raise ValueError(f"verification does not match final {kind}")
        if data.get("top") != "tt_um_anchor":
            raise ValueError("wrong verified top")
        if number(data["clock_count"], count=True) != 1 or number(data["clock_period_ns"]) != 40:
            raise ValueError("verification clock is not a single 40 ns clock")
    except (ValueError, KeyError) as error:
        return ({name: check("blocked", str(error), [path]) for name in names}, geometry)

    for key in ("core_area_um2", "die_area_um2", "instance_count"):
        try:
            geometry[key] = number(data[key], count=key.endswith("count"))
        except (ValueError, KeyError):
            pass

    for name in names:
        # ODB wire-presence and disconnected-net flags are useful negative
        # evidence but are NOT a geometric connectivity proof on their own.
        # A positive full-layout KLayout LVS match bound to the packaged
        # final GDS/CDL IS geometric connectivity evidence: the extractor
        # connects LI through M5 plus device terminals, so an open signal
        # net extracts as two nets and mismatches the schematic. Scope and
        # extractor-fidelity limits are recorded, never wire presence alone.
        if name == "routed_connectivity":
            output[name] = check("blocked",
                                 "No exposed geometric routed-connectivity checker; "
                                 "wire-presence/ODB flags alone are insufficient", [path])
            if data.get("routed_connectivity.status") == "failed":
                output[name] = check("failed", data.get(
                    "routed_connectivity.reason", "unrouted/disconnected nets"), [path])
            elif lvs_status == "passed" and lvs_binding(data, results):
                output[name] = check(
                    "passed",
                    "full-layout KLayout extraction matches the final netlist; "
                    "geometric connectivity established through the extractor",
                    [path],
                    scope="Bound to packaged 6_final.gds/6_final.cdl; LI..M5 plus "
                    "device-terminal extraction, not ODB wire presence; single "
                    "extraction corner; does not establish DRC/electrical signoff")
            elif lvs_status == "passed":
                output[name] = check("blocked",
                                      "positive LVS is not bound to the packaged final "
                                      "GDS/CDL; connectivity remains unproven", [path])
            continue
        status = data.get(f"{name}.status")
        reason = data.get(f"{name}.reason", "missing verification reason")
        if status not in {"passed", "failed", "blocked", "not-run"}:
            status, reason = "blocked", "missing/invalid verification verdict"
        output[name] = check(status, reason, [path],
                             scope=data.get("timing_scope", "loaded ORFS libraries"))
    apply_parasitics(output, ("extracted_setup", "extracted_hold"),
                       path.parent / "verify-parasitics.rpt", path)
    return output, geometry


def pvt_checks(reports, results):
    """Optional single-RC extracted STA per PVT corner (tt/ss/ff).

    Each corner is an independent single-SPEF analysis with that corner's
    liberty: three PVT points, explicitly NOT a full multi-corner max/min RC
    signoff. Missing corner files yield `not-run`, never a pass.
    """
    output = {}
    for corner in PVT_CORNERS:
        tsv = safe_path(reports, f"verify-pvt-{corner}.tsv")
        names = (f"pvt_setup_{corner}", f"pvt_hold_{corner}")
        if not tsv.exists():
            for name in names:
                output[name] = check("not-run", f"PVT {corner} extracted STA not run")
            continue
        try:
            data = read_verification(tsv)
            for kind, filename in (("odb", "6_final.odb"), ("sdc", "6_final.sdc"),
                                   ("spef", "6_final.spef")):
                source = safe_path(results, filename)
                if not source.is_file() or digest(source) != data.get(f"{kind}_sha256"):
                    raise ValueError(f"PVT {corner} does not match final {kind}")
            if data.get("top") != "tt_um_anchor":
                raise ValueError(f"PVT {corner}: wrong verified top")
            if data.get("corner") != corner:
                raise ValueError(f"PVT {corner}: corner field mismatch")
            if number(data["clock_count"], count=True) != 1 or number(data["clock_period_ns"]) != 40:
                raise ValueError(f"PVT {corner}: clock is not a single 40 ns clock")
            scope = data.get("timing_scope", f"single extracted SPEF with {corner} liberty")
            for name, key in ((names[0], "setup"), (names[1], "hold")):
                status = data.get(f"{key}.status")
                reason = data.get(f"{key}.reason", "missing PVT verification reason")
                if status not in {"passed", "failed", "blocked", "not-run"}:
                    status, reason = "blocked", "missing/invalid PVT verification verdict"
                output[name] = check(status, reason, [tsv], scope=scope,
                                      corner=corner, lib_count=data.get("lib_count", "unknown"))
        except (ValueError, KeyError) as error:
            for name in names:
                output[name] = check("blocked", str(error), [tsv])
            continue
        apply_parasitics(output, names, reports / f"verify-pvt-{corner}-parasitics.rpt", tsv)
    return output


def extract_metrics(logs):
    output, issues = {}, []
    for name, (filename, key) in METRICS.items():
        path = safe_path(logs, filename)
        if not path.exists():
            issues.append(f"{name}: missing {filename}")
            continue
        try:
            # ORFS may print its aggregate area twice (core vs standard-cell).
            # Only that explicitly ambiguous aggregate is tolerated here; it is
            # never consumed. final_cell_area_um2 uses the unique stdcell key.
            allowed = {"finish__design__instance__area"} if filename == "6_report.json" else ()
            data = strict_json(path, allowed_conflicts=allowed)
            value = number(data[key], count=name.endswith(("count", "endpoints")))
            if ("area" in name or name.endswith("count")) and value <= 0:
                raise ValueError("area/instance count must be positive")
            output[name] = dict(value=value, source=filename, key=key)
        except (ValueError, TypeError, KeyError) as error:
            issues.append(f"{name}: {error}")
    return output, issues


class Package:
    def __init__(self, run):
        self.run = run
        self.inventory = []
        self.copied = {}

    def copy(self, source, relative, compress=False):
        source = safe_path(self.run, source.relative_to(self.run))
        target = safe_path(self.run, relative)
        if target.exists():
            raise ValueError(f"refusing to overwrite {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        before = digest(source)
        if compress:
            with source.open("rb") as src, target.open("wb") as dst:
                with gzip.GzipFile(filename="", fileobj=dst, mode="wb", mtime=0) as zipped:
                    shutil.copyfileobj(src, zipped)
        else:
            shutil.copyfile(source, target)
        if before != digest(source):
            raise ValueError(f"source changed while packaging: {source}")
        item = dict(path=str(relative), sha256=digest(target), bytes=target.stat().st_size,
                    source=str(source.relative_to(self.run)), source_sha256=before,
                    encoding="gzip" if compress else "identity")
        self.inventory.append(item)
        self.copied[source] = item
        return item

    def tree(self, source, target):
        if source.exists():
            for path in sorted(source.rglob("*")):
                safe_path(self.run, path.relative_to(self.run))
                if path.is_file():
                    # OpenROAD databases are not portable evidence artifacts.
                    if path.suffix in {".odb", ".db"}:
                        continue
                    compressed = path.stat().st_size > 256 * 1024 and path.suffix != ".gz"
                    dest = target / path.relative_to(source)
                    if compressed:
                        dest = dest.with_name(dest.name + ".gz")
                    self.copy(path, dest, compress=compressed)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def package_run(run, variant="base"):
    run = Path(run).absolute()
    # Check the supplied path BEFORE resolve(), which would erase symlinks.
    safe_path(Path(run.anchor), run.relative_to(run.anchor))
    run = run.resolve()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", variant):
        raise ValueError("unsafe flow variant")
    manifest_path = safe_path(run, "manifest.json")
    manifest = strict_json(manifest_path)
    config = manifest["configuration"]
    if config.get("top") != "tt_um_anchor" or config.get("platform") != "sky130hd":
        raise ValueError("only tt_um_anchor on sky130hd is supported")
    if config.get("clock_hz") != 25000000:
        raise ValueError("clock_hz must be 25000000")
    rate = config.get("sample_hz")
    if rate not in (16000, 20000, 25000, 30000, 35000, 40000, 45000, 50000):
        raise ValueError("unsupported campaign sample rate")
    policy = config.get("tap_policy")
    taps = rate // 500 if policy == "span2ms" else 32 if policy == "fixed32" else None
    if taps is None or config.get("w_taps") != taps or config.get("shat_taps") != taps:
        raise ValueError("manifest tap counts do not match the declared policy")
    for relative, expected in manifest.get("input_sha256", {}).items():
        path = safe_path(run, relative)
        if not path.is_file() or digest(path) != expected:
            raise ValueError(f"frozen input hash mismatch: {relative}")
    for relative in ("acceptance.json", "artifacts", "reports/physical"):
        if safe_path(run, relative).exists():
            raise ValueError(f"package already exists: {relative}; preserve it, do not overwrite")

    suffix = Path("sky130hd/tt_um_anchor") / variant
    logs = safe_path(run, Path("work/logs") / suffix)
    reports = safe_path(run, Path("work/reports") / suffix)
    results = safe_path(run, Path("work/results") / suffix)
    metrics, metric_issues = extract_metrics(logs)
    lvs = lvs_report(safe_path(logs, "6_lvs.log"))
    checks = {name: check("not-run", "functional evidence must be integrated by campaign owner")
              for name in REQUIRED_CHECKS}
    physical, geometry = verification_checks(safe_path(reports, "verify.tsv"), results,
                                             lvs["status"])
    checks.update(physical)
    checks.update(pvt_checks(reports, results))
    checks["drc"] = drc_report(safe_path(reports, "6_drc.lyrdb"))
    checks["lvs"] = lvs

    package = Package(run)
    base = Path("reports/physical")
    # Preserve the raw reports in full (gzip is lossless, never excerpt them).
    package.tree(reports, base / "raw/reports")
    package.tree(logs, base / "raw/logs")
    package.tree(safe_path(run, "inputs"), base / "provenance/inputs")
    for source in (manifest_path, *sorted(run.glob("*.log"))):
        package.copy(source, base / "provenance" / source.name,
                     compress=False)
    for name in ("6_lvs.lvsdb", "6_final.cdl"):
        source = safe_path(results, name)
        if source.is_file():
            package.copy(source, base / "raw/results" / (name + ".gz"), compress=True)

    artifacts = {}
    for kind, filenames in FINAL_FILES.items():
        found = [safe_path(results, name) for name in filenames
                 if safe_path(results, name).is_file()]
        if len(found) != 1:
            artifacts[kind] = dict(status="blocked",
                                   reason="missing or ambiguous final artifact",
                                   candidates=[str(p.relative_to(run)) for p in found])
            continue
        source = found[0]
        if source.stat().st_size == 0:
            artifacts[kind] = dict(status="blocked", reason="empty final artifact")
            continue
        compress = kind in {"gds", "spef", "def"} and source.suffix != ".gz"
        dest = Path("artifacts") / (source.name + (".gz" if compress else ""))
        item = package.copy(source, dest, compress)
        artifacts[kind] = dict(status="packaged", **item)

    for entry in checks.values():
        entry["evidence"] = [
            {key: package.copied[path][key] for key in ("path", "sha256")}
            for path in entry.pop("_paths")
        ]
    provenance_issues = []
    if not manifest.get("input_sha256"):
        provenance_issues.append("manifest has no frozen input hashes")
    if not manifest.get("provenance", {}).get("image_id"):
        provenance_issues.append("manifest has no image ID")
    if not (run / "toolchain.log").is_file():
        provenance_issues.append("toolchain/PDK inventory missing")
    acceptance = dict(
        schema_version=SCHEMA_VERSION,
        generated_utc=datetime.now(timezone.utc).isoformat(),
        top=config["top"], clock_hz=config["clock_hz"], configuration=config,
        status="partial", checks=checks, artifacts=artifacts,
        provenance_issues=provenance_issues, metrics=metrics,
        metric_issues=metric_issues, geometry=geometry,
        physical_signoff="not-established",
        limitations=[
            "Packaging hashes are integrity evidence, not verification verdicts.",
            "Functional checks require independent campaign evidence.",
            "Routed connectivity is established only by a positive full-layout "
            "LVS match bound to the packaged GDS/CDL; ODB wire presence alone "
            "is insufficient.",
            "Timing covers loaded libraries/RC model only, not foundry signoff.",
            "KLayout deck scope/options must be reviewed; cached DRC deck disables "
            "FEOL (BEOL and offgrid stay enabled).",
            "PVT STA (when present) is three single-RC SPEF corners, not full "
            "multi-corner max/min RC.",
        ],
    )
    (run / base).mkdir(parents=True, exist_ok=True)
    # Record the exact adapter sources, not merely the RTL provenance.
    for source in (Path(__file__).resolve(),
                   Path(__file__).resolve().parents[1] / "chip/syn/campaign/verify.tcl"):
        target = run / base / "provenance" / source.name
        shutil.copyfile(source, target)
        package.inventory.append(dict(path=str(target.relative_to(run)),
                                      sha256=digest(target), bytes=target.stat().st_size,
                                      source="packaging adapter"))
    write_json(run / base / "inventory.json", package.inventory)
    write_json(run / "acceptance.json", acceptance)
    summary = [
        "# Physical evidence assessment", "",
        "**Partial evidence only; physical signoff is not established.**", "",
        "| Check | Status | Reason |", "| --- | --- | --- |",
        *(f"| {name} | {entry['status']} | {entry['reason'].replace('|', '/')} |"
          for name, entry in checks.items()),
        "", "See `acceptance.json` for metrics, scope and evidence checksums.",
        "See `reports/physical/inventory.json` for all packaged files and raw-source hashes.",
    ]
    (run / base / "summary.md").write_text("\n".join(summary) + "\n")
    return acceptance


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--variant", default="base")
    args = parser.parse_args(argv)
    try:
        result = package_run(args.run_dir, args.variant)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"physical_reports: {error}", file=sys.stderr)
        return 2
    print(json.dumps(dict(status=result["status"], checks={
        name: entry["status"] for name, entry in result["checks"].items()
    }), indent=2))
    # Zero means packaging succeeded. check_acceptance.py is the separate gate.
    return 0


if __name__ == "__main__":
    sys.exit(main())
