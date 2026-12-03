#!/usr/bin/env python3
"""Full closed-loop SPI throughput campaign over tt_um_anchor.

For each span2ms point (16..50 kHz -> 32..100 taps): builds the TB with
-DANC_TAP_LEN, runs the complete Y protocol (X write + 4x Y read + E
write, error from the actually-read Y through the integer plant), and
checks every sample's y_acc plus the final w[] against the independent
integer scoreboard (chip/dv/campaign/reference.py). 45/50 kHz are
reported unsupported when the 576-cycle protocol minimum exceeds the
sample budget -- never passed.

Compact JSON + per-rate logs go under --out (default runs/spi-throughput).
"""

import argparse
import csv
import hashlib
import json
import math
import os
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RTL = ROOT / "chip/rtl"
CAMP = ROOT / "chip/dv/campaign"
sys.path.insert(0, str(CAMP))
import reference as ref  # independent integer scoreboard (not RTL)

CLOCK_HZ = 25_000_000
POINTS = [(16000, 32), (20000, 40), (25000, 50), (30000, 60),
          (35000, 70), (40000, 80), (45000, 90), (50000, 100)]
PROTOCOL_MIN = 6 * 24 * 4  # 6 frames, 24 bits, 4 core cycles/bit = 576

SOURCES = [RTL / "pkg/globals.sv", ROOT / "chip/dv/pkg/dv_globals.sv"] + [
    RTL / n for n in ("regfile.sv", "sample_in.sv", "anti_noise.sv",
                      "error_block.sv", "s_hat_fir.sv", "anchor_top.sv",
                      "mmio_regs.sv", "serial_bridge.sv", "tt_um_anchor.sv")
] + [HERE / "spi_campaign_tb.sv"]


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def capture(cmd):
    try:
        return subprocess.check_output(cmd, cwd=ROOT, text=True,
                                       stderr=subprocess.STDOUT).strip()
    except (OSError, subprocess.CalledProcessError) as e:
        return f"unavailable: {e}"


def execute(cmd, log, timeout):
    with log.open("w") as s:
        s.write("$ " + shlex.join(str(c) for c in cmd) + "\n")
        s.flush()
        try:
            c = subprocess.run(cmd, cwd=log.parent, stdout=s,
                               stderr=subprocess.STDOUT, timeout=timeout)
            return c.returncode, None
        except subprocess.TimeoutExpired:
            return None, f"timeout after {timeout}s"
        except OSError as e:
            return None, str(e)


def min_slot(rate):
    return min((n + 1) * CLOCK_HZ // rate - n * CLOCK_HZ // rate
               for n in range(1024))


def tones(count, rate, seed=7):
    out = []
    for n in range(count):
        v = 0.28 * math.sin(2 * math.pi * 300 * n / rate)
        v += 0.17 * math.sin(2 * math.pi * 1100 * n / rate)
        out.append(min(2047, max(-2048, round(v * 2048))) + 2048)
    return out


def check_trace(trace, wfile, shat, prime, codes, rows_expected):
    model = ref.Reference(shat)
    plant = ref.Plant(shat)
    for c in prime:  # prime: x only, e stays 0
        model.step(c, 2048)
        xq = ref.code_to_q15(c)
        plant.x = [xq] + plant.x[:-1]
    arith_errs, deadline_misses = 0, 0
    first = []
    max_lat, max_slot = 0, 0
    tot_frames = 0
    with trace.open(newline="") as s:
        rows = list(csv.DictReader(s))
    if len(rows) != rows_expected:
        return dict(status="fail", reason=f"trace rows {len(rows)} != {rows_expected}")
    for n, r in enumerate(rows):
        v = {k: int(v) for k, v in r.items()}
        if v["index"] != n or v["x_code"] != codes[len(prime) + n]:
            arith_errs += 1
            if len(first) < 10:
                first.append(dict(sample=n, field="stimulus",
                                  actual=[v["index"], v["x_code"]],
                                  expected=[n, codes[len(prime) + n]]))
        fb = plant.step(v["x_code"], v["y_acc"])
        st = model.step(v["x_code"], v["e_code"])
        for field, exp in (("y_acc", st.y_acc), ("e_code", fb["e_code"]),
                           ("d_q15", fb["d_q15"]), ("e_q15", fb["e_q15"]),
                           ("y_q15", fb["y_q15"])):
            if v[field] != exp:
                arith_errs += 1
                if len(first) < 10:
                    first.append(dict(sample=n, field=field,
                                      actual=v[field], expected=exp))
        if v["latency_cycles"] >= v["slot_cycles"]:
            deadline_misses += 1
            if len(first) < 10:
                first.append(dict(sample=n, field="deadline",
                                  actual=v["latency_cycles"],
                                  expected=f"< {v['slot_cycles']}"))
        max_lat = max(max_lat, v["latency_cycles"])
        max_slot = max(max_slot, v["slot_cycles"])
        tot_frames += v["spi_frames"]
    w_actual = [int(x) for x in wfile.read_text().split()]
    if w_actual != model.weights:
        arith_errs += 1
        bad = [(k, a, e) for k, (a, e) in enumerate(zip(w_actual, model.weights)) if a != e][:10]
        first.append(dict(field="final_w", mismatches=bad,
                          count=sum(1 for a, e in zip(w_actual, model.weights) if a != e)))
    ok = (arith_errs == 0 and deadline_misses == 0)
    return dict(status="pass" if ok else "fail", errors=arith_errs + deadline_misses,
                arithmetic_errors=arith_errs, deadline_misses=deadline_misses,
                first_errors=first, max_latency=max_lat,
                frames_per_sample=tot_frames / len(rows) if rows else 0)


def run(args):
    rates = POINTS if not args.rates else [
        p for p in POINTS if p[0] // 1000 in args.rates]
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ImportError, ValueError):
        pass
    source_checksums = {
        str(path.relative_to(ROOT)): sha256(path)
        for path in SOURCES + [HERE / "run.py", CAMP / "reference.py"]
    }
    source_content_hash = hashlib.sha256(
        json.dumps(source_checksums, sort_keys=True).encode()).hexdigest()
    report = dict(schema_version=1, status="running",
                  interface="full SPI closed-loop: X write + 4x Y read + E write; "
                  "error from actually-read Y (NOT observation-only X/E)",
                  clock_hz=CLOCK_HZ, top="tt_um_anchor", sclk="clk/4 (2 cycles/half-period)",
                  protocol_minimum_cycles=PROTOCOL_MIN, tap_policy="span2ms",
                  seed=args.seed, samples=args.samples,
                  source=dict(commit=os.environ.get("ANC_SOURCE_COMMIT") or capture(["git", "rev-parse", "HEAD"]),
                              git_status=capture(["git", "status", "--short"]),
                              content_sha256=source_content_hash, checksums=source_checksums,
                              container_digest=os.environ.get("ANC_CONTAINER_DIGEST", "unknown/not supplied")),
                  environment=dict(verilator=capture([args.verilator, "--version"]),
                                   oracle_build="g++ " + capture(["g++", "--version"]).splitlines()[0]
                                   if shutil.which("g++") else "g++ unavailable"),
                  results=[])
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")

    # oracle cross-check: C++ budget table vs python budget math
    oracle = out / ".build" / "budget_oracle"
    oracle.parent.mkdir(exist_ok=True)
    oc = subprocess.run(["g++", "-O2", "-std=c++17", "-o", str(oracle),
                         str(HERE / "spi_campaign.cpp")],
                        capture_output=True, text=True, cwd=ROOT)
    oracle_json = None
    if oc.returncode == 0:
        oracle_json = json.loads(subprocess.check_output(
            [str(oracle)], text=True))
        for entry in oracle_json["rates"]:
            assert entry["min_slot_cycles"] == min_slot(entry["rate_hz"]), \
                f"oracle mismatch at {entry['rate_hz']}"
        assert oracle_json["protocol_min_cycles"] == PROTOCOL_MIN
        report["oracle"] = "pass: C++ oracle agrees on all 8 budgets"
    else:
        report["oracle"] = f"blocked: {oc.stderr[-500:]}"
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")

    binaries = {}
    need_taps = sorted({t for r, t in rates if PROTOCOL_MIN <= min_slot(r)})
    for taps in need_taps:
        build = out / ".build" / f"t{taps}"
        build.mkdir(parents=True, exist_ok=True)
        cmd = [args.verilator, "--binary", "--timing", "--assert",
               "--timescale", "1ns/1ps", "--x-initial", "unique",
               "--x-assign", "unique", "--top-module", "spi_campaign_tb",
               "-j", str(args.jobs), "--Mdir", str(build / "obj_dir"),
               "-o", "spi_sim", f"-DANC_TAP_LEN={taps}",
               "-Wno-fatal", "-Wno-WIDTH", "-Wno-WIDTHEXPAND",
               "-Wno-UNUSEDSIGNAL", "-Wno-UNUSEDPARAM", "-Wno-DECLFILENAME",
               "-Wno-IMPLICITSTATIC",
               "-I" + str(RTL / "pkg"), "-I" + str(ROOT / "chip/dv/pkg"),
               "-I" + str(ROOT / "chip/dv"),
               *[str(p) for p in SOURCES]]
        code, fail = execute(cmd, build / "build.log", args.build_timeout)
        report.setdefault("builds", []).append(
            dict(taps=taps, status="pass" if code == 0 else "fail",
                 returncode=code, error=fail, log_sha256=sha256(build / "build.log")))
        (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
        if code == 0:
            binaries[taps] = build / "obj_dir/spi_sim"

    for rate, taps in rates:
        r = dict(rate_hz=rate, taps=taps, samples=args.samples,
                 min_slot_cycles=min_slot(rate),
                 protocol_minimum_cycles=PROTOCOL_MIN)
        if PROTOCOL_MIN > r["min_slot_cycles"]:
            r.update(status="unsupported", pass_fail="unsupported",
                     reason=f"full-Y minimum {PROTOCOL_MIN} core cycles exceeds "
                     f"shortest {rate//1000}k slot {r['min_slot_cycles']} cycles "
                     f"before any STATUS polling; full interface cannot fit")
            report["results"].append(r)
            (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
            print(f"{rate} Hz / {taps} taps: unsupported", flush=True)
            continue
        d = out / f"r{rate}_t{taps}"
        d.mkdir(exist_ok=True)
        prime = ref.prime_stimulus(taps, args.seed)
        codes = tones(len(prime) + args.samples, rate)
        codes[:len(prime)] = prime
        shat = ref.secondary(taps)
        (d / "stim.txt").write_text("".join(f"{c}\n" for c in codes))
        (d / "shat.mem").write_text("".join(f"{v & 0xffff:04x}\n" for v in shat))
        cmd = [str(binaries[taps]), f"+rate={rate}", f"+samples={args.samples}",
               f"+expected_taps={taps}", f"+stim={d / 'stim.txt'}",
               f"+shat={d / 'shat.mem'}", f"+trace={d / 'trace.csv'}"]
        r["command"] = shlex.join(str(c) for c in cmd)
        t0 = time.monotonic()
        code_rc, fail = execute(cmd, d / "simulation.log", args.run_timeout)
        r["wall_seconds"] = time.monotonic() - t0
        r["returncode"] = code_rc
        if code_rc != 0:
            r.update(status="fail", pass_fail="fail",
                     reason=fail or "simulation/protocol assertion failed")
        else:
            try:
                chk = check_trace(d / "trace.csv", d / "trace.csv.w",
                                  shat, prime, codes, args.samples)
                r.update(chk)
                r["pass_fail"] = chk["status"]
                if chk["status"] == "pass":
                    r["reason"] = (f"full-Y closed loop bit-exact; max {chk['max_latency']} "
                                   f"cycles vs {r['min_slot_cycles']}-cycle budget, "
                                   f"{chk['frames_per_sample']:.1f} frames/sample")
                else:
                    r["reason"] = (f"arithmetic_errors={chk['arithmetic_errors']} "
                                   f"deadline_misses={chk['deadline_misses']}/{args.samples}; "
                                   f"max {chk['max_latency']} cycles vs "
                                   f"{r['min_slot_cycles']}-cycle budget")
            except (OSError, ValueError, KeyError) as e:
                r.update(status="fail", pass_fail="fail", reason=f"invalid trace: {e}")
        r["artifact_sha256"] = {p.name: sha256(p) for p in d.iterdir() if p.is_file()}
        r["throughput_eligible"] = r["status"] == "pass"
        r["arithmetic_verified"] = (r.get("arithmetic_errors") == 0)
        report["results"].append(r)
        (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
        print(f"{rate} Hz / {taps} taps: {r['status']}", flush=True)

    s = [x["status"] for x in report["results"]]
    report["status"] = ("fail" if "fail" in s else
                          "pass" if s and all(x in ("pass", "unsupported") for x in s)
                          else "blocked")
    report["pass_fail"] = report["status"]
    (out / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"{report['status']}: {out / 'results.json'}")
    return 0 if report["status"] in ("pass",) else 1


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--samples", type=int, default=256)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--rates", type=lambda s: [int(x) for x in s.split(",") if x],
                   default=None, help="subset in kHz, e.g. 16,25,40")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--verilator", default="verilator")
    p.add_argument("--build-timeout", type=int, default=600)
    p.add_argument("--run-timeout", type=int, default=900)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + f"_{os.getpid()}"
    p.add_argument("--out", type=Path, default=ROOT / "runs/spi-throughput" / stamp)
    return p


if __name__ == "__main__":
    try:
        sys.exit(run(parser().parse_args()))
    except (ValueError, OSError, AssertionError) as e:
        print(f"campaign configuration error: {e}", file=sys.stderr)
        sys.exit(2)
