---
name: feedback-check-your-instrument-before-blaming-source
description: "Before blaming a source document, verify your own parser or viewer against ground truth; an app can hide the defect you're chasing"
metadata:
  type: feedback
---

When a hand-rolled script or a convenient viewer is the basis for saying someone else's document or file has a defect, treat the instrument as the first suspect.

**Why:** A fragile parser can merge two cells or misread a value and produce a convincing but false "the document is wrong" theory. Conversely, a spreadsheet application's own correct parsing of a delimited file can hide a misalignment that the real pipeline, which parses by position, actually saw.

**How to apply:** Cross-check a surprising finding against an independent, higher-confidence source before floating it: a live query result you already have, a schema or column comment, or the user opening the file. For column-misalignment or positional-parsing bugs, look at the raw file in a plain-text editor or with `cat`, not in a spreadsheet app. Present the finding as "the parser says" until it is confirmed.
