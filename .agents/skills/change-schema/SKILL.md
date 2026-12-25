---
name: change-schema
description: Change a database schema, stored data format or public API without breaking running clients. Use for migrations, backfills, column or field changes, new indexes, and API versioning.
---

# Change a schema

Old and new code will run at the same time during a deploy. Plan for both.

1. List every reader and writer: services, jobs, reports, exports, clients you do not control.
2. Split the change: add the new shape, write both, backfill, switch reads, then remove the old shape in a later release.
3. Check the lock and duration of each statement on a realistic row count. Build indexes online where the database can.
4. Make the backfill resumable, batched and safe to run twice.
5. Write the way back for each step, and mark the step after which there is none.
6. Test on a copy: migrate, run old code, run new code, roll back, compare row counts and a checksum.

Never run a migration against shared data yourself. Hand over the commands, the expected duration and the check to run after.
