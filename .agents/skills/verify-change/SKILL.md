---
name: verify-change
description: Prove that finished work does what was asked, by running it. Use before reporting a task as done, before a commit or pull request, and when asked to run the project's checks.
---

# Verify a change

1. Take the commands from CI configuration, not from memory. Run the same ones in the same order.
2. Compare with the baseline. Separate failures you caused from failures that were there before.
3. Use the thing itself: call the endpoint, run the command, open the page. For a page, check a narrow screen, the keyboard, empty and error states, and the console.
4. Try to break it: empty, huge, repeated, concurrent, interrupted.
5. Check that new tests can fail: undo the fix or change one value, and watch them go red.
6. Read your own diff. Remove debug output, dead code and unrelated edits.

Report three lists: verified, with the command and result; not verified, with the reason; left for a person. A passing local run says nothing about production, so do not claim it does.
