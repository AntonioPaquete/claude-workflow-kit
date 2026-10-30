# Claude workflow kit

A project-agnostic starting point for a strict, note-keeping way of working with Claude Code: approval rules in `CLAUDE.md`, a SessionStart hook that orients each session, session notes, memory conventions, a few generic skills, and a bootstrap skill that fills in the blanks for a new project. Nothing here is specific to any client, company, or stack. Keep the kit itself outside any client folder.

## Quick start

1. Preview, writes nothing: `python install.py /path/to/project`
2. Install, creates only missing files and never overwrites: `python install.py /path/to/project --apply`
3. Open the project in VS Code, start a Claude Code session there, and run `/project-bootstrap`.
4. Restart the session when it finishes. At session start you should see the guide headings and the newest session notes.

Needs Python 3.9+ on PATH (`python` or `python3`). Add `--crlf` if the target repo uses CRLF line endings.

## Layout

```
install.py            the installer (dry-run by default)
scripts/leak_scan.py  checks the kit for client, personal and secret material before sharing
template/             copied into the project root
  CLAUDE.md             rules skeleton with <<PLACEHOLDERS>>
  .claude/              settings.json, workflow.config.json, hooks/, skills/
  Session Notes/        notes folder with its conventions README
guide-skeletons/      heading-only guides, installed to .claude/guide-skeletons/ (temporary)
memory-seed/          starter memories, installed to .claude/memory-seed/ (temporary; skipped if absent)
SETUP_GUIDE.md        every file, every dial, verification, daily use, troubleshooting
```

Read `SETUP_GUIDE.md` for the details.
