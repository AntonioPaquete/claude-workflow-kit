---
name: "session-review"
description: "Triage a working session for anything worth keeping past this conversation: new or updated cross-session memory (feedback, project, user, reference) and candidate corrections to CLAUDE.md, the guides, or the skills. Use when the user asks 'anything to add to memory', 'anything learned this session', 'anything for the guides', or invokes /session-review. Writes memory directly; proposes guide and skill changes and waits for a go-ahead. Complements, not replaces, session-note."
---

## Purpose

At the end of a working session, decide what should outlive this conversation. Two destinations, two bars:

- **Memory** (the memory directory named in your system prompt): durable facts about the user, feedback on how to work, project context, or external references. Written directly; that is what the memory system is for.
- **Guides, CLAUDE.md, skills**: conventions, patterns, or gotchas a future session would otherwise have to rediscover. These are project files under the file-change-approval rule: propose, don't write.

## When to invoke

At a checkpoint (a task wraps up, you are about to `/compact` or switch tasks), not after every change. Every call pays a fixed cost (this skill, mining the session, the index check), so invoking it per small edit pays that repeatedly for little new material. If the session has been compacted, your in-context view is degraded: point this skill at that day's session notes explicitly instead of trusting live context alone.

## Scope vs session-note

- `session-note` writes the dated log entry: the session's narrative and current state, append-only.
- This skill triages what should persist as memory or a guide correction.

They are often both wanted, but they are separate outputs. If the user wants the full wrap-up and no note exists for this session yet, offer `session-note` too. Don't fold its job into this one.

## Step 1 - Check the memory index without re-reading it

`MEMORY.md` is already in context at session start. Use that copy to see what existed, then grep the on-disk index for each candidate's keywords before writing anything: another session may have added a line since. Read the whole index only if it isn't in context or a hit needs surrounding entries. Look for an existing memory to update before creating a new one; skipping that is the most common way this pass goes wrong.

## Step 2 - Mine the session for durable material

Work from what actually happened: conclusions, not a re-read of the transcript. Sort candidates by the memory system's four types and its exclusions (never code patterns, git or file history, debugging recipes, or anything a guide already documents):

- **Feedback**: did the user correct an approach, or quietly confirm a non-obvious one held? Corrections are easy to catch; confirmations are easy to miss. Check both.
- **Hedge and stale-restatement check**: did a hedge stand in for a one-call check that was available (a fetch, a read-only query, a fresh re-read of a cited file)? Did a claim restate a memory's old framing without re-deriving whether it still holds? Record it even if the user never flagged it.
- **Project**: a decision, deadline, or state change with a stated reason that isn't derivable from the repo.
- **User**: role, knowledge, or working preferences that aren't task-specific.
- **Reference**: a pointer to an external system (a tracker, a dashboard, a doc location).
- **Guide-worthy**: a convention or gotcha this session learned by correction, cross-referencing, or trial and error that the guides don't mention. If it looks systemic or touches several files, suggest `/tooling-audit` instead of a piecemeal fix.
- **Stale or wrong**: does anything in memory or a guide contradict what this session just confirmed? Flag it for correction. Also grep memory for status lines that still call an already-applied proposal "pending".

## Step 3 - Act, with different bars

- **Memory**: write directly, as a new file plus an index line or an edit to a close existing one. No approval needed. Keep the index line a stable pointer: status that goes stale doesn't belong in an auto-loaded line.
- **Guides and CLAUDE.md**: propose the exact addition as a quoted snippet, naming the file and where it would go, and wait for an explicit go-ahead, even in a turn where memory was written freely. A go-ahead for an earlier proposal is not approval for a new one.
- **Skills**: if a repeatable process surfaced that fits neither memory nor a guide, suggest it; creating a skill needs the same go-ahead. Also check the other direction: did an existing skill have a wrong, missing, or worked-around step? Propose that edit the same way.

## Step 4 - Report back

List what was written to memory (new and updated files), what is proposed for guides or skills and awaiting approval, and anything found stale and corrected. This is a summary of actions taken, not a re-explanation of the session.
