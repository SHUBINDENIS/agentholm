# Changelog

## 0.1.0 – unreleased

First version: guard with policy and paired cases, adapters for Claude Code, Codex and Antigravity, 15 skills, three subagents, `doctor`, and run records.

- `holm.py update` installs a package of changed skills and subagents from disk, `rollback` returns the exact earlier files, and `history` lists updates. An update that fails or is interrupted leaves the earlier files in place.
- `init` keeps a skill or subagent that has an active update, names the files and the update, and says how to take the release's version.
- `update` refuses a package that gives a subagent `access: run`, or renames one that has it. `sync` refuses a subagent name with a line break, which could add settings to the generated file.
- `sync` removes the generated files of a subagent that no longer exists, and `doctor` reports them.
