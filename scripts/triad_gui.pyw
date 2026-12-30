"""Double-click entry point, also used by the portable Windows build."""
from pathlib import Path
import sys

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from codex_triad.gui import TaskWindow, main


def self_test():
    """Check the actual bundled GUI without opening a terminal or modifying a project."""
    from tempfile import TemporaryDirectory
    import tkinter as tk
    from codex_triad.gui import LICENSES, MODES
    from codex_triad.gui_drafts import DraftWindow
    from codex_triad.gui_report import EXAMPLE, open_report
    from codex_triad.gui_theme import DARK, LIGHT, switch_palette
    from codex_triad.gui_templates import TemplateWindow
    from codex_triad.task_templates import TemplateLibrary
    from codex_triad.workbench import Drafts, Timeline

    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda kind, error, tb: errors.append(error)
    try:
        app = TaskWindow(root, None)
        if getattr(sys, "frozen", False):
            for name in ("Codex-Triad.txt", "Python.txt"):
                if not (LICENSES / name).read_bytes():
                    raise RuntimeError("Missing packaged license file")
        if app.project.get() or app.health["text"] != "尚未选择项目":
            raise RuntimeError("Unexpected project at startup")
        if not app.example or "2.746 s" not in Timeline.read(EXAMPLE).markdown(example=True):
            raise RuntimeError("Missing offline replay")
        open_report(app, play=True)
        root.update()
        root.grab_current().destroy()
        with TemporaryDirectory(prefix="Triad 示例 ") as folder:
            project = Path(folder) / "项目"
            project.mkdir()
            app.project.set(str(project))
            app.commit_path()
            app.samples["开发功能"].invoke()
            root.update()
            if not app.task.tag_ranges("field") or app.task.get("sel.first", "sel.last") != "[功能名称]":
                raise RuntimeError("Template fields unavailable")
            store = Drafts(project, Path(folder))
            key = store.save(app.snapshot(app.current_project()))
            for palette in (DARK, LIGHT):
                switch_palette(root, palette)
                app.art.load(root)
                app.style_fields()
                app.show("settings")
                app.settings.models["main"].set("test-model")
                app.settings.revert["main"].invoke()
                if app.settings.changed() or app.settings.models["main"].get():
                    raise RuntimeError("Cannot revert a model edit")
                app.show("tasks")
                browser = DraftWindow(app, store, store.entries(), MODES)
                browser.query.set("功能名称")
                root.update()
                if browser.selected() != key or "[功能名称]" not in browser.text.get("1.0", "end"):
                    raise RuntimeError("Cannot search drafts")
                browser.win.destroy()
            template_window = TemplateWindow(app, MODES, store=TemplateLibrary(Path(folder)))
            template_window.inputs["模块"].set("offline-module")
            template_window.presets[1][0].invoke()
            root.update()
            template_window.inputs["接口"].set("offline.endpoint")
            template_window.edit(template_window.current[1])
            template_window.back()
            if template_window.inputs["接口"].get() != "offline.endpoint":
                raise RuntimeError("Template values did not survive returning from the editor")
            template_window.presets[0][0].invoke()
            root.update()
            if template_window.inputs["模块"].get() != "offline-module":
                raise RuntimeError("Template values did not survive switching examples")
            template_window.presets[1][0].invoke()
            if template_window.inputs["接口"].get() != "offline.endpoint":
                raise RuntimeError("Template values did not survive switching back")
            template_window.win.destroy()
            app.task.delete("1.0", "end")
            app.samples["读懂项目"].invoke()
            if "Collaboration mode: review" not in app.prompt() or any(project.iterdir()):
                raise RuntimeError("Cannot prepare a read-only task in a clean project")
            review = app.review()
            if review.plan:
                review.manual()
            review.issue.insert("1.0", "offline finding")
            review.issue.delete("1.0", "end")
            review.close()
            if app.mode.get() != "review" or any(project.iterdir()):
                raise RuntimeError("Closing review changed the task or project")
        root.update()
        if errors:
            raise errors[0]
    finally:
        root.destroy()


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif len(sys.argv) == 2 and Path(sys.argv[1]).is_dir():
        main(Path(sys.argv[1]))
    else:
        main()
