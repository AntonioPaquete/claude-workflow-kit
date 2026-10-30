---
name: feedback-test-conventions-on-real-instances
description: "Before settling a convention or reusing a precedent, check several different real instances and read the precedent exactly"
metadata:
  type: feedback
---

Three habits for claims about "how it's done here":

- **Don't downgrade a documented convention on one counter-example.** Pull several comparable real instances (sibling branches, sibling files) and compare them directly before calling the convention optional or cosmetic.
- **Diversify the sample before generalising.** Examples that share a common ancestor can all be special-cased together. Choose samples from genuinely different categories, confirmed live, not guessed.
- **Read the cited precedent exactly.** When told "the project already does this", open it and read the exact columns, expressions, and order before writing the analogue. Matching the shape while substituting your own judgment about which parts are "more correct" is a new, unrequested design decision. If the user corrects one symptom, check whether the same correction implies the underlying logic is wrong too.

A wide scan is also only a snapshot: if the system is still reconciling, state the result as "right now" and re-check before treating it as a static backlog.

**Why:** One precedent read without comparison can point the wrong way, and a narrow sample feels conclusive until someone suspects the family you checked is special.

**How to apply:** Before asserting a pattern, name how many instances you checked and how they differ. Before reusing a precedent, re-open it.
