---
name: change-data-or-model
description: Change a data pipeline, feature, metric, prompt or model with evidence that it got better. Use for ETL, SQL transforms, feature engineering, training, evaluation, prompt edits and LLM pipelines.
---

# Change data or a model

1. State the unit of a row, its key, the time it becomes known, and how late data arrives.
2. Record a baseline before the change: same data, same metric, same seed. Without one there is no improvement to report.
3. Look at the rows. Check nulls, duplicates, ranges, join fan-out and the share of rows lost at each step.
4. Rule out leakage: split by time or entity, fit transforms on training data only, and drop features unknown at prediction time.
5. Choose the metric and the decision threshold before you see results. Report spread across seeds or folds, not one number.
6. Read at least 20 errors by hand and group them by cause.
7. Save what reproduces the run: code version, data snapshot or hash, configuration, environment.

For prompts and LLM steps, keep a frozen set of real cases, change one thing at a time, and calibrate an automatic judge against human labels before trusting it.

Say which numbers come from a real run, on what data, and what was not checked.
