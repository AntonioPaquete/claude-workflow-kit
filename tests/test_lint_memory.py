import re
import tempfile
import unittest
from pathlib import Path

from _kit import KIT, TEMPLATE, run

LINT = TEMPLATE / ".claude" / "skills" / "tooling-audit" / "scripts" / "lint_memory.py"
SEEDS = sorted((KIT / "memory-seed").rglob("feedback-*.md"))


def index_line(path):
    return f"- [{path.stem}]({path.name}) - starter habit"


class Seeds(unittest.TestCase):
    def test_each_seed_names_itself_and_has_a_type(self):
        self.assertTrue(SEEDS)
        for path in SEEDS:
            with self.subTest(seed=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertTrue(text.startswith("---\n"))
                self.assertIn(f"name: {path.stem}\n", text)
                self.assertRegex(text, r"\n  type: (user|feedback|project|reference)\n")
                self.assertIn("**Why:**", text)
                self.assertIn("**How to apply:**", text)

    def test_seed_names_are_unique_across_packs(self):
        names = [p.name for p in SEEDS]
        self.assertEqual(len(names), len(set(names)))


class Lint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.memory = base / "memory"
        self.memory.mkdir()
        self.notes = base / "Session Notes"
        self.notes.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def lint(self):
        code, out = run(LINT, "lint", "--memory-dir", self.memory, "--notes-dir", self.notes)
        self.assertEqual(code, 0, out)
        return int(re.search(r"(\d+) finding\(s\)", out).group(1)), out

    def test_all_seeds_lint_clean_as_a_memory_folder(self):
        for path in SEEDS:
            (self.memory / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        (self.memory / "MEMORY.md").write_text("\n".join(index_line(p) for p in SEEDS) + "\n", encoding="utf-8")
        count, out = self.lint()
        self.assertEqual(count, 0, out)

    def test_dangling_links_and_unindexed_files_are_found(self):
        seed = SEEDS[0]
        (self.memory / seed.name).write_text(seed.read_text(encoding="utf-8") + "\nSee [[no-such-memory]].\n",
                                             encoding="utf-8")
        (self.memory / "orphan.md").write_text("---\nname: orphan\ndescription: x\ntype: user\n---\n",
                                               encoding="utf-8")
        (self.memory / "MEMORY.md").write_text(index_line(seed) + "\n", encoding="utf-8")
        count, out = self.lint()
        self.assertIn("dangling link", out)
        self.assertIn("orphan.md is not in MEMORY.md", out)

    def test_manifest_lists_hashes(self):
        code, out = run(LINT, "manifest", "--project", TEMPLATE)
        self.assertEqual(code, 0)
        self.assertRegex(out, r"CLAUDE\.md\t\d+\t[0-9a-f]{12}")
        self.assertIn(".claude/hooks/git_guard.py", out)


if __name__ == "__main__":
    unittest.main()
