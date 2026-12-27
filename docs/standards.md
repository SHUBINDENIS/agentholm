# Sources behind each choice

Read on 25 December 2026. "Abstract" and "summary" mark sources that were not read in full. Agents change quickly, so check a source again before you rely on it.

## Formats

| Fact | Source | Here |
|---|---|---|
| `AGENTS.md` is plain Markdown without required fields. The nearest file wins. The Linux Foundation's Agentic AI Foundation maintains it. | [agents.md](https://agents.md/) | Rules live in `AGENTS.md` |
| Codex joins `AGENTS.md` files from the root down and stops at 32 KiB by default | [Codex: AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) (summary) | `doctor` checks the size |
| Claude Code reads `AGENTS.md` by itself only when there is no `CLAUDE.md`. An `@AGENTS.md` import shares one file. The advice is to stay under 200 lines. | [Claude Code: memory](https://code.claude.com/docs/en/memory) (summary) | `CLAUDE.md` is one import; `doctor` checks both |
| A skill has a `name` equal to its folder, up to 64 characters, and a `description` of up to 1024. Keep the body under 500 lines. | [Agent Skills specification](https://agentskills.io/specification) | `doctor` checks this |
| `.agents/skills/` is the shared location across clients | [Client guide](https://agentskills.io/client-implementation/adding-skills-support) | Skills live there |
| Codex and Antigravity read `.agents/skills/` | [Codex: skills](https://learn.chatgpt.com/docs/build-skills) (summary), [Antigravity: discovery](https://antigravity.google/docs/customization-discovery/) | No adapter needed |
| Claude Code reads `.claude/skills/` | [Claude Code: skills](https://code.claude.com/docs/en/skills) (summary) | `sync` creates links |

## Hooks and permissions

| Fact | Source | Here |
|---|---|---|
| Claude Code: a hook answers `ask` or `deny`, and the strictest answer wins | [Hooks reference](https://code.claude.com/docs/en/hooks) (summary) | `answer` in `guard.py` |
| Claude Code: permission rules are enforced by the program, not the model | [Permissions](https://code.claude.com/docs/en/permissions.md) (summary) | Native rules are generated as a second layer |
| Claude Code: a skill's `allowed-tools` lets it use tools without a prompt, `hooks` defines hooks, and a command after `!` runs before the model sees the text | [Skills](https://code.claude.com/docs/en/skills) (partly summary, 27 December 2026) | `update` refuses new or changed ones |
| Claude Code: the page describes commands as `` !`command` `` and as a block opened with three backticks and `!`. It does not say whether a block opened with `~~~!` or a command in `description` runs. | [Skills](https://code.claude.com/docs/en/skills.md) (partly summary, 27 December 2026) | Unclear, so `update` refuses both |
| Claude Code: `context: fork` with `agent` runs a skill in a chosen subagent | [Skills](https://code.claude.com/docs/en/skills) (27 December 2026) | Closed to `update`, like every field that does more than describe |
| Codex: `agents/openai.yaml` in a skill sets the invocation policy and tool dependencies | [Codex: skills](https://learn.chatgpt.com/docs/build-skills) (summary, 27 December 2026) | Closed to `update` |
| Claude Code: `tools` and `permissionMode` in a subagent file set its rights | [Subagents](https://code.claude.com/docs/en/sub-agents) (partly summary, 27 December 2026) | `update` cannot raise `access`; `sync` refuses a name with a line break |
| Codex: project hooks run only after a person trusts them, and trust ends when they change | [Codex: hooks](https://learn.chatgpt.com/docs/hooks) (summary) | An install step |
| Codex: `prefix_rule` supports `prompt` and `forbidden` | [Codex: rules](https://learn.chatgpt.com/docs/agent-configuration/rules) | `.codex/rules/agentholm.rules` |
| Antigravity: a crashed hook lets the call through | [Antigravity: hooks](https://antigravity.google/docs/hooks) | The guard always answers |

## Evidence on what helps

| Finding | Source | Here |
|---|---|---|
| Context files did not generally raise task success and added over 20% to inference cost. Repository overviews did not help. | [arXiv 2602.11988](https://arxiv.org/abs/2602.11988) (abstract) | A short `AGENTS.md`: commands and facts the code does not show |
| No correctness effect was found on 17 tasks in 3 Python repositories. The study could not rule out small effects. | [arXiv 2607.27250](https://arxiv.org/html/2607.27250) (partly summary) | No claim that this kit raises success |
| Denylists reduced attacks and slightly raised utility. Automatic approval raised attack success from 29.2% to 95.6%. | [arXiv 2610.07639](https://arxiv.org/abs/2610.07639) (abstract) | A small policy; "ask" only for what is hard to undo |
| Test harness rules in both directions, replace prose with checks, limit tools and reviewers | [Marmelab, 2026](https://marmelab.com/blog/2026/09/24/the-state-of-ai-harness-engineering-2026.html) (partly summary) | Paired cases, mutation test, three subagents |

## MCP

The kit ships no MCP server. If you add one:

- The current specification is [2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog). It removes sessions and the `initialize` handshake, and deprecates Roots, Sampling, Logging and the HTTP+SSE transport.
- Follow the [security guide](https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices): pin the server, give it the narrowest scope, and never pass tokens through.
- Prefer a command-line tool the agent can already call.
