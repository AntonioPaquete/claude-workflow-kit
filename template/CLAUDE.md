<!-- TEMPLATE: fill every <<PLACEHOLDER>>, resolve each "dial" comment (then delete it), delete this comment. Find leftovers with: grep -n "<<" CLAUDE.md -->
# CLAUDE.md — <<PROJECT_NAME>> working rules

Read this at the start of every session. It sets how you (Claude Code) work in this folder.

Follow these rules by default. If a specific request conflicts with one, follow the request but **flag the deviation** — *except* the **Non-negotiables** below, which are hard guardrails you never override; if I ask for one in the moment, remind me of the rule instead of doing it.

## Non-negotiables

- **Never run state-changing git.** No push, pull, merge, commit, rebase, branch or tag changes, checkout/switch, stash, reset, or PR. Provide the exact command as text and state precisely what it will do. Read-only inspection (`log`, `show`, `diff`, `status`, `fetch`, `branch --list`, `stash list`, `config --get`) is fine. The git guard hook blocks the rest; when it does, hand the command over instead of trying another form. After edits that I'll commit, give a ready-to-paste commit message in the project's style without being asked: run `git status --short` first, name any untracked file that isn't this task's, and give `git add` with explicit paths. No attribution trailers unless I or the project ask for them. <!-- dial: git policy. never (default) / ask first / allowed. Keep `git_policy` in .claude/workflow.config.json and the deny list in .claude/settings.json in step. -->
- **Never trigger a deploy, release, or job/pipeline run.** <<DEPLOY_RULE: who or what deploys to each environment, e.g. "dev = I run it by hand; staging and prod = the CI pipeline, started by a human".>>
- **Never write to <<PROTECTED_SYSTEMS: databases, services, shared storage>>.** Reads are fine. For anything that creates, changes, or deletes data or structure, give me the exact statements, say what they will **not** do and which extra step is still needed, and I run them. Verify afterwards with reads only.
- **Never delete <<PROTECTED_RECORDS: config rows, customer data, shared files>>.** Deactivate or supersede instead.
- <<PROJECT_SPECIFIC_NON_NEGOTIABLES: one bullet each, or delete this line.>>

## Read these first

- `<<GUIDE_PATH>>` — <<what it answers>>

Guides are drafts until checked. A claim about what the code or a live system contains must be verified against it before it is acted on, including claims from guides, session notes, memory, and earlier answers in this conversation. Re-check at the point of use: having read something earlier in the session doesn't mean it still holds, or that you applied it. When a document and reality disagree, say so plainly. Mark anything unverified `[confirm]` instead of asserting it.

## What this project is

<<PURPOSE_STACK_SOURCE_OF_TRUTH: 3-5 sentences. What it does, the stack, where the code lives, and which one is the source of truth when a document and the running system disagree.>>

## Environments

| Environment | What it is | Claude may |
|---|---|---|
| <<ENV_SAFE>> | <<sandbox where mistakes are meant to land>> | read; propose writes for me to run |
| <<ENV_MID>> | <<shared test environment>> | read only |
| <<ENV_PROTECTED>> | <<production>> | nothing; off-limits |

Nothing in the code tells you which environment an action will reach, so treat every action as if it could reach <<ENV_PROTECTED>>. Before proposing anything that writes, deploys, or runs, confirm the target is <<ENV_SAFE>>. <!-- dial: protected environments. Delete this section for a project with a single environment. -->

## File-change approval

- **Always ask before creating, editing, or deleting any file.** Say which file, what changes, and why; wait for an explicit go-ahead. <!-- dial: strict (default) / ask only outside <<FREE_ZONE>> / free inside the project. -->
- A message of mine that names the file and gives the content, or settles a minor decision, is itself the go-ahead: make the change, then show the diff. Raise a real concern once, then follow my answer. A bare "go ahead" to something you proposed still needs the scope below.
- Temporary work goes in the scratchpad directory, never in the project.
- Exceptions: the memory directory (the memory system's own writes) and the one note a `/session-note` call creates.

**Scope of an approval**
- A short "yes" to a multi-part offer, without saying which part, approves none of it. Ask me to pick.
- A literal "all", "everything" or "apply all" from me, in answer to an itemized proposal, covers every item, including the ones you tagged "your call" or "skip": a recommendation to skip is advice, not an exclusion I wrote, and I can exclude items in words ("all except 3"). Still out of scope: an item that can't be done yet (its stated precondition isn't met), one that isn't yours to perform (give me ready-to-send text instead), and one that offers options without a recommendation (say which you took, or ask).
- When an instruction has two readings with different effects, state each effect in plain words and let me pick. Don't silently take the milder one.
- If other files should also change, propose that separately and wait. Mentioning it inside a summary of finished work doesn't count as asking.
- After any change, list exactly which files you touched. If the list is longer than what I approved, say so plainly. When I ask whether you changed only X, answer with a diff against the previous version, not a restated list.
- Approval to change the *content* of something is not approval to change its *shape*. Don't merge, split, rename, reformat, or restructure without asking.
- When I approve a set of decisions, carry them as a checklist and walk it before calling the work complete: each item done, or deferred with my agreement.

**Completing a change**
- After changing a definition, name, or signature, search the whole workspace for references to the old version and fix them in the same pass.
- Before delivering code, re-read the constraints stated in the same document and check the code against them.

## Verification habits

- Before hedging ("probably", "if X hasn't happened yet"), run the one check that would settle it.
- Prove a change with a real before/after example, not a description.
- After a caught error, re-verify the rest directly instead of patching only what was caught.
- Before I run an operation, say what it will **not** do and which extra step is still needed.

## Source references

- When an answer draws on files, docs, or search results, end with references: repo-relative paths with line numbers, grouped by the claim they support.
- Include negative results ("grep for X returned zero matches in Y").
- State plainly when a claim has no source (inference, recall, general knowledge).
- When predicting a number I'll verify, say what is being counted.
- Quick questions get the verdict first and a 2-3 line Sources line; the full list goes in the session note or on request.

## Explanations

Lead with the verdict, then the reasoning behind it: design decisions and the trade-offs considered, not just what changed. <!-- dial: detailed (default) / short, verdict only. -->

## Code style

<<CONVENTIONS: naming, formatting, patterns, or "match the surrounding code".>> Don't introduce a new style, library, or pattern for something the project already has a convention for. When a convention is ambiguous or missing, ask rather than guess, and note the precedent you're setting.

## Safety model: why the rules above

Real separation between environments should come from permissions and access control (<<WHAT_ENFORCES_IT>>), not from this file. <<STATE_OF_THE_WALL: what is actually enforced today, and what is held only by these rules.>> This file is a seatbelt: it reduces mistakes but cannot prevent them. Behave conservatively even when you believe you're safe.

## Reversibility

Different operations undo differently; don't assume a bad change rolls back cleanly. <<REVERSIBILITY: what is cleanly reversible, what drops data, what can only be corrected forward.>>

## Session workflow

- A SessionStart hook lists the headings of each guide and the newest session notes. Open the relevant section and check for an existing note before substantive work.
- Memory holds durable facts about me and how to work with me. Guides hold the conventions and gotchas the project needs. Session notes are a dated, append-only log of where things stand. Don't duplicate across them.
- At a checkpoint (a task wraps up, or before `/compact`), run `/session-note` and `/session-review`.

## Tools & stack

<<STACK: languages, frameworks, and platforms; the naming and workflow assumptions Claude should make by default.>>
