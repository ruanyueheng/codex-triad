"""Exercise Tk controls with disposable projects, a mocked terminal and no live model queries."""
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import tkinter as tk
    from codex_triad.gui import TaskWindow
    from codex_triad.gui_report import open_report
    from codex_triad.gui_theme import DARK, LIGHT, load_appearance
    from codex_triad.gui_widgets import Button
except ModuleNotFoundError as exc:
    if exc.name not in ("tkinter", "_tkinter"):
        raise
    tk = None

from codex_triad.workbench import Drafts, Task
from codex_triad.workflow import WorkflowError


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


@unittest.skipIf(tk is None, "Tk is optional")
class WorkbenchGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"Tk display unavailable: {exc}") from exc
        cls.root.withdraw()
        cls.addClassCleanup(cls.root.destroy)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name).resolve() / "project"
        self.project.mkdir()
        self.home = self.project.parent / "home"
        self.home.mkdir()
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.window = tk.Toplevel(self.root)
        self.window.withdraw()
        self.addCleanup(self.close_window)
        self.enterContext(patch("codex_triad.workflow.codex_command", return_value=["codex"]))
        self.enterContext(patch("codex_triad.gui.codex_command", return_value=["codex"]))
        self.errors = []
        self.root.report_callback_exception = lambda kind, error, tb: self.errors.append(error)
        self.app = TaskWindow(self.window, self.project)
        self.root.update()

    def close_window(self):
        for callback in self.root.tk.call("after", "info"):
            self.window.after_cancel(callback)
        self.window.destroy()
        self.root.update()
        self.assertEqual(self.errors, [])

    def press(self, name):
        sheet = self.window.grab_current()
        self.assertIsNotNone(sheet)
        button = next(child for child in descendants(sheet) if isinstance(child, Button) and child.text == name)
        button.invoke()
        self.root.update()

    def test_template_tab_mode_and_preserve_existing_content(self):
        self.app.samples["开发功能"].invoke()
        self.assertEqual(self.app.mode.get(), "team")
        self.assertEqual(self.app.task.get("sel.first", "sel.last"), "[功能名称]")
        self.app.tab_field()
        self.assertEqual(self.app.task.get("sel.first", "sel.last"), "[用户和场景]")
        self.app.samples["审查改动"].invoke()
        self.assertEqual(self.app.mode.get(), "team")
        with self.assertRaises(WorkflowError):
            self.app.prompt()
        self.app.cards["quick"].select()
        self.assertEqual(self.app.roles["worker"]["text"], "不委派")

    def test_appearance_survives_restart_without_resetting_task_or_model_form(self):
        app = self.app
        self.assertIs(app.palette, LIGHT)
        self.assertFalse((self.home / ".codex-triad").exists())
        app.samples["开发功能"].invoke()
        app.show("settings")
        app.settings.models["main"].set("local-test")
        app.appearance.invoke()
        self.root.update()
        self.assertIs(app.palette, DARK)
        self.assertEqual(app.settings.models["main"].get(), "local-test")
        self.assertEqual(load_appearance(self.home), "dark")
        self.assertEqual(app.editor_box.inner["bg"], DARK.surface)
        self.assertEqual(app.task["fg"], DARK.ink)
        self.assertEqual(app.nav["bg"], DARK.nav)
        app.show("tasks")
        self.assertEqual(app.task.get("sel.first", "sel.last"), "[功能名称]")
        self.assertEqual(app.mode.get(), "team")
        app.task.edit_undo()
        self.assertEqual(app.task.get("1.0", "end-1c"), "")
        app.shortcuts()
        self.assertEqual(self.window.grab_current()["bg"], DARK.surface)
        self.press("关闭")
        app.appearance.invoke()
        self.assertIs(app.palette, LIGHT)
        self.assertEqual(load_appearance(self.home), "light")
        self.assertEqual(list(self.project.iterdir()), [])

    def test_portable_first_run_requires_a_project_and_offers_copy_without_cli(self):
        window = tk.Toplevel(self.root)
        window.withdraw()
        self.addCleanup(window.destroy)
        with patch("codex_triad.gui.codex_command", side_effect=WorkflowError("no CLI")):
            app = TaskWindow(window, None)
        self.assertEqual(app.health["text"], "尚未选择项目")
        self.assertEqual(app.folder_button.text, "选择项目")
        self.assertEqual(app.start_button.winfo_manager(), "")
        self.assertEqual(app.copy_button.style, "primary")
        app.task.insert("1.0", "sample")
        with self.assertRaises(WorkflowError):
            app.prompt()
        with patch("codex_triad.gui.filedialog.askdirectory", return_value=str(self.project)):
            app.folder_button.invoke()
        self.assertEqual(app.folder_button.text, "切换目录")
        with patch.object(window, "clipboard_clear"), patch.object(window, "clipboard_append") as append:
            app.copy_button.invoke()
            append.assert_called_once_with(app.prompt())
        with patch("subprocess.Popen") as launch:
            app.launch()
            launch.assert_not_called()
        app.show("settings")
        self.assertFalse(app.settings.lookup.enabled)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_close_can_cancel_save_or_discard_and_failed_saves_keep_editor_open(self):
        self.app.task.insert("1.0", "unfinished task")
        with patch.object(self.window, "destroy") as destroy, patch(
                "codex_triad.gui.messagebox.askyesnocancel", side_effect=[None, True, True, False]) as ask:
            self.app.close()
            destroy.assert_not_called()
            self.assertFalse((self.home / ".codex-triad").exists())
            with patch.object(Drafts, "save", side_effect=OSError("full disk")):
                self.app.close()
                self.assertIn("full disk", self.app.status.get())
                destroy.assert_not_called()
            self.app.close()
            destroy.assert_called_once_with()
            self.assertEqual(len(Drafts(self.project).entries()), 1)
            self.app.close()
            self.assertEqual(ask.call_count, 3)
            self.app.select_mode("review")
            self.app.close()
            self.assertEqual(ask.call_count, 4)
            self.assertEqual(destroy.call_count, 3)
            self.assertEqual(len(Drafts(self.project).entries()), 1)

    def test_unsaved_settings_survive_cancelled_reload_and_close(self):
        self.app.show("settings")
        self.assertFalse(self.app.settings.changed())
        self.app.settings.models["main"].set("unapplied")
        with patch("tkinter.messagebox.askyesno", return_value=False), patch.object(self.window, "destroy") as destroy:
            self.app.settings.reload()
            self.app.show("tasks")
            self.app.close()
            destroy.assert_not_called()
        self.assertEqual(self.app.page, "settings")
        self.assertEqual(self.app.settings.models["main"].get(), "unapplied")
        self.assertEqual(list(self.project.iterdir()), [])

    def test_template_library_checks_fields_and_keeps_user_inputs_out_of_exports(self):
        library = self.app.templates()
        self.root.update()
        library.apply()
        self.assertIn("请填写", library.hint["text"])
        library.inputs["模块"].set("demo-importer")
        library.inputs["关注点"].set("empty lines")
        self.assertEqual(library.preview.get("1.0", "end-1c").count("demo-importer"), 2)
        exported = self.project / "check.json"
        with patch("tkinter.messagebox.askyesno", return_value=True), patch(
                "tkinter.filedialog.asksaveasfilename", return_value=str(exported)):
            library.export()
        self.assertNotIn("demo-importer", exported.read_text(encoding="utf-8"))
        self.press("填入任务")
        self.assertIn("demo-importer", self.app.prompt())
        self.assertEqual(self.app.mode.get(), "review")

    def test_review_copy_preview_and_launch_use_same_prompt(self):
        self.app.samples["审查改动"].invoke()
        self.app.preview_button.invoke()
        with patch.object(self.window, "clipboard_clear"), patch.object(self.window, "clipboard_append") as append:
            self.press("复制指令")
            append.assert_called_once_with(self.app.prompt())
        with patch("codex_triad.gui.shutil.which", return_value="x-terminal-emulator"), patch("subprocess.Popen") as launch:
            proc = launch.return_value
            proc.poll.return_value = None
            self.app.start_button.invoke()
            self.app.launch()
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][-3:], ["--sandbox", "read-only", self.app.prompt()])
            self.assertFalse(self.app.start_button.enabled)
            proc.poll.return_value = proc.returncode = 0
            self.app.check_session()
            self.assertTrue(self.app.start_button.enabled)

    def test_git_picker_selects_local_paths_and_rechecks_scope(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.project), *args], check=True,
                                  capture_output=True, text=True, encoding="utf-8")

        git("init", "-q")
        git("config", "user.name", "Triad GUI tests")
        git("config", "user.email", "triad@example.invalid")
        tracked = self.project / "tracked.py"
        tracked.write_text("base\n", encoding="utf-8")
        git("add", "tracked.py")
        git("commit", "-qm", "initial")
        tracked.write_text("changed locally\n", encoding="utf-8")
        self.app.task.insert("1.0", "Keep this review instruction")
        button = next(w for w in descendants(self.window) if isinstance(w, Button) and w.text == "Git 改动")
        button.invoke()
        self.root.update()
        sheet = self.window.grab_current()
        listing = next(w for w in descendants(sheet) if isinstance(w, tk.Listbox))
        self.assertEqual(listing.size(), 1)
        listing.selection_set(0)
        self.press("关联所选并切换只读审查")
        self.assertEqual(self.app.mode.get(), "review")
        prompt = self.app.prompt()
        self.assertIn("Keep this review instruction", prompt)
        self.assertIn('"path": "tracked.py"', prompt)
        self.assertIn("git --literal-pathspecs diff --", prompt)
        self.assertNotIn("changed locally", prompt)
        git("add", "tracked.py")
        with self.assertRaises(WorkflowError):
            self.app.prompt()
        self.app.mode.set("team")
        self.app.select_mode("team")
        self.assertIn("只读审查", self.app.status.get())
        self.app.review_changes()
        self.root.update()
        self.press("清除 Git 范围")
        self.assertNotIn("只读审查", self.app.status.get())

        # A project switch must allow selecting the new repository instead of trapping
        # the old project-bound selection behind a snapshot error.
        other = self.project.parent / "other-project"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        subprocess.run(["git", "-C", str(other), "config", "user.name", "Triad GUI tests"], check=True)
        subprocess.run(["git", "-C", str(other), "config", "user.email", "triad@example.invalid"], check=True)
        item = other / "other.py"
        item.write_text("base\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(other), "add", "other.py"], check=True)
        subprocess.run(["git", "-C", str(other), "commit", "-qm", "initial"], check=True)
        item.write_text("new change\n", encoding="utf-8")
        self.app.project.set(str(other))
        self.root.update()
        self.app.review_changes()
        self.root.update()
        sheet = self.window.grab_current()
        listing = next(w for w in descendants(sheet) if isinstance(w, tk.Listbox))
        self.assertEqual(listing.size(), 1)
        listing.selection_set(0)
        self.press("关联所选并切换只读审查")
        self.assertEqual(self.app.git_project, other.resolve())
        self.assertIn('"path": "other.py"', self.app.prompt())

    def test_empty_project_and_changed_project_cannot_use_old_attachments(self):
        self.app.task.insert("1.0", "task")
        file = self.project / "file.py"
        file.touch()
        with patch("codex_triad.gui.filedialog.askopenfilenames", return_value=(str(file),)):
            self.app.attach()
        self.assertIn("file.py", self.app.prompt())
        for path in ("", str(self.project.parent)):
            self.app.project.set(path)
            with self.assertRaises(WorkflowError):
                self.app.prompt()
        self.app.manage_files()
        self.press("移除选中关联")
        self.assertNotIn("file.py", self.app.prompt())
        self.assertTrue(file.exists())

    def test_drafts_preserve_or_replace_text_only_by_choice(self):
        store = Drafts(self.project, self.project.parent / "home")
        with patch("codex_triad.gui.Drafts", return_value=store), patch("codex_triad.gui.messagebox.askyesno") as confirm:
            self.app.task.insert("1.0", "first")
            self.app.save()
            self.app.task.insert("end", " second")
            self.app.drafts()
            confirm.return_value = False
            self.press("恢复草稿")
            self.assertIn("first second", self.app.prompt())
            confirm.return_value = True
            self.press("恢复草稿")
            self.assertTrue(self.app.prompt().endswith("first\n"))
            self.assertFalse(self.app.unsaved_task())
            self.app.drafts()
            self.press("删除选中草稿")
            self.assertTrue(self.app.unsaved_task())
            self.assertEqual([], store.entries())

    def test_draft_bulk_delete_is_confirmed_and_scoped_to_current_project(self):
        store = Drafts(self.project, self.project.parent / "home")
        with patch("codex_triad.gui.Drafts", return_value=store), patch(
                "codex_triad.gui.messagebox.askyesno", return_value=True):
            store.save(Task("private task"))
            self.app.drafts()
            self.press("删除此项目全部草稿")
        self.assertEqual(store.entries(), [])
        self.assertIsNone(self.window.grab_current())

    def test_clear_is_explicit_and_returns_to_auto(self):
        self.app.samples["审查改动"].invoke()
        self.root.update()
        with patch("codex_triad.gui.messagebox.askyesno", side_effect=[False, True]):
            self.app.clear_button.invoke()
            self.assertIn("审查", self.app.prompt())
            self.app.clear_button.invoke()
        self.assertEqual(self.app.task.get("1.0", "end-1c"), "")
        self.assertEqual(self.app.mode.get(), "auto")

    def test_settings_preview_cancel_and_confirm(self):
        self.app.task.insert("1.0", "keep my task")
        self.app.tabs["settings"].invoke()
        settings = self.app.settings
        for role in settings.models:
            settings.models[role].set(f"test-{role}")
            self.assertEqual(self.app.model_vars[role].get(), f"test-{role}")
        self.app.show("tasks")
        self.assertNotEqual(self.app.model_vars["main"].get(), "test-main")
        self.app.show("settings")
        self.assertEqual(self.app.model_vars["main"].get(), "test-main")
        settings.preview_button.invoke()
        self.press("返回编辑")
        self.assertEqual([], list(self.project.iterdir()))
        settings.preview_button.invoke()
        self.press("确认写入项目")
        self.assertTrue((self.project / ".codex/triad-state.json").exists())
        self.assertEqual(self.app.health["text"], "项目配置检查通过")
        self.app.tabs["tasks"].invoke()
        self.assertEqual(self.app.model_vars["main"].get(), "test-main")
        self.assertIn("keep my task", self.app.prompt())

    def test_demo_report_and_rejected_import_do_not_mix(self):
        open_report(self.app)
        self.root.update()
        sheet = self.window.grab_current()

        def labels():
            return [w["text"] for w in descendants(sheet) if isinstance(w, tk.Label)]

        self.assertIn("2.746 s", labels())
        import json
        evidence = json.loads((Path(__file__).parents[1] / "evaluation/cli-runtime-20261023.json").read_text(encoding="utf-8-sig"))
        evidence["children"]["data"] = []
        evidence["notifications"] = [event for event in evidence["notifications"]
                                    if event.get("method") == "turn/completed"]
        partial = self.project / "partial.json"
        partial.write_text(json.dumps(evidence), encoding="utf-8")
        with patch("codex_triad.gui_report.filedialog.askopenfilename", return_value=str(partial)):
            self.press("导入运行记录")
        self.assertIn("主回合已完成", labels())
        self.assertTrue(any(value.startswith("未观察到完整委派记录") for value in labels()))
        self.assertNotIn("未通过校验", labels())
        self.assertNotIn("2.746 s", labels())
        invalid = self.project / "invalid.json"
        invalid.write_text("{}")
        with patch("codex_triad.gui_report.filedialog.askopenfilename", return_value=str(invalid)):
            self.press("导入运行记录")
        self.assertIn("主回合状态未知", labels())
        self.assertTrue(any(value.startswith("协作记录无法核验") for value in labels()))
        self.assertNotIn("2.746 s", labels())
        self.press("关闭")

    def test_catalog_explicit_only_and_stale_results_discarded(self):
        catalog = [{"model": "gpt-6.1-sol", "default_effort": "low", "efforts": ["low"], "is_default": True}]
        settings = self.app.settings
        with patch("codex_triad.gui_settings.discover_models", return_value=catalog) as lookup:
            self.app.show("settings")
            lookup.assert_not_called()
            settings.lookup.invoke()
            self.wait_for_catalog()
            self.assertEqual(settings.models["main"].get(), "gpt-6.1-sol")
            self.assertEqual(settings.efforts["main"].get(), "low")
            settings.lookup.invoke()
            self.app.project.set(str(self.project.parent))
            self.app.refresh_project()
            self.wait_for_catalog()
            self.assertEqual(settings.models["main"].get(), "")
            self.assertEqual(settings.catalog, {})

    def wait_for_catalog(self):
        deadline = time.monotonic() + 3
        while self.app.settings.pending is not None and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertIsNone(self.app.settings.pending)
