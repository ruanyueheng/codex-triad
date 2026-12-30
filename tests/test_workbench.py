import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from codex_triad.checker import diagnose
from codex_triad.installer import install
from codex_triad.storage import InstallationError
from codex_triad.templates import Settings
from codex_triad.workbench import Assignment, Drafts, ROLES, TEMPLATES, Task, Timeline
from codex_triad.evidence import EvidenceError
from codex_triad.workflow import WorkflowError, project_files, project_models, task_prompt


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "home"
        self.project = Path(temp.name) / "项目 with spaces"
        self.project.mkdir()
        self.store = Drafts(self.project, self.home)
        self.models = {r: f"local/{r}" for r in ROLES}

    def test_files_are_validated_deduplicated_and_never_inlined(self):
        name = "demo & 说明.txt"
        path = self.project / name
        path.write_text("file contents must not enter the prompt")
        task = Task("审查接口", "review", (name, name))
        with patch("codex_triad.workflow.codex_command", return_value=["codex"]):
            prompt = task.prompt(self.project)
            self.assertEqual(prompt.count(name), 1)
            self.assertNotIn("file contents", prompt)
            self.assertEqual(task.command(self.project)[-3:], ["--sandbox", "read-only", prompt])
            path.unlink()
            with self.assertRaises(WorkflowError):
                task.command(self.project)

    def test_reject_outside_missing_or_unbound_references(self):
        outside = self.project.parent / "other.txt"
        outside.touch()
        for name in ("../other.txt", str(outside), "missing", "", ".", "bad\nname", "./../other.txt"):
            with self.subTest(name=name), self.assertRaises(WorkflowError):
                project_files(self.project, (name,))
        with self.assertRaises(WorkflowError):
            task_prompt("hello", files=("other.txt",))
        shared = self.project / "shared"
        shared.hardlink_to(outside)
        with self.assertRaises(InstallationError):
            project_files(self.project, ("shared",))

    def test_template_fields_block_both_preview_and_launch_but_not_unrelated_brackets(self):
        for name, (mode, text) in TEMPLATES.items():
            task = Task(text, mode)
            if name in ("审查改动", "读懂项目"):
                self.assertIn("read-only", task.prompt(self.project))
                continue
            for method in (task.command, task.prompt):
                with self.assertRaises(WorkflowError):
                    method(self.project)
        self.assertIn("[描述函数]", Task("检查[描述函数]").prompt(self.project))

    def test_review_and_quick_omit_conflicting_instructions(self):
        review = task_prompt("fix issue", "review")
        self.assertNotIn("working change", review)
        self.assertIn("review target only", review)
        self.assertNotIn("triad_explorer", task_prompt("fix issue", "quick"))
        self.assertIn("triad_explorer", task_prompt("fix issue", "team"))

    def test_drafts_are_manual_and_local_to_each_project(self):
        self.assertEqual([], self.store.entries())
        self.assertFalse(self.home.exists())
        task = Task("保留换行\n", "team", ("app.py",))
        (self.project / "app.py").write_text("do not store")
        name = self.store.save(task)
        other = Drafts(self.project.parent, self.home)
        self.assertEqual([], other.entries())
        self.assertEqual(self.store.entries()[0][2], task)
        self.assertEqual(self.store.restore(task), task)
        self.assertNotIn("do not store", (self.store.folder / name).read_text(encoding="utf-8"))
        self.assertEqual(["app.py"], [p.name for p in self.project.iterdir()])
        (self.project / "app.py").unlink()
        with self.assertRaises(WorkflowError):
            self.store.restore(task)
        self.store.remove(name)
        self.assertEqual(self.store.entries(), [])
        with self.assertRaises(WorkflowError):
            self.store.remove("../other.json")

    def test_bad_draft_can_be_removed_without_losing_valid_drafts(self):
        task = Task("未完成的[功能名称]")
        self.store.save(task)
        broken = self.store.save(Task("old"))
        for value in (b"\xff", b"{", b'{"mode": "nope"}', b"null"):
            (self.store.folder / broken).write_bytes(value)
            self.assertEqual([r[2] for r in self.store.entries()], [task, None])
        self.store.remove(broken)
        self.assertEqual(len(self.store.entries()), 1)

    def test_linked_draft_root_not_used(self):
        self.home.mkdir()
        try:
            (self.home / ".codex-triad").symlink_to(self.project, target_is_directory=True)
        except OSError:
            self.skipTest("Symbolic links unavailable")
        with self.assertRaises(InstallationError):
            self.store.save(Task("local draft"))
        with self.assertRaises(InstallationError):
            self.store.entries()
        self.assertEqual(list(self.project.iterdir()), [])

    def test_offline_preview_apply_and_readback(self):
        with patch("subprocess.Popen", side_effect=AssertionError("No CLI calls")):
            a = Assignment.read(self.project)
            plan = a.preview(self.models, a.efforts, "4")
            self.assertTrue(any(line.startswith("+++ after/") for line in plan.lines))
            self.assertEqual([], list(self.project.iterdir()))
            plan.apply()
            self.assertEqual(self.models, project_models(self.project))
            self.assertEqual(4, Assignment.read(self.project).limit)
            self.assertTrue(all(c.level == "PASS" for c in diagnose(self.project, probe_client=False)))
            self.assertEqual(["No changes needed"], Assignment.read(self.project).preview(self.models, a.efforts, "4").lines)

    def test_reject_stale_configuration_even_if_manifest_is_unchanged(self):
        a = Assignment.read(self.project)
        plan = a.preview(self.models, a.efforts, "4")
        rules = self.project / "AGENTS.md"
        rules.write_text("changed since preview")
        with self.assertRaisesRegex(InstallationError, "since preview"):
            plan.apply()
        self.assertEqual(rules.read_text(), "changed since preview")
        self.assertFalse((self.project / ".codex/config.toml").exists())

    def test_read_and_keep_user_configuration(self):
        path = self.project / ".codex/config.toml"
        path.parent.mkdir()
        path.write_text('model = "keep"\nmodel_reasoning_effort = "low"\n[agents]\nmax_threads = 6\n')
        a = Assignment.read(self.project)
        self.assertEqual((a.models["main"], a.efforts["main"], a.limit), ("keep", "low", 6))
        plan = a.preview(self.models, a.efforts, "3")
        self.assertTrue(any(line.startswith("WARNING ") for line in plan.lines))
        plan.apply()
        self.assertEqual(project_models(self.project)["main"], "keep")
        self.assertIn("max_threads = 6", path.read_text())

    def test_manual_change_preserves_unedited_automatic_roles(self):
        install(self.project, Settings(), auto_model_roles=tuple(ROLES), auto_effort_roles=tuple(ROLES))
        a = Assignment.read(self.project)
        a.preview({**a.models, "worker": "pinned"}, {**a.efforts, "main": "low"}, "3").apply()
        state = json.loads((self.project / ".codex/triad-state.json").read_bytes())
        self.assertEqual(state["auto_model_roles"], ["main", "advisor"])
        self.assertEqual(state["auto_effort_roles"], ["advisor"])

    def test_invalid_form_is_not_applied(self):
        a = Assignment.read(self.project)
        for value in ("0", "17", "-2", "one"):
            with self.assertRaises(WorkflowError):
                a.preview(self.models, a.efforts, value)
        with self.assertRaises(WorkflowError):
            a.preview(a.models, a.efforts, "3")
        with self.assertRaises(InstallationError):
            a.preview(dict.fromkeys(ROLES, "model id"), a.efforts, "3")
        self.assertEqual([], list(self.project.iterdir()))

    def test_timeline_and_safe_summary_share_one_verified_snapshot(self):
        path = Path(__file__).resolve().parents[1] / "evaluation/cli-runtime-20261023.json"
        with patch.object(Path, "read_text", side_effect=[path.read_text(encoding="utf-8-sig"), "{}"]) as read:
            inspection = Timeline.inspect(path)
            data = Timeline.from_verified(inspection["verification"], inspection["installed"])
            summary = data.markdown()
            read.assert_called_once()
        self.assertEqual(inspection["collaboration_status"], "PASS")
        self.assertNotIn("historical example", summary)
        self.assertNotIn(str(data.origin), summary)
        self.assertNotIn(data.main, summary)
        for role in data.roles.values():
            self.assertNotIn(role["thread_id"], summary)
            self.assertNotIn(role["model"], summary)
        self.assertIn("2.746 s", summary)
        self.assertIn("8.503 s", summary)

    def test_runtime_timeline_uses_the_verified_activities_only(self):
        record = Path(__file__).resolve().parents[1] / "evaluation/cli-runtime-20261023.json"
        data = Timeline.read(record, self.project)
        self.assertEqual((data.span, data.overlap, data.wait), (26619, 2746, 8503))
        self.assertEqual(data.baseline, "内置默认模型")
        self.assertEqual([], list(self.project.iterdir()))
        install(self.project, Settings())
        self.assertEqual(Timeline.read(record, self.project).baseline, "项目安装记录")
        install(self.project, Settings(worker_model="another-worker"))
        with self.assertRaises(EvidenceError):
            Timeline.read(record, self.project)
        with self.assertRaises(EvidenceError):
            Timeline.read(record.with_suffix(".result.json"))
