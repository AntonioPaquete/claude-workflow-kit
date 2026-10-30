#!/usr/bin/env python3
"""Install the workflow kit into a project.

Dry-run by default: prints what would be created and writes nothing. With --apply it creates
the missing files. It never overwrites or deletes: a file that already exists and differs is
reported as a CONFLICT and left untouched.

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

    skip = {name for name, flag in (("memory-seed", args.no_seed), ("guide-skeletons", args.no_guides)) if flag}
    entries, missing = plan(skip)
    rows = [(classify(source, target / rel), source, rel) for source, rel in entries]

    print(f"Kit:    {KIT}")
    print(f"Target: {target} ({'exists' if target.is_dir() else 'will be created'})")
    print(f"Mode:   {'APPLY' if args.apply else 'DRY RUN (writes nothing)'}\n")
    for status, _, rel in rows:
        print(f"  {status:<9} {rel.as_posix()}")
    counts = {name: sum(status == name for status, _, _ in rows) for name in ("CREATE", "SAME", "CONFLICT")}
    print(f"\nSummary: {counts['CREATE']} to create, {counts['SAME']} already identical, {counts['CONFLICT']} conflict(s)")
    for folder in missing:
        print(f"Not in the kit, skipped: {folder}/")

    conflicts = [(source, rel) for status, source, rel in rows if status == "CONFLICT"]
    if conflicts:
        print("\nLeft untouched (they exist and differ). Compare, then merge by hand:")
        for source, rel in conflicts:
            print(f'  diff -u "{target / rel}" "{source}"')
        if any(rel.as_posix() == ".claude/settings.json" for _, rel in conflicts):
            print("  settings.json: add the SessionStart hook and the permissions.deny entries from the kit's file to yours.")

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
    print("Placeholder lines still to fill: " + ", ".join(f"{name} {n}" for name, n in left.items() if n))
    print(
        "\nNext:\n"
        "  1. Open the project in VS Code and start a Claude Code session there.\n"
        "  2. Run /project-bootstrap and answer its questions.\n"
        "  3. Restart the session when it finishes: the SessionStart hook runs at session start.\n"
        "The hook needs `python` (or `python3`) on PATH."
    )
    return 2 if errors else (1 if conflicts else 0)


if __name__ == "__main__":
    sys.exit(main())
