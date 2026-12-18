"""List the shell commands a Claude Code session really ran, for a session note's "who did what" line.

It lists every Bash/PowerShell/Monitor tool call that runs a state-changing git verb, or a command you asked it to watch
(--watch), plus each call's outcome (ran, denied or error), in the session and in the subagents it started. Read-only,
standard library only, writes nothing.

Usage (from the project root; `python3` where `python` is not on the PATH):
  python -B -I .claude/skills/session-note/scripts/transcript_calls.py <transcript.jsonl> --control "<text of a command you know you ran>"
  python -B -I .claude/skills/session-note/scripts/transcript_calls.py <transcript.jsonl> --control "..." --watch terraform,kubectl
  python -B -I .claude/skills/session-note/scripts/transcript_calls.py --selftest

Claude Code keeps each session as <session-id>.jsonl under ~/.claude/projects/<project-folder>/ (the newest file there is
usually the live session; after a compaction the summary may also name the path). Subagents have files of their own, under
<session-id>/subagents/ next to it: they are read too, and their lines carry the file's name.

--watch NAME[,NAME ...]   command names to list besides git (repeatable), for example the deploy or cloud CLI of the project.
                          Matched on the first word of a segment, case-insensitively, with a trailing .exe ignored.
--control TEXT            text of a command you know you ran. Not optional in practice: if it finds 0 commands, the list
                          below is not to be trusted, and the script exits 1.

Why a parser and not a grep: a raw grep of the .jsonl for a command name matches skill and CLAUDE.md text quoted inside
reminders and scripts (many lines, one real call), and a pattern such as `"command":"[^"]*name` misses every command that
begins with a quoted path. A zero from a check that was never run on a command you know you ran proves nothing.

What it does: reads each line as JSON and takes every Bash/PowerShell/Monitor tool_use once by its id (a transcript stores growing
copies of one assistant message). Per command it drops heredoc bodies (usually a script's text; a body fed to bash or sh
is read; a heredoc whose terminator never appears is not one), reads `bash -c '...'` payloads, then splits on &&, ||, ;, |, &,
$( , backticks and newlines, drops leading VAR=value assignments and words such as `time`, `do`, `then`, `if`, and keeps a
segment whose first word is a watched name or whose git verb changes state (push, pull, merge, commit, rebase, branch,
checkout, add, ...; `branch` and `tag` are kept even for `--list`, because a deny rule may refuse them and the outcome shows
whether the call ran). After a word that runs another command (`timeout 30`, `sudo -u x`, `xargs -n1`, `npx`, `uv run`, ...)
every later word is tried as the command. A call through a variable is found when the same command assigns that variable a value containing a
watched name as a whole word (CLI="/usr/local/bin/terraform"; "$CLI" plan): shell scripts often call a tool that way.

Quoted text is a trap both ways. Text the shell cannot run (a # comment, a single-quoted string, a double-quoted string
with a space and no $( or backtick) is masked first, so a handover block printed with echo '...' is not read as commands.
But a masking mistake must never hide a real call, so the unmasked text is classified too, and anything found ONLY there
is listed separately as "looks like quoted text": read those lines before writing "none".

Every command is also read by the project's git guard (.claude/hooks/git_guard.py), which knows more git forms (`eval`,
`python -c`, `pwsh -Command`, `git clone`, `git config x y`) and the `gh` commands that change something. What only the
guard finds is listed apart, so this list is never shorter than what the guard would stop. It errs toward listing: a
heredoc that writes "git push" into a file shows up there. Without the guard file the script says so and goes on.

Not seen: a call made inside the body of a script file the command runs, a variable set outside the command, a shell
function or alias wrapping the CLI, `curl` to an API, MCP tools, and a watched command inside `eval` or inline code. Read
each listed line: a segment can be a false hit (a bare `$A`, a sentence that begins with the watched name), and a
state-changing git verb that "ran" may have run against a stub or a scratch repo (dry runs do). The outcome "ran" only
means the tool result was not flagged as an error. A refusal by the permission layer or by the git guard shows as DENIED;
any other refusal (another hook's, for example) shows as ERROR with the first 100 characters of its message.

Exit codes: 0 listed; 1 --control found no command (do not trust the list) or --selftest failed; 2 usage or unreadable file.
"""
import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

SHELL_TOOLS = {"Bash", "PowerShell", "Monitor"}
STATE_GIT = {"push", "pull", "merge", "commit", "rebase", "branch", "checkout", "switch", "reset", "cherry-pick",
             "revert", "tag", "stash", "clean", "restore", "add", "rm", "mv", "am", "apply", "worktree", "update-ref"}
SHELLS = {"bash", "sh", "zsh", "dash", "source", "."}
WRAPPERS = {"time", "command", "env", "nohup", "exec", "sudo", "builtin",
            "do", "then", "else", "elif", "if", "while", "until", "!"}  # shell keywords that can precede a command
# These take options or words of their own before the command they run, so any later word may be the command.
RUNNERS = {"sudo", "doas", "env", "exec", "time", "timeout", "nice", "ionice", "stdbuf", "xargs", "watch", "setsid", "flock",
           "unbuffer", "caffeinate", "start", "start-process", "npx", "direnv", "devbox", "mise", "uv", "poetry", "pipenv", "conda"}
FIND_EXEC = {"-exec", "-execdir", "-ok", "-okdir"}
SEP = re.compile(r"&&|\|\||;|\||\$\(|`|\n|(?<![<>])&(?!>)")  # a lone & separates commands; 2>&1 and &> are redirections
ASSIGN = re.compile(r"""^[A-Za-z_][A-Za-z0-9_]*=(?:"[^"\n]*"|'[^'\n]*'|\S*)\s*""")
VAR_ASSIGN = re.compile(r"""(?:^|[\s;&|(])([A-Za-z_][A-Za-z0-9_]*)=("[^"\n]*"|'[^'\n]*'|\S*)""")
VAR_REF = re.compile(r"""^"?\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?"?$""")
HEREDOC = re.compile(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?")
BASH_C = re.compile(r"""\b(?:bash|sh|zsh|dash)(?:\.exe)?(?:\s+-[^\s;&|'"]+(?:\s+[A-Za-z][\w.]*)?)*?"""  # other options: -l, -euo pipefail
                    r"""\s+-[A-Za-z]*c\s+(?:'([^']*)'|"((?:\\.|[^"\\])*)")""")
QUOTED_PROGRAM = re.compile(r"""("[^"\n]*"|'[^'\n]*')(?=\s|$)""")
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


def core_tokens(text):
    """(words, runner): the words of a segment after leading VAR=value assignments and wrapper/keyword words, in any order,
    and whether a word that runs another command was among those dropped."""
    text, runner = text.strip(), False
    while True:
        m = ASSIGN.match(text)
        if m:
            text = text[m.end():]
            continue
        head = text.split(None, 1)
        if head and head[0] in WRAPPERS:
            runner = runner or head[0] in RUNNERS
            text = head[1] if len(head) > 1 else ""
            continue
        return text.split(), runner


def program(token):
    """The lower-case program name in a word: quotes, a closing bracket, an attached redirection and the folder are dropped."""
    return word(token).replace("\\", "/").rsplit("/", 1)[-1].lower()


def word(token):
    return re.split(r"[<>]", token.strip("'\""), maxsplit=1)[0].rstrip("'\")&;")


def first_word(text):
    toks, _ = core_tokens(text)
    return program(toks[0]) if toks else ""


def strip_heredocs(cmd):
    """Drop heredoc bodies; keep a body fed to bash or sh. A terminator that never appears means it was not a heredoc."""
    lines = cmd.split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        m = HEREDOC.search(line)
        if not m:
            continue
        term = m.group(1)
        end = next((j for j in range(i, len(lines)) if lines[j].strip() == term), None)
        if end is None:
            continue
        if first_word(line[:m.start()]) in SHELLS:
            out.extend(lines[i:end])
        i = end + 1
    return "\n".join(out)


def _skip_double(cmd, i):
    """Index just past the double-quoted string that opens at cmd[i] (stepping over $( ) and backticks), or -1."""
    n, j = len(cmd), i + 1
    while j < n:
        c = cmd[j]
        if c == "\\":
            j += 2
        elif c == '"':
            return j + 1
        elif c == "$" and cmd[j + 1:j + 2] == "(":
            j = _skip_paren(cmd, j + 2)
            if j < 0:
                return -1
        elif c == "`":
            k = cmd.find("`", j + 1)
            if k < 0:
                return -1
            j = k + 1
        else:
            j += 1
    return -1


def _skip_paren(cmd, j):
    """Index just past the ) that closes a $( opened before cmd[j], skipping quoted text, or -1."""
    n, depth = len(cmd), 1
    while j < n:
        c = cmd[j]
        if c == "\\":
            j += 2
        elif c == "'":
            k = cmd.find("'", j + 1)
            if k < 0:
                return -1
            j = k + 1
        elif c == '"':
            j = _skip_double(cmd, j)
            if j < 0:
                return -1
        else:
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    return j + 1
            j += 1
    return -1


def _mask_runnable(body):
    """Mask the body of a double-quoted string that holds $( ) or backticks: the literal text becomes underscores, and
    each $( ) or backtick part is masked as a command of its own (so a quoted pattern inside it is not read as a call)."""
    out, j, n = [], 0, len(body)
    while j < n:
        c = body[j]
        if c == "\\":
            out.append("_" * len(body[j:j + 2]))
            j += 2
        elif c == "$" and body[j + 1:j + 2] == "(":
            k = _skip_paren(body, j + 2)
            if k < 0:
                out.append(body[j:])
                break
            out.append("$(" + mask_quoted(body[j + 2:k - 1]) + ")")
            j = k
        elif c == "`":
            k = body.find("`", j + 1)
            if k < 0:
                out.append(body[j:])
                break
            out.append("`" + mask_quoted(body[j + 1:k]) + "`")
            j = k + 1
        else:
            out.append("_")
            j += 1
    return "".join(out)


def mask_quoted(cmd):
    """Same-length copy of cmd with the text the shell cannot run replaced by underscores: # comments, single-quoted
    strings, and double-quoted strings that contain a space. A double-quoted string that holds $( ) or backticks keeps
    those parts, each masked as a command of its own, and masks the literal text around them. A one-word quoted string
    stays (it may be the command, e.g. "$CLI"). A quote that never closes is left as plain text, so it can never hide the
    rest of the command. The same length lets a segment found in the masked text be shown from the original."""
    out, i, n = [], 0, len(cmd)
    while i < n:
        c = cmd[i]
        if c == "\\" and i + 1 < n:
            out.append(cmd[i:i + 2])
            i += 2
            continue
        if c == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|("):
            j = cmd.find("\n", i)
            j = n if j < 0 else j
            out.append("_" * (j - i))
            i = j
            continue
        if c in "'\"":
            if c == "'":
                k = cmd.find("'", i + 1)
                end = -1 if k < 0 else k + 1
            else:
                end = _skip_double(cmd, i)
            if end < 0:
                out.append(c)
                i += 1
                continue
            body = cmd[i + 1:end - 1]
            runnable = c == '"' and ("$(" in body or "`" in body)
            if runnable:
                out.append(c + _mask_runnable(body) + c)
            elif any(ch.isspace() for ch in body):
                out.append(c + "_" * len(body) + c)
            else:
                out.append(cmd[i:end])
            i = end
            continue
        out.append(c)
        i += 1
    return "".join(out)


def segments(cmd, depth=0, mask=True, tag=()):
    """Yield (text, original, key) for every command segment: classify `text`, show `original`. `key` is the segment's
    start position, so the masked and unmasked passes can be matched."""
    visible = strip_heredocs(cmd)
    text = mask_quoted(visible) if mask else visible
    if depth < 2:
        for m in BASH_C.finditer(visible):
            if text[m.start()] != visible[m.start()]:
                continue  # the whole `bash -c ...` is quoted text (a probe string, an echo): not a call
            yield from segments(m.group(1) if m.group(1) is not None else m.group(2), depth + 1, mask, tag + (m.start(),))
    pos = 0
    for m in list(SEP.finditer(text)) + [None]:
        a, b = pos, (m.start() if m else len(text))
        while a < b and text[a] in " \t\r({":
            a += 1
        while b > a and text[b - 1] in " \t\r":
            b -= 1
        if a < b:
            yield text[a:b], visible[a:b], tag + (a,)
        if m:
            pos = m.end()


def mentioned(text, watch):
    """The first watched name that appears in `text` as a whole word (case-insensitive), or None. A word is not
    preceded or followed by a letter or digit, so watching `aws` does not match `/usr/lib/laws`."""
    for w in watch:
        if re.search(r"(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z0-9])", text, re.I):
            return w
    return None


def cli_vars(cmd, watch):
    """{variable: watched name} for each variable the command itself assigns a value that contains a watched name
    (CLI="/usr/local/bin/terraform"). A directory that merely contains the name also matches: a false hit is read and
    dropped, a missed call is not."""
    found = {}
    for m in VAR_ASSIGN.finditer(cmd):
        w = mentioned(m.group(2), watch)
        if w:
            found[m.group(1)] = w
    return found


def classify(seg, variables=None, watch=()):
    """The kind of call a segment makes ("git-state:push", a watched name), or None."""
    toks, runner = core_tokens(seg)
    if not toks:
        return None
    starts = [0]
    if runner or program(toks[0]) in RUNNERS:
        starts = range(len(toks))
    elif program(toks[0]) == "find":
        starts = [i + 1 for i, t in enumerate(toks[:-1]) if t in FIND_EXEC]
    for i in starts:
        kind = classify_call(toks[i:], variables or {}, watch)
        if kind:
            return kind
    return None


def classify_call(toks, variables, watch):
    first = program(toks[0])
    stem = first[:-4] if first.endswith(".exe") else first
    if stem in watch:
        return stem
    ref = VAR_REF.match(toks[0])
    if ref and ref.group(1) in variables:
        return variables[ref.group(1)]
    if stem == "git":
        i = 1
        while i < len(toks) and toks[i].startswith("-"):
            i += 2 if toks[i] in GIT_OPTS_WITH_VALUE else 1
        if i < len(toks) and word(toks[i]) in STATE_GIT:
            return "git-state:" + word(toks[i])
    return None


def quoted_program(text, original):
    """`text` with a leading quoted path that holds a space ("C:/Program Files/Git/cmd/git.exe" push), which the mask hid,
    replaced by its last part. A quoted sentence has no slash and stays masked."""
    m = QUOTED_PROGRAM.match(original)
    path = m.group(1)[1:-1].replace("\\", "/") if m else ""
    if " " not in path or "/" not in path or " " in path.rsplit("/", 1)[-1]:
        return text
    return path.rsplit("/", 1)[-1] + text[m.end():]


def load_guard():
    """The project's git guard as a module, or None when the file isn't there or can't be loaded."""
    try:
        path = Path(__file__).resolve().parents[3] / "hooks" / "git_guard.py"
        sys.dont_write_bytecode = True  # this script writes nothing, not even a cache
        spec = importlib.util.spec_from_file_location("git_guard", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.scan("git status", module.Verdict())
        return module
    except Exception:
        return None


GUARD = load_guard()


def guard_findings(cmd):
    """What the git guard would stop in a command, as short snippets."""
    if GUARD is None:
        return []
    verdict = GUARD.Verdict()
    GUARD.scan(cmd, verdict)
    return list(dict.fromkeys(snippet for snippet, _ in verdict.changes))


def walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(c.get("text", "") for c in content if isinstance(c, dict))
    return ""


def outcome(res):
    if res is None:
        return "no result recorded"
    is_error, text = res
    low = text.lower()
    if "permission to use" in low and "denied" in low:
        return "DENIED by the permission layer"
    if is_error and "blocked by the project's git guard" in low:
        return "DENIED by the git guard"
    if is_error:
        return "ERROR: " + " ".join(text.split())[:100]
    return "ran (not flagged as an error)"


def scan(lines, control=None, watch=()):
    watch = tuple(w.lower() for w in watch)
    seen, results = {}, {}
    for n, raw in enumerate(lines, 1):
        raw = raw.strip()
        if not raw:
            continue
        try:
            rec = json.loads(raw)
        except ValueError:
            continue
        for d in walk(rec):
            kind = d.get("type")
            if kind == "tool_use" and d.get("name") in SHELL_TOOLS:
                if d.get("id") not in seen:
                    seen[d.get("id")] = (n, (d.get("input") or {}).get("command") or "")
            elif kind == "tool_result":
                results[d.get("tool_use_id")] = (bool(d.get("is_error")), text_of(d.get("content"))[:240])
    rep = {"commands": len(seen), "control": 0, "hits": [], "maybe_text": [], "guard": []}
    for tid, (n, cmd) in seen.items():
        if control and control in cmd:
            rep["control"] += 1
        out = outcome(results.get(tid))
        command, cmd = cmd, re.sub(r"\\\r?\n", "  ", cmd)  # a backslash at the end of a line continues it
        variables = cli_vars(cmd, watch)
        found = set()
        for text, original, key in segments(cmd):
            kind = classify(quoted_program(text, original), variables, watch)
            if kind:
                found.add((kind, key))
                rep["hits"].append((n, kind, original, out))
        # the unmasked pass: anything it finds that the masked pass did not is listed, never dropped
        for text, original, key in segments(cmd, mask=False):
            kind = classify(text, variables, watch)
            if kind and (kind, key) not in found:
                rep["maybe_text"].append((n, kind, original, out))
        if not found and "subprocess" in cmd and not any(h[0] == n for h in rep["maybe_text"]):
            w = mentioned(cmd, watch)
            if w:
                rep["hits"].append((n, f"subprocess+{w} (text mentions both: read it)", cmd, out))
        # the git guard's own reading: whatever it would stop and the passes above did not list
        kinds = {kind for kind, _ in found}
        for snippet in guard_findings(command):
            if classify(snippet, {}, watch) not in kinds:
                rep["guard"].append((n, "git guard", snippet, out))
    rep["hits"].sort(key=lambda h: h[0])
    rep["maybe_text"].sort(key=lambda h: h[0])
    return rep


def subagent_files(transcript):
    """The transcripts of the subagents a session started: <session-id>/subagents/*.jsonl next to <session-id>.jsonl."""
    return sorted((Path(transcript).with_suffix("") / "subagents").rglob("*.jsonl"))


def add_subagent(rep, sub, name):
    """Merge a subagent's report into the session's; each of its lines is named after its file."""
    rep["commands"] += sub["commands"]
    rep["control"] += sub["control"]
    for key in ("hits", "maybe_text", "guard"):
        rep[key] += [(f"{name} line {n}", *rest) for n, *rest in sub[key]]


def where(n):
    return f"line {n}" if isinstance(n, int) else n


def show(rep, label, control, watch, subagents=0):
    print(f"transcript: {label}")
    print(f"subagent transcripts read: {subagents}")
    print("listing: state-changing git verbs" + (f" and calls to {', '.join(watch)}" if watch else " (no --watch names given)"))
    print(f"shell commands (distinct tool calls): {rep['commands']}")
    if not control:
        print("NO --control GIVEN: a count of 0 below proves nothing until the method has found a command you know you ran.")
    elif rep["control"] == 0:
        print(f"CONTROL FOUND 0 COMMANDS containing {control!r}: do NOT trust the list below; fix the control or the parser first.")
    else:
        print(f"control {control!r}: found in {rep['control']} command(s)")
    by_kind = {}
    for _, kind, _, out in rep["hits"]:
        by_kind.setdefault(kind.split(":")[0], []).append(out.split(":")[0].split(" (")[0])
    print(f"matching segments: {len(rep['hits'])}")
    for kind, outs in sorted(by_kind.items()):
        print(f"  {kind}: {len(outs)} (" + ", ".join(f"{o}: {outs.count(o)}" for o in sorted(set(outs))) + ")")
    for n, kind, seg, out in rep["hits"]:
        print(f"- {where(n)}: {kind}: {' '.join(seg.split())[:110]!r} -> {out}")
    print(f"looks like quoted text or a comment (found only in the unmasked pass; READ these before writing 'none'): {len(rep['maybe_text'])}")
    for n, kind, seg, out in rep["maybe_text"]:
        print(f"- {where(n)}: {kind}: {' '.join(seg.split())[:110]!r} -> {out}")
    if GUARD is None:
        print("git guard not found in .claude/hooks: git and gh calls were read by this script's own parser only.")
    else:
        print(f"found only by the git guard (nested, quoted or less usual forms, and gh; READ these too before writing 'none'): {len(rep['guard'])}")
        for n, _, seg, out in rep["guard"]:
            print(f"- {where(n)}: {' '.join(seg.split())[:110]!r} -> {out}")
    print("Not seen: calls inside a script file's body, a shell function or alias, curl, MCP tools. Read each line: a hit can be text, and 'ran' can be a stub.")


def _use(i, cmd, name="Bash"):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name, "input": {"command": cmd}}]}}


def _res(i, text, err=False):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "is_error": err, "content": text}]}}


def selftest():
    recs = [
        _use("a", 'kubectl get pods -l "app = web" --context dev'), _res("a", "ok"),
        _use("b", 'cd "//x y" && kubectl version'), _res("b", "v1"),
        _use("c", "MSYS_NO_PATHCONV=1 kubectl logs web-0"), _res("c", "ok"),
        _use("d", 'echo "$(kubectl version)"'), _res("d", "v1"),
        _use("e", "python3 - <<'EOF'\nprint('kubectl delete pod x')\nkubectl delete pod x\nEOF"), _res("e", "ok"),
        _use("f", "bash <<'EOF'\nkubectl get nodes\nEOF"), _res("f", "ok"),
        _use("g", "git -C //x push origin main"), _res("g", "Permission to use Bash with command git push has been denied.", True),
        _use("h", "git -c core.pager=cat -C //x branch --list"), _res("h", "Permission to use Bash with command x has been denied.", True),
        _use("i", "git -C //x log -1 && git fetch origin"), _res("i", "ok"),
        _use("j", "bash -c 'kubectl version'"), _res("j", "v1"),
        _use("k", 'grep -n "kubectl get" file.md'), _res("k", "ok"),
        _use("l", "echo kubectl"), _res("l", "kubectl"),
        _use("m", "kubectl bad-verb", ), _res("m", "Error: unknown command", True),
        _use("n", "python3 -c \"import subprocess; subprocess.run(['kubectl', 'get', 'pods'])\""), _res("n", "ok"),
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "z", "name": "Edit", "input": {"command": "kubectl get pods"}}]}},
        _use("a", 'kubectl get pods -l "app = web" --context dev'),
        _use("p", "time git -C //x commit -m msg"), _res("p", "ok"),
        _use("q", 'for q in a b; do kubectl get pod "$q" --context dev; done'), _res("q", "ok"),
        _use("r", "if kubectl version; then echo ok; fi"), _res("r", "ok"),
        _use("s", 'export MSYS_NO_PATHCONV=1; CLI="/c/x/kubectl.exe"; "$CLI" get pods 2>&1 | head -3'), _res("s", "ok"),
        _use("t", 'EXE="/c/x/kubectl.exe"; for e in dev qa; do MSYS_NO_PATHCONV=1 "$EXE" get pods --context dev; done'), _res("t", "ok"),
        _use("u", 'P="/opt/tools/python3"; "$P" script.py'), _res("u", "ok"),
        _use("v", "CLI=kubectl; $CLI version"), _res("v", "ok"),
        _use("w", "echo 'cd \"x\"\ngit commit -m \"msg\"\ngit push\ngit status'"), _res("w", "ok"),
        _use("x", 'echo "it\'s done"; kubectl get pods'), _res("x", "ok"),
        _use("y", "# don't run kubectl delete pod x\nkubectl version"), _res("y", "ok"),
        _use("z2", 'echo "kubectl get pods is read-only"'), _res("z2", "ok"),
        _use("aa", 'echo "run: $(kubectl version)"'), _res("aa", "ok"),
        _use("bb", "echo it's; kubectl version"), _res("bb", "ok"),
        _use("cc", "cat > f.txt <<'EOF'\nit's text\nEOF\nkubectl version"), _res("cc", "ok"),
        _use("dd", "cat <<EOF\nkubectl version"), _res("dd", "ok"),
        _use("ee", 'printf "%s" "$(grep -o "col LIKE \'[^\']*\'" f.sql)"; CLI="/c/x/kubectl.exe"; "$CLI" version'), _res("ee", "ok"),
        _use("ff", "echo 'bash -c \"git push\"'"), _res("ff", "ok"),
        _use("gg", 'echo "n: $(grep -c \'see `git checkout <base> -- f`\' "$F")"'), _res("gg", "ok"),
        _use("hh", 'echo "a; git push $(date)"; kubectl version'), _res("hh", "ok"),
        _use("ii", 'echo "a $(grep -c \'x y\' "$F") b"; kubectl version'), _res("ii", "ok"),
    ]
    lines = [json.dumps(r) for r in recs]
    rep = scan(lines, control="MSYS_NO_PATHCONV", watch=("kubectl",))
    by_line, maybe = {}, {}
    for h in rep["hits"]:
        by_line.setdefault(h[0], []).append((h[1], h[3]))
    for h in rep["maybe_text"]:
        maybe.setdefault(h[0], []).append(h[1])
    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    # the transcript line number is the 1-based record position
    def kinds(i):
        return [k for k, _ in by_line.get(i, [])]

    check("plain call of a watched command found", kinds(1) == ["kubectl"])
    check("the listed segment shows the original text (the quoted argument), not the masked one",
          any('"app = web"' in h[2] for h in rep["hits"] if h[0] == 1))
    check("command starting with a quoted path found", kinds(3) == ["kubectl"])
    check("env prefix found", kinds(5) == ["kubectl"])
    check("$( ) wrapped call found", kinds(7) == ["kubectl"])
    check("heredoc body into python NOT flagged", kinds(9) == [] and 9 not in maybe)
    check("heredoc body into bash flagged", kinds(11) == ["kubectl"])
    check("git push flagged and denied", kinds(13) == ["git-state:push"] and "DENIED" in by_line[13][0][1])
    check("git branch --list flagged and denied", kinds(15) == ["git-state:branch"] and "DENIED" in by_line[15][0][1])
    check("git log and git fetch not flagged", kinds(17) == [])
    check("bash -c payload found", kinds(19) == ["kubectl"])
    check("grep text and echo text not flagged", kinds(21) == [] and kinds(23) == [])
    check("error outcome shown", kinds(25) == ["kubectl"] and by_line[25][0][1].startswith("ERROR"))
    check("subprocess + watched name flagged by text", kinds(27) and kinds(27)[0].startswith("subprocess+kubectl"))
    check("non-shell tool ignored", 29 not in by_line)
    check("a repeated tool_use id counts once", rep["commands"] == 34)
    check("wrapper word before git commit found", kinds(31) == ["git-state:commit"])
    check("call after `do` in a for loop found", kinds(33) == ["kubectl"])
    check("call after `if` found", kinds(35) == ["kubectl"])
    check('call through "$CLI" (variable holds kubectl.exe) found', kinds(37) == ["kubectl"])
    check('call through "$EXE" with an env prefix, inside a loop, found', kinds(39) == ["kubectl"])
    check("a variable that is NOT the CLI is not flagged", kinds(41) == [])
    check("unquoted $CLI found", kinds(43) == ["kubectl"])
    check("git commit/push inside a multi-line echo '...' is not a hit", kinds(45) == [])
    check("...but it is listed as looking like quoted text, not dropped", sorted(maybe.get(45, [])) == ["git-state:commit", "git-state:push"])
    check("an apostrophe inside a double-quoted string hides nothing", kinds(47) == ["kubectl"])
    check("a comment with an apostrophe hides nothing and is not read", kinds(49) == ["kubectl"])
    check("text in a double-quoted sentence is not a hit", kinds(51) == [])
    check("a double-quoted $( ) still runs", kinds(53) == ["kubectl"])
    check("a quote that never closes hides nothing", kinds(55) == ["kubectl"])
    check("an apostrophe in a heredoc body hides nothing after it", kinds(57) == ["kubectl"])
    check("a heredoc with no terminator is not skipped", kinds(59) == ["kubectl"])
    check("nested double quotes inside $( ) do not hide the call after them", kinds(61) == ["kubectl"])
    check("a `bash -c` that is itself quoted text is not a hit, but is listed", kinds(63) == [] and maybe.get(63) == ["git-state:push"])
    check("quoted text inside a $( ) inside a double-quoted string is not a hit, but is listed",
          kinds(65) == [] and maybe.get(65) == ["git-state:checkout"])
    check("literal `; git push` text in a double-quoted string is not a hit, the real call after it is", kinds(67) == ["kubectl"])
    check("a single-quoted pattern inside $( ) hides nothing after it", kinds(69) == ["kubectl"])
    check("control counted once per command (3 commands contain it)", rep["control"] == 3)

    # no --watch: only the state-changing git verbs are listed
    rep_git = scan(lines, watch=())
    check("with no --watch names, git verbs are still listed and nothing else is",
          rep_git["hits"] and all(h[1].startswith("git-state:") for h in rep_git["hits"]))
    # watch names: whole-word matching for a variable that holds the command, case and .exe ignored
    extra = [
        _use("a1", 'P="/usr/lib/laws"; "$P" x'), _res("a1", "ok"),
        _use("a2", 'A="/usr/local/bin/AWS.exe"; "$A" s3 ls'), _res("a2", "ok"),
        _use("a3", "AWS_PROFILE=dev aws s3 ls"), _res("a3", "ok"),
        _use("a4", "kubectl get pods"), _res("a4", "ok"),
        _use("a5", "git status && terraform plan"), _res("a5", "ok"),
        _use("a6", "(cd infra && git push)"), _res("a6", "ok"),
        _use("a7", "timeout 600 terraform apply"), _res("a7", "ok"),
    ]
    rep_w = scan([json.dumps(r) for r in extra], watch=("aws", "Terraform"))
    kw = {h[0]: h[1] for h in rep_w["hits"]}
    check("a variable holding a path that only ENDS in the watched letters is not the CLI", 1 not in kw)
    check("a variable holding AWS.exe (case and .exe ignored) is the CLI", kw.get(3) == "aws")
    check("a leading VAR=value does not hide the watched command", kw.get(5) == "aws")
    check("a command that is not watched is not listed", 7 not in kw)
    check("--watch names are lower-cased and every watched name is found", kw.get(9) == "terraform")
    check("the last word of a subshell is read without its bracket", kw.get(11) == "git-state:push")
    check("a watched command behind a wrapper with options is found", kw.get(13) == "terraform")
    bad = [n for n, ok in checks if not ok]
    print(f"selftest: {len(checks) - len(bad)}/{len(checks)} passed" + (f"; FAILED: {bad}" if bad else ""))
    return 0 if not bad else 1


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    ap = argparse.ArgumentParser(description="List the state-changing git calls and watched commands a Claude Code session ran. See the module docstring.")
    ap.add_argument("transcript", nargs="?", help="a session transcript (.jsonl)")
    ap.add_argument("--control", help="text of a command you know you ran")
    ap.add_argument("--watch", action="append", default=[], metavar="NAME[,NAME]", help="command names to list besides git (repeatable)")
    ap.add_argument("--selftest", action="store_true", help="run the built-in checks and exit")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.transcript:
        ap.error("a transcript path is required (or --selftest)")
    watch = tuple(dict.fromkeys(w.strip().lower() for item in args.watch for w in item.split(",") if w.strip()))
    try:
        with open(args.transcript, encoding="utf-8", errors="replace") as fh:
            rep = scan(fh, args.control, watch)
        subagents = subagent_files(args.transcript)
        for path in subagents:
            with open(path, encoding="utf-8", errors="replace") as fh:
                add_subagent(rep, scan(fh, args.control, watch), path.stem)
    except OSError as e:
        print(f"cannot read {e.filename or args.transcript}: {e}", file=sys.stderr)
        return 2
    show(rep, args.transcript, args.control, watch, len(subagents))
    return 1 if args.control and rep["control"] == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
