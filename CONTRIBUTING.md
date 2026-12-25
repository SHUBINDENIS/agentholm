# Contributing

```bash
python3 -B -m unittest discover -s tests && python3 -B .agents/bin/holm.py doctor
```

- **A guard rule** needs two cases in `.agents/evals/guard.json`: one that fires and a similar one that stays silent. Explain which real mistake it prevents.
- **A skill** needs a trigger that no other skill has, and stays under 60 lines. Say what went wrong without it.
- **A claim about an agent** needs a link and a date in `docs/standards.md`.
- After editing `.agents/`, run `holm.py sync` and commit the generated files.
- Removing a rule that no longer helps is as welcome as adding one.

The code uses only the Python standard library and supports Python 3.9.
