---
name: feedback-modified-since-read-means-another-session
description: "An edit failing with 'modified since you last read it' on a memory file usually means another session is writing; re-read, don't overwrite"
metadata:
  type: feedback
---

If an edit to a memory file fails with "file has been modified since you last read it", treat it as a signal, not a glitch.

**Why:** Another concurrent session on the same account is probably writing the same file. What it added may be noise, or an independent, converging answer to the question you're working on, or genuinely new information worth reading before you write.

**How to apply:** Re-read the file immediately and look at what changed. Merge your change into the new content, or drop it if it's now redundant. Don't force an overwrite. If memory keeps changing under you, tell the user, since two sessions may be working on the same thing.
