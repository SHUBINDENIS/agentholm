---
name: investigate-incident
description: Investigate a production incident, alert or data mismatch without making it worse. Use for outages, error spikes, failed jobs, wrong numbers and "why did this happen" questions.
---

# Investigate an incident

Read only. Restarts, rollbacks, reruns and data fixes are proposed to a person, with the exact command.

1. Write down what is observed, since when, who is affected, and how you know. Use one time zone.
2. List what changed shortly before: deploys, configuration, data, traffic, dependencies.
3. If harm is ongoing, propose the fastest reversible way to stop it first. Finding the cause can wait.
4. Keep a table: hypothesis, what it predicts, cheapest check, result. Look for the result that would prove you wrong.
5. Failing to read data is not the same as empty data. Mark what you could not check.
6. Confirm the cause by explaining the start time, the scope and the symptoms together.

Finish with a timeline, the cause and its evidence, open questions, and one check that would have caught this earlier. Remove personal data and secrets from anything you quote.
