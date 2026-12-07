#!/usr/bin/env python3
"""SessionStart hook: inject a short orientation block into the session context.

Reads .claude/workflow.config.json (keys and defaults in DEFAULTS), states the git guard's
policy, lists the headings of each configured guide and the newest session notes, and prints
one JSON object in the SessionStart hook format. It never fails the session: problems are reported inside the
injected text instead.

Claude Code caps a hook's text at 10,000 characters and, past that, shows Claude only a
2,000-character preview. So the block stays within `max_output_chars` (default 9,000): when it
would not fit, headings drop to a shallower level, then fewer notes are listed, and the text says
so under "Setup problems".

Manual check:  python .claude/hooks/session_start.py --text [--project DIR] [--config FILE]
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

DEFAULTS = {
    "reminder": "Session start reminder: before substantive work, skim the guide headings below and open the relevant section, and check whether the session notes already cover the task in play.",
    "guides": [],
    "notes_dir": "Session Notes",
    "notes_recent": 12,
    "max_headings_per_guide": 60,
    "heading_depth": 3,
    "max_output_chars": 9000,
}

FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6}) \S")
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}")
GIT_POLICIES = ("never", "ask", "allowed")
MIN_NOTES = 3


def load_config(path, problems):
    config = dict(DEFAULTS)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError("top level must be an object")
        config.update(loaded)
    except FileNotFoundError:
        problems.append(f"config not found: {path} (using defaults)")
    except (OSError, ValueError) as exc:
        problems.append(f"config unreadable: {path}: {exc} (using defaults)")
    return config


def scan_headings(path):
    found, in_fence = [], False
    with path.open(encoding="utf-8", errors="replace") as handle:
        for number, line in enumerate(handle, 1):
            if FENCE.match(line):
                in_fence = not in_fence
                continue
            match = None if in_fence else HEADING.match(line)
            if match:
                found.append((number, len(match.group(1)), line.rstrip()))
    return found


def render_headings(found, depth, limit):
    """Keep the deepest heading level whose count fits the limit; truncate only at level 1."""
    shown = [h for h in found if h[1] <= depth]
    while len(shown) > limit and depth > 1:
        depth -= 1
        shown = [h for h in found if h[1] <= depth]
    lines = [f"{number}:{text}" for number, _, text in shown[:limit]]
    if len(shown) > limit:
        lines.append(f"... (+{len(shown) - limit} more headings; open the file)")
    return depth, lines


def recent_notes(notes_dir, count):
    notes = sorted(
        (p for p in notes_dir.rglob("*.md") if DATED.match(p.name)),
        key=lambda p: p.name,
        reverse=True,
    )
    names = [str(p.relative_to(notes_dir)).replace(os.sep, "/") for p in notes[:count]]
    folders = sorted(p.name for p in notes_dir.iterdir() if p.is_dir())
    return names, folders


def render(project, config, depth, notes_count, base_problems, notice=None):
    """One full orientation text at the given heading depth and note count."""
    problems = list(base_problems)
    out = [str(config["reminder"])]

    guard = project / ".claude" / "hooks" / "git_guard.py"
    policy = str(config.get("git_policy", "never")).strip().lower()
    if guard.is_file():
        out.append(f"Git guard: on, git_policy = {policy}")
        if policy not in GIT_POLICIES:
            problems.append(f"git_policy must be one of {', '.join(GIT_POLICIES)}; the guard treats {policy!r} as never")
    elif "git_policy" in config:
        problems.append("git_policy is set but .claude/hooks/git_guard.py is missing, so nothing enforces it")

    guides = config["guides"]
    if not isinstance(guides, list):
        problems.append("config 'guides' must be a list of file paths")
        guides = []
    for guide in guides:
        path = project / str(guide)
        if not path.is_file():
            problems.append(f"guide not found: {guide}")
            continue
        try:
            found = scan_headings(path)
        except OSError as exc:
            problems.append(f"guide unreadable: {guide}: {exc}")
            continue
        shown_depth, lines = render_headings(found, depth, int(config["max_headings_per_guide"]))
        out += ["", f"--- {guide} (headings to level {shown_depth}) ---", *lines]

    notes_dir = project / str(config["notes_dir"])
    if notes_dir.is_dir():
        names, folders = recent_notes(notes_dir, notes_count)
        out += ["", f"=== {config['notes_dir']}/ newest {len(names)} (subfolders: {', '.join(folders) or 'none'}) ==="]
        out += names or ["(no dated notes yet)"]
    else:
        problems.append(f"notes folder not found: {config['notes_dir']}")

    if notice:
        problems.append(notice)
    if problems:
        out += ["", "=== Setup problems (fix .claude/workflow.config.json) ==="]
        out += [f"- {problem}" for problem in problems]
    return "\n".join(out)


def output_cap(config, problems):
    try:
        return int(config["max_output_chars"])
    except (TypeError, ValueError):
        problems.append(f"max_output_chars must be a whole number; using {DEFAULTS['max_output_chars']}")
        return DEFAULTS["max_output_chars"]


def build(project, config_path):
    base = []
    config = load_config(config_path, base)
    depth, notes = int(config["heading_depth"]), int(config["notes_recent"])
    cap = output_cap(config, base)
    text = render(project, config, depth, notes, base)
    if cap <= 0 or len(text) <= cap:
        return text

    # Over the cap: first show shallower headings, then fewer notes. The notes come last in the text,
    # so cutting the end would hide exactly the part a session most needs.
    steps = [(d, notes) for d in range(depth - 1, 0, -1)]
    count = notes
    while count > MIN_NOTES:
        count = max(MIN_NOTES, count // 2)
        steps.append((1, count))
    for step_depth, step_notes in steps:
        notice = (f"output was over max_output_chars ({cap}), so headings were trimmed to level {step_depth} "
                  f"and {step_notes} notes are listed; list fewer guides or shorter headings to see more.")
        trimmed = render(project, config, step_depth, step_notes, base, notice)
        if len(trimmed) <= cap:
            return trimmed

    notice = f"output was over max_output_chars ({cap}) even at level 1 headings and {MIN_NOTES} notes, so it was cut; list fewer guides."
    last = render(project, config, 1, MIN_NOTES, base, notice)
    marker = "\n... (cut at max_output_chars)"
    return last[: max(cap - len(marker), 0)] + marker


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", help="project root (default: $CLAUDE_PROJECT_DIR, else the current directory)")
    parser.add_argument("--config", help="config file (default: <project>/.claude/workflow.config.json)")
    parser.add_argument("--text", action="store_true", help="print the injected text instead of the JSON wrapper")
    args = parser.parse_args()

    project = Path(args.project or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    config_path = Path(args.config) if args.config else project / ".claude" / "workflow.config.json"
    try:
        text = build(project, config_path)
    except Exception as exc:
        text = f"Session start hook failed: {exc!r}"

    if args.text:
        sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    else:
        payload = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
        sys.stdout.write(json.dumps(payload) + "\n")


if __name__ == "__main__":
    main()
