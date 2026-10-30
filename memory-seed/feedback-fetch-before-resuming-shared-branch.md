---
name: feedback-fetch-before-resuming-shared-branch
description: "When resuming work on a branch others push to, fetch and read the remote log first, before re-deriving anything or writing code"
metadata:
  type: feedback
---

On an actively shared branch, your checkout may be behind commits that already solve what you're about to work on.

**Why:** Without a fresh fetch you can spend real effort re-deriving a fix a colleague has already pushed, and then collide with it. "Colleagues commit here" is a reason to check authorship before claiming "what I built", and also a reason to fetch before starting.

**How to apply:** At the start of resuming, run a read-only fetch, read the remote branch's log, and tell the user what's new (authors, commits, files). Do this before re-reading the spec or writing code, and again if the user says they pulled updates. Never switch branches or merge to do it; read refs only.
