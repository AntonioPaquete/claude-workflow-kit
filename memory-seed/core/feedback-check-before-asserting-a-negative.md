---
name: feedback-check-before-asserting-a-negative
description: "Before saying something doesn't exist or that you can't or never do it, search where it would actually live, including memory and notes"
metadata:
  type: feedback
---

"There is no X" and "I can't do that here" are only as good as the places you checked.

**Why:** A repository shows what the team did with a document, not whether it exists: specs, mappings, and business-side files often live elsewhere, so a repo-only search can't prove an absence. Likewise, a boundary stated from a general sense of the rules ("that step is manual, so I don't touch it") can contradict what the project's own history records, with explicit instructions. A confident wrong negative costs more trust than a quick check costs time.

**How to apply:** For "do we have X?", work out where X would be stored (a shared drive, a ticket, a registry, a service) and look there, or ask for the path if you don't know it. Before saying "I never" or "I can't", grep memory and the session notes, and look at the available skills and tooling, for precedent; if it exists, follow it and say so. Report what you searched and scope the answer to it: "not in the repo", "I haven't seen this done here", not "doesn't exist" or "I never do this".
