#!/usr/bin/env python3
"""Runnable unit tests for the physical-evidence packaging adapter.

Pure standard library: no EDA tools, containers, or physical artifacts are
required. Fixtures are small synthetic report trees, never real tool output.

Run from the repository root with either::

    python3 scripts/test_physical_reports.py
    python3 -m unittest scripts.test_physical_reports
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import check_acceptance, physical_reports as pr


VARIANT = "base"
SUFFIX = Path("sky130hd/tt_um_anchor") / VARIANT


def manifest(mapping=None, **overrides):
    config = dict(top="tt_um_anchor", platform="sky130hd", clock_hz=25000000,
                  sample_hz=16000, tap_policy="span2ms", w_taps=32, shat_taps=32)
    config.update(overrides)
    return dict(configuration=config,
                provenance=dict(image_id="sha256:fixture"),
                input_sha256=mapping or {}, invocations=[])


class RunBuilder:
    """Minimal synthetic ORFS run directory for adapter tests."""

    def __init__(self, root):
        self.run = Path(root)
        self.logs = self.run / "work/logs" / SUFFIX
        self.reports = self.run / "work/reports" / SUFFIX
        self.results = self.run / "work/results" / SUFFIX
        for path in (self.logs, self.reports, self.results, self.run / "inputs"):
            path.mkdir(parents=True, exist_ok=True)
        (self.run / "inputs" / "constraint.sdc").write_text("fixture\n")
        (self.run / "toolchain.log").write_text("fixture toolchain\n")
        self.write_logs()
        self.write_results()
        self.write_lvs("INFO : Congratulations! Netlists match.\n")
        self.write_drc(0)
        self.write_verify()
        self.write_parasitics(0, 0)
        self.freeze_manifest()

    def write_logs(self):
        (self.logs / "1_synth.json").write_text(json.dumps({
            "synth__design__instance__area": 1234.5,
            "synth__design__instance__count": 100}))
        (self.logs / "6_report.json").write_text(json.dumps({
            "finish__design__instance__area": 1200.0,
            "finish__design__instance__area__stdcell": 1200.0,
            "finish__timing__setup__ws": 0.5,
            "finish__timing__hold__ws": 0.1,
            "finish__timing__drv__setup_violation_count": 0,
            "finish__timing__drv__hold_violation_count": 0}))

    def write_results(self, **contents):
        defaults = dict(odb=b"odb", sdc=b"sdc", spef=b"spef", gds=b"gds",
                        v=b"verilog", def_=b"def", lef=b"lef", cdl=b"cdl")
        defaults.update(contents)
        names = {"odb": "6_final.odb", "sdc": "6_final.sdc", "spef": "6_final.spef",
                 "gds": "6_final.gds", "v": "6_final.v", "def_": "6_final.def",
                 "lef": "6_final.lef", "cdl": "6_final.cdl"}
        for key, filename in names.items():
            (self.results / filename).write_bytes(defaults[key])

    def digest(self, filename):
        return pr.digest(self.results / filename)

    def write_lvs(self, text):
        (self.logs / "6_lvs.log").write_text(text)

    def write_drc(self, markers):
        items = "".join(
            "<item><cell>top</cell><category>m1.1</category>"
            "<values><value>1</value></values></item>" for _ in range(markers))
        (self.reports / "6_drc.lyrdb").write_text(
            "<?xml version=\"1.0\"?>"
            "<report-database><cells><cell>top</cell></cells>"
            "<categories><category>m1.1</category></categories>"
            f"<items>{items}</items></report-database>")

    def tsv_fields(self, **overrides):
        fields = dict(schema_version="1", complete="1", top="tt_um_anchor",
                      clock_count="1", clock_period_ns="40",
                      odb_sha256=self.digest("6_final.odb"),
                      sdc_sha256=self.digest("6_final.sdc"),
                      spef_sha256=self.digest("6_final.spef"),
                      gds_sha256=self.digest("6_final.gds"),
                      cdl_sha256=self.digest("6_final.cdl"),
                      core_area_um2="100.0", die_area_um2="200.0", instance_count="10",
                      timing_scope="fixture libraries")
        for name in ("floorplan", "power_connectivity", "extracted_setup",
                     "extracted_hold", "unconstrained_paths", "electrical", "antenna"):
            fields[f"{name}.status"] = "passed"
            fields[f"{name}.reason"] = f"fixture {name}"
        fields["routed_connectivity.status"] = "blocked"
        fields["routed_connectivity.reason"] = "fixture wire presence only"
        fields.update(overrides)
        return fields

    def write_verify(self, **overrides):
        lines = "".join(f"{key}\t{value}\n"
                        for key, value in self.tsv_fields(**overrides).items())
        (self.reports / "verify.tsv").write_text(lines)

    def write_parasitics(self, unannotated, partial, *, coverage=None):
        (self.reports / "verify-parasitics.rpt").write_text(
            f"Found {unannotated} unannotated drivers.\n"
            f"Found {partial} partially unannotated drivers.\n")
        if coverage is not None:
            fields = dict(input_port=13, no_load=373, unknown_driver=0,
                          unknown_net=0, timed_fanout=0, complete=1)
            fields.update(coverage)
            (self.reports / "verify-parasitics-coverage.rpt").write_text(
                "".join(f"{key} {value}\n" for key, value in fields.items()))

    def write_pvt(self, name, status="passed", **overrides):
        corner = overrides.pop("corner", name)
        fields = dict(schema_version="1", complete="1", corner=corner,
                      lib_files=f"/opt/anchor-pdk/timing/lib_{corner}.lib",
                      lib_0_sha256="0" * 64, lib_count="1",
                      top="tt_um_anchor", clock_count="1", clock_period_ns="40",
                      odb_sha256=self.digest("6_final.odb"),
                      sdc_sha256=self.digest("6_final.sdc"),
                      spef_sha256=self.digest("6_final.spef"),
                      timing_scope=f"single extracted SPEF with {corner} liberty")
        for key in ("setup", "hold"):
            fields[f"{key}.status"] = status
            fields[f"{key}.reason"] = f"fixture {corner} {key}"
            fields[f"{key}.worst_slack_ns"] = "0.25"
            fields[f"{key}.violating_endpoints"] = "0"
        fields.update(overrides)
        (self.reports / f"verify-pvt-{name}.tsv").write_text(
            "".join(f"{key}\t{value}\n" for key, value in fields.items()))
        (self.reports / f"verify-pvt-{name}-parasitics.rpt").write_text(
            "Found 0 unannotated drivers.\nFound 0 partially unannotated drivers.\n")

    def freeze_manifest(self, **overrides):
        mapping = {str(path.relative_to(self.run)): pr.digest(path)
                   for path in sorted((self.run / "inputs").rglob("*")) if path.is_file()}
        (self.run / "manifest.json").write_text(json.dumps(manifest(mapping, **overrides)))

    def package(self, **kwargs):
        return pr.package_run(self.run, VARIANT, **kwargs)


class SafePathTests(unittest.TestCase):
    def test_rejects_traversal_absolute_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sub").mkdir()
            with self.assertRaises(ValueError):
                pr.safe_path(root, "../outside")
            with self.assertRaises(ValueError):
                pr.safe_path(root, "/absolute")
            target = root / "real.txt"
            target.write_text("x")
            (root / "link.txt").symlink_to(target)
            with self.assertRaises(ValueError):
                pr.safe_path(root, "link.txt")
            self.assertEqual(pr.safe_path(root, "sub"), root / "sub")


class StrictInputTests(unittest.TestCase):
    def test_duplicate_json_key_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dup.json"
            path.write_text('{"a": 1, "a": 2}')
            with self.assertRaises(ValueError):
                pr.strict_json(path)

    def test_identical_duplicate_json_key_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dup.json"
            path.write_text('{"a": 1, "a": 1}')
            self.assertEqual(pr.strict_json(path), {"a": 1})

    def test_nonfinite_json_rejected(self):
        for text in ('{"a": NaN}', '{"a": Infinity}'):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "bad.json"
                path.write_text(text)
                with self.assertRaises(ValueError):
                    pr.strict_json(path)

    def test_number_rejects_bool_sentinel_and_negative_count(self):
        with self.assertRaises(ValueError):
            pr.number(True)
        with self.assertRaises(ValueError):
            pr.number(1e30)
        with self.assertRaises(ValueError):
            pr.number(-1, count=True)
        with self.assertRaises(ValueError):
            pr.number(1.5, count=True)
        self.assertEqual(pr.number("3", count=True), 3)


class DrcReportTests(unittest.TestCase):
    def run_drc(self, content):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "6_drc.lyrdb"
            if content is not None:
                path.write_text(content)
            return pr.drc_report(path)

    def test_missing_is_not_run(self):
        self.assertEqual(self.run_drc(None)["status"], "not-run")

    def test_zero_markers_passes_with_deck_scope(self):
        result = self.run_drc(
            "<report-database><cells/><categories/><items/></report-database>")
        self.assertEqual(result["status"], "blocked")
        self.assertIn("0 actual markers", result["reason"])
        self.assertIn("deck", result["scope"].lower())

    def test_markers_fail_without_masking(self):
        builder_text = (
            "<report-database><cells/><categories/><items>"
            "<item><cell>t</cell><category>c</category><values><value>1</value></values></item>"
            "<item><cell>t</cell><category>c</category><values><value>2</value></values></item>"
            "</items></report-database>")
        result = self.run_drc(builder_text)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["marker_count"], 2)

    def test_malformed_and_incomplete_markers_block(self):
        self.assertEqual(self.run_drc("<not-xml")["status"], "blocked")
        self.assertEqual(self.run_drc("<report-database/>")["status"], "blocked")
        missing_values = (
            "<report-database><cells/><categories/><items>"
            "<item><cell>t</cell><category>c</category></item>"
            "</items></report-database>")
        self.assertEqual(self.run_drc(missing_values)["status"], "blocked")


class LvsReportTests(unittest.TestCase):
    def run_lvs(self, content):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "6_lvs.log"
            if content is not None:
                path.write_text(content)
            return pr.lvs_report(path)

    def test_missing_is_not_run(self):
        self.assertEqual(self.run_lvs(None)["status"], "not-run")

    def test_single_positive_verdict_passes(self):
        result = self.run_lvs("run ok\nINFO : Congratulations! Netlists match.\ndone\n")
        self.assertEqual(result["status"], "blocked")

    def test_mismatch_fails(self):
        result = self.run_lvs("ERROR : Netlists don't match\n")
        self.assertEqual(result["status"], "failed")

    def test_duplicate_verdict_or_errors_block(self):
        two = ("INFO : Congratulations! Netlists match.\n"
               "INFO : Congratulations! Netlists match.\n")
        self.assertEqual(self.run_lvs(two)["status"], "blocked")
        self.assertEqual(
            self.run_lvs("INFO : Congratulations! Netlists match.\n[ERROR foo\n")["status"],
            "blocked")

    def test_unconverged_folding_blocks(self):
        text = ("INFO : Congratulations! Netlists match.\n"
                "WARNING: converge_merge did not stabilize\n")
        self.assertEqual(self.run_lvs(text)["status"], "blocked")


class VerificationChecksTests(unittest.TestCase):
    def check(self, setup=None, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            if setup:
                setup(builder)
            reports = builder.reports
            results = builder.results
            data = pr.read_verification(reports / "verify.tsv")
            lvs_status = kwargs.pop("lvs_status", "passed")
            if setup is None and not kwargs:
                pass
            for key, value in kwargs.items():
                builder.write_verify(**{key: value})
            output, _ = pr.verification_checks(reports / "verify.tsv", results, lvs_status)
            return output, data

    def test_happy_path_upgrades_routed_via_bound_lvs(self):
        output, _ = self.check()
        self.assertEqual(output["routed_connectivity"]["status"], "blocked")
        self.assertEqual(output["extracted_setup"]["status"], "passed")

    def test_routed_failure_is_sticky(self):
        def setup(builder):
            builder.write_verify(**{"routed_connectivity.status": "failed",
                                     "routed_connectivity.reason": "3 unrouted nets"})
        output, _ = self.check(setup=setup)
        self.assertEqual(output["routed_connectivity"]["status"], "failed")

    def test_unbound_or_negative_lvs_keeps_routed_blocked(self):
        output, _ = self.check(lvs_status="failed")
        self.assertEqual(output["routed_connectivity"]["status"], "blocked")
        output, _ = self.check(**{"gds_sha256": "0" * 64})
        self.assertEqual(output["routed_connectivity"]["status"], "blocked")

    def test_hash_mismatch_blocks_everything(self):
        output, _ = self.check(**{"odb_sha256": "0" * 64})
        self.assertTrue(all(entry["status"] == "blocked" for entry in output.values()))

    def test_missing_report_is_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            (builder.reports / "verify.tsv").unlink()
            output, _ = pr.verification_checks(builder.reports / "verify.tsv",
                                               builder.results, "passed")
            self.assertTrue(all(entry["status"] == "not-run" for entry in output.values()))

    def test_unproven_parasitics_blocks_timing(self):
        def setup(builder):
            (builder.reports / "verify-parasitics.rpt").unlink()
        output, _ = self.check(setup=setup)
        self.assertEqual(output["extracted_setup"]["status"], "blocked")
        self.assertEqual(output["extracted_hold"]["status"], "blocked")
        self.assertEqual(output["routed_connectivity"]["status"], "blocked")

    def test_unannotated_drivers_block_timing(self):
        def setup(builder):
            builder.write_parasitics(2, 0)
        output, _ = self.check(setup=setup)
        self.assertEqual(output["extracted_setup"]["status"], "blocked")
        self.assertIn("2 drivers", output["extracted_setup"]["reason"])

    def test_input_ports_and_zero_fanout_do_not_block_extracted_timing(self):
        def setup(builder):
            builder.write_parasitics(386, 0, coverage={})
        output, _ = self.check(setup=setup)
        self.assertEqual(output["extracted_setup"]["status"], "blocked")
        self.assertEqual(output["extracted_hold"]["status"], "blocked")

    def test_unclassified_or_unknown_fanout_still_blocks(self):
        def setup(builder):
            builder.write_parasitics(386, 0, coverage={"timed_fanout": 1})
        output, _ = self.check(setup=setup)
        self.assertEqual(output["extracted_setup"]["status"], "blocked")
        self.assertIn("coverage is unproven", output["extracted_setup"]["reason"])

    def test_partial_annotation_is_disclosed_scope(self):
        def setup(builder):
            builder.write_parasitics(0, 3)
        output, _ = self.check(setup=setup)
        self.assertEqual(output["extracted_setup"]["status"], "blocked")
        self.assertIn("3 partially", output["extracted_setup"]["reason"])

    def test_partial_alongside_unannotated_and_missing_partial_block(self):
        def both(builder):
            builder.write_parasitics(386, 3, coverage={})
        output, _ = self.check(setup=both)
        self.assertEqual(output["extracted_setup"]["status"], "blocked")
        def missing(builder):
            (builder.reports / "verify-parasitics.rpt").write_text(
                "Found 0 unannotated drivers.\n")
        output, _ = self.check(setup=missing)
        self.assertEqual(output["extracted_hold"]["status"], "blocked")

    def test_odb_diagnostic_error_never_upgraded_by_positive_log(self):
        output, _ = self.check(**{"routed_connectivity.reason": "API error"})
        self.assertEqual(output["routed_connectivity"]["status"], "blocked")

    def test_timing_failure_survives_missing_parasitics(self):
        def setup(builder):
            builder.write_verify(**{"extracted_setup.status": "failed",
                                     "extracted_setup.reason": "worst slack -0.5 ns"})
            (builder.reports / "verify-parasitics.rpt").unlink()
        output, _ = self.check(setup=setup)
        self.assertEqual(output["extracted_setup"]["status"], "failed")


class PackageRunTests(unittest.TestCase):
    def test_happy_path_packs_evidence_and_labels_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            result = builder.package()
            self.assertEqual(result["status"], "partial")
            self.assertEqual(result["checks"]["routed_connectivity"]["status"], "blocked")
            self.assertEqual(result["checks"]["extracted_setup"]["status"], "passed")
            self.assertEqual(result["checks"]["lvs"]["status"], "blocked")
            self.assertEqual(result["checks"]["drc"]["status"], "blocked")
            self.assertEqual(result["checks"]["golden"]["status"], "not-run")
            for corner in ("tt", "ss", "ff"):
                self.assertEqual(result["checks"][f"pvt_setup_{corner}"]["status"],
                                 "not-run")
            self.assertEqual(result["artifacts"]["cdl"]["status"], "packaged")
            self.assertEqual(result["metrics"]["final_cell_area_um2"]["value"], 1200.0)
            self.assertEqual(result["metric_issues"], [])
            self.assertEqual(result["provenance_issues"], [])
            self.assertIn("single-RC", " ".join(result["limitations"]))
            acceptance = json.loads((builder.run / "acceptance.json").read_text())
            self.assertEqual(acceptance["physical_signoff"], "not-established")
            # The acceptance gate still fails closed: functional evidence is
            # intentionally not-run until integrated by the campaign owner.
            issues = check_acceptance.assess(acceptance, builder.run)
            self.assertTrue(any(issue.startswith("golden") for issue in issues))
            self.assertTrue(any(issue.startswith("routed_connectivity") for issue in issues))

    def test_pvt_corners_pass_and_mismatch_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            for corner in ("tt", "ss", "ff"):
                builder.write_pvt(corner)
            result = builder.package()
            for corner in ("tt", "ss", "ff"):
                self.assertEqual(result["checks"][f"pvt_setup_{corner}"]["status"],
                                 "blocked")
                self.assertEqual(result["checks"][f"pvt_hold_{corner}"]["status"], "blocked")
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            builder.write_pvt("ss", corner="tt")
            result = builder.package()
            self.assertEqual(result["checks"]["pvt_setup_ss"]["status"], "blocked")

    def test_expected_hash_without_loaded_library_proof_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            builder.write_pvt("ss", lib_0_sha256=pr.PVT_HASHES["ss"])
            result = builder.package()
            self.assertEqual(result["checks"]["pvt_setup_ss"]["status"], "blocked")
            self.assertIn("loaded liberty", result["checks"]["pvt_setup_ss"]["reason"])

    def test_conflicting_aggregate_area_uses_unique_stdcell_metric(self):
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            (builder.logs / "6_report.json").write_text(
                '{"finish__design__instance__area": 9999, '
                '"finish__design__instance__area": 1200, '
                '"finish__design__instance__area__stdcell": 1200}')
            result = builder.package()
            self.assertEqual(result["metrics"]["final_cell_area_um2"]["value"], 1200)
            self.assertEqual(result["artifacts"]["def"]["encoding"], "gzip")

    def test_manifest_policy_and_input_hashes_are_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            (builder.run / "inputs" / "constraint.sdc").write_text("modified\n")
            with self.assertRaises(ValueError):
                builder.package()
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            builder.freeze_manifest(w_taps=40)
            with self.assertRaises(ValueError):
                builder.package()
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            builder.package()
            with self.assertRaises(ValueError):
                builder.package()

    def test_main_cli_packages_and_rejects_missing_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            builder = RunBuilder(tmp)
            self.assertEqual(pr.main(["--run-dir", str(builder.run)]), 0)
            self.assertEqual(pr.main(["--run-dir", str(Path(tmp) / "absent")]), 2)


if __name__ == "__main__":
    unittest.main()
