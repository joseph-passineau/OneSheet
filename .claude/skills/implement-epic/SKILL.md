---
name: implement-epic
description: Implement a whole OneSheet epic from docs/epics, task by task, without stopping for approval between tasks. Use when asked to do an epic, a feature or a milestone, or to fix the findings of an epic review.
---

# Implement an epic

1. **Read** the whole epic file, `docs/epics/README.md` and `docs/engineering.md` before writing anything.
2. **Prepare.** Check that the working folder is clean, then create the epic's branch from `main`. If the branch exists, continue from its last finished task.
3. **For each task, in the order given:**
   - Follow the `implement-task` skill. Write only what this task asks for.
   - Run `uv run python -m tools.check` until it passes.
   - Compare the result with "Done when", line by line.
   - Commit, with the message `Epic <number>, task <number>: <what it does>`.
   - Go straight to the next task.
4. **If something is unclear:**
   - The epic or a document answers it: follow that.
   - It is a small detail: choose the simplest option and note it in the Report.
   - It would change behaviour, a data format or a decision: don't guess. Write the question in the Report, skip the tasks that depend on it and continue with the others. If none are left, stop.
5. **If a check still fails after three different attempts,** undo that task's uncommitted changes, describe the problem in the Report and treat the task as blocked. Never weaken a check.
6. **Finish.** Fill in the Report honestly, commit it and stop. Don't push, merge or start another epic.

## Fixing review findings

Work on the same branch. Fix every item marked **must fix** in the Review section, one commit each, with a test when behaviour was wrong. Tick each item, then stop.
