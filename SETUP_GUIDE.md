# Setup guide

How to install the kit into a project, finish the setup, check that it works, and use it day to day. Read it once, then use it as a reference.

## 1. What you get

| Installed path | What it is | Edit it? |
|---|---|---|
| `CLAUDE.md` | Working rules for Claude in this project: non-negotiables, approval rules, verification habits. Starts as a skeleton full of `<<PLACEHOLDERS>>`. | Via `/project-bootstrap`, then whenever a rule changes |
| `.claude/settings.json` | The SessionStart and PreToolUse hooks and the permission deny/ask lists. With the git guard, the only parts of the setup the harness enforces. | Via bootstrap; by hand to add commands |
| `.claude/workflow.config.json` | Hook settings: the git policy, which guides to list, where notes live, output caps. | Yes |
| `.claude/hooks/session_start.py` | Puts the git guard's policy, guide headings and the newest session notes into each session's context. | Rarely |
| `.claude/hooks/git_guard.py` | Checks every shell command before it runs and stops state-changing git and `gh` commands in any form, per `git_policy` (section 6). | Rarely |
| `.claude/workflow-kit-version` | The kit version this project was installed from (section 11). | When you port a newer kit |
| `.claude/skills/session-note/` | `/session-note`: writes the end-of-session log entry. Includes `scripts/transcript_calls.py`, which lists the commands a session really ran. | Rarely |
| `.claude/skills/session-review/` | `/session-review`: decides what from a session becomes memory or a guide change. | Rarely |
| `.claude/skills/tooling-audit/` | `/tooling-audit`: a report on stale, redundant, or bloated CLAUDE.md, guides, memory, and skills. Includes `scripts/lint_memory.py`, `scripts/doctor_scan.py` and `scripts/recut_check.py`. | Rarely |
| `.claude/skills/project-bootstrap/` | `/project-bootstrap`: the interview that fills in the blanks. Used once. | No |
| `.claude/skills/_template/` | `SKILL.template.md` and `RULE.template.md`: starting points for your own skills and path-scoped rules. Neither is a skill or a rule while it sits here. | Copy one |
| `.claude/rules/` | Optional, created by you and not installed: short rules that load only when Claude touches matching files (section 9). | Yes |
| `Session Notes/README.md` | The notes conventions. Also keeps the folder present so the hook doesn't report it missing. | No |
| `.claude/guide-skeletons/` | Heading-only guide skeletons that bootstrap can copy into place. Temporary. | Delete after use |
| `.claude/memory-seed/` | Starter memories in three packs (`core`, `team`, `data`) that bootstrap offers to write into Claude's memory. Temporary. Installed only if the kit has a `memory-seed/` folder. | Delete after use |

## 2. Requirements and platform notes

- **Python 3.9+** on PATH as `python` or `python3`. The installer and the hook use only the standard library.
- **Hook shell.** The hook commands use shell syntax (`||`, `$CLAUDE_PROJECT_DIR`), so they need a bash-like shell. On Windows, Claude Code runs hooks in Git Bash and falls back to PowerShell only when Git Bash isn't installed; install Git for Windows. Without Git Bash, switch each hook to exec form, which runs the script with no shell: `"command": "python", "args": ["${CLAUDE_PROJECT_DIR}/.claude/hooks/git_guard.py"]` (and the same for `session_start.py`). Confirm on your machine with the checks in section 7.
- **PowerShell tool.** On Windows with Git Bash, Claude Code turns its PowerShell tool off for the session when a `Bash(...)` deny rule exists, because Bash rules don't restrict PowerShell. If you turn the tool back on (`CLAUDE_CODE_USE_POWERSHELL_TOOL=1`), the deny list no longer covers what Claude runs there; the git guard still does, since it matches `Bash|PowerShell|Monitor`. Add `PowerShell(git push *)`-style deny rules too if you want the harness layer as well.
- **Line endings.** Kit files are LF. Use `--crlf` for CRLF repos. Re-running the installer without it still reports `SAME`, because the comparison ignores line endings.
- **Long paths on Windows.** The 260-character path limit breaks long note filenames with an `ENOENT` that doesn't mention length. Keep project paths short.
- **When the hooks run.** The SessionStart hook ran at session start and again on resume and after compaction in the originating setup. The git guard runs before every Bash, PowerShell and Monitor tool call.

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
| `HOLD` | `.claude/workflow-kit-version` in a project that already has a `CLAUDE.md`: record the version by hand once you've merged the kit's changes (section 11). |

The installer never overwrites or deletes anything, and refuses a target inside the kit. In the other direction it only warns: if the kit folder is inside the target, the kit's own files (`tests/`, `scripts/leak_scan.py`) would sit in your project and could be committed with it, so keep the kit next to the project. Options: `--crlf`, `--no-seed`, `--no-guides`. Exit code 0 is clean, 1 means conflicts were reported, 2 means an error.

**Installing into an existing project.** An existing `CLAUDE.md` or `.claude/settings.json` shows as `CONFLICT`; the rest is still created. For each conflict the installer prints a `diff -u` command. Merge by hand. For `settings.json`, copy the SessionStart and PreToolUse hooks and the `permissions.deny` entries into your file. For `workflow.config.json`, add the keys yours lacks, such as `git_policy`.

**Where to install.** The target folder receives `CLAUDE.md`, `.claude/` and `Session Notes/`. Decide whether that folder is the git repository itself or a workspace folder that contains it.

- *The repository itself.* Rules, hooks and skills can be committed and shared with the team. Session notes, and anything else that carries client or employer detail, will be committed too unless you add `Session Notes/` to `.gitignore`.
- *A workspace folder above the repository.* Notes, rules and personal tooling can't be committed by accident, and the repository stays free of tooling. The costs: Claude's git commands usually run with `-C <repo>` (the deny rules and the guard cover that form), and the `paths:` globs in rules start with the repository folder's name (section 9). Prefer this layout for client or employer repositories.

Bootstrap asks which layout you chose.

## 4. Bootstrap

In the project, start Claude Code and run `/project-bootstrap`. It:

1. lists the blanks and reads the repo (README, manifests, CI config) to propose values, tagged `[from <file>]` or `[guess]`;
2. asks only what the repo can't tell it: environments, who deploys, protected systems, the dials, which memory-seed packs fit, and the exact commands in your stack that deploy or write;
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
| Git policy | never run state-changing git | ask first; allowed | The first Non-negotiable in `CLAUDE.md`; `git_policy` in `workflow.config.json` (`never`, `ask`, `allowed`: the guard denies, forces a prompt, or stands aside); and `settings.json`: move the `Bash(git ...)` entries from `deny` to `ask`, or remove them |
| File approval | ask before every file change | ask only outside a free zone; free inside the project | The first bullet of "File-change approval" in `CLAUDE.md` |
| Environments | table and rule kept | delete the section (single-environment project) | `CLAUDE.md` only |
| Explanations | verdict, then reasoning | verdict only | The "Explanations" section of `CLAUDE.md` |

The other Non-negotiables are project facts, not dials: fill each bullet or delete it.

## 6. Permission lists and the git guard

Two layers keep git (and `gh`) from changing state. Neither is a security boundary on its own: the real wall is access control on the systems themselves.

- **Deny rules** (`permissions.deny` in `.claude/settings.json`) hold the git verbs that only ever change state: push, commit, merge, rebase, pull, checkout, switch, reset, add, cherry-pick, revert, restore, clean, rm, mv, am, update-ref. Each has three entries: the prefix form, the bare `git -C * <cmd>` form, and `git -C * <cmd> *`, because a prefix rule doesn't match `git -C <path> push`. Rules from every settings scope combine, deny is checked before ask and allow, and an allow rule can't carve an exception out of a deny. Deny rules hold even with hooks turned off.
- **What deny rules miss.** They match the command text after Claude Code splits `&&`, `;` and `|` chains and strips a few wrappers (`timeout`, `nice`, `nohup`, bare `xargs`). So `git -c k=v push`, `git --no-pager push`, `git 'push'`, `/usr/bin/git push` and `sh -c "git push"` slip past, and verbs with both read and write forms (`branch`, `tag`, `stash`, `config`) can't be denied without also blocking `git branch --list`.
- **The git guard** (`.claude/hooks/git_guard.py`, a PreToolUse hook on `Bash|PowerShell|Monitor`) reads the whole command and finds every git and `gh` call in it: in chains, subshells and `$(...)`, inside `sh -c`, `pwsh -Command` (encoded commands included) and `eval`, after `env`, `sudo`, `timeout`, `xargs` or `find -exec`, and in `python -c` or `node -e` one-liners. It tells read forms from write forms for `branch`, `tag`, `stash`, `config`, `worktree`, `submodule`, `remote`, `reflog`, `notes`, `apply`, `fetch` (a `src:dst` refspec writes) and every `gh` command: `gh release view` or `gh run list` pass, while `gh release create`, `gh workflow run`, `gh repo delete` and any `gh` alias or extension it doesn't know count as changes. It allows `-c` only for a few display keys, since an inline `-c alias.x=push` can rename anything, and it treats any subcommand it doesn't know, including your aliases, as a change. Its decision follows `git_policy`: `never` denies with a reason that tells Claude to hand the command over, `ask` forces a permission prompt even in auto mode, `allowed` does nothing. A hook's deny holds in every permission mode, including `bypassPermissions`. To see a verdict: `python .claude/hooks/git_guard.py --check "<command>"`.
- **Still not covered.** A script or tool that runs git itself (`python release.py`, `make publish`, a `.ps1` file), a command reached through a shell function or a PATH wrapper with another name, text piped or fed to a shell (`echo "git push" | sh`), and everything the guard can't see because hooks are disabled (`disableAllHooks`) or Python is missing. In those cases only the deny rules and `CLAUDE.md` hold. If a failed hook would let a command through, you can add `"onFailure": "block"` to the guard's entry (Claude Code v2.1.295 or later) so that a guard that can't run blocks the command instead.
- **Reads and writes that look identical.** Some tools run a read or a write with the same command shape (an API client that takes a SQL string, `gh api`). Rules can't tell them apart, so put them under `ask`, where a human reads each call, or teach a guard like this one the difference.
- **Adding your stack's verbs.** Examples, not a complete list. Confirm each against your tool's real subcommands (`<tool> <group> --help`): a pattern for a verb that doesn't exist matches nothing and protects nothing.

| Stack | Usually `deny` (never run) | Usually `ask` (approve each call) |
|---|---|---|
| Terraform / OpenTofu | `terraform apply`, `terraform destroy` | `terraform import`, `terraform state` |
| Kubernetes / Helm | `kubectl apply`, `kubectl delete`, `helm install`, `helm upgrade` | `kubectl rollout`, `kubectl scale` |
| Packages / images | `npm publish`, `twine upload`, `docker push` | `docker system prune` |
| GitHub CLI | Nothing needed while the guard runs: it stops every `gh` command that changes something. As a second layer for when Python is missing: `gh release create`, `gh workflow run`, `gh repo delete` | `gh api` (the guard already stops its write methods) |

## 7. Verify

1. `grep -rn "<<" CLAUDE.md .claude/workflow.config.json` returns nothing, or every hit is a deferred item you agreed to.
2. `python .claude/hooks/session_start.py --text` shows `Git guard: on, git_policy = ...`, your guides' headings and the newest notes, with no "Setup problems" block. `python .claude/hooks/git_guard.py --check "git -c x=y push"` prints `DENY` when the policy is `never`.
3. Both JSON files parse: `python -c "import json; json.load(open('.claude/settings.json')); json.load(open('.claude/workflow.config.json'))"`.
4. Start a new session. The orientation block should appear at the start.
5. The skill list shows `session-note`, `session-review`, `tooling-audit`, and `project-bootstrap`, and no `_template`.
6. If the git policy is "never": ask Claude to run `git -C . tag -d no-such-tag`. The guard must refuse it. If it runs (and fails, since the tag doesn't exist), the guard isn't running: repeat step 2 and check that `python` is on PATH. Then ask for `git -C . branch --list`: it must run, because it only reads.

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
- **Tune the hook.** `notes_recent` (how many notes to list), `heading_depth`, and `max_headings_per_guide`. When a guide has more headings than the cap, the hook drops to a shallower level instead of cutting off the end. `max_output_chars` (default 9000) keeps the whole block under Claude Code's 10,000-character cap on hook output: past that cap Claude sees only a 2,000-character preview. When the block wouldn't fit, the hook shows shallower headings, then fewer notes, and says so under "Setup problems".
- **Move the notes folder.** Change `notes_dir` and create the folder.
- **Add a skill.** Copy `.claude/skills/_template/` to `.claude/skills/<name>/`, rename `SKILL.template.md` to `SKILL.md`, fill it in, and delete the guidance comment at the top so the frontmatter is the first line.
- **Add a path-scoped rule.** Copy `.claude/skills/_template/RULE.template.md` to `.claude/rules/<topic>.md`, set `paths:` to the globs it covers, and delete the guidance comment so the frontmatter is the first line. The rule loads when Claude reads, writes or edits a matching file (or reads one with a single-file `cat` or `head`), which keeps a rarely needed reminder out of every session. Keep each rule to a pointer at the guide section. Globs are relative to the folder that holds `.claude/`: in a workspace above a nested repository, start them with the repository folder's name. A file in `.claude/rules/` without a working `paths:` block loads at the start of every session, so keep no README or half-filled copy there. To check a rule, start a new session, have Claude read a matching file, and ask whether the rule arrived.
- **Change a dial later.** Edit `CLAUDE.md`, `settings.json` and, for the git policy, `git_policy` together so they stay in step.
- **Teach the guard a read-only command.** If it blocks something that only reads, add the subcommand to `READ_ONLY` in `git_guard.py` (a rule to `mixed()` when only some forms read, or the action to `GH_READS` for `gh`), and a case to the kit's `tests/test_git_guard.py`.

## 10. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| No orientation block at session start | The hook isn't running: `python` and `python3` both missing, invalid JSON, or an unsupported shell | Run the hook by hand (section 7, step 2); check `python --version`; confirm `settings.json` parses; start a new session |
| "guide not found" | A `guides` path is wrong | Fix the path, relative to the project root |
| "notes folder not found" | `notes_dir` is wrong or the folder is missing | Create it or fix the config |
| A guide shows fewer headings than expected | The cap dropped it to a shallower level | Raise `max_headings_per_guide` |
| A deny rule doesn't fire | The pattern doesn't match that command form | Probe with a harmless form and add the exact form; the guard should catch it anyway |
| The guard blocks a command that only reads | The subcommand isn't on its read-only list, or it's an alias | `python .claude/hooks/git_guard.py --check "<command>"` says why; use the plain form, or teach the guard (section 9) |
| Every shell command is blocked with "blocking because Git Bash wasn't found" | Windows without Git Bash: the hooks can't run | Install Git for Windows, or switch the hooks to exec form (section 2) |
| Claude refuses to edit `settings.json` | The self-modification guard | Paste the JSON Claude gives you, or ask for that exact change explicitly |
| `lint_memory.py` can't find the memory folder | The derived folder name differs | Pass `--memory-dir` with the path named in Claude's system prompt |
| `doctor_scan.py` says there is no transcript folder for the project | It derives the folder name from the folder holding `.claude/`; Claude was started from somewhere else, or the project moved | Pass `--project <the folder Claude is started from>`, or `--all-projects` to read every project's transcripts. Its message lists the folders it found |
| `transcript_calls.py` exits 1, or lists nothing for a command you know ran | The `--control` text matched no command, so the list can't be trusted; or the call was made inside a script file, through `curl` or an MCP tool, which it doesn't see | Check the control text against the transcript, name the tool with `--watch`, and read the lines it lists before writing "none" |
| "Setup problems" says the session-start output was trimmed | The guides' headings plus the notes list don't fit in `max_output_chars` | List fewer guides, shorten headings, or lower `heading_depth` or `notes_recent`. Claude Code cuts hook output at 10,000 characters, so raising the cap past that doesn't help |
| A rule never loads, or loads every session | The `paths:` globs don't match (they're relative to the folder holding `.claude/`), the frontmatter doesn't parse, or the rule was added in the current session | Fix the globs or the YAML, start a new session, and read a matching file. A rule without a working `paths:` block loads every session |
| The installer reports `CONFLICT` | The file exists and differs | Run the printed `diff -u` and merge by hand |

## 11. Keeping the kit and projects in step

Each project owns its copy; nothing updates automatically. `.claude/workflow-kit-version` records the kit version a project was installed from, and `CHANGELOG.md` lists what each version changed. To see how a project has drifted, run a dry run against it: `SAME` and `CONFLICT` show where, `diff -u` shows how, and new files show as `CREATE`. After merging a newer kit, put its version in that file. When a project teaches you something that applies everywhere, port it to the kit by hand in generic wording, with no project specifics, add a line to `CHANGELOG.md`, and raise the version in `template/.claude/workflow-kit-version`.

## 12. Before sharing the kit

The kit is meant to carry no client, company, or personal information. Check that before it leaves your machine, and again after you port anything back from a project.

```
python scripts/leak_scan.py                       # scans the kit it lives in
python scripts/leak_scan.py --strict              # the same, but review items fail too
python scripts/leak_scan.py --publish             # the full check, including git: run before every push
```

`--publish` is the strictest mode. It fails on review items too, and it inspects git: the effective commit identity, every commit's author, committer and message, every change in the whole history, and the remote URLs. A commit email that isn't a GitHub noreply address fails; `noreply@github.com`, which GitHub records as the committer of merges made on its website, is accepted. Run it after the first commit and before every push; before a repository exists, use `--strict`.

If your own GitHub handle contains one of your terms (your name, say), `--publish` fails on it in the identity, the author and committer, the remote URL, and the merge messages GitHub writes ("Merge pull request #1 from YourHandle/branch"). Pass `--allow-handle YourHandle` to accept it there. A name that is the handle written with spaces, accents or other capitals, as GitHub writes your profile name on website merges (`Jane Doe` for `JaneDoe`), counts as the handle. In commit messages the handle is accepted only as an owner path (`YourHandle/...`); anywhere else in a message, and in files and history changes, it is checked in full, and a longer name (`Jane Doe Smith`) still fails.

It checks file contents, file and folder names, and binary files and archives (docx, xlsx and zip files are opened and searched):

- **FAIL** (exit code 1): private keys and API tokens, emails, UNC paths, home-folder paths, cloud storage, tenant, SharePoint and DevOps hostnames, UUIDs, your OS user name, home folder, host and domain (in files and in git metadata), and every term in your terms file.
- **REVIEW** (printed; exit code 0 unless you pass `--strict` or `--publish`): dates, ticket-style ids (letters, a hyphen, digits), id-shaped tokens (letters followed by several digits), long hex strings (possible tokens), IP addresses, and any binary file. They are often harmless, but they are the usual shape of copied incident detail.

The scanner can't know which names are sensitive, so it refuses to run without your terms (exit code 2; `--no-terms` runs the patterns alone). Put one term per line in `~/.claude-kit-terms.txt`, or pass `--terms`. List clients, companies, colleagues, projects, products, internal hosts and domains, key or token prefixes, and ticket prefixes. Lines starting with `#` are comments.

Matching ignores case and accents. A term of eight or more characters also ignores punctuation and spaces between its characters (`acmecorp` matches `Acme-Corp`, `Acme Corp` and `A.c.m.e.c.o.r.p`), and a term made of several words matches with or without separators. A shorter term only ignores `-`, `_` and `.` between characters, so common words can't match across a space; list spaced variants such as `acme corp` as terms of their own. Terms still match inside longer words, so if a term keeps turning up in ordinary words (one that is a piece of a common word), replace it with a more specific one. Keep the terms file outside the kit and outside every project, because it is itself a list of the names you are protecting.

The automatic names are printed at the top of each run. Generic parts of default machine names (`laptop`, `desktop`, `workgroup`) are skipped. If your user or host name is an ordinary word that floods the report, pass `--allow-auto <name>` to drop it, and list anything that does identify you as a term instead.

Secrets are masked in the output (first four characters only). A clean scan means none of your listed terms or patterns appear. It doesn't prove nothing sensitive is there, so read anything new before you share it. Git history is permanent: scan before the first commit, and if a leak ever reaches a commit, don't fix it with a later one. Rebuild the repository from clean files instead.

## 13. Tests

The kit's scripts have a standard-library test suite. Run it from the kit's root after changing any script:

```
python -m unittest discover -s tests
```

It covers the installer, both hooks, the leak scanner (including git history, when `git` is installed), the memory linter, the transcript reader, the audit scanner (its frontmatter parser is cross-checked against PyYAML when that is installed, and the check is skipped when it isn't) and the re-cut checker, and lints every memory seed. Test sources build secret-shaped strings at run time, so the leak scan of the kit stays clean. The installer never copies `tests/` into a project.

## 14. Uninstall

Delete the paths in section 1; the installer keeps no manifest. Memory Claude wrote lives under `~/.claude/projects/<project>/memory`, not in the project.
