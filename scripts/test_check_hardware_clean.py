#!/usr/bin/env python3
"""Synthetic tests for the measured-hardware verdict; no EDA tools required."""

import json
import tempfile
import unittest
from pathlib import Path

from scripts import check_hardware_clean as chk


VERIFY = "reports/physical/raw/reports/verify.tsv"
ELECTRICAL = "reports/physical/raw/reports/verify-electrical.rpt"
DRC = "reports/physical/raw/reports/6_drc.lyrdb"
LVS = "reports/physical/raw/logs/6_lvs.log"
PVT_FF = "reports/physical/raw/reports/verify-pvt-ff.tsv"


class VerdictFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.files = {
            VERIFY: self.tsv({
                "schema_version": "1", "complete": "1",
                "electrical.slew": "0", "electrical.capacitance": "0",
                "electrical.fanout": "0", "electrical.status": "passed",
                "antenna_violations": "0", "antenna.status": "passed",
                "extracted_setup.status": "blocked", "extracted_hold.status": "blocked",
            }),
            ELECTRICAL: "",
            DRC: self.drc(0),
            LVS: "INFO : Congratulations! Netlists match.\n",
            PVT_FF: self.tsv({
                "schema_version": "1", "complete": "1",
                "setup.status": "blocked", "hold.status": "blocked",
            }),
        }
        for relative, text in self.files.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.checks = {
            "electrical": {"status": "passed", "evidence": [{"path": VERIFY}]},
            "antenna": {"status": "passed", "evidence": [{"path": VERIFY}]},
            "drc": {"status": "blocked", "marker_count": 0, "evidence": [{"path": DRC}]},
            "lvs": {"status": "blocked", "evidence": [{"path": LVS}]},
            "pvt_hold_ff": {"status": "blocked", "evidence": [{"path": PVT_FF}]},
        }
        self.refresh()

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def tsv(fields):
        return "".join(f"{key}\t{value}\n" for key, value in fields.items())

    @staticmethod
    def drc(count):
        items = "".join(
            "<item><cell>top</cell><category>m1.1</category>"
            "<values><value>1</value></values></item>" for _ in range(count))
        return ("<report-database><cells><cell>top</cell></cells>"
                "<categories><category>m1.1</category></categories>"
                f"<items>{items}</items></report-database>")

    def refresh(self):
        inventory = []
        hashes = {}
        for relative in sorted(self.files):
            path = self.root / relative
            if not path.is_file():
                continue
            value = chk.digest(path)
            hashes[relative] = value
            inventory.append({"path": relative, "sha256": value})
        for check in self.checks.values():
            for evidence in check.get("evidence", []):
                if evidence["path"] in hashes:
                    evidence["sha256"] = hashes[evidence["path"]]
        (self.root / "reports/physical/inventory.json").write_text(json.dumps(inventory))
        (self.root / "acceptance.json").write_text(json.dumps({
            "physical_signoff": "not-established", "checks": self.checks}))

    def assert_verdict(self, expected):
        lines, clean = chk.evaluate(self.root)
        self.assertEqual(expected, clean, "\n".join(lines))
        self.assertIn(f"HARDWARE_CLEAN: {'YES' if expected else 'NO'}", lines)

    def test_clean_with_blocked_evidence_gaps(self):
        self.assert_verdict(True)

    def test_stale_pass_does_not_override_current_lvs_mismatch(self):
        (self.root / "03-lvs.log").write_text("INFO : Congratulations! Netlists match.\n")
        (self.root / LVS).write_text("ERROR : Netlists don't match\n")
        self.refresh()
        self.assert_verdict(False)

    def test_missing_electrical_report_fails_closed(self):
        (self.root / ELECTRICAL).unlink()
        self.refresh()
        self.assert_verdict(False)

    def test_nonzero_electrical_report_rejects_cached_pass(self):
        (self.root / ELECTRICAL).write_text("max slew\n_1_/Y (VIOLATED)\n")
        self.refresh()
        self.assert_verdict(False)

    def test_nonzero_antenna_count_rejects_cached_pass(self):
        text = (self.root / VERIFY).read_text().replace("antenna_violations\t0", "antenna_violations\t1")
        (self.root / VERIFY).write_text(text)
        self.refresh()
        self.assert_verdict(False)

    def test_drc_marker_fails(self):
        (self.root / DRC).write_text(self.drc(1))
        self.checks["drc"]["marker_count"] = 1
        self.refresh()
        self.assert_verdict(False)

    def test_evidence_hash_mismatch_fails(self):
        (self.root / VERIFY).write_text((self.root / VERIFY).read_text() + "extra\tvalue\n")
        self.assert_verdict(False)

    def test_duplicate_lvs_success_fails(self):
        (self.root / LVS).write_text("INFO : Congratulations! Netlists match.\n" * 2)
        self.refresh()
        self.assert_verdict(False)

    def test_measured_pvt_failure_rejects_clean(self):
        (self.root / PVT_FF).write_text(self.tsv({
            "schema_version": "1", "complete": "1", "setup.status": "blocked",
            "hold.status": "failed", "hold.reason": "worst slack -0.02 ns",
        }))
        self.checks["pvt_hold_ff"]["status"] = "failed"
        self.refresh()
        self.assert_verdict(False)

    def test_acceptance_failure_rejects_clean(self):
        self.checks["routed_connectivity"] = {"status": "failed", "reason": "open net"}
        self.refresh()
        self.assert_verdict(False)


if __name__ == "__main__":
    unittest.main()
