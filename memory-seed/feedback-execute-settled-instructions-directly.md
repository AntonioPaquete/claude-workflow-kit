---
name: feedback-execute-settled-instructions-directly
description: "When the user's message fully specifies the action or a minor decision is already made, do it; don't ask again, escalate, or re-flag"
metadata:
  type: feedback
---

When the user states exactly what to write, or has already made a call on a minor question, that message is the approval. Do it, then show the diff or result.

**Why:** Presenting a "draft, confirm?" step for a fully specified instruction reads as not listening. Turning a simple request into a bigger investigation, or re-raising a decision they've already made, costs time and trust. This is the approval rule read correctly, not an exception to it: the ask already happened in their message.

**How to apply:** If the message names the target and gives the content, write it directly and show the diff afterward. If you see a real concern, flag it once in a line and carry on; don't repeat it after they answer. Take simple requests at face value ("update the local copy" means that, not a redesign). This does not cover a bare "go ahead" to something you proposed, or an ambiguous request: those still need the scope question.
