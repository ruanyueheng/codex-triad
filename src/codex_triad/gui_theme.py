"""The desktop application uses one palette per Tk interpreter, including its dialogs."""
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from .storage import InstallationError, assert_ordinary_files, atomic_write


@dataclass(frozen=True)
class Palette:
    bg: str
    surface: str
    nav: str
    ink: str
    muted: str
    line: str
    accent: str
    tint: str
    primary: str
    pressed: str
    hover: str
    focus: str
    red: str
    danger: str
    blue: str
    amber: str
    select: str
    subtle: str


LIGHT = Palette(
    bg="#f5f7fa", surface="#ffffff", nav="#edf1f6", ink="#1b2739", muted="#5e6c80", line="#dce3eb",
    accent="#007868", tint="#def3ed", primary="#007d6b", pressed="#006556", hover="#e8edf4",
    focus="#239f8a", red="#b33739", danger="#fff0ef", blue="#3567ba", amber="#a0600d",
    select="#bfeade", subtle="#f0f9f6",
)
DARK = Palette(
    bg="#161b23", surface="#202732", nav="#191f29", ink="#f0f4fb", muted="#afbbcc", line="#35404e",
    accent="#63e1c4", tint="#183f3b", primary="#05816e", pressed="#006954", hover="#303b4b",
    focus="#44cbb0", red="#ff9ea2", danger="#492b34", blue="#9abfff", amber="#ffc376",
    select="#24594f", subtle="#1c3436",
)


def load_appearance(home: Path) -> str:
    path = home / ".codex-triad" / "appearance.txt"
    try:
        assert_ordinary_files(home, [path])
        with path.open("rb") as stream:
            return "dark" if stream.read(16).strip() == b"dark" else "light"
    except (OSError, InstallationError):
        return "light"


def save_appearance(home: Path, name: str):
    if name not in ("light", "dark"):
        raise ValueError("Unknown appearance")
    path = home / ".codex-triad" / "appearance.txt"
    assert_ordinary_files(home, [path])
    atomic_write(path, name.encode("ascii"))


def colors(widget) -> Palette:
    return widget.winfo_toplevel().palette


def style_controls(root):
    p = colors(root)
    style = ttk.Style(root)
    if style.theme_use() != "clam":
        style.theme_use("clam")
    style.configure(".", background=p.surface, foreground=p.ink, fieldbackground=p.surface,
                    bordercolor=p.line, lightcolor=p.surface, darkcolor=p.surface,
                    selectbackground=p.select, selectforeground=p.ink, arrowcolor=p.muted,
                    troughcolor=p.bg, insertcolor=p.ink, font=("Microsoft YaHei UI", -14))
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, padding=5)
        style.map(name, fieldbackground=[("readonly", p.surface)], foreground=[("readonly", p.ink)],
                  background=[("active", p.hover)], bordercolor=[("focus", p.focus)],
                  lightcolor=[("focus", p.surface)], darkcolor=[("focus", p.surface)],
                  selectbackground=[("!focus", p.surface)], selectforeground=[("!focus", p.ink)])
    root.option_add("*TCombobox*Listbox.background", p.surface)
    root.option_add("*TCombobox*Listbox.foreground", p.ink)
    root.option_add("*TCombobox*Listbox.selectBackground", p.tint)
    root.option_add("*TCombobox*Listbox.selectForeground", p.accent)
    style.configure("Treeview", rowheight=36, fieldbackground=p.surface, background=p.surface, foreground=p.ink)
    style.configure("Treeview.Heading", background=p.bg, foreground=p.muted, padding=8)
    style.map("Treeview", background=[("selected", p.tint)], foreground=[("selected", p.accent)])
    style.map("Treeview.Heading", background=[("active", p.hover)])
    for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(name, arrowsize=12, background=p.line, bordercolor=p.bg,
                        troughcolor=p.bg, lightcolor=p.line, darkcolor=p.line)
        style.map(name, background=[("active", p.muted)])


def switch_palette(root, palette):
    """Repaint existing controls in place so Text undo, selection and live model reads survive."""
    old = root.palette
    root.palette = palette
    replace = {value: getattr(palette, key) for key, value in vars(old).items()}
    style_controls(root)

    def repaint(widget):
        if not isinstance(widget, ttk.Widget):
            options = widget.keys()
            changes = {}
            for key in ("background", "foreground", "insertbackground", "selectforeground", "selectbackground"):
                if key in options and (value := str(widget[key])) in replace:
                    changes[key] = replace[value]
            if changes:
                widget.configure(**changes)
            if hasattr(widget, "recolor"):
                widget.recolor(replace)
        for child in widget.winfo_children():
            if not isinstance(child, tk.Toplevel):
                repaint(child)
    repaint(root)
