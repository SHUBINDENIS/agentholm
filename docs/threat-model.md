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
| "Done" without proof | Run records require validation | ASI09 |

## What it does not cover

- **Programs.** `python3 script.py` runs whatever the script does. So do build tools, tests and package install scripts.
- **Indirection.** `f=.env; cat $f`, aliases, encoded commands and unusual wrappers pass.
- **Reads by search.** A recursive search over a folder can print a secret file inside it.
- **Connectors.** Rules see a tool's name, not what the call would do.
- **Unknown secrets.** Patterns know common key formats only.
- **Persuasion.** Text that convinces a person to press "yes" works.

`init` and `sync` change protected files on purpose. They act on the person's command; the guard does not stop them.

## Use it with

1. **The agent's sandbox**, with network access limited to the domains the task needs. [HarnessSecurity-Bench](https://arxiv.org/abs/2610.07639) measured attack success of 29.2% with prompts and 95.6% with automatic approval, so keep prompts for actions that cannot be undone.
2. **Narrow credentials.** A token that cannot push does not need a rule about pushing.
3. **Branch protection and CI** on the server, where an agent cannot switch them off.
4. **One of three missing.** Private data, untrusted text and a way to send data out should not meet in one session.

## Reporting a bypass

A bypass by indirection is expected. A documented form that slips through is a bug: see [SECURITY.md](../SECURITY.md).
