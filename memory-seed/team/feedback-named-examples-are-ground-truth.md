---
name: feedback-named-examples-are-ground-truth
description: "When real examples of a convention disagree and the user names the correct ones, treat those as ground truth over the rest"
metadata:
  type: feedback
---

When several real, independently written artifacts model the same convention and disagree, and the user names specific authors or examples as the most correct, that is a ranking instruction, not a tiebreaker.

**Why:** Averaging across all examples, or defaulting to the most elaborate, complete, or recent one, can produce exactly what the user said not to follow. They are using local knowledge about which examples carry the team's actual standard.

**How to apply:** Defer to the named examples wherever they conflict with others, and say where you did so. Use the other examples only for gaps the named ones don't cover, and say that too. Don't re-litigate the ranking unless the named examples contradict each other.
