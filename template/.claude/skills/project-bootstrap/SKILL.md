---
name: "project-bootstrap"
description: "Finish setting up this workflow kit in a new project: fill the CLAUDE.md placeholders and dials, configure .claude/workflow.config.json and the permission lists, seed the starter memories, and verify the hook. Use when the user says 'bootstrap this project', 'set up the workflow', 'fill in CLAUDE.md', or invokes /project-bootstrap, in a project whose CLAUDE.md still contains <<PLACEHOLDER>> markers. Interviews the user, shows every file it will change, and waits for a go-ahead before writing."
---

## Purpose

The kit's install script copied the template files into this project. The blanks in them are project facts that only the repo and the user can supply. This skill collects them with the fewest possible questions, fills them in, and proves the setup works. It never invents a fact.

## Hard rules

- **Never invent project facts.** A value you can't find in the repo or get from the user is written as `[confirm]: <what is missing>`, or the line or section is deleted if it doesn't apply (for example a single-environment project has no Environments table).
- **Write only the files in the plan the user approved (Step 3).** The approval covers that list, not anything adjacent. A "yes" to part of the plan approves only that part.
- **Fill and resolve; don't restructure.** Don't merge, split, rename, or reorder the template's sections. Suggest structure changes separately.
- **Don't run anything in the project to see what happens**: no state-changing git, no deploys, no job runs. The Step 6 probes use read-only command forms only.
- **No placeholder survives silently.** At the end every `<<` is filled, deleted, or reported as deferred with the user's agreement.

## Step 0 - Preflight (read-only)

1. Confirm the template is installed: `CLAUDE.md`, `.claude/settings.json`, `.claude/workflow.config.json`, `.claude/hooks/session_start.py`, and `.claude/hooks/git_guard.py` exist. If not, stop and tell the user to run the kit's install script first.
2. List the blanks: `grep -rn "<<" CLAUDE.md .claude/workflow.config.json`. If there are none, the project is already bootstrapped: say so and offer `/tooling-audit` instead.
3. Note what else exists: `.claude/memory-seed/`, guide skeletons, the notes folder, other skills.

## Step 1 - Look before asking

Read what the project says about itself: the README, build and package manifests, CI/CD configuration, existing docs, the top-level layout. Draft a proposed value for every blank from that evidence, each tagged `[from <file>]` or `[guess]`. Ask only about what the repo can't tell you: which environment is safe, what deploys and who presses the button, which systems and records are off-limits.

## Step 2 - Interview

Ask in as few rounds as possible, a few questions at a time, with your proposed default first. Settle:

1. **Identity**: project name, a short purpose and stack paragraph, and the source of truth when a document and the running system disagree. Also the layout: is this folder the git repository itself, or a workspace folder above it? A workspace above the repository keeps notes and tooling from being committed by accident; inside the repository they are committed unless ignored, so ask whether the notes folder should go in `.gitignore`.
2. **Environments**: the list, which one is safe for writes, which is protected. One environment means the Environments section is deleted.
3. **Deploys**: what deploys to each environment, and who or what starts it.
4. **Protected systems and records**, for the Non-negotiables.
5. **Dials** (the default is the strict profile; each answer relaxes one rule):
   - Git policy: never (default) / ask first / allowed. It sets `git_policy` for the git guard as well as the CLAUDE.md rule and the deny list.
   - File approval: every file (default) / only outside a free zone / free inside the project.
   - Environments section: keep / delete.
   - Explanations: verdict then reasoning (default) / verdict only.
6. **Commands that change things in this stack**: the exact commands that deploy, run jobs, or write to shared systems (for example `terraform apply`, `kubectl apply`, `npm publish`). They go in the permission lists. Have the user name them; don't guess commands from the stack, and don't add a pattern you can't match to a real command.
7. **Guides**: which existing documents become the "Read these first" list and the hook's `guides`, or none yet.

## Step 3 - Show the plan and wait

Present one compact table: each placeholder with its value and source tag, each dial with its choice and concrete effect, the permission-list edits as exact entries, and the exact list of files that will change. Say what the changes do **not** do: CLAUDE.md rules stay a seatbelt, and only the permission lists are enforced by the harness. Wait for an explicit go-ahead on that list.

## Step 4 - Apply

One file at a time, in this order:

1. `CLAUDE.md`: replace each `<<NAME: hint>>` with its value (the hint goes too), delete each resolved `<!-- dial: ... -->` comment and the top TEMPLATE comment, and delete sections the answers made inapplicable.
2. `.claude/workflow.config.json`: set `guides` to the real paths and drop the placeholder entry; set `git_policy` to `never`, `ask` or `allowed` per the git dial.
3. `.claude/settings.json`, per the dials:
   - Git "ask first": move every `Bash(git ...)` entry from `deny` to `ask`. The guard then asks for every other state-changing form.
   - Git "allowed": remove them from `deny`. The guard stands aside.
   - Leave the PreToolUse hook entry in place whatever the dial; `git_policy` is what changes its behaviour.
   - Add the Step 2 stack commands to `deny` (never run) or `ask` (run only with approval).
   - Settings files are the user's safety controls. If the harness refuses an edit, hand over the exact JSON text instead.
4. Guides: if the user wants skeletons, copy only the ones they choose from `.claude/guide-skeletons/` to the path they name; if they decline, create nothing. Either way, offer to delete `.claude/guide-skeletons/` afterwards, and delete it only on the user's go-ahead. If that folder isn't there, skip this.
5. `.gitignore`: only if the user chose to keep the notes folder out of a repository this folder is, add its name (`notes_dir`) as one line. Add no other ignore entries.

After each JSON edit, confirm the file still parses.

## Step 5 - Seed memory (optional; ask first)

If `.claude/memory-seed/` exists, it holds three packs: `core/` (every project), `team/` (shared repositories, client or employer work, material others read) and `data/` (pipelines, analysis, notebooks). Propose `core/` plus whichever other packs the Step 1 evidence and the interview point to, list each proposed seed (title plus one line), and ask which to keep. For each kept seed, check the memory index for an existing equivalent, then write it into the memory directory named in your system prompt (not a guessed path) and add its one-line pointer to `MEMORY.md`. Seeds are generic starting points: don't edit their substance silently. Afterwards offer to delete `.claude/memory-seed/`, and delete it only on the user's go-ahead.

## Step 6 - Verify

1. `grep -rn "<<" CLAUDE.md .claude/workflow.config.json` returns nothing, or every hit is listed as deferred.
2. Run the hooks by hand: `python .claude/hooks/session_start.py --text` (or `python3`) should show the git guard's policy, the configured guides' headings and the newest notes, with no "Setup problems" block; fix the config for any problem it names. `python .claude/hooks/git_guard.py --check "git -c x=y push"` should print `DENY` when the policy is `never`, `ASK` for `ask`, and `no objection` for `allowed`.
3. Both JSON files parse.
4. Optional live probe, only if the git policy is "never": run `git -C . tag -d no-such-tag`. The guard must refuse it; if it runs, it fails harmlessly (the tag doesn't exist) and proves the guard isn't running, so report that and don't work around it. Then run `git -C . branch --list`, which must run.
5. Tell the user to start a new session, since the hook runs at session start, and what they should see.

## Step 7 - Hand-off

Report exactly which files were created or changed and which were not touched, the deferred items, and the habits the setup assumes: open the relevant guide section before working, `/session-note` at the end of a working session, `/session-review` at checkpoints.
