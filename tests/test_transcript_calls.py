import json
import re
import tempfile
import unittest
from pathlib import Path

from _kit import TEMPLATE, load, run

SCRIPT = TEMPLATE / ".claude" / "skills" / "session-note" / "scripts" / "transcript_calls.py"
calls = load("transcript_calls", SCRIPT)


def use(i, cmd):
    return calls._use(i, cmd)


def res(i, text="ok", err=False):
    return calls._res(i, text, err)


class TranscriptCalls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def transcript(self, *records):
        path = self.dir / "session.jsonl"
        path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
        return path

    def sample(self):
        return self.transcript(
            use("a", "kubectl get pods --context dev"), res("a"),
            use("b", "git push origin main"), res("b", "Permission to use Bash with command git push has been denied.", True),
            use("c", "git log -1 && git fetch origin"), res("c"),
            use("d", "terraform plan"), res("d"),
            use("e", "echo 'cd x\ngit commit -m msg\ngit push\ngit status'"), res("e"),  # a handover block printed, not run
        )

    def test_selftest_passes_every_check(self):
        code, out = run(SCRIPT, "--selftest")
        self.assertEqual(code, 0, out)
        done, total = map(int, re.search(r"selftest: (\d+)/(\d+) passed", out).groups())
        self.assertEqual(done, total, out)
        self.assertNotIn("FAILED", out)

    def test_lists_state_changing_git_and_the_watched_commands_with_their_outcome(self):
        code, out = run(SCRIPT, self.sample(), "--control", "git log", "--watch", "kubectl")
        self.assertEqual(code, 0, out)
        self.assertIn("control 'git log': found in 1 command(s)", out)
        self.assertRegex(out, r"line 1: kubectl: 'kubectl get pods --context dev' -> ran")
        self.assertRegex(out, r"line 3: git-state:push: 'git push origin main' -> DENIED")
        self.assertNotIn("- line 5:", out)  # git log and git fetch only read
        self.assertNotIn("terraform plan", out)  # not watched

    def test_without_watch_only_git_is_listed(self):
        code, out = run(SCRIPT, self.sample(), "--control", "git log")
        self.assertEqual(code, 0, out)
        self.assertIn("(no --watch names given)", out)
        self.assertIn("git-state:push", out)
        self.assertNotIn("kubectl get pods", out)

    def test_watch_takes_several_names_and_ignores_case_and_exe(self):
        path = self.transcript(use("a", "Terraform.exe plan"), res("a"), use("b", "kubectl get pods"), res("b"))
        code, out = run(SCRIPT, path, "--control", "plan", "--watch", "terraform,Kubectl")
        self.assertEqual(code, 0, out)
        self.assertIn("calls to terraform, kubectl", out)
        self.assertIn("line 1: terraform:", out)
        self.assertIn("line 3: kubectl:", out)

    def test_a_control_that_matches_nothing_is_exit_1_and_says_not_to_trust_the_list(self):
        code, out = run(SCRIPT, self.sample(), "--control", "no-such-command")
        self.assertEqual(code, 1, out)
        self.assertIn("CONTROL FOUND 0 COMMANDS", out)

    def test_no_control_warns_that_a_zero_proves_nothing(self):
        code, out = run(SCRIPT, self.sample())
        self.assertEqual(code, 0, out)
        self.assertIn("NO --control GIVEN", out)

    def test_quoted_text_is_not_a_call_but_is_listed_for_a_human_to_read(self):
        code, out = run(SCRIPT, self.sample(), "--control", "git log")
        self.assertIn("matching segments: 1\n", out)  # only the real, denied push
        self.assertIn("(found only in the unmasked pass; READ these before writing 'none'): 2", out)
        quoted = out.split("looks like quoted text")[1]
        self.assertIn("line 9: git-state:commit", quoted)
        self.assertIn("line 9: git-state:push", quoted)

    def test_a_variable_that_holds_the_command_matches_by_whole_word_only(self):
        path = self.transcript(use("a", 'P="/usr/lib/laws"; "$P" x'), res("a"),
                               use("b", 'A="/opt/bin/AWS.exe"; "$A" s3 ls'), res("b"))
        code, out = run(SCRIPT, path, "--control", "s3", "--watch", "aws")
        self.assertEqual(code, 0, out)
        self.assertNotIn("line 1:", out)
        self.assertIn("line 3: aws:", out)

    def test_bad_usage_and_an_unreadable_file_are_exit_2(self):
        self.assertEqual(run(SCRIPT)[0], 2)
        code, out = run(SCRIPT, self.dir / "none.jsonl")
        self.assertEqual(code, 2, out)
        self.assertIn("cannot read", out)


if __name__ == "__main__":
    unittest.main()
