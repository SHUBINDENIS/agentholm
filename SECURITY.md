# Security

Report a vulnerability through GitHub's private reporting: the **Security** tab, then **Report a vulnerability**. Please do not open a public issue.

In scope: a documented command form that passes the guard, a crash that lets a call through, `init`, `sync`, `update` or `rollback` damaging files it does not own, an update package that changes anything except skills and subagents, or secrets written to the log.

Out of scope: bypasses listed in the [threat model](docs/threat-model.md), such as running a script that does something forbidden.
