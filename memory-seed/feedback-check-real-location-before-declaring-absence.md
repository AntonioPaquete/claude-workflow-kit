---
name: feedback-check-real-location-before-declaring-absence
description: "Before saying something doesn't exist, search where it would actually live; a repo or your notes can't prove an absence"
metadata:
  type: feedback
---

"There is no X" is only as good as the places you searched.

**Why:** A repository and your own notes show what the team did with a document, not whether it exists. Specs, mappings, and business-side files are often kept outside the repo, so a repo-only search can never prove one is absent. Absence of evidence from the wrong source is not evidence of absence.

**How to apply:** For "do we have X?", first work out where X would be stored (a shared drive, a ticket, a registry, a service) and look there, or ask the user for the path if you don't know it. Report what you searched. If you could only search the repo, say "not in the repo", not "doesn't exist".
