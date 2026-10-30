#!/usr/bin/env python3
"""SessionStart hook: inject a short orientation block into the session context.

Reads .claude/workflow.config.json (keys and defaults in DEFAULTS), states the git guard's
policy, lists the headings of each configured guide and the newest session notes, and prints
one JSON object in the SessionStart hook format. It never fails the session: problems are reported inside the
injected text instead.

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
}

FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6}) \S")
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}")
GIT_POLICIES = ("never", "ask", "allowed")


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


def build(project, config_path):
    problems = []
    config = load_config(config_path, problems)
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
        depth, lines = render_headings(
            found, int(config["heading_depth"]), int(config["max_headings_per_guide"])
        )
        out += ["", f"--- {guide} (headings to level {depth}) ---", *lines]

    notes_dir = project / str(config["notes_dir"])
    if notes_dir.is_dir():
        names, folders = recent_notes(notes_dir, int(config["notes_recent"]))
        out += ["", f"=== {config['notes_dir']}/ newest {len(names)} (subfolders: {', '.join(folders) or 'none'}) ==="]
        out += names or ["(no dated notes yet)"]
    else:
        problems.append(f"notes folder not found: {config['notes_dir']}")

    if problems:
        out += ["", "=== Setup problems (fix .claude/workflow.config.json) ==="]
        out += [f"- {problem}" for problem in problems]
    return "\n".join(out)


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
