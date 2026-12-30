"""The desktop application uses one palette per Tk interpreter, including its dialogs."""
from dataclasses import dataclass
from math import hypot
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

from .storage import InstallationError, assert_ordinary_files, atomic_write

UI = {"darwin": "PingFang SC", "win32": "Microsoft YaHei UI"}.get(sys.platform, "sans-serif")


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
    green: str
    violet: str
    track: str


LIGHT = Palette(
    bg="#f6f8fc", surface="#ffffff", nav="#eef2f8", ink="#17223b", muted="#526079", line="#dce3ee",
    accent="#254fc4", tint="#dfe9ff", primary="#305de0", pressed="#2046b5", hover="#e9eef6",
    focus="#5277ee", red="#b32840", danger="#ffeaee", blue="#3061cd", amber="#955100",
    select="#ccddff", subtle="#edf3ff", green="#087656", violet="#7141c9", track="#b6c2d6",
)
DARK = Palette(
    bg="#11151f", surface="#1a2030", nav="#151a26", ink="#f1f5ff", muted="#a7b5cd", line="#313b50",
    accent="#96b6ff", tint="#263c68", primary="#365fda", pressed="#254dc1", hover="#283249",
    focus="#799fff", red="#ff98a4", danger="#482834", blue="#86b5ff", amber="#ffc16d",
    select="#28437a", subtle="#1e2e50", green="#50d8b0", violet="#c5a3ff", track="#52617a",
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


def corner_pixels(radius, fill, border, width, background):
    """Antialias the inside and outside of a quarter circle in the parent's colors."""
    outside, stroke, inside = (bytes.fromhex(value[1:]) for value in (background, border, fill))
    rows = []
    for y in range(radius):
        pixels = []
        for x in range(radius):
            depth = radius + .5 - hypot(radius - x - .5, radius - y - .5)
            outer = min(1, max(0, depth))
            inner = min(1, max(0, depth - width))
            pixels.append(bytes(round(a * (1 - outer) + b * (outer - inner) + c * inner)
                                for a, b, c in zip(outside, stroke, inside)))
        rows.append(pixels)
    return rows


def _style_fields(root, style, p):
    # Keep ttk's native text editing, popups and spin controls. Only the field
    # background is a stretchable tile, with separate pixels for the focus ring.
    radius = 8
    owner = root._root()  # ttk element images must outlive individual Toplevels.
    if not hasattr(owner, "_field_tiles"):
        owner._field_tiles = (tk.PhotoImage(master=owner), tk.PhotoImage(master=owner))
        plain, focus = owner._field_tiles
        style.element_create("Triad.field", "image", plain, ("focus", focus), border=radius, padding=(4, 2, 7, 2))
    for image, fill, border, width in ((owner._field_tiles[0], p.bg, p.line, 1),
                                       (owner._field_tiles[1], p.surface, p.focus, 2)):
        rows = corner_pixels(radius, fill, border, width, p.surface)
        # The middle strip of the tile stretches, the corners keep their radius.
        edges = [bytes.fromhex(border[1:])] * width + [bytes.fromhex(fill[1:])] * (radius - width)
        rows.append(edges)
        tile = [b"".join(row + [center] + row[::-1]) for row, center in zip(rows, edges + [edges[-1]])]
        size = radius * 2 + 1
        image.configure(format="PPM", data=f"P6 {size} {size} 255\n".encode() + b"".join(tile + tile[-2::-1]))
    for kind in ("Entry", "Combobox", "Spinbox"):
        children = []
        if kind == "Combobox":
            children.append(("Combobox.downarrow", {"side": "right", "sticky": ""}))
        if kind == "Spinbox":
            children.append(("null", {"side": "right", "children": [
                ("Spinbox.uparrow", {"side": "top"}), ("Spinbox.downarrow", {"side": "bottom"})]}))
        children.append((kind + ".padding", {"sticky": "nswe", "children": [
            (kind + ".textarea", {"sticky": "nswe"})]}))
        name = "T" + kind
        style.layout(name, [("Triad.field", {"sticky": "nswe", "children": children})])
        style.configure(name, padding=(6, 6), arrowsize=15, insertcolor=p.accent, insertwidth=2,
                        background=p.bg, bordercolor=p.bg, lightcolor=p.bg, darkcolor=p.bg)
        style.map(name, fieldbackground=[("focus", p.surface), ("!focus", p.bg)],
                  foreground=[("disabled", p.muted), ("readonly", p.ink)],
                  background=[("focus", p.surface)], arrowcolor=[("disabled", p.track), ("active", p.accent)],
                  bordercolor=[("focus", p.surface)], lightcolor=[("focus", p.surface)], darkcolor=[("focus", p.surface)],
                  selectbackground=[("!focus", p.bg)], selectforeground=[("!focus", p.ink)])


def style_controls(root):
    p = colors(root)
    style = ttk.Style(root)
    if style.theme_use() != "clam":
        style.theme_use("clam")
    style.configure(".", background=p.surface, foreground=p.ink, fieldbackground=p.surface,
                    bordercolor=p.line, lightcolor=p.surface, darkcolor=p.surface,
                    selectbackground=p.select, selectforeground=p.ink, arrowcolor=p.muted,
                    troughcolor=p.bg, insertcolor=p.ink, font=(UI, -14))
    _style_fields(root, style, p)
    root.option_add("*TCombobox*Listbox.background", p.surface)
    root.option_add("*TCombobox*Listbox.foreground", p.ink)
    root.option_add("*TCombobox*Listbox.selectBackground", p.tint)
    root.option_add("*TCombobox*Listbox.selectForeground", p.accent)
    style.configure("Treeview", rowheight=36, fieldbackground=p.surface, background=p.surface, foreground=p.ink)
    style.configure("Treeview.Heading", background=p.bg, foreground=p.muted, padding=8)
    style.map("Treeview", background=[("selected", p.tint)], foreground=[("selected", p.accent)],
              bordercolor=[("focus", p.surface)])
    style.map("Treeview.Heading", background=[("active", p.hover)])
    for axis in ("Vertical", "Horizontal"):
        name = axis + ".TScrollbar"
        track = axis + ".Scrollbar"
        style.layout(name, [(track + ".trough", {"sticky": "nswe", "children": [
            (track + ".thumb", {"sticky": "nswe"})]})])
        style.configure(name, arrowsize=8, gripcount=0, background=p.track, bordercolor=p.bg,
                        troughcolor=p.bg, lightcolor=p.track, darkcolor=p.track)
        for option in ("background", "lightcolor", "darkcolor"):
            style.map(name, **{option: [("active", p.muted)]})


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
