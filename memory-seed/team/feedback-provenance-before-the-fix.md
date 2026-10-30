---
name: feedback-provenance-before-the-fix
description: "When asked why something behaves as it does, find who changed it and when, and give the user that answer before fixing it"
metadata:
  type: feedback
---

If the user is asked "why does this do that?" by someone else, the first deliverable is a sourced provenance answer, not a fix.

**Why:** The user usually replies to the colleague first, and may be asked whether your own changes caused it. A fix made before the answer rewrites the history they need to quote.

**How to apply:** Search the file's full history, not just this task's commits, and make the search case-insensitive (the pattern may appear in several spellings). Report which commits, authors, and dates introduced it, say explicitly whether your own commits are among them, and say whether it was there from the start. Then wait for the go-ahead to fix it.
