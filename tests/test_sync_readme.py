"""Tests for scripts/sync_readme.py. Run: python3 -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
os.environ["SYNC_USERNAME"] = "codemastervy"
import sync_readme as sync  # noqa: E402

LINK = "https://github.com/codemastervy/"
README = f"""Intro with [featured]({LINK}featured).

| | |
|---|---|
| **[Big One]({LINK}big-one)**<br>Text | |

| Repo | What it is |
|---|---|
| **[one]({LINK}one)** | First |
| **later** | Coming soon |

Footer
"""


def repo(name, **kw):
    return {"name": name, "description": "A thing", "fork": False, **kw}


class SyncTests(unittest.TestCase):
    def run_main(self, md, repos):
        with tempfile.TemporaryDirectory() as d:
            page = Path(d) / "README.md"
            page.write_text(md, encoding="utf-8")
            with mock.patch.object(sync, "README_FILE", page), \
                    mock.patch.object(sync, "fetch_repos", return_value=repos), mock.patch("builtins.print"):
                sync.main()
            return page.read_text(encoding="utf-8")

    def test_adds_a_row_after_the_last_linked_one_once(self):
        md = self.run_main(README, [repo("one"), repo("two")])
        self.assertIn(f"| First |\n| **[two]({LINK}two)** | A thing |\n| **later**", md)
        self.assertEqual(self.run_main(md, [repo("one"), repo("two")]), md)

    def test_a_link_outside_the_table_is_not_a_row(self):
        self.assertIn(f"| **[featured]({LINK}featured)** |", self.run_main(README, [repo("one"), repo("featured")]))
        self.assertIn(f"| **[big-one]({LINK}big-one)** |", self.run_main(README, [repo("one"), repo("big-one")]))

    def test_descriptions_cannot_break_the_table(self):
        row = sync.build_row(repo("x", description="a | b\nc <img src=x> \\"))
        self.assertEqual(row.count("\n"), 1)
        self.assertIn(r"a \| b c &lt;img src=x> \\ |", row)

    def test_skips_forks_archived_and_this_repo(self):
        repos = [repo("a", fork=True), repo("b", archived=True), repo("codemastervy")]
        self.assertEqual(self.run_main(README, repos), README)

    def test_reads_every_page(self):
        pages = {1: [repo(str(i)) for i in range(100)], 2: [repo("last")]}
        with mock.patch.object(sync, "fetch_page", side_effect=lambda p: pages[p]):
            self.assertEqual(len(sync.fetch_repos()), 101)

    def test_dry_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            page = Path(d) / "README.md"
            page.write_text(README, encoding="utf-8")
            with mock.patch.object(sync, "README_FILE", page), \
                    mock.patch.object(sync, "fetch_repos", return_value=[repo("two")]), mock.patch("builtins.print"):
                sync.main(dry_run=True)
            self.assertEqual(page.read_text(encoding="utf-8"), README)

    def test_missing_table_is_an_error(self):
        with self.assertRaises(SystemExit):
            self.run_main("no table", [repo("two")])


if __name__ == "__main__":
    unittest.main()
