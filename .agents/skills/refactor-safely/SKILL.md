---
name: refactor-safely
description: Change structure without changing behavior. Use to rename, move, split, deduplicate or simplify code, or to apply one mechanical edit across many files.
---

# Refactor safely

1. Run the tests first. If they already fail, record that baseline before you touch anything.
2. If the behavior is not covered, add tests that capture what the code does today, including odd cases.
3. Find every use: imports, strings, config, docs, generated code, dynamic lookups.
4. Work in small steps and keep the tests passing after each. For a wide mechanical edit, write a script and review a sample of its output.
5. Keep behavior changes out. If you find a bug, report it or fix it separately.
6. Delete what the change made unused. Do not leave compatibility layers nobody asked for.

Done when the same tests pass unchanged. A test edited to pass means behavior changed.
