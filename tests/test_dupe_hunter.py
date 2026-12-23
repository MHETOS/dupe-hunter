"""Tests for dupe-hunter. Run: python3 -m unittest discover -s tests -v"""

import csv
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dupe_hunter import find_duplicates, human_bytes  # noqa: E402
from dupe_hunter.cli import main  # noqa: E402
from dupe_hunter.core import SAMPLE_BYTES  # noqa: E402
from dupe_hunter.report import render_csv, render_json, render_text  # noqa: E402


class DupeHunterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel: str, data: bytes) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_finds_exact_duplicates_across_subdirs(self):
        a = self.write("a/report.pdf", b"same-content" * 100)
        b = self.write("b/copy.pdf", b"same-content" * 100)
        self.write("b/unique.pdf", b"different" * 100)
        result = find_duplicates([self.root])
        self.assertEqual(len(result.groups), 1)
        self.assertEqual(set(result.groups[0].files), {a, b})
        self.assertEqual(result.groups[0].wasted_bytes, a.stat().st_size)
        self.assertEqual(result.files_scanned, 3)

    def test_same_size_different_content_is_not_duplicate(self):
        self.write("x.bin", b"A" * 5000)
        self.write("y.bin", b"B" * 5000)
        self.assertEqual(find_duplicates([self.root]).groups, [])

    def test_same_head_and_tail_different_middle_is_not_duplicate(self):
        # Larger than the sample window: sample hash matches, full hash must not.
        head = b"H" * SAMPLE_BYTES
        tail = b"T" * SAMPLE_BYTES
        self.write("big1.bin", head + b"1" * 4096 + tail)
        self.write("big2.bin", head + b"2" * 4096 + tail)
        self.write("big3.bin", head + b"1" * 4096 + tail)
        result = find_duplicates([self.root])
        self.assertEqual(len(result.groups), 1)
        self.assertEqual(
            {p.name for p in result.groups[0].files}, {"big1.bin", "big3.bin"}
        )

    def test_empty_files_ignored_unless_requested(self):
        self.write("e1.txt", b"")
        self.write("e2.txt", b"")
        self.assertEqual(find_duplicates([self.root]).groups, [])
        result = find_duplicates([self.root], include_empty=True)
        self.assertEqual(len(result.groups), 1)
        self.assertEqual(result.groups[0].size, 0)

    def test_min_size_and_extension_filters(self):
        self.write("small1.txt", b"tiny")
        self.write("small2.txt", b"tiny")
        self.write("big1.log", b"x" * 2048)
        self.write("big2.log", b"x" * 2048)
        result = find_duplicates([self.root], min_size=1024)
        self.assertEqual([g.size for g in result.groups], [2048])
        result = find_duplicates([self.root], extensions=[".txt"])
        self.assertEqual(len(result.groups), 1)
        self.assertEqual(result.groups[0].size, 4)

    def test_hidden_and_excluded_dirs_skipped_by_default(self):
        self.write("visible.txt", b"data-data")
        self.write(".hidden.txt", b"data-data")
        self.write("node_modules/pkg.txt", b"data-data")
        self.assertEqual(find_duplicates([self.root]).groups, [])
        result = find_duplicates([self.root], include_hidden=True)
        self.assertEqual(len(result.groups), 1)
        self.assertEqual(result.groups[0].count, 2)  # node_modules still excluded

    def test_symlinks_skipped_by_default(self):
        target = self.write("real.txt", b"link-me-please")
        try:
            os.symlink(target, self.root / "link.txt")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available")
        self.assertEqual(find_duplicates([self.root]).groups, [])
        result = find_duplicates([self.root], follow_symlinks=True)
        self.assertEqual(len(result.groups), 1)

    def test_never_deletes_anything(self):
        a = self.write("a.txt", b"keep me")
        b = self.write("b.txt", b"keep me")
        find_duplicates([self.root])
        self.assertTrue(a.exists() and b.exists())
        self.assertEqual(a.read_bytes(), b"keep me")

    def test_reports_json_csv_text(self):
        self.write("a.txt", b"report-me")
        self.write("sub/b.txt", b"report-me")
        result = find_duplicates([self.root])
        payload = json.loads(render_json(result))
        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["duplicate_groups"], 1)
        self.assertEqual(payload["wasted_bytes"], 9)
        self.assertEqual(len(payload["groups"][0]["files"]), 2)
        rows = list(csv.DictReader(io.StringIO(render_csv(result))))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["size_bytes"], "9")
        text = render_text(result)
        self.assertIn("dry-run", text)
        self.assertIn("nothing was deleted", text)

    def test_cli_exit_codes_and_json_output(self):
        self.write("a.txt", b"cli-test")
        self.write("b.txt", b"cli-test")
        out = self.root / "report.json"
        code = main([str(self.root), "--format", "json", "-o", str(out), "--ext", ".txt"])
        self.assertEqual(code, 1)  # duplicates found
        self.assertEqual(json.loads(out.read_text())["duplicate_groups"], 1)
        clean = self.root / "clean"
        clean.mkdir()
        (clean / "only.txt").write_text("alone")
        self.assertEqual(main([str(clean)]), 0)
        self.assertEqual(main([str(self.root / "does-not-exist")]), 2)

    def test_human_bytes(self):
        self.assertEqual(human_bytes(0), "0 B")
        self.assertEqual(human_bytes(512), "512 B")
        self.assertEqual(human_bytes(1536), "1.5 KiB")
        self.assertEqual(human_bytes(5 * 1024 * 1024), "5.0 MiB")


if __name__ == "__main__":
    unittest.main()
