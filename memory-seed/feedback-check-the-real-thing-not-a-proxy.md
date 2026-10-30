---
name: feedback-check-the-real-thing-not-a-proxy
description: "Verify the live object and the exact step named, not a rebuilt equivalent, a filtered view, a pre-change baseline, or a later step"
metadata:
  type: feedback
---

Four ways a check can pass while checking the wrong thing:

- **A reconstruction of the logic.** Re-implementing how an object works and testing that isn't testing the object. Query the live object itself.
- **A filtered or partial view.** What a query, view, or report currently shows can be a non-representative, even disjoint, subset of the underlying data. Check the source population before claiming a value was lost or is absent.
- **The wrong step.** When the user says they just did a specific thing ("pushed", "deployed", "ran it"), verify that exact step landed, not a later step they haven't reached.
- **The wrong point in time.** A baseline confirmed before a change describes the old state. Don't restate it as the expected state after the change.

**Why:** Each passes cleanly and looks identical to a real check, so the gap only shows when the user asks a pointed follow-up.

**How to apply:** Before reporting a result, say which object, population, step, and point in time the check actually covered, and make sure it is the one the claim is about.
