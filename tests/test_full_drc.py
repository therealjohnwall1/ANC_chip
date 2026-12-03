import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import full_drc as d


class FullDrcTests(unittest.TestCase):
    def test_exact_patch_and_digests(self):
        original = b"license\n" + d.OLD + b"\n"
        modified = b"license\n" + d.NEW + b"\n"
        with patch.object(d, "ORIGINAL", d.digest(original)), patch.object(d, "MODIFIED", d.digest(modified)):
            self.assertEqual(d.patch_deck(original), modified)
            with self.assertRaises(ValueError):
                d.patch_deck(original + b" ")
            with patch.object(d, "MODIFIED", "bad"):
                with self.assertRaises(ValueError):
                    d.patch_deck(original)
        with patch.object(d, "ORIGINAL", d.digest(original + original)):
            with self.assertRaises(ValueError):
                d.patch_deck(original + original)

    def test_marker_filter_and_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "report"
            p.write_text("""<report-database><top-cell>CONTROL</top-cell><categories/><items>
              <item><category>'m1.1'</category><values><value>edge: a</value></values></item>
              <item><category>'diff_OFFGRID'</category><values><value>edge: b</value></values></item>
              </items></report-database>""")
            orig = d.read_markers(p, ("m1.1", "diff_OFFGRID"))
            modified = (dict(orig[0], **{"nwell.1": 1}), orig[1])
            self.assertEqual(d.check_controls(orig, modified), [])
            self.assertTrue(d.check_controls(orig, orig))
            self.assertTrue(d.check_controls(modified, modified))
            self.assertTrue(d.check_controls(orig, (modified[0], {})))
            with self.assertRaises(ValueError):
                d.read_markers(p, expected_top="not-the-top")
            p.write_text("<report-database><top-cell>CONTROL</top-cell></report-database>")
            with self.assertRaises(ValueError):
                d.read_markers(p)
            p.write_text("<report-database><items>")
            with self.assertRaises(Exception):
                d.read_markers(p)
            p.write_text("<wrong/>")
            with self.assertRaises(ValueError):
                d.read_markers(p)

    def test_source_inventory_paths_and_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "inputs").mkdir()
            (run / "inputs/a").write_bytes(b"abc")
            (run / "manifest.json").write_text(json.dumps({"input_sha256": {"inputs/a": d.digest(b"abc")}}))
            self.assertEqual(d.verify_inputs(run)["inputs/a"], d.digest(b"abc"))
            (run / "inputs/a").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                d.verify_inputs(run)
            (run / "manifest.json").write_text(json.dumps({"input_sha256": {"../escape": "bad"}}))
            with self.assertRaises(ValueError):
                d.verify_inputs(run)

    def test_gds_is_deterministic_and_hashes_stream(self):
        data = d.control_gds()
        self.assertEqual(data, d.control_gds())
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.gz"
            with gzip.open(p, "wb") as f:
                f.write(data)
            with gzip.open(p, "rb") as f:
                self.assertEqual(d.digest(f.read()), d.digest(data))
            self.assertEqual(d.file_hash(p), d.digest(p.read_bytes()))

    def test_container_is_pinned_and_bounded(self):
        args = d.container_args("/tmp/work")
        for required in ("--network=none", "--pull=never", "--cpus=2", "--memory=6g", d.IMAGE):
            self.assertIn(required, args)


if __name__ == "__main__":
    unittest.main()
