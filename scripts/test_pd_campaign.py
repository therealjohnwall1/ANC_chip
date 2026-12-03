"""Pure configuration tests; no EDA tools, containers, or artifacts required."""

import hashlib
from pathlib import Path
import tempfile
import unittest

from scripts.check_acceptance import REQUIRED_CHECKS, assess
from scripts.pd_campaign import RATES, taps_for


class ConfigurationTests(unittest.TestCase):
    def test_two_millisecond_span(self):
        self.assertEqual(
            [taps_for(rate, "span2ms") for rate in RATES],
            [32, 40, 50, 60, 70, 80, 90, 100],
        )
        for rate in RATES:
            self.assertEqual(taps_for(rate, "span2ms") / rate, 0.002)

    def test_fixed_cost_does_not_change_taps(self):
        for rate in RATES:
            self.assertEqual(taps_for(rate, "fixed32"), 32)

    def test_no_silent_unknown_policy_or_rate(self):
        with self.assertRaises(ValueError):
            taps_for(44100, "span2ms")
        with self.assertRaises(ValueError):
            taps_for(16000, "guess")

    def test_budget_uses_shortest_fractional_period(self):
        # A phase-accumulator cadence may alternate floor/ceil periods; it
        # must satisfy the shortest one, not an optimistic rounded-up budget.
        self.assertEqual(
            [25000000 // rate for rate in RATES],
            [1562, 1250, 1000, 833, 714, 625, 555, 500],
        )


class AcceptanceTests(unittest.TestCase):
    def test_empty_report_does_not_pass(self):
        self.assertTrue(assess({}, Path(".")))

    def test_pass_without_evidence_does_not_pass(self):
        report = dict(
            top="tt_um_anchor", clock_hz=25000000,
            checks={name: {"status": "passed"} for name in REQUIRED_CHECKS},
        )
        self.assertTrue(assess(report, Path(".")))

    def test_hashed_evidence_and_negative_cases(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "report.log"
            path.write_text("This is a validator fixture, not EDA evidence.\n")
            evidence = dict(path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            report = dict(
                top="tt_um_anchor", clock_hz=25000000,
                checks={name: {"status": "passed", "evidence": [evidence]}
                        for name in REQUIRED_CHECKS},
            )
            self.assertEqual(assess(report, root), [])
            report["checks"]["lvs"]["status"] = "blocked"
            self.assertTrue(any("lvs: blocked" in issue for issue in assess(report, root)))
            report["checks"]["lvs"]["status"] = "passed"
            path.write_text("modified")
            self.assertTrue(any("checksum mismatch" in issue for issue in assess(report, root)))


if __name__ == "__main__":
    unittest.main()
