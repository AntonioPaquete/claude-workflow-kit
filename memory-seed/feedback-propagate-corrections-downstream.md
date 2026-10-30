---
name: feedback-propagate-corrections-downstream
description: "When something is corrected or re-versioned, apply the fix to siblings up front and list every artifact embedding the old version"
metadata:
  type: feedback
---

A correction or new version is a leading indicator for everything that shares its source, and a stale-copy risk for everything derived from it.

- **Siblings.** When new work shares a source and field semantics with an already-shipped sibling whose literal reading was later corrected, apply that correction up front instead of repeating the original mistake and waiting to be told. The author of the new spec often can't know about a fix made elsewhere.
- **Downstream copies.** When a versioned artifact changes, say in the same handoff which other copies now embed the old version: validation packs and their pass values, other branches carrying the old file, evidence documents, colleagues' plans, earlier notes.

**Why:** The user shouldn't have to ask "and any change to this?" two turns later.

**How to apply:** At the moment a new version is built, scan for sibling work and derived artifacts, and list which need action. This extends, not replaces, the rule to search the workspace for references after a rename.
