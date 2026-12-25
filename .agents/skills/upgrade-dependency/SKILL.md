---
name: upgrade-dependency
description: Add, upgrade, replace or remove a dependency, runtime or framework. Use for version bumps, vulnerability fixes, lockfile changes and deprecations.
---

# Upgrade a dependency

1. For a new package, first check whether the standard library or an existing dependency already does it.
2. Confirm the exact name in the official documentation. Names suggested from memory may not exist or may belong to an attacker.
3. Read the changelog between the two versions. List the breaking changes that touch code in this project.
4. Change one dependency at a time through the package manager. Never edit a lockfile by hand.
5. Read the lockfile diff: new transitive packages, new install scripts, changed registries.
6. Run the full checks, then the app itself. Search the output for new deprecation warnings.

For a vulnerability, show whether the vulnerable code is reachable here, and check that the installed version really changed.
