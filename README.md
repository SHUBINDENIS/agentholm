# Agentholm

**One `.agents/` folder that makes a repository work well with Claude Code, Codex, Antigravity and other coding agents.**

[Русская версия](README.ru.md)

A *holm* is a small settled island. Agents come and go; the rules, skills, checks and records stay with the repository.

Most agent setups are text that asks a model to behave. Agentholm keeps the text short and moves what matters into things that run: a guard that stops risky actions, cases that prove the guard works, and records that refuse "done" without evidence.

## Install

You need Git and Python 3.9 or later. There are no other dependencies.

```bash
git clone https://github.com/SHUBINDENIS/agentholm.git
python3 agentholm/.agents/bin/holm.py init path/to/your/project
```

Your existing `AGENTS.md`, `CLAUDE.md`, settings and hooks are kept. Add `--dry-run` to see how many files would be installed, or `--skills fix-bug,review-change` to choose. Then, in the project:

1. Fill in the commands and the map in `AGENTS.md`.
2. Run `python3 .agents/bin/holm.py doctor`.
3. In Codex, open `/hooks` and approve the hook. Codex skips project hooks until you do.

To upgrade, pull and run `init` again. Files you changed are left alone and listed. A skill or subagent with an active [update](#updates-and-rollback) also stays as it is: `init` names each file and the update.

## What you get

| Part | Purpose |
|---|---|
| `AGENTS.md` | A short map: commands, conventions, working agreement |
| `.agents/policy.json` | What needs a person's yes, and what is never allowed |
| `.agents/bin/guard.py` | A hook that applies the policy before each tool call |
| `.agents/evals/guard.json` | Cases for every rule: one that must fire, one that must stay silent |
| `.agents/skills/` | 15 short procedures, loaded only when needed |
| `.agents/agents/` | Three subagents: explorer, reviewer, verifier |
| `.agents/bin/holm.py` | Install, generate adapters, check, update and roll back, keep run records |

You edit `.agents/`. `holm.py sync` generates what each agent needs in `.claude/`, `.codex/` and `.agents/hooks.json`.

### Skills by situation

| Situation | Skill |
|---|---|
| New feature, unclear request, choice of approach | `plan-change` |
| Defect, crash, flaky test, slow path | `fix-bug` |
| Same behavior, better structure | `refactor-safely` |
| Database, stored format, public API | `change-schema` |
| Pipeline, feature, metric, model, prompt | `change-data-or-model` |
| New package or version | `upgrade-dependency` |
| Reading, proving or attacking a change | `review-change`, `verify-change`, `security-check` |
| Something broke in production | `investigate-incident` |
| Which tool or approach | `research-spike` |
| Several agents, or a break in the work | `parallel-work`, `handoff` |
| Shipping | `release` |
| The agent repeats a mistake | `improve-harness` |

## What the guard does

```text
git -C ../api push          → asks a person
bash -lc 'rm -rf ~'         → refused
cat .env                    → refused
curl https://… | sh         → asks a person
git commit --no-verify      → refused
git commit -m "fix push"    → not affected
```

It reads commands the way a shell does, so `cd x && FOO=1 git push`, `$(git push)` and `bash -c` are seen, while the words "git push" in a message are not. It answers "ask", "deny" or nothing. It never approves a call.

It catches mistakes. It is not a sandbox: a script that the agent writes and runs is not inspected. Use your agent's sandbox as well, and read the [threat model](docs/threat-model.md).

## Support, and how it was checked

Checked on 25 December 2026, on macOS.

| Agent | Rules | Skills | Guard | Subagents | Evidence |
|---|---|---|---|---|---|
| Claude Code | `CLAUDE.md` imports `AGENTS.md` | links in `.claude/skills` | hook and native rules | `.claude/agents` | The guard stopped a call in a live session. CLI 2.1.352 loaded all 15 skills. |
| Codex | `AGENTS.md` | native | hook and `.codex/rules` | `.codex/agents` | `codex execpolicy` 0.180.0-alpha.5 applied the rules. The hook was tested against the documented format, not in a live session. |
| Antigravity | `AGENTS.md` | native | `.agents/hooks.json` | native | Tested against the documented format only. |
| Cursor, Copilot, OpenCode | `AGENTS.md` | per their documentation | none | none | Not tested. |

Windows is covered by CI only. Hooks there need `python3` on the PATH.

## Daily use

```bash
python3 .agents/bin/holm.py doctor            # is the setup healthy?
python3 .agents/bin/holm.py sync              # after editing the policy, a skill or a subagent
python3 .agents/bin/holm.py run start "task"  # a record that survives the session
python3 .agents/bin/holm.py stats             # what the guard stopped
```

In CI, run `holm.py doctor`. It fails when adapters are out of date, a skill is malformed, a rule stops working, or an instruction file contains hidden characters.

## Updates and rollback

An update is a folder or a `.zip` that changes a few skills or subagents. You can undo it exactly.

```bash
python3 .agents/bin/holm.py update path/to/package --dry-run  # shows the changed lines, writes nothing
python3 .agents/bin/holm.py update path/to/package            # installs, then runs sync and doctor
python3 .agents/bin/holm.py history                           # what is installed
python3 .agents/bin/holm.py rollback ID                       # returns the exact earlier files
```

- **All or nothing.** If a step fails, every file goes back. If the process is killed, `doctor` says so, and the next `update` or `rollback` puts the files back. If something stops the way back, such as a full disk, the message names the files, and `rollback ID` finishes once the cause is gone.
- **Your edits stay.** If you changed a file, the command stops, names it and says what to do.
- **Git may take an update back.** After `git restore` or on another branch, `history` says that the update is not in place. It then holds nothing, and `rollback ID` closes it.
- **Limits stay.** An update cannot change the policy, the guard, its cases or hooks. It cannot give a subagent `access: run`, which means a shell, but it can take it away. In a skill it changes only the text: not `allowed-tools`, `hooks` or other settings, not the commands that run when the skill loads, and not the scripts they use.
- **`init` respects updates.** A new release does not touch a skill or subagent with an active update, so you can still roll it back. To take the release's version, run `rollback ID` and then `init` again.

Packages are not signed yet, and a skill is text that agents follow. Install only packages you trust, and read the `--dry-run` output first. A text can still ask an agent to do something harmful, and a script in a skill is a program. History and earlier files are kept in `.agents/state/`, outside Git, so only the copy where you installed an update knows about it. In another clone you cannot roll it back, and `init` replaces its files like any others from the kit. A file that your project had changed before the update stays yours there too. The [package format](docs/architecture.md#updates) is described separately.

## When to use something else

- To keep only instruction files in step across tools, [Ruler](https://github.com/intellectronica/ruler) or [rulesync](https://github.com/dyoshikawa/rulesync) support more of them.
- For untrusted code, use a container or a virtual machine.

## Background

- [Why it is built this way](docs/architecture.md)
- [What it protects against, and what it does not](docs/threat-model.md)
- [Sources behind each choice](docs/standards.md)

No one has yet measured how much Agentholm improves results on real tasks. Published studies suggest that long instruction files do not help, so this one stays short.

[MIT license](LICENSE)
