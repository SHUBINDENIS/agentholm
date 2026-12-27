# Threat model

## What this protects

Your uncommitted work, your secrets, and everything outside the repository that an agent can reach: remotes, registries, infrastructure, other people.

The main opponent is an honest mistake: an agent that is confident and wrong, or one that follows instructions hidden in a page, an issue or a dependency.

## What the guard covers

Codes in the last column refer to the [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/top-10-for-agentic-applications-2026/).

| Risk | Control | OWASP |
|---|---|---|
| Publishing, deploying or messaging without consent | "ask" rules for commands and connectors | ASI02 |
| Losing work | "ask" for `reset --hard`, `clean`, `checkout --`; refusal for `rm -r` on broad targets | ASI02 |
| Reading or storing secrets | Refused paths; credential patterns in commands and writes | ASI03 |
| Running code from the network unread | "ask" for `curl … \| sh` | ASI04, ASI05 |
| Hidden instructions in skills and rules | `doctor` reports invisible characters | ASI01, ASI06 |
| An agent loosening its own limits | "ask" for the policy, the guard and agent settings | ASI10 |
| A harmful or damaged update | `update` accepts only skills and subagents, from disk. It refuses links, `..`, unlisted files, wrong hashes and invisible characters, and shows the text with `--dry-run` | ASI01, ASI04 |
| An update that loosens the limits | The policy, `.agents/bin/`, hooks and guard cases are closed to every package, whatever channel it names. A package cannot give a subagent `access: run` or rename one that has it. In a skill it cannot add or change settings, commands that run on loading, or scripts that these could use | ASI03, ASI10 |
| An interrupted or wrong update | Earlier files are kept first. A failed update is undone; `rollback` returns the exact files | ASI02 |
| A new release silently undoing an update | `init` keeps skills and subagents with an active update, and names the files and the update | ASI02 |
| "Done" without proof | Run records require validation | ASI09 |

## What it does not cover

- **Programs.** `python3 script.py` runs whatever the script does. So do build tools, tests and package install scripts.
- **Indirection.** `f=.env; cat $f`, aliases, encoded commands and unusual wrappers pass.
- **Reads by search.** A recursive search over a folder can print a secret file inside it.
- **Connectors.** Rules see a tool's name, not what the call would do.
- **Unknown secrets.** Patterns know common key formats only.
- **The author of an update.** Packages are not signed. Hashes show damage, not who made the package. Its text can still mislead an agent, so read it before you install it.
- **Tampering with kept files.** `rollback` notices a damaged copy. It does not protect `.agents/state/` from a program that rewrites the copy and the history together.
- **Scripts in a skill.** An update may add or change a script in a skill without special settings. It is a program like any other: an agent runs it with the rights it already has. The same goes for a script that a hook outside the skill, a build or CI starts.
- **New settings of agents.** `update` knows the [documented forms](standards.md#hooks-and-permissions) of settings and commands in a skill. If an agent starts to act on plain text in a new way, the check has to learn it.
- **Updates in another clone.** History stays in the copy where an update was installed. Elsewhere `init` sees its files as ordinary kit files and replaces them; Git shows the difference. It keeps and names a file that the project had changed before the update.
- **A held fix.** While an update is active, `init` does not bring a release's fix for the same skill. It says so each time.
- **Persuasion.** Text that convinces a person to press "yes" works.

`init` and `sync` change protected files on purpose. They act on the person's command; the guard does not stop them. It does not stop `update` and `rollback` either: they reach only files that an agent may already edit, and the adapters made from them.

## Use it with

1. **The agent's sandbox**, with network access limited to the domains the task needs. [HarnessSecurity-Bench](https://arxiv.org/abs/2610.07639) measured attack success of 29.2% with prompts and 95.6% with automatic approval, so keep prompts for actions that cannot be undone.
2. **Narrow credentials.** A token that cannot push does not need a rule about pushing.
3. **Branch protection and CI** on the server, where an agent cannot switch them off.
4. **One of three missing.** Private data, untrusted text and a way to send data out should not meet in one session.

## Reporting a bypass

A bypass by indirection is expected. A documented form that slips through is a bug: see [SECURITY.md](../SECURITY.md).
