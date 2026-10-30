---
name: feedback-prove-scope-with-a-diff
description: "When asked 'did you only touch X?', answer with a diff against the last known-good version, not a restated list"
metadata:
  type: feedback
---

After an edit, a question like "so you only changed X, nothing else?" deserves an independently checkable answer.

**Why:** Re-reading your own edit summary or restating what you intended only repeats your belief. A diff shows everything that changed, including things you didn't enumerate: a shifted expression, a comment, whitespace, an unrelated line.

**How to apply:** Run a read-only diff of the file against the previous commit or the saved original, and report it plainly. Say which hunks match the request and flag any that don't. Do the same unprompted when a change touched a file that has other readers, and list exactly which files you touched.
