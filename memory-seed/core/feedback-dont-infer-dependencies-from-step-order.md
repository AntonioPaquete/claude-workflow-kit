---
name: feedback-dont-infer-dependencies-from-step-order
description: "A rule like 'X must happen before Y' has to come from the step's own gating checks or from real instances, never from the order a document lists the steps in"
metadata:
  type: feedback
---

Steps are written down in the order they are usually done, which isn't the order they depend on each other.

**Why:** Reading a document's order as a dependency produces a confident, wrong statement about how the process works, and the user's own status tables or earlier decisions often already contradict it. The correction costs a round trip and some trust.

**How to apply:** Before stating a precondition or an ordering rule, open the step's own pre-checks or gates and list what they actually require. If the only support is the order in a document, say so: "the doc lists X before Y; I found no dependency." Then test the rule on existing instances with one read-only command, such as checking whether earlier releases had the prerequisite, before presenting it as how the project works. Check the claim against the user's pasted tables and earlier decisions first.
