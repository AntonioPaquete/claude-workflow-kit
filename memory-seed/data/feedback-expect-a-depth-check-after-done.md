---
name: feedback-expect-a-depth-check-after-done
description: "After a 'done' summary, expect a request for more depth; run the depth check first and state exact scope with real counts"
metadata:
  type: feedback
---

Users often test a completion claim by asking for the next layer ("was that thorough?", "so, next steps?", or pasting your summary back with "so this holds?").

**Why:** A reassurance without scope can't be checked, and the next question is likely to find what a first pass skipped: sibling fields, declared types, null counts, claims stronger than their evidence, a caveat that lived only in prose, or sections of a changed document that a change log didn't name.

**How to apply:** Before saying a piece of work is done, run the depth check yourself. Cover the neighbours of what you changed (sibling columns or fields, declared types, NULL and empty counts), read a changed document in full (a change log is a pointer, not a complete diff), and make sure every claim in a summary table is backed by evidence at its stated strength, with any caveat in the table itself. Then state what was and was not covered, with real numbers (files read, rows checked, findings count).
