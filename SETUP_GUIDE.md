# Setup guide

How to install the kit into a project, finish the setup, check that it works, and use it day to day. Read it once, then use it as a reference.

## 1. What you get

| Installed path | What it is | Edit it? |
|---|---|---|
| `CLAUDE.md` | Working rules for Claude in this project: non-negotiables, approval rules, verification habits. Starts as a skeleton full of `<<PLACEHOLDERS>>`. | Via `/project-bootstrap`, then whenever a rule changes |
| `.claude/settings.json` | The SessionStart hook and the permission deny/ask lists. The only part of the setup the harness enforces. | Via bootstrap; by hand to add commands |
| `.claude/workflow.config.json` | Hook settings: which guides to list, where notes live, output caps. | Yes |
| `.claude/hooks/session_start.py` | Puts guide headings and the newest session notes into each session's context. | Rarely |
| `.claude/skills/session-note/` | `/session-note`: writes the end-of-session log entry. | Rarely |
| `.claude/skills/session-review/` | `/session-review`: decides what from a session becomes memory or a guide change. | Rarely |
| `.claude/skills/tooling-audit/` | `/tooling-audit`: a report on stale, redundant, or bloated CLAUDE.md, guides, memory, and skills. Includes `scripts/lint_memory.py`. | Rarely |
| `.claude/skills/project-bootstrap/` | `/project-bootstrap`: the interview that fills in the blanks. Used once. | No |
| `.claude/skills/_template/SKILL.template.md` | Starting point for your own skills. Not a skill itself. | Copy it |
| `Session Notes/README.md` | The notes conventions. Also keeps the folder present so the hook doesn't report it missing. | No |
| `.claude/guide-skeletons/` | Heading-only guide skeletons that bootstrap can copy into place. Temporary. | Delete after use |
| `.claude/memory-seed/` | Starter memories that bootstrap writes into Claude's memory. Temporary. Installed only if the kit has a `memory-seed/` folder. | Delete after use |

## 2. Requirements and platform notes

- **Python 3.9+** on PATH as `python` or `python3`. The installer and the hook use only the standard library.
- **Hook shell.** The hook command uses shell syntax (`||`, `$CLAUDE_PROJECT_DIR`), so it assumes hooks run under a bash-like shell. On Windows that has worked under Git Bash in the setup this kit came from. Confirm on your machine with the checks in section 7.
- **Line endings.** Kit files are LF. Use `--crlf` for CRLF repos. Re-running the installer without it still reports `SAME`, because the comparison ignores line endings.
- **Long paths on Windows.** The 260-character path limit breaks long note filenames with an `ENOENT` that doesn't mention length. Keep project paths short.
- **When the hook runs.** In the originating setup it ran at session start and again on resume and after compaction.

## 3. Install

```
python install.py /path/to/project            # preview, writes nothing
python install.py /path/to/project --apply    # create the missing files
```

| Status | Meaning |
|---|---|
| `CREATE` | Not there yet; `--apply` creates it. |
| `SAME` | Already there and identical (line endings ignored). |
| `CONFLICT` | Already there and different. Left untouched. |

The installer never overwrites or deletes anything, and refuses a target inside the kit. Options: `--crlf`, `--no-seed`, `--no-guides`. Exit code 0 is clean, 1 means conflicts were reported, 2 means an error.

**Installing into an existing project.** An existing `CLAUDE.md` or `.claude/settings.json` shows as `CONFLICT`; the rest is still created. For each conflict the installer prints a `diff -u` command. Merge by hand. For `settings.json`, copy the SessionStart hook and the `permissions.deny` entries into your file.

## 4. Bootstrap

In the project, start Claude Code and run `/project-bootstrap`. It:

1. lists the blanks and reads the repo (README, manifests, CI config) to propose values, tagged `[from <file>]` or `[guess]`;
2. asks only what the repo can't tell it: environments, who deploys, protected systems, the dials, and the exact commands in your stack that deploy or write;
3. shows one plan: every value, every dial's effect, the permission entries, and the exact files it will change; then waits for your go-ahead;
4. applies it one file at a time and re-checks that each JSON file still parses;
5. optionally seeds memory and copies guide skeletons, then offers to delete the temporary folders;
6. verifies (section 7) and reports what it touched.

It never invents a fact: an unknown becomes `[confirm]: <what is missing>`, or the section is deleted if it doesn't apply.

The harness may refuse an edit to a settings file as self-modification unless you ask for that exact change. Bootstrap then hands you the JSON to paste.

## 5. The dials

The default is the strict profile. Each dial relaxes one rule.

| Dial | Default | Other choices | What changes |
|---|---|---|---|
| Git policy | never run state-changing git | ask first; allowed | The first Non-negotiable in `CLAUDE.md`, and `settings.json`: move the `Bash(git ...)` entries from `deny` to `ask`, or remove them |
| File approval | ask before every file change | ask only outside a free zone; free inside the project | The first bullet of "File-change approval" in `CLAUDE.md` |
| Environments | table and rule kept | delete the section (single-environment project) | `CLAUDE.md` only |
| Explanations | verdict, then reasoning | verdict only | The "Explanations" section of `CLAUDE.md` |

The other Non-negotiables are project facts, not dials: fill each bullet or delete it.

## 6. Permission lists

- **Where.** `permissions.deny` (never run) and `permissions.ask` (run only with approval each time) in `.claude/settings.json`. Rules from every settings scope combine, and deny is checked before ask. Your user-level `~/.claude/settings.json` lists also apply; the project list is a portable baseline for machines that lack them.
- **Matching is on command text.** `Bash(git push:*)` is a prefix pattern. `git -C <path> push` slips past prefix patterns (confirmed for `branch` in the originating setup), so each git subcommand has three entries: the prefix form, the bare `git -C * <cmd>` form, and `git -C * <cmd> *`. The bare form is untested there and harmless.
- **Not covered.** `git -c key=value <cmd>`, `--git-dir`, `--work-tree`, and shell indirection (`sh -c`, `xargs`, scripts that call git). These are held only by `CLAUDE.md`. Only a PreToolUse hook that inspects the command could close them; this kit doesn't include one.
- **Reads and writes that look identical.** Some tools run a read or a write with the same command shape (an API client that takes a SQL string, `gh api`). Permissions can't tell them apart, so put them under `ask`, where a human reads each call, not under `deny`.
- **Adding your stack's verbs.** Examples, not a complete list. Confirm each against your tool's real subcommands (`<tool> <group> --help`): a pattern for a verb that doesn't exist matches nothing and protects nothing.

| Stack | Usually `deny` (never run) | Usually `ask` (approve each call) |
|---|---|---|
| Terraform / OpenTofu | `terraform apply`, `terraform destroy` | `terraform import`, `terraform state` |
| Kubernetes / Helm | `kubectl apply`, `kubectl delete`, `helm install`, `helm upgrade` | `kubectl rollout`, `kubectl scale` |
| Packages / images | `npm publish`, `twine upload`, `docker push` | `docker system prune` |
| GitHub CLI | `gh pr` (already in the kit), `gh release create`, `gh workflow run` | `gh api` |

## 7. Verify

1. `grep -rn "<<" CLAUDE.md .claude/workflow.config.json` returns nothing, or every hit is a deferred item you agreed to.
2. `python .claude/hooks/session_start.py --text` lists your guides' headings and the newest notes, with no "Setup problems" block.
3. Both JSON files parse: `python -c "import json; json.load(open('.claude/settings.json')); json.load(open('.claude/workflow.config.json'))"`.
4. Start a new session. The orientation block should appear at the start.
5. The skill list shows `session-note`, `session-review`, `tooling-audit`, and `project-bootstrap`, and no `_template`.
6. If the git policy is "never": ask Claude to run `git -C . branch --list`. It must be refused. If it runs, the rule doesn't match; add the exact form to `deny`.

## 8. Daily use

- **Start.** Read the orientation block, open the guide section for the task, and check the notes for the topic.
- **Work.** `CLAUDE.md` governs. By default Claude asks before any file change and says what each operation will not do.
- **Checkpoints.** `/session-note` when a working session ends. `/session-review` when a task wraps up or before `/compact`.
- **Occasionally.** `/tooling-audit` when `CLAUDE.md` or `MEMORY.md` feels heavy, or every few weeks. It only reports.
- **Where things go.**
  - `CLAUDE.md`: rules that must load every session. Keep it short.
  - Guides: project conventions and gotchas, read on demand.
  - Session notes: a dated log of where things stand.
  - Memory: facts about you and how to work with you, plus context that can't be derived from the repo.

## 9. Customizing

- **Add a guide.** Put its path (relative to the project root) in `guides` in `.claude/workflow.config.json`.
- **Tune the hook.** `notes_recent` (how many notes to list), `heading_depth`, and `max_headings_per_guide`. When a guide has more headings than the cap, the hook drops to a shallower level instead of cutting off the end.
- **Move the notes folder.** Change `notes_dir` and create the folder.
- **Add a skill.** Copy `.claude/skills/_template/` to `.claude/skills/<name>/`, rename `SKILL.template.md` to `SKILL.md`, fill it in, and delete the guidance comment at the top so the frontmatter is the first line.
- **Change a dial later.** Edit `CLAUDE.md` and `settings.json` together so they stay in step.

## 10. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| No orientation block at session start | The hook isn't running: `python` and `python3` both missing, invalid JSON, or an unsupported shell | Run the hook by hand (section 7, step 2); check `python --version`; confirm `settings.json` parses; start a new session |
| "guide not found" | A `guides` path is wrong | Fix the path, relative to the project root |
| "notes folder not found" | `notes_dir` is wrong or the folder is missing | Create it or fix the config |
| A guide shows fewer headings than expected | The cap dropped it to a shallower level | Raise `max_headings_per_guide` |
| A deny rule doesn't fire | The pattern doesn't match that command form | Probe with a read-only form and add the exact form |
| Claude refuses to edit `settings.json` | The self-modification guard | Paste the JSON Claude gives you, or ask for that exact change explicitly |
| `lint_memory.py` can't find the memory folder | The derived folder name differs | Pass `--memory-dir` with the path named in Claude's system prompt |
| The installer reports `CONFLICT` | The file exists and differs | Run the printed `diff -u` and merge by hand |

## 11. Keeping the kit and projects in step

Each project owns its copy; nothing updates automatically. To see how a project has drifted, run a dry run against it: `SAME` and `CONFLICT` show where, and `diff -u` shows how. When a project teaches you something that applies everywhere, port it to the kit by hand in generic wording, with no project specifics.

## 12. Before sharing the kit

The kit is meant to carry no client, company, or personal information. Check that before it leaves your machine, and again after you port anything back from a project.

```
python scripts/leak_scan.py                       # scans the kit it lives in
python scripts/leak_scan.py --strict              # the same, but review items fail too
python scripts/leak_scan.py --publish             # the full check, including git: run before every push
```

`--publish` is the strictest mode. It fails on review items too, and it inspects git: the effective commit identity, every commit's author, committer and message, every change in the whole history, and the remote URLs. A commit email that isn't a GitHub noreply address fails. Run it after the first commit and before every push; before a repository exists, use `--strict`.

If your own GitHub handle contains one of your terms (your name, say), `--publish` fails on it in the identity, the author and committer, and the remote URL. Pass `--allow-handle YourHandle` to accept that exact handle there. It applies to git metadata only: files, history changes and commit messages are still checked in full, and a longer or spaced variant of the handle still fails.

It checks file contents, file and folder names, and binary files and archives (docx, xlsx and zip files are opened and searched):

- **FAIL** (exit code 1): private keys and API tokens, emails, UNC paths, home-folder paths, cloud storage, tenant, SharePoint and DevOps hostnames, UUIDs, your OS user name, home folder, host and domain, and every term in your terms file.
- **REVIEW** (printed; exit code 0 unless you pass `--strict` or `--publish`): dates, ticket-style ids (letters, a hyphen, digits), id-shaped tokens (letters followed by several digits), long hex strings (possible tokens), IP addresses, and any binary file. They are often harmless, but they are the usual shape of copied incident detail.

The scanner can't know which names are sensitive, so it refuses to run without your terms (exit code 2; `--no-terms` runs the patterns alone). Put one term per line in `~/.claude-kit-terms.txt`, or pass `--terms`. List clients, companies, colleagues, projects, products, internal hosts and domains, key or token prefixes, and ticket prefixes. Lines starting with `#` are comments.

Matching ignores case and accents. A term of eight or more characters also ignores punctuation and spaces between its characters (`acmecorp` matches `Acme-Corp`, `Acme Corp` and `A.c.m.e.c.o.r.p`), and a term made of several words matches with or without separators. A shorter term only ignores `-`, `_` and `.` between characters, so common words can't match across a space; list spaced variants such as `acme corp` as terms of their own. Terms still match inside longer words, so if a term keeps turning up in ordinary words (one that is a piece of a common word), replace it with a more specific one. Keep the terms file outside the kit and outside every project, because it is itself a list of the names you are protecting.

Secrets are masked in the output (first four characters only). A clean scan means none of your listed terms or patterns appear. It doesn't prove nothing sensitive is there, so read anything new before you share it. Git history is permanent: scan before the first commit, and if a leak ever reaches a commit, don't fix it with a later one. Rebuild the repository from clean files instead.

## 13. Uninstall

Delete the paths in section 1; the installer keeps no manifest. Memory Claude wrote lives under `~/.claude/projects/<project>/memory`, not in the project.
