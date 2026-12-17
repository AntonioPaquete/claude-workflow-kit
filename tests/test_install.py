import json
import shutil
import tempfile
import unittest
from pathlib import Path

from _kit import KIT, TEMPLATE, run

INSTALL = KIT / "install.py"
VERSION = (TEMPLATE / ".claude" / "workflow-kit-version").read_text(encoding="utf-8").strip()


class Install(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name) / "proj"

    def tearDown(self):
        self.tmp.cleanup()

    def install(self, *args):
        return run(INSTALL, self.target, *args)

    def test_dry_run_writes_nothing(self):
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertIn("DRY RUN", out)
        self.assertFalse(self.target.exists())
        self.assertNotIn("WARNING", out)  # the kit is outside the target: nothing to warn about

    def test_apply_then_rerun_is_all_same(self):
        code, out = self.install("--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("/project-bootstrap", out)
        self.assertIn("/reload-skills", out)  # the hint for a skill that isn't listed right after the install
        for rel in ("CLAUDE.md", ".claude/settings.json", ".claude/hooks/git_guard.py",
                    ".claude/hooks/session_start.py", ".claude/workflow-kit-version",
                    ".claude/memory-seed/core/feedback-do-only-the-part-asked.md", "Session Notes/README.md"):
            self.assertTrue((self.target / rel).is_file(), rel)
        self.assertEqual((self.target / ".claude/workflow-kit-version").read_text().strip(), VERSION)
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertIn("0 to create", out)
        self.assertNotIn("CONFLICT ", out)

    def test_conflicts_are_left_untouched(self):
        self.install("--apply")
        claude_md = self.target / "CLAUDE.md"
        claude_md.write_text("mine\n", encoding="utf-8")
        (self.target / ".claude/hooks/git_guard.py").unlink()
        code, out = self.install("--apply")
        self.assertEqual(code, 1, out)
        self.assertIn("CONFLICT  CLAUDE.md", out)
        self.assertEqual(claude_md.read_text(encoding="utf-8"), "mine\n")
        self.assertTrue((self.target / ".claude/hooks/git_guard.py").is_file())

    def test_version_is_held_back_in_an_existing_project(self):
        self.target.mkdir(parents=True)
        (self.target / "CLAUDE.md").write_text("an older setup\n", encoding="utf-8")
        code, out = self.install("--apply")
        self.assertIn("HOLD", out)
        self.assertIn("record the version by hand", out)
        self.assertFalse((self.target / ".claude/workflow-kit-version").exists())

    def test_refuses_a_target_inside_the_kit(self):
        code, out = run(INSTALL, KIT / "scratch-target")
        self.assertEqual(code, 2)
        self.assertIn("refusing", out)

    def test_warns_when_the_kit_is_inside_the_target_but_still_installs(self):
        for depth in ("kit", "tools/kit"):  # a direct child and a deeper one
            with self.subTest(depth=depth):
                target = Path(self.tmp.name) / ("proj-" + depth.replace("/", "-"))
                inside = target / depth
                shutil.copytree(KIT, inside, ignore=shutil.ignore_patterns(".git", "tests", "__pycache__"))
                code, out = run(inside / "install.py", target)
                self.assertEqual(code, 0, out)
                self.assertIn("WARNING: the kit folder is inside the target", out)
                self.assertIn("Summary:", out)  # a warning, not a refusal: the plan is still printed
                self.assertFalse((target / "CLAUDE.md").exists())  # dry run
                code, out = run(inside / "install.py", target, "--apply")
                self.assertEqual(code, 0, out)
                self.assertIn("WARNING", out)
                self.assertTrue((target / "CLAUDE.md").is_file())

    def test_crlf_and_line_ending_insensitive_compare(self):
        self.install("--apply", "--crlf")
        self.assertIn(b"\r\n", (self.target / "CLAUDE.md").read_bytes())
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertIn("0 to create", out)

    def test_no_seed_and_no_guides(self):
        self.install("--apply", "--no-seed", "--no-guides")
        self.assertFalse((self.target / ".claude/memory-seed").exists())
        self.assertFalse((self.target / ".claude/guide-skeletons").exists())


class Settings(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads((TEMPLATE / ".claude/settings.json").read_text(encoding="utf-8"))

    def test_guard_is_registered_for_every_shell_tool(self):
        entries = self.settings["hooks"]["PreToolUse"]
        commands = [h["command"] for e in entries for h in e["hooks"]]
        self.assertTrue(any("git_guard.py" in c for c in commands))
        matcher = entries[0]["matcher"].split("|")
        self.assertTrue({"Bash", "PowerShell", "Monitor"} <= set(matcher))

    def test_deny_list_covers_each_verb_in_three_forms(self):
        deny = set(self.settings["permissions"]["deny"])
        verbs = {rule[len("Bash(git "):-len(":*)")] for rule in deny if rule.endswith(":*)")}
        for verb in verbs:
            self.assertIn(f"Bash(git -C * {verb})", deny)
            self.assertIn(f"Bash(git -C * {verb} *)", deny)
        self.assertTrue({"push", "commit", "reset", "rm", "mv", "am", "update-ref"} <= verbs)
        # Verbs with read-only forms are left to the guard, so `git branch --list` isn't blocked.
        self.assertFalse(verbs & {"branch", "tag", "stash", "config", "worktree", "apply"})

    def test_config_has_a_valid_git_policy(self):
        config = json.loads((TEMPLATE / ".claude/workflow.config.json").read_text(encoding="utf-8"))
        self.assertIn(config["git_policy"], ("never", "ask", "allowed"))


if __name__ == "__main__":
    unittest.main()
