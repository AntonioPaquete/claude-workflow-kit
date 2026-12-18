import base64
import json
import tempfile
import unittest
from pathlib import Path

from _kit import HOOKS, load, run

GUARD = HOOKS / "git_guard.py"
guard = load("git_guard", GUARD)

BLOCKED = [
    "git push", "git commit -m x", "git -C . push origin main", "git -C repo commit -am x",
    "git -c push.default=current push", "git --no-pager commit -m x", "git 'push' origin",
    "/usr/bin/git push", '"C:\\\\Program Files\\\\Git\\\\cmd\\\\git.exe" push', "git.exe push",
    "git --git-dir=.git --work-tree=. reset --hard", "git -P rebase main",
    "sh -c 'git push'", 'bash -lc "cd x && git commit -am y"', "cd repo && git status && git push",
    'echo "$(git push)"', "echo `git push`", "x=$(git stash)", "eval 'git push'",
    "timeout 30 git push", "GIT_DIR=.git git commit -m x", "env A=1 git push", "sudo -u bob git push",
    "ls | xargs -n1 git add", "find . -name '*.orig' -exec git rm {} \\;",
    "if git diff --quiet; then git commit -am x; fi", "for f in a b; do git add $f; done",
    'pwsh -NoProfile -ExecutionPolicy Bypass -Command "git push"', "powershell git commit -m x",
    "cmd /c git push", "$out = git stash", "Start-Process git -ArgumentList push",
    "python -c \"import subprocess; subprocess.run(['git', 'push'])\"",
    "node -e \"require('child_process').execSync('git commit -am x')\"",
    "git branch feature-x", "git branch -D old", "git branch -m new-name", "git branch -dr origin/x",
    "git branch --set-upstream-to=origin/main", "git tag v1.2", "git tag -d v1.2", "git tag -a v2 -m x",
    "git stash", "git stash pop", "git stash drop", "git config --global user.name Bob",
    "git config set core.autocrlf true", "git config --unset core.pager", "git worktree add ../x",
    "git submodule update --init", "git remote add up url", "git remote set-url origin url",
    "git reflog expire --all", "git notes add -m x", "git symbolic-ref HEAD refs/heads/x",
    "git fetch origin main:main", "git apply fix.patch", "git bisect start", "git gc", "git clean -fd",
    "git restore file", "git checkout -- file", "git switch main", "git cherry-pick abc", "git revert HEAD",
    "git am < x.patch", "git update-ref -d refs/heads/x", "git co main", "git -c alias.p=push p",
    "git --config-env=core.pager=X log", "git --exec-path=/tmp log", "git --frobnicate status",
    "git diff --output=x.patch", "gh pr create --fill", "gh pr merge 3", "gh -R o/r pr merge 3",
    "gh pr checkout 5", "gh pr comment 5 -b hi", "gh api -X POST repos/o/r/pulls -f title=x",
    "gh api --method=PATCH repos/o/r", "gh api repos/o/r/pulls -f title=x",
    "cat <<EOF | bash\ngit push\nEOF",
    "gh release create v1", "gh release delete v1 --yes", "gh release upload v1 x.zip", "gh repo delete o/r --yes",
    "gh repo create x --private", "gh repo edit --visibility public", "gh repo sync", "gh repo clone o/r",
    "gh workflow run deploy.yml", "gh workflow disable x.yml", "gh run rerun 1", "gh run cancel 1", "gh run delete 1",
    "gh issue create -t x", "gh issue close 3", "gh issue comment 3 -b hi", "gh secret set X", "gh variable set X",
    "gh label create x", "gh gist create f", "gh cache delete --all", "gh alias set p 'pr merge'", "gh auth logout",
    "gh extension install o/x", "gh -R o/r release create v1", "gh release --repo o/r delete v1", "gh p 3",
    "cd x && gh release create v1", "(gh release create v1)", "timeout 30 gh workflow run x.yml", "gh.exe repo delete o/r",
    "gh release create v1 --notes --help", "gh api -ftitle=x repos/o/r/pulls", "gh api -iX DELETE repos/o/r",
    "python -c \"import subprocess; subprocess.run(['gh', 'release', 'create', 'v1'])\"",
    "python -c \"import os; os.system('gh repo delete o/r --yes')\"",
]

ALLOWED = [
    "", "git", "git status", "git status --short", "git log --oneline -5", "git log --grep 'git push'",
    "git show HEAD", "git diff main...HEAD", "git blame x.py", "git rev-parse --abbrev-ref HEAD",
    "git ls-files", "git --version", "git help push", "git fetch", "git fetch origin", "git -C . fetch",
    "git merge-tree --write-tree main feature", "git merge-tree $(git merge-base main feature) main feature",
    "git branch", "git branch --list", "git branch -a", "git branch -vv", "git branch --show-current",
    "git branch --list 'feat*'", "git branch -r --contains abc", "git branch --merged main",
    "git tag", "git tag -l 'v*'", "git tag -n", "git tag --sort=-creatordate", "git tag -v v1",
    "git stash list", "git stash show -p", "git config --get user.email", "git config user.email",
    "git config --list --show-origin", "git config get user.name", "git config -l",
    "git worktree list", "git submodule", "git submodule status", "git remote", "git remote -v",
    "git remote show origin", "git remote get-url origin", "git reflog", "git reflog -n 5",
    "git notes", "git notes list", "git symbolic-ref HEAD", "git symbolic-ref --short HEAD",
    "git apply --check fix.patch", "git apply --stat fix.patch", "git bisect log", "git fsck",
    "git -c color.ui=never log", "git -c core.quotepath=off status", "git --no-pager log -1",
    "git branch 2>/dev/null", "git status > out.txt 2>&1", "git log | head -5",
    "gh pr view 12", "gh pr list", "gh pr diff 3", "gh pr checks 3", "gh pr status", "gh api repos/o/r/pulls",
    "gh issue list", "gh issue view 3", "gh issue status", "gh repo view", "gh repo view o/r --web", "gh repo list",
    "gh release list", "gh release verify v1", "gh licenses", "gh release view v1", "gh -R o/r release view v1", "gh run list", "gh run view 3 --log", "gh run watch 3",
    "gh workflow list", "gh workflow view x.yml", "gh label list", "gh secret list", "gh variable get X", "gh gist view abc",
    "gh search prs --state open fix", "gh status", "gh auth status", "gh config get editor", "gh alias list", "gh pr ls",
    "gh", "gh --version", "gh version", "gh help release", "gh release", "gh release --help", "gh release create --help",
    "gh run list | head -3", "gh api -i repos/o/r", "which gh", "echo gh release create v1",
    "python -c \"import subprocess; subprocess.run(['gh', 'release', 'list'])\"", "python -c \"print('gh cli found')\"",
    "grep -rn git .", "rg 'git push' docs", "echo git push", "which git", "ls .git",
    "cmd /c git status", 'pwsh -Command "git log -5; git status"',
    "python -c \"import subprocess; subprocess.run(['git', 'status'])\"", "python script.py",
    "npm test", "cat README.md",
]


class Classify(unittest.TestCase):
    def test_state_changing_forms_are_denied(self):
        for command in BLOCKED:
            with self.subTest(command=command):
                result = guard.check(command, "never")
                self.assertIsNotNone(result, "should be blocked")
                self.assertEqual(result[0], "deny")

    def test_read_only_forms_pass(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertIsNone(guard.check(command, "never"))

    def test_ask_policy_asks(self):
        self.assertEqual(guard.check("git -C . commit -m x", "ask")[0], "ask")
        self.assertIsNone(guard.check("git status", "ask"))

    def test_allowed_policy_does_nothing(self):
        for command in BLOCKED:
            self.assertIsNone(guard.check(command, "allowed"))

    def test_encoded_powershell_is_decoded(self):
        encoded = base64.b64encode("git push".encode("utf-16-le")).decode()
        self.assertEqual(guard.check(f"pwsh -EncodedCommand {encoded}", "never")[0], "deny")
        harmless = base64.b64encode("git status".encode("utf-16-le")).decode()
        self.assertIsNone(guard.check(f"powershell -enc {harmless}", "never"))
        self.assertEqual(guard.check("pwsh -ec !!!", "never")[0], "deny")

    def test_reason_tells_claude_what_to_do(self):
        reason = guard.check("git push", "never")[1]
        self.assertIn("git_policy = never", reason)
        self.assertIn("Don't retry it in another form", reason)


class Protocol(unittest.TestCase):
    def call(self, payload, policy=None, raw=None):
        with tempfile.TemporaryDirectory() as tmp:
            if policy is not None:
                (Path(tmp) / ".claude").mkdir()
                (Path(tmp) / ".claude" / "workflow.config.json").write_text(json.dumps({"git_policy": policy}))
            code, out = run(GUARD, stdin=raw if raw is not None else json.dumps(payload),
                            env={"CLAUDE_PROJECT_DIR": tmp})
        self.assertEqual(code, 0, out)
        return json.loads(out)["hookSpecificOutput"] if out.strip() else None

    def test_deny_json_shape(self):
        out = self.call({"tool_name": "Bash", "tool_input": {"command": "git -c x.y=1 push"}})
        self.assertEqual(out["hookEventName"], "PreToolUse")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("permissionDecisionReason", out)

    def test_powershell_and_monitor_tools_are_checked(self):
        for tool in ("PowerShell", "Monitor"):
            out = self.call({"tool_name": tool, "tool_input": {"command": "git push"}})
            self.assertEqual(out["permissionDecision"], "deny", tool)

    def test_read_only_and_other_tools_print_nothing(self):
        self.assertIsNone(self.call({"tool_name": "Bash", "tool_input": {"command": "git status"}}))
        self.assertIsNone(self.call({"tool_name": "Read", "tool_input": {"file_path": "x"}}))

    def test_policy_comes_from_config(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "git push"}}
        self.assertEqual(self.call(payload, policy="ask")["permissionDecision"], "ask")
        self.assertIsNone(self.call(payload, policy="allowed"))
        self.assertEqual(self.call(payload, policy="sometimes")["permissionDecision"], "deny")
        self.assertEqual(self.call(payload)["permissionDecision"], "deny")  # no config at all

    def test_unreadable_input_fails_closed(self):
        self.assertEqual(self.call(None, raw="not json")["permissionDecision"], "deny")

    def test_manual_check_flag(self):
        code, out = run(GUARD, "--check", "git -C . push", "--policy", "never")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("DENY"), out)


if __name__ == "__main__":
    unittest.main()
