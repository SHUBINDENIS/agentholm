---
name: improve-harness
description: Turn a repeated agent mistake into a lasting check, and remove rules that no longer help. Use when the same correction is given twice, after an incident caused by an agent, or for a periodic review of AGENTS.md, skills, hooks and policy.
---

# Improve the harness

1. Collect evidence: corrections from people, `holm.py stats`, unfinished runs, failed reviews. Quote the case.
2. Ask what let it happen. Often a missing test, a vague error message or a stale document is the cause.
3. Choose the strongest fix that fits:
   1. make the mistake impossible in the code or tool;
   2. a test, linter or type check whose message says how to fix it;
   3. a rule in `.agents/policy.json`;
   4. a skill, for a procedure needed now and then;
   5. a line in `AGENTS.md`, for a fact needed in every session.
4. Add the case first and watch it fail. For the policy, add two to `.agents/evals/guard.json`: one that must fire and one that must stay silent.
5. Change one thing at a time. For instructions, compare results with and without the change on 20 or more real tasks before claiming a gain.
6. Remove something. Delete rules that repeat the code, the linter or what models already do. Keep `AGENTS.md` under 200 lines.

Changes must not widen what agents may do. A person approves edits to the policy and hooks.
