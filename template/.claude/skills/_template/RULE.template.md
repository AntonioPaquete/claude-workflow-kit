<!--
HOW TO USE THIS TEMPLATE
Copy this file to .claude/rules/<topic>.md, fill it in, and delete this comment so the frontmatter is the first line. (It sits here, not in .claude/rules/, because a file in that folder without a working `paths:` block loads at the start of EVERY session. Never leave a half-filled copy there, and never put a README there.)

A path-scoped rule is a short reminder that loads only when Claude touches matching files. Use one for "before changing these files, open that guide section". Guidance that applies to every session belongs in CLAUDE.md; a procedure you run on request belongs in a skill.

Rules of thumb
- Point to the guide section, don't copy it, so the rule can't drift from the guide.
- Globs in `paths:` are relative to the folder that holds `.claude/`. If the code lives in a nested repo folder, start each glob with that folder's name.
- It loads when Claude reads, writes or edits a matching file, or reads one with a single-file `cat` or `head`. Searches (Grep, Glob) aren't listed as triggers.
- Frontmatter that doesn't parse silently turns the rule into an always-loaded one.
- Start a new session after adding a rule; one setup saw a new rule take effect only in sessions that began after the file existed.
-->
---
paths:
  - "<<GLOB, for example config/deploy_*.yml>>"
---

# <<Topic>>

- <<One or two lines: what to check, or which guide section to open, before changing these files.>>
