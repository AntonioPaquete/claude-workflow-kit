---
name: "session-note"
description: "Write an end-of-session summary as a new dated markdown file in the project's session-notes folder. Use when the user says things like 'summarize this session', 'session note', 'wrap up the session', 'add a note to Session Notes', or invokes /session-note. Produces one fresh append-only note; never edits existing ones."
---

## Purpose

Capture what a working session concluded as a new, append-only markdown file. Notes are a timestamped log read at the start of later sessions to recover context, so their value depends on being trustworthy conclusions, not transcripts, with confidence levels and contradictions made visible.

## Where notes live

The folder named by `notes_dir` in `.claude/workflow.config.json` (default `Session Notes/`, relative to the project root). If the project uses subfolders (one per ticket, topic, or workstream), file the note in the matching one; leave it at the root only when it fits none. Never create a new subfolder without asking.

## Hard rules

- **Append-only for content.** Never edit, merge, reformat, or delete an existing note's body. The stack of dated files is an audit trail, and rewriting history is the failure these notes exist to prevent. A filename may be corrected in place (content untouched) only if it is demonstrably wrong and nothing has read or relied on it; flag the deviation. Prefer a new note over a rename whenever the mistake might already have been acted on.
- **One file per invocation.** Invoking this skill is the approval to create that one note. Touch nothing else: no index files, no cleanup of old notes, unless separately asked.

## Steps

1. **Get today's date** from the shell (`date +%F`, or `python -c "import datetime; print(datetime.date.today())"`). Never guess it.
2. **Read the most recent one or two notes first**, especially any on the same ticket or topic if the user named one. Check the matching subfolder before the root; if none fits, list across the root and every subfolder and sort by filename date. This is required: it lets the new note flag drift instead of summarizing in isolation. Then grep the whole notes tree and the memory index for the ticket or topic name, because a note filed elsewhere can hold a decision the matching folder lacks.
3. **Re-check live any repository, branch, or file state you are about to record** (`git status`, `git log -1`, `ls`; read-only). Compaction summaries and your own earlier answers can be stale, especially in a shared checkout.
   - **If the note will say who ran something, or that nothing ran** (a deploy, a cloud or database change, a push), read the session's transcript instead of recalling it. Claude Code keeps it as `~/.claude/projects/<project folder>/<session-id>.jsonl` (the folder name is the project path with every character that is not a letter or digit turned into `-`; the newest file is usually the live session). Run:
     `python -B -I .claude/skills/session-note/scripts/transcript_calls.py <session.jsonl> --control "<text of a command you know you ran>" --watch <name>[,<name>]`
     It lists the calls to a state-changing git verb or to a watched command name (use the protected tools CLAUDE.md names), each with its outcome: ran, denied or error. It also reads the transcripts of the session's subagents, and lists apart what only the project's git guard recognizes, `gh` commands included. Read all three lists before writing "none".
   - **The control is not optional.** If it matches nothing, the script exits 1 and "none found" proves nothing; a raw grep of the `.jsonl` is no substitute, because it also matches reminder text. It does not see calls made inside a script file's body, through a shell function or alias, `curl` or MCP tools, and a line marked "ran" only means the tool result was not an error: read each line before writing it.
4. **Write the note** using the structure below.
5. **Confirm** to the user: the filename created, and one line on anything that contradicts earlier notes or the actual state (or "no contradictions found").

## Filename

`YYYY-MM-DD-short-state-slug.md`

The slug is a terse description of where things stand at session end. Describe the *resulting state*, not the activity: `YYYY-MM-DD-auth-refactor-merged-docs-pending.md`, not `YYYY-MM-DD-worked-on-auth.md`. A pending item must say so in the slug (`...-plan-reset-pending`); a bare noun like `plan-reset` reads as done. Keep the whole filename under about 160 characters, less if the project path is long: on Windows a path over 260 characters fails with an `ENOENT` that doesn't mention length.

## Note structure

```
# YYYY-MM-DD - <short title>

## Current state / what's now true
<The most important section, at the top so a future read hits it first. Bullet the concrete facts: what is deployed, merged, built, decided, and where things stand.>

## Decisions made and why
<Each decision plus the reasoning that settled it. Enough to avoid relitigating; not the full back-and-forth.>

## Open threads / what to watch
<Unfinished work, things to verify, risks, next steps.>

## Contradictions / drift
<Anything that contradicts an earlier note or the actual state. Name the note or source. If none, write "None found (checked <the notes read>)." Do not smooth over a contradiction by silently picking a winner.>
```

## Writing rules

- **Conclusions, not transcript.** If a debate resolved, record the resolution, not the debate.
- **Mark uncertainty.** Anything inferred, assumed, or unverified is labelled as such, for example "(inferred, not verified against the tree)". A guess must never read back later as an established fact.
- **Don't smooth over contradictions.** If this session's findings disagree with a prior note or the repo, that disagreement is the most valuable thing to record. State it plainly.
- **Keep it dense with signal.** A note that is long because the session covered a lot is fine; one that is long because it preserved settled reasoning is not.
