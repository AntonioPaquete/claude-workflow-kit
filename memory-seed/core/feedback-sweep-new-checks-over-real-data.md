---
name: feedback-sweep-new-checks-over-real-data
description: "A new lint, check or validator isn't done until it has run over real data in every state its objects can be in; a failure on something known to be good is a bug in the check"
metadata:
  type: feedback
---

A check that passes its own test fixtures has proved little. Finish one only after it has run on the real thing.

**Why:** Synthetic controls share the author's assumptions, so a check can pass all of them and still fail most real objects on first contact, or stay silent where it matters. A failure on an object whose true state you already know is good means the check is wrong; explaining it away ("true according to the rule") keeps a wrong rule alive. And when a user reports one bug in your tool, the same mistake usually has siblings.

**How to apply:** Write the controls first and watch them fail on the old code. Run the check over every real object it covers, not a sample, and over a real example in each state the object passes through (before and after a release, a reset, a migration). Treat a failure on a known-good object as a defect in the check: fix the check, or say plainly that the result is unexplained. When one bug is reported, hunt its whole class and fix every instance in the same pass. In the report, say what the sweep covered and what it didn't, so a clean run isn't read as a review.
