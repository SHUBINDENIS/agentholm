# Changelog

## 0.1.0 – unreleased

First version: guard with policy and paired cases, adapters for Claude Code, Codex and Antigravity, 15 skills, three subagents, `doctor`, and run records.

- `holm.py update` installs a package of changed skills and subagents from disk, `rollback` returns the exact earlier files, and `history` lists updates. An update that fails or is interrupted leaves the earlier files in place.
- `init` keeps a skill or subagent that has an active update, names the files and the update, and says how to take the release's version.
- `update` refuses a package that gives a subagent `access: run`, or renames one that has it. `sync` refuses a subagent name with a line break, which could add settings to the generated file.
- `update` refuses a package that adds or changes settings of a skill, such as `allowed-tools` and `hooks`, commands that run when it loads, or scripts that these could use.
- `doctor` reports the generated files of a subagent that no longer exists. `sync` names them and leaves the decision to you, because they may hold your edits.
- A rule that a release drops from `policy.json` now also leaves `permissions` in `.claude/settings.json` after `init` and `sync`. Rules that the project wrote itself stay, even if the kit had the same one. Check two things by hand in a project installed before this fix. A rule dropped by an earlier upgrade may still be there: `sync` cannot tell it from yours and keeps it, so delete it if you do not want it. And if your own rule matched a kit rule, it counts as the kit's: add it again if a release drops it.
