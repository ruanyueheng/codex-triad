"""Double-click entry point, also used by the portable Windows build."""
from pathlib import Path
import sys

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from codex_triad.gui import TaskWindow, main


def self_test():
    """Check the actual bundled GUI without opening a terminal or modifying a project."""
    import tkinter as tk
    from codex_triad.gui_report import EXAMPLE
    from codex_triad.gui_theme import DARK, LIGHT, switch_palette
    from codex_triad.workbench import Timeline

    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda kind, error, tb: errors.append(error)
    try:
        app = TaskWindow(root, None)
        if app.project.get() or app.health["text"] != "尚未选择项目":
            raise RuntimeError("Unexpected project at startup")
        app.project.set(str(Path.cwd()))
        app.refresh_project()
        for palette in (DARK, LIGHT):
            switch_palette(root, palette)
            app.art.load(root)
            app.show("settings")
            app.show("tasks")
            root.update()
        app.samples["审查改动"].invoke()
        if "Collaboration mode: review" not in app.prompt():
            raise RuntimeError("Cannot prepare a read-only task")
        if not EXAMPLE or not Timeline.read(EXAMPLE).roles:
            raise RuntimeError("Missing offline example")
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
