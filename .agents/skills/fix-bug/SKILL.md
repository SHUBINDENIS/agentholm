---
name: fix-bug
description: Fix a defect from its root cause, with a failing check first. Use for wrong behavior, a crash, a failing or flaky test, a regression, or a slow path that used to be fast.
---

# Fix a bug

1. Reproduce it with the smallest command you can. If you cannot, say so and collect evidence; do not guess at a patch.
2. Turn the reproduction into an automated check and watch it fail for the right reason.
3. Find the cause. Follow the bad value back to where it first becomes wrong. For a regression, use `git log` or `git bisect`.
4. Name the cause in one sentence that explains every symptom. If a symptom is left over, keep looking.
5. Fix it where it starts. Search for the same mistake elsewhere and report what you find.
6. Run the new check, then the whole affected suite.

- After two failed fixes, stop editing. List what each attempt ruled out and look again at step 3.
- A flaky test is a bug in the test or the code. Repeat it 20 or more times before and after. Retries and longer sleeps hide it.
- For speed, measure before and after on the same input.

Report the cause, the fix, the check that now guards it, and anything you could not reproduce.
