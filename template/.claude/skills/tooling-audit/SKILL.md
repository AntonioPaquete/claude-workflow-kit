---
name: "tooling-audit"
description: "Audit this project's Claude Code tooling layer (CLAUDE.md, the guides, session notes, every memory file, and the skills) for redundancy, staleness, context bloat, and coverage gaps, ranked by actual impact. Defaults to a delta pass against the last recorded baseline; pass 'full' for a complete re-sweep or 'repo' to also verify guide claims against the live source. Use when the user asks to audit or review the guides, memory, or skills, asks whether something is stale or bloated, or invokes /tooling-audit. Report-only until findings are approved."
---

# Tooling audit

Audits the layer that supports the work in Claude Code, not the project's own code. Covers `CLAUDE.md`, the guides listed in `.claude/workflow.config.json`, the session notes folder, `MEMORY.md` plus every memory file it points to, the skills under `.claude/skills/`, and any path-scoped rules under `.claude/rules/`.

**This skill only produces a report.** It never edits a file on its own. Apply corrections only after the user approves them, one file at a time, and list exactly which files were touched.

## Modes

- **Delta (default).** Read the baseline (Step 0) and examine only what changed or was added since: new or edited memory files, new notes, edited skills, changed guide sections. Detect changes to files without git history by comparing the manifest from Step 1 with the one stored in the baseline (bytes and hash, not mtime alone). Don't re-propose anything the baseline recorded as deliberately scaled back or rejected, unless there is new evidence.
- **`full`**: ignore the baseline and re-read and re-cross-check everything.
- **`repo`** (combines with either): also run the guide-vs-source pass (Step 6). Real overhead; only when asked, or when the baseline shows it hasn't run in a while.

If no mode is named, run delta without the repo pass. If the request is ambiguous, offer the choice.

## Step 0 - Baseline

Read `MEMORY.md`, find the `project_tooling_audit_baseline` entry, and read that file in full: the date of the last audit, which files were touched, what was scaled back and why, what was deferred, and the stored manifest. If it doesn't exist, this is the first run: treat it as `full`. Also read the two newest session notes (search every subfolder, sort by filename date) so the audit doesn't re-flag something already resolved.

Before proposing a change to settings, hooks, permissions, or CLAUDE.md, grep memory and prior audit notes for it. It may already have been proposed and rejected.

## Step 1 - Inventory and mechanical checks

Run both before reading anything. Use the memory directory named in your system prompt, not a guessed path:

```
python .claude/skills/tooling-audit/scripts/lint_memory.py lint --memory-dir <memory dir>
python .claude/skills/tooling-audit/scripts/lint_memory.py manifest
```

Report lint findings as findings; don't re-count by hand. Besides frontmatter, links and index pointers, the lint flags control bytes, a `MEMORY.md` longer than Claude loads at session start, and files missing from both `MEMORY.md` and an archive index (see Step 4). Then list each category (guides, notes, memory, skills) with sizes and last-touch dates, and in delta mode say which files were skipped as unchanged.

Then check the configuration and the skills themselves:

```
python .claude/skills/tooling-audit/scripts/doctor_scan.py cfg
python .claude/skills/tooling-audit/scripts/doctor_scan.py skills
```

`cfg` parse-checks the settings files (a file that fails to parse is ignored wholesale) and prints only the keys an audit needs. Approved commands and hook commands are cut to the program and its subcommand, because their arguments can hold a token; open the file to see a rule in full, and don't copy a secret from it into the report. `skills` checks that each skill's frontmatter would load (an unquoted `: ` inside a description is the usual silent failure) and estimates the size of the skill listing. Report what they find; don't re-derive it by hand.

## Step 2 - Redundancy

Does CLAUDE.md restate a fact already in a guide, or the reverse? Do two memory files cover the same ground? Does a skill duplicate a memory or guide without pointing to it? Separate **intentional** duplication (a safety rule restated in CLAUDE.md so it is loaded every session, while the fuller version lives in an on-demand guide) from **accidental** duplication (narrative restatement, or a memory paraphrasing a CLAUDE.md rule). Only the second is a finding.

## Step 3 - Staleness

Look for `[confirm]` flags never closed out, notes whose "final state" a later note contradicted without being marked, and facts in one file that an edit in another superseded. Cross-check dates: the common failure is two files agreeing when written, then one corrected and the other not.

- When two documents disagree and one read-only check would settle it (a query, a `git log`, a directory listing), run the check instead of reporting both sides.
- Check any project-status claim live before writing it (a PR merged, a deploy done). Notes and memory are the trail, not the current state.
- Compare the deny/ask block in the settings files and `git_policy` with what the guides claim, and confirm each rule still matches a real command. Spot-check the git guard with `python .claude/hooks/git_guard.py --check "<command>"` for any form the guides say is blocked or allowed.
- A correction pass can itself become bloat: fix a stale line in place instead of appending a new dated block, and reserve a new block for genuinely new information.

## Step 4 - Context cost

CLAUDE.md and MEMORY.md load into every session. Anything in them that is rarely load-bearing (old changelog narrative, a resolved one-off gotcha, status that goes stale) is a candidate to trim, move to an on-demand file, or cut.

- **Measure before ranking.** Take per-entry bytes and the share of genuinely closed entries. A long file of short, live lines is not a finding.
- **Measure from the transcripts, not from file sizes.** `doctor_scan.py resident` gives the median size of what Claude Code actually keeps loaded (instructions, skill listing, hook context); `transcripts` counts tool calls, slash commands, hook durations and permission denials (add `--examples` to see example denied commands, which can hold anything typed in a command line); `rules` shows, per path-scoped rule, whether it loaded in the sessions that touched a matching file; `cost <name>` prices one run of a skill or slash command (give the name without the leading `/`; Git Bash rewrites it into a path). These read fields Claude Code does not document, so a count of 0 is a reason to check the script against a transcript, not proof that nothing happened. Without `--all-projects` they read this project's transcripts only.
- **A fix must not quietly grow these two files.** For each proposed change, state its byte change, and when it adds text, what it trims to offset it.
- **Price a saving by drafting the replacement** and measuring `len(text.encode())`. Estimates have been off by 2x.
- **Relocate rather than cut** when trimming alone won't do, but split candidates by accuracy risk, not size. Task-scoped procedure is safe to move to an on-demand guide. Everyday behaviour rules are not: moving them risks missing a rule later. Merge a moved section into the destination's existing paragraphs; don't append a second copy.
- **After any move**, grep every citation of the old location across skills, guides, and memory.
- **When re-cutting a memory file**, back it up first and diff identifiers (links, hashes, ids, numbers) between old and new: `python .claude/skills/tooling-audit/scripts/recut_check.py <backup> <new> [--ids REGEX]` lists every `[[link]]`, dated note filename, hash, URL, comma number and version, and every frontmatter key, that the new file lost (`--ids` adds a project-specific pattern, such as a ticket id; exit 1 means something is missing). Restore or name everything it reports.
- **Keep `MEMORY.md` within what loads.** Claude Code loads only the first 200 lines or 25 KB of it at session start, and the lint warns past either. Move the index lines of finished entries into one archive index memory: name it with both `index` and `archive` (for example `reference_memory_index_archive.md`) and index it once in `MEMORY.md`. The lint counts every file the archive lists as indexed. The entries' own memory files stay where they are.
- **Measure the session-start hook too.** Its text counts against Claude Code's 10,000-character cap on hook output. `python .claude/hooks/session_start.py --text | python -c "import sys; print(len(sys.stdin.read()))"` prints its length. The hook trims itself at `max_output_chars`, so a "trimmed" line under Setup problems means the guides or notes have outgrown it.
- **Count rules without a working `paths:` block as CLAUDE.md text.** They load every session. Path-scoped rules cost context only when a matching file is touched.

## Step 5 - Gaps and overlap

Look for manual work that recurs across sessions but never became a memory or a skill, a skill whose description no longer matches its body, and two skills whose triggers overlap enough to be ambiguous (prefer a mode over a second skill). For an unloaded notes folder the problem is findability, not file count. Before moving or renaming a note, grep memory for citations of it; the lint script checks citations by basename.

## Step 6 - Guide vs source (`repo` mode only)

Extract the checkable claims from the guides (paths, names, commands, versions, anything tagged `[confirm]`) and verify them against the live source with read-only commands. Don't trust a working tree that can be behind a shared remote: fetch, then read refs. Say in the report which refs (with short hashes) were checked. Cross-check the guides against each other, not just each against the source. Anything live-only and unverifiable from the source gets tagged `[confirm]`, not asserted either way.

## Output

A report ranked by actual impact (context saved at session start, re-derivation time saved, risk reduced from stale information), short and plain. Number every finding so the user can approve by number ("all except 3"). For each: the exact file(s), a one-line problem, a one-line fix with its tag, and a recommendation (apply / skip / your call). Put the ranked list first and the evidence after it; add detail only on request.

Tag each finding as one of:
- **doc fix**: a guide or memory correction, within this audit's authority once approved.
- **policy decision**: needs the user's judgment, not a factual correction.
- **project work**: an implementation gap the audit can only flag, never resolve.

## Step 7 - Update the baseline

Hold this until the user has decided on the findings and any approved fixes are applied. Then create or update `project_tooling_audit_baseline` (a `project` memory with an index line): the date, the mode, the outcome (files fixed, items scaled back, items deferred), a fresh manifest from `lint_memory.py manifest` taken after the fixes, and the running list of files actually touched. Keep that list as files are edited, not from recall: counts reconstructed afterwards drift.
