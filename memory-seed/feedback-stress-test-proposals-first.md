---
name: feedback-stress-test-proposals-first
description: "Stress-test any proposal to change tooling, settings, or a deliverable before presenting it; grep memory and notes for the idea first"
metadata:
  type: feedback
---

Before presenting a proposed change as a recommendation, run the adversarial check yourself. Don't wait to be asked "are you sure?".

**Why:** Confidently presented proposals can have real problems you only find when forced to look: a safeguard that doesn't cover the actual failure mode, a rule extension that duplicates an existing, more precise rule, an idea that was already proposed and rejected. The user then has to do the vetting you skipped.

**How to apply:** For changes to CLAUDE.md, skills, hooks, permissions, or a deliverable the user will act on, ask: does it cover the real failure mode? Is it already covered elsewhere? What does it cost (size, noise, maintenance)? What breaks if I'm wrong? And grep memory and past audit notes for the same idea before presenting; mention anything previously rejected. Present the vetted result, including what you dropped and why.
