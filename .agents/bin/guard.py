#!/usr/bin/env python3
"""Agentholm guard: one policy, several coding agents.

Reads a pre-tool event on stdin, checks it against .agents/policy.json and
answers in the calling agent's own format. It never answers "allow": when no
rule matches it stays silent and the agent's normal permission flow applies.

This is a guardrail against mistakes, not a sandbox. A program the agent
writes and then runs is not inspected. See docs/threat-model.md.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RANK = {"ask": 1, "deny": 2}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
KEYWORDS = {"{", "}", "!", "if", "then", "elif", "else", "fi", "while", "until", "do", "done", "for", "in"}
# Prefix commands that run another command, with the options that take a value.
WRAPPERS = {
    "sudo": {"-u", "-g", "-h", "-p"}, "env": {"-u", "-C", "-S"}, "xargs": {"-n", "-I", "-P", "-L", "-d", "-s"},
    "nice": {"-n"}, "timeout": {"-s", "-k"}, "stdbuf": {"-i", "-o", "-e"}, "command": set(), "builtin": set(),
    "exec": {"-a"}, "nohup": set(), "time": set(), "caffeinate": {"-t", "-w"},
}
# Options placed before the subcommand that take a value: `git -C dir push`.
VALUE_OPTIONS = {
    "git": {"-C", "-c", "--git-dir", "--work-tree", "--namespace"},
    "gh": {"-R", "--repo"},
    "docker": {"-H", "--host", "-c", "--context", "--config"},
    "kubectl": {"-n", "--namespace", "--context", "--kubeconfig", "--cluster", "--user"},
    "npm": {"--prefix", "-w", "--workspace"},
    "aws": {"--profile", "--region", "--output"},
}
WRITERS = {"cp", "tee", "touch", "truncate", "ln", "install", "chmod", "chown"}
DELETERS = {"rm", "rmdir", "unlink", "shred", "trash", "mv"}
NAMES_ONLY = {"echo", "printf", "test", "[", "[[", "ls", "stat", "find", "basename", "dirname", "mkdir"}


# ---------------------------------------------------------------- shell text

def _closing(text, start, opener="(", closer=")"):
    """Index of the bracket that closes the one before `start`."""
    depth, i, quote = 1, start, None
    while i < len(text):
        c = text[i]
        if c == "\\" and quote != "'":
            i += 2
            continue
        if quote:
            quote = None if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == opener:
            depth += 1
        elif c == closer:
            depth -= 1
            if not depth:
                return i
        i += 1
    return len(text)


def parse_shell(text, depth=0):
    """Split shell text into simple commands.

    Returns (commands, reads, writes). A command is (words, piped), where
    piped is True when it reads from the previous command.
    """
    commands, reads, writes = [], [], []
    words, word, piped, target = [], None, False, None
    nested, heredocs = [], []
    i = 0

    def end_word():
        nonlocal word, target
        if word is None:
            return
        if target == "<<":
            heredocs.append((word, words[:]))
        elif target:
            (reads if target == "<" else writes).append(word)
        else:
            words.append(word)
        word, target = None, None

    def end_command(next_piped=False):
        nonlocal words, piped
        end_word()
        if words:
            commands.append((words, piped))
        words, piped = [], next_piped

    while i < len(text):
        c = text[i]
        if c == "\\":
            if text[i + 1:i + 2] != "\n":
                word = (word or "") + text[i + 1:i + 2]
            i += 2
        elif c == "'":
            end = text.find("'", i + 1)
            end = len(text) if end < 0 else end
            word = (word or "") + text[i + 1:end]
            i = end + 1
        elif c == '"':
            word = word or ""
            i += 1
            while i < len(text) and text[i] != '"':
                if text[i] == "\\":
                    word += text[i + 1:i + 2]
                    i += 2
                elif text.startswith("$(", i):
                    end = _closing(text, i + 2)
                    nested.append(text[i + 2:end])
                    word += "$()"
                    i = end + 1
                elif text[i] == "`":
                    end = text.find("`", i + 1)
                    end = len(text) if end < 0 else end
                    nested.append(text[i + 1:end])
                    i = end + 1
                else:
                    word += text[i]
                    i += 1
            i += 1
        elif text.startswith(("$(", "<(", ">("), i):
            end = _closing(text, i + 2)
            nested.append(text[i + 2:end])
            word = (word or "") + "$()"
            i = end + 1
        elif c == "`":
            end = text.find("`", i + 1)
            end = len(text) if end < 0 else end
            nested.append(text[i + 1:end])
            word = (word or "") + "$()"
            i = end + 1
        elif c == "#" and word is None:
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
        elif c in " \t\r":
            end_word()
            i += 1
        elif c in "<>" or text.startswith("&>", i):
            if word is not None and word.isdigit():
                word = None  # file descriptor in `2>file`
            end_word()
            if text.startswith("<<<", i):
                i += 3
                continue
            if text.startswith("<<", i):
                target = "<<"
                i += 3 if text.startswith("<<-", i) else 2
                continue
            target = "<" if c == "<" else ">"
            i += 2 if text.startswith(("&>", ">>", ">|"), i) else 1
            if text.startswith("&", i):  # `>&1` duplicates a descriptor
                target = None
                i += 1
                while i < len(text) and (text[i].isdigit() or text[i] == "-"):
                    i += 1
        elif c == "\n":
            end_command()
            i += 1
            for mark, owner in heredocs:
                body = re.compile(r"(.*?)^\t*" + re.escape(mark) + r"[ \t]*$", re.S | re.M).match(text, i)
                stop = body.end() if body else len(text)
                if owner and os.path.basename(owner[0]) in SHELLS:
                    nested.append(body.group(1) if body else text[i:])
                i = stop
            heredocs.clear()
        elif c in ";|&()":
            single_pipe = c == "|" and text[i + 1:i + 2] != "|"
            end_command(next_piped=single_pipe)
            i += 2 if text[i:i + 2] in ("&&", "||", "|&", ";;") else 1
        else:
            word = (word or "") + c
            i += 1
    end_command()

    if depth < 5:
        for inner in nested:
            sub = parse_shell(inner, depth + 1)
            commands += sub[0]
            reads += sub[1]
            writes += sub[2]
    return commands, reads, writes


def unwrap(words):
    """Drop keywords, assignments and wrappers in front of the real command."""
    words = list(words)
    while words:
        head = os.path.basename(words[0])
        if words[0] in KEYWORDS or re.match(r"[A-Za-z_]\w*\+?=", words[0]):
            words.pop(0)
        elif head in WRAPPERS:
            words.pop(0)
            while words and (words[0].startswith("-") or "=" in words[0].split("/")[0]):
                if words.pop(0) in WRAPPERS[head] and words:
                    words.pop(0)
            if head == "timeout" and words:
                words.pop(0)
        else:
            words[0] = head
            break
    return words


def expand(text, depth=0):
    """Every simple command in `text`, following `sh -c` and `eval`."""
    commands, reads, writes = parse_shell(text)
    result = []
    for words, piped in commands:
        words = unwrap(words)
        if not words:
            continue
        result.append((words, piped))
        inner = None
        if words[0] in SHELLS:
            for n, item in enumerate(words[1:], 1):
                if re.fullmatch(r"-[a-z]*c[a-z]*", item) and n + 1 < len(words):
                    inner = words[n + 1]
                    break
        elif words[0] == "eval":
            inner = " ".join(words[1:])
        if inner and depth < 5:
            sub = expand(inner, depth + 1)
            result += sub[0]
            reads += sub[1]
            writes += sub[2]
    return result, reads, writes


def positional(words):
    """Words without options, so `git -C dir push` reads as `git push`."""
    takes_value = VALUE_OPTIONS.get(words[0], set())
    result, skip = [], False
    for item in words:
        if skip:
            skip = False
        elif item.startswith("-") and len(item) > 1:
            skip = item in takes_value
        else:
            result.append(item)
    return result


def has_flag(words, flag):
    for item in words[1:]:
        if item == flag or (flag.startswith("--") and item.startswith(flag + "=")):
            return True
        if re.fullmatch(r"-[A-Za-z]", flag) and re.fullmatch(r"-[A-Za-z]+", item) and flag[1] in item[1:]:
            return True
    return False


# --------------------------------------------------------------------- paths

def fold(text):
    return unicodedata.normalize("NFC", text).casefold()


@functools.lru_cache(maxsize=None)
def glob_regex(pattern):
    """`*` stays inside one folder, `**` crosses folders, `dir/**` includes dir itself."""
    out, i = "", 0
    pattern = fold(pattern)
    tail = r"\Z"
    if pattern.endswith("/**"):
        pattern, tail = pattern[:-3], r"(?:/.*)?\Z"
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            out += ".*"
            i += 2
        elif pattern[i] == "*":
            out += "[^/]*"
            i += 1
        elif pattern[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(pattern[i])
            i += 1
    return re.compile(out + tail)


def path_forms(raw, cwd, root):
    """The path as written and with links resolved, relative to the root when inside it."""
    path = os.path.expanduser(raw.replace("$HOME", "~").replace("${HOME}", "~"))
    full = os.path.normpath(os.path.join(cwd or root, path))
    forms = set()
    for item in (full, os.path.realpath(full)):
        for base in (str(root), os.path.realpath(root)):
            if item == base or item.startswith(base.rstrip("/\\") + os.sep):
                item = os.path.relpath(item, base)
                break
        forms.add(fold(item.replace(os.sep, "/")).lstrip("/"))
    return forms


def path_hits(rule, forms):
    if any(glob_regex(p).match(f) for p in rule.get("except", []) for f in forms):
        return False
    return any(glob_regex(p.lstrip("/")).match(f) for p in rule["paths"] for f in forms)


# -------------------------------------------------------------------- policy

def as_list(value):
    return [value] if isinstance(value, str) else list(value or [])


def load_policy(root=ROOT):
    policy = json.loads((Path(root) / ".agents" / "policy.json").read_text("utf-8"))
    for kind in ("commands", "pipes", "paths", "content", "tools"):
        for rule in policy.setdefault(kind, []):
            if not rule.get("id") or not rule.get("reason"):
                raise ValueError(f"{kind}: every rule needs an id and a reason")
            actions = [rule.get(k) for k in ("read", "write", "delete")] if kind == "paths" else [rule.get("action")]
            if not any(actions) or any(a not in (None, "ask", "deny") for a in actions):
                raise ValueError(f"{rule['id']}: action must be ask or deny")
            for expression in as_list(rule.get("regex")):
                re.compile(expression)
    return policy


def check_command(policy, text, cwd, root):
    found = []
    commands, reads, writes = expand(text)
    deletes, previous = [], None
    for words, piped in commands:
        plain = positional(words)
        for rule in policy["commands"]:
            for run in as_list(rule["run"]):
                want = run.split()
                if plain[:len(want)] != want:
                    continue
                if rule.get("with") and not any(has_flag(words, f) for f in rule["with"]):
                    continue
                if rule.get("targets") and not set(plain[len(want):]) & set(rule["targets"]):
                    continue
                found.append((rule["action"], rule, "command"))
                break
        if piped and previous:
            for rule in policy["pipes"]:
                if previous[0] in rule["from"] and words[0] in rule["to"]:
                    found.append((rule["action"], rule, "command"))
        previous = words

        edits = words[0] in WRITERS or (words[0] in {"sed", "perl"} and has_flag(words, "-i"))
        if words[0] not in NAMES_ONLY:
            skip = False
            for item in words[1:]:
                if skip:
                    skip = False
                    continue
                skip = item == "--env-file"
                value = item.split("=", 1)[1] if item.startswith("--") and "=" in item else item
                if item.startswith("--env-file=") or value.startswith("-") or not value or "\n" in value:
                    continue
                (deletes if words[0] in DELETERS else writes if edits else reads).append(value)
                if words[0] in ("cp", "mv"):
                    reads.append(value)
    for access, values in (("read", reads), ("write", writes), ("delete", deletes)):
        for value in values:
            found += check_path(policy, value, access, cwd, root)
    return found + check_content(policy, text)


def check_path(policy, raw, access, cwd, root):
    if len(raw) > 4096 or "\0" in raw:
        return []
    forms = path_forms(raw, cwd, root)
    found = []
    for rule in policy["paths"]:
        action = rule.get(access) or (rule.get("write") if access == "delete" else None)
        if action and path_hits(rule, forms):
            found.append((action, rule, access))
    return found


def check_content(policy, text):
    return [(rule["action"], rule, "content") for rule in policy["content"]
            if any(re.search(expression, text) for expression in as_list(rule["regex"]))]


def check_tool(policy, name):
    return [(rule["action"], rule, "tool") for rule in policy["tools"]
            if any(glob_regex(p).match(fold(name)) for p in as_list(rule["match"]))]


def actions_of(event):
    """Turn an agent's event into (tool, cwd, [(kind, value)])."""
    call = event.get("toolCall")
    if call:  # Antigravity
        name, data = call.get("name", ""), call.get("args") or {}
        path = data.get("Path")
        kinds = {"run_command": [("command", data.get("CommandLine"))], "read_file": [("read", path)],
                 "write_file": [("write", path), ("content", data.get("Content"))],
                 "edit_file": [("write", path), ("content", data.get("Replacement"))]}
        return name, event.get("cwd"), kinds.get(name, [("tool", name)])
    name, data = event.get("tool_name", ""), event.get("tool_input") or {}
    if name == "Bash":
        items = [("command", data.get("command"))]
    elif name == "apply_patch":
        patch = data.get("command") or data.get("patch") or ""
        items = [("delete" if verb == "Delete File" else "write", path.strip()) for verb, path in
                 re.findall(r"^\*\*\* (Add File|Update File|Delete File|Move to): (.+)$", patch, re.M)]
        items.append(("content", "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+"))))
    elif name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        new = [data.get("content"), data.get("new_string"), data.get("new_source")]
        new += [edit.get("new_string") for edit in data.get("edits") or []]
        items = [("write", data.get("file_path") or data.get("notebook_path")), ("content", "\n".join(filter(None, new)))]
    elif name in ("Read", "Grep", "Glob"):
        items = [("read", data.get("file_path") or data.get("path"))]
    else:
        items = [("tool", name)]
    return name, event.get("cwd"), items


def decide(policy, event, root=ROOT):
    """The strictest matching rule as (action, rule, kind), or None."""
    _, cwd, items = actions_of(event)
    found = []
    for kind, value in items:
        if not value:
            continue
        if kind == "command":
            found += check_command(policy, value, cwd, root)
        elif kind in ("read", "write", "delete"):
            found += check_path(policy, value, kind, cwd, root)
        elif kind == "content":
            found += check_content(policy, value)
        else:
            found += check_tool(policy, value)
    return max(found, key=lambda item: RANK[item[0]], default=None)


# ------------------------------------------------------------------ protocol

def answer(harness, action, reason, kind):
    """The reply for one agent, or None when it should stay silent."""
    if harness == "antigravity":
        return {"decision": action, "reason": reason}
    if harness == "codex" and action == "ask":
        if kind == "command":
            return None  # .codex/rules asks the person natively
        action = "deny"
        reason += " Codex hooks cannot ask, so a person has to make this change."
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": action,
                                   "permissionDecisionReason": reason}}


def record(harness, tool, rule_id, action):
    """Count decisions. Commands, paths and contents are never logged."""
    try:
        state = ROOT / ".agents" / "state"
        state.mkdir(exist_ok=True)
        with open(state / "guard.jsonl", "a", encoding="utf-8") as stream:
            stream.write(json.dumps({"t": int(time.time()), "agent": harness, "tool": tool,
                                     "rule": rule_id, "action": action}) + "\n")
    except OSError:
        pass


def main():
    harness = sys.argv[sys.argv.index("--harness") + 1] if "--harness" in sys.argv else "claude"
    tool = ""
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        tool = actions_of(event)[0]
        found = decide(load_policy(), event)
        if not found:
            return
        action, rule, kind = found
        rule_id, reason = rule["id"], f"[{rule['id']}] {rule['reason']}"
    except Exception as error:  # A broken guard must not look like a passed check.
        action, kind, rule_id = "ask", "error", "guard-error"
        reason = f"[guard-error] The guard could not check this call ({type(error).__name__}: {error})."
    record(harness, tool, rule_id, action)
    reply = answer(harness, action, reason, kind)
    if reply:
        sys.stdout.buffer.write(json.dumps(reply, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    main()
