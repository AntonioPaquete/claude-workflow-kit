#!/usr/bin/env python3
"""PreToolUse hook: catch state-changing git and `gh` commands that permission rules can't see.

Permission rules match command text, so `git -c k=v push`, `git --no-pager commit`, `sh -c "git push"`
or `/usr/bin/git push` slip past `Bash(git push *)`. This hook reads the tool call, finds every git
and gh invocation in the command (inside && ; | chains, subshells, $(...), sh -c / pwsh -Command
strings, eval, xargs, env and other wrappers, and interpreter one-liners such as python -c) and
classifies each one. The policy is `git_policy` in .claude/workflow.config.json:

  never    (default) deny anything that changes state, and tell Claude why
  ask      force a permission prompt for anything that changes state, even in auto mode
  allowed  do nothing

Read-only forms (log, diff, status, branch --list, stash list, config --get, gh pr view, gh run list,
...) pass through to the normal permission flow. Anything the guard can't classify, including git and
gh aliases, counts as a change: it fails closed. A missing or unreadable config means `never`.

Output: nothing (exit 0) when there is no objection; otherwise one PreToolUse JSON decision.

Manual check:  python .claude/hooks/git_guard.py --check "git -c x=y push" [--policy never]
"""
import argparse
import base64
import json
import os
import re
import shlex
import sys
from pathlib import Path

POLICIES = ("never", "ask", "allowed")
SHELL_TOOLS = {"Bash", "PowerShell", "Monitor"}

# Subcommands that never change repository state, refs, config, the index or the working tree.
# `merge-tree` is a conflict preview: the legacy form writes nothing, and `--write-tree` only adds unreachable objects.
READ_ONLY = {
    "annotate", "blame", "cat-file", "check-attr", "check-ignore", "check-mailmap", "check-ref-format",
    "cherry", "column", "count-objects", "describe", "diff", "diff-files", "diff-index", "diff-tree",
    "for-each-ref", "get-tar-commit-id", "grep", "help", "log", "ls-files", "ls-remote", "ls-tree",
    "merge-base", "merge-tree", "name-rev", "range-diff", "rev-list", "rev-parse", "shortlog", "show", "show-branch",
    "show-ref", "status", "var", "verify-commit", "verify-tag", "version", "whatchanged",
}
# Well-known subcommands that change state (used only to word the reason; unknown ones are blocked too).
KNOWN_WRITES = {"add", "am", "checkout", "cherry-pick", "clean", "clone", "commit", "gc", "init", "merge",
                "mv", "prune", "pull", "push", "rebase", "repack", "replace", "reset", "restore", "revert",
                "rm", "switch", "update-index", "update-ref", "write-tree", "commit-tree", "filter-branch"}
# Global options that take a value (as `-C path`, `-Cpath` or `--git-dir=path`).
GLOBAL_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                     "--super-prefix", "--attr-source", "--list-cmds"}
GLOBAL_FLAGS = {"--no-pager", "-P", "-p", "--paginate", "--bare", "--no-replace-objects",
                "--literal-pathspecs", "--glob-pathspecs", "--noglob-pathspecs", "--icase-pathspecs",
                "--no-optional-locks", "--no-advice", "--no-lazy-fetch"}
GLOBAL_INFO = {"--version", "-v", "--help", "-h", "--html-path", "--man-path", "--info-path", "--exec-path"}
# `-c key=value` is allowed only for these keys; anything else could define an alias or run a program.
SAFE_CONFIG = ("color.", "column.", "core.quotepath", "i18n.", "log.", "advice.")

# `gh <group> <action>`: the actions that only read. Every other action, group, alias or extension counts as a change.
# `gh auth token` is left out on purpose: it prints the login token.
GH_READS = {
    "pr": {"view", "list", "diff", "status", "checks"},
    "issue": {"view", "list", "status"},
    "repo": {"view", "list"},
    "release": {"view", "list", "verify", "verify-asset"},
    "run": {"view", "list", "watch"},
    "workflow": {"view", "list"},
    "gist": {"view", "list"},
    "label": {"list"},
    "cache": {"list"},
    "secret": {"list"},
    "variable": {"get", "list"},
    "ruleset": {"view", "list", "check"},
    "project": {"view", "list", "field-list", "item-list"},
    "org": {"list"},
    "ssh-key": {"list"},
    "gpg-key": {"list"},
    "codespace": {"view", "list"},
    "extension": {"list", "search"},
    "alias": {"list"},
    "config": {"get", "list"},
    "auth": {"status"},
}
GH_READ_COMMANDS = {"search", "status", "browse", "help", "version", "completion", "licenses"}  # no action word, or any action reads

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "pwsh", "powershell", "cmd"}
EVALS = {"eval", "iex", "invoke-expression"}
INTERPRETERS = {"python", "python3", "py", "node", "perl", "ruby", "php", "deno", "bun"}
CODE_FLAGS = {"-c", "-e", "-E", "-r", "--eval", "eval"}
# A segment that starts with one of these (or with VAR=value) can run a program further along:
# `env X=1 git push`, `timeout 30 git push`, `xargs -n1 git add`, `then git commit`, `$out = git ...`.
WRAPPERS = {"env", "sudo", "doas", "command", "builtin", "exec", "nohup", "time", "timeout", "nice",
            "stdbuf", "xargs", "watch", "setsid", "flock", "ionice", "noglob", "unbuffer", "chronic",
            "caffeinate", "if", "then", "else", "elif", "while", "until", "do", "!", "start-process",
            "saps", "start", "npx", "direnv", "devbox", "mise", "uv", "poetry", "pipenv", "conda", "run"}
FIND_EXEC = {"-exec", "-execdir", "-ok", "-okdir"}
GH_CODE_HINT = re.compile(r"""(?<![\w.-])gh(?:\.exe)?\b["']?[\s,]+["']?([a-z][a-z-]*)(?:["']?[\s,]+["']?([a-z][a-z-]*))?""", re.I)
CODE_HINT = re.compile(r"""(?<![\w.-])git(?:\.exe)?\b["']?[\s,]*["']?((?:-C["',\s]+\S+?["',\s]+)?)([A-Za-z][\w-]*)""", re.I)


class Verdict:
    def __init__(self):
        self.changes = []  # (snippet, why)

    def flag(self, snippet, why):
        if (snippet, why) not in self.changes:
            self.changes.append((snippet, why))


def base(token):
    return re.split(r"[\\/]", token.strip("'\"{}"))[-1].lower()


def is_program(token, names):
    name = base(token)
    return name in names or (name.endswith(".exe") and name[:-4] in names)


# ---------- git subcommands with both read and write forms ----------

def split_short(arg):
    """'-dr' -> {'-d', '-r'}; long options and plain words come back unchanged."""
    if arg.startswith("-") and not arg.startswith("--") and len(arg) > 2:
        return {"-" + ch for ch in arg[1:]}
    return {arg.split("=", 1)[0]}


def options_and_words(args, takes_value=()):
    opts, words, skip = set(), [], False
    for i, arg in enumerate(args):
        if skip:
            skip = False
            continue
        if arg == "--":
            words += args[i + 1:]
            break
        if arg.startswith("-") and arg != "-":
            opts |= split_short(arg)
            if arg in takes_value and i + 1 < len(args) and not args[i + 1].startswith("-"):
                skip = True
        else:
            words.append(arg)
    return opts, words


def branch_reads(args):
    writes = {"-d", "-D", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy", "-f", "--force", "-u",
              "--set-upstream-to", "--unset-upstream", "--edit-description", "-t", "--track",
              "--no-track", "--create-reflog", "--recurse-submodules"}
    opts, words = options_and_words(args, {"--contains", "--no-contains", "--merged", "--no-merged",
                                           "--points-at", "--format", "--sort"})
    if opts & writes:
        return False
    return not words or bool(opts & {"-l", "--list"})


def tag_reads(args):
    writes = {"-a", "--annotate", "-s", "--sign", "-u", "--local-user", "-f", "--force", "-d", "--delete",
              "-m", "--message", "-F", "--file", "-e", "--edit", "--create-reflog", "--cleanup"}
    opts, words = options_and_words(args, {"--contains", "--no-contains", "--merged", "--no-merged",
                                           "--points-at", "--format", "--sort"})
    if opts & writes:
        return False
    return not words or bool(opts & {"-l", "--list", "-v", "--verify"})


def config_reads(args):
    scope = {"--global", "--system", "--local", "--worktree", "--show-origin", "--show-scope", "-z",
             "--null", "--name-only", "--bool", "--int", "--bool-or-int", "--path", "--expiry-date",
             "--includes", "--no-includes", "--fixed-value"}
    reads = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--get-color", "--get-colorbool",
             "-l", "--list"}
    writes = {"--add", "--unset", "--unset-all", "--replace-all", "--rename-section", "--remove-section",
              "-e", "--edit"}
    opts, words = options_and_words(args, {"-f", "--file", "--blob", "--type", "--default", "--url"})
    if opts & writes:
        return False
    if words and words[0] in ("list", "get"):
        return True
    if words and words[0] in ("set", "unset", "rename-section", "remove-section", "edit"):
        return False
    if opts & reads:
        return True
    return len(words) == 1 and not (opts - scope - {"-f", "--file", "--blob", "--type", "--default"})


def first_word(args):
    for arg in args:
        if not arg.startswith("-"):
            return arg
    return None


def mixed(sub, args):
    """True if this form only reads; None if `sub` isn't a mixed subcommand."""
    if sub == "branch":
        return branch_reads(args)
    if sub == "tag":
        return tag_reads(args)
    if sub == "config":
        return config_reads(args)
    if sub == "stash":
        return bool(args) and args[0] in ("list", "show")
    if sub == "worktree":
        return first_word(args) == "list"
    if sub == "submodule":
        word = first_word(args)
        return word is None or word in ("status", "summary")
    if sub == "remote":
        word = first_word(args)
        return word is None or word in ("show", "get-url")
    if sub == "reflog":
        word = first_word(args)
        return word not in ("expire", "delete")
    if sub == "notes":
        opts, words = options_and_words(args, {"--ref"})
        return not words or words[0] in ("list", "show", "get-ref")
    if sub == "symbolic-ref":
        opts, words = options_and_words(args)
        return not (opts & {"-d", "--delete", "-m"}) and len(words) <= 1
    if sub == "fetch":
        return not any(":" in a and not a.startswith("-") for a in args) and "--update-head-ok" not in args
    if sub == "apply":
        return bool(set(args) & {"--check", "--stat", "--numstat", "--summary"}) and "--apply" not in args
    if sub == "bisect":
        return first_word(args) in ("log", "view", "visualize")
    if sub == "sparse-checkout":
        return first_word(args) == "list"
    if sub == "fsck":
        return "--lost-found" not in args
    return None


def classify_git(tokens, verdict):
    """tokens[0] is the git program. Flags the invocation if it may change state."""
    shown = " ".join(tokens[:6])
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        name = tok.split("=", 1)[0]
        if tok in GLOBAL_INFO and "=" not in tok:
            return
        if name in GLOBAL_WITH_VALUE or (tok.startswith(("-C", "-c")) and len(tok) > 2 and not tok.startswith("--")):
            if "=" in tok and tok.startswith("--"):
                value, step = tok.split("=", 1)[1], 1
            elif tok in GLOBAL_WITH_VALUE:
                value, step = (tokens[i + 1] if i + 1 < len(tokens) else ""), 2
            else:
                value, step = tok[2:], 1
            if name == "--config-env":
                verdict.flag(shown, "`--config-env` can set any git option")
                return
            if tok.startswith("-c") and not tok.startswith("--"):
                key = value.split("=", 1)[0].lower()
                if not key.startswith(SAFE_CONFIG):
                    verdict.flag(shown, f"`-c {key}` isn't on the guard's safe list (it could define an alias or run a program)")
                    return
            i += step
            continue
        if name == "--exec-path":
            verdict.flag(shown, "`--exec-path=` changes which programs git runs")
            return
        if tok in GLOBAL_FLAGS:
            i += 1
            continue
        if tok.startswith("-"):
            verdict.flag(shown, f"unknown git option `{tok}` before the subcommand")
            return
        break
    if i >= len(tokens):
        return
    sub, args = tokens[i].lower(), tokens[i + 1:]
    if sub in READ_ONLY:
        if any(a.startswith("--output") for a in args):
            verdict.flag(shown, "`--output` writes a file")
        return
    reads = mixed(sub, args)
    if reads:
        return
    if reads is None and sub in KNOWN_WRITES:
        verdict.flag(shown, f"`git {sub}` changes state")
    elif reads is None:
        verdict.flag(shown, f"`git {sub}` isn't a subcommand the guard knows to be read-only (an alias?)")
    else:
        verdict.flag(shown, f"this form of `git {sub}` changes state")


def gh_reads(group, action):
    """True if `gh <group> <action>` only reads. A bare group prints its help; `ls` is gh's alias of `list`."""
    if group in GH_READ_COMMANDS:
        return True
    return group in GH_READS and (action is None or ("list" if action == "ls" else action) in GH_READS[group])


def gh_api_reads(args):
    """`gh api` is a GET unless a method or a field says otherwise. Short options may be joined: -XPOST, -ftitle=x, -iXDELETE."""
    method = "GET"
    for i, arg in enumerate(args):
        if arg.split("=", 1)[0] in ("--field", "--raw-field", "--input"):
            return False
        if arg.split("=", 1)[0] == "--method":
            method = arg.split("=", 1)[1] if "=" in arg else "".join(args[i + 1:i + 2])
        short = re.match(r"-i*([fFX])=?(.*)", arg)
        if short and short.group(1) in "fF":
            return False
        if short:
            method = short.group(2) or "".join(args[i + 1:i + 2])
    return method.upper() == "GET"


def classify_gh(tokens, verdict):
    shown = " ".join(tokens[:6])
    _, words = options_and_words(tokens[1:], {"-R", "--repo"})
    if not words:
        return
    if tokens[-1] == "--help" and not any(t.startswith("-") for t in tokens[1:-1]):
        return  # with another option before it, --help could be that option's value
    if words[0] == "api":
        if not gh_api_reads(tokens[1:]):
            verdict.flag(shown, "`gh api` with a non-GET method or fields can change a repository")
        return
    action = words[1] if len(words) > 1 else None
    if gh_reads(words[0], action):
        return
    if words[0] in GH_READS:
        verdict.flag(shown, f"`gh {words[0]} {action}` isn't a form the guard knows to be read-only")
    else:
        verdict.flag(shown, f"`gh {words[0]}` isn't a command the guard knows to be read-only (an alias or extension?)")


# ---------- finding invocations in a command line ----------

def tokenize(text):
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def segments(tokens):
    """Split a token list at shell separators; drop redirections and their targets."""
    current, out, i = [], [], 0
    while i < len(tokens):
        tok = tokens[i]
        if tok and set(tok) <= set("();<>|&{}"):
            if set(tok) <= set("<>&") and ("<" in tok or ">" in tok):
                if current and current[-1].isdigit():
                    current.pop()
                i += 2
                continue
            out.append(current)
            current = []
        else:
            current.append(tok)
        i += 1
    out.append(current)
    return [s for s in out if s]


def scan_code(code, verdict):
    """Heuristic for code strings the guard can't parse as shell (python -c, node -e, ...)."""
    for match in CODE_HINT.finditer(code):
        sub = match.group(2).lower()
        if sub not in READ_ONLY:
            verdict.flag(f"git {sub}", "a git subcommand that isn't read-only, inside inline code")
    for match in GH_CODE_HINT.finditer(code):
        group, action = match.group(1).lower(), (match.group(2) or "").lower()
        if group == "api" or (group in GH_READS and not gh_reads(group, action)):
            verdict.flag(f"gh {group} {action}".strip(), "`gh` inside inline code, in a form the guard can't tell is read-only")


def decode_powershell(value):
    try:
        text = base64.b64decode(value, validate=True).decode("utf-16-le")
    except (ValueError, UnicodeDecodeError):
        return None
    return text or None


def command_positions(seg):
    """Indexes in a segment where a program name can sit."""
    first = seg[0]
    chain = base(first) in WRAPPERS or re.match(r"^[A-Za-z_]\w*=", first) or first.startswith("$")
    if chain:
        return range(len(seg))
    return [0] + [k + 1 for k, tok in enumerate(seg[:-1]) if tok in FIND_EXEC]


def scan_shell(seg, j, verdict, depth):
    """seg[j] is a shell. Scan the command string it was given."""
    name, rest = base(seg[j]), seg[j + 1:]
    if name.startswith(("pwsh", "powershell", "cmd")):
        for k, arg in enumerate(rest):
            flag = arg.lower()
            if name.startswith(("pwsh", "powershell")) and (flag == "-ec" or (len(flag) > 1 and "-encodedcommand".startswith(flag))):
                decoded = decode_powershell(rest[k + 1]) if k + 1 < len(rest) else None
                if decoded is None:
                    verdict.flag(" ".join(seg[j:j + 3]), "an encoded PowerShell command the guard can't decode")
                else:
                    scan(decoded, verdict, depth + 1)
        # PowerShell and cmd take the rest of the line as the command. The leading "command" makes the
        # scan treat every word as a possible program, so flags before -Command or /c don't hide it.
        scan("command " + " ".join(rest), verdict, depth + 1)
        return
    for k, arg in enumerate(rest):
        if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", arg) and k + 1 < len(rest):
            scan(rest[k + 1], verdict, depth + 1)
            return


def scan(text, verdict, depth=0):
    if depth > 6:
        verdict.flag(text[:60], "commands nested too deeply to check")
        return
    flat = text.replace("\r", "\n").replace("\n", " ; ").replace("`", " ; ")
    try:
        tokens = tokenize(flat)
    except ValueError:
        scan_code(text, verdict)
        return
    for seg in segments(tokens):
        for tok in seg:
            if any(marker in tok for marker in ("$(", "<(", ">(")):
                inner = tok
                for marker in ("$(", "<(", ">(", ")"):
                    inner = inner.replace(marker, " ; ")
                scan(inner, verdict, depth + 1)
        for j in command_positions(seg):
            tok = seg[j]
            low = base(tok)
            if is_program(tok, {"git"}):
                classify_git(seg[j:], verdict)
            elif is_program(tok, {"gh"}):
                classify_gh(seg[j:], verdict)
            elif is_program(tok, SHELLS):
                scan_shell(seg, j, verdict, depth)
            elif low in EVALS and j + 1 < len(seg):
                scan(" ".join(seg[j + 1:]), verdict, depth + 1)
            elif is_program(tok, INTERPRETERS):
                rest = seg[j + 1:]
                for k, arg in enumerate(rest[:-1]):
                    if arg in CODE_FLAGS:
                        scan_code(rest[k + 1], verdict)


def check(command, policy):
    """Return None (no objection) or a (decision, reason) pair."""
    if policy == "allowed" or not command.strip():
        return None
    verdict = Verdict()
    scan(command, verdict)
    if not verdict.changes:
        return None
    snippet, why = verdict.changes[0]
    more = f" (and {len(verdict.changes) - 1} more)" if len(verdict.changes) > 1 else ""
    if policy == "ask":
        return "ask", f"Git guard (git_policy = ask): `{snippet}`: {why}{more}."
    return "deny", (
        f"Blocked by the project's git guard (git_policy = never): `{snippet}`: {why}{more}. "
        "Don't retry it in another form. Give the user the exact command as text, say what it will and "
        "will not do, and let them run it. Read-only forms (log, diff, status, branch --list, stash list, "
        "config --get) are fine."
    )


def load_policy(project):
    try:
        data = json.loads((project / ".claude" / "workflow.config.json").read_text(encoding="utf-8"))
        value = str(data.get("git_policy", "never")).strip().lower() if isinstance(data, dict) else "never"
    except (OSError, ValueError):
        return "never"
    return value if value in POLICIES else "never"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", metavar="COMMAND", help="classify this command instead of reading a tool call")
    parser.add_argument("--policy", choices=POLICIES, help="policy for --check (default: the project's)")
    parser.add_argument("--project", help="project root (default: $CLAUDE_PROJECT_DIR, else the tool call's cwd)")
    args = parser.parse_args()

    if args.check is not None:
        project = Path(args.project or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
        result = check(args.check, args.policy or load_policy(project))
        print("no objection" if result is None else f"{result[0].upper()}: {result[1]}")
        return 0

    try:
        call = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
        tool = call.get("tool_name", "")
        command = (call.get("tool_input") or {}).get("command")
    except (ValueError, AttributeError):
        call, tool, command = {}, "Bash", None
        result = ("deny", "The git guard couldn't read this tool call, so it can't tell whether the command is safe.")
    else:
        if tool not in SHELL_TOOLS or not isinstance(command, str):
            return 0
        project = Path(args.project or os.environ.get("CLAUDE_PROJECT_DIR") or call.get("cwd") or os.getcwd())
        result = check(command, load_policy(project))
    if result is None:
        return 0
    payload = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                      "permissionDecision": result[0],
                                      "permissionDecisionReason": result[1]}}
    sys.stdout.write(json.dumps(payload) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
