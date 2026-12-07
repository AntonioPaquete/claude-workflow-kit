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

    def big_guide_and_notes(self):
        lines = ["# Top"] + [f"## Section {i}\n### Sub {i}" for i in range(60)]
        (self.project / "GUIDE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        for i in range(1, 9):
            (self.project / "Session Notes" / f"{day(10, i)}-note-{i}-done.md").write_text("x", encoding="utf-8")

    def test_output_over_the_cap_gets_shallower_headings_and_keeps_the_notes(self):
        self.big_guide_and_notes()
        full = hook.build(self.project, self.config(max_headings_per_guide=200, max_output_chars=100000))
        self.assertNotIn("max_output_chars", full)
        cap = len(full) - 300
        text = hook.build(self.project, self.config(max_headings_per_guide=200, max_output_chars=cap))
        self.assertLessEqual(len(text), cap)
        self.assertIn("over max_output_chars", text)
        self.assertIn("trimmed to level 2", text)
        self.assertIn("Session Notes/ newest", text)
        self.assertNotIn("### Sub", text)

    def test_a_cap_too_small_for_anything_cuts_hard_and_says_so(self):
        self.big_guide_and_notes()
        text = hook.build(self.project, self.config(max_output_chars=200))
        self.assertLessEqual(len(text), 200)
        self.assertTrue(text.endswith("(cut at max_output_chars)"))

    def test_default_cap_is_under_the_harness_limit_and_bad_values_are_reported(self):
        self.assertLess(hook.DEFAULTS["max_output_chars"], 10000)
        (self.project / "GUIDE.md").write_text("# T\n", encoding="utf-8")
        text = hook.build(self.project, self.config(max_output_chars="lots"))
        self.assertIn("max_output_chars must be a whole number", text)
        self.assertIn("1:# T", text)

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
