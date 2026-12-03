"""Stdlib-only arithmetic/configuration tests; optional real-RTL smoke below."""

import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chip.dv.campaign import reference as ref
from chip.dv.campaign import run as campaign


class IntegerArithmeticTests(unittest.TestCase):
    def test_signed_rounding_ties_and_neighbors(self):
        # Positive AND negative halves, with even/odd retained LSBs.
        values = {0: 0, 7: 0, 8: 0, 9: 1, 23: 1, 24: 2, 25: 2,
                  -7: 0, -8: 0, -9: -1, -23: -1, -24: -2, -25: -2}
        for raw, expected in values.items():
            with self.subTest(raw=raw):
                self.assertEqual(ref.round_even(raw, 4), expected)
        for shift in (16, 31):
            half = 1 << (shift - 1)
            for sign in (-1, 1):
                self.assertEqual(ref.round_even(sign * half, shift), 0)
                self.assertEqual(ref.round_even(sign * (3 * half), shift), sign * 2)

    def test_adc_boundaries_and_saturation(self):
        for code in range(4096):
            self.assertEqual(ref.adc_encode(ref.code_to_q15(code)), (code, False))
        self.assertEqual(ref.code_to_q15(0), -32768)
        self.assertEqual(ref.code_to_q15(4095), 32752)
        self.assertEqual(ref.adc_encode(32767), (4095, True))
        self.assertEqual(ref.adc_encode(-32768), (0, False))
        self.assertEqual(ref.adc_encode(-32777), (0, True))
        for code in (-1, 4096):
            with self.assertRaises(ValueError):
                ref.code_to_q15(code)
        self.assertEqual(ref.sat16(10**10), 32767)
        self.assertEqual(ref.sat16(-10**10), -32768)
        self.assertEqual(ref.signed64(1 << 63), -(1 << 63))
        self.assertEqual(ref.signed64((1 << 64) + 7), 7)

    def test_window_alignment_and_old_weights(self):
        model = ref.Reference([16384] + [0] * 31)
        model.weights[0] = 16384
        first = model.step(3072, 3072)  # x=0.5, e=0.5
        self.assertEqual(first.y_acc, 0)  # W excludes current x.
        self.assertEqual(first.xf, 4096)  # S_hat includes current x.
        self.assertEqual(first.weights[0], 16384)  # Update excludes current xf.
        second = model.step(2048, 3072)
        self.assertEqual(second.y_acc, 16384 * 16384)
        self.assertGreater(second.weights[0], 16384)
        third = model.step(2048, 2048)
        self.assertEqual(third.y_acc, 0)

    def test_silence_divider_and_no_adaptation(self):
        numerator, denominator = 3277 << 32, 84 << 7
        q, r = divmod(numerator, denominator)
        expected_mu = q + (2 * r >= denominator)
        for taps in ref.TAPS:
            step = ref.Reference(ref.secondary(taps)).step(2048, 4095)
            self.assertEqual(step.mu, expected_mu)
            self.assertFalse(step.mu_saturated)
            self.assertEqual(step.weights, [0] * taps)

    def test_far_tap_all_lengths(self):
        for taps in ref.TAPS:
            with self.subTest(taps=taps):
                model = ref.Reference([0] * (taps - 1) + [16384])
                model.weights[-1] = -16384
                sequence = [model.step(3072 if n == 0 else 2048, 2048)
                            for n in range(2 * taps + 2)]
                self.assertEqual([n for n, s in enumerate(sequence) if s.xf], [taps - 1])
                self.assertEqual(sequence[taps - 1].xf, 4096)
                self.assertEqual([n for n, s in enumerate(sequence) if s.y_acc], [taps])
                self.assertEqual(sequence[taps].y_acc, -16384 * 16384)

    def test_boundary_clips_do_not_change_arithmetic_contract(self):
        for taps in ref.TAPS:
            model = ref.Reference(ref.secondary(taps, True))
            plant = ref.Plant(model.shat, True)
            xf_clips = adc_clips = 0
            for code in [4095] * (2 * taps + 1):
                y = sum(w * v for w, v in zip(model.weights, model.x_previous))
                feedback = plant.step(code, y)
                step = model.step(code, feedback["e_code"])
                xf_clips += step.xf_clipped
                adc_clips += feedback["adc_clipped"]
                self.assertTrue(all(-32768 <= w <= 32767 for w in step.weights))
            self.assertGreater(xf_clips, 0)
            self.assertGreater(adc_clips, 0)

    def test_feedback_uses_output_and_includes_secondary_delay(self):
        plant = ref.Plant([16384, 8192] + [0] * 30)
        first = plant.step(2048, 16384 << 15)
        self.assertEqual(first["d_q15"], 0)
        self.assertEqual(first["e_q15"], -8192)
        self.assertEqual(first["e_code"], 1536)
        second = plant.step(2048, 0)
        self.assertEqual(second["e_q15"], -4096)

    def test_rounding_stimulus_hits_both_signed_ties(self):
        model = ref.Reference(ref.scenario_secondary(32, "rounding"))
        codes = ref.stimulus("rounding", 7, 16000, 7, 32)
        self.assertEqual([model.step(c, 2048).xf for c in codes], [0, 2, 0, -2, 2, -2, 0])

    def test_reference_against_committed_32_tap_vectors(self):
        # An independent sanity anchor, not a claim these vectors scale to N!=32.
        def mem(name, bits):
            values = [int(line, 16) for line in (ROOT / "chip/dv" / name).read_text().split()]
            return [v - (1 << bits) if v & (1 << (bits - 1)) else v for v in values]

        shat = mem("anc_shat.mem", 16)
        self.assertEqual(len(shat), 32)
        x = [v & 4095 for v in mem("anc_x.mem", 12)]
        e = [v & 4095 for v in mem("anc_e.mem", 12)]
        y = mem("anc_y.mem", 64)
        weights = mem("anc_w.mem", 16)
        prime = len(x) - len(e)
        self.assertGreaterEqual(prime, 32)
        self.assertEqual(len(e), len(y))
        model = ref.Reference(shat)
        for code in x[:prime]:
            model.step(code, 2048)  # zero error holds weights during prime
        for n, (code, error, expected_y) in enumerate(zip(x[prime:], e, y)):
            self.assertEqual(model.step(code, error).y_acc, expected_y, f"sample {n}")
        self.assertEqual(model.weights, weights)


class ConfigurationTests(unittest.TestCase):
    def test_baseline_and_explicit_matrices(self):
        pairs, policy = campaign.configurations(campaign.parser().parse_args([]))
        self.assertEqual((pairs, policy), ([(16000, 32)], "baseline"))
        for name, expected in (("fixed32", [32] * 8), ("span2ms", list(ref.TAPS))):
            pairs, policy = campaign.configurations(campaign.parser().parse_args(["--matrix", name]))
            self.assertEqual([r for r, _ in pairs], list(ref.RATES))
            self.assertEqual([t for _, t in pairs], expected)
            self.assertEqual(policy, name)
        with self.assertRaises(ValueError):
            campaign.configurations(campaign.parser().parse_args(["--matrix", "fixed32", "--taps", "40"]))

    def test_rational_deadlines_no_drift(self):
        for rate in ref.RATES:
            periods = [ref.period_cycles(n, rate) for n in range(rate)]
            self.assertEqual(sum(periods), ref.CLOCK_HZ)
            self.assertLessEqual(max(periods) - min(periods), 1)
            self.assertGreaterEqual(min(periods), 500)

    def test_deterministic_stimulus_and_fullscale_edges(self):
        for taps in ref.TAPS:
            for scenario in ref.SCENARIOS:
                a = ref.stimulus(scenario, 512, 50000, 12345, taps)
                self.assertEqual(a, ref.stimulus(scenario, 512, 50000, 12345, taps))
                self.assertEqual(len(a), 512)
                self.assertTrue(all(0 <= c <= 4095 for c in a))
        self.assertEqual(ref.stimulus("silence", 16, 16000, 7, 32), [2048] * 16)
        edges = set(ref.stimulus("fullscale", 1024, 16000, 1, 100))
        self.assertTrue({0, 4095, 1, 4094, 2047, 2048, 2049}.issubset(edges))
        self.assertNotEqual(ref.stimulus("broadband", 8, 16000, 1, 32),
                            ref.stimulus("broadband", 8, 16000, 2, 32))


class TraceCheckerTests(unittest.TestCase):
    def write_trace(self, path, scenario="silence", count=128, prime_codes=None, prime_trace=None):
        shat = ref.scenario_secondary(32, scenario)
        model, plant = ref.Reference(shat), ref.Plant(shat, scenario == "fullscale")
        if prime_codes is None:
            prime_codes = [2048] * 65
        prime_rows = []
        for n, code in enumerate(prime_codes):
            step = model.step(code, 2048)
            plant.step(code, 0)
            prime_rows.append(dict(epoch=0, index=n, x_code=code, y_acc=step.y_acc,
                                   xf=step.xf, head=(n + 1) % 64))
        if prime_trace:
            self.save(prime_trace, prime_rows)
        codes = ref.stimulus(scenario, count, 16000, 7, 32)
        rows = []
        for n, code in enumerate(codes):
            y = sum(a * b for a, b in zip(model.weights, model.x_previous))
            feedback = plant.step(code, y)
            step = model.step(code, feedback["e_code"])
            row = dict(index=n, epoch=0, x_code=code, e_code=feedback["e_code"], y_acc=step.y_acc,
                       xf=step.xf, mu=step.mu, mu_saturated=int(step.mu_saturated),
                       d_q15=feedback["d_q15"], e_q15=feedback["e_q15"], y_q15=feedback["y_q15"],
                       dac_clipped=feedback["dac_clipped"], adc_clipped=feedback["adc_clipped"],
                       latency=200, slot_cycles=ref.period_cycles(n, 16000),
                       head=(len(prime_codes) + 1 + n) % 64)
            row.update({f"w{k}": v for k, v in enumerate(step.weights)})
            rows.append(row)
        self.save(path, rows)
        return shat, codes, rows

    def save(self, path, rows):
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def test_trace_checker_and_mutations(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "trace.csv"
            shat, codes, rows = self.write_trace(path)
            result = campaign.check_trace(path, shat, codes, 16000, "silence")
            self.assertEqual(result["status"], "pass")
            self.assertEqual(result["coverage"]["history_wraps"], 2)
            mutations = {"y_acc": "arithmetic", "xf": "arithmetic", "mu": "arithmetic",
                         "mu_saturated": "arithmetic", "w31": "arithmetic",
                         "e_code": "plant", "d_q15": "plant", "head": "protocol",
                         "slot_cycles": "timing", "index": "trace"}
            for field, category in mutations.items():
                with self.subTest(field=field):
                    changed = [row.copy() for row in rows]
                    changed[5][field] += 1
                    self.save(path, changed)
                    bad = campaign.check_trace(path, shat, codes, 16000, "silence")
                    self.assertEqual(bad["status"], "fail")
                    self.assertGreater(bad["errors"][category], 0)
            self.save(path, rows[:-1])
            self.assertEqual(campaign.check_trace(path, shat, codes, 16000, "silence")["status"], "fail")

    def test_expected_clipping_and_wrong_result_are_distinct(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "trace.csv"
            shat, codes, rows = self.write_trace(path, "fullscale", 512)
            result = campaign.check_trace(path, shat, codes, 16000, "fullscale")
            self.assertEqual(result["status"], "pass")
            self.assertGreater(result["clipping"]["adc"], 0)
            self.assertGreater(result["clipping"]["xf"], 0)
            self.assertEqual(result["attenuation"]["status"], "not-applicable")
            rows[10]["xf"] += 1
            self.save(path, rows)
            bad = campaign.check_trace(path, shat, codes, 16000, "fullscale")
            self.assertEqual(bad["status"], "fail")
            self.assertGreater(bad["errors"]["arithmetic"], 0)

    def test_mixed_prime_compares_from_first_sample(self):
        with tempfile.TemporaryDirectory() as temporary:
            path, prime = (Path(temporary) / name for name in ("trace.csv", "prime.csv"))
            codes_prime = ref.prime_stimulus(32, 7)
            self.assertEqual(len(codes_prime), 32)
            self.assertTrue(all(code != 2048 for code in codes_prime))
            shat, codes, _ = self.write_trace(path, prime_codes=codes_prime, prime_trace=prime)
            checked = campaign.check_trace(path, shat, codes, 16000, "silence",
                                           prime_codes=codes_prime, prime_trace=prime)
            self.assertEqual(checked["status"], "pass")
            self.assertTrue(checked["coverage"]["prime_outputs_compared"])
            with prime.open(newline="") as stream:
                rows = list(csv.DictReader(stream))
            rows[0]["xf"] = int(rows[0]["xf"]) + 1
            self.save(prime, rows)
            checked = campaign.check_trace(path, shat, codes, 16000, "silence",
                                           prime_codes=codes_prime, prime_trace=prime)
            self.assertEqual(checked["status"], "fail")
            self.assertEqual(checked["first_errors"][0]["field"], "prime_xf")


@unittest.skipUnless(os.environ.get("ANC_DV_RUN_RTL") == "1",
                     "set ANC_DV_RUN_RTL=1 for the real Verilator integration smoke")
class VerilatorIntegrationTests(unittest.TestCase):
    def test_actual_anchor_top_all_scenarios(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "campaign"
            command = [sys.executable, str(campaign.HERE / "run.py"), "--samples", "256",
                       "--smoke", "--out", str(output)]
            result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, timeout=300)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads((output / "results.json").read_text())
            self.assertEqual(report["status"], "pass")
            self.assertEqual(len(report["results"]), len(ref.SCENARIOS))
            self.assertTrue(all(r["errors"]["arithmetic"] == 0 for r in report["results"]))
            self.assertFalse(report["acceptance_eligible"])


if __name__ == "__main__":
    unittest.main()
