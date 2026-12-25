---
name: release
description: Prepare a release that a person can publish and undo. Use for version bumps, changelogs, tags, deployment checklists and rollbacks.
---

# Prepare a release

1. List what changed since the last tag, from commits and merged work. Mark breaking changes and migrations.
2. Choose the version from the project's own rule. Without one, use semantic versioning.
3. Write the changelog for users: what they can do now, what they must change.
4. Build from a clean checkout. Install the built artifact somewhere empty and use it.
5. Check the contents of the artifact for secrets, personal paths, large files and missing licenses.
6. Write the rollback with exact commands, and what it cannot undo.
7. Name the signals to watch after release and the value that means "roll back".

Stop there. Pushing the tag, publishing the package and deploying need a person's explicit yes for this version.
