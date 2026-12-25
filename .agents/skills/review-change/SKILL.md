---
name: review-change
description: Review a diff, branch or pull request for real defects. Use when asked to review code, before merging, or to check another agent's work.
---

# Review a change

1. Read the request and the acceptance checks first, then the full diff, then the code around it.
2. Look for behavior that is wrong: unhandled input, broken callers, lost errors, races, missing permission checks, data loss, a test that cannot fail.
3. Prove each finding. Give the input or state, the wrong result, and the file and line. Run it when you can.
4. Compare the change with the request: what is missing, and what was added without being asked.
5. Rank by harm. Leave out style that a formatter handles and anything you could not support.

Report "blocking", "should fix" and "question", each with evidence. If nothing holds up, say so and name what you did not check. Do not edit the code unless asked, and do not post comments without permission.

A fresh reviewer finds more than the author does. If your agent has subagents, give `reviewer` the request and the diff, without your own conclusions.
