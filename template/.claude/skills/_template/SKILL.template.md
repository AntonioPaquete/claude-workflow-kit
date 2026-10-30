<!--
HOW TO USE THIS TEMPLATE
Copy this folder to .claude/skills/<skill-name>/, rename this file to SKILL.md, fill it in, and delete these comments. (The name SKILL.template.md keeps it from registering as a skill while it sits here.)
A skill is a runbook for one repeatable task. If it only states a preference, that belongs in memory or CLAUDE.md instead.

Rules of thumb
- The description is the trigger. It is all Claude sees when choosing a skill, so put the words a user would actually say in it, and a clause for what the skill will not do. Keep it under about 600 bytes.
- One skill, one job. Two skills with overlapping triggers cause ambiguity; add a mode to one instead of a second skill.
- Hard rules are for things whose violation costs something. State each as a behaviour ("never edit an existing note's body"), not an attitude ("be careful").
- Steps are numbered and each has a checkable outcome. Put read-before-write steps first (existing state, prior notes).
- Mechanical checks go in a script under scripts/ (deterministic, read-only, prints findings). Judgment stays in prose. Don't ask the model to count.
- Long reference material goes under references/ and is loaded on demand, not pasted into this file.
- Never hard-code absolute paths, user names, or machine quirks. Read paths from .claude/workflow.config.json or derive them from the script's own location.
- No incident narrative or dates in the body. Dated stories belong in session notes or memory; the skill keeps the rule they produced.
- If the skill writes files, say what invoking it approves (for example "one file") and what still needs a go-ahead.
- If the skill reports, define the report format: ranked? numbered so the user can approve by number?
-->
---
name: "<skill-name>"
description: "<What it produces, in one sentence. Then 'Use when' plus the literal phrases a user would say, or the slash command. Then what it will not do, for example 'Report-only until findings are approved.'>"
---

## Purpose

<One paragraph: the task, who reads the output, and what a good result looks like.>

## When to use / not to use

- Use when: <the situations>
- Not for: <the neighbouring tasks that belong to another skill or to plain conversation>

## Hard rules

- <A behaviour the skill must never or always do, and the cost of getting it wrong.>

## Steps

1. <Read the existing state first.>
2. <The action, with a checkable outcome.>
3. <Verify the result against the real thing, not against your own description of it.>
4. <Report: what was done, what was not, what still needs the user.>

## Output

<The exact shape of the report or file. Name the sections.>

## What this skill never does

- <Edits outside its scope, runs outside its remit, decisions that belong to the user.>
