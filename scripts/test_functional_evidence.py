import csv
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from scripts import functional_evidence as fe
from chip.dv.campaign import reference

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "runs/spi-throughput/provenance-full"
PHYSICAL = ROOT / "runs/rate-16k/initial"


class FunctionalEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.physical = self.root / "physical"
        self.run = self.root / "run"
        shutil.copytree(PHYSICAL / "inputs", self.physical / "inputs")
        shutil.copy(PHYSICAL / "manifest.json", self.physical)
        (self.run / ".build/t32").mkdir(parents=True)
        shutil.copy(REAL / ".build/t32/build.log", self.run / ".build/t32/build.log")
        shutil.copytree(REAL / "r16000_t32", self.run / "r16000_t32")
        self.report = json.loads((REAL / "results.json").read_text())
        self.report["source"]["checksums"][fe.REFERENCE] = fe.REFERENCE_SHA
        # This is a constructed fixture, not a claim about the historical run.
        self.report["source"]["checksums"]["chip/dv/spi_campaign/run.py"] = fe.sha(
            ROOT / "chip/dv/spi_campaign/run.py")
        self.report["builds"][0]["log_sha256"] = fe.sha(self.run / ".build/t32/build.log")
        self.report["samples"] = 3
        row = self.report["results"][0]
        row["samples"] = 3
        row["command"] = row["command"].replace("+samples=256", "+samples=3")
        d = self.run / "r16000_t32"
        codes = [int(x) for x in (d / "stim.txt").read_text().split()][:35]
        (d / "stim.txt").write_text("".join(f"{x}\n" for x in codes))
        with (d / "trace.csv").open() as f:
            reader = csv.DictReader(f)
            fields, rows = reader.fieldnames, list(reader)[:3]
        with (d / "trace.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        model = reference.Reference(reference.secondary(32))
        for code in codes[:32]:
            model.step(code, 2048)
        for r in rows:
            model.step(int(r["x_code"]), int(r["e_code"]))
        (d / "trace.csv.w").write_text("\n".join(map(str, model.weights)) + "\n")
        (d / "simulation.log").write_text(
            "$ " + row["command"] + "\nSPI_CAMPAIGN_DONE taps=32 rate=16000 samples=3 max_lat=1300\n")
        self.rehash()

    def rehash(self):
        row = self.report["results"][0]
        d = self.run / "r16000_t32"
        row["artifact_sha256"] = {p: fe.sha(d / p) for p in fe.ARTIFACTS}
        (self.run / "results.json").write_text(json.dumps(self.report))

    def assess(self, check="spi_throughput"):
        manifest = self.physical / "manifest.json"
        report = self.run / "results.json"
        return fe.import_spi(manifest, fe.sha(manifest), report, fe.sha(report), check)

    def test_replayed_small_fixture(self):
        for check in ("spi_throughput", "closed_loop"):
            r = self.assess(check)
            self.assertEqual(r["status"], "passed", r)
            self.assertEqual(r["samples"], 3)
            self.assertIn("not physical", r["scope"])

    def test_check_type_cannot_reuse_report(self):
        self.assertEqual(self.assess("golden")["status"], "blocked")

    def test_trace_replayed_not_just_hashed(self):
        p = self.run / "r16000_t32/trace.csv"
        p.write_text(p.read_text().replace("-434288", "-434287"))
        self.rehash()
        self.assertEqual(self.assess()["status"], "failed")

    def test_false_verdict_and_configuration(self):
        self.report["results"][0]["arithmetic_verified"] = False
        self.rehash()
        self.assertEqual(self.assess()["status"], "blocked")
        self.report["results"][0]["arithmetic_verified"] = True
        self.report["results"][0]["deadline_misses"] = 1
        self.rehash()
        self.assertEqual(self.assess()["status"], "failed")

    def test_missing_or_changed_frozen_sources(self):
        (self.physical / "inputs/rtl/serial_bridge.sv").unlink()
        self.assertEqual(self.assess()["status"], "blocked")

    def test_mismatched_seed_and_missing_reference(self):
        self.report["seed"] = 8
        self.rehash()
        self.assertEqual(self.assess()["status"], "blocked")
        self.report["seed"] = 7
        del self.report["source"]["checksums"][fe.REFERENCE]
        self.rehash()
        self.assertIn("SHA-256", self.assess()["reason"])

    def test_fatal_after_pass(self):
        p = self.run / "r16000_t32/simulation.log"
        p.write_text(p.read_text() + "%Fatal: assertion failed\n")
        self.rehash()
        self.assertEqual(self.assess()["status"], "blocked")

    def test_original_spi_results_are_not_silently_bound(self):
        manifest = PHYSICAL / "manifest.json"
        report = REAL / "results.json"
        r = fe.import_spi(manifest, fe.sha(manifest), report, fe.sha(report))
        self.assertEqual(r["status"], "blocked")

    def test_real_fail_and_unsupported(self):
        manifest = self.physical / "manifest.json"
        config = json.loads(manifest.read_text())
        for rate in (20000, 25000, 30000, 35000, 40000, 45000, 50000):
            config["configuration"].update(sample_hz=rate, w_taps=rate//500, shat_taps=rate//500)
            manifest.write_text(json.dumps(config))
            p = REAL / "results.json"
            r = fe.import_spi(manifest, fe.sha(manifest), p, fe.sha(p))
            self.assertEqual(r["status"], "failed", (rate, r))

    def test_historical_gate_falsepass_and_skipped(self):
        for name in ("report-taps32-full.json", "report-taps32-golden.json",
                     "report-taps32-orig.json", "report-taps50-full.json"):
            p = ROOT / "runs/gate-integrity" / name
            r = fe.inspect_historical_gate(p, fe.sha(p))
            self.assertEqual(r["status"], "blocked")
            if name.endswith("full.json"):
                self.assertIn("fatal", r["reason"])

    def test_report_and_artifact_checksum(self):
        p = self.run / "results.json"
        r = fe.import_spi(self.physical / "manifest.json", fe.sha(self.physical / "manifest.json"), p, "0"*64)
        self.assertEqual(r["status"], "blocked")
        (self.run / "r16000_t32/trace.csv").write_text("unrelated")
        self.assertEqual(self.assess()["status"], "blocked")

    def test_real_parallel_stress_is_not_wrapper_evidence(self):
        p = ROOT / "runs/anc-integrity/host-span-stress.json"
        r = fe.inspect_host_stress(p, fe.sha(p), 16000)
        self.assertEqual(r["status"], "blocked")
        self.assertIn("not full-wrapper", r["reason"])

    def test_source_binding_and_model_mismatch(self):
        self.report["source"]["checksums"]["chip/rtl/tt_um_anchor.sv"] = "0" * 64
        self.rehash()
        self.assertEqual(self.assess()["status"], "blocked")
        self.report["source"]["checksums"]["chip/rtl/tt_um_anchor.sv"] = fe.sha(ROOT / "chip/rtl/tt_um_anchor.sv")
        self.report["source"]["checksums"][fe.REFERENCE] = "0" * 64
        self.rehash()
        self.assertEqual(self.assess()["status"], "blocked")

    def test_manifest_wrong_rate_taps(self):
        p = self.physical / "manifest.json"
        manifest = json.loads(p.read_text())
        manifest["configuration"]["w_taps"] = 40
        p.write_text(json.dumps(manifest))
        self.assertEqual(self.assess()["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
