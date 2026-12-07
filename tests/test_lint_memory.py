import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _kit import KIT, TEMPLATE, day, run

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

    def write_archive(self, *lines):
        archive = self.memory / "reference_memory_index_archive.md"
        archive.write_text("---\nname: reference-memory-index-archive\ndescription: finished entries\n"
                           "metadata:\n  type: reference\n---\n" + "\n".join(lines) + "\n", encoding="utf-8")
        return archive

    def test_files_listed_in_an_archive_index_count_as_indexed(self):
        first, second = SEEDS[0], SEEDS[1]
        for path in (first, second):
            (self.memory / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        archive = self.write_archive(index_line(second))
        (self.memory / "MEMORY.md").write_text(index_line(first) + "\n" + index_line(archive) + "\n", encoding="utf-8")
        count, out = self.lint()
        self.assertEqual(count, 0, out)
        self.assertIn("1 entries in 1 archive index file(s)", out)

    def test_an_archive_entry_pointing_nowhere_is_found(self):
        first = SEEDS[0]
        (self.memory / first.name).write_text(first.read_text(encoding="utf-8"), encoding="utf-8")
        archive = self.write_archive("- [gone](gone.md) - hook")
        (self.memory / "MEMORY.md").write_text(index_line(first) + "\n" + index_line(archive) + "\n", encoding="utf-8")
        count, out = self.lint()
        self.assertIn("reference_memory_index_archive.md L7: points to missing file gone.md", out)

    def test_control_bytes_are_found_in_memory_and_notes_but_tab_and_crlf_are_fine(self):
        seed = SEEDS[0]
        (self.memory / seed.name).write_bytes(seed.read_bytes() + b"\nbell \x07 here\n")
        (self.memory / "MEMORY.md").write_text(index_line(seed) + "\n", encoding="utf-8")
        (self.notes / f"{day(10, 1)}-bad-note.md").write_bytes(b"BEL \x07 and DEL \x7f\n")
        (self.notes / f"{day(10, 2)}-fine-note.md").write_bytes(b"tab\there\r\nand CRLF\r\n")
        count, out = self.lint()
        self.assertEqual(count, 2, out)
        self.assertEqual(out.count("control byte(s)"), 2, out)
        self.assertIn("2 with a finding", out)

    def test_memory_index_over_what_claude_loads_is_found(self):
        (self.memory / "MEMORY.md").write_text("".join(f"- [m{i}](m{i}.md) - hook\n" for i in range(200)), encoding="utf-8")
        count, out = self.lint()
        self.assertNotIn("over what loads at session start", out)
        (self.memory / "MEMORY.md").write_text("".join(f"- [m{i}](m{i}.md) - hook\n" for i in range(201)), encoding="utf-8")
        count, out = self.lint()
        self.assertIn("201 lines", out)
        self.assertIn("over what loads at session start", out)

    def test_manifest_lists_hashes(self):
        code, out = run(LINT, "manifest", "--project", TEMPLATE)
        self.assertEqual(code, 0)
        self.assertRegex(out, r"CLAUDE\.md\t\d+\t[0-9a-f]{12}")
        self.assertIn(".claude/hooks/git_guard.py", out)

    def test_manifest_covers_rules_and_shell_scripts_and_writes_lf(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / ".claude" / "rules").mkdir(parents=True)
            (project / ".claude" / "rules" / "api.md").write_text('---\npaths:\n  - "src/**"\n---\nrule\n', encoding="utf-8")
            (project / ".claude" / "skills" / "s" / "scripts").mkdir(parents=True)
            (project / ".claude" / "skills" / "s" / "scripts" / "run.sh").write_text("echo hi\n", encoding="utf-8")
            done = subprocess.run([sys.executable, "-I", str(LINT), "manifest", "--project", tmp], capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(b".claude/rules/api.md\t", done.stdout)
        self.assertIn(b".claude/skills/s/scripts/run.sh\t", done.stdout)
        self.assertNotIn(b"\r", done.stdout)


if __name__ == "__main__":
    unittest.main()
