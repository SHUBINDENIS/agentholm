# Architecture

## One source, generated adapters

`.agents/` holds everything a person edits. Codex, Antigravity and several other agents already read parts of it directly. The rest is generated:

```text
.agents/policy.json ─┬─ guard.py            decides at run time, for every agent
                     ├─ .claude/settings.json   hook + native ask/deny rules
                     ├─ .codex/hooks.json       hook
                     ├─ .codex/rules/*.rules    native prompt/forbidden rules
                     └─ .agents/hooks.json      Antigravity hook
.agents/skills/* ────── .claude/skills/*     links, or copies where links are not available
.agents/agents/*.md ─┬─ .claude/agents/*.md
                     └─ .codex/agents/*.toml
AGENTS.md ───────────── CLAUDE.md            one import line
```

`sync` merges into existing settings and touches only its own entries. Commit the generated files, so that a fresh clone works at once and CI can compare them with the source.

## Decisions

**A hook and native rules together.** The hook understands compound commands and file paths. Native rules keep working if Python is missing. Codex hooks cannot ask a person, so for Codex the "ask" commands become native `prompt` rules, and "ask" on a file becomes a refusal.

**The guard never approves.** An "allow" from a hook would skip the agent's own prompt. Silence keeps it.

**A broken guard does not look like a passed check.** Unreadable input or policy gives "ask", or "deny" in Codex. Antigravity treats a crashed hook as permission, so the guard always exits normally with an answer.

**Paths that resolve from any folder.** Python exits with code 2 when a script is missing, and two of the agents read 2 as "block". Hook commands therefore use the project root, never a relative path. Where the root is not a Git repository, the Codex command holds an absolute path and must be generated on each device.

**Vendored, not installed.** The two scripts are copied into the project. Hooks work in a fresh clone, and changes to them show up in review.

**Few skills, with separate triggers.** Every description is loaded in each session. A skill earns its place when a procedure matters more than general ability.

**Records need evidence.** `done` requires an outcome and the validation that was run. Unfinished states require a next step. A revision number stops two agents from overwriting each other.

## Adding an agent

1. Teach `actions_of` in `guard.py` its event format, and `answer` its reply.
2. Generate its configuration in `adapters` in `holm.py`.
3. Add a protocol test, and a line in the README that says how it was checked.
