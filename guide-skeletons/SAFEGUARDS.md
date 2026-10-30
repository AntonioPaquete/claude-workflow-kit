# Safeguards

*Skeleton: fill each section with what is actually true here and delete the prompts. Date every claim about what is enforced, and say how it was verified.*

## The one principle everything hangs on

*What really stops a mistake from reaching the protected environment: permissions and access control, not instructions.*

## What is enforced vs. what is held by discipline

*Be honest. For each protection: the mechanism, who can change it, and when it was last verified.*

## Read vs. write: the bright line

*What counts as a read and what counts as a write, and which tools can do either with an identical command.*

## Environment guard

*How a manual run proves it is pointed at the safe environment before it writes.*

## Destructive-operation discipline

*Operations that drop or overwrite data, how each is undone (or isn't), and the rule for each.*

## Permission lists

*What each deny and ask entry in `.claude/settings.json` and the git guard (`git_policy`) protect, and the known ways around them.*

## Gaps found and closed

*Dated entries: what was found, how it was closed, how that was verified.*

## Confirm against live state

*Claims in this file that must be re-checked against the running system before anyone relies on them.*
