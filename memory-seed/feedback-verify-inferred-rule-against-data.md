---
name: feedback-verify-inferred-rule-against-data
description: "A rule inferred by reading code can be real and still not be what produced a given row; test it against real data first"
metadata:
  type: feedback
---

When you infer a business rule from the source of a related system or a sibling pipeline, instead of from a spec, treat it as a hypothesis.

**Why:** The code can implement one genuine, working mechanism that simply isn't the one that produced the row in front of you (another write path, another column, a manual edit). A design that is internally consistent and passes every check you run against it can still be wrong for the case under investigation.

**How to apply:** Before building on an inferred rule, find real rows the rule should explain, including the case that prompted the work, and check that the rule predicts them. Prefer data from the actual system over reasoning about code. The same applies to state you inferred from tooling output, such as branch contents or deployment status.
