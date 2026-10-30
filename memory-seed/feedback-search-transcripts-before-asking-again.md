---
name: feedback-search-transcripts-before-asking-again
description: "Before asking the user to resend something pasted in an earlier session, search past session transcripts for it"
metadata:
  type: feedback
---

When the user refers to content they gave you "last time" (a template, a spec, a snippet), don't default to asking for it again.

**Why:** Past sessions are stored locally as transcripts, one file per session, and the content is usually still there. Asking again costs the user time and shows the information wasn't kept.

**How to apply:** Find this project's transcript folder under the Claude Code data directory (`~/.claude/projects/<project>/`, `*.jsonl` files). Grep across it for a distinctive phrase from what's being referenced, then read only the matching line, using a narrow offset and a limit of 1: transcript lines can be huge, and a plain read of several can blow the token limit. If you can't find it, say what you searched, then ask.
