"""Mechanical checks for the tooling-audit skill. Read-only: prints, never writes a file.

Usage (run from anywhere):
  python lint_memory.py lint [--project DIR] [--memory-dir DIR] [--notes-dir DIR]
  python lint_memory.py manifest [--project DIR]

lint      Memory checks: frontmatter fields, a `description:` over 1,500 B, MEMORY.md pointers and
          over-long index lines, `[[links]]` that resolve to nothing, session-note citations
          (a `<notes_dir>/<path>.md` path, or a bare date-prefixed `filename.md` in backticks)
          whose target exists nowhere under the notes folder, a MEMORY.md longer than Claude Code
          loads at session start (the first 200 lines or 25 KB), and control bytes (such as a stray
          BEL from a typed backslash-a) in a memory file or a note.
          An archive index is a memory file whose name has both "index" and "archive" (for example
          `reference_memory_index_archive.md`): it holds index lines for finished entries that were
          moved out of MEMORY.md to keep it short, and every file it lists counts as indexed.
          Prints findings; always exits 0.
manifest  path<TAB>bytes<TAB>sha256[:12] for CLAUDE.md, the configured guides, the settings and
          config files, and every text file under .claude/skills, .claude/hooks and .claude/rules.
          Store the output in the baseline memory and compare it with the next run's output.
          Output always uses LF, so a stored copy compares equal on Windows too.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

INDEX_LINE_MAX = 300
INDEX_MAX_LINES = 200  # Claude Code loads only the first 200 lines or 25 KB of MEMORY.md at session start
INDEX_MAX_BYTES = 25_000
DESCRIPTION_MAX = 1500
TEXT_SUFFIXES = {".md", ".py", ".json", ".yml", ".yaml", ".txt", ".sh", ".ps1", ".sql", ".toml"}
TYPES = {"user", "feedback", "project", "reference"}
CODE_SPAN = re.compile(r"`[^`]*`")
LINK = re.compile(r"\[\[([^\]]+)\]\]")
INDEX_LINE = re.compile(r"^- \[[^\]]*\]\(([^)]+)\)")
NOTE_BARE = re.compile(r"`(\d{4}-\d{2}-\d{2}-[A-Za-z0-9._-]+\.md)`")
ARCHIVE_NAME = re.compile(r"index.*archive|archive.*index")
CONTROL_BYTES = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")  # everything below 0x20 except tab, LF and CR, and DEL


def read(path):
    return path.read_text(encoding="utf-8", errors="replace")


def frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for end in range(1, len(lines)):
        if lines[end].strip() == "---":
            found = {}
            for line in lines[1:end]:
                match = re.match(r"^\s*([A-Za-z_]+):\s*(.*)$", line)
                if match:
                    found.setdefault(match.group(1), match.group(2).strip().strip('"'))
            return found
    return None


def is_archive(name):
    return bool(ARCHIVE_NAME.search(Path(name).stem.lower().replace("_", "-")))


def index_entries(text):
    """(line number, target file) for every index line in a MEMORY.md-style text."""
    entries = []
    for number, line in enumerate(text.splitlines(), 1):
        match = INDEX_LINE.match(line)
        if match:
            entries.append((number, match.group(1)))
    return entries


def load_config(project):
    try:
        data = json.loads(read(project / ".claude" / "workflow.config.json"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def memory_dir_for(project):
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(project))
    return Path.home() / ".claude" / "projects" / slug / "memory"


def lint(memory, notes_dir):
    index_path = memory / "MEMORY.md"
    files = sorted(p for p in memory.glob("*.md") if p.name != "MEMORY.md")
    stems = {p.stem for p in files}
    names, problems = set(), []

    for path in files:
        fm = frontmatter(read(path))
        if fm is None:
            problems.append(f"{path.name}: no frontmatter")
            continue
        for key in ("name", "description", "type"):
            if not fm.get(key):
                problems.append(f"{path.name}: frontmatter has no `{key}`")
        size = len(fm.get("description", "").encode())
        if size > DESCRIPTION_MAX:
            problems.append(f"{path.name}: description is {size:,} B (over {DESCRIPTION_MAX:,}); a dated update log may have grown there")
        if fm.get("type") and fm["type"] not in TYPES:
            problems.append(f"{path.name}: type `{fm['type']}` is not one of {sorted(TYPES)}")
        names.add(fm.get("name", ""))
    print(f"memory files: {len(files)}")

    sources = files + ([index_path] if index_path.exists() else [])
    folded = {s.replace("-", "_") for s in stems | names}
    dangling = []
    for path in sources:
        for target in LINK.findall(CODE_SPAN.sub("", read(path))):
            if target not in names and target not in stems and target.replace("-", "_") not in folded:
                dangling.append(f"{path.name}: [[{target}]]")
    print(f"dangling [[links]]: {len(dangling)}")
    problems += [f"dangling link {d}" for d in dangling]

    notes = sorted(notes_dir.rglob("*.md")) if notes_dir.is_dir() else []
    if notes_dir.is_dir():
        basenames = {p.name for p in notes}
        note_path = re.compile(
            re.escape(notes_dir.name) + r"/((?:[^/\s`)\]]+/)*\d{4}-\d{2}-\d{2}-[^\s`)\]]+\.md)"
        )
        resolved = missing = 0
        for path in sources:
            text = read(path)
            for target in set(note_path.findall(text)) | set(NOTE_BARE.findall(text)):
                if target.rsplit("/", 1)[-1] in basenames:
                    resolved += 1
                else:
                    missing += 1
                    problems.append(f"{path.name}: dangling session-note citation `{target}`")
        print(f"session-note citations resolved: {resolved}; dangling: {missing}")
    else:
        print(f"session-note citations: skipped (folder not found at {notes_dir})")

    scanned = bad = 0
    for path in sources + notes:
        data = path.read_bytes()
        scanned += 1
        hits = list(CONTROL_BYTES.finditer(data))
        if hits:
            bad += 1
            first = hits[0]
            problems.append(f"{path.name}: {len(hits)} control byte(s), first 0x{data[first.start()]:02x} at byte "
                            f"{first.start()} ({data[max(0, first.start() - 20):first.end() + 10]!r})")
    print(f"control bytes: {scanned} file(s) scanned, {bad} with a finding")

    if index_path.exists():
        raw = index_path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        seen, indexed, long_lines = set(), set(), []
        for number, line in enumerate(text.splitlines(), 1):
            match = INDEX_LINE.match(line)
            if not match:
                if line.strip() and not line.startswith("#"):
                    problems.append(f"MEMORY.md L{number}: not an index line (`- [Title](file.md) - hook`)")
                continue
            target = match.group(1)
            if not (memory / target).exists():
                problems.append(f"MEMORY.md L{number}: points to missing file {target}")
            if target in seen and not is_archive(target):  # an archive may be indexed twice, as a recall trigger
                problems.append(f"MEMORY.md L{number}: {target} is indexed twice")
            seen.add(target)
            indexed.add(Path(target).stem)
            length = len(line.encode("utf-8"))
            if length > INDEX_LINE_MAX:
                long_lines.append((length, number))

        archived = set()
        archives = [p for p in files if is_archive(p.name)]
        for archive in archives:
            for number, target in index_entries(read(archive)):
                if not (memory / target).exists():
                    problems.append(f"{archive.name} L{number}: points to missing file {target}")
                archived.add(Path(target).stem)
        for stem in sorted(stems - indexed - archived):
            problems.append(f"{stem}.md is not in MEMORY.md" + (" or an archive index" if archives else ""))

        line_count = len(text.splitlines())
        print(f"MEMORY.md: {len(raw):,} B, {line_count} lines, {len(indexed)} entries, "
              f"{len(long_lines)} line(s) over {INDEX_LINE_MAX} B; {len(archived)} entries in {len(archives)} archive index file(s)")
        if long_lines:
            longest = ", ".join(f"L{n} ({length} B)" for length, n in sorted(long_lines, reverse=True)[:5])
            problems.append(f"MEMORY.md: {len(long_lines)} index line(s) over {INDEX_LINE_MAX} B; longest: {longest}")
        if line_count > INDEX_MAX_LINES or len(raw) > INDEX_MAX_BYTES:
            problems.append(
                f"MEMORY.md: {line_count} lines / {len(raw):,} B is over what loads at session start "
                f"(the first {INDEX_MAX_LINES} lines or {INDEX_MAX_BYTES:,} B); move finished entries' index lines "
                "to an archive index file (for example reference_memory_index_archive.md)"
            )
    else:
        problems.append("MEMORY.md not found")

    print(f"\n{len(problems)} finding(s)")
    for line in problems:
        print(" -", line)


def manifest(project):
    config = load_config(project)
    guides = config.get("guides") if isinstance(config.get("guides"), list) else []
    files = [project / "CLAUDE.md", project / ".claude" / "settings.json", project / ".claude" / "workflow.config.json"]
    files += [project / str(guide) for guide in guides]
    for folder in ("skills", "hooks", "rules"):
        base = project / ".claude" / folder
        if base.is_dir():
            files += sorted(
                p for p in base.rglob("*")
                if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts
            )
    for path in files:
        rel = Path(os.path.relpath(path, project)).as_posix()
        if not path.is_file():
            print(f"{rel}\tMISSING")
            continue
        data = path.read_bytes()
        print(f"{rel}\t{len(data)}\t{hashlib.sha256(data).hexdigest()[:12]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("lint", "manifest"))
    parser.add_argument("--project", help="project root (default: four levels above this script)")
    parser.add_argument("--memory-dir", help="memory folder (default: derived from the project path)")
    parser.add_argument("--notes-dir", help="session notes folder (default: notes_dir from .claude/workflow.config.json)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")

    project = Path(args.project) if args.project else Path(__file__).absolute().parents[4]
    if args.command == "manifest":
        manifest(project)
        return 0

    memory = Path(args.memory_dir) if args.memory_dir else memory_dir_for(project)
    if not memory.is_dir():
        candidates = sorted(p.parent.name for p in (Path.home() / ".claude" / "projects").glob("*/memory"))
        print(f"memory folder not found: {memory}")
        print("pass --memory-dir; candidates under ~/.claude/projects:")
        print("\n".join(f"  {name}" for name in candidates) or "  (none)")
        return 2
    notes_name = args.notes_dir or load_config(project).get("notes_dir") or "Session Notes"
    notes_dir = Path(notes_name) if args.notes_dir else project / str(notes_name)
    lint(memory, notes_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
