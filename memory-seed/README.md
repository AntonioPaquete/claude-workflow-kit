# Memory seeds

Starter memories that `/project-bootstrap` offers to write into Claude's memory. They are generic: each one records a working habit, with the reason and how to apply it. Rules that must hold in every session live in `CLAUDE.md`, not here.

| Pack | For | Seeds |
|---|---|---|
| `core/` | every project | 12 |
| `team/` | shared repositories, client or employer work, material other people read | 6 |
| `data/` | data pipelines, analysis, notebooks, spec-driven data work | 6 |

Bootstrap offers `core/` by default and the other packs when the project fits. The installer copies all three into `.claude/memory-seed/`, a temporary folder that bootstrap offers to delete afterwards; `--no-seed` skips them.

Each seed has `name`, `description` and `metadata.type` frontmatter. Keep new seeds in that shape, free of incident detail, dates and names, and put them in the pack they serve.
