# Session notes

A dated, append-only log of where the work stands, written at the end of working sessions (`/session-note`) and read at the start of later ones.

- One file per session, named `YYYY-MM-DD-short-state-slug.md`. The slug describes the resulting state (`...-deploy-pending`), not the activity.
- Never edit an existing note's body. If a note turns out to be wrong, write a new note that says so.
- Subfolders are optional: one per ticket, topic, or workstream. Create one only when several notes will share it.
- The SessionStart hook lists the newest dated notes across all subfolders. It ignores this README because the filename has no date prefix.
