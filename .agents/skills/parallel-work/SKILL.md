---
name: parallel-work
description: Split work between several agents or sessions without collisions. Use when a task has independent parts, when running subagents or several coding agents, or when comparing solutions.
---

# Work in parallel

Split only when the parts are independent and each is large enough to be worth a briefing. Reading and checking split well. Tightly connected edits do not.

1. One lead owns the result, the shared files and the integration.
2. Give each worker a goal, its inputs, the paths it may write, a check that proves it is done, and what to return. It does not know your conversation.
3. One writer per file. Give each writer its own worktree: `git worktree add ../name -b branch`.
4. Agree on interfaces before the split. Shared schemas, lockfiles and indexes belong to the lead.
5. Workers return findings with evidence. Treat their reports as claims and check the diff.
6. Merge one at a time and run the full checks after each. Remove a worktree only after checking it for uncommitted work.

Permissions do not grow when work is handed over. Send another model or service only what the owner allowed for it.
