---
name: implement-task
description: Write or change code in OneSheet. Use for any feature, bug fix or refactoring in this repository, before editing files.
---

# Implement a task

1. **Understand.** Read `docs/engineering.md`, plus the parts of the brief and the ADRs the task touches. Restate the goal and "done when" in two sentences. If either is missing or contradicts a document, stop and ask. In an epic, follow the `implement-epic` rules for unclear points instead.
2. **Look for existing code.** Search for functions, constants and tests that already do part of the job. Name what you will reuse.
3. **Write a failing test** that describes the behaviour.
4. **Write the smallest clear code** that passes. Stay inside the task: report other problems, don't fix them.
5. **Reread it as a stranger.** Rename what needs explaining, remove duplication, delete what is unused.
6. **Run** `uv run python -m tools.check`. Fix the cause of each failure. Never silence a check.
7. **Update the documents** the change affects.
8. **Report** what changed, what you reused, the check result, and anything not done or not tested on a real Pi. Commit only when asked, or when the task is part of an epic. Never push.
