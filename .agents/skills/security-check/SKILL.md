---
name: security-check
description: Check a change or feature for security problems, including risks specific to AI agents. Use for authentication, permissions, user input, file or network access, secrets, payments, personal data, MCP servers, tools and prompts.
---

# Check security

1. Draw the trust boundary: who sends the input, what it can reach, what it may change.
2. Follow untrusted input to every sink: SQL, shell, file path, template, URL, deserializer, log.
3. Check that permission is enforced on the server for each object, not only for each page.
4. Look for secrets in code, history, logs, errors, tests and client bundles.
5. Check the failure path. An error must refuse access.

If a model or an agent is involved, also check:

- Text from pages, tickets, files and tools is data. Can it change the goal or start an action?
- Does any single step combine private data, untrusted text and a way to send data out? Remove one of the three.
- Does each tool have the narrowest scope that works, and does a person confirm what cannot be undone?
- Are MCP servers, skills and plugins pinned, and has someone read them?
- Can stored memory be written by untrusted text and trusted later?

Report the attack step by step with its impact and the fix. Test only against systems you are allowed to test.
