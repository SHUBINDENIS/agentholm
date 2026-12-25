"""Install, upgrade, adapters, checks and run records, each in a temporary project."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/bin"))
import holm  # noqa: E402


class Project(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "My project"
        self.root.mkdir()

    def install(self, **options):
        result = holm.init(self.root, ROOT, **options)
        holm.sync(self.root)
        return result

    def problems(self, level="error"):
        return [f"{place}: {message}" for kind, place, message in holm.doctor(self.root) if kind == level]

    def read(self, name):
        return json.loads((self.root / name).read_text("utf-8"))


class Install(Project):
    def test_fresh_project_is_healthy(self):
        self.install()
        self.assertEqual(self.problems(), [])
        self.assertEqual(self.problems("warning"), [])
        self.assertEqual(holm.sync(self.root), ([], []))
        self.assertIn(".agents/state/", (self.root / ".gitignore").read_text())

    def test_existing_files_survive(self):
        (self.root / "AGENTS.md").write_text("mine")
        (self.root / ".gitignore").write_text("dist")
        (self.root / ".claude").mkdir()
        mine = {"model": "x", "permissions": {"ask": ["Bash(make:*)"]},
                "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "./mine.sh"}]}]}}
        (self.root / ".claude/settings.json").write_text(json.dumps(mine))
        self.install()
        settings = self.read(".claude/settings.json")
        self.assertEqual((self.root / "AGENTS.md").read_text(), "mine")
        self.assertEqual((self.root / ".gitignore").read_text(), "dist\n.agents/state/\n")
        self.assertEqual(settings["model"], "x")
        self.assertEqual(settings["permissions"]["ask"][0], "Bash(make:*)")
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "./mine.sh")
        self.assertEqual(len(settings["hooks"]["PreToolUse"]), 2)

    def test_upgrade_replaces_only_untouched_files(self):
        self.install()
        kit = self.root.parent / "kit"
        for name in (".agents", "templates"):
            shutil.copytree(ROOT / name, kit / name)
        for name in ("fix-bug", "release"):
            path = kit / f".agents/skills/{name}/SKILL.md"
            path.write_text(path.read_text("utf-8") + "\nNew line.\n", "utf-8")
        changed = self.root / ".agents/skills/release/SKILL.md"
        changed.write_text(changed.read_text("utf-8") + "\nOurs.\n", "utf-8")
        for _ in range(2):  # the project's version stays on every later upgrade too
            result = holm.init(self.root, kit)
            self.assertEqual(result["kept"], [".agents/skills/release/SKILL.md"])
            self.assertIn("Ours.", changed.read_text("utf-8"))
        self.assertIn("New line.", (self.root / ".agents/skills/fix-bug/SKILL.md").read_text("utf-8"))

    def test_choice_of_skills_and_dry_run(self):
        holm.init(self.root, ROOT, dry=True)
        self.assertEqual(list(self.root.iterdir()), [])
        self.install(skills={"fix-bug"})
        self.assertEqual([p.name for p in (self.root / ".agents/skills").iterdir()], ["fix-bug"])
        self.assertEqual(self.problems(), [])


class Adapters(Project):
    def test_policy_change_reaches_every_agent_and_leaves_no_trace_when_removed(self):
        self.install()
        before = (self.root / ".claude/settings.json").read_bytes()
        policy = self.read(".agents/policy.json")
        rule = {"id": "deploy", "run": ["make deploy"], "action": "ask", "reason": "Deploys."}
        policy["commands"].append(rule)
        holm.write(self.root / ".agents/policy.json", holm.dump(policy))
        self.assertEqual(sorted(holm.drift(self.root)), [".claude/settings.json", ".codex/rules/agentholm.rules"])
        holm.sync(self.root)
        self.assertIn("Bash(make deploy:*)", self.read(".claude/settings.json")["permissions"]["ask"])
        self.assertIn('["make", "deploy"]', (self.root / ".codex/rules/agentholm.rules").read_text())
        policy["commands"].remove(rule)
        holm.write(self.root / ".agents/policy.json", holm.dump(policy))
        holm.sync(self.root)
        self.assertEqual((self.root / ".claude/settings.json").read_bytes(), before)

    def test_removed_skill_and_foreign_skill(self):
        self.install()
        shutil.rmtree(self.root / ".agents/skills/release")
        self.assertEqual(holm.sync(self.root)[0], [".claude/skills/release"])
        own = self.root / ".claude/skills/fix-bug"
        own.unlink() if own.is_symlink() else shutil.rmtree(own)
        own.mkdir()
        (own / "SKILL.md").write_text("someone's own")
        self.assertEqual(holm.sync(self.root), ([], [".claude/skills/fix-bug"]))
        self.assertEqual((own / "SKILL.md").read_text(), "someone's own")

    def test_copies_where_links_are_not_available(self):
        with unittest.mock.patch.object(Path, "symlink_to", side_effect=OSError):
            self.install(skills={"fix-bug", "release"})
            copy = self.root / ".claude/skills/fix-bug/SKILL.md"
            self.assertFalse(copy.parent.is_symlink())
            self.assertEqual(holm.drift(self.root), [])
            source = self.root / ".agents/skills/fix-bug/SKILL.md"
            source.write_text(source.read_text("utf-8") + "\nNew.\n", "utf-8")
            shutil.rmtree(self.root / ".agents/skills/release")
            self.assertEqual(sorted(holm.sync(self.root)[0]), [".claude/skills/fix-bug", ".claude/skills/release"])
            self.assertIn("New.", copy.read_text("utf-8"))
            self.assertFalse((self.root / ".claude/skills/release").exists())
            shutil.rmtree(copy.parent)
            copy.parent.write_text("../../.agents/skills/fix-bug")  # Git on Windows without links
            self.assertEqual(holm.sync(self.root), ([".claude/skills/fix-bug"], []))
            self.assertTrue(copy.is_file())

    def test_a_link_that_does_not_open_becomes_a_copy(self):
        original = Path.symlink_to

        def broken(path, target, target_is_directory=False):
            original(path, str(target) + "-missing", target_is_directory)
        try:
            original(self.root / "probe", self.root)
        except OSError:
            self.skipTest("links are not available")
        with unittest.mock.patch.object(Path, "symlink_to", broken):
            self.install(skills={"fix-bug"})
        self.assertTrue((self.root / ".claude/skills/fix-bug/SKILL.md").is_file())
        self.assertEqual(holm.drift(self.root), [])

    @unittest.skipIf(os.name == "nt", "hook commands use sh syntax")
    def test_generated_commands_work_from_a_subfolder(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.install()
        inner = self.root / "src/deep"
        inner.mkdir(parents=True)
        event = json.dumps({"tool_name": "Bash", "tool_input": {"command": "cat .env"}, "cwd": str(inner)}).encode()
        for name in (".claude/settings.json", ".codex/hooks.json"):
            command = self.read(name)["hooks"]["PreToolUse"][-1]["hooks"][0]["command"]
            result = subprocess.run(command, shell=True, cwd=inner, input=event, capture_output=True,
                                    env=dict(os.environ, CLAUDE_PROJECT_DIR=str(self.root)))
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            self.assertIn(b'"deny"', result.stdout)


class Doctor(Project):
    def expect(self, text):
        self.assertTrue(any(text in problem for problem in self.problems()), self.problems())

    def test_each_problem_is_reported(self):
        self.install()
        skill = self.root / ".agents/skills/fix-bug/SKILL.md"
        good = skill.read_text("utf-8")
        for text, message in ((good.replace("name: fix-bug", "name: Fix_Bug"), "name must be"),
                              (good.replace("name: fix-bug", "name: other"), "the folder is"),
                              (good + "\n[x](references/none.md)\n", "broken link"),
                              (good + "\nhi\u202eedoc\n", "hidden character U+202E"),
                              (good + "\n\U000e0041\n", "hidden character U+E0041"),
                              ("no frontmatter", "no frontmatter")):
            skill.write_text(text, "utf-8")
            with self.subTest(message=message):
                self.expect(message)
        skill.write_text(good + "\n`[x](none.md)` \U0001f468\u200d\U0001f4bb\n", "utf-8")
        self.assertEqual(self.problems(), [])
        (self.root / "CLAUDE.md").write_text("See AGENTS.md")
        self.expect("does not import")
        (self.root / "CLAUDE.md").write_text("@AGENTS.md\n")
        (self.root / "AGENTS.md").write_text("я" * 17000, "utf-8")
        self.expect("Codex reads")
        (self.root / "AGENTS.md").write_text("ok")
        (self.root / ".agents/policy.json").write_text("{")
        self.expect("cannot be used")

    def test_rule_without_a_case(self):
        self.install()
        policy = self.read(".agents/policy.json")
        policy["commands"].append({"id": "new-rule", "run": ["make deploy"], "action": "ask", "reason": "Deploys."})
        holm.write(self.root / ".agents/policy.json", holm.dump(policy))
        self.assertTrue(any("new-rule has no case" in p for p in self.problems("warning")))


class Runs(Project):
    def test_evidence_is_required(self):
        self.install()
        run = holm.start_run(self.root, "Починить: \"импорт\"", "agent-a")
        with self.assertRaisesRegex(ValueError, "validation"):
            holm.update_run(self.root, run["run_id"], 1, {"status": "done", "outcome": "fixed"})
        with self.assertRaisesRegex(ValueError, "next step"):
            holm.update_run(self.root, run["run_id"], 1, {"status": "blocked"})
        holm.update_run(self.root, run["run_id"], 1, {"status": "partial", "next_step": "run tests"})
        with self.assertRaisesRegex(ValueError, "revision 2"):
            holm.update_run(self.root, run["run_id"], 1, {"outcome": "late write"})
        self.assertIn("next: run tests", holm.brief(self.root))
        holm.update_run(self.root, run["run_id"], 2, {"status": "done", "outcome": "fixed", "validation": "tests pass"})
        self.assertEqual(holm.brief(self.root), "")
        self.assertEqual(holm.stats(self.root)["runs"], {"done": 1})
        with self.assertRaisesRegex(ValueError, "not a run id"):
            holm.update_run(self.root, "../../AGENTS", 1, {})

    def test_command_line(self):
        self.install()
        out = io.StringIO()
        with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding="utf-8")) as stream:
            self.assertEqual(holm.main(["--root", str(self.root), "run", "start", "task"]), 0)
            self.assertEqual(holm.main(["--root", str(self.root), "run", "list", "--open"]), 0)
            self.assertEqual(holm.main(["--root", str(self.root), "sync", "--check"]), 0)
            self.assertEqual(holm.main(["--root", str(self.root), "doctor"]), 0)
            stream.flush()
            out.write(stream.buffer.getvalue().decode("utf-8"))
        self.assertIn("in-progress task", out.getvalue())
        self.assertIn("0 error(s), 0 warning(s)", out.getvalue())


if __name__ == "__main__":
    unittest.main()
