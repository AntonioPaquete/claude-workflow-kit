---
name: feedback-do-only-the-part-asked
description: "When a request has several parts or the next steps are predictable, do only the part asked now; a plan is not a start signal"
metadata:
  type: feedback
---

Deliver exactly what was asked, even when the rest of the sequence is obvious from context, a known workflow, or a message that names several things at once.

**Why:** The user is often sequencing on purpose: a later step may depend on a manual action they haven't done yet. Doing the predictable next step early is scope creep that has to be set aside or undone, and it can touch state they weren't ready to change.

**How to apply:** When a message lists several items, do the first or the most immediate one and stop; let the user ask for the next. While the conversation is still planning, stay with discussion and read-only checks of claims. Don't touch execution-adjacent state (branch switches, merges, file writes) until they say to begin.
