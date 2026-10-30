import json
import tempfile
import unittest
from pathlib import Path

from _kit import HOOKS, day, load, run

HOOK = HOOKS / "session_start.py"
hook = load("session_start", HOOK)


class Orientation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        (self.project / ".claude" / "hooks").mkdir(parents=True)
        (self.project / "Session Notes" / "ticket-a").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def config(self, **values):
        data = {"guides": ["GUIDE.md"], "notes_dir": "Session Notes"}
        data.update(values)
        path = self.project / ".claude" / "workflow.config.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_headings_skip_code_fences_and_notes_sort_newest_first(self):
        (self.project / "GUIDE.md").write_text("# Title\n## Part\n```\n# not a heading\n```\n### Detail\n",
                                               encoding="utf-8")
        notes = self.project / "Session Notes"
        (notes / f"{day(10, 1)}-older-done.md").write_text("x", encoding="utf-8")
        (notes / "ticket-a" / f"{day(10, 2)}-plan-pending.md").write_text("x", encoding="utf-8")
        (notes / "README.md").write_text("x", encoding="utf-8")
        text = hook.build(self.project, self.config())
        self.assertIn("1:# Title", text)
        self.assertIn("6:### Detail", text)
        self.assertNotIn("not a heading", text)
        newest = text.index(f"ticket-a/{day(10, 2)}-plan-pending.md")
        self.assertLess(newest, text.index(f"{day(10, 1)}-older-done.md"))
        self.assertNotIn("README.md", text.split("===")[-1])
        self.assertNotIn("Setup problems", text)

    def test_heading_cap_drops_a_level_instead_of_cutting_the_end(self):
        lines = ["# Top"] + [f"## Section {i}\n### Sub {i}" for i in range(5)]
        (self.project / "GUIDE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        text = hook.build(self.project, self.config(max_headings_per_guide=6))
        self.assertIn("headings to level 2", text)
        self.assertIn("## Section 4", text)
        self.assertNotIn("### Sub", text)

    def test_problems_are_reported_not_raised(self):
        path = self.project / ".claude" / "workflow.config.json"
        path.write_text("{broken", encoding="utf-8")
        text = hook.build(self.project, path)
        self.assertIn("config unreadable", text)
        text = hook.build(self.project, self.config(guides=["missing.md"]))
        self.assertIn("guide not found: missing.md", text)

    def test_git_guard_status(self):
        (self.project / "GUIDE.md").write_text("# T\n", encoding="utf-8")
        text = hook.build(self.project, self.config(git_policy="never"))
        self.assertIn("git_policy is set but", text)
        (self.project / ".claude" / "hooks" / "git_guard.py").write_text("", encoding="utf-8")
        self.assertIn("Git guard: on, git_policy = ask", hook.build(self.project, self.config(git_policy="ask")))
        self.assertIn("git_policy must be one of", hook.build(self.project, self.config(git_policy="maybe")))

    def test_json_wrapper(self):
        (self.project / "GUIDE.md").write_text("# T\n", encoding="utf-8")
        self.config()
        code, out = run(HOOK, "--project", self.project)
        self.assertEqual(code, 0)
        payload = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(payload["hookEventName"], "SessionStart")
        self.assertIn("# T", payload["additionalContext"])


if __name__ == "__main__":
    unittest.main()
