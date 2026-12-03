"""Host-only tests for the gate functional campaign (no container, no EDA)."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chip.dv.gate_campaign import run_gate as rg
from chip.dv.gate_campaign import vectors
from chip.dv.campaign import reference as campaign_reference


class PrimeStatusVectorTests(unittest.TestCase):
    def test_completed_prime_poll_implies_valid_on_every_read(self):
        commands = vectors.Commands()
        model = campaign_reference.Reference([16384] * 32)
        commands.prime([2048, 2049], model)
        reads = [line for line in commands.lines if line.startswith("1 1 0 ")]
        self.assertEqual(reads, ["1 1 0 000d", "1 1 0 000d"])
        self.assertNotIn("1 1 0 0009", commands.lines)


class DerivePrimeValidTests(unittest.TestCase):
    def test_rewrites_only_prime_mask_reads(self):
        text = ("0 0 10 0000\n"          # write CMD
                "0 2 73f 0000\n"        # write X
                "2 1 29 0009\n"        # prime poll mask 0x29
                "1 1 0 0009\n"          # prime read -> must become 000d
                "2 1 2d 000d\n"        # sample poll mask 0x2d
                "1 4 0 0000\n"          # y read, untouched
                "2 1 2f 000f\n"        # update poll mask 0x2f
                "1 1 0 000f\n"          # sample status, untouched
                "1 1 0 0009\n")         # stray 0009 without prime poll, untouched
        derived, fixed = rg.derive_prime_valid(text)
        self.assertEqual(fixed, 1)
        lines = derived.splitlines()
        self.assertEqual(lines[3], "1 1 0 000d")
        self.assertEqual(lines[5], "1 4 0 0000")
        self.assertEqual(lines[7], "1 1 0 000f")
        self.assertEqual(lines[8], "1 1 0 0009")

    def test_last_prime_sample_already_0x0d_untouched(self):
        text = "2 1 29 0009\n1 1 0 000d\n"
        derived, fixed = rg.derive_prime_valid(text)
        self.assertEqual(fixed, 0)
        self.assertEqual(derived, text)


class TbShimTests(unittest.TestCase):
    def test_shim_single_token_identical_value(self):
        src = b"x\n#64'd40000000000;\ny\n"
        out = rg.tb_shim(src)
        self.assertEqual(out, b"x\n#40000000000;\ny\n")
        self.assertEqual(len(out), len(src) - 4)  # only `64'd` removed

    def test_shim_rejects_changed_anchor(self):
        with self.assertRaises(AssertionError):
            rg.tb_shim(b"no watchdog here\n")
        with self.assertRaises(AssertionError):
            rg.tb_shim(b"#64'd40000000000;\n#64'd40000000000;\n")

    def test_shim_matches_committed_bench(self):
        bench = (ROOT / "chip" / "dv" / "gate_campaign" / "pins_tb.sv").read_bytes()
        rg.tb_shim(bench)  # must not raise: anchor still exactly once


class SynthScriptTests(unittest.TestCase):
    def test_required_passes_and_guards_present(self):
        for taps in (32, 50, 100):
            script = rg.synth_script(taps)
            self.assertIn(f"-DANC_TAP_LEN={taps}", script)
            for token in ("read_slang", "--compat=vcs", "hierarchy -check -top",
                          "synth -flatten -run :fine", "memory_map", "dfflibmap",
                          "abc -liberty", "hilomap", "insbuf",
                          "check -mapped", "write_verilog"):
                self.assertIn(token, script, f"taps={taps} missing {token}")
            # Liberty mapping steps must carry the platform don't-use list.
            self.assertIn("-dont_use sky130_fd_sc_hd__lpflow_isobufsrc_1", script)
            self.assertIn("-dont_use sky130_fd_sc_hd__probe_p_8", script)

    def test_dont_use_covers_lpflow_and_probe_families(self):
        names = set(rg.DONT_USE)
        self.assertTrue(any("inputiso" in n for n in names))
        self.assertTrue(any("isobufsrc" in n for n in names))
        self.assertFalse(any(n.endswith(("_fill_1", "_fill_8")) for n in names))

    def test_audit_is_liberty_reread(self):
        audit = rg.audit_script("/work/runs/gate-integrity/work/synth/taps32/net.v")
        self.assertIn("read_liberty -lib", audit)
        self.assertIn("read_verilog /work/runs/gate-integrity/work/synth/taps32/net.v",
                      audit)
        self.assertIn("check -assert -mapped", audit)


class ParsePassTests(unittest.TestCase):
    MARKER = ("GATE_CAMPAIGN_PASS commands=1807 transactions=1818 "
              "comparisons=988 resets=2 polls=112\n")

    def parse(self, text):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "run.log"
            log.write_text(text)
            return rg.parse_pass(log)

    def test_extracts_counts(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "run.log"
            log.write_text("checkpoint 0 commands=903 comparisons=494\n"
                           "GATE_CAMPAIGN_PASS commands=1807 transactions=1818 "
                           "comparisons=988 resets=2 polls=112\n")
            counts, fatals = rg.parse_pass(log)
            self.assertEqual(counts["comparisons"], 988)
            self.assertEqual(counts["resets"], 2)
            self.assertEqual(fatals, [])

    def test_missing_pass_is_none(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "run.log"
            log.write_text("command 1 read[01]=000d expected=0009\n")
            counts, _ = rg.parse_pass(log)
            self.assertIsNone(counts)

    def test_pass_then_fatal_is_rejected(self):
        counts, errors = self.parse(self.MARKER + "%Fatal: missing end\n")
        result = {"rc": 0, "counts": counts, "fatal_lines": errors}
        self.assertEqual(rg.verdict({"rtl": result, "gate": result}, 0, [], 0)[0],
                         "fail")

    def test_duplicate_marker_is_rejected(self):
        counts, _ = self.parse(self.MARKER * 2)
        self.assertIsNone(counts)

    def test_error_line_is_detected(self):
        _, errors = self.parse(self.MARKER + "ERROR: failed\n")
        self.assertTrue(errors)

    def test_podman_storage_warning_is_still_fatal(self):
        # The clean runs require a vfs CONTAINERS_STORAGE_CONF. Filtering this
        # line in parse_pass() would weaken the fail-closed rule; the fix belongs
        # in the podman environment, not in the verdict logic.
        warning = ('time="2026-12-03T12:25:09-08:00" level=error msg="User-selected '
                   'graph driver \\"overlay\\" overwritten by graph driver \\"vfs\\""\n')
        _, errors = self.parse(self.MARKER + warning)
        self.assertTrue(errors)


class VerdictTests(unittest.TestCase):
    def setUp(self):
        self.good = {"rc": 0, "counts": {"comparisons": 2}, "fatal_lines": []}
        self.results = {"rtl": dict(self.good), "gate": dict(self.good)}

    def status(self, audit=0, violations=None, power=0):
        return rg.verdict(self.results, audit, violations or [], power)

    def test_both_clean(self):
        self.assertEqual(self.status()[0], "pass")

    def test_nonzero_rc_with_pass_is_failure(self):
        self.results["rtl"]["rc"] = 1
        self.assertEqual(self.status()[0], "fail")

    def test_each_skipped_side_is_partial(self):
        for side in ("rtl", "gate"):
            with self.subTest(side=side):
                self.results[side] = {"skipped": True}
                status, sides, _ = self.status()
                self.assertEqual(status, "partial")
                self.assertEqual(sides[side], "skipped")
                self.results[side] = dict(self.good)

    def test_missing_side_is_partial(self):
        del self.results["gate"]
        self.assertEqual(self.status()[0], "partial")

    def test_audits_are_required(self):
        self.assertEqual(self.status(audit=1)[0], "fail")
        self.assertEqual(self.status(audit=None)[0], "fail")
        self.assertEqual(self.status(violations=["bad"])[0], "fail")
        self.assertEqual(self.status(power=1)[0], "fail")
        self.assertEqual(self.status(power=None)[0], "fail")

    def test_counts_must_match(self):
        self.results["gate"]["counts"] = {"comparisons": 3}
        self.assertEqual(self.status()[0], "fail")


class HistoricalReportAdjudicationTests(unittest.TestCase):
    """Re-adjudicate committed historical verdicts with the fail-closed rule.

    These reports predate the corrected runner: their recorded results carry
    fatal output after the PASS marker (and the golden case skipped its gate
    side). No simulation is run here; this only re-evaluates the evidence that
    is already committed, so a historical 'pass' can never be mistaken for a
    clean equivalence proof.
    """

    REPORTS = ROOT / "runs" / "gate-integrity"
    HISTORICAL_PASSES = (
        "report-taps32-quick.json",
        "report-taps32-full.json",
        "report-taps50-full.json",
        "report-taps32-golden.json",
    )

    def adjudicate(self, name):
        report = json.loads((self.REPORTS / name).read_text())
        status, sides, match = rg.verdict(
            report["results"], report.get("audit_rc"),
            report.get("dont_use_violations", []),
            report.get("power_pin_connections", 0))
        return report, status, sides, match

    def test_committed_pass_verdicts_are_false_under_fail_closed_rule(self):
        for name in self.HISTORICAL_PASSES:
            with self.subTest(report=name):
                report, status, sides, match = self.adjudicate(name)
                self.assertEqual(report.get("status"), "pass",
                                 "fixture changed: report is no longer historical")
                self.assertNotEqual(status, "pass")
                self.assertEqual(sides["rtl"], "fail",
                                 "fatal output after PASS must poison the RTL side")

    def test_golden_report_gate_side_was_skipped(self):
        report, status, sides, match = self.adjudicate("report-taps32-golden.json")
        self.assertEqual(sides["gate"], "skipped")
        self.assertFalse(match)

    def test_original_prime_expectation_report_stays_a_failure(self):
        report, status, sides, match = self.adjudicate("report-taps32-orig.json")
        self.assertEqual(status, "fail")
        self.assertEqual(sides["rtl"], "fail")


if __name__ == "__main__":
    unittest.main()
