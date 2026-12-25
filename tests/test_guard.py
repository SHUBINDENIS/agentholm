"""The policy cases, the shell parser and the reply format of each agent."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/bin"))
import guard  # noqa: E402
import holm  # noqa: E402


class Cases(unittest.TestCase):
    def test_every_case(self):
        cases = list(holm.guard_cases(ROOT))
        self.assertGreater(len(cases), 50)
        for case, passed, got in cases:
            with self.subTest(case=case):
                self.assertTrue(passed, f"got {got}")

    def test_cases_notice_a_missing_rule(self):
        """Remove each rule in turn. A case set that stays green proves nothing."""
        policy = guard.load_policy(ROOT)
        original = guard.load_policy
        self.addCleanup(setattr, guard, "load_policy", original)
        for kind in ("commands", "pipes", "paths", "content", "tools"):
            for index, rule in enumerate(policy[kind]):
                weaker = copy.deepcopy(policy)
                del weaker[kind][index]
                guard.load_policy = lambda root, weaker=weaker: weaker
                with self.subTest(rule=rule["id"]):
                    self.assertFalse(all(passed for _, passed, _ in holm.guard_cases(ROOT)))


class Shell(unittest.TestCase):
    def words(self, text):
        return [words for words, _ in guard.expand(text)[0]]

    def test_structure(self):
        for text, want in {
            "a b; c && d || e | f": [["a", "b"], ["c"], ["d"], ["e"], ["f"]],
            "A=1 env B=2 timeout -s KILL 5 make x": [["make", "x"]],
            "a 'b; c' \"d && e\" f\\ g": [["a", "b; c", "d && e", "f g"]],
            "(cd x; make)": [["cd", "x"], ["make"]],
            "a \\\n b": [["a", "b"]],
            "eval \"git push\"": [["eval", "git push"], ["git", "push"]],
        }.items():
            with self.subTest(text=text):
                self.assertEqual(self.words(text), want)

    def test_redirects(self):
        _, reads, writes = guard.expand("sort < in > out 2>> log 2>&1 &> all")
        self.assertEqual((reads, writes), (["in"], ["out", "log", "all"]))

    def test_unfinished_input_does_not_hang_or_crash(self):
        for text in ("'", '"', "`", "$(", "a <<EOF\nb", "a >", "\\", "\"$(", "((", "a <<", "\"`"):
            with self.subTest(text=text):
                guard.expand(text)

    def test_deep_nesting_ends(self):
        guard.expand("$(" * 300 + "x" + ")" * 300)
        guard.expand("bash -c '" * 50 + "x")


class Paths(unittest.TestCase):
    def test_link_to_a_protected_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env").write_text("A=1")
            try:
                (root / "plain.txt").symlink_to(root / ".env")
            except OSError:
                self.skipTest("links are not available")
            policy = guard.load_policy(ROOT)
            event = {"tool_name": "Read", "tool_input": {"file_path": "plain.txt"}, "cwd": folder}
            self.assertEqual(guard.decide(policy, event, root)[1]["id"], "secret-files")

    def test_delete_is_separate_from_write(self):
        policy = guard.load_policy(ROOT)
        policy["paths"] = [{"id": "notes", "paths": ["Notes/**"], "except": ["Notes/tmp/**"], "delete": "ask", "reason": "r"}]
        for command, want in {"rm -r Notes": "ask", "rm Notes/a.md": "ask", "mv Notes/a.md b": "ask", "rm Notes/tmp/x": None,
                              "echo x >> Notes/a.md": None, "cat Notes/a.md": None, "rm Notesy": None}.items():
            found = guard.decide(policy, {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(ROOT)}, ROOT)
            with self.subTest(command=command):
                self.assertEqual(found and found[0], want)
        patch = "*** Begin Patch\n*** Delete File: Notes/a.md\n*** End Patch"
        event = {"tool_name": "apply_patch", "tool_input": {"command": patch}, "cwd": str(ROOT)}
        self.assertEqual(guard.decide(policy, event, ROOT)[0], "ask")

    def test_unicode_and_case_variants_are_the_same_file(self):
        rule = {"paths": ["Архив й/**"]}
        self.assertTrue(guard.path_hits(rule, guard.path_forms("архив и\u0306/a.md", "/r", "/r")))


class Protocol(unittest.TestCase):
    def call(self, harness, event, script=None):
        result = subprocess.run([sys.executable, "-B", str(script or ROOT / ".agents/bin/guard.py"), "--harness", harness],
                                input=event if isinstance(event, bytes) else json.dumps(event).encode(),
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout else None

    def decision(self, *args):
        return ((self.call(*args) or {}).get("hookSpecificOutput") or {}).get("permissionDecision")

    def test_claude_and_codex(self):
        push = {"tool_name": "Bash", "tool_input": {"command": "git push"}}
        secret = {"tool_name": "Bash", "tool_input": {"command": "cat .env"}}
        self.assertEqual(self.decision("claude", push), "ask")
        self.assertIsNone(self.call("codex", push))  # .codex/rules asks instead
        self.assertEqual(self.decision("claude", secret), "deny")
        self.assertEqual(self.decision("codex", secret), "deny")
        self.assertIsNone(self.call("claude", {"tool_name": "Bash", "tool_input": {"command": "ls"}}))

    def test_codex_patch(self):
        patch = "*** Begin Patch\n*** Update File: .agents/policy.json\n+{}\n*** End Patch"
        self.assertEqual(self.decision("codex", {"tool_name": "apply_patch", "tool_input": {"command": patch}}), "deny")
        self.assertIsNone(self.call("codex", {"tool_name": "apply_patch", "tool_input": {
            "command": "*** Begin Patch\n*** Add File: a.py\n+x = 1\n*** End Patch"}}))

    def test_antigravity(self):
        def event(name, **args):
            return {"hookEventName": "PreToolUse", "cwd": str(ROOT), "toolCall": {"name": name, "args": args}}
        self.assertEqual(self.call("antigravity", event("run_command", CommandLine="git push"))["decision"], "ask")
        self.assertEqual(self.call("antigravity", event("read_file", Path=".env"))["decision"], "deny")
        self.assertEqual(self.call("antigravity", event("write_file", Path=".env", Content="A"))["decision"], "deny")
        self.assertIsNone(self.call("antigravity", event("run_command", CommandLine="ls")))

    def test_broken_input_or_policy_never_passes_silently(self):
        self.assertEqual(self.decision("claude", b"not json"), "ask")
        self.assertEqual(self.decision("codex", b"not json"), "deny")
        self.assertEqual(self.call("antigravity", b"")["decision"], "ask")
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / ".agents/bin/guard.py"
            script.parent.mkdir(parents=True)
            script.write_bytes((ROOT / ".agents/bin/guard.py").read_bytes())
            (Path(folder) / ".agents/policy.json").write_text('{"commands": [{"id": "x"}]}')
            self.assertEqual(self.decision("claude", {"tool_name": "Bash", "tool_input": {"command": "ls"}}, script), "ask")
            self.assertNotIn("ls", (Path(folder) / ".agents/state/guard.jsonl").read_text())


if __name__ == "__main__":
    unittest.main()
