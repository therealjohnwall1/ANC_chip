#!/usr/bin/env python3
"""Build, run and independently check the configurable ANC integrity campaign."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import time

if __package__:
    from . import reference as ref
else:
    import reference as ref

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RTL = ROOT / "chip/rtl"
SOURCES = [RTL / "pkg/globals.sv"] + [
    RTL / name for name in
    ("regfile.sv", "sample_in.sv", "anti_noise.sv", "error_block.sv",
     "s_hat_fir.sv", "anchor_top.sv")
] + [HERE / "stress_tb.sv"]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(command):
    try:
        return subprocess.check_output(command, cwd=ROOT, text=True, stderr=subprocess.STDOUT).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        return f"unavailable: {exc}"


def configurations(args):
    if args.matrix:
        if args.rate != 16000 or args.taps != 32:
            raise ValueError("--matrix cannot be combined with explicit --rate/--taps")
        taps = (32,) * len(ref.RATES) if args.matrix == "fixed32" else ref.TAPS
        return list(zip(ref.RATES, taps)), args.matrix
    policy = "baseline" if (args.rate, args.taps) == (16000, 32) else "explicit"
    return [(args.rate, args.taps)], policy


def execute(command, log, timeout):
    """Logs are artifacts, not captured/trimmed summaries. Never use a shell."""
    with log.open("w") as stream:
        stream.write("$ " + shlex.join(command) + "\n")
        stream.flush()
        try:
            completed = subprocess.run(command, cwd=log.parent, stdout=stream,
                                       stderr=subprocess.STDOUT, timeout=timeout)
            return completed.returncode, None
        except subprocess.TimeoutExpired:
            return None, f"timeout after {timeout}s"
        except OSError as exc:
            return None, str(exc)


def check_trace(path, shat, codes, rate, scenario, smoke=False, min_db=6.0,
                prime_codes=None, prime_trace=None, prime_policy="masked-mixed"):
    """Compare every sample/stage/tap; validate the feedback plant separately."""
    errors = dict(arithmetic=0, plant=0, timing=0, protocol=0, trace=0, safety=0)
    first_errors = []
    clips = dict(adc=0, dac=0, xf=0, weights=0)
    max_cycles, total_cycles, count, wraps = 0, 0, 0, 0
    epoch, epoch_index, previous_head = 0, 0, None
    d_energy, e_energy = 0, 0
    history_depth = 1 << len(shat).bit_length()
    if prime_codes is None:
        prime_codes = [2048] * (2 * len(shat) + 1)
    prime_rows = {}
    if prime_trace is not None:
        with prime_trace.open(newline="") as stream:
            for row in csv.DictReader(stream):
                values = {key: int(value) for key, value in row.items()}
                prime_rows.setdefault(values["epoch"], []).append(values)

    def check(category, label, actual, expected, index):
        if actual != expected:
            errors[category] += 1
            if len(first_errors) < 20:
                first_errors.append(dict(sample=index, category=category, field=label,
                                         actual=actual, expected=expected))

    def initialized(epoch):
        reference = ref.Reference(shat)
        feedback_plant = ref.Plant(shat, scenario == "fullscale")
        rows = prime_rows.get(epoch, [])
        if prime_trace is not None:
            check("trace", "prime_count", len(rows), len(prime_codes), -1)
        for n, code in enumerate(prime_codes):
            step = reference.step(code, 2048)
            feedback_plant.step(code, 0)
            if n < len(rows):
                expected = dict(epoch=epoch, index=n, x_code=code, y_acc=step.y_acc,
                                xf=step.xf, head=(n + 1) % history_depth)
                for field, value in expected.items():
                    if prime_policy == "flush-zero" and n < len(shat) and field in ("y_acc", "xf"):
                        continue  # Explicit legacy warmup; cannot certify zero padding.
                    check("arithmetic" if field in ("y_acc", "xf") else "protocol",
                          f"prime_{field}", rows[n][field], value, -1)
        return reference, feedback_plant

    if prime_trace is not None:
        check("protocol", "prime_epochs", sorted(prime_rows),
              [0, 1] if scenario == "reset" else [0], -1)
    model, plant = initialized(0)
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        expected_columns = (
            "index,epoch,x_code,e_code,y_acc,xf,mu,mu_saturated,d_q15,e_q15,"
            "y_q15,dac_clipped,adc_clipped,latency,slot_cycles,head"
        ).split(",") + [f"w{k}" for k in range(len(shat))]
        if reader.fieldnames != expected_columns:
            raise ValueError("unexpected trace schema")
        for n, raw in enumerate(reader):
            row = {key: int(value) for key, value in raw.items()}
            check("trace", "index", row["index"], n, n)
            if n >= len(codes):
                raise ValueError("extra trace sample")
            expected_epoch = int(scenario == "reset" and n >= len(codes) // 2)
            check("protocol", "epoch", row["epoch"], expected_epoch, n)
            if row["epoch"] != epoch:
                model, plant = initialized(row["epoch"])
                epoch, epoch_index, previous_head = row["epoch"], 0, None
            check("trace", "x_code", row["x_code"], codes[n], n)
            feedback = plant.step(row["x_code"], row["y_acc"])
            for field, expected in feedback.items():
                check("plant", field, row[field], expected, n)
            step = model.step(row["x_code"], row["e_code"])
            for field in ("y_acc", "xf", "mu", "mu_saturated"):
                check("arithmetic", field, row[field], int(getattr(step, field)), n)
            for k, expected in enumerate(step.weights):
                check("arithmetic", f"w{k}", row[f"w{k}"], expected, n)
            budget = ref.period_cycles(epoch_index, rate)
            check("timing", "slot_cycles", row["slot_cycles"], budget, n)
            if not 0 < row["latency"] < budget:
                check("timing", "deadline", row["latency"], f"0 < latency < {budget}", n)
            # Head is the next free raw-history slot.
            check("protocol", "head", row["head"],
                  (len(prime_codes) + 1 + epoch_index) % history_depth, n)
            if previous_head is not None and row["head"] < previous_head:
                wraps += 1
            previous_head = row["head"]
            max_cycles = max(max_cycles, row["latency"])
            total_cycles += budget
            clips["adc"] += row["adc_clipped"]
            clips["dac"] += row["dac_clipped"]
            clips["xf"] += step.xf_clipped
            clips["weights"] += step.weight_clips
            if n >= 3 * len(codes) // 4:
                # Use physical residual BEFORE ADC clipping, not a falsely
                # improved clipped microphone signal.
                d_energy += row["d_q15"] ** 2
                e_energy += row["e_q15"] ** 2
            epoch_index += 1
            count += 1
    check("trace", "sample_count", count, len(codes), count)
    # Clipping is permitted only in explicitly adversarial safety stimuli.
    # It never excuses an arithmetic or plant mismatch.
    if scenario in ("tones", "broadband", "silence", "amplitude", "rounding", "reset"):
        for field, value in clips.items():
            check("safety", f"unexpected_{field}_clipping", value, 0, count)
    elif scenario == "fullscale" and len(codes) >= 2 * len(shat) + 1:
        if clips["adc"] == 0 or clips["xf"] == 0:
            check("safety", "boundary_clipping_exercised",
                  [clips["adc"] > 0, clips["xf"] > 0], [True, True], count)
    attenuation = dict(status="not-applicable", db=None, minimum_db=None)
    if scenario in ("tones", "broadband"):
        attenuation.update(minimum_db=min_db, measured_window="last-quarter",
                           samples=max(0, count - 3 * len(codes) // 4))
        if d_energy > 0:
            # JSON has no infinity; a zero residual is represented explicitly.
            attenuation["db"] = 10 * math.log10(d_energy / e_energy) if e_energy else None
            attenuation["zero_residual"] = e_energy == 0
        if smoke:
            attenuation.update(status="not-run", reason="smoke profile: no convergence acceptance")
        elif len(codes) < 1024 or d_energy == 0:
            attenuation.update(status="blocked", reason="need >=1024 samples and nonzero disturbance")
        else:
            attenuation["status"] = "pass" if e_energy == 0 or attenuation["db"] >= min_db else "fail"
    passed = not any(errors.values()) and attenuation["status"] not in ("fail", "blocked")
    return dict(status="pass" if passed else "fail", pass_fail="pass" if passed else "fail",
                samples=count, errors=errors, first_errors=first_errors, clipping=clips,
                attenuation=attenuation, cycles=dict(max_processing=max_cycles,
                scheduled=total_cycles, minimum_budget=ref.CLOCK_HZ // rate),
                coverage=dict(history_wraps=wraps, reset_epochs=epoch + 1,
                              all_weights_checked_per_sample=len(shat),
                              prime_samples_per_epoch=len(prime_codes),
                              prime_outputs_compared=bool(prime_trace),
                              prime_policy=prime_policy))


def run(args):
    pairs, policy = configurations(args)
    scenarios = args.scenarios.split(",")
    if any(s not in ref.SCENARIOS for s in scenarios) or len(set(scenarios)) != len(scenarios):
        raise ValueError(f"choose unique scenarios from {','.join(ref.SCENARIOS)}")
    if args.samples < 2:
        raise ValueError("--samples must be >=2")
    if not 0 <= args.seed < 2**32:
        raise ValueError("--seed must fit unsigned 32 bits")
    if not math.isfinite(args.min_db):
        raise ValueError("--min-db must be finite")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    # Prevent large core dumps on a failed SystemVerilog assertion.
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ImportError, ValueError):
        pass
    source_files = SOURCES + [HERE / "reference.py", HERE / "run.py"]
    checksums = {str(p.relative_to(ROOT)): sha256(p) for p in source_files}
    source_hash = hashlib.sha256(json.dumps(checksums, sort_keys=True).encode()).hexdigest()
    # Builds use immutable source snapshots, not files that collaborators may
    # change halfway through the campaign.
    for source in source_files:
        target = out / "sources" / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    dirty = capture(["git", "diff", "--binary", "HEAD", "--", "chip/rtl", "chip/dv/campaign", "tests"])
    report = dict(schema_version=1, status="running", pass_fail=None,
                  scope="smoke" if args.smoke else "stress",
                  acceptance_eligible=not args.smoke and args.prime_policy == "masked-mixed",
                  acceptance_scope="core digital integrity only; other required evidence is listed in not_run",
                  top="anchor_top",
                  not_run=["SPI/MMIO wrapper", "existing golden/DV runners", "gate-level/equivalence",
                           "physical design/signoff", "analog/silicon validation"],
                  clock_hz=ref.CLOCK_HZ, tap_policy=policy,
                  interface="anchor_top parallel ADC/error ports; NOT SPI/MMIO throughput",
                  plant_fixture="synthetic fixed-discrete-index Q15 P/S; not a rate-resampled acoustic path",
                  tap_policy_approval="pending; matrix/explicit runs are exploratory",
                  seed=args.seed, invocation=shlex.join([sys.executable, *sys.argv]),
                  source=dict(commit=capture(["git", "rev-parse", "HEAD"]),
                              git_status=capture(["git", "status", "--short"]),
                              dirty_diff_sha256=hashlib.sha256(dirty.encode()).hexdigest(),
                              content_sha256=source_hash, checksums=checksums),
                  environment=dict(python=sys.version, platform=platform.platform(),
                                   verilator=capture([args.verilator, "--version"]),
                                   cxx=capture([os.environ.get("CXX", "c++"), "--version"]),
                                   container_digest=os.environ.get("ANC_CONTAINER_DIGEST", "unknown/not supplied")),
                  configuration=vars(args) | {"out": str(out)}, builds=[], results=[])
    # Path objects need normalization before serializing.
    report["configuration"]["out"] = str(out)

    def save():
        (out / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n")

    save()
    binaries = {}
    for taps in sorted({t for _, t in pairs}):
        build = out / f"build_t{taps}"
        build.mkdir()
        command = [args.verilator, "--binary", "--timing", "--assert", "--timescale", "1ns/1ps",
                   "--x-initial", "unique", "--x-assign", "unique", "-Wno-fatal",
                   "--top-module", "stress_tb", "-j", str(args.jobs),
                   "--Mdir", str(build / "obj_dir"), "-o", "stress_sim",
                   f"-DANC_TAP_LEN={taps}",
                   *[str(out / "sources" / p.relative_to(ROOT)) for p in SOURCES]]
        record = dict(taps=taps, command=shlex.join(command), log=str(build / "build.log"))
        if taps != 32 and "ANC_TAP_LEN" not in SOURCES[0].read_text():
            record.update(status="blocked", reason="globals.sv lacks shared -DANC_TAP_LEN contract")
        elif not shutil.which(args.verilator):
            record.update(status="blocked", reason=f"{args.verilator} not found")
        else:
            code, failure = execute(command, build / "build.log", args.build_timeout)
            record.update(status="pass" if code == 0 else "fail", returncode=code, error=failure)
            if code == 0:
                binaries[taps] = build / "obj_dir/stress_sim"
        report["builds"].append(record)
        save()
    for rate, taps in pairs:
        for scenario in scenarios:
            result = dict(rate_hz=rate, taps=taps, seed=args.seed, scenario=scenario,
                          clock_hz=ref.CLOCK_HZ, errors=None, attenuation=dict(status="not-run"),
                          cycles=None, status="blocked", pass_fail="blocked")
            if taps not in binaries:
                result["reason"] = "build unavailable; see builds"
                report["results"].append(result)
                continue
            directory = out / f"r{rate}_t{taps}_{scenario}"
            directory.mkdir()
            codes = ref.stimulus(scenario, args.samples, rate, args.seed, taps)
            shat = ref.scenario_secondary(taps, scenario)
            stimulus_file, shat_file, trace = (directory / name for name in ("x.txt", "shat.mem", "trace.csv"))
            stimulus_file.write_text("".join(f"{code}\n" for code in codes))
            shat_file.write_text("".join(f"{value & 0xffff:04x}\n" for value in shat))
            prime_codes = ref.prime_stimulus(taps, args.seed, args.prime_policy)
            prime_file, prime_trace = directory / "prime.txt", directory / "prime_trace.csv"
            prime_file.write_text("".join(f"{code}\n" for code in prime_codes))
            command = [str(binaries[taps]), f"+rate={rate}", f"+samples={args.samples}",
                       f"+expected_taps={taps}", f"+boundary={int(scenario == 'fullscale')}",
                       f"+reset_at={args.samples // 2 if scenario == 'reset' else -1}",
                       f"+stim={stimulus_file}", f"+shat={shat_file}", f"+trace={trace}",
                       f"+prime={prime_file}", f"+prime_trace={prime_trace}", f"+prime_count={len(prime_codes)}",
                       "+verilator+rand+reset+2", f"+verilator+seed+{args.seed or 1}"]
            result.update(command=shlex.join(command), directory=str(directory),
                          primary_q15=ref.primary(scenario == "fullscale"), secondary_q15=shat)
            before = time.monotonic()
            code, failure = execute(command, directory / "simulation.log", args.run_timeout)
            result.update(wall_seconds=time.monotonic() - before, returncode=code)
            if code != 0:
                result.update(status="fail", pass_fail="fail", reason=failure or "simulation/protocol assertion failed")
            else:
                try:
                    result.update(check_trace(trace, shat, codes, rate, scenario, args.smoke, args.min_db,
                                              prime_codes, prime_trace, args.prime_policy))
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    result.update(status="fail", pass_fail="fail", reason=f"invalid trace: {exc}")
            result["artifact_sha256"] = {
                p.name: sha256(p) for p in directory.iterdir() if p.is_file()
            }
            report["results"].append(result)
            save()
            print(f"{rate} Hz / {taps} taps / {scenario}: {result['status']}", flush=True)
    statuses = [r["status"] for r in report["results"]]
    report["status"] = "fail" if "fail" in statuses else ("blocked" if "blocked" in statuses else "pass")
    report["pass_fail"] = report["status"]
    report["artifact_sha256"] = {
        str(p.relative_to(out)): sha256(p) for p in out.glob("build_t*/build.log")
    }
    save()
    print(f"{report['status']}: {out / 'results.json'}")
    return 0 if report["status"] == "pass" else 1


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rate", type=int, choices=ref.RATES, default=16000)
    p.add_argument("--taps", type=int, choices=ref.TAPS, default=32)
    p.add_argument("--matrix", choices=("fixed32", "span2ms"),
                   help="explicit exploratory eight-rate matrix; not approval of tap policy")
    p.add_argument("--scenarios", default=",".join(ref.SCENARIOS))
    p.add_argument("--samples", type=int, default=4096, help="active samples per scenario (not counting prime/reset)")
    p.add_argument("--seed", type=int, default=12345)
    p.add_argument("--smoke", action="store_true", help="arithmetic/protocol only; no attenuation acceptance")
    p.add_argument("--prime-policy", choices=("masked-mixed", "flush-zero"), default="masked-mixed",
                   help="N mixed startup samples (default); legacy2N+1 zero flush is weaker evidence")
    p.add_argument("--min-db", type=float, default=6.0, help="tones/broadband last-quarter minimum attenuation")
    p.add_argument("--jobs", type=int, choices=range(1, 9), default=2)
    p.add_argument("--verilator", default="verilator")
    p.add_argument("--build-timeout", type=int, default=240)
    p.add_argument("--run-timeout", type=int, default=180)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + f"_{os.getpid()}"
    p.add_argument("--out", type=Path, default=HERE / "runs" / stamp,
                   help="new artifact directory (must not already exist)")
    return p


if __name__ == "__main__":
    try:
        sys.exit(run(parser().parse_args()))
    except (ValueError, OSError) as error:
        print(f"campaign configuration error: {error}", file=sys.stderr)
        sys.exit(2)
