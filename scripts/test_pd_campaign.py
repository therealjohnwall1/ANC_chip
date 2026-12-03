"""Pure configuration tests; no EDA tools, containers, or artifacts required."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.check_acceptance import REQUIRED_CHECKS, assess
from scripts import pd_campaign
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

    def test_confirmed_campaign_matches_equations(self):
        path = pd_campaign.ROOT / "chip/syn/campaign/campaign.json"
        campaign = json.loads(path.read_text())
        self.assertEqual(campaign["tap_policy"], "span2ms")
        self.assertEqual(campaign["filter_span_ms"], 2)
        self.assertEqual(campaign["clock_hz"], 25000000)
        self.assertEqual([row["sample_hz"] for row in campaign["rates"]], list(RATES))
        for row in campaign["rates"]:
            self.assertEqual(row["w_taps"], taps_for(row["sample_hz"], "span2ms"))
            self.assertEqual(row["shat_taps"], row["w_taps"])
            self.assertEqual(row["minimum_cycles_per_sample"], 25000000 // row["sample_hz"])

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
    def test_configuration_artifacts_provenance_and_signoff_are_required(self):
        with tempfile.TemporaryDirectory() as directory:
            report = {
                "top": "tt_um_anchor", "clock_hz": 25000000,
                "configuration": {"top": "tt_um_anchor", "platform": "sky130hd",
                                  "clock_hz": 25000000, "sample_hz": 30000,
                                  "tap_policy": "span2ms", "w_taps": 32, "shat_taps": 60},
                "physical_signoff": "not-established",
                "provenance_issues": ["image unknown"],
            }
            issues = assess(report, Path(directory))
            for expected in ("configuration:", "physical_signoff:", "provenance:",
                             "artifact gds:", "artifact def:", "artifact lef:",
                             "artifact netlist:", "artifact sdc:", "artifact spef:",
                             "artifact cdl:"):
                self.assertTrue(any(s.startswith(expected) for s in issues), expected)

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
            self.assertTrue(any("no supported complete-signoff evidence adapter" in issue
                                for issue in assess(report, root)))
            del report["checks"]["pvt_hold_ss"]
            self.assertTrue(any("pvt_hold_ss: missing check" in issue
                                for issue in assess(report, root)))
            report["checks"]["pvt_hold_ss"] = {"status": "passed", "evidence": [evidence]}
            report["checks"]["lvs"]["status"] = "blocked"
            self.assertTrue(any("lvs: blocked" in issue for issue in assess(report, root)))
            report["checks"]["lvs"]["status"] = "passed"
            path.write_text("modified")
            self.assertTrue(any("checksum mismatch" in issue for issue in assess(report, root)))


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "chip/rtl/pkg").mkdir(parents=True)
        (self.root / "chip/rtl/pkg/globals.sv").write_text("package globals; endpackage\n")
        (self.root / "chip/syn/campaign").mkdir(parents=True)
        (self.root / "chip/syn/campaign/constraint.sdc").write_text("create_clock -period 40\n")
        (self.root / "chip/syn/campaign/config.mk").write_text(
            "export VERILOG_FILES = /work/chip/rtl/pkg/globals.sv\n"
            "export SDC_FILE = /work/chip/syn/campaign/constraint.sdc\n"
        )
        self.args = ["--tap-policy", "span2ms", "--run-dir", "runs/test"]
        self.image_id = "test-image"

    def run_fixture(self, extra=(), expected=0):
        def fake_capture(*args):
            if args[0] == "git":
                return "fixture-commit"
            return json.dumps([dict(Id=self.image_id, RepoDigests=[])])

        with (patch.object(pd_campaign, "ROOT", self.root),
              patch.object(pd_campaign, "capture", side_effect=fake_capture),
              patch.object(pd_campaign, "sources", return_value={"fixture": "hash"}),
              patch.object(pd_campaign.subprocess, "run") as run,
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            run.return_value.returncode = 0
            if expected:
                with self.assertRaises(SystemExit) as error:
                    pd_campaign.main(self.args + list(extra))
                self.assertEqual(error.exception.code, expected)
            else:
                self.assertEqual(pd_campaign.main(self.args + list(extra)), 0)

    def test_captures_inputs_before_launch(self):
        self.run_fixture()
        out = self.root / "runs/test"
        manifest = json.loads((out / "manifest.json").read_text())
        config = (out / "inputs/config.mk").read_text()
        self.assertIn("/work/runs/test/inputs/rtl/pkg/globals.sv", config)
        self.assertEqual(manifest["configuration"]["w_taps"], 32)
        self.assertEqual(manifest["physical_signoff"], "not-established")
        self.assertEqual(manifest["invocations"][0]["status"], "passed")

    def test_cannot_overwrite_existing_run(self):
        self.run_fixture()
        self.run_fixture(expected=2)

    def test_resume_uses_frozen_inputs_despite_live_rtl_edits(self):
        self.run_fixture()
        (self.root / "chip/rtl/pkg/globals.sv").write_text("new live RTL\n")
        self.run_fixture(["--resume", "--target", "floorplan"])
        self.assertEqual(
            (self.root / "runs/test/inputs/rtl/pkg/globals.sv").read_text(),
            "package globals; endpackage\n",
        )

    def test_resume_rejects_modified_snapshot(self):
        self.run_fixture()
        (self.root / "runs/test/inputs/rtl/pkg/globals.sv").write_text("tampered\n")
        self.run_fixture(["--resume"], expected=2)

    def test_resume_rejects_changed_image(self):
        self.run_fixture()
        self.image_id = "different-image"
        self.run_fixture(["--resume"], expected=2)

    def test_refuses_outputs_outside_runs(self):
        self.args = ["--tap-policy", "fixed32", "--run-dir", "elsewhere"]
        self.run_fixture(expected=2)


if __name__ == "__main__":
    unittest.main()
