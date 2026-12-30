"""Exercise Tk controls with disposable projects, a mocked terminal and no live model queries."""
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from codex_triad.git_status import GitChange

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

    def test_project_tour_only_prepares_a_read_only_task(self):
        with patch("subprocess.Popen", side_effect=AssertionError("must not run")):
            self.app.samples["读懂项目"].invoke()
            self.root.update()
            self.assertEqual(self.app.mode.get(), "review")
            self.assertIn("只读导览", self.app.prompt())
            self.assertFalse(self.app.starter.winfo_manager())
            self.assertFalse(self.app.files or self.app.git_changes)
            self.assertFalse(list(self.project.iterdir()))
            self.assertFalse(list(self.home.iterdir()))

    def test_offline_repair_form_never_replaces_or_launches_the_original_task(self):
        self.app.task.insert("end", "unsaved original")
        self.app.has_cli = False
        target = self.project / "import.py"
        target.touch()
        with patch("subprocess.Popen", side_effect=AssertionError("must not run")):
            form = self.app.review()
            form.path.insert(0, "import.py")
            form.issue.insert("1.0", "missing last line")
            form.save_manual()
            self.assertIn("验收", form.hint["text"])
            self.assertFalse(list(self.home.iterdir()))
            form.acceptance.insert(0, "keeps last line")
            form.save_manual()
            self.root.update()
        draft = Drafts(self.project).entries()[0][2]
        self.assertIn("missing last line", draft.text)
        self.assertEqual(draft.files, ("import.py",))
        self.assertEqual(self.app.task.get("1.0", "end-1c"), "unsaved original")
        self.assertTrue(self.app.unsaved_task())
        self.assertEqual(target.stat().st_size, 0)

    def test_review_replays_current_result_and_only_saves_checked_finding(self):
        import json
        from codex_triad.evidence import EXAMPLE, inspect_bundle
        from codex_triad.review import Finding, ReviewResult
        from codex_triad.templates import Settings

        bundle = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        findings = tuple(Finding(f"{i}.py", f"issue-{i}", f"repro-{i}", f"check-{i}") for i in range(3))
        for item in findings:
            (self.project / item.path).touch()
        result = ReviewResult(bundle, inspect_bundle(bundle, Settings()), "three findings", findings)
        self.app.use_sample("审查改动")
        self.app.set_files(tuple(f.path for f in findings), self.project)
        original = self.app.snapshot(self.project)
        with patch("codex_triad.gui_review.run_review", return_value=result) as review:
            self.app.review_button.invoke()
            self.root.update()
            review.assert_not_called()
            self.press("开始只读审查")
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                self.root.update()
                sheet = self.window.grab_current()
                checks = [w for w in descendants(sheet) if isinstance(w, tk.Checkbutton)]
                if checks:
                    break
                time.sleep(0.01)
            review.assert_called_once()
        self.assertEqual(len(checks), 3)
        self.press("保存修复草稿")
        self.assertFalse(Drafts(self.project).entries())
        self.press("查看复盘")
        viewer = self.window.grab_current()
        self.assertIsNot(viewer, sheet)
        self.assertIn("本次只读审查", [w["text"] for w in descendants(viewer) if isinstance(w, tk.Label)])
        self.press("关闭")
        self.assertIs(self.window.grab_current(), sheet)
        checks[1].invoke()
        self.press("保存修复草稿")
        draft = Drafts(self.project).entries()[0][2]
        self.assertEqual(draft.files, ("1.py",))
        self.assertIn("issue-1", draft.text)
        self.assertIn("check-1", draft.text)
        self.assertNotIn("issue-0", draft.text)
        self.assertNotIn("check-2", draft.text)
        self.assertEqual(self.app.snapshot(self.project), original)

    def test_review_cancel_waits_for_worker_and_never_shows_success(self):
        def run(plan, cancel, progress):
            progress((("triad_explorer", "started"),))
            cancel.wait(2)
            raise InterruptedError

        self.app.use_sample("审查改动")
        with patch("codex_triad.gui_review.run_review", side_effect=run):
            form = self.app.review()
            form.start()
            form.close()
            deadline = time.monotonic() + 3
            while form.win.winfo_exists() and time.monotonic() < deadline:
                self.root.update()
                time.sleep(0.01)
        self.assertFalse(form.win.winfo_exists())
        self.assertIn("审查已取消", self.app.status.get())
        self.assertFalse(list(self.home.iterdir()))

    def test_paired_comparison_retains_failures_missing_usage_and_rejects_mismatch(self):
        path = self.project / "runs.csv"
        rows = ("task_id,strategy,success,elapsed_seconds,input_tokens,output_tokens,cost_usd,run_id,codex_version,"
                "model_ids,task_snapshot,prompt_version,evidence_source,pair_id,acceptance_command,failure_reason\n"
                "a,baseline,true,4,20,8,0.1,r1,v1,m,snapshot,p,log,pair,test,\n"
                "a,triad,false,7,20,9,,r2,v1,m,snapshot,p,log,pair,test,timeout\n")
        path.write_text(rows, encoding="utf-8")
        open_report(self.app, play=True)
        viewer = self.window.grab_current()
        share = next(w for w in descendants(viewer) if isinstance(w, Button) and w.text == "复制 Markdown")
        with patch("codex_triad.gui_report.filedialog.askopenfilename", return_value=str(path)):
            self.press("对比 CSV")
            labels = [w["text"] for w in descendants(viewer) if isinstance(w, tk.Label)]
            for title in ("100.0%  (1/1)", "0.0%  (0/1)", "7.000 s", "未知", "0.100000"):
                self.assertIn(title, labels)
            self.assertFalse(share.enabled)
            path.write_text(rows.replace("r2,v1", "r2,v2"), encoding="utf-8")
            self.press("对比 CSV")
            labels = [w["text"] for w in descendants(viewer) if isinstance(w, tk.Label)]
            self.assertIn("无法配对，请检查 CSV", labels)
            self.assertNotIn("7.000 s", labels)
            self.assertFalse(share.enabled)
            self.press("查看历史示例")
            self.assertTrue(share.enabled)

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

    def test_template_highlights_repeated_fields_and_navigates_both_ways(self):
        app = self.app
        app.task.insert("1.0", "🚀[功能名称][功能名称]\n[普通文字] [用户和场景]")
        app.task.mark_set("insert", "1.0")
        self.root.update()
        self.assertIn("3 项", app.field_button.text)
        app.field_button.invoke()
        first = app.task.index("sel.first")
        self.assertEqual(app.task.get("sel.first", "sel.last"), "[功能名称]")
        app.tab_field()
        self.assertNotEqual(first, app.task.index("sel.first"))
        self.assertEqual(app.task.get("sel.first", "sel.last"), "[功能名称]")
        app.tab_field(back=True)
        self.assertEqual(first, app.task.index("sel.first"))
        app.tab_field(back=True)
        self.assertEqual(app.task.get("sel.first", "sel.last"), "[用户和场景]")
        app.appearance.invoke()
        self.assertEqual(app.task.tag_cget("field", "background"), DARK.tint)
        app.task.delete("1.0", "end")
        app.task.insert("1.0", "只留下[普通文字]")
        self.root.update()
        self.assertEqual(app.field_button.winfo_manager(), "")
        self.assertFalse(app.task.tag_ranges("field"))
        self.assertIn("[普通文字]", app.prompt())

    def test_preview_toggle_preserves_editor_and_reflects_hidden_changes(self):
        app = self.app
        self.root.deiconify()
        self.addCleanup(self.root.withdraw)
        self.window.geometry("1240x794")
        self.window.deiconify()
        app.samples["开发功能"].invoke()
        app.task.focus_force()
        self.root.update()
        width = app.task.winfo_width()
        app.task.event_generate("<Control-Shift-I>")
        self.root.update()
        self.assertFalse(app.side.winfo_ismapped())
        self.assertGreater(app.task.winfo_width(), width)
        self.assertIs(self.window.focus_get(), app.task)
        self.assertEqual(app.task.get("sel.first", "sel.last"), "[功能名称]")
        self.window.geometry("920x620")
        app.select_mode("quick")
        app.appearance.invoke()
        self.root.update()
        self.assertFalse(app.side.winfo_ismapped())
        app.preview_toggle.invoke()
        self.root.update()
        self.assertTrue(app.side.winfo_ismapped())
        self.assertEqual(app.mode_badge["text"], "快速处理")
        self.assertEqual(str(app.illustration["image"]), str(app.art.solo))
        self.assertFalse(app.role_models["worker"].winfo_ismapped())
        self.assertTrue(app.role_models["main"].winfo_ismapped())
        app.show("settings")
        app.preview_toggle.invoke()
        app.settings.models["worker"].set("pending-worker")
        app.settings.models["worker"].focus_force()
        self.root.update()
        app.settings.models["worker"].event_generate("<Control-Shift-I>")
        self.root.update()
        self.assertTrue(app.role_models["worker"].winfo_ismapped())
        self.assertEqual(app.model_vars["worker"].get(), "pending-worker")
        self.assertEqual(str(app.illustration["image"]), str(app.art.team))
        app.show("tasks")
        app.select_mode("team")
        self.root.update()
        self.assertTrue(app.role_models["worker"].winfo_ismapped())
        self.assertNotEqual(app.model_vars["worker"].get(), "pending-worker")
        app.task.edit_undo()
        self.assertEqual(app.task.get("1.0", "end-1c"), "")
        self.assertFalse(list(self.project.iterdir()))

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

    def test_copy_shortcut_only_runs_in_task_editor(self):
        self.app.task.insert("1.0", "Copy this task, not whatever has focus elsewhere.")
        self.root.deiconify()
        self.window.deiconify()
        self.root.update()
        try:
            with patch.object(self.window, "clipboard_clear") as clear, patch.object(
                    self.window, "clipboard_append") as append:
                self.app.path_entry.focus_force()
                self.root.update()
                self.assertIs(self.window.focus_get(), self.app.path_entry)
                self.app.path_entry.event_generate("<Control-Shift-C>")
                self.root.update()
                clear.assert_not_called()
                append.assert_not_called()

                self.app.task.focus_force()
                self.root.update()
                self.assertIs(self.window.focus_get(), self.app.task)
                self.app.task.event_generate("<Control-Shift-C>")
                self.root.update()
                clear.assert_called_once_with()
                append.assert_called_once_with(self.app.prompt())
        finally:
            self.window.withdraw()
            self.root.withdraw()
            self.root.update()

    def test_preview_copy_shortcut_uses_preview_and_refuses_stale_text(self):
        self.root.deiconify()
        self.window.deiconify()
        self.root.update()
        try:
            self.app.task.insert("1.0", "Copy exactly the instruction shown in this preview.")
            self.app.preview_button.invoke()
            self.root.update()
            preview = self.window.grab_current()
            self.assertIsNotNone(preview)
            self.assertTrue(preview.bind("<Control-Shift-C>"))
            content = next(widget for widget in descendants(preview) if isinstance(widget, tk.Text))

            with patch.object(self.window, "clipboard_clear") as clear, patch.object(
                    self.window, "clipboard_append") as append:
                content.focus_force()
                self.root.update()
                self.assertIs(preview.focus_get(), content)
                content.event_generate("<Control-Shift-C>")
                self.root.update()
                clear.assert_called_once_with()
                append.assert_called_once_with(self.app.prompt())
            self.assertFalse(preview.winfo_exists())

            self.app.preview_button.invoke()
            self.root.update()
            preview = self.window.grab_current()
            self.app.task.insert("end", " Edited after preview.")
            self.root.update()
            with patch.object(self.window, "clipboard_clear") as clear, patch.object(
                    self.window, "clipboard_append") as append:
                self.press("复制指令")
                clear.assert_not_called()
                append.assert_not_called()
            self.assertTrue(preview.winfo_exists())
            self.assertIn("内容发生变化", self.app.status.get())
        finally:
            if self.window.grab_current() is not None:
                self.window.grab_current().destroy()
            self.window.withdraw()
            self.root.withdraw()
            self.root.update()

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

    def test_compact_project_path_never_replaces_the_editable_value(self):
        app = self.app
        self.root.deiconify()
        self.addCleanup(self.root.withdraw)
        self.window.geometry("920x620")
        self.window.deiconify()
        app.task.focus_force()
        self.root.update()
        path = self.project / "a-long-directory-name-for-the-preview" / "work" / "示例项目"
        path.mkdir(parents=True)
        app.project.set(str(path))
        app.commit_path()
        self.root.update()
        self.assertTrue(app.path_hint.winfo_ismapped())
        self.assertIn("…", app.path_hint["text"])
        self.assertTrue(app.path_hint["text"].endswith(path.name))
        self.assertEqual(app.current_project(), path)
        app.path_hint.event_generate("<Button-1>")
        self.root.update()
        self.assertFalse(app.path_hint.winfo_ismapped())
        self.assertEqual(app.path_entry.get(), str(path))
        self.assertIs(self.window.focus_get(), app.path_entry)
        app.task.focus_force()
        self.root.update()
        app.project.set(str(self.project / ("long" * 30 + "项目")))
        self.root.update()
        self.assertTrue(app.path_hint["text"].endswith("项目"))
        self.assertLessEqual(app.path_font.measure(app.path_hint["text"]), app.path_entry.winfo_width())
        app.project.set(".")
        self.root.update()
        self.assertFalse(app.path_hint.winfo_ismapped())
        app.cancel_path_timer()

    def test_switch_after_path_timer_still_requires_confirmation_on_blur(self):
        app = self.app
        other = self.project.parent / "另一项目"
        other.mkdir()
        app.show("settings")
        app.settings.models["main"].set("unapplied")
        with patch("tkinter.messagebox.askyesno", side_effect=[False, True]) as ask:
            app.project.set(str(other))
            app.cancel_path_timer()
            with patch.object(app.path_entry, "focus_get", return_value=app.path_entry):
                app.check_path()
            ask.assert_not_called()
            self.assertTrue(app.path_pending)
            with self.assertRaisesRegex(WorkflowError, "确认切换项目"):
                app.current_project()
            app.leave_path()
            self.root.update()
            self.assertEqual(ask.call_count, 1)
            self.assertEqual(app.current_project(), self.project)
            self.assertEqual(app.settings.models["main"].get(), "unapplied")
            app.project.set(str(other / "missing"))
            app.commit_path()
            self.assertEqual(app.current_project(), self.project)
            self.assertTrue(app.settings.changed())
            app.project.set(str(other))
            app.restore_path()
            self.assertEqual(ask.call_count, 1)
            app.project.set(str(other))
            app.commit_path()
            self.assertEqual(ask.call_count, 2)
            self.assertEqual(app.current_project(), other)
            self.assertEqual(app.settings.assignment.project, other)
            self.assertFalse(app.settings.changed())
            self.assertIsNone(app.refresh_id)
        self.assertFalse(list(other.iterdir()))
        self.assertFalse(list(self.project.iterdir()))

    def test_settings_revert_one_role_and_limit_without_writes(self):
        app = self.app
        app.show("settings")
        form = app.settings
        form.models["main"].set("edited-main")
        form.efforts["main"].set("low")
        form.limit.set("7")
        self.assertEqual(form.pending_label["text"], "2 项待应用")
        self.assertIn("high", form.notes["main"]["text"])
        app.show("tasks")
        app.show("settings")
        form.revert["main"].invoke()
        self.assertEqual(form.models["main"].get(), form.assignment.models["main"])
        self.assertEqual(form.efforts["main"].get(), form.assignment.efforts["main"])
        self.assertEqual(form.limit.get(), "7")
        self.assertEqual(form.pending_label["text"], "1 项待应用")
        form.revert["limit"].invoke()
        self.assertFalse(form.changed())
        self.assertEqual(form.pending_label["text"], "")
        self.assertEqual(list(self.project.iterdir()), [])
        app.project.set("")
        app.commit_path()
        self.assertTrue(form.models["main"].instate(["disabled"]))
        self.assertTrue(form.limit.instate(["disabled"]))
        self.assertFalse(form.preview_button.enabled)
        self.assertFalse(form.details_button.enabled)
        self.assertIn("选择项目", form.summary["text"])
        self.assertEqual(len({model.get() for model in app.model_vars.values()}), 3)

    def test_template_fills_survive_navigation_and_cancelled_edit_until_window_closes(self):
        library = self.app.templates()
        library.inputs["模块"].set("  订单导入  ")
        self.press("接口变更")
        library.inputs["接口"].set("orders.import")
        self.press("编辑副本")
        self.press("返回模板库")
        self.assertEqual(library.current[1].name, "接口变更")
        self.assertEqual(library.inputs["接口"].get(), "orders.import")
        self.press("提交前审查")
        self.assertEqual(library.inputs["模块"].get(), "  订单导入  ")
        self.assertEqual(library.preview.get("1.0", "end-1c").count("订单导入"), 2)
        self.assertIn("已填 1/2", library.count["text"])
        library.inputs["模块"].set("")
        self.press("回归修复")
        self.press("提交前审查")
        self.assertEqual(library.inputs["模块"].get(), "")
        with patch("tkinter.messagebox.askyesno", side_effect=[False, True]) as ask:
            self.press("关闭")
            self.assertTrue(library.win.winfo_exists())
            self.press("接口变更")
            self.assertEqual(library.inputs["接口"].get(), "orders.import")
            library.close()
            self.assertEqual(ask.call_count, 2)
        self.assertFalse(library.win.winfo_exists())
        self.assertEqual(library.fills, {})
        reopened = self.app.templates()
        self.press("接口变更")
        self.assertEqual(reopened.inputs["接口"].get(), "")
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual(list(self.project.iterdir()), [])

    def test_template_definition_and_fills_are_separate_even_with_identical_fields(self):
        from codex_triad.task_templates import EXAMPLES, TemplateLibrary

        store = TemplateLibrary(self.home)
        key = store.save(EXAMPLES[0])
        library = self.app.templates()
        library.inputs["模块"].set("preset-value")
        library.mine.selection_set(0)
        library.choose(None)
        self.assertEqual(library.inputs["模块"].get(), "")
        library.inputs["模块"].set("local-value")
        self.press("编辑模板")
        library.name.delete(0, "end")
        library.name.insert(0, "修改后的模板")
        self.press("保存模板")
        self.assertEqual(library.inputs["模块"].get(), "local-value")
        exported = self.project / "definition.json"
        with patch("tkinter.messagebox.askyesno", return_value=True), patch(
                "tkinter.filedialog.asksaveasfilename", return_value=str(exported)):
            library.export()
        for path in (exported, store.folder / key):
            self.assertIn("{{模块}}", path.read_text(encoding="utf-8"))
            self.assertNotIn("-value", path.read_text(encoding="utf-8"))
        self.press("提交前审查")
        self.assertEqual(library.inputs["模块"].get(), "preset-value")
        library.inputs["关注点"].set("列名匹配")
        with patch("tkinter.messagebox.askyesno", side_effect=[False, True]) as ask:
            library.apply()
            self.assertTrue(library.win.winfo_exists())
            self.assertEqual(self.app.task.get("1.0", "end-1c"), "")
            self.assertIn("其他", ask.call_args.args[1])
            library.apply()
        self.assertIn("preset-value", self.app.prompt())
        self.assertNotIn("local-value", self.app.prompt())

    def test_failed_template_save_keeps_removed_field_when_returning_to_library(self):
        from codex_triad.task_templates import TaskTemplate, TemplateLibrary

        store = TemplateLibrary(self.home)
        template = TaskTemplate("本机审查", "review", "检查 {{范围}}", ("报告问题",))
        key = store.save(template)
        library = self.app.templates()
        library.mine.selection_set(0)
        library.choose(None)
        library.inputs["范围"].set("订单导入")
        self.press("编辑模板")
        library.body_text.delete("1.0", "end")
        library.body_text.insert("1.0", "检查所有项目")
        with patch("tkinter.messagebox.askyesno", return_value=True), patch.object(
                library.store, "save", side_effect=OSError("disk full")):
            self.press("保存模板")
            self.assertIn("disk full", library.hint["text"])
            self.press("返回模板库")
        self.assertEqual(library.inputs["范围"].get(), "订单导入")
        self.assertEqual(store.entries(), [(key, template)])

    def test_saving_template_drops_removed_fills_only_after_confirmation(self):
        from codex_triad.task_templates import TaskTemplate, TemplateLibrary

        store = TemplateLibrary(self.home)
        template = TaskTemplate("独立字段", "review", "审查 {{模块}}。", ("报告 {{关注点}}。",))
        key = store.save(template)
        library = self.app.templates()
        library.mine.selection_set(0)
        library.choose(None)
        library.inputs["模块"].set("fixture-module")
        library.inputs["关注点"].set("private-scope")
        self.press("编辑模板")
        library.checks.delete("1.0", "end")
        library.checks.insert("1.0", "报告结论。")
        with patch("tkinter.messagebox.askyesno", side_effect=[False, True]) as ask:
            self.press("保存模板")
            self.assertTrue(library.editing)
            self.assertEqual(library.fills[key], {"模块": "fixture-module", "关注点": "private-scope"})
            self.press("保存模板")
            self.assertEqual(ask.call_count, 2)
        self.assertEqual(library.fills[key], {"模块": "fixture-module"})
        self.assertEqual(library.inputs["模块"].get(), "fixture-module")
        self.assertNotIn("关注点", library.inputs)
        saved = store.entries()[0][1]
        self.assertIn("{{模块}}", saved.pattern)
        self.assertNotIn("private-scope", saved.pattern)
        with patch("tkinter.messagebox.askyesno", return_value=True):
            library.close()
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

    def test_git_refresh_preserves_only_unchanged_choices_and_cancel_keeps_binding(self):
        old = GitChange("renamed.py", "R", " ", "original.py")
        kept = GitChange("保留.py", " ", "M")
        moved = GitChange("moved.py", " ", "M")
        added = GitChange("new.py", "?", "?")
        app = self.app
        app.set_git_changes("all", (old,), self.project)
        app.select_mode("review")
        with patch("codex_triad.gui.select_changes", return_value=(old, kept, moved)) as read:
            app.review_changes()
            sheet = self.window.grab_current()
            listing = next(w for w in descendants(sheet) if isinstance(w, tk.Listbox))
            self.assertEqual(listing.curselection(), (0,))
            listing.selection_clear(0)
            listing.selection_set(1, 2)
            self.press("刷新")
            self.assertEqual(listing.curselection(), (1, 2))
            read.return_value = (added, old, GitChange(moved.path, "M", " "), kept)
            self.press("刷新")
            self.assertEqual(listing.curselection(), (3,))
            labels = [w["text"] for w in descendants(sheet) if isinstance(w, tk.Label)]
            self.assertIn("已选 1 / 4", labels)
            self.assertTrue(any("已取消选中" in text for text in labels))
            listing.selection_clear(0, "end")
            self.press("刷新")
            self.assertFalse(listing.curselection())
            self.press("取消")
        self.assertEqual(app.git_changes, (old,))

    def test_git_picker_separates_scopes_and_recovers_from_refresh_error(self):
        mixed = GitChange("both.py", "M", "M")
        extra = GitChange("new.py", "?", "?")
        with patch("codex_triad.gui.select_changes", return_value=(mixed, extra)) as read:
            self.app.review_changes()
            sheet = self.window.grab_current()
            listing = next(w for w in descendants(sheet) if isinstance(w, tk.Listbox))
            scope = next(w for w in descendants(sheet) if w.winfo_class() == "TCombobox")
            actions = {w.text: w for w in descendants(sheet) if isinstance(w, Button)}
            self.press("关联所选并切换只读审查")
            self.press("全选")
            self.assertFalse(any(isinstance(w, tk.Label) and "请至少选择" in w["text"] for w in descendants(sheet)))
            read.return_value = (mixed,)
            scope.set("已暂存")
            scope.event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertFalse(listing.curselection())
            self.assertEqual(listing.size(), 1)
            read.return_value = (extra, mixed)
            scope.set("全部改动")
            scope.event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertEqual(listing.curselection(), (0, 1))
            read.side_effect = OSError("unavailable")
            self.press("刷新")
            self.assertEqual(listing.size(), 0)
            self.assertFalse(actions["全选"].enabled)
            self.assertFalse(actions["关联所选并切换只读审查"].enabled)
            self.press("关联所选并切换只读审查")
            self.assertFalse(self.app.git_changes)
            read.side_effect = None
            read.return_value = (extra,)
            self.press("刷新")
            self.assertEqual(listing.curselection(), (0,))
            self.press("关联所选并切换只读审查")
        self.assertEqual(self.app.git_scope, "all")
        self.assertEqual(self.app.git_changes, (extra,))
        self.assertEqual(self.app.mode.get(), "review")

    def test_git_search_matches_original_path_and_reveals_hidden_selections_before_apply(self):
        old = GitChange("src/renamed.py", "R", " ", "old/原名.py")
        new = GitChange("tests/new.py", "?", "?")
        changes = (old, GitChange("README.md", " ", "M"), new)
        self.app.show("settings")
        with patch("codex_triad.gui.select_changes", return_value=changes) as read:
            next(b for b in self.app.nav_items if b.text == "Git 审查").invoke()
            sheet = self.window.grab_current()
            search = next(w for w in descendants(sheet) if w.winfo_class() == "TEntry")
            listing = next(w for w in descendants(sheet) if isinstance(w, tk.Listbox))
            search.insert(0, r"OLD\原名")
            self.assertEqual(listing.get(0, "end"), (old.display,))
            self.press("全选")
            search.delete(0, "end")
            search.insert(0, "TESTS/")
            self.press("全选")
            self.press("关联所选并切换只读审查")
            self.assertEqual(search.get(), "")
            self.assertFalse(self.app.git_changes)
            self.assertEqual(listing.curselection(), (0, 2))
            self.press("关联所选并切换只读审查")
            read.assert_called_once()
        self.assertEqual(self.app.page, "tasks")
        self.assertEqual(self.app.mode.get(), "review")
        self.assertEqual(self.app.git_changes, (old, new))

    def test_git_search_refresh_drops_hidden_stale_files_and_keeps_index_mapping(self):
        first = GitChange("other.py", " ", "M")
        second = GitChange("src/file.py", "M", " ")
        with patch("codex_triad.gui.select_changes", return_value=(first, second)) as read:
            self.app.review_changes()
            self.press("全选")
            sheet = self.window.grab_current()
            search = next(w for w in descendants(sheet) if w.winfo_class() == "TEntry")
            search.insert(0, "src/")
            read.return_value = (GitChange(first.path, "M", " "), second)
            self.press("刷新")
            self.assertTrue(any("已取消选中" in w["text"] for w in descendants(sheet) if isinstance(w, tk.Label)))
            self.press("关联所选并切换只读审查")
        self.assertEqual(self.app.git_changes, (second,))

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

    def test_saved_badge_tracks_text_mode_project_attachments_and_deletion(self):
        app = self.app
        app.task.insert("1.0", "review")
        self.root.update()
        self.assertEqual(app.draft_state["text"], "未保存")
        self.assertFalse((self.home / ".codex-triad").exists())
        self.assertTrue(app.save())
        self.assertEqual(app.draft_state["text"], "草稿已保存")
        app.task.edit_separator()
        app.task.insert("end", " draft")
        self.root.update()
        self.assertEqual(app.draft_state["text"], "未保存")
        app.task.edit_undo()
        self.root.update()
        self.assertEqual(app.draft_state["text"], "草稿已保存")
        app.select_mode("team")
        self.assertEqual(app.draft_state["text"], "未保存")
        app.select_mode("auto")
        app.set_files(("a.py",), self.project)
        self.assertEqual(app.draft_state["text"], "未保存")
        app.set_files((), None)
        app.project.set(str(self.project.parent))
        app.commit_path()
        self.assertEqual(app.draft_state["text"], "未保存")
        app.project.set(str(self.project))
        app.commit_path()
        self.assertEqual(app.draft_state["text"], "草稿已保存")
        app.drafts()
        with patch("tkinter.messagebox.askyesno", return_value=True):
            self.press("删除选中草稿")
        self.assertEqual(app.draft_state["text"], "未保存")

    def test_draft_filter_matches_body_mode_and_renames_without_reading_project_files(self):
        store = Drafts(self.project)
        other = store.save(Task("相同标题\n另一份内容", "team"))
        change = GitChange("new.py", "R", " ", "old name.py")
        key = store.save(Task("相同标题\nCSV 预览", "review", ("file.md",), "staged", (change,)))
        self.app.appearance.invoke()
        with patch.object(Drafts, "restore", side_effect=AssertionError("preview must not restore")), patch(
                "subprocess.run", side_effect=AssertionError("preview must not run Git")):
            browser = self.app.drafts()
            for query in ("csv", "只做审查", "FILE.MD", "old name.py", "new.py"):
                browser.query.set(query)
                self.root.update()
                self.assertEqual(browser.table.get_children(), (key,))
                self.assertFalse(browser.clear.enabled)
                self.assertTrue(browser.restore.enabled)
                self.assertIn("old name.py", browser.text.get("1.0", "end"))
                self.assertIn("CSV 预览", browser.text.get("1.0", "end"))
            browser.query.set("unknown")
            self.assertFalse(browser.restore.enabled)
            self.assertFalse(browser.delete.enabled)
            self.assertNotIn("CSV", browser.text.get("1.0", "end"))
            browser.query.set("team")
            self.assertEqual(browser.selected(), other)
            browser.escape(None)
            self.assertEqual(browser.selected(), other)
            self.assertEqual(len(browser.table.get_children()), 2)
            self.assertTrue(browser.clear.enabled)
        self.press("取消")
        self.assertEqual(self.app.task.get("1.0", "end-1c"), "")

    def test_draft_bulk_delete_excludes_new_saves_and_filtered_results(self):
        store = Drafts(self.project)
        store.save(Task("shown"))
        store.save(Task("hidden"))
        browser = self.app.drafts()
        browser.query.set("shown")
        with patch("tkinter.messagebox.askyesno", return_value=True) as ask:
            browser.clear.invoke()
            ask.assert_not_called()
            self.assertEqual(len(store.entries()), 2)
            browser.query.set("")
            recent = store.save(Task("saved in another window"))
            browser.clear.invoke()
            ask.assert_called_once()
            self.assertIn("2 份", ask.call_args.args[1])
        self.assertEqual([entry[1] for entry in store.entries()], [recent])

    def test_malformed_draft_is_removable_and_stale_files_require_text_only_consent(self):
        store = Drafts(self.project)
        store.save(Task("draft with stale file", "review", ("missing.py",)))
        invalid = store.save(Task("corrupt"))
        (store.folder / invalid).write_text("{", encoding="utf-8")
        browser = self.app.drafts()
        browser.table.selection_set(invalid)
        self.root.update()
        self.assertFalse(browser.restore.enabled)
        self.assertFalse(browser.template.enabled)
        self.assertTrue(browser.delete.enabled)
        with patch("tkinter.messagebox.askyesno", side_effect=[True, False, True]):
            self.press("删除选中草稿")
            self.press("恢复草稿")
            self.assertFalse(self.app.task.get("1.0", "end-1c"))
            self.press("恢复草稿")
        self.assertEqual(self.app.files, ())
        self.assertEqual(self.app.mode.get(), "review")
        self.assertEqual(self.app.draft_state["text"], "未保存")
        self.assertTrue(self.app.unsaved_task())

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

    def test_minimum_report_size_keeps_timeline_and_footer_visible(self):
        self.root.deiconify()
        self.addCleanup(self.root.withdraw)
        self.window.deiconify()
        self.root.update()
        open_report(self.app)
        sheet = self.window.grab_current()
        sheet.geometry("660x515")
        self.root.update()
        close = next(w for w in descendants(sheet) if isinstance(w, Button) and w.text == "关闭")
        timeline = next(w for w in descendants(sheet) if type(w) is tk.Canvas)
        self.assertTrue(close.winfo_ismapped())
        self.assertEqual(close.winfo_height(), close.winfo_reqheight())
        self.assertGreaterEqual(timeline.winfo_height(), 130)
        self.assertLessEqual(timeline.winfo_rooty() + timeline.winfo_height(), close.winfo_rooty())
        self.press("关闭")

    def test_offline_playback_seeks_pauses_and_stops_on_import(self):
        self.root.deiconify()
        self.addCleanup(self.root.withdraw)
        self.window.deiconify()
        self.root.update()
        with patch("subprocess.Popen", side_effect=AssertionError("offline")):
            open_report(self.app, play=True)
            self.root.update()
            sheet = self.window.grab_current()
            chart = next(w for w in descendants(sheet) if type(w) is tk.Canvas)
            self.press("暂停回放")
            chart.focus_force()
            self.root.update()
            chart.event_generate("<Home>")
            chart.event_generate("<Right>")
            self.root.update()
            labels = [w["text"] for w in descendants(sheet) if isinstance(w, tk.Label)]
            self.assertIn("3.423 / 26.619 s", labels)
            self.assertTrue(any("并行" in text and "代码探索" in text for text in labels))
            chart.event_generate("<Button-1>", x=chart.winfo_width()//2, y=66)
            self.root.update()
            self.assertTrue(any("尚未启动" in w["text"] for w in descendants(sheet) if isinstance(w, tk.Label)))
            self.press("继续播放")
            self.press("查看历史示例")
            self.assertFalse(chart.winfo_exists())
            self.press("关闭")
        self.assertFalse(list(self.project.iterdir()))
        self.assertFalse(list(self.home.iterdir()))

    def test_demo_report_and_rejected_import_do_not_mix(self):
        open_report(self.app)
        self.root.update()
        sheet = self.window.grab_current()

        def labels():
            return [w["text"] for w in descendants(sheet) if isinstance(w, tk.Label)]

        self.assertIn("2.746 s", labels())
        with patch.object(sheet, "clipboard_clear"), patch.object(sheet, "clipboard_append") as append:
            self.press("复制 Markdown")
            self.assertIn("historical example", append.call_args.args[0])
            self.assertIn("2.746 s", append.call_args.args[0])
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
        with patch.object(sheet, "clipboard_clear") as clear:
            self.press("复制 Markdown")
            clear.assert_not_called()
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
