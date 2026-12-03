#!/usr/bin/env python3
"""Fast regression tests for SPI campaign reporting (no simulator required)."""

import csv
from pathlib import Path
import tempfile
import unittest

import run
import reference as ref


class ScoreboardTests(unittest.TestCase):
    def test_mismatch_is_reported_not_masked_by_name_error(self):
        shat = ref.secondary(32)
        prime = ref.prime_stimulus(32, 7)
        codes = run.tones(len(prime) + 2, 16000)
        codes[:len(prime)] = prime
        model = ref.Reference(shat)
        plant = ref.Plant(shat)
        for code in prime:
            model.step(code, 2048)
            plant.x = [ref.code_to_q15(code)] + plant.x[:-1]
        fields = ("index,x_code,e_code,y_acc,d_q15,e_q15,y_q15,"
                  "latency_cycles,slot_cycles,spi_frames")
        rows = []
        for index, code in enumerate(codes[len(prime):]):
            step = model.step(code, 2048)
            feedback = plant.step(code, step.y_acc)
            rows.append(dict(index=index, x_code=code, e_code=2048,
                             y_acc=step.y_acc, d_q15=feedback["d_q15"],
                             e_q15=feedback["e_q15"], y_q15=feedback["y_q15"],
                             latency_cycles=100, slot_cycles=1562, spi_frames=13))
        rows[0]["x_code"] = (rows[0]["x_code"] + 1) & 0xfff
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            trace = root / "trace.csv"
            with trace.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields.split(","))
                writer.writeheader()
                writer.writerows(rows)
            weights = root / "weights.txt"
            weights.write_text(" ".join(str(value) for value in model.weights))
            result = run.check_trace(trace, weights, shat, prime, codes, 2)
        self.assertEqual(result["status"], "fail")
        self.assertGreater(result["arithmetic_errors"], 0)
        self.assertTrue(any(error["field"] == "stimulus" for error in result["first_errors"]))

    def test_protocol_minimum_and_fractional_budgets(self):
        self.assertEqual(run.PROTOCOL_MIN, 576)
        self.assertEqual([run.min_slot(rate) for rate, _ in run.POINTS],
                         [1562, 1250, 1000, 833, 714, 625, 555, 500])
        self.assertGreater(run.PROTOCOL_MIN, run.min_slot(50000))


if __name__ == "__main__":
    unittest.main()
