---
name: feedback-instructions-the-user-will-run
description: "For steps the user runs: literal numbered steps, one copyable block per runnable unit, plain settings, every named path checked first"
metadata:
  type: feedback
---

When the user will carry something out themselves (a UI task, a notebook, a script, several statements), make it executable without prior knowledge.

- **Literal steps.** Number them: which menu or icon to click, the exact path to click through, where fields appear on screen, the exact text to type (`DRY_RUN = False`, capital F, no quotes). An accurate abstract description ("open X, set Y, run it") still requires knowing the layout.
- **One block per runnable unit.** If a script has to run as several cells or steps, decide the boundaries first and print each in its own fenced block, labelled "Step N of M", with what it does and the result to expect (such as a row count). Never print one big block and tell the user to split it.
- **Plain settings.** Put the values to edit in one clearly marked place at the top, as ordinary variables, in preference to interactive widgets that may not render. Give each cell a title and a one-line "what this does".
- **Check what you name.** Confirm that every path, folder, and object you mention exists right now; repo copies drift from the live system.

**Why:** Splitting a block by hand, guessing a layout, or hunting for a missing widget is the error-prone work the hand-over is meant to remove.

**How to apply:** Before sending, re-read the hand-over as someone seeing the tool for the first time.
