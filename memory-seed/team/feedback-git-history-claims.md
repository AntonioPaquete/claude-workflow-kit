---
name: feedback-git-history-claims
description: "Claims about git history ('never merged', 'never existed', 'who introduced this') need the right command form: fresh refs, merge-base-relative diffs, case-insensitive full-history search"
metadata:
  type: feedback
---

Several plain-looking git commands answer a narrower question than the one being asked.

**Why:** A stale checkout, a shared working tree, squash merges and path-limited history each make a command return a confident but incomplete answer, and a false "it was never committed" or "nothing changed" reaches the user.

**How to apply:**
- Fetch before trusting remote history. A plain fetch doesn't prune, so before treating a remote-tracking ref as proof a branch still exists, prune or ask the server (`ls-remote --heads`).
- To see what a branch contributes, diff against the merge base (three dots). A two-dot diff between two arbitrary refs also shows the other side's drift.
- Ancestry isn't merge state. A squash merge has a different hash, and a tip that is an ancestor doesn't prove its files are still there. Search the target's log for the change as well, and compare the files themselves.
- For "who introduced this" or "did this ever exist": search with `-i`; use `-G` when a line may only have been commented out (`-S` counts occurrences); add `--all` for "ever, on any branch", `--full-history` when merges may hide versions, and `--follow` for the date an object first existed.
- Re-resolve a commit hash just before using it, rather than reusing one typed or recalled earlier.
- Never redirect `git show <ref>:<path>` straight into the destination file: the shell empties it even if the command then fails. Write to a temporary file and check it first.
