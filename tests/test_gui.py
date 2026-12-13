"""Exercise Tk controls with disposable projects, a mocked terminal and no live model queries."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import tkinter as tk
    from codex_triad.gui import TaskWindow
    from codex_triad.gui_report import open_report
    from codex_triad.gui_widgets import Button
except ModuleNotFoundError as exc:
    if exc.name not in ("tkinter", "_tkinter"):
        raise
    tk = None

from codex_triad.workbench import Drafts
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
            self.app.drafts()
            self.press("删除草稿")
            self.assertEqual([], store.entries())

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
        invalid = self.project / "invalid.json"
        invalid.write_text("{}")
        with patch("codex_triad.gui_report.filedialog.askopenfilename", return_value=str(invalid)):
            self.press("导入运行记录")
        self.assertIn("未通过校验", labels())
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
