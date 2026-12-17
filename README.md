# Claude workflow kit

A project-agnostic starting point for a strict, note-keeping way of working with Claude Code: approval rules in `CLAUDE.md`, a SessionStart hook that orients each session, a git guard hook that stops state-changing git in any form, session notes, memory conventions, a few generic skills, and a bootstrap skill that fills in the blanks for a new project. Nothing here is specific to any client, company, or stack. Keep the kit itself outside any client folder.

## Quick start

1. Preview, writes nothing: `python install.py /path/to/project`
2. Install, creates only missing files and never overwrites: `python install.py /path/to/project --apply`
3. Open the project in VS Code, start a Claude Code session there, and run `/project-bootstrap`.
4. Restart the session when it finishes. At session start you should see the git guard's policy, the guide headings and the newest session notes.

Needs Python 3.9+ on PATH (`python` or `python3`) and, on Windows, Git Bash (Git for Windows). Add `--crlf` if the target repo uses CRLF line endings. After changing the kit itself, run `python -m unittest discover -s tests`.

### Let Claude drive the install

Keep the kit in its own folder next to the project, never inside it. Start Claude Code **in the project folder** (a session started in the kit folder would not load the project's `.claude/`), give it access to the kit with `/add-dir <kit folder>`, and send a prompt like this, with the paths filled in:

> The workflow kit is at `<kit folder>`. Read its README.md and SETUP_GUIDE.md. Run its installer as a dry run against this folder (`python <kit folder>/install.py .`) and show me the output; wait for my OK before `--apply`. Then run `/project-bootstrap`. If it isn't listed, run `/reload-skills`, or follow `<kit folder>/template/.claude/skills/project-bootstrap/SKILL.md` directly. This project's docs are at `<paths>`; ask me about anything they don't say.

Bootstrap reads those docs first and asks only what they leave open, shows one plan, and waits for your go-ahead before it writes. The git guard and the "ask before every file" rule are on from the moment of install, and your answers relax them. Restart the session when it finishes: that loads the filled-in `CLAUDE.md` and shows the session-start orientation.

## Layout

```
install.py            the installer (dry-run by default)
scripts/leak_scan.py  checks the kit for client, personal and secret material before sharing
template/             copied into the project root
  CLAUDE.md             rules skeleton with <<PLACEHOLDERS>>
  .claude/              settings.json, workflow.config.json, workflow-kit-version, hooks/, skills/
  Session Notes/        notes folder with its conventions README
guide-skeletons/      heading-only guides, installed to .claude/guide-skeletons/ (temporary)
memory-seed/          starter memories in core/, team/ and data/ packs, installed to .claude/memory-seed/ (temporary)
tests/                standard-library tests for every script (not installed)
SETUP_GUIDE.md        every file, every dial, verification, daily use, troubleshooting
CHANGELOG.md          what each kit version changed
```

Read `SETUP_GUIDE.md` for the details.
