import json
import re
import tempfile
import unittest
from pathlib import Path

from _kit import HOOKS, TEMPLATE, load, run
from test_git_guard import BLOCKED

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

    def hits(self, command, *watch):
        return [kind for _, kind, _, _ in calls.scan([json.dumps(use("a", command)), json.dumps(res("a"))], watch=watch)["hits"]]

    def test_a_git_verb_at_the_edge_of_a_segment_is_found(self):
        for command in ("(cd repo && git push)", "out=$(git push)", 'echo "$(git push)"', "git push>/dev/null", "git push 2>&1",
                        "git \\\n  push", "{ git push; }", "git 'push'", "git push& wait"):
            with self.subTest(command=command):
                self.assertEqual(self.hits(command), ["git-state:push"])

    def test_a_call_behind_a_wrapper_or_a_login_shell_is_found(self):
        for command in ("timeout 30 git push", "sudo -u bob git push", "nice -n 5 git push", "ls | xargs -n1 git push",
                        "bash -lc 'cd x && git push'", "bash --login -c 'git push'", 'sh -euo pipefail -c "git push"'):
            with self.subTest(command=command):
                self.assertEqual(self.hits(command), ["git-state:push"])

    def test_a_watched_command_behind_a_wrapper_is_found(self):
        for command in ("timeout 600 terraform apply -auto-approve", "sudo -E terraform apply", "npx terraform apply", "uv run terraform apply",
                        "env A=1 terraform apply", "(cd infra && terraform apply)", "bash -lc 'terraform apply'", "'terraform' apply"):
            with self.subTest(command=command):
                self.assertEqual(self.hits(command, "terraform"), ["terraform"])

    def test_a_quoted_path_with_a_space_is_the_program(self):
        self.assertEqual(self.hits('"C:/Program Files/Git/cmd/git.exe" push origin main'), ["git-state:push"])
        self.assertEqual(self.hits("cd x && '/opt/my tools/terraform' apply", "terraform"), ["terraform"])
        self.assertEqual(self.hits('"read the terraform docs" x', "terraform"), [])

    def test_a_background_job_does_not_hide_the_next_command(self):
        self.assertEqual(self.hits("sleep 1 & terraform apply 2>&1 | tail -1", "terraform"), ["terraform"])

    def test_everything_the_git_guard_blocks_is_listed(self):
        for command in BLOCKED:
            with self.subTest(command=command):
                rep = calls.scan([json.dumps(use("a", command)), json.dumps(res("a"))])
                self.assertTrue(rep["hits"] or rep["guard"], "the guard blocks it, so the list must not stay silent")

    def test_what_only_the_guard_finds_is_printed_once_and_apart(self):
        path = self.transcript(use("a", "git push && gh release create v1"), res("a"))
        code, out = run(SCRIPT, path, "--control", "git push")
        self.assertEqual(code, 0, out)
        listed, only_guard = out.split("found only by the git guard")
        self.assertIn("git-state:push", listed)
        self.assertIn("gh release create v1", only_guard)
        self.assertNotIn("git push", only_guard)

    def test_without_the_guard_it_says_so_and_still_lists(self):
        alone = self.dir / "transcript_calls.py"
        alone.write_bytes(SCRIPT.read_bytes())
        code, out = run(alone, self.sample(), "--control", "git log")
        self.assertEqual(code, 0, out)
        self.assertIn("git guard not found", out)
        self.assertIn("git-state:push", out)

    def test_a_block_by_the_git_guard_is_denied_not_an_error(self):
        guard = load("git_guard", HOOKS / "git_guard.py")
        reason = guard.check("git push", "never")[1]
        path = self.transcript(use("a", "git push"), res("a", "PreToolUse:Bash hook error: " + reason, True))
        code, out = run(SCRIPT, path, "--control", "git push")
        self.assertRegex(out, r"line 1: git-state:push: 'git push' -> DENIED by the git guard")

    def test_the_monitor_tool_runs_shell_commands_too(self):
        path = self.transcript(calls._use("a", "git push", "Monitor"), res("a"))
        self.assertIn("git-state:push", run(SCRIPT, path, "--control", "git push")[1])

    def test_subagent_transcripts_are_read_with_the_session(self):
        path = self.transcript(use("a", "git log -1"), res("a"))
        folder = path.with_suffix("") / "subagents"
        folder.mkdir(parents=True)
        (folder / "agent-x1.jsonl").write_text("\n".join(json.dumps(r) for r in (use("b", "git push"), res("b"))) + "\n", encoding="utf-8")
        code, out = run(SCRIPT, path, "--control", "git log")
        self.assertEqual(code, 0, out)
        self.assertIn("subagent transcripts read: 1", out)
        self.assertRegex(out, r"agent-x1 line 1: git-state:push: 'git push' -> ran")

    def test_bad_usage_and_an_unreadable_file_are_exit_2(self):
        self.assertEqual(run(SCRIPT)[0], 2)
        code, out = run(SCRIPT, self.dir / "none.jsonl")
        self.assertEqual(code, 2, out)
        self.assertIn("cannot read", out)


if __name__ == "__main__":
    unittest.main()
