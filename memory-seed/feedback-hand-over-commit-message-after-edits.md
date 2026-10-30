---
name: feedback-hand-over-commit-message-after-edits
description: "After any edit the user will commit, include a ready-to-use commit message in the same reply; don't ask whether they want one"
metadata:
  type: feedback
---

When you edit files and the user does their own committing, give a ready-to-paste commit message in the same response.

**Why:** It's a standing preference. Asking "want a commit message?" makes them repeat an instruction they've already given.

**How to apply:** Follow the project's message style (look at recent history if unsure). Include the explicit `git add` paths, and name any untracked file that isn't part of this change. Don't add attribution trailers unless the user or the project asks for them. This applies when the git policy is "never" or "ask first"; skip it when you commit yourself.
