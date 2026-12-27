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

**One write decides.** `update` and `rollback` copy every file they are about to change and write a journal first. A single replacement of `history.json` finishes the change. Before that write, the earlier files can always be put back; after it, only old copies are left to delete. The journal says what stood at each path and what will stand there, so after a crash anything else is someone's later work: the command stops and names it. Until the crash is cleared, `sync` and `init` refuse to run, because the sources are half new.

**Updates cannot loosen limits.** A package names its own channel, and nothing proves it yet. So the channel opens nothing: `policy.json`, all of `.agents/bin/`, hooks and guard cases are closed to every package. They change through `init`, from a release that a person chose. `access` in a subagent is a limit too, because `sync` turns `run` into a shell. A package may lower it but not raise it. A new subagent starts with `read`, and one with `run` keeps its name, so that its rights cannot move to another.

Skills follow the same idea with a list of what is open, not of what is closed. A package may change `name`, `description`, `when_to_use`, `argument-hint`, `license`, `compatibility`, `metadata` and the text below them. Any other field stays exactly as it was, because agents add new ones. The package may drop `allowed-tools` and commands that run on loading. Commands count wherever they stand, also in a description and in a `~~~!` block, because the documentation does not say that these stay text. If a skill keeps `allowed-tools`, `hooks` or such commands, its other files are closed too, since a changed script is a changed command. The settings file for Codex, `agents/openai.yaml`, is closed.

## Updates

A package is a folder or a `.zip` with `update.json` at its top. The new files lie at the same paths as in the project.

```json
{
  "id": "fix-bug-wording",
  "version": "1.0.0",
  "requires": "0.1.0",
  "channel": "canary",
  "kind": "skill-text",
  "candidate": "experiment-12",
  "summary": "Ask for a failing test before the fix.",
  "files": [
    {"path": ".agents/skills/fix-bug/SKILL.md", "before": "<sha-256>", "after": "<sha-256>"}
  ]
}
```

| Field | Rule |
|---|---|
| `id` | Lowercase letters and digits joined by `.`, `_` or `-`, up to 64 characters |
| `version`, `requires` | Three numbers. `requires` is the lowest version of the kit |
| `channel` | `canary` or `stable`. Shown to the person; grants nothing |
| `kind`, `candidate`, `summary` | One line each: the sort of change, a reference to the evidence, a sentence for a person |
| `files` | Paths in `.agents/skills/` or `.agents/agents/`. `before` is `null` for a new file, `after` is `null` for a removed one |

A hash is SHA-256 of the content with CRLF read as LF, as in `manifest.json`, so that a Windows checkout matches. A rollback still returns the exact bytes.

- `doctor` must be clean before an update. Otherwise it could not tell what the update broke.
- An `id` is used once in each copy of a project. Installing it again changes nothing, and after a rollback a new attempt needs a new `id`.
- Updates to the same skill or subagent are rolled back from the latest to the earliest.
- `init` leaves a skill or subagent with an active update whole, including files that the update removed or the release adds. Mixing two versions could break the skill and would block the rollback.
- History belongs to the folder, files to a branch. So an update counts as active only while its files are in place. If every file is known without the update, it holds nothing, and `rollback` only closes the history. A file with unknown content may be someone's work: `rollback` stops, names it and the kept copy, and goes on once the file is moved aside. It also stops if the version from before the update was the project's own and is left only in the kept copy.
- `.agents/state/updates/` holds the history and the earlier files. If you delete it, the updates stay but can no longer be rolled back.

## Adding an agent

1. Teach `actions_of` in `guard.py` its event format, and `answer` its reply.
2. Generate its configuration in `adapters` in `holm.py`.
3. Add a protocol test, and a line in the README that says how it was checked.
