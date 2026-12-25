---
name: plan-change
description: Turn a request into a short plan with acceptance checks before coding. Use for a new feature, a change across several modules, an unclear request, or a choice between approaches that is costly to undo.
---

# Plan a change

Skip this for a fix you can describe in one sentence.

1. Read the code the change touches and the closest existing example of the same thing. Name the files.
2. Write the goal as behavior a person could observe. List what stays out of scope.
3. Write acceptance checks before the design. Each one is a command, a test or a visible result.
4. If there are real alternatives, compare two at most: cost now, cost to undo, what breaks. Recommend one.
5. Split the work into steps that each leave the project working. Put the riskiest unknown first.
6. Ask only what the code cannot answer and what would change the plan. Otherwise state the assumption and continue.

For a decision that is costly to undo, save the reasoning in the project's decision log: context, choice, rejected option, and the sign that it should be revisited.

Done when someone else could start from the plan and know when to stop.
