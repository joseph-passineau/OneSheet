---
name: review-change
description: Review a OneSheet change written by another model or person, before it is accepted. Use when asked to review code, a diff or a branch in this repository.
---

# Review a change

An epic is reviewed once, as a whole: read its file, then `git diff main...epic/<name>`. Use the commits to trace a problem to its task, not to review each one.

Read the diff and the tasks it answers. Don't rely on the author's summary. Run `uv run python -m tools.check` yourself.

Check in this order:

1. **Privacy.** Read every new fixture and log call. No key, device name, address, identifier or real viewing history.
2. **Checks not weakened.** Look at changes to `pyproject.toml`, `tools/`, `.github/`, `.githooks/` and `.claude/`, and for `noqa`, `type: ignore`, skipped tests or removed assertions.
3. **Behaviour.** Every "done when" is met, and it does what the task and the brief say, including when the network, player or metadata is missing. Test any case you doubt.
4. **Tests.** They would fail if the behaviour broke.
5. **Duplication.** Search the codebase for logic that already existed, even if it is written differently.
6. **Readability.** A person understands each function on first read. Names match the glossary.
7. **Scope.** Nothing extra, no unapproved dependency, documents updated.

Report each finding with its file and line, what goes wrong and the fix. Separate what must be fixed from suggestions. For an epic, write the findings in its Review section as a checklist, each marked **must fix** or **suggestion**, clear enough for another model to act on alone. Don't fix them yourself. Finish with **accept** or **changes needed**, and say what you could not verify.
