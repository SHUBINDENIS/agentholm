# Changelog

## 0.1.0 – unreleased

First version: guard with policy and paired cases, adapters for Claude Code, Codex and Antigravity, 15 skills, three subagents, `doctor`, and run records.

- `holm.py update` installs a package of changed skills and subagents from disk, `rollback` returns the exact earlier files, and `history` lists updates. An update that fails or is interrupted leaves the earlier files in place.
- `init` keeps a skill or subagent that has an active update, names the files and the update, and says how to take the release's version.
- `update` refuses a package that gives a subagent `access: run`, or renames one that has it. `sync` refuses a subagent name with a line break, which could add settings to the generated file.
- `update` refuses a package that adds or changes settings of a skill, such as `allowed-tools` and `hooks`, commands that run when it loads, or scripts that these could use.
- `sync` removes the generated files of a subagent that no longer exists, and `doctor` reports them.
