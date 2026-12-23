"""Tests for scripts/sync_projects.py. Run: python3 -m unittest discover tests"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
os.environ["SYNC_USERNAME"] = "codemastervy"
import sync_projects as sync  # noqa: E402


def repo(name="new-thing", **kw):
    return {"name": name, "description": "A thing", "created_at": "2026-12-01T00:00:00Z", "fork": False,
            "topics": [], "language": "Python", "homepage": "", **kw}


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.page = (ROOT / "examples" / "projects.html").read_text(encoding="utf-8")

    def run_main(self, html, repos):
        with tempfile.TemporaryDirectory() as d:
            page = Path(d) / "projects.html"
            page.write_text(html, encoding="utf-8")
            with mock.patch.object(sync, "PROJECTS_FILE", page), \
                    mock.patch.object(sync, "fetch_repos", return_value=repos), mock.patch("builtins.print"):
                sync.main()
            return page.read_text(encoding="utf-8")

    def test_metadata_is_escaped(self):
        card = sync.build_card(repo(description='<script>x</script> & "y"', topics=["<b>"],
                                    homepage='https://a.invalid/" onclick="x'))
        self.assertNotIn("<script>", card)
        self.assertNotIn('" onclick="', card)
        self.assertIn("&lt;script&gt;x&lt;/script&gt; &amp;", card)

    def test_only_https_app_links(self):
        self.assertNotIn("Open the app", sync.build_card(repo(homepage="javascript:alert(1)")))
        self.assertIn("Open the app", sync.build_card(repo(homepage="https://a.invalid/")))

    def test_adds_a_new_repo_once_and_updates_the_counts(self):
        before = self.page.count('<div class="project-card"')
        once = self.run_main(self.page, [repo()])
        self.assertEqual(once.count('<div class="project-card"'), before + 1)
        self.assertIn(f'data-filter="all">Everything <span class="filter-count">{before + 1}</span>', once)
        self.assertEqual(self.run_main(once, [repo()]), once)

    def test_skips_forks_archived_and_this_site(self):
        repos = [repo("a", fork=True), repo("b", archived=True), repo("codemastervy")]
        self.assertEqual(self.run_main(self.page, repos), self.page)

    def test_a_backslash_in_a_description_survives_a_refresh(self):
        page = self.run_main(self.page, [repo()])
        page = self.run_main(page, [repo(description=r"Opens \\server\share \1")])
        self.assertIn(r"<p>Opens \\server\share \1</p>", page)

    def test_hand_written_cards_are_left_alone(self):
        self.assertEqual(self.run_main(self.page, [repo("liquid-os", description="changed")]), self.page)

    def test_reads_every_page(self):
        pages = {1: [repo(str(i)) for i in range(100)], 2: [repo("last")]}
        with mock.patch.object(sync, "fetch_page", side_effect=lambda p: pages[p]):
            self.assertEqual(len(sync.fetch_repos()), 101)

    def test_settings_come_from_the_environment(self):
        env = {**os.environ, "SYNC_USERNAME": "someone", "SKIP_REPOS": "secret-plan, old"}
        out = subprocess.run([sys.executable, "-c", "import sync_projects as s; print(s.USERNAME, sorted(s.SKIP_REPOS))"],
                             cwd=ROOT / "scripts", env=env, capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.strip(), "someone ['old', 'secret-plan', 'someone', 'someone.github.io']")

    def test_dry_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            page = Path(d) / "projects.html"
            page.write_text(self.page, encoding="utf-8")
            with mock.patch.object(sync, "PROJECTS_FILE", page), \
                    mock.patch.object(sync, "fetch_repos", return_value=[repo()]), mock.patch("builtins.print"):
                sync.main(dry_run=True)
            self.assertEqual(page.read_text(encoding="utf-8"), self.page)

    def test_titles(self):
        self.assertEqual(sync.title_case("jellyfin-dvd-menus"), "Jellyfin DVD Menus")
        self.assertEqual(sync.title_case("nvr-view"), "NVR View")


if __name__ == "__main__":
    unittest.main()
