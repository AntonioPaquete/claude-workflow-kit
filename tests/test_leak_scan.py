import os
import shutil
import socket
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from _kit import KIT, load, run

SCAN = KIT / "scripts" / "leak_scan.py"
scanner = load("leak_scan", SCAN)

# Sensitive-looking values are assembled at run time, so this file never trips the scanner itself.
TOKEN = "gh" + "p_" + "Q" * 36
EMAIL = "someone" + "@" + "acme-mail" + ".org"
WIN_HOME = "C:" + "\\" + "Users" + "\\" + "someone" + "\\work"
NOREPLY_EMAIL = "kit-tester" + "@users.noreply.github.com"
WEB_COMMITTER = "noreply" + "@" + "github.com"


class Scan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "share"
        self.root.mkdir()
        self.terms = Path(self.tmp.name) / "terms.txt"
        self.terms.write_text("# names to protect\nacmecorp\nzork\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def scan(self, *args):
        return run(SCAN, self.root, "--terms", self.terms, *args)

    def write(self, text, name="notes.md"):
        (self.root / name).write_text(text, encoding="utf-8")

    def test_clean_folder_passes(self):
        self.write("Nothing to see here.\n")
        code, out = self.scan()
        self.assertEqual(code, 0, out)

    def test_secrets_fail_and_are_masked(self):
        self.write(f"token = {TOKEN}\n")
        code, out = self.scan()
        self.assertEqual(code, 1)
        self.assertIn("api token", out)
        self.assertNotIn(TOKEN, out)

    def test_email_and_home_path_fail_but_example_domains_pass(self):
        self.write(f"{EMAIL}\n{WIN_HOME}\n" + "a" + "@" + "example.com\n")
        code, out = self.scan()
        self.assertEqual(code, 1)
        self.assertIn("email", out)
        self.assertIn("Windows user path", out)
        self.assertEqual(out.count("FAIL   email"), 1, out)

    def test_terms_ignore_case_accents_and_separators(self):
        for text in ("Acme-Corp", "ACME CORP", "A.c.m.e.c.o.r.p", "Ácmecorp", "the Zork team"):
            with self.subTest(text=text):
                self.write(text + "\n")
                code, out = self.scan()
                self.assertEqual(code, 1, out)
                self.assertIn("listed term", out)

    def test_short_terms_match_whole_words_only(self):
        self.write("zorkian zorks\n")
        code, out = self.scan()
        self.assertEqual(code, 0, out)

    def test_terms_inside_archives(self):
        with zipfile.ZipFile(self.root / "report.docx", "w") as archive:
            archive.writestr("word/document.xml", "<w:t>Acme Corp quarterly</w:t>")
        code, out = self.scan()
        self.assertEqual(code, 1)
        self.assertIn("report.docx!word/document.xml", out)

    def test_review_items_fail_only_when_strict(self):
        self.write("see " + "-".join(("20" + "26", "01", "15")) + "\n")
        self.assertEqual(self.scan()[0], 0)
        self.assertEqual(self.scan("--strict")[0], 1)

    def test_missing_terms_is_an_error(self):
        self.write("x\n")
        code, out = run(SCAN, self.root, "--terms", Path(self.tmp.name) / "nope.txt")
        self.assertEqual(code, 2)

    def test_allow_auto_drops_a_machine_name(self):
        host = socket.gethostname().strip()
        if len(host) < 4 or host.lower() in scanner.GENERIC_NAME_PARTS:
            self.skipTest("host name too short or generic to test with")
        self.write(f"built on {host}\n")
        self.assertEqual(self.scan()[0], 1)
        code, out = self.scan("--allow-auto", host)
        self.assertEqual(code, 0, out)

    def test_generic_parts_of_default_host_names_are_skipped(self):
        with mock.patch.object(scanner.socket, "gethostname", return_value="LAPTOP-QWERTY"):
            values, patterns = scanner.automatic_terms()
        self.assertIn("LAPTOP-QWERTY", values)
        self.assertEqual(scanner.term_hits("my laptop and desktop", patterns), [])
        self.assertTrue(scanner.term_hits("built on qwerty", patterns))


@unittest.skipUnless(shutil.which("git"), "git not installed")
class GitHistory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.root.mkdir()
        self.terms = Path(self.tmp.name) / "terms.txt"
        self.terms.write_text("acmecorp\nkitwright\n", encoding="utf-8")
        self.git("init", "-q")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, env=None):
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True,
                       env=dict(os.environ, **(env or {})))

    def commit(self, email, message, name="Kit Tester", committer=None, content=None):
        (self.root / "f.md").write_text(message if content is None else content, encoding="utf-8")
        self.git("config", "user.name", "Kit Tester")
        self.git("config", "user.email", NOREPLY_EMAIL)
        self.git("add", "f.md")
        env = {"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email}
        if committer:
            env.update(GIT_COMMITTER_NAME=committer[0], GIT_COMMITTER_EMAIL=committer[1])
        self.git("commit", "-q", "-m", message, env=env)

    def scan(self, *args):
        return run(SCAN, self.root, "--terms", self.terms, "--publish", *args)

    def test_noreply_identity_passes(self):
        self.commit(NOREPLY_EMAIL, "Add notes")
        code, out = self.scan()
        self.assertEqual(code, 0, out)

    def test_diff_markers_are_not_part_of_an_email(self):
        self.commit(NOREPLY_EMAIL, "@unittest.skipUnless(True, 'x')\n")
        code, out = self.scan()
        self.assertEqual(code, 0, out)

    def test_website_merge_commit_passes_with_the_handle_allowed(self):
        # What a merge on github.com records: the profile name as author, GitHub as committer,
        # and the handle as the owner of the merged branch.
        self.commit(NOREPLY_EMAIL, "Merge pull request #1 from KitWright/feature\n\nAdd notes",
                    name="Kít Wright", committer=("GitHub", WEB_COMMITTER), content="notes\n")
        code, out = self.scan()
        self.assertEqual(code, 1, out)
        self.assertNotIn("committer email is not a noreply address", out)
        code, out = self.scan("--allow-handle", "KitWright")
        self.assertEqual(code, 0, out)

    def test_handle_elsewhere_in_a_message_still_fails(self):
        self.commit(NOREPLY_EMAIL, "Notes for Kit Wright", content="notes\n")
        code, out = self.scan("--allow-handle", "KitWright")
        self.assertEqual(code, 1)
        self.assertIn("in a commit message", out)

    def test_a_longer_name_than_the_handle_still_fails(self):
        self.commit(NOREPLY_EMAIL, "Add notes", name="Kit Wright Junior")
        code, out = self.scan("--allow-handle", "KitWright")
        self.assertEqual(code, 1)
        self.assertIn("commit author name", out)

    def test_real_email_and_terms_in_history_fail(self):
        self.commit(EMAIL, "Fix for Acme Corp")
        code, out = self.scan()
        self.assertEqual(code, 1)
        self.assertIn("not a noreply address", out)
        self.assertIn("in a commit message", out)


if __name__ == "__main__":
    unittest.main()
