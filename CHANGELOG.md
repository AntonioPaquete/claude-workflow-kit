# Changelog

The version a project was installed from is in its `.claude/workflow-kit-version`. To bring a project up to date, run the installer as a dry run against it, merge what this file lists, then put the new version in that file.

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
