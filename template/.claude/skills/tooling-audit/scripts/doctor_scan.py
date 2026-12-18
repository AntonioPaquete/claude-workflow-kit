"""Read-only data collection for a tooling audit or a /doctor run (the built-in Claude Code health check). Prints; never writes a file.

Usage (from anywhere; `python3` where `python` is not on the PATH). Options go before or after the mode:
  python .claude/skills/tooling-audit/scripts/doctor_scan.py cfg
  python .claude/skills/tooling-audit/scripts/doctor_scan.py skills
  python .claude/skills/tooling-audit/scripts/doctor_scan.py transcripts [N] [--examples]   (N newest transcripts; default 50)
  python .claude/skills/tooling-audit/scripts/doctor_scan.py resident [N]                   (resident context from recorded attachments)
  python .claude/skills/tooling-audit/scripts/doctor_scan.py rules [N] [--since ISO]        (path-scoped rule loads against matching reads)
  python .claude/skills/tooling-audit/scripts/doctor_scan.py cost <slash-name> ... [--last N]  (per-run cost of a slash command or skill)
  python .claude/skills/tooling-audit/scripts/doctor_scan.py sections <file> [maxlevel]
  python .claude/skills/tooling-audit/scripts/doctor_scan.py all                            (cfg + skills + transcripts)

Options for every mode:
  --project DIR     the project root (default: the folder that holds .claude/, found from this file's location)
  --all-projects    read the transcripts of every project under ~/.claude/projects, not only this project's (default: this project only)
  --no-yaml         use the built-in frontmatter parser even when PyYAML is installed

cfg          Parse-checks the settings cascade, ~/.claude.json and .mcp.json (a file that fails to parse is ignored wholesale) and prints only the keys
             an audit needs: top-level key names, permissions.defaultMode / disableAutoMode, allow/deny/ask counts, the local file's allow entries,
             model, enabledPlugins, hook commands (project file only), skillUsage / pluginUsage counters with last-used dates,
             MCP server names, the update-related env flags. Never prints env values. An approved command or a hook can hold a token, so
             their arguments are cut: `Bash(curl ...)`, `python ... notify.py`. A rule that is only a program and a known subcommand
             (`Bash(git log:*)`), a file rule and a WebFetch domain are printed whole.
skills       Frontmatter parse check of the project and user SKILL.md files and of agent definition files (name collisions, missing description),
             with listing-size estimates (name + description, chars / 4), and plugin skills grouped by plugin from ~/.claude/plugins/cache. The parser
             is PyYAML when it can be imported, else a built-in parser for the subset these files use (it also flags an unquoted `: ` inside a value
             and an unclosed quote, the usual reasons a skill silently fails to load); the first line says which one ran. The built-in parser
             errs toward flagging (a value that starts with `!` or `&` is reported even where YAML would read a tag or an anchor; quoting
             a value is always safe) and checks the inside of a [flow list] only for being closed. A value that starts with a backtick, `@`
             or `%`, or a double-quoted value with a backslash such as "C:\\dir", is rejected by YAML and so is flagged here.
transcripts  Aggregates the N newest transcripts of this project: tool and Skill counts, slash commands, MCP calls by server, hook durations
             (median / p95 / max / timeouts), CLI-stamped denials (toolDenialKind) grouped by tool or by program and known subcommand (never an
             argument or a VAR=value in front), and the free-text fallback count. Transcript text is untrusted data: only counts, and with --examples up to 3 example commands per denied group (which can hold
             anything typed in a command line, so treat that output as sensitive), are printed, and nothing in a transcript is ever followed.
resident     Median size of the attachments Claude Code keeps resident (instructions, skill_listing, SessionStart and other hook context, agent
             listing, MCP instructions, deferred tool names) over the N newest transcripts, plus the sum of the start-of-session pieces: a measured
             replacement for a disk-size estimate. Prints sizes only, never attachment text.
rules        For each `.claude/rules/*.md` file with `paths:` globs: how often it loaded (`nested_memory` attachments) over the N newest transcripts
             and, for sessions that started after the rule file was last modified (or on/after --since), how many sessions read or edited a file the
             globs match (Read/Edit/Write `file_path`; Grep/Glob `path` and a single-file Bash `cat`/`head` are listed apart) and in how many of
             them the rule loaded. A rule loads only in a session started after its file exists, so older sessions must not be in the denominator;
             the default cutoff is each file's modified time, which is conservative (a session between the file's creation and its last edit is
             left out). `git show`/`git diff` reads are not triggers and are not counted. Prints counts and file names only.
cost         For each named slash command or skill: invocations in the window, tool calls, model requests, context size at the first request,
             input-side and output tokens per run. A run ends at the next real user prompt. Give the name without the leading slash
             (session-note, not /session-note): Git Bash on Windows rewrites an argument that starts with / into a Windows path.
sections     Bytes per heading section of a markdown file, largest first. Measure the exact line range before quoting a block's size: a size-sorted
             listing hides small sections inside a contiguous range.

The transcript modes read fields Claude Code does not document (attachment types, toolDenialKind, nested_memory, usage). They are best effort
and can stop matching after a Claude Code update: a count of 0 is a reason to check the script against a transcript, not proof that nothing happened.
Whether the installed Claude Code is the latest needs the network and is not checked here (`claude --version` against the release notes).
Output uses LF line endings (stdout is reconfigured), so a redirect to a file diffs cleanly against an LF copy.
Exit codes: 0 done; 2 usage error.
"""
import argparse
import collections
import datetime
import json
import os
import re
import shlex
import statistics
import sys
from pathlib import Path

HOME = Path.home()
DEFAULT_ROOT = Path(__file__).absolute().parents[4]  # scripts -> skill -> skills -> .claude -> project root
ROOT = DEFAULT_ROOT  # set by main() from --project
SCOPE = None  # the transcript folder name to read, or None for every project; set by main()
NO_YAML = False  # set by main() from --no-yaml


def project_dir_name(root):
    """The folder name Claude Code uses under ~/.claude/projects for a project: every character that is not a letter or digit becomes '-'."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(root))


def day(ms):
    try:
        return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return str(ms)


def load_json(p):
    try:
        raw = Path(p).read_bytes()
    except FileNotFoundError:
        return None, "absent"
    except Exception as e:
        return None, "unreadable: %s" % type(e).__name__
    try:
        return json.loads(raw.decode("utf-8-sig")), "ok (%d B)" % len(raw)
    except json.JSONDecodeError as e:
        return None, "PARSE ERROR line %d col %d: %s" % (e.lineno, e.colno, e.msg)


# ---- command text without its arguments: a command line, an approved rule or a hook can hold a token or a password ----

# Programs whose second word is a subcommand worth printing. For any other program the second word could be anything.
WITH_SUBCOMMAND = {"git", "gh", "glab", "npm", "npx", "pnpm", "yarn", "pip", "uv", "poetry", "conda", "cargo", "go", "dotnet", "mvn", "gradle", "make",
                   "docker", "podman", "kubectl", "helm", "terraform", "tofu", "pulumi", "aws", "az", "gcloud", "dbt",
                   "systemctl", "brew", "apt", "claude"}
ENV_PREFIX = re.compile(r"""^\s*[A-Za-z_]\w*=(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s"'\\])*(?:\s+|$)""", re.S)
SCRIPT_NAME = re.compile(r"[\w.-]+\.(?:py|sh|ps1|js|mjs|cjs|ts|rb|bat|cmd|exe)\b")
FILE_TOOLS = {"Read", "Edit", "Write", "Glob", "Grep", "NotebookEdit", "Skill"}


def command_shape(cmd):
    """The program a command runs, plus its subcommand when the program is known to have them: never another word of it."""
    while True:
        m = ENV_PREFIX.match(cmd)
        if not m:
            break
        cmd = cmd[m.end():]
    quoted = re.match(r"""\s*(?:"([^"]*[\\/][^"]*)"|'([^']*[\\/][^']*)')""", cmd)  # a quoted path may hold a space
    if quoted:
        cmd = re.split(r"[\\/]", quoted.group(1) or quoted.group(2))[-1] + cmd[quoted.end():]
    toks = cmd.split()
    prog = toks[0].replace("\\", "/").rsplit("/", 1)[-1] if toks else ""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.+-]{0,30}", prog):
        return "(command)"
    if prog == "git" and len(toks) >= 4 and toks[1] == "-C":
        toks = [prog] + toks[3:]
    second = toks[1] if len(toks) > 1 else ""
    return f"{prog} {second}" if prog in WITH_SUBCOMMAND and re.fullmatch(r"[a-z][a-z-]{0,20}", second) else prog


def rule_shape(rule):
    """A permission rule as the audit prints it: whole when it can't hold a secret, else the tool and the program."""
    m = re.fullmatch(r"([\w-]+)\((.*)\)", str(rule), re.S)
    if not m:
        return str(rule) if re.fullmatch(r"[\w*-]+", str(rule)) else "(unreadable rule)"
    tool, content = m.groups()
    if re.fullmatch(r"[:\s*]*", content) or tool in FILE_TOOLS or (tool == "WebFetch" and re.fullmatch(r"domain:[\w.*-]+", content)):
        return str(rule)
    if tool in ("Bash", "PowerShell", "Monitor"):
        bare = re.sub(r"(:\*|\s\*)$", "", content)
        shape = command_shape(bare)
        return str(rule) if shape == bare else "%s(%s ...)" % (tool, shape)
    return "%s(...)" % tool


def hook_shape(cmd):
    """The program a hook runs and the names of the scripts it names, without any other argument."""
    if not cmd.strip():
        return ""
    prog = command_shape(cmd)
    names = [n for n in dict.fromkeys(SCRIPT_NAME.findall(cmd)) if n != prog]
    return " ".join([prog, "..."] + names) if cmd.strip() != prog else prog


def cfg():
    files = [
        ("user settings", HOME / ".claude" / "settings.json"),
        ("project settings", ROOT / ".claude" / "settings.json"),
        ("local settings", ROOT / ".claude" / "settings.local.json"),
        ("claude.json", HOME / ".claude.json"),
        (".mcp.json", ROOT / ".mcp.json"),
        ("parent-dir local settings", ROOT.parent / ".claude" / "settings.local.json"),
    ]
    data = {}
    for lab, p in files:
        d, st = load_json(p)
        data[lab] = d
        print("[%s] %s" % (lab, st))
    print()
    for lab in ("user settings", "project settings", "local settings", "parent-dir local settings"):
        d = data[lab]
        if not isinstance(d, dict):
            continue
        perms = d.get("permissions") or {}
        print("== %s ==" % lab)
        print(" top-level keys:", sorted(d.keys()))
        print(" permissions.defaultMode:", perms.get("defaultMode"), "| disableAutoMode:", perms.get("disableAutoMode"),
              "| top-level disableAutoMode:", d.get("disableAutoMode"))
        print(" allow/deny/ask counts:", len(perms.get("allow") or []), len(perms.get("deny") or []), len(perms.get("ask") or []))
        if lab == "local settings":
            print(" local allow entries (arguments cut):", [rule_shape(r) for r in perms.get("allow") or []])
        print(" model:", d.get("model"), "| autoUpdatesChannel:", d.get("autoUpdatesChannel"), "| effortLevel:", d.get("effortLevel"))
        env = d.get("env")
        if isinstance(env, dict):
            print(" env key names:", sorted(env.keys()))
        if isinstance(d.get("enabledPlugins"), dict):
            print(" enabledPlugins:", d["enabledPlugins"])
        if isinstance(d.get("skillOverrides"), dict):
            print(" skillOverrides: %d entries" % len(d["skillOverrides"]))
        hooks = d.get("hooks")
        if isinstance(hooks, dict):
            for ev, lst in hooks.items():
                for ent in lst:
                    for h in ent.get("hooks", []):
                        cmd = h.get("command") or ""
                        shown = hook_shape(cmd) if lab == "project settings" else "(not shown)"
                        print(" hook %s matcher=%r type=%s timeout=%s cmd=%r" % (ev, ent.get("matcher"), h.get("type"), h.get("timeout"), shown))
        print(" disabledMcpjsonServers:", d.get("disabledMcpjsonServers"), "| enabledMcpjsonServers:", d.get("enabledMcpjsonServers"))
    cj = data["claude.json"]
    if isinstance(cj, dict):
        print()
        print("== ~/.claude.json ==")
        print(" installMethod:", cj.get("installMethod"), "| autoUpdates:", cj.get("autoUpdates"), "| numStartups:", cj.get("numStartups"))
        print(" top-level mcpServers:", sorted((cj.get("mcpServers") or {}).keys()))
        for key in ("skillUsage", "pluginUsage"):
            u = cj.get(key) or {}
            print(" %s (%d entries; usageCount is a lifetime total since install):" % (key, len(u)))
            for k, v in sorted(u.items(), key=lambda kv: -(kv[1].get("usageCount", 0) if isinstance(kv[1], dict) else 0)):
                if isinstance(v, dict):
                    print("   %-55s count=%s last=%s" % (k, v.get("usageCount"), day(v.get("lastUsedAt", 0))))
        for pk, pv in (cj.get("projects") or {}).items():
            if ROOT.name in pk and isinstance(pv, dict):
                print(" project entry:", pk)
                print("   mcpServers:", sorted((pv.get("mcpServers") or {}).keys()), "| disabledMcpServers:", pv.get("disabledMcpServers"),
                      "| enabledMcpjsonServers:", pv.get("enabledMcpjsonServers"), "| disabledMcpjsonServers:", pv.get("disabledMcpjsonServers"))
    mj = data[".mcp.json"]
    if isinstance(mj, dict):
        print(".mcp.json servers:", sorted((mj.get("mcpServers") or {}).keys()))
    print()
    for n in ("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "DISABLE_AUTOUPDATER", "DISABLE_UPDATES"):
        print("env", n, "set" if os.environ.get(n) else "unset")


# ---- frontmatter: PyYAML when it can be imported, else a built-in parser for the subset SKILL.md / rule / agent files use ----

def get_yaml():
    if NO_YAML:
        return None
    try:
        import yaml
        return yaml
    except Exception:
        return None


# the characters YAML allows after a backslash in a double-quoted value
YAML_ESCAPES = frozenset("0abtnvfre \"/_NLPxuU\t") | {chr(92)}


def _unquote(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        body = s[1:-1]
        if s[0] == "'":
            return body.replace("''", "'")
        return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), body)
    return s


def _scalar(s):
    s = s.strip()
    low = s.lower()
    if low in ("true", "false"):
        return low == "true"
    if low in ("null", "~", ""):
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


def _closing_quote(s):
    """Index of the quote that closes the quoted string starting at s[0], or -1."""
    q, i = s[0], 1
    while i < len(s):
        if q == "'" and s[i] == "'" and s[i + 1:i + 2] == "'":
            i += 2
            continue
        if q == '"' and s[i] == "\\":
            i += 2
            continue
        if s[i] == q:
            return i
        i += 1
    return -1


def _block_scalar(indicator, cont):
    nonblank = [c for c in cont if c.strip()]
    if not nonblank:
        return ""
    indent = min(len(c) - len(c.lstrip()) for c in nonblank)
    lines = [c[indent:].rstrip() if c.strip() else "" for c in cont]
    if indicator.startswith("|"):
        text = "\n".join(lines)
    else:  # folded: consecutive text lines join with a space, each blank line between them is one newline
        text, blanks, prev = "", 0, None
        for ln in lines:
            if not ln:
                blanks += 1 if prev is not None else 0
                continue
            if prev is not None:
                keep = blanks or ln[:1] in " \t" or prev[:1] in " \t"  # a more-indented line is not folded
                text += ("\n" * blanks if blanks else "\n") if keep else " "
            text += ln
            prev, blanks = ln, 0
    text = text.rstrip("\n")
    return text if "-" in indicator else text + "\n"


def _flow_list(inner):
    return [_scalar(_unquote(m)) for m in re.findall(r"""\s*("[^"]*"|'[^']*'|[^,]+?)\s*(?:,|$)""", inner) if m.strip()]


def _value(key, rest, cont):
    while cont and not cont[-1].strip():
        cont = cont[:-1]
    if rest.startswith("#"):  # `key: # comment` is an empty value
        rest = ""
    if re.fullmatch(r"[>|][+-]?\d*(\s+#.*)?", rest):
        return _block_scalar(rest.split()[0], cont)
    if any(c.startswith("\t") for c in cont):
        raise ValueError("%s: a tab is used for indentation" % key)
    if rest == "" and cont:
        first = next((c.strip() for c in cont if c.strip()), "")
        if first.startswith("- ") or first == "-":
            return [_scalar(_unquote(c.strip()[1:].strip())) for c in cont if c.strip().startswith("-")]
        if re.match(r"^[^\s:#][^:]*:(\s|$)", first):
            indent = min(len(c) - len(c.lstrip()) for c in cont if c.strip())
            return parse_subset("\n".join(c[indent:] for c in cont))
        return " ".join(c.strip() for c in cont if c.strip())
    if rest.startswith("["):
        if rest.endswith("]"):
            return _flow_list(rest[1:-1])
        raise ValueError("%s: a [ list is never closed, or has text after the ]" % key)
    if rest.startswith("{"):
        if rest.endswith("}"):
            return rest
        raise ValueError("%s: a { mapping is never closed, or has text after the }" % key)
    if rest[:1] in ("'", '"'):
        text, extra = rest, [c.strip() for c in cont if c.strip()]
        while _closing_quote(text) < 0:
            if not extra:
                raise ValueError("%s: a quoted value is never closed" % key)
            text += " " + extra.pop(0)
        end = _closing_quote(text)
        tail = text[end + 1:].strip()
        if tail and not tail.startswith("#"):
            raise ValueError("%s: text after the closing quote" % key)
        if text[0] == '"':
            for esc in re.finditer(r"\\(.)", text[1:end], re.S):  # pairwise, so an escaped backslash (\\) is consumed as one escape
                if esc.group(1) not in YAML_ESCAPES:
                    raise ValueError("%s: \\%s is not a YAML escape in a double-quoted value (a Windows path needs \\\\)" % (key, esc.group(1)))
        return _unquote(text[:end + 1])
    plain = re.sub(r"\s+#.*$", "", rest)
    if plain[:1] in tuple("]},@`%*!&|>") or plain in ("=", "<<") or re.match(r"^[-?:](\s|$)", plain):
        raise ValueError("%s: an unquoted value cannot start with %r (a YAML indicator; a description that begins with a backtick or @ "
                         "fails to load): quote the value" % (key, plain[:1]))
    if ": " in plain or plain.endswith(":"):
        raise ValueError("%s: an unquoted value contains ': ' (YAML reads it as a nested mapping; quote the value)" % key)
    if cont:
        plain = " ".join([plain] + [c.strip() for c in cont if c.strip()])
        return plain
    return _scalar(plain)


def parse_subset(block):
    """Top-level `key: value` pairs of a frontmatter block: plain, quoted, folded/literal block, flow-list, block-list and one-level
    nested values. Raises ValueError on the usual breakages. Not a YAML parser: anchors, tags and complex keys are out of scope."""
    lines = block.split("\n")
    d, i = {}, 0
    while i < len(lines):
        line = lines[i].rstrip("\r")
        if not line.strip() or line.startswith("#"):
            i += 1
            continue
        m = re.match(r"^([^\s#:\-][^:]*?|-[^\s:][^:]*?):(?:\s+(.*))?$", line)
        if not m:
            raise ValueError("line %d is not 'key: value': %r" % (i + 1, line[:60]))
        key, rest = m.group(1), (m.group(2) or "").strip()
        i += 1
        cont = []
        while i < len(lines) and (lines[i][:1] in (" ", "\t") or not lines[i].strip() or lines[i].startswith("- ") or lines[i].rstrip() == "-"):
            cont.append(lines[i].rstrip("\r"))
            i += 1
        d[key] = _value(key, rest, cont)
    return d


def frontmatter(path):
    """(mapping or None, status, size in characters). Status is 'ok' or NO-FRONTMATTER, UNTERMINATED, YAML-ERROR: ..., NOT-A-MAPPING."""
    txt = Path(path).read_bytes().decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    if not txt.startswith("---"):
        return None, "NO-FRONTMATTER", len(txt)
    parts = txt.split("\n---", 1)
    if len(parts) < 2:
        return None, "UNTERMINATED", len(txt)
    yaml = get_yaml()
    try:
        d = yaml.safe_load(parts[0][3:]) if yaml else parse_subset(parts[0][3:])
    except Exception as e:
        return None, "YAML-ERROR: %s" % str(e).replace("\n", " ")[:160], len(txt)
    if not isinstance(d, dict):
        return None, "NOT-A-MAPPING", len(txt)
    return d, "ok", len(txt)


def skills():
    yaml = get_yaml()
    print("frontmatter parser: %s" % ("PyYAML %s" % getattr(yaml, "__version__", "") if yaml else "built-in subset parser (PyYAML not used)"))

    def scan(label, files):
        print("== %s: %d SKILL.md files ==" % (label, len(files)))
        tot = 0.0
        bad = 0
        for p in files:
            d, st, size = frontmatter(p)
            if st != "ok":
                bad += 1
                print("  BAD %s -> %s" % (p.parent.name, st))
                continue
            nm, ds = str(d.get("name", "")), str(d.get("description", ""))
            est = (len(nm) + len(ds)) / 4.0
            tot += est
            extra = "".join(" %s=%s" % (k, str(d[k])[:40]) for k in ("model", "allowed-tools", "disable-model-invocation", "user-invocable") if k in d)
            print("  %-34s chars=%6d  desc=%4d  list~%4.0f tok%s" % (nm[:34], size, len(ds), est, extra))
        print("  total listing est. tokens: %.0f | broken: %d" % (tot, bad))

    scan("project skills", sorted((ROOT / ".claude" / "skills").glob("*/SKILL.md")))
    scan("user skills (~/.claude/skills)", sorted((HOME / ".claude" / "skills").glob("*/SKILL.md")))
    pc = HOME / ".claude" / "plugins" / "cache"
    groups = {}
    for p in (sorted(pc.rglob("SKILL.md")) if pc.exists() else []):
        key = "/".join(p.relative_to(pc).parts[:2])
        d, st, _ = frontmatter(p)
        est = (len(str(d.get("name", ""))) + len(str(d.get("description", "")))) / 4.0 if d else 0.0
        g = groups.setdefault(key, [0, 0.0, 0])
        g[0] += 1
        g[1] += est
        g[2] += 0 if st == "ok" else 1
    print("== plugin cache skills (the cache may hold several versions of a plugin) ==")
    for k, (n, est, bad) in sorted(groups.items()):
        print("  %-60s files=%3d listing~%5.0f tok  frontmatter-bad=%d" % (k, n, est, bad))
    print("== agent definition files ==")
    for label, base in (("project", ROOT / ".claude" / "agents"), ("user", HOME / ".claude" / "agents")):
        fs = sorted(base.rglob("*.md")) if base.exists() else []
        print("  %s: %d files" % (label, len(fs)))
        names = {}
        for p in fs:
            d, st, _ = frontmatter(p)
            if st == "ok" and "name" in d:
                names.setdefault((str(p.parent), str(d["name"])), []).append(p.name)
                if "description" not in d:
                    print("   missing description:", p.name)
            elif st not in ("ok", "NO-FRONTMATTER"):
                print("   frontmatter problem:", p.name, st)
        for k, v in names.items():
            if len(v) > 1:
                print("   COLLISION in", k[0], "name", k[1], v)


# ---- transcripts ----

def newest_transcripts(n):
    root = HOME / ".claude" / "projects"
    if not root.is_dir():
        print("no transcript folder: %s does not exist" % root)
        return []
    dirs = [d for d in root.iterdir() if d.is_dir() and (SCOPE is None or d.name == SCOPE)]
    if SCOPE is not None and not dirs:
        tail = project_dir_name(ROOT.name)
        near = sorted(d.name for d in root.iterdir() if d.is_dir() and d.name.endswith(tail))[:5]
        print("no transcript folder named %r under %s (Claude Code names it from the project path)." % (SCOPE, root))
        print("candidates ending in %r: %s. Use --project <root> to point at the right project, or --all-projects." % (tail, near or "none"))
        return []
    files = []
    for d in dirs:
        for f in d.glob("*.jsonl"):
            try:
                files.append((f.stat().st_mtime, f, d.name))
            except OSError:
                pass
    files.sort(reverse=True)
    return files[:n]


def command_key(name, inp):
    if name == "Bash":
        cmd = (inp.get("command") or "").strip()
        return "Bash: " + command_shape(cmd), cmd
    return name, (json.dumps(inp)[:120] if name.startswith("mcp__") else "")


def transcripts(n, examples=False):
    sel = newest_transcripts(n)
    slash_re = re.compile(r"<command-name>/?([^<\s]+)</command-name>")
    fallback_prefixes = ("The user doesn't want to proceed with this tool use", "Permission to use", "Permission for this")
    tools, skills_used, slash, mcp = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    hooks = collections.defaultdict(list)
    hook_types, hook_timeouts, hook_cmd = collections.Counter(), collections.Counter(), {}
    den_kind = collections.Counter()
    den_keys = collections.defaultdict(lambda: {"n": 0, "kinds": collections.Counter(), "ex": []})
    fallback = 0
    bash_total = 0
    ts_min = ts_max = None
    days = set()
    proj = collections.Counter()
    for _mt, fp, dirname in sel:
        proj[dirname] += 1
        pending = {}
        with open(fp, "rb") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                ts = o.get("timestamp")
                if isinstance(ts, str):
                    ts_min = ts if ts_min is None or ts < ts_min else ts_min
                    ts_max = ts if ts_max is None or ts > ts_max else ts_max
                    days.add(ts[:10])
                t = o.get("type")
                if t == "assistant":
                    c = (o.get("message") or {}).get("content")
                    if isinstance(c, list):
                        for it in c:
                            if isinstance(it, dict) and it.get("type") == "tool_use":
                                nm = it.get("name") or ""
                                inp = it.get("input") if isinstance(it.get("input"), dict) else {}
                                tools[nm] += 1
                                bash_total += 1 if nm == "Bash" else 0
                                if nm == "Skill":
                                    skills_used[str(inp.get("skill"))] += 1
                                if nm.startswith("mcp__"):
                                    parts = nm.split("__")
                                    mcp[parts[1] if len(parts) > 1 else nm] += 1
                                pending[it.get("id")] = (nm, inp)
                elif t == "user":
                    kind = o.get("toolDenialKind")
                    c = (o.get("message") or {}).get("content")
                    results = [it for it in c if isinstance(it, dict) and it.get("type") == "tool_result"] if isinstance(c, list) else []
                    if not results:
                        txt = c if isinstance(c, str) else " ".join(it.get("text", "") for it in c if isinstance(it, dict) and it.get("type") == "text") if isinstance(c, list) else ""
                        for m in slash_re.findall(txt or ""):
                            slash[m] += 1
                    if kind and kind not in ("interrupted", "cancelled"):
                        den_kind[kind] += 1
                        for r in results:
                            nm, inp = pending.get(r.get("tool_use_id"), ("?", {}))
                            k, ex = command_key(nm, inp)
                            e = den_keys[k]
                            e["n"] += 1
                            e["kinds"][kind] += 1
                            if ex and len(e["ex"]) < 3 and ex[:160] not in e["ex"]:
                                e["ex"].append(ex[:160])
                    elif not kind:
                        for r in results:
                            if r.get("is_error"):
                                cc = r.get("content")
                                txt = cc if isinstance(cc, str) else " ".join(x.get("text", "") for x in cc if isinstance(x, dict)) if isinstance(cc, list) else ""
                                nm, _inp = pending.get(r.get("tool_use_id"), ("?", {}))
                                if txt.startswith(fallback_prefixes) and not nm.startswith("mcp__"):
                                    fallback += 1
                elif t == "attachment":
                    a = o.get("attachment") or {}
                    ty = a.get("type") or ""
                    if ty.startswith("hook_"):
                        hook_types[ty] += 1
                        key = (a.get("hookEvent"), a.get("hookName"))
                        if ty == "hook_cancelled" and a.get("timedOut"):
                            hook_timeouts[key] += 1
                        dm = a.get("durationMs")
                        if isinstance(dm, (int, float)):
                            hooks[key].append(dm)
                        hook_cmd.setdefault(key, hook_shape(a.get("command") or ""))
    print("window: %d sessions, %s .. %s, %d distinct days; project dirs: %d" % (len(sel), (ts_min or "")[:10], (ts_max or "")[:10], len(days), len(proj)))
    print("sessions per project dir:", dict(proj.most_common(8)))
    print("total tool calls: %d (Bash %d)" % (sum(tools.values()), bash_total))
    print("top tools:", tools.most_common(12))
    print("Skill tool_use by skill:", skills_used.most_common(30))
    print("slash commands:", slash.most_common(30))
    print("MCP calls by server:", dict(mcp))
    print()
    print("hook attachment types:", dict(hook_types))
    for key, v in sorted(hooks.items(), key=lambda kv: -len(kv[1])):
        v2 = sorted(v)
        p95 = v2[int(0.95 * (len(v2) - 1))]
        print(" hook %s / %s: n=%d median=%.0fms p95=%.0fms max=%.0fms timeouts=%d cmd=%r" % (key[0], key[1], len(v2), statistics.median(v2), p95, v2[-1], hook_timeouts.get(key, 0), hook_cmd.get(key)))
    for key, cnt in hook_timeouts.items():
        if key not in hooks:
            print(" hook timeouts without durations", key, cnt)
    print()
    print("CLI-stamped denials (excl interrupted/cancelled): %d %s" % (sum(den_kind.values()), dict(den_kind)))
    print("free-text fallback denial count (unverified, non-MCP): %d" % fallback)
    for k, e in sorted(den_keys.items(), key=lambda kv: -kv[1]["n"])[:25]:
        print(" %3d  %-42s %s" % (e["n"], k, dict(e["kinds"])))
        if examples:
            for ex in e["ex"]:
                print("        ex:", ex.replace("\n", " ")[:160])
    if den_keys and not examples:
        print(" (example commands are not printed; add --examples to see up to 3 per group)")


def resident(n):
    sel = newest_transcripts(n)
    want = ("skill_listing", "instructions", "hook_additional_context", "agent_listing_delta", "mcp_instructions_delta", "deferred_tools_delta")
    start = ("instructions", "skill_listing", "hook_additional_context/SessionStart", "agent_listing_delta", "mcp_instructions_delta", "deferred_tools_delta")
    sizes = collections.defaultdict(list)
    for _mt, fp, _d in sel:
        with open(fp, "rb") as f:
            for line in f:
                if b'"type":"attachment"' not in line:
                    continue
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                a = o.get("attachment") if o.get("type") == "attachment" else None
                ty = (a or {}).get("type")
                if ty not in want:
                    continue
                key = "%s/%s" % (ty, a.get("hookEvent")) if ty == "hook_additional_context" else ty
                sizes[key].append(len(json.dumps(a, ensure_ascii=False)))
    print("resident context from the %d newest transcripts (chars = len(json.dumps(attachment)), JSON-escaped so slightly high; est. tokens = chars / 4)" % len(sel))
    print(" %-42s %5s %9s %9s %13s" % ("attachment", "n", "median", "max", "est. tok/item"))
    for key, v in sorted(sizes.items(), key=lambda kv: -statistics.median(kv[1]) * len(kv[1])):
        m = statistics.median(v)
        print(" %-42s %5d %9.0f %9d %13.0f" % (key, len(v), m, max(v), m / 4))
    found = [k for k in start if sizes.get(k)]
    tot = sum(statistics.median(sizes[k]) for k in found)
    print(" start-of-session pieces (%s): sum of medians %.0f chars, about %.1fk est. tokens" % (", ".join(found), tot, tot / 4000))
    print(" Per attachment, not per session: the listing and the SessionStart context are probably sent again after compaction or resume (inferred from counts, not read from the harness).")


def glob_re(g):
    """Translate a rule file's `paths:` glob (relative to the folder that holds .claude/) into a regex for the tail of a normalized path."""
    out, i = "", 0
    while i < len(g):
        if g.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif g.startswith("**", i):
            out += ".*"
            i += 2
        elif g[i] == "*":
            out += "[^/]*"
            i += 1
        elif g[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(g[i])
            i += 1
    return re.compile("(?:^|/)" + out + "$")


def _norm(p):
    return str(p).replace("\\", "/")


def _bash_cat_target(cmd):
    """The path of a plain `cat <file>` / `head ... <file>` command (best effort), else an empty string."""
    try:
        toks = shlex.split(cmd)
    except ValueError:
        return ""
    if len(toks) < 2 or toks[0] not in ("cat", "head") or any(t in ("|", "||", "&&", ";", ">", ">>", "<", "2>&1") for t in toks):
        return ""
    return _norm(toks[-1])


def _iso_utc(epoch):
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def rules(n, since=None):
    spec, cutoff = {}, {}
    print("rule files in %s:" % (ROOT / ".claude" / "rules"))
    for p in sorted((ROOT / ".claude" / "rules").rglob("*.md")):
        d, st, _ = frontmatter(p)
        pats = d.get("paths") if isinstance(d, dict) else None
        if isinstance(pats, str):
            pats = [pats]
        if not pats:
            print(" %s: no `paths:` (frontmatter %s), loads at launch or never, not measured" % (p.name, st))
            continue
        spec[p.name] = [glob_re(str(g)) for g in pats]
        cutoff[p.name] = since or _iso_utc(p.stat().st_mtime)
        print(" %s: %d path glob(s)" % (p.name, len(pats)))
    if not spec:
        print(" no rule file with `paths:` found, nothing to measure")
        return
    sel = newest_transcripts(n)
    res = {nm: {"loaded": set(), "rew": set(), "gg": set(), "bash": set()} for nm in spec}
    start = {}
    for _mt, fp, _d in sel:
        sid = str(fp)
        first = None
        with open(fp, "rb") as f:
            for line in f:
                att = b'"nested_memory"' in line
                tool = b'"tool_use"' in line
                if first is not None and not (att or tool):
                    continue
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if first is None and isinstance(o.get("timestamp"), str):
                    first = o["timestamp"]
                t = o.get("type")
                if t == "attachment" and att:
                    a = o.get("attachment") or {}
                    if a.get("type") != "nested_memory":
                        continue
                    pth = _norm(a.get("path") or a.get("displayPath") or "")
                    name = pth.rsplit("/", 1)[-1]
                    if "/.claude/rules/" in pth and name in res:
                        res[name]["loaded"].add(sid)
                elif t == "assistant" and tool:
                    c = (o.get("message") or {}).get("content")
                    for it in (c if isinstance(c, list) else []):
                        if not (isinstance(it, dict) and it.get("type") == "tool_use"):
                            continue
                        nm = it.get("name")
                        inp = it.get("input") if isinstance(it.get("input"), dict) else {}
                        if nm in ("Read", "Edit", "Write"):
                            kind, target = "rew", _norm(inp.get("file_path") or "")
                        elif nm in ("Grep", "Glob"):
                            kind, target = "gg", _norm(inp.get("path") or "").rstrip("/") + "/x"
                        elif nm == "Bash":
                            kind, target = "bash", _bash_cat_target(inp.get("command") or "")
                        else:
                            continue
                        if not target:
                            continue
                        for rn, regs in spec.items():
                            if any(r.search(target) for r in regs):
                                res[rn][kind].add(sid)
        start[sid] = first or ""
    print()
    print("rule loading over the %d newest transcripts (a rule loads only in a session started after its file exists; cutoff: %s)"
          % (len(sel), "--since " + since if since else "each rule file's modified time"))
    for rn in spec:
        r = res[rn]
        late = {s for s, t in start.items() if t >= cutoff[rn]}
        print(" %s: cutoff %s, %d sessions started on/after it; loaded in %d sessions (%d of them started before the cutoff)"
              % (rn, cutoff[rn], len(late), len(r["loaded"]), len(r["loaded"] - late)))
        for label, key in (("Read/Edit/Write of a matching file", "rew"),
                           ("Grep/Glob under a matching path (not a documented trigger)", "gg"),
                           ("Bash cat/head of one matching file (best effort)", "bash")):
            hit = r[key] & late
            print("    %-58s %3d sessions, rule loaded in %d" % (label, len(hit), len(hit & r["loaded"])))
        print("    loaded in a post-cutoff session with no counted touch: %d" % len((r["loaded"] & late) - r["rew"] - r["gg"] - r["bash"]))
    print(" Reads through `git show`/`git diff` are not triggers and are not counted. A small n is thin evidence. Counts attachments, not whether the rule changed behaviour.")


def cost(names, last=50):
    sel = newest_transcripts(last)
    slash_re = re.compile(r"<command-name>/?([^<\s]+)</command-name>")

    def text_of(c):
        if isinstance(c, str):
            return c
        if isinstance(c, list):
            return " ".join(it.get("text", "") for it in c if isinstance(it, dict) and it.get("type") == "text")
        return ""

    res = {t: [] for t in names}
    for _mt, fp, _d in sel:
        cur = None
        seen = set()
        with open(fp, "rb") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                t = o.get("type")
                if t == "user":
                    c = (o.get("message") or {}).get("content")
                    if isinstance(c, list) and any(isinstance(it, dict) and it.get("type") == "tool_result" for it in c):
                        continue
                    if o.get("isMeta"):
                        continue
                    if cur is not None:
                        res[cur["t"]].append(cur)
                        cur = None
                    for nm in slash_re.findall(text_of(c)):
                        if nm in res:
                            cur = {"t": nm, "calls": collections.Counter(), "msgs": 0, "cache_read": 0, "cache_create": 0, "inp": 0, "out": 0, "first": None}
                            seen = set()
                elif t == "assistant" and cur is not None:
                    msg = o.get("message") or {}
                    c = msg.get("content")
                    if isinstance(c, list):
                        for it in c:
                            if isinstance(it, dict) and it.get("type") == "tool_use":
                                cur["calls"][it.get("name")] += 1
                    mid = msg.get("id")
                    if mid and mid not in seen:
                        seen.add(mid)
                        u = msg.get("usage") or {}
                        cr, cc, ip = (u.get("cache_read_input_tokens") or 0), (u.get("cache_creation_input_tokens") or 0), (u.get("input_tokens") or 0)
                        cur["msgs"] += 1
                        cur["cache_read"] += cr
                        cur["cache_create"] += cc
                        cur["inp"] += ip
                        cur["out"] += u.get("output_tokens") or 0
                        if cur["first"] is None:
                            cur["first"] = cr + cc + ip
        if cur is not None:
            res[cur["t"]].append(cur)

    def pct(vals, q):
        v = sorted(vals)
        return v[int(q * (len(v) - 1))]

    for name, eps in res.items():
        print("== /%s: %d invocations in the %d newest transcripts ==" % (name, len(eps), len(sel)))
        if not eps:
            continue
        tc = [sum(e["calls"].values()) for e in eps]
        ms = [e["msgs"] for e in eps]
        tot = [e["cache_read"] + e["cache_create"] + e["inp"] for e in eps]
        ou = [e["out"] for e in eps]
        fc = [e["first"] or 0 for e in eps]
        print(" tool calls per run: median %d, p90 %d, max %d" % (statistics.median(tc), pct(tc, .9), max(tc)))
        print(" model requests per run: median %d, p90 %d" % (statistics.median(ms), pct(ms, .9)))
        print(" context size at first request (tokens): median %.0fk, p90 %.0fk" % (statistics.median(fc) / 1000, pct(fc, .9) / 1000))
        print(" total input-side tokens per run (all requests): median %.0fk, p90 %.0fk" % (statistics.median(tot) / 1000, pct(tot, .9) / 1000))
        print(" output tokens per run: median %.1fk, p90 %.1fk" % (statistics.median(ou) / 1000, pct(ou, .9) / 1000))
        agg = collections.Counter()
        for e in eps:
            agg.update(e["calls"])
        print(" calls by tool (sum over runs):", dict(agg.most_common(10)))


def sections(path, maxlevel):
    raw = Path(path).read_bytes()
    lines = raw.split(b"\n")
    heads = []
    incode = False
    off = 0
    for i, ln in enumerate(lines):
        s = ln.decode("utf-8", errors="replace")
        if s.lstrip().startswith("```"):
            incode = not incode
        m = re.match(r"^(#{1,%d})\s+(.*)$" % maxlevel, s)
        if m and not incode:
            heads.append((off, i + 1, len(m.group(1)), m.group(2).strip()))
        off += len(ln) + 1
    heads.append((len(raw), len(lines), 0, "<end>"))
    rows = [(heads[j + 1][0] - heads[j][0], heads[j][1], heads[j][2], heads[j][3]) for j in range(len(heads) - 1)]
    print("%s: %d bytes, %d headings (a section runs to the next heading of any level up to %d)" % (Path(path).name, len(raw), len(rows), maxlevel))
    for size, ln, lvl, title in sorted(rows, reverse=True)[:14]:
        print("  %6d B  L%-5d %s %s" % (size, ln, "#" * lvl, title[:90]))


def build_parser():
    # default=SUPPRESS: an option given before the mode name must not be overwritten by the sub-parser's own default
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", metavar="DIR", default=argparse.SUPPRESS, help="the project root (default: found from this file's location)")
    common.add_argument("--all-projects", action="store_true", default=argparse.SUPPRESS, help="read the transcripts of every project, not only this one")
    common.add_argument("--no-yaml", action="store_true", default=argparse.SUPPRESS, help="use the built-in frontmatter parser even when PyYAML is installed")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, parents=[common])
    sub = ap.add_subparsers(dest="mode", required=True, metavar="mode")
    sub.add_parser("cfg", parents=[common], help="settings cascade, MCP servers, hooks, usage counters")
    sub.add_parser("skills", parents=[common], help="skill and agent frontmatter, listing size")
    p = sub.add_parser("transcripts", parents=[common], help="tool, hook and denial statistics")
    p.add_argument("n", nargs="?", type=int, default=50)
    p.add_argument("--examples", action="store_true", help="print up to 3 example commands per denied group (may hold sensitive text)")
    p = sub.add_parser("resident", parents=[common], help="size of the context that is always loaded")
    p.add_argument("n", nargs="?", type=int, default=50)
    p = sub.add_parser("rules", parents=[common], help="path-scoped rule loading")
    p.add_argument("n", nargs="?", type=int, default=50)
    p.add_argument("--since", metavar="ISO", help="count only sessions that started on/after this UTC time (default: each rule file's modified time)")
    p = sub.add_parser("cost", parents=[common], help="per-run cost of a slash command or skill")
    p.add_argument("names", nargs="+", metavar="slash-name")
    p.add_argument("--last", type=int, default=50, metavar="N", help="transcripts to read (default 50)")
    p = sub.add_parser("sections", parents=[common], help="bytes per heading section")
    p.add_argument("file")
    p.add_argument("maxlevel", nargs="?", type=int, default=3)
    sub.add_parser("all", parents=[common], help="cfg + skills + transcripts")
    return ap


def main(argv=None):
    global ROOT, SCOPE, NO_YAML
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    args = build_parser().parse_args(argv)
    project = getattr(args, "project", None)
    ROOT = Path(project).absolute() if project else DEFAULT_ROOT
    SCOPE = None if getattr(args, "all_projects", False) else project_dir_name(ROOT)
    NO_YAML = getattr(args, "no_yaml", False)
    if args.mode == "cfg":
        cfg()
    elif args.mode == "skills":
        skills()
    elif args.mode == "transcripts":
        transcripts(args.n, args.examples)
    elif args.mode == "resident":
        resident(args.n)
    elif args.mode == "rules":
        rules(args.n, args.since)
    elif args.mode == "cost":
        cost([n.lstrip("/") for n in args.names], args.last)
    elif args.mode == "sections":
        sections(args.file, args.maxlevel)
    else:
        cfg()
        print()
        skills()
        print()
        transcripts(50)
    return 0


if __name__ == "__main__":
    sys.exit(main())
