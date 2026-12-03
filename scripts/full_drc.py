#!/usr/bin/env python3
"""Run the pinned, minimally FEOL-enabled ORFS deck; not foundry signoff."""
import argparse
import collections
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb"
DECK = "/OpenROAD-flow-scripts/flow/platforms/sky130hd/drc/sky130hd.lydrc"
ORIGINAL = "029722ea1fc2cf8c48f09fc670c0b72efb295f799c4eb236b7e9767930ecf772"
MODIFIED = "4f75e673afea7b646cb56bc568cf7c41a8e0541e8f2c1e8d3ea3991a11087a0a"
OLD = b"FEOL    = false # front-end-of-line checks"
NEW = b"FEOL    = true # front-end-of-line checks"
INPUT = ROOT / "runs/rate-16k/initial/artifacts/6_final.gds.gz"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def patch_deck(data):
    if digest(data) != ORIGINAL or data.count(OLD) != 1:
        raise ValueError("original deck digest or FEOL line mismatch")
    result = data.replace(OLD, NEW)
    if digest(result) != MODIFIED:
        raise ValueError("modified deck digest mismatch")
    return result


def record(kind, datatype=0, data=b""):
    return struct.pack(">HBB", len(data) + 4, kind, datatype) + data


def control_gds():
    # 1 nm DBU, fixed timestamps, three separated rectangles. Coordinates
    # are integer nanometres: nwell 100 nm, metal 100 nm, off-grid diffusion.
    i2 = lambda *v: struct.pack(">" + "h" * len(v), *v)
    text = lambda s: s.encode() + (b"\0" if len(s) % 2 else b"")
    # GDS base-16 real encoding of 0.001 user units and 1e-9 metres.
    units = bytes.fromhex("3e4189374bc6a7f0 3944b82fa09b5a54")
    stamp = i2(*( [2020, 1, 1, 0, 0, 0] * 2))
    out = record(0, 2, i2(600)) + record(1, 2, stamp)
    out += record(2, 6, text("CONTROL")) + record(3, 5, units)
    out += record(5, 2, stamp) + record(6, 6, text("CONTROL"))
    for layer, x1, y1, x2, y2 in [(64, 0, 0, 100, 1000),
                                   (68, 2000, 0, 2100, 1000),
                                   (65, 4001, 0, 5001, 1000)]:
        coords = (x1, y1, x2, y1, x2, y2, x1, y2, x1, y1)
        out += record(8) + record(13, 2, i2(layer)) + record(14, 2, i2(20))
        out += record(16, 3, struct.pack(">10i", *coords)) + record(17)
    return out + record(7) + record(4)


def read_markers(path, selected=(), expected_top=None):
    counts = collections.Counter()
    geometry = collections.defaultdict(list)
    root = None
    required = set()
    depth = 0
    top = None
    for event, elem in ET.iterparse(path, events=("start", "end")):
        if root is None:
            root = elem.tag
            if root != "report-database":
                raise ValueError("not a KLayout report database")
        if event == "start":
            depth += 1
            if depth == 2 and elem.tag in ("items", "categories", "top-cell"):
                required.add(elem.tag)
        else:
            if depth == 2 and elem.tag == "top-cell":
                top = elem.text
            depth -= 1
        if event == "end" and elem.tag == "item":
            category = elem.findtext("category")
            if not category or elem.find("values") is None:
                raise ValueError("malformed marker")
            category = category.strip("'\"")
            counts[category] += 1
            if category in selected:
                geometry[category].append((elem.findtext("cell"),
                                           tuple(v.text for v in elem.findall("values/value"))))
            elem.clear()
    if required != {"items", "categories", "top-cell"}:
        raise ValueError("incomplete report database")
    if not top or (expected_top and top != expected_top):
        raise ValueError(f"unexpected report top cell: {top!r}")
    return dict(sorted(counts.items())), {k: sorted(v) for k, v in geometry.items()}


def check_controls(original, modified):
    oc, og = original
    mc, mg = modified
    errors = []
    if oc.get("nwell.1", 0) or not mc.get("nwell.1", 0):
        errors.append("FEOL negative/positive control did not behave as expected")
    for category in ("m1.1", "diff_OFFGRID"):
        if not oc.get(category) or not mc.get(category):
            errors.append(f"missing {category} control")
        elif og.get(category) != mg.get(category):
            errors.append(f"{category} marker geometry changed")
    return errors


def verify_inputs(run):
    manifest = json.loads((run / "manifest.json").read_text())
    checked = {}
    for name, expected in manifest["input_sha256"].items():
        path = (run / name).resolve()
        if not path.is_relative_to((run / "inputs").resolve()) or not path.is_file():
            raise ValueError(f"invalid manifest input path: {name}")
        actual = file_hash(path)
        if actual != expected:
            raise ValueError(f"source input hash mismatch: {name}")
        checked[name] = actual
    if not checked:
        raise ValueError("empty source input inventory")
    return checked


def run_cmd(args, log, stdout_file=None):
    with open(log, "wb") as f:
        f.write(("$ " + json.dumps(args) + "\n").encode())
        f.flush()
        p = subprocess.run(args, stdout=stdout_file or f, stderr=f, check=False)
        f.write(f"\nexit_status={p.returncode}\n".encode())
    if p.returncode:
        raise RuntimeError(f"command failed ({p.returncode}): {args[0]}; see {log}")


def container_args(work):
    return ["podman", "run", "--rm", "--network=none", "--pull=never",
            "--userns=keep-id", "--user", f"{os.getuid()}:{os.getgid()}",
            "--cpus=2", "--memory=6g", "--pids-limit=4096",
            "-e", "HOME=/tmp", "-v", f"{work}:/work:rw", "-w", "/work",
            "--entrypoint", "klayout", IMAGE]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True,
                    help="new directory under runs/full-drc")
    args = ap.parse_args()
    base = (ROOT / "runs/full-drc").resolve()
    output = args.output.resolve()
    if not output.is_relative_to(base) or output == base:
        ap.error("output must be a new directory beneath runs/full-drc")
    output.mkdir(parents=True, exist_ok=False)
    summary = {"status": "blocked", "image_id": IMAGE, "controls": "not-run",
               "layout": "not-run", "limitations": [
                   "Available ORFS deck, not foundry signoff; missing rules and deck behavior are not repaired.",
                   "Other physical verification, including LVS, is outside this run."]}
    try:
        inspect = subprocess.run(["podman", "image", "inspect", "--format", "{{.Id}}", IMAGE],
                                 capture_output=True, text=True, check=True).stdout.strip()
        if inspect.removeprefix("sha256:") != IMAGE:
            raise ValueError("resolved image ID mismatch")
        summary["resolved_image_id"] = inspect
        data = subprocess.run(["podman", "run", "--rm", "--network=none", "--pull=never",
                               "--entrypoint", "cat", IMAGE, DECK],
                              capture_output=True, check=True).stdout
        modified = patch_deck(data)
        (output / "original.lydrc").write_bytes(data)
        (output / "feol.lydrc").write_bytes(modified)
        summary["deck_sha256"] = {"original": digest(data), "feol": digest(modified)}
        summary["source"] = {"script_sha256": file_hash(Path(__file__)),
                             "commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                                      capture_output=True, text=True, check=True).stdout.strip(),
                             "manifest_sha256": file_hash(ROOT / "runs/rate-16k/initial/manifest.json"),
                             "compressed_gds_sha256": file_hash(INPUT)}
        summary["source"]["input_sha256"] = verify_inputs(INPUT.parents[1])
        with tempfile.TemporaryDirectory(prefix="full-drc-") as temp:
            work = Path(temp)
            shutil.copyfile(output / "original.lydrc", work / "original.lydrc")
            shutil.copyfile(output / "feol.lydrc", work / "feol.lydrc")
            (work / "control.gds").write_bytes(control_gds())
            summary["control_gds_sha256"] = file_hash(work / "control.gds")
            shutil.copyfile(work / "control.gds", output / "control.gds")
            common = container_args(work)
            run_cmd(common + ["-v"], output / "tool.log")
            reports = []
            for deck in ("original", "feol"):
                db = work / f"control-{deck}.lyrdb"
                run_cmd(common + ["-b", "-r", f"/work/{deck}.lydrc", "-rd",
                                  "in_gds=/work/control.gds", "-rd",
                                  f"report_file=/work/{db.name}"], output / f"control-{deck}.log")
                reports.append(read_markers(db, ("m1.1", "diff_OFFGRID"), "CONTROL"))
                shutil.copyfile(db, output / db.name)
            errors = check_controls(*reports)
            summary["control_counts"] = {"original": reports[0][0], "feol": reports[1][0]}
            summary["control_errors"] = errors
            summary["controls"] = "failed" if errors else "passed"
            with gzip.open(INPUT, "rb") as src, open(work / "layout.gds", "wb") as dst:
                shutil.copyfileobj(src, dst)
            summary["source"]["gds_sha256"] = file_hash(work / "layout.gds")
            if file_hash(INPUT) != summary["source"]["compressed_gds_sha256"]:
                raise ValueError("compressed input changed during decompression")
            summary["layout"] = "running"
            (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
            run_cmd(common + ["-b", "-r", "/work/feol.lydrc", "-rd",
                              "in_gds=/work/layout.gds", "-rd",
                              "report_file=/work/layout.lyrdb"], output / "layout.log")
            counts, _ = read_markers(work / "layout.lyrdb", expected_top="tt_um_anchor")
            summary["layout_counts"] = counts
            summary["layout_marker_count"] = sum(counts.values())
            summary["layout"] = "failed" if counts else "clean-within-deck"
            with open(work / "layout.lyrdb", "rb") as src, gzip.open(output / "layout.lyrdb.gz", "wb") as dst:
                shutil.copyfileobj(src, dst)
            summary["layout_report_sha256"] = file_hash(output / "layout.lyrdb.gz")
            summary["status"] = "failed" if errors or counts else "completed-not-signoff"
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError, ET.ParseError) as exc:
        summary["error"] = str(exc)
    finally:
        (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["status"] == "completed-not-signoff" else 1


if __name__ == "__main__":
    raise SystemExit(main())
