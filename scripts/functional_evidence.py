"""Fail-closed functional simulation evidence importers; never physical signoff.

See chip/doc/functional_evidence.md for the interface and trust boundary.
"""
import csv
import hashlib
import importlib.util
import json
import math
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATES = (16000, 20000, 25000, 30000, 35000, 40000, 45000, 50000)
REFERENCE = "chip/dv/campaign/reference.py"
REFERENCE_SHA = "9a20660c44a9177ed2664242e0454640a94f3228041c0fb30c18d1e7ba7bf6dc"
RTL = ("pkg/globals.sv", "regfile.sv", "sample_in.sv", "anti_noise.sv",
       "error_block.sv", "s_hat_fir.sv", "anchor_top.sv", "mmio_regs.sv",
       "serial_bridge.sv", "tt_um_anchor.sv")
SOURCES = tuple("chip/rtl/" + p for p in RTL) + (
    "chip/dv/pkg/dv_globals.sv", "chip/dv/spi_campaign/run.py",
    "chip/dv/spi_campaign/spi_campaign_tb.sv", REFERENCE)
ARTIFACTS = ("simulation.log", "stim.txt", "shat.mem", "trace.csv", "trace.csv.w")


class Blocked(Exception):
    pass


class Failed(Exception):
    pass


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_at(root, relative):
    root = Path(root).resolve()
    path = Path(relative)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise Blocked(f"unsafe path: {relative}")
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise Blocked(f"symlink not allowed: {relative}")
    if not current.is_file() or not current.stat().st_size:
        raise Blocked(f"missing or empty file: {current}")
    return current


def checked(root, relative, expected):
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise Blocked(f"missing SHA-256: {relative}")
    path = file_at(root, relative)
    if sha(path) != expected:
        raise Blocked(f"checksum mismatch: {path}")
    return path


def json_file(path):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f"duplicate key: {k}")
            obj[k] = v
        return obj
    with path.open() as f:
        value = json.load(f, object_pairs_hook=unique,
                          parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def int_value(value, name, minimum=0):
    if type(value) is not int or value < minimum:
        raise Blocked(f"invalid {name}")
    return value


def result(kind, status, reason, **fields):
    return dict(schema="anc.functional-evidence.v1", check=kind, status=status,
                reason=reason, scope="digital simulation only; not physical chip signoff",
                **fields)


def import_spi(manifest_path, manifest_sha256, report_path, report_sha256,
               check="spi_throughput", source_root=ROOT):
    """Import SPI campaign per the manifest configuration; returns JSON-compatible dict.

    The two expected digests must come from an independently frozen inventory.
    """
    try:
        if check not in ("spi_throughput", "closed_loop"):
            raise Blocked("unsupported check for full SPI campaign")
        manifest_path, report_path = Path(manifest_path), Path(report_path)
        manifest = json_file(checked(manifest_path.parent, manifest_path.name, manifest_sha256))
        report = json_file(checked(report_path.parent, report_path.name, report_sha256))
        c = manifest["configuration"]
        rate = int_value(c["sample_hz"], "sample rate", 1)
        taps = rate // 500
        if (rate not in RATES or c.get("tap_policy") != "span2ms"
            or c.get("w_taps") != taps or c.get("shat_taps") != taps
            or c.get("clock_hz") != 25000000 or c.get("top") != "tt_um_anchor"
            or c.get("platform") != "sky130hd"):
            raise Blocked("unsupported or mismatched physical configuration")
        if (report.get("schema_version") != 1 or report.get("top") != "tt_um_anchor"
            or report.get("tap_policy") != "span2ms" or report.get("clock_hz") != 25000000
            or not str(report.get("interface", "")).startswith("full SPI closed-loop: X write + 4x Y read + E write")):
            raise Blocked("unsupported SPI report model or configuration")
        entries = report["results"]
        matches = [x for x in entries if x.get("rate_hz") == rate]
        if len(matches) != 1:
            raise Blocked("missing or duplicate rate result")
        row = matches[0]
        if row.get("taps") != taps:
            raise Blocked("rate/taps mismatch")
        # Record actual negative results even when later provenance is unavailable.
        if row.get("status") == "unsupported" or 576 > 25000000 // rate:
            raise Failed("full SPI protocol unsupported at this rate")
        if (row.get("status") == "fail" or row.get("pass_fail") == "fail"
            or (type(row.get("deadline_misses")) is int and row["deadline_misses"] > 0)):
            raise Failed("reported SPI failure or deadline misses")
        if (row.get("status") != "pass" or row.get("pass_fail") != "pass"
            or row.get("returncode") != 0 or row.get("throughput_eligible") is not True
            or row.get("arithmetic_verified") is not True or row.get("errors") != 0
            or row.get("arithmetic_errors") != 0 or row.get("deadline_misses") != 0):
            raise Blocked("missing or inconsistent verified SPI result")
        seed = int_value(report["seed"], "seed")
        samples = int_value(row["samples"], "samples", 1)
        if report.get("samples") != samples or row.get("min_slot_cycles") != 25000000 // rate:
            raise Blocked("sample count or slot configuration mismatch")
        if row.get("protocol_minimum_cycles") != 576 or report.get("protocol_minimum_cycles") != 576:
            raise Blocked("unsupported SPI protocol")
        hashes = report["source"]["checksums"]
        physical_hashes = manifest["input_sha256"]
        for p in SOURCES:
            checked(source_root, p, hashes.get(p))
        if hashes.get(REFERENCE) != REFERENCE_SHA:
            raise Blocked("unsupported reference model")
        for p in RTL:
            expected = physical_hashes.get("inputs/rtl/" + p)
            checked(manifest_path.parent, "inputs/rtl/" + p, expected)
            if expected != hashes["chip/rtl/" + p]:
                raise Blocked(f"simulation/physical RTL mismatch: {p}")
        for p in ("inputs/config.mk", "inputs/constraint.sdc"):
            checked(manifest_path.parent, p, physical_hashes.get(p))
        # Extended reports must retain a checksum of the actual build log.
        build = [x for x in report["builds"] if x.get("taps") == taps]
        if len(build) != 1 or build[0].get("status") != "pass" or build[0].get("returncode") != 0:
            raise Blocked("missing successful build")
        build_path = f".build/t{taps}/build.log"
        build_log = checked(report_path.parent, build_path, build[0].get("log_sha256"))
        build_command = shlex.split(build_log.read_text().splitlines()[0])
        if (len(build_command) < 3 or build_command[0] != "$"
            or Path(build_command[1]).name != "verilator"
            or not {"--binary", "--timing", "--assert", f"-DANC_TAP_LEN={taps}"}.issubset(build_command)
            or not any(build_command[i:i+2] == ["--top-module", "spi_campaign_tb"]
                       for i in range(len(build_command) - 1))
            or any(not any(x.endswith("/" + p) for x in build_command) for p in SOURCES
                   if p not in (REFERENCE, "chip/dv/spi_campaign/run.py"))):
            raise Blocked("build log does not identify the expected SPI compilation")
        d = f"r{rate}_t{taps}"
        paths = {p: checked(report_path.parent, f"{d}/{p}", row["artifact_sha256"].get(p))
                 for p in ARTIFACTS}
        log = paths["simulation.log"].read_text()
        marker = f"SPI_CAMPAIGN_DONE taps={taps} rate={rate} samples={samples} "
        if marker not in log or re.search(r"(?i)(%fatal|\bfatal\b|assertion failed|\berror\b)", log):
            raise Blocked("simulation log lacks clean completion")
        if row.get("command") != log.splitlines()[0].removeprefix("$ "):
            raise Blocked("simulation command/log mismatch")
        for arg in (f"+rate={rate}", f"+samples={samples}", f"+expected_taps={taps}"):
            if arg not in row["command"].split():
                raise Blocked("simulation command configuration mismatch")
        _verify_trace(paths, rate, taps, seed, samples, row, source_root)
        evidence = [{"path": str(p), "sha256": sha(p)} for p in paths.values()]
        evidence.extend([{"path": str(manifest_path), "sha256": manifest_sha256},
                         {"path": str(report_path), "sha256": report_sha256},
                         {"path": str(report_path.parent / build_path), "sha256": build[0]["log_sha256"]}])
        return result(check, "passed", "verified SPI simulation and independent arithmetic replay",
                      method="spi_campaign_trace_replay_v1", rate_hz=rate, taps=taps,
                      seed=seed, samples=samples, evidence=evidence)
    except Failed as e:
        return result(check, "failed", str(e))
    except (Blocked, OSError, ValueError, KeyError, TypeError, IndexError, csv.Error) as e:
        return result(check, "blocked", str(e))


def _verify_trace(paths, rate, taps, seed, samples, row, source_root):
    # This adapter only executes the explicitly pinned model shipped with it.
    model_path = checked(source_root, REFERENCE, REFERENCE_SHA)
    spec = importlib.util.spec_from_file_location("_anc_reference", model_path)
    ref = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = ref
    spec.loader.exec_module(ref)
    shat = ref.secondary(taps)
    expected_mem = [v & 0xffff for v in shat]
    if [int(x, 16) for x in paths["shat.mem"].read_text().split()] != expected_mem:
        raise Blocked("secondary-path stimulus mismatch")
    prime = ref.prime_stimulus(taps, seed)
    codes = [min(2047, max(-2048, round(
        (0.28 * math.sin(2 * math.pi * 300 * n / rate)
         + 0.17 * math.sin(2 * math.pi * 1100 * n / rate)) * 2048))) + 2048
             for n in range(taps + samples)]
    codes[:taps] = prime
    if [int(x) for x in paths["stim.txt"].read_text().split()] != codes:
        raise Blocked("seeded stimulus mismatch")
    model, plant = ref.Reference(shat), ref.Plant(shat)
    for code in prime:
        model.step(code, 2048)
        plant.x = [ref.code_to_q15(code)] + plant.x[:-1]
    with paths["trace.csv"].open(newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != samples:
        raise Blocked("trace sample count mismatch")
    max_latency = 0
    for n, raw in enumerate(rows):
        v = {k: int(x) for k, x in raw.items()}
        if v["index"] != n or v["x_code"] != codes[taps + n]:
            raise Failed("trace stimulus mismatch")
        feedback = plant.step(v["x_code"], v["y_acc"])
        expected = model.step(v["x_code"], v["e_code"])
        if (v["y_acc"] != expected.y_acc or any(v[k] != feedback[k]
            for k in ("e_code", "d_q15", "e_q15", "y_q15"))):
            raise Failed("independent arithmetic or feedback mismatch")
        slot = (n + 1) * 25000000 // rate - n * 25000000 // rate
        if v["slot_cycles"] != slot or v["spi_frames"] < 6 or v["latency_cycles"] < 576:
            raise Blocked("invalid cadence or SPI frame/latency")
        if v["latency_cycles"] >= slot:
            raise Failed("SPI deadline missed")
        max_latency = max(max_latency, v["latency_cycles"])
    if [int(x) for x in paths["trace.csv.w"].read_text().split()] != model.weights:
        raise Failed("final weights mismatch")
    if row.get("max_latency") != max_latency:
        raise Blocked("reported maximum latency mismatch")


def inspect_historical_gate(report_path, report_sha256):
    """Historical gate reports are diagnostic only, never acceptance evidence."""
    try:
        p = Path(report_path)
        report = json_file(checked(p.parent, p.name, report_sha256))
        results = report.get("results", {})
        reasons = []
        for side in ("rtl", "gate"):
            r = results.get(side)
            if not isinstance(r, dict):
                reasons.append(f"{side} simulation missing/skipped")
            elif r.get("fatal_lines"):
                reasons.append(f"{side} fatal output despite historical verdict")
            elif r.get("rc") != 0:
                reasons.append(f"{side} nonzero or missing return code")
        reasons.append("historical runner can false-pass; original logs and bound configuration required")
        return result("synthesized_behavior", "blocked", "; ".join(reasons),
                      method="historical_gate_diagnostic_v1",
                      evidence=[{"path": str(p), "sha256": report_sha256}])
    except (Blocked, OSError, ValueError, KeyError, TypeError) as e:
        return result("synthesized_behavior", "blocked", str(e))


def inspect_host_stress(report_path, report_sha256, rate):
    """Inspect the historical parallel-core report without binding it to a chip."""
    try:
        p = Path(report_path)
        report = json_file(checked(p.parent, p.name, report_sha256))
        if (report.get("schema_version") != 1 or report.get("scope") != "stress"
            or report.get("top") != "anchor_top" or report.get("tap_policy") != "span2ms"
            or rate not in RATES):
            raise Blocked("unsupported stress report or rate")
        rows = [x for x in report["rates"] if x.get("rate_hz") == rate]
        if len(rows) != 1 or rows[0].get("taps") != rate // 500:
            raise Blocked("missing or mismatched stress rate")
        row = rows[0]
        if row.get("status") == "fail" or any(
            type(v) is int and v > 0 for v in row.get("errors", {}).values()
        ):
            raise Failed("parallel core stress reports errors")
        raise Blocked("parallel core stress is not full-wrapper throughput; "
                      "original per-rate logs and configuration binding are unavailable")
    except Failed as e:
        return result("datapath_throughput", "failed", str(e))
    except (Blocked, OSError, ValueError, KeyError, TypeError) as e:
        return result("datapath_throughput", "blocked", str(e))
