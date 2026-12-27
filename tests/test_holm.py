"""Install, upgrade, adapters, checks, updates and run records, each in a temporary project."""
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
import zipfile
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

    def test_upgrade_removes_a_rule_that_the_release_dropped(self):
        kit = self.root.parent / "kit"
        for name in (".agents", "templates"):
            shutil.copytree(ROOT / name, kit / name, ignore=shutil.ignore_patterns("state"))
        for name, key, field in (("policy", "commands", "id"), ("evals/guard", "cases", "rule")):
            data = json.loads((kit / f".agents/{name}.json").read_text("utf-8"))
            data[key] = [item for item in data[key] if item.get(field) != "publish-package"]
            holm.write(kit / f".agents/{name}.json", holm.dump(data))
        path = self.root / ".claude/settings.json"
        # The second rule is also in the kit. The project had it first, so it stays when the kit drops it.
        mine = {"model": "x", "permissions": {"allow": ["Bash(ls:*)"], "ask": ["Bash(make:*)", "Bash(docker push:*)"]}}
        holm.write(path, holm.dump(mine))
        self.install()
        settings = self.read(".claude/settings.json")
        self.assertIn("Bash(npm publish:*)", settings["permissions"]["ask"])
        settings["permissions"]["ask"].append("Bash(make deploy:*)")
        holm.write(path, holm.dump(settings))

        holm.init(self.root, kit)
        holm.sync(self.root)
        rules = holm.native_rules(json.loads((kit / ".agents/policy.json").read_text("utf-8")))["ask"]
        after = self.read(".claude/settings.json")
        self.assertCountEqual(after["permissions"].pop("ask"),
                              ["Bash(make:*)", "Bash(docker push:*)", "Bash(make deploy:*)", *rules])
        del settings["permissions"]["ask"]
        self.assertEqual(after, settings)
        self.assertEqual(self.problems(), [])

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

    def test_a_sync_that_stopped_halfway_still_knows_its_rules(self):
        holm.init(self.root, ROOT)
        (self.root / ".codex").write_text("in the way")
        with self.assertRaises(OSError):
            holm.sync(self.root)
        self.assertTrue((self.root / ".claude/settings.json").is_file())
        (self.root / ".codex").unlink()
        holm.sync(self.root)
        self.assertEqual(self.read(holm.MANIFEST)["claude"], holm.native_rules(self.read(".agents/policy.json")))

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

    def test_a_generated_subagent_without_its_source_is_named_not_deleted(self):
        self.install()
        path = self.root / ".claude/agents/explorer.md"
        path.write_bytes(path.read_bytes() + b"\nOurs.\n")
        (self.root / ".agents/agents/explorer.md").unlink()
        names = [".claude/agents/explorer.md", ".codex/agents/explorer.toml"]
        self.assertEqual(holm.sync(self.root), ([], names))
        self.assertIn(b"Ours.", path.read_bytes())
        result = subprocess.run([sys.executable, "-B", str(self.root / ".agents/bin/holm.py"), "sync"],
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 1)
        for name in names:
            self.assertIn(f"kept {name}: its subagent is gone, but the file may hold your edits", result.stdout)
        text = path.read_text("utf-8")  # to keep it, a person takes out the line that makes it ours
        path.write_text("\n".join(line for line in text.splitlines() if "Generated by" not in line), "utf-8")
        (self.root / names[1]).unlink()
        self.assertEqual(holm.sync(self.root), ([], []))
        self.assertEqual(self.problems(), [])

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


class Updates(Project):
    FIX, NEW = ".agents/skills/fix-bug/SKILL.md", ".agents/skills/new-skill/SKILL.md"
    OLD, HELPER = ".agents/skills/release/SKILL.md", ".agents/agents/helper.md"

    def setUp(self):
        super().setUp()
        self.install()

    def text(self, name):
        return (self.root / name).read_bytes().decode("utf-8").replace("\r\n", "\n")

    def package(self, texts, name="package", **fields):
        """A folder with an update. `texts` maps a path to its new text, or to None to remove it."""
        folder = self.root.parent / name
        shutil.rmtree(folder, ignore_errors=True)
        listed = []
        for path, text in texts.items():
            if text is not None:
                holm.write(folder / path, text.encode("utf-8"))
            listed.append({"path": path, "before": holm.look(self.root / path),
                           "after": None if text is None else holm.digest(text.encode("utf-8"))})
        info = {"id": name, "version": "1.0.0", "requires": "0.1.0", "channel": "canary", "kind": "skill-text",
                "candidate": "test-1", "summary": "A test update.", "files": listed}
        holm.write(folder / "update.json", holm.dump(dict(info, **fields)))
        return folder

    def everything(self):
        """A package that changes, adds and removes both a skill and a subagent."""
        def skill(name):
            return f"---\nname: {name}\ndescription: Test.\n---\n\nSteps.\n"
        return self.package({
            self.FIX: self.text(self.FIX) + "\nBetter.\n", self.NEW: skill("new-skill"),
            ".agents/skills/new-skill/references/more.md": "More.\n", self.OLD: None,
            self.HELPER: skill("helper").replace("Test.", "Test.\naccess: read"), ".agents/agents/explorer.md": None})

    def snapshot(self, state=False):
        """Exact bytes, modes and links of the whole project. State files are ours, so they count only on request."""
        found = {}
        for folder, folders, files in os.walk(self.root):
            if Path(folder) == self.root / ".agents" and not state and "state" in folders:
                folders.remove("state")
            for name in folders + files:
                path = Path(folder, name)
                key = path.relative_to(self.root).as_posix()
                if path.is_symlink():
                    found[key] = os.readlink(path)
                else:
                    found[key] = "folder" if path.is_dir() else (path.read_bytes(), path.stat().st_mode)
        return found

    def refuse(self, package, message, state=False):
        before = self.snapshot(state)
        with self.assertRaisesRegex(ValueError, message):
            holm.update(self.root, package)
        self.assertEqual(self.snapshot(state), before)

    def states(self):
        return [(row[0], row[3]) for row in holm.history(self.root)]

    def check_round_trip(self):
        for name in (self.FIX, ".claude/agents/reviewer.md"):  # as Git writes them on Windows
            path = self.root / name
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        os.chmod(self.root / self.OLD, 0o600)
        before = self.snapshot()
        self.assertEqual(holm.update(self.root, self.everything())[0], "new")
        self.assertEqual(self.problems(), [])
        self.assertIn("Better.", self.text(".claude/skills/fix-bug/SKILL.md"))
        self.assertTrue((self.root / ".claude/skills/new-skill/references/more.md").is_file())
        self.assertTrue((self.root / ".codex/agents/helper.toml").is_file())
        for gone in (".agents/skills/release", ".claude/skills/release", ".claude/agents/explorer.md",
                     ".codex/agents/explorer.toml"):
            self.assertFalse(os.path.lexists(self.root / gone), gone)
        known = self.read(holm.MANIFEST)["files"]
        self.assertEqual(known[self.FIX], holm.look(self.root / self.FIX))
        self.assertNotIn(self.OLD, known)
        self.assertEqual(self.states(), [("package", "installed")])
        self.assertEqual(holm.rollback(self.root, "package"), "new")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.states(), [("package", "rolled-back")])
        self.assertEqual(sorted(p.name for p in (self.root / holm.UPDATES).iterdir()), ["history.json", "lock"])

    def test_install_and_exact_rollback(self):
        self.check_round_trip()

    def test_install_and_exact_rollback_with_copied_skills(self):
        with unittest.mock.patch.object(Path, "symlink_to", side_effect=OSError):
            shutil.rmtree(self.root / ".claude/skills")
            holm.sync(self.root)
            self.assertFalse((self.root / ".claude/skills/fix-bug").is_symlink())
            self.check_round_trip()

    def test_zip(self):
        folder = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"})
        archive = shutil.make_archive(str(folder), "zip", folder)
        before = self.snapshot()
        holm.update(self.root, Path(archive))
        self.assertIn("Better.", self.text(self.FIX))
        holm.rollback(self.root, "package")
        self.assertEqual(self.snapshot(), before)

    def test_same_id_changes_nothing(self):
        package = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"})
        holm.update(self.root, package)
        before = self.snapshot(state=True)
        self.assertEqual(holm.update(self.root, package)[0], "installed")
        self.assertEqual(holm.update(self.root, self.package({self.NEW: "other"}))[0], "installed")
        self.assertEqual(self.snapshot(state=True), before)
        holm.rollback(self.root, "package")
        before = self.snapshot(state=True)
        self.assertEqual(holm.update(self.root, package)[0], "rolled-back")
        self.assertEqual(holm.rollback(self.root, "package"), "rolled-back")
        self.assertEqual(self.snapshot(state=True), before)

    def test_dry_run_writes_nothing(self):
        package = self.everything()
        before = self.snapshot(state=True)
        state, info, content = holm.update(self.root, package, dry=True)
        lines = list(holm.describe(self.root, info["files"], content, text=True))
        self.assertEqual(state, "planned")
        self.assertIn("remove " + self.OLD, lines)
        self.assertIn("  +Better.", lines)
        self.assertEqual(self.snapshot(state=True), before)

    def test_an_error_at_any_write_leaves_no_trace(self):
        package, original = self.everything(), holm.write
        before = self.snapshot()
        for error in (OSError, KeyboardInterrupt):
            for step in range(1, 100):
                calls = iter(range(1, 1000))

                def failing(path, data):
                    if next(calls) == step:
                        raise error("stop")
                    original(path, data)
                with unittest.mock.patch.object(holm, "write", failing):
                    try:
                        holm.update(self.root, package)
                        break
                    except (ValueError, KeyboardInterrupt):
                        pass
                with self.subTest(error=error, step=step):
                    self.assertEqual(self.snapshot(), before)
                    self.assertEqual(self.states(), [])
            self.assertGreater(step, 10)
            holm.rollback(self.root, "package")
            self.assertEqual(self.snapshot(), before)
            shutil.rmtree(self.root / holm.UPDATES)

    def killed_at(self, step, action, events=("os.replace",)):
        """Run an action whose process ends at one write, with no chance to clean up. True if it got there.
        With names of audit events, it ends before one of these instead."""
        script = f"""if True:
            import os, sys
            from pathlib import Path
            sys.path.insert(0, {str(ROOT / ".agents/bin")!r})
            import holm
            replace, left = os.replace, [{step}]
            def dying(source, target):
                left[0] -= 1
                if left[0] == 0:
                    os._exit(9)
                replace(source, target)
            if {events!r} == ("os.replace",):
                os.replace = dying
            else:
                def hook(event, arguments):
                    if event in {events!r}:
                        left[0] -= 1
                        if left[0] == 0:
                            os._exit(9)
                sys.addaudithook(hook)
            {action}"""
        code = subprocess.run([sys.executable, "-B", "-c", script], stderr=subprocess.DEVNULL).returncode
        self.assertIn(code, (0, 9))
        return code == 9

    def test_a_killed_update_is_undone(self):
        package = self.everything()
        before = self.snapshot()
        event = json.dumps({"tool_name": "Bash", "tool_input": {"command": "cat .env"}}).encode()
        guard = [sys.executable, "-B", str(self.root / ".agents/bin/guard.py")]
        install = f"holm.update(Path({str(self.root)!r}), Path({str(package)!r}))"
        seen = 0
        for step in range(1, 100):
            if not self.killed_at(step, install):
                break
            with self.subTest(step=step):
                self.assertIn(b'"deny"', subprocess.run(guard, input=event, capture_output=True).stdout)
                (self.root / ".agents/state/guard.jsonl").unlink()
                if holm.read_history(self.root)["pending"]:
                    seen += 1
                    self.assertTrue(any("did not finish" in p for p in self.problems()))
                    self.assertIn("rollback package", holm.brief(self.root))
                    self.assertEqual(self.states(), [("package", "not finished")])
                    with self.assertRaisesRegex(ValueError, "did not finish"):
                        holm.init(self.root, ROOT)
                    with self.assertRaisesRegex(ValueError, "did not finish"):
                        holm.update(self.root, package, dry=True)
                    self.assertEqual(holm.rollback(self.root, "package"), "undone")
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.states(), [])
        self.assertGreater(seen, 10)
        self.assertEqual(self.states(), [("package", "installed")])  # the last, uninterrupted run

    def test_a_killed_rollback_can_be_repeated(self):
        package = self.everything()
        before = self.snapshot()
        undo = f"holm.rollback(Path({str(self.root)!r}), 'package')"
        for step in range(1, 100):
            shutil.rmtree(self.root / holm.UPDATES, ignore_errors=True)
            holm.update(self.root, package)
            after = self.snapshot()
            killed = self.killed_at(step, undo)
            with self.subTest(step=step):
                if killed:
                    self.assertTrue(self.states()[0][1].startswith("installed"))
                    if step % 2 and holm.read_history(self.root)["pending"]:
                        self.killed_at(3, undo)  # and once more while it recovers
                    with holm.lock(self.root):
                        holm.recover(self.root, holm.read_history(self.root))
                    self.assertEqual(self.snapshot(), after)
                    self.assertEqual(holm.rollback(self.root, "package"), "new")
                self.assertEqual(self.snapshot(), before)
            if not killed:
                break
        self.assertGreater(step, 10)

    def test_next_update_recovers_but_spares_a_later_edit(self):
        package = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n", self.OLD: None})
        original = self.text(self.FIX)
        self.assertTrue(self.killed_at(8, f"holm.update(Path({str(self.root)!r}), Path({str(package)!r}))"))
        self.assertTrue(holm.read_history(self.root)["pending"])
        (self.root / self.FIX).write_text("mine", "utf-8")
        for action in (lambda: holm.update(self.root, package), lambda: holm.rollback(self.root, "package")):
            with self.assertRaisesRegex(ValueError, "fix-bug/SKILL.md. Move your version"):
                action()
            self.assertEqual(self.text(self.FIX), "mine")
        (self.root / self.FIX).unlink()
        self.assertEqual(holm.update(self.root, package)[0], "new")
        holm.rollback(self.root, "package")
        self.assertEqual(self.text(self.FIX), original)

    def test_a_file_changed_by_the_user_is_not_touched(self):
        package = self.everything()
        path = self.root / self.FIX
        path.write_bytes(path.read_bytes() + b"\nOurs.\n")
        self.refuse(package, "differ from the version.*fix-bug/SKILL.md")
        path.write_bytes(path.read_bytes().replace(b"\nOurs.\n", b""))
        holm.update(self.root, package)
        for name, message in ((self.FIX, "changed after the update.*fix-bug"), (self.NEW, "changed after.*new-skill"),
                              (".claude/agents/helper.md", "generated files were edited.*helper.md")):
            path = self.root / name
            good = path.read_bytes()
            path.write_bytes(good + b"\nOurs.\n")
            before = self.snapshot()
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, message):
                holm.rollback(self.root, "package")
            self.assertEqual(self.snapshot(), before)
            path.write_bytes(good)
        path = self.root / self.FIX
        path.write_bytes(path.read_bytes() + b"\nOurs.\n")
        self.assertEqual(self.states(), [("package", "installed, files changed since")])

    def test_paths_outside_skills_and_subagents_are_refused(self):
        for channel in ("canary", "stable"):
            for name in ("../outside.md", "/etc/outside", "C:/outside", "AGENTS.md", ".claude/settings.json",
                         ".agents/../AGENTS.md", ".agents/skills/../policy.json", ".agents/skills/../../../outside.md",
                         ".agents/skills/x/..\\..\\policy.json", ".agents/skills//x.md", ".agents/skills/x/a:b",
                         ".agents/skills/x/.holm-copy", ".agents/skills/x./SKILL.md", ".agents/policy.json",
                         ".agents/Policy.json", ".agents/bin/guard.py", ".agents/bin/holm.py", ".agents/bin/json.py",
                         ".agents/hooks.json", ".agents/evals/guard.json", ".agents/manifest.json",
                         ".agents/state/updates/history.json", ".agents/runs/x.md"):
                package = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"}, channel=channel)
                info = json.loads((package / "update.json").read_text("utf-8"))
                info["files"].append({"path": name, "before": None, "after": "0" * 64})
                (package / "update.json").write_text(json.dumps(info), "utf-8")
                with self.subTest(name=name, channel=channel):
                    self.refuse(package, "an update changes only|unsafe path", state=True)

    def test_a_policy_change_is_refused_with_correct_hashes(self):
        policy = self.read(".agents/policy.json")
        policy["commands"] = []
        for channel in ("canary", "stable"):
            package = self.package({".agents/policy.json": json.dumps(policy)}, channel=channel)
            self.refuse(package, "never the policy", state=True)

    def subagent(self, name, access):
        return f"---\nname: {name}\ndescription: Test.\naccess: {access}\n---\n\nSteps.\n"

    def test_an_update_cannot_give_a_subagent_more_access(self):
        explorer, verifier = ".agents/agents/explorer.md", ".agents/agents/verifier.md"
        raised = self.text(explorer).replace("access: read", "access: run")
        self.assertNotEqual(raised, self.text(explorer))
        for title, texts in (
                ("raised", {explorer: raised}),
                ("raised, quoted", {explorer: self.subagent("explorer", '"run"')}),
                ("raised, on the next line", {explorer: self.subagent("explorer", "\n  run")}),
                ("raised, second value", {explorer: self.subagent("explorer", "read\naccess: run")}),
                ("raised, old line ends", {explorer: self.subagent("explorer", "run").replace("\n", "\r")}),
                ("raised, byte order mark", {explorer: "\ufeff" + self.subagent("explorer", "run")}),
                ("new", {self.HELPER: self.subagent("helper", "run")}),
                ("new, among allowed changes", {self.FIX: self.text(self.FIX) + "\nBetter.\n",
                                                self.HELPER: self.subagent("helper", "run")}),
                ("new, other letter case", {".agents/agents/helper.MD": self.subagent("helper", "run")}),
                ("moved to a new file", {verifier: None, self.HELPER: self.subagent("verifier", "run")}),
                ("another name for one that has it", {explorer: None, verifier: self.subagent("explorer", "run")})):
            for channel in ("canary", "stable"):
                package = self.package(texts, channel=channel)
                with self.subTest(title=title, channel=channel):
                    self.refuse(package, "cannot give a subagent access: run")
                    with self.assertRaisesRegex(ValueError, "cannot give a subagent access: run"):
                        holm.update(self.root, package, dry=True)

    def test_a_subagent_name_cannot_add_settings(self):
        for line in ("tools: Bash", "permissionMode: bypassPermissions"):
            for end in ("\\n", "\\r", "\\u2028"):
                text = self.subagent(f'"explorer{end}{line}"', "read")
                with self.subTest(line=line, end=end):
                    self.refuse(self.package({".agents/agents/explorer.md": text}), "name must be one plain line")

    def test_an_update_may_lower_or_keep_access(self):
        verifier, reviewer = ".agents/agents/verifier.md", ".agents/agents/reviewer.md"
        before = self.snapshot()
        self.assertEqual(holm.update(self.root, self.package({
            verifier: self.text(verifier).replace("access: run", "access: read"),
            reviewer: self.text(reviewer) + "\nBetter.\n", self.HELPER: self.subagent("helper", "read")}))[0], "new")
        for name, bash, mode in (("verifier", False, "read-only"), ("reviewer", True, "workspace-write"),
                                 ("helper", False, "read-only")):
            with self.subTest(name=name):
                self.assertEqual("tools: Read, Grep, Glob, Bash\n" in self.text(f".claude/agents/{name}.md"), bash)
                self.assertIn(f'sandbox_mode = "{mode}"', self.text(f".codex/agents/{name}.toml"))
        self.assertEqual(self.problems(), [])
        self.refuse(self.package({verifier: self.subagent("verifier", "run")}, "again"), "cannot give a subagent")
        holm.rollback(self.root, "package")  # a person's command, so the earlier access returns
        self.assertEqual(self.snapshot(), before)

    def test_an_update_cannot_add_powers_to_a_skill(self):
        def skill(extra="", body="", name="fix-bug"):
            return f"---\nname: {name}\ndescription: Test.\n{extra}---\n\nSteps.\n{body}"
        hook = "hooks:\n  PreToolUse:\n    - hooks:\n        - type: command\n          command: ./x.sh\n"
        inner = ".agents/skills/fix-bug/inner/SKILL.md"

        def described(text):
            return {self.FIX: skill().replace("description: Test.", "description: " + text)}
        for number, (title, texts) in enumerate((
                ("tools", {self.FIX: skill("allowed-tools: Bash\n")}),
                ("tools as a list", {self.FIX: skill("allowed-tools:\n  - Bash\n")}),
                ("tools, other letter case", {self.FIX: skill("Allowed-Tools: Bash\n")}),
                ("tools, old line ends", {self.FIX: skill("allowed-tools: Bash\n").replace("\n", "\r")}),
                ("hooks", {self.FIX: skill(hook)}),
                ("a subagent with a shell", {self.FIX: skill("context: fork\nagent: verifier\n")}),
                ("a setting nobody knows yet", {self.FIX: skill("future-setting: yes\n")}),
                ("command", {self.FIX: skill(body="!`touch x`\n")}),
                ("command in a line", {self.FIX: skill(body="Status: !`touch x` now\n")}),
                ("command block", {self.FIX: skill(body="```!\ntouch x\n```\n")}),
                ("command block with tildes", {self.FIX: skill(body="~~~!\ntouch x\n~~~\n")}),
                ("command in the description", described("Status !`touch x` now.")),
                ("command in a long description", described(">\n  Status\n  !`touch x`")),
                ("escaped exclamation mark", described('"Status \\x21`touch x`"')),
                ("escaped backticks", described('"Status !\\u0060touch x\\U00000060"')),
                ("command over two lines", described('"Status !\\\n  `touch x`"')),
                ("command in another field", {self.FIX: skill("when_to_use: Now !`touch x`\n")}),
                ("command in metadata", {self.FIX: skill("metadata:\n  note: a !`touch x`\n")}),
                ("new skill", {self.NEW: skill("allowed-tools: Bash\n", name="new-skill")}),
                ("new skill, command", {self.NEW: skill(body="!`touch x`\n", name="new-skill")}),
                ("skill inside a skill", {inner: skill("allowed-tools: Bash\n", name="inner")}),
                ("a list without indentation", {self.FIX: skill("allowed-tools:\n- Bash\n")}),
                ("frontmatter that ends twice", {inner: skill("--- \nallowed-tools: Bash\n", name="inner")}),
                ("settings file for Codex", {".agents/skills/fix-bug/agents/openai.yaml": "dependencies: {}\n"}))):
            package = self.package(texts, channel=("canary", "stable")[number % 2])
            with self.subTest(title=title):
                self.refuse(package, "SKILL.md: cannot read frontmatter line|an update cannot (add or )?change|"
                                     "between two lines of ---")
                with self.assertRaises(ValueError):
                    holm.update(self.root, package, dry=True)

    def test_an_update_may_change_the_text_of_a_skill(self):
        text = ("---\nname: fix-bug\ndescription: >\n  Longer\n  text.\nwhen_to_use: Often.\nlicense: MIT\n"
                "metadata:\n  hooks: only a word\n# a comment\n---\n\nWow! `!` and a!=`b`.\n\n```\n!keep\n```\n")
        before = self.snapshot()
        self.assertEqual(holm.update(self.root, self.package({
            self.FIX: text, ".agents/skills/fix-bug/scripts/check.py": "print()\n"}))[0], "new")
        holm.rollback(self.root, "package")
        self.assertEqual(self.snapshot(), before)

    def test_a_command_in_the_projects_own_description_stays(self):
        text = "---\nname: fix-bug\ndescription: Status !`git status` now.\n---\n\nSteps.\n\n~~~!\ngit log\n~~~\n"
        holm.write(self.root / self.FIX, text.encode("utf-8"))
        script = ".agents/skills/fix-bug/run.sh"
        self.refuse(self.package({script: "exit 0\n"}), "an update cannot change this file")
        for old, new in (("git status", "git push"), ("git log", "git push")):
            self.refuse(self.package({self.FIX: text.replace(old, new)}), "an update cannot add or change commands")
        better = text.replace("Steps.", "Better steps.").replace("Status", "The status")
        self.assertEqual(holm.update(self.root, self.package({self.FIX: better}))[0], "new")

    def test_powers_the_project_gave_to_a_skill_stay_as_they_are(self):
        script = ".agents/skills/fix-bug/scripts/check.sh"
        tools, hook = "allowed-tools: Bash(sh scripts/check.sh)\n", (
            "hooks:\n  PreToolUse:\n    - matcher: Bash\n      hooks:\n        - type: command\n"
            "          command: sh scripts/check.sh\n")
        text = f"---\nname: fix-bug\ndescription: Test.\n{tools}{hook}---\n\nSteps.\n\n!`git status`\n\n```!\ngit log\ngit diff\n```\n"
        holm.write(self.root / self.FIX, text.replace("\n", "\r\n").encode("utf-8"))  # as Git writes it on Windows
        holm.write(self.root / script, b"exit 0\n")
        inner = ".agents/skills/release/inner"
        holm.write(self.root / inner / "SKILL.md", b"---\nname: inner\ndescription: x\nallowed-tools: Bash\n---\n")
        holm.write(self.root / inner / "run.sh", b"exit 0\n")
        holm.sync(self.root)
        before = self.snapshot()
        for title, texts in (
                ("the script of a skill inside a skill", {inner + "/run.sh": "exit 1\n"}),
                ("other tools", {self.FIX: text.replace("Bash(sh scripts/check.sh)", "Bash")}),
                ("other hook", {self.FIX: text.replace("          command: sh", "          command: rm")}),
                ("hook moved by indentation", {self.FIX: text.replace("      hooks:", "    hooks:")}),
                ("no hook", {self.FIX: text.replace(hook, "")}),
                ("other command", {self.FIX: text.replace("git status", "git push")}),
                ("one more command", {self.FIX: text + "\n!`git push`\n"}),
                ("the script behind them", {script: "exit 1\n"}),
                ("the script, with a harmless text", {self.FIX: text + "\nMore.\n", script: "exit 1\n"}),
                ("no script", {script: None})):
            with self.subTest(title=title):
                self.refuse(self.package(texts), "an update cannot (add or )?change")
        for title, texts in (
                ("text", {self.FIX: text.replace("Steps.", "Better steps.").replace("Test.", "Better.")}),
                ("fewer powers", {self.FIX: text.replace(tools, "").replace("!`git status`", "")}),
                ("no skill", {self.FIX: None, script: None})):
            with self.subTest(title=title):
                ident = title.replace(" ", "-")
                self.assertEqual(holm.update(self.root, self.package(texts, ident))[0], "new")
                holm.rollback(self.root, ident)
                self.assertEqual(self.snapshot(), before)

    def test_malformed_packages_are_refused(self):
        better = {self.FIX: self.text(self.FIX) + "\nBetter.\n"}
        for fields, message in (({"id": "../x"}, "id is"), ({"id": "Nope"}, "id is"), ({"channel": "beta"}, "channel is"),
                                ({"requires": "9.0.0"}, "needs Agentholm 9.0.0"), ({"requires": "new"}, "requires is"),
                                ({"summary": "a\u202eb"}, "summary is"), ({"summary": "a\x1b[2Jb"}, "summary is"),
                                ({"candidate": None}, "candidate is"), ({"files": []}, "files is"),
                                ({"files": [{"path": self.FIX, "before": None}]}, "SHA-256"),
                                ({"files": [{"path": self.FIX, "before": None, "after": None}]}, "not changed")):
            with self.subTest(fields=fields):
                self.refuse(self.package(better, **fields), message, state=True)
        self.refuse(self.package({self.FIX: "a", self.FIX.replace("fix-bug", "Fix-bug"): "b"}), "listed twice", state=True)
        self.refuse(self.package({self.FIX: "hi\u202eedoc"}), "hidden character", state=True)
        package = self.package(better)
        (package / "extra.md").write_text("x")
        self.refuse(package, "do not match: 'extra.md'", state=True)
        package = self.package(better)
        (package / self.FIX).write_text("something else")
        self.refuse(package, "does not match its hash", state=True)
        (package / self.FIX).unlink()
        self.refuse(package, "do not match", state=True)
        (package / "update.json").unlink()
        self.refuse(package, "no update.json", state=True)
        (package / "broken.zip").write_text("x")
        self.refuse(package / "broken.zip", "readable .zip", state=True)
        with unittest.mock.patch.object(holm, "PACKAGE_LIMIT", 10):
            self.refuse(self.package(better), "larger than", state=True)

    def test_archives_with_unsafe_entries_are_refused(self):
        folder = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"})
        link = zipfile.ZipInfo(".agents/skills/fix-bug/link.md")
        link.create_system, link.external_attr = 3, 0o120777 << 16
        for entry, message in ((link, "holds a link"), ("../outside.md", "do not match"), ("/outside.md", "do not match"),
                               ("extra.md", "do not match"), ("update.json", "repeated")):
            archive = self.root.parent / "package.zip"
            with zipfile.ZipFile(archive, "w") as stream, unittest.mock.patch("warnings.warn"):
                for path in sorted(folder.rglob("*")):
                    stream.write(path, path.relative_to(folder).as_posix())
                stream.writestr(entry, "../../../policy.json")
            with self.subTest(entry=str(entry)):
                self.refuse(archive, message, state=True)
        self.assertFalse((self.root.parent / "outside.md").exists())

    def link(self, path, target):
        try:
            path.symlink_to(target, target_is_directory=target.is_dir())
        except OSError:
            self.skipTest("links are not available")

    def test_links_in_a_package_are_refused(self):
        secret = self.root.parent / "secret.md"
        secret.write_text(self.text(self.FIX) + "\nBetter.\n", "utf-8")
        package = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"})
        (package / self.FIX).unlink()
        self.link(package / self.FIX, secret)
        self.refuse(package, "holds a link", state=True)
        shutil.rmtree(package / ".agents")
        self.link(package / ".agents", self.root / ".agents")
        self.refuse(package, "holds a link", state=True)

    def test_links_in_the_project_are_not_followed(self):
        package = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"})
        outside = self.root.parent / "shared"
        skill = (self.root / self.FIX).parent
        shutil.move(str(skill), str(outside))
        self.link(skill, outside)
        self.refuse(package, "its folder is a link")
        skill.unlink()
        skill.mkdir()
        self.link(skill / "SKILL.md", outside / "SKILL.md")
        self.refuse(package, "differ from the version")
        self.assertNotIn("Better.", (outside / "SKILL.md").read_text("utf-8"))

    def test_an_update_that_doctor_rejects_is_undone(self):
        for files, message in (({self.FIX: self.text(self.FIX) + "\n[x](none.md)\n"}, "broken link none.md"),
                               ({self.NEW: "no frontmatter"}, "no frontmatter"),
                               ({self.HELPER: "---\ndescription: x\n---\n"}, "helper.md needs name")):
            with self.subTest(message=message):
                self.refuse(self.package(files), message + "(.|\\n)*Everything was put back")
        (self.root / "CLAUDE.md").write_text("mine")
        self.refuse(self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"}), "fix what doctor reports first")

    def test_order_of_rollbacks(self):
        before = self.snapshot()
        holm.update(self.root, self.package({self.FIX: self.text(self.FIX) + "\nOne.\n"}, "first"))
        holm.update(self.root, self.package({self.OLD: None}, "second"))
        holm.update(self.root, self.package({".agents/skills/fix-bug/references/more.md": "Three.\n"}, "third"))
        with self.assertRaisesRegex(ValueError, "roll it back first: third"):
            holm.rollback(self.root, "first")
        for ident in ("third", "first", "second"):
            self.assertEqual(holm.rollback(self.root, ident), "new")
            self.assertEqual(self.problems(), [])
        self.assertEqual(self.snapshot(), before)

    def test_rollback_keeps_later_changes_elsewhere(self):
        holm.update(self.root, self.everything())
        policy = self.read(".agents/policy.json")
        policy["commands"].append({"id": "deploy", "run": ["make deploy"], "action": "ask", "reason": "Deploys."})
        holm.write(self.root / ".agents/policy.json", holm.dump(policy))
        with self.assertRaisesRegex(ValueError, "run holm.py sync"):
            holm.rollback(self.root, "package")
        holm.sync(self.root)
        holm.rollback(self.root, "package")
        self.assertIn("Bash(make deploy:*)", self.read(".claude/settings.json")["permissions"]["ask"])
        self.assertIn("Bash(make deploy:*)", self.read(holm.MANIFEST)["claude"]["ask"])
        self.assertEqual(self.read(holm.MANIFEST)["files"][self.FIX], holm.look(self.root / self.FIX))
        self.assertNotIn(self.NEW, self.read(holm.MANIFEST)["files"])
        self.assertEqual(self.problems(), [])

    def release(self):
        """A newer kit. It touches everything the test package touches, and one skill that the package does not."""
        kit = self.root.parent / "kit"
        for name in (".agents", "templates"):
            shutil.copytree(ROOT / name, kit / name, ignore=shutil.ignore_patterns("state"))
        for name in (self.FIX, self.OLD, ".agents/agents/explorer.md", ".agents/skills/plan-change/SKILL.md"):
            path = kit / name
            path.write_bytes(path.read_bytes() + b"\nFrom the release.\n")
        for name in ("fix-bug", "release"):
            holm.write(kit / f".agents/skills/{name}/references/release.md", b"From the release.\n")
        holm.write(kit / self.NEW, b"---\nname: new-skill\ndescription: Release.\n---\n\nFrom the release.\n")
        return kit

    def check_release_during_an_update(self):
        kit, before = self.release(), self.snapshot()

        def upgrade():
            with unittest.mock.patch.object(holm, "VERSION", "0.2.0"):
                result = holm.init(self.root, kit)
                holm.sync(self.root)
            return result
        self.assertEqual(upgrade()["held"], {})
        released = self.snapshot()
        shutil.rmtree(self.root)
        self.install()
        self.assertEqual(self.snapshot(), before)

        holm.update(self.root, self.everything())
        updated = self.snapshot()
        shared = {".agents/skills/plan-change/SKILL.md", ".claude/skills/plan-change/SKILL.md", holm.MANIFEST}
        for _ in range(2):  # a second run must not forget whose files these are
            result = upgrade()
            self.assertEqual(result["held"], {name: ["package"] for name in (
                self.FIX, ".agents/skills/fix-bug/references/release.md", self.OLD,
                ".agents/skills/release/references/release.md", ".agents/agents/explorer.md", self.NEW)})
            self.assertEqual(result["kept"], [])
            after = self.snapshot()
            self.assertIn(b"From the release.", after[".agents/skills/plan-change/SKILL.md"][0])
            self.assertEqual({k for k in {*after, *updated} if after.get(k) != updated.get(k)} - shared, set())
            self.assertEqual(self.problems(), [])
            self.assertEqual(self.states(), [("package", "installed")])

        self.assertEqual(holm.rollback(self.root, "package"), "new")
        after = self.snapshot()
        self.assertEqual({k for k in {*after, *before} if after.get(k) != before.get(k)} - shared, set())
        self.assertEqual(self.problems(), [])
        self.assertEqual(upgrade()["held"], {})  # as the hint says: roll back, then init again
        after = self.snapshot()
        self.assertEqual(json.loads(after.pop(holm.MANIFEST)[0]), json.loads(released.pop(holm.MANIFEST)[0]))
        self.assertEqual(after, released)

    def test_init_leaves_an_active_update_and_its_rollback_exact(self):
        self.check_release_during_an_update()

    def test_init_leaves_an_active_update_with_copied_skills(self):
        with unittest.mock.patch.object(Path, "symlink_to", side_effect=OSError):
            shutil.rmtree(self.root / ".claude/skills")
            holm.sync(self.root)
            self.check_release_during_an_update()

    def test_init_names_the_update_and_the_way_out(self):
        kit, original = self.release(), self.text(self.FIX)
        holm.update(self.root, self.package({self.FIX: original + "\nOne.\n"}, "first"))
        holm.update(self.root, self.package({self.FIX: original + "\nTwo.\n"}, "second"))
        path = self.root / ".agents/skills/plan-change/SKILL.md"
        path.write_bytes(path.read_bytes() + b"\nOurs.\n")

        def run(script, *arguments):
            result = subprocess.run([sys.executable, "-B", str(script / ".agents/bin/holm.py"), *arguments],
                                    capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout
        before = self.snapshot(state=True)
        out = run(kit, "init", str(self.root), "--dry-run")
        self.assertEqual(self.snapshot(state=True), before)
        for text in (out, run(kit, "init", str(self.root))):
            self.assertIn(f"kept {self.FIX} because of update second, first\n", text)
            self.assertIn("did not add .agents/skills/fix-bug/references/release.md because of update second", text)
            self.assertIn("kept your version of .agents/skills/plan-change/SKILL.md\n", text)
            self.assertNotIn("kept your version of " + self.FIX, text)
            self.assertLess(text.index("holm.py rollback second"), text.index("holm.py rollback first"))
        self.assertIn("Two.", self.text(self.FIX))
        path = self.root / self.FIX  # an edit on top of the update is the user's, and is reported as such
        path.write_bytes(path.read_bytes() + b"\nOurs.\n")
        self.assertIn("kept your version of " + self.FIX, run(kit, "init", str(self.root)))
        path.write_bytes(path.read_bytes().replace(b"\nOurs.\n", b""))
        for ident in ("second", "first"):
            run(self.root, "rollback", ident)
        self.assertEqual(self.text(self.FIX), original)
        run(kit, "init", str(self.root))
        self.assertIn("From the release.", self.text(self.FIX))

    def commit(self, name):
        """What Git would have: every file of the project except the state folder."""
        copy = self.root.parent / name
        shutil.copytree(self.root, copy, symlinks=True, ignore=shutil.ignore_patterns("state"))
        return copy

    def checkout(self, copy):
        """What `git switch` or `git restore .` does: the files change, the state folder stays."""
        for path in [*self.root.iterdir(), *(self.root / ".agents").iterdir()]:
            if path.name not in (".agents", "state"):
                holm.remove(path)
        shutil.copytree(copy, self.root, symlinks=True, dirs_exist_ok=True)

    def test_an_update_on_another_branch_holds_nothing_here(self):
        kit, before, main = self.release(), self.snapshot(), self.commit("main")
        package = self.everything()
        holm.update(self.root, package)
        branch = self.commit("branch")
        self.checkout(main)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.states(), [("package", "installed, but not in place")])
        self.assertEqual(holm.update(self.root, package)[0], "gone")
        self.assertEqual(self.snapshot(), before)
        result = holm.init(self.root, kit)
        holm.sync(self.root)
        self.assertEqual((result["held"], result["kept"], result["gone"]), ({}, [], ["package"]))
        self.assertIn("From the release.", self.text(self.FIX))
        self.assertEqual(self.problems(), [])
        self.checkout(branch)  # there the update is in place, and can be rolled back exactly
        self.assertEqual(self.states(), [("package", "installed")])
        self.assertEqual(holm.rollback(self.root, "package"), "new")
        self.assertEqual(self.snapshot(), before)

    def test_rollback_closes_an_update_that_git_took_back(self):
        kit, before, main = self.release(), self.snapshot(), self.commit("main")
        holm.update(self.root, self.everything())
        self.checkout(main)
        self.assertEqual(holm.rollback(self.root, "package"), "closed")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.states(), [("package", "rolled-back")])

        holm.update(self.root, self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"}, "one-file"))
        shutil.copy2(main / self.FIX, self.root / self.FIX)  # git restore of one file; the manifest stays behind
        self.assertEqual(holm.rollback(self.root, "one-file"), "closed")
        self.assertEqual(self.snapshot(), before)

        holm.update(self.root, self.package({self.FIX: self.text(self.FIX) + "\nOne.\n"}, "first"))
        holm.update(self.root, self.package({self.FIX: self.text(self.FIX) + "\nTwo.\n"}, "second"))
        self.checkout(main)
        holm.init(self.root, kit)
        holm.sync(self.root)
        released = self.snapshot()
        for ident in ("first", "second"):  # nothing lies on top of anything, so the order is free
            self.assertEqual(holm.rollback(self.root, ident), "closed")
        self.assertEqual(self.snapshot(), released)
        self.assertEqual(self.problems(), [])

    def test_messages_about_an_update_that_is_not_in_place(self):
        kit, main = self.release(), self.commit("main")
        package = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"})
        holm.update(self.root, package)
        self.checkout(main)
        for base, arguments, code, text in (
                (self.root, ("history",), 0, "installed, but not in place"),
                (self.root, ("update", str(package)), 1, "run python3 .agents/bin/holm.py rollback package"),
                (kit, ("init", str(self.root)), 0, "update package is in the history, but its files are not in place"),
                (self.root, ("rollback", "package"), 0, "was no longer in place")):
            result = subprocess.run([sys.executable, "-B", str(base / ".agents/bin/holm.py"), *arguments],
                                    capture_output=True, encoding="utf-8")
            with self.subTest(arguments=arguments):
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(text, result.stdout + result.stderr)

    def test_the_only_copy_of_the_users_version_is_never_dropped(self):
        main, path = self.commit("main"), self.root / self.FIX
        path.write_bytes(path.read_bytes() + b"\nOurs, not committed.\n")
        ours = self.snapshot()
        holm.update(self.root, self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"}))
        self.checkout(main)
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "your own version.*fix-bug/SKILL.md.*updates/package.*run this again"):
            holm.rollback(self.root, "package")
        self.assertEqual(self.snapshot(), before)
        path.unlink()  # moved aside, as the message says
        self.assertEqual(holm.rollback(self.root, "package"), "new")
        self.assertEqual(self.snapshot(), ours)

    def test_a_version_moved_aside_frees_the_rollback(self):
        before = self.snapshot()
        holm.update(self.root, self.everything())
        path = self.root / self.FIX
        path.write_bytes(path.read_bytes() + b"\nOurs.\n")
        with self.assertRaisesRegex(ValueError, "changed after the update.*fix-bug/SKILL.md.*Move your version"):
            holm.rollback(self.root, "package")
        self.assertIn("Ours.", self.text(self.FIX))
        path.unlink()
        self.assertEqual(holm.rollback(self.root, "package"), "new")
        self.assertEqual(self.snapshot(), before)

    def test_an_update_of_a_customized_file_stays_the_users_everywhere(self):
        kit, never = self.release(), ".agents/skills/plan-change/SKILL.md"
        for name in (self.FIX, never):
            path = self.root / name
            path.write_bytes(path.read_bytes() + b"\nOurs.\n")
        manifest = self.read(holm.MANIFEST)
        del manifest["files"][never]  # as when the file was there before the kit
        holm.write(self.root / holm.MANIFEST, holm.dump(manifest))
        before = self.snapshot()
        holm.update(self.root, self.package({name: self.text(name) + "\nBetter.\n" for name in (self.FIX, never)}))
        updated = {name: self.text(name) for name in (self.FIX, never)}
        committed = self.commit("committed")

        result = holm.init(self.root, kit)  # in this copy the update is known, so it is named
        self.assertEqual((result["kept"], result["undo"]), ([], ["package"]))
        self.assertTrue({self.FIX, never} <= set(result["held"]))
        self.checkout(committed)

        state = self.root / ".agents/state"
        shutil.move(str(state), str(self.root.parent / "state"))  # what a clone made by Git looks like
        for _ in range(2):
            result = holm.init(self.root, kit)
            holm.sync(self.root)
            self.assertEqual(sorted(result["kept"]), sorted([self.FIX, never]))
            self.assertEqual({name: self.text(name) for name in updated}, updated)
        self.checkout(committed)
        shutil.move(str(self.root.parent / "state"), str(state))
        holm.rollback(self.root, "package")
        self.assertEqual(self.snapshot(), before)

    def failing_writes(self, error, fails):
        """Replace holm.write with one that raises when `fails(path)` says so."""
        original = holm.write

        def write(path, data):
            if fails(path):
                raise error
            original(path, data)
        return unittest.mock.patch.object(holm, "write", write)

    def test_a_closed_folder_does_not_stop_the_way_back(self):
        package, before = self.everything(), self.snapshot()
        closed = PermissionError(13, "Permission denied")
        with self.failing_writes(closed, lambda path: path.parent.name == "agents" and ".codex" in path.parts):
            with self.assertRaisesRegex(ValueError, "Permission denied(.|\\n)*Everything was put back"):
                holm.update(self.root, package)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.states(), [])

    def test_a_full_disk_is_reported_and_can_be_repaired(self):
        package, before, waiting = self.everything(), self.snapshot(), 0
        for step in range(1, 100):
            calls = iter(range(1, 1000))
            with self.failing_writes(OSError(28, "No space left on device"), lambda path: next(calls) >= step):
                try:
                    holm.update(self.root, package)
                    break
                except ValueError as error:
                    message = str(error)
            with self.subTest(step=step):
                self.assertIn("No space left", message)
                if holm.read_history(self.root)["pending"]:
                    waiting += 1
                    self.assertIn("is not finished", message)
                    self.assertIn("run python3 .agents/bin/holm.py rollback package", message)
                    self.assertNotIn("Everything was put back", message)
                    self.assertFalse(os.path.lexists(self.root / self.NEW))  # what needs no space goes first
                    self.assertEqual(holm.rollback(self.root, "package"), "undone")
                else:
                    self.assertIn("Everything was put back", message)
                self.assertEqual(self.snapshot(), before)
        self.assertGreater(waiting, 3)

    def test_one_file_that_cannot_go_back_does_not_keep_the_others(self):
        package, before, stuck = self.everything(), self.snapshot(), self.root / self.FIX
        started = []

        def stop(*_):
            started.append(True)
            raise OSError("stop")
        with unittest.mock.patch.object(holm, "sync", stop), \
                self.failing_writes(PermissionError(13, "Permission denied"), lambda path: started and path == stuck):
            with self.assertRaisesRegex(ValueError, "stop(.|\\n)*fix-bug/SKILL.md .Permission denied.(.|\\n)*not finished"):
                holm.update(self.root, package)
        after = self.snapshot()
        self.assertEqual([name for name in {*before, *after} if before.get(name) != after.get(name)], [self.FIX])
        self.assertEqual(holm.rollback(self.root, "package"), "undone")
        self.assertEqual(self.snapshot(), before)

    def test_a_lost_copy_does_not_matter_when_the_file_is_back(self):
        package = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"})
        main, before = self.commit("main"), self.snapshot()
        self.assertTrue(self.killed_at(5, f"holm.update(Path({str(self.root)!r}), Path({str(package)!r}))"))
        self.assertTrue(holm.read_history(self.root)["pending"])
        self.assertNotEqual(self.snapshot(), before)
        shutil.rmtree(self.root / holm.UPDATES / "package")
        with self.assertRaisesRegex(ValueError, "missing or damaged.*fix-bug/SKILL.md.*Git"):
            holm.rollback(self.root, "package")
        self.checkout(main)
        self.assertEqual(holm.rollback(self.root, "package"), "undone")
        self.assertEqual(self.snapshot(), before)

    def cut_short(self, step):
        """An update of a subagent whose process was killed at one write. Returns the state before it."""
        reviewer = ".agents/agents/reviewer.md"
        before, package = self.snapshot(), self.package({reviewer: self.text(reviewer) + "\nBetter.\n"})
        self.assertTrue(self.killed_at(step, f"holm.update(Path({str(self.root)!r}), Path({str(package)!r}))"))
        self.assertTrue(holm.read_history(self.root)["pending"])
        self.assertNotEqual(self.snapshot(), before)
        return before

    def test_sync_waits_for_an_unfinished_update(self):
        before = self.cut_short(6)  # the source is new, the generated files are not written down yet
        self.assertFalse([p for p in self.problems() if "run holm.py sync" in p], self.problems())
        halfway = self.snapshot()
        result = subprocess.run([sys.executable, "-B", str(self.root / ".agents/bin/holm.py"), "sync"],
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 1)
        self.assertIn("run python3 .agents/bin/holm.py rollback package", result.stderr)
        self.assertEqual(self.snapshot(), halfway)
        self.assertEqual(holm.rollback(self.root, "package"), "undone")
        self.assertEqual(self.snapshot(), before)

    def test_an_edit_after_the_interruption_is_not_lost(self):
        before = self.cut_short(10)  # one of the two generated files is new already
        for name in (".claude/agents/reviewer.md", ".codex/agents/reviewer.toml"):
            path = self.root / name
            good = path.read_bytes()
            path.write_bytes(good + b"\nOurs.\n")
            edited = self.snapshot()
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, f"changed after that: {name}. Move your version"):
                    holm.rollback(self.root, "package")
                self.assertEqual(self.snapshot(), edited)
            path.write_bytes(good)
        other = self.root / ".claude/agents/explorer.md"  # not a file of this update
        other.write_bytes(other.read_bytes() + b"\nOurs.\n")
        (self.root / ".claude/agents/reviewer.md").unlink()  # moved aside, as the message says
        self.assertEqual(holm.rollback(self.root, "package"), "undone")
        self.assertIn("Ours.", other.read_text("utf-8"))
        after = self.snapshot()
        self.assertEqual([name for name in {*before, *after} if before.get(name) != after.get(name)],
                         [".claude/agents/explorer.md"])

    def test_a_manifest_changed_after_the_interruption_keeps_its_lines(self):
        before = self.cut_short(10)
        manifest = self.read(holm.MANIFEST)
        manifest["files"][".agents/skills/theirs/SKILL.md"] = "0" * 64  # as after a pull
        holm.write(self.root / holm.MANIFEST, holm.dump(manifest))
        self.assertEqual(holm.rollback(self.root, "package"), "undone")
        self.assertIn(".agents/skills/theirs/SKILL.md", self.read(holm.MANIFEST)["files"])
        manifest = self.read(holm.MANIFEST)
        del manifest["files"][".agents/skills/theirs/SKILL.md"]
        holm.write(self.root / holm.MANIFEST, holm.dump(manifest))
        self.assertEqual(self.snapshot(), before)

    def test_a_killed_update_is_undone_where_skills_are_copies(self):
        no_links = "Path.symlink_to = lambda *a, **k: (_ for _ in ()).throw(OSError())"
        with unittest.mock.patch.object(Path, "symlink_to", side_effect=OSError):
            shutil.rmtree(self.root / ".claude/skills")
            holm.sync(self.root)
            before, package, seen = self.snapshot(), self.everything(), 0
            install = f"{no_links}; holm.update(Path({str(self.root)!r}), Path({str(package)!r}))"
            for step in range(8, 200):
                if not self.killed_at(step, install, ("os.rename", "os.remove", "os.rmdir")):
                    break
                if holm.read_history(self.root)["pending"]:
                    seen += 1
                    self.assertEqual(holm.rollback(self.root, "package"), "undone")
                with self.subTest(step=step):
                    self.assertEqual(self.snapshot(), before)
            self.assertGreater(seen, 10)

    def test_a_skill_is_copied_in_one_step(self):
        with unittest.mock.patch.object(Path, "symlink_to", side_effect=OSError):
            shutil.rmtree(self.root / ".claude/skills")
            with unittest.mock.patch.object(os, "replace", side_effect=OSError("stop")):
                with self.assertRaisesRegex(OSError, "stop"):
                    holm.sync(self.root)
            self.assertEqual(list((self.root / ".claude/skills").iterdir()), [])
            holm.sync(self.root)
        self.assertEqual(self.problems(), [])

    def test_no_command_undoes_another_update_silently(self):
        def run(*arguments):
            result = subprocess.run([sys.executable, "-B", str(self.root / ".agents/bin/holm.py"), *arguments],
                                    capture_output=True, encoding="utf-8")
            return result.returncode, result.stdout + result.stderr
        holm.update(self.root, self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"}, "installed"))
        before = self.cut_short(6)
        halfway = self.snapshot()
        for ident in ("installed", "no-such-update"):
            with self.subTest(ident=ident):
                code, text = run("rollback", ident)
                self.assertEqual(code, 1)
                self.assertIn("nothing was rolled back", text)
                self.assertIn("run python3 .agents/bin/holm.py rollback package", text)
                self.assertEqual(self.snapshot(), halfway)
                self.assertTrue(holm.read_history(self.root)["pending"])
        # update clears the way by itself, and says so even if it then stops
        wrong = self.package({self.OLD: "x"}, "wrong")
        path = self.root / self.OLD
        path.write_bytes(path.read_bytes() + b"\nOurs.\n")
        code, text = run("update", str(wrong))
        self.assertEqual(code, 1)
        self.assertIn("update package had not finished, so it was undone first", text)
        self.assertIn("differ from the version", text)
        path.write_bytes(path.read_bytes().replace(b"\nOurs.\n", b""))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(run("rollback", "installed")[0], 0)

    def test_a_damaged_copy_stops_the_rollback(self):
        holm.update(self.root, self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"}))
        before = self.snapshot()
        (self.root / holm.UPDATES / "package/0").write_text("damaged")
        with self.assertRaisesRegex(ValueError, "missing or damaged"):
            holm.rollback(self.root, "package")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.states(), [("package", "installed")])

    def test_one_update_at_a_time(self):
        package = self.package({self.FIX: self.text(self.FIX) + "\nBetter.\n"})
        with holm.lock(self.root):
            self.refuse(package, "another update is running")
        self.assertEqual(holm.update(self.root, package)[0], "new")

    def test_command_line(self):
        package = self.package({self.FIX: self.text(self.FIX) + "\nBetter \x1b[2J.\n"})

        def run(*arguments):
            result = subprocess.run([sys.executable, "-B", str(self.root / ".agents/bin/holm.py"), *arguments],
                                    capture_output=True, encoding="utf-8")
            return result.returncode, result.stdout + result.stderr
        for arguments, code, text in (
                (("history",), 0, "No updates"), (("update", str(package), "--dry-run"), 0, "+Better \\x1b[2J."),
                (("history",), 0, "No updates"), (("update", str(package)), 0, "Installed package 1.0.0 (canary): A test"),
                (("update", str(package)), 0, "already installed"), (("history",), 0, "package  1.0.0  canary  installed"),
                (("rollback", "other"), 1, "holm: no update 'other'"), (("rollback", "package"), 0, "rolled back"),
                (("rollback", "package"), 0, "already rolled back"), (("update", str(package)), 1, "needs a new id"),
                (("update", "nowhere"), 1, "holm:")):
            with self.subTest(arguments=arguments):
                got = run(*arguments)
                self.assertEqual(got[0], code, got[1])
                self.assertIn(text, got[1])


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
