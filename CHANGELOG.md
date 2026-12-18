# Changelog

The version a project was installed from is in its `.claude/workflow-kit-version`. To bring a project up to date, run the installer as a dry run against it, merge what this file lists, then put the new version in that file.

## 1.4.0

Three fixes. What a project merges, in order of importance:

- **Git guard: every `gh` command.** The guard checked only `gh pr` and `gh api`, so `gh release create`, `gh workflow run` and `gh repo delete` ran without an objection although CLAUDE.md forbids releases and job runs. It now knows which `gh <group> <action>` forms only read (`GH_READS`) and counts everything else as a change, including `gh` aliases and extensions, as it already did for git. It also reads joined short options of `gh api` (`-ftitle=x`, `-iX DELETE`), which used to pass. Reads keep passing, `gh pr ls` and `gh <command> --help` now included. New denials to expect: `gh issue create`, `gh run rerun`, `gh run download`, `gh repo clone`, `gh auth token`. Merge: replace `git_guard.py`.
- **`transcript_calls.py`: missed calls.** The list could say "0" after a real push. It missed a verb at the end of a subshell or `$(...)` (`(cd repo && git push)`), calls behind a wrapper with options (`timeout 600 terraform apply`, `sudo -u x git push`, `npx`, `uv run`), `bash -lc '...'`, a verb with an attached redirection, a continued line, a command after a lone `&`, a quoted program path with a space in it, the Monitor tool, and everything a subagent ran (its transcript is a separate file). All are read now. Each command also goes through the project's `git_guard.py`, and what only the guard recognizes (`gh`, `eval`, `python -c`, `git clone`, ...) is listed apart, so the list is never shorter than what the guard would stop; a test runs the guard's whole list of blocked commands through it. A block by the guard shows as DENIED, not ERROR. Merge: replace the script, and the edit in `session-note/SKILL.md` step 3. It works with an older guard, but then sees less of `gh`.
- **`doctor_scan.py`: secrets in the output.** `cfg` printed the rules of `settings.local.json` and hook commands with their arguments, and `transcripts` printed the first two words of a denied command, so a token in a header or in `TOKEN=... command` reached the terminal and the transcript. Commands are now cut to the program and its known subcommand (`Bash(curl ...)`, `python ... notify.py`); rules that can't hold a secret (`Bash(git log:*)`, `Bash(*)`, file rules, WebFetch domains) are still printed whole. `--examples` still prints full denied commands, on request. Merge: replace the script, and the edit in `tooling-audit/SKILL.md` step 1.
- **Tests** for each fix, and one existing test no longer fails where PyYAML is installed for the whole system (`-I` hides only a user install).

## 1.3.1

Kit tooling and docs only: nothing under `template/` changed except the version file, so projects have nothing to merge beyond recording the new version.

- **README: "Let Claude drive the install".** A paste-ready prompt for setting a project up with Claude Code, and the order that works: the kit in its own folder next to the project, the session started in the project (a session started in the kit folder doesn't load the project's `.claude/`), the kit added with `/add-dir`, then a dry run, then `/project-bootstrap` (with `/reload-skills`, or the skill's `SKILL.md`, as the fallback).
- **Installer warning.** `install.py` now warns when the kit folder is inside the target, at any depth (the kit's `tests/` and `scripts/leak_scan.py` would sit in the project and could be committed with it). It is a warning, not a refusal: the plan is still printed and `--apply` still works. A target inside the kit is still refused, as before. SETUP_GUIDE section 3 says so, and the installer's "Next:" text now adds that `/reload-skills` lists `/project-bootstrap` if it isn't shown right after the install.
- **Tests** for both depths, dry run and `--apply`, and for no warning when the kit is outside.

## 1.3.0

Three scripts ported back from a project that uses them daily, each rewritten to carry nothing of that project. All three are new files under `template/.claude/skills/`: a project that never runs them loses nothing. What a project merges, in order of importance:

- **`session-note/scripts/transcript_calls.py`.** Lists the shell commands a Claude Code session really ran: every call that starts with a state-changing git verb, or with a command name you pass with `--watch` (the deploy, cloud or database CLI your CLAUDE.md protects), with its outcome (ran, denied or error). Built for the "who ran what" line of a session note: it reads the transcript as JSON, so reminder text and quoted handover blocks are not mistaken for calls, and it refuses to vouch for "none found" unless `--control` (a command you know ran) matches. Has a `--selftest`. `session-note/SKILL.md` step 3 now says when to use it.
- **`tooling-audit/scripts/doctor_scan.py`.** Read-only data for an audit or a `/doctor` run: `cfg` (settings cascade and MCP files: parse check, key names and counts, never values), `skills` (would each SKILL.md's frontmatter load), `transcripts`, `resident`, `rules` and `cost` (what Claude Code actually keeps loaded, tool and denial counts, whether a path-scoped rule loaded when a matching file was touched, the per-run cost of a skill), and `sections` (bytes per heading). Defaults chosen for a shared kit: transcripts are read for this project only (`--all-projects` widens it) and denied command text is printed only with `--examples`. PyYAML is used when installed; otherwise a built-in parser checks the subset skill files use and errs toward flagging. The transcript modes read fields Claude Code does not document and can stop matching after an update, so a count of 0 is a reason to check the script, not proof. `tooling-audit/SKILL.md` steps 1 and 4 now call it.
- **`tooling-audit/scripts/recut_check.py`.** After rewriting a memory file, shows what the new file lost: `[[links]]`, dated note filenames, hashes, URLs, comma numbers, versions and frontmatter keys (`--ids REGEX` adds a project-specific pattern such as a ticket id; exit 1 means something is missing). `tooling-audit/SKILL.md` step 4 now names it in the re-cut bullet.
- **Tests** for all three (33 new; the suite is 89 tests): the transcript reader against synthetic sessions, the audit scanner's parser against hand-written cases and, when PyYAML is installed, 6,000 random values, and the re-cut checker's token classes and exit codes. Merge: the three scripts, the three skill edits and the three test files.

## 1.2.0

Ported back from a project that has used the kit's ancestor for several more weeks. What a project merges, in order of importance:

- **CLAUDE.md: approval rule reversed.** The bullet "a 'yes' to an itemized proposal covers the items you recommended doing" is replaced. A literal "all", "everything" or "apply all" now covers every item, including ones tagged "your call" or "skip", because a recommendation to skip is advice and not an exclusion the user wrote; the user excludes items in words. Items that can't be done yet, aren't Claude's to perform, or offer options without a recommendation stay out of scope. Merge: one bullet under "Scope of an approval".
- **Git guard.** `merge-tree` is now read-only (it only previews a merge), so `git merge-tree --write-tree a b` and the legacy three-argument form pass instead of being denied. Merge: one word in `READ_ONLY` in `git_guard.py`, plus the comment above it; a test in `tests/test_git_guard.py`.
- **Memory lint.** `lint_memory.py` understands an archive index: a memory file whose name contains `index` and `archive` and lists the entries moved out of `MEMORY.md`; those entries count as indexed (before, a project using one got a false "not in MEMORY.md" for every archived entry). It now also flags control bytes in memory files and notes, and a `MEMORY.md` longer than Claude Code loads at session start (the first 200 lines or 25 KB). The manifest covers `.claude/rules/` and `.sh`, `.ps1`, `.sql` and `.toml` files, and always prints LF, so a stored manifest compares equal on Windows. Merge: replace the script.
- **Session start hook.** New config key `max_output_chars` (default 9000). Claude Code caps hook output at 10,000 characters and shows Claude only a 2,000-character preview of anything longer, so the hook now trims itself, first to shallower headings, then to fewer notes, and says so under "Setup problems". Merge: replace `session_start.py` and add the key to `workflow.config.json`.
- **Path-scoped rules.** New `.claude/skills/_template/RULE.template.md`; SETUP_GUIDE section 9 and the troubleshooting table explain `.claude/rules/` and its traps (a rule without a working `paths:` block loads every session; globs are relative to the folder holding `.claude/`); `tooling-audit` covers rules.
- **Where to install.** SETUP_GUIDE section 3 describes the two layouts (the repository itself, or a workspace folder above it, which keeps notes and tooling from being committed by accident). `project-bootstrap` asks which one and can add the notes folder to `.gitignore`.
- **`tooling-audit` skill.** Keeping `MEMORY.md` within what loads (the archive index), measuring the hook's output length, and counting always-loaded rules as CLAUDE.md text.
- **Memory seeds** (new installs only): `core/` gains `feedback-sweep-new-checks-over-real-data` and `feedback-dont-infer-dependencies-from-step-order`; `team/` gains `feedback-git-history-claims`. Packs are now 12, 6 and 6.
- **Tests** for each change above.

## 1.1.1

Kit tooling only: nothing under `template/` changed except the version file, so projects have nothing to merge beyond recording the new version.

- **Leak scan, website merges.** `noreply@github.com`, the committer GitHub records for merges made on its website, is accepted as a noreply address (in git metadata and in files). With `--allow-handle`, a name that is the handle written with spaces, accents or other capitals (the profile name GitHub uses as the author of website merges) counts as the handle, and the handle is accepted as an owner path in commit messages ("Merge pull request #1 from Handle/branch"). Elsewhere in messages, files and history it is still checked in full.
- **Tests** for website merges, profile names and handles elsewhere in a message.

## 1.1.0

- **Git guard.** New PreToolUse hook, `.claude/hooks/git_guard.py`, registered for `Bash|PowerShell|Monitor`. It finds git and `gh` calls in any form (chains, subshells, `$(...)`, `sh -c`, `pwsh -Command` including encoded commands, `eval`, wrappers, `find -exec`, `python -c` one-liners, global options such as `-C`, `-c` and `--no-pager`) and acts on the new `git_policy` key in `workflow.config.json`: `never` denies, `ask` forces a prompt, `allowed` stands aside. Unknown subcommands and aliases count as changes.
- **Deny list.** Added `rm`, `mv`, `am` and `update-ref`. Moved `branch`, `tag`, `stash` and `gh pr` to the guard, which tells their read forms (`branch --list`, `stash list`, `gh pr view`) from their write forms, so reads are no longer blocked.
- **CLAUDE.md.** Folded in five rules that were memory seeds, because they apply every session: a fully specified instruction is the go-ahead; how to read an itemized "yes" and an instruction with two readings; answer "did you only change X?" with a diff; hand over a commit message unasked; re-check memory at the point of use. The git rule now names the read-only forms and the guard.
- **Memory seeds.** Split into `core/` (10), `team/` (5) and `data/` (6) packs. Merged the two "check before asserting a negative" seeds into one and removed the five folded into CLAUDE.md. Bootstrap proposes packs instead of offering every seed.
- **Installer.** Records the kit version in `.claude/workflow-kit-version` on a fresh install, holds it back (`HOLD`) in an existing project, and reports the project's version against the kit's. Prints "none" when no placeholders are left.
- **Session start hook.** States the guard's policy and reports an invalid `git_policy` or a missing guard.
- **Leak scan.** `--allow-auto` drops an automatic name that is an ordinary word; generic parts of default machine names (`laptop`, `desktop`) are skipped; automatic names are now also checked in git identity, commits and remotes, and printed at the start of each run; the diff marker at the start of each history line is dropped before scanning, so a decorator line such as `@unittest.skipUnless` isn't read as an email.
- **Tests.** A standard-library suite in `tests/` covers every script and lints the seeds.
- **Docs.** SETUP_GUIDE covers the guard, the PowerShell tool, Git Bash on Windows, versioning and tests.

## 1.0.0

The first version, before versions were recorded.
