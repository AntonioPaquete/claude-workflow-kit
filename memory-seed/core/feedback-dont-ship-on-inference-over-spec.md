---
name: feedback-dont-ship-on-inference-over-spec
description: "If a spec states a literal rule that conflicts with your assumption, implement the spec; mentioning the conflict isn't resolving it"
metadata:
  type: feedback
---

When a requirement states a literal conditional rule and you believe it contradicts the existing design or common sense, don't let your assumption win by default while merely mentioning the conflict.

**Why:** Naming an ambiguity and then acting as if it were settled in your favour is the same mistake as silently picking a reading, just slower. A soft "worth confirming" footnote doesn't undo shipping on your own inference; the gap surfaces later, in someone else's hands.

**How to apply:** Implement every condition the spec states, as written. If a condition truly conflicts with something, hold that part of the change and ask for the literal source text or a decision. Don't ship the part you're unsure of with a caveat. Before calling work complete, walk the spec's conditions one by one against what was built.
