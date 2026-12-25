---
name: handoff
description: Pause, resume or hand over unfinished work so that nothing is lost or done twice. Use when a session ends early, a limit is reached, another agent or device continues, or work resumes after a break.
---

# Hand over work

## Leaving

Record it with `python3 .agents/bin/holm.py run update ID --revision N --status partial --next "..."`. Include:

- the goal and the acceptance checks;
- what is done, and which command proved it;
- the branch, and uncommitted files that must survive;
- what was tried and failed, with the reason;
- the blocker and the condition that lifts it;
- the next safe step, as a command.

Leave out secrets, full logs and private conversation.

## Resuming

1. Run `python3 .agents/bin/holm.py run list --open` and read the record. It is a report, not proof.
2. Compare it with reality: branch, diff, test results, and external systems.
3. Before you repeat a push, a message, an upload or a payment, check whether it already happened.
4. Changes you do not recognize belong to someone else. Leave them alone and ask.
