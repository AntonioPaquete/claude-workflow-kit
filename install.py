#!/usr/bin/env python3
"""Install the workflow kit into a project.

Dry-run by default: prints what would be created and writes nothing. With --apply it creates
the missing files. It never overwrites or deletes: a file that already exists and differs is
reported as a CONFLICT and left untouched.

The kit's version is recorded in .claude/workflow-kit-version on a fresh install. In a project that
already has a CLAUDE.md, that file is held back (HOLD): record the version by hand once the kit's
changes are merged, so a project never claims a version whose files it doesn't have.

  python install.py <target-dir> [--apply] [--crlf] [--no-seed] [--no-guides]
"""
import argparse
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
# kit folder -> destination inside the project; a folder missing from the kit is skipped
SOURCES = (
    ("template", "."),
    ("guide-skeletons", ".claude/guide-skeletons"),
    ("memory-seed", ".claude/memory-seed"),
)
SKIP_DIRS = {"__pycache__"}
VERSION_FILE = Path(".claude/workflow-kit-version")
SKIP_SUFFIXES = {".pyc"}


def normalize(data):
    return data.replace(b"\r\n", b"\n")


def plan(skip):
    entries, missing = [], []
    for folder, dest in SOURCES:
        if folder in skip:
            continue
        root = KIT / folder
        if not root.is_dir():
            missing.append(folder)
            continue
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            if path.is_file() and not (SKIP_DIRS & set(rel.parts)) and path.suffix not in SKIP_SUFFIXES:
                entries.append((path, Path(dest) / rel))
    return entries, missing


def classify(source, destination):
    if not destination.exists():
        return "CREATE"
    if not destination.is_file():
        return "CONFLICT"
    return "SAME" if normalize(destination.read_bytes()) == normalize(source.read_bytes()) else "CONFLICT"


def write(source, destination, crlf):
    data = source.read_bytes()
    if crlf and b"\0" not in data:
        data = normalize(data).replace(b"\n", b"\r\n")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with open(destination, "xb") as handle:  # "x" refuses to overwrite, even in a race
        handle.write(data)


def read_version(path):
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def placeholder_lines(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return sum("<<" in line for line in text.splitlines())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", help="project folder to install into (created with --apply if missing)")
    parser.add_argument("--apply", action="store_true", help="create the files (default: dry run, writes nothing)")
    parser.add_argument("--crlf", action="store_true", help="write text files with CRLF line endings")
    parser.add_argument("--no-seed", action="store_true", help="don't install memory-seed/")
    parser.add_argument("--no-guides", action="store_true", help="don't install guide-skeletons/")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if sys.version_info < (3, 9):
        print("Python 3.9 or newer is required")
        return 2
    target = Path(args.target).resolve()
    if target == KIT or KIT in target.parents:
        print(f"refusing: the target is inside the kit ({KIT})")
        return 2
    kit_inside = target in KIT.parents  # the opposite case: allowed, but the kit's own files would sit in the project

    skip = {name for name, flag in (("memory-seed", args.no_seed), ("guide-skeletons", args.no_guides)) if flag}
    entries, missing = plan(skip)
    rows = [(classify(source, target / rel), source, rel) for source, rel in entries]
    if (target / "CLAUDE.md").exists():
        rows = [("HOLD" if rel == VERSION_FILE and status == "CREATE" else status, source, rel)
                for status, source, rel in rows]
    kit_version = read_version(KIT / "template" / VERSION_FILE)
    project_version = read_version(target / VERSION_FILE)

    print(f"Kit:    {KIT}")
    print(f"Target: {target} ({'exists' if target.is_dir() else 'will be created'})")
    print(f"Mode:   {'APPLY' if args.apply else 'DRY RUN (writes nothing)'}")
    print(f"Version: kit {kit_version or 'unknown'}; project "
          + (project_version or ("not recorded" if (target / "CLAUDE.md").exists() else "none yet")) + "\n")
    for status, _, rel in rows:
        print(f"  {status:<9} {rel.as_posix()}")
    counts = {name: sum(status == name for status, _, _ in rows) for name in ("CREATE", "SAME", "CONFLICT", "HOLD")}
    print(f"\nSummary: {counts['CREATE']} to create, {counts['SAME']} already identical, {counts['CONFLICT']} conflict(s)"
          + (f", {counts['HOLD']} held back" if counts["HOLD"] else ""))
    for folder in missing:
        print(f"Not in the kit, skipped: {folder}/")
    if kit_inside:
        print(f"\nWARNING: the kit folder is inside the target ({KIT}). Its files, tests/ and scripts/leak_scan.py among them,"
              " would sit in your project and could be committed with it by accident. Keep the kit next to the project, not"
              " inside it, and run the installer from there.")

    conflicts = [(source, rel) for status, source, rel in rows if status == "CONFLICT"]
    if conflicts:
        print("\nLeft untouched (they exist and differ). Compare, then merge by hand:")
        for source, rel in conflicts:
            print(f'  diff -u "{target / rel}" "{source}"')
        if any(rel.as_posix() == ".claude/settings.json" for _, rel in conflicts):
            print("  settings.json: add the SessionStart and PreToolUse hooks and the permissions.deny entries from the kit's file to yours.")
        if any(rel.as_posix() == ".claude/workflow.config.json" for _, rel in conflicts):
            print("  workflow.config.json: add any keys yours lacks (git_policy, for one); keep your values.")
    if project_version and kit_version and project_version != kit_version:
        print(f"\nThe project records kit {project_version}. CHANGELOG.md lists what changed since; after merging,"
              f" put {kit_version} in {VERSION_FILE.as_posix()}.")
    if counts["HOLD"]:
        print(f"\n{VERSION_FILE.as_posix()} held back: this project existed before. After merging the kit's changes,"
              f" record the version by hand: put {kit_version} in that file.")

    if not args.apply:
        print(f"\nNothing written. Re-run with --apply to create the {counts['CREATE']} file(s) marked CREATE.")
        return 1 if conflicts else 0

    created = errors = 0
    for status, source, rel in rows:
        if status != "CREATE":
            continue
        try:
            write(source, target / rel, args.crlf)
            created += 1
        except OSError as exc:
            errors += 1
            print(f"  ERROR {rel.as_posix()}: {exc}")
    print(f"\nCreated {created} file(s)." + (f" {errors} error(s)." if errors else ""))

    left = {name: placeholder_lines(target / name) for name in ("CLAUDE.md", ".claude/workflow.config.json")}
    print("Placeholder lines still to fill: " + (", ".join(f"{name} {n}" for name, n in left.items() if n) or "none"))
    print(
        "\nNext:\n"
        "  1. Open the project in VS Code and start a Claude Code session there.\n"
        "  2. Run /project-bootstrap and answer its questions (if it isn't listed, run /reload-skills).\n"
        "  3. Restart the session when it finishes: the SessionStart hook runs at session start.\n"
        "The hooks need `python` (or `python3`) on PATH and, on Windows, Git Bash."
    )
    return 2 if errors else (1 if conflicts else 0)


if __name__ == "__main__":
    sys.exit(main())
