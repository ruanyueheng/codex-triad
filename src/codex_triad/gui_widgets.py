"""Shared Tk controls and artwork for the local workbench."""
from pathlib import Path
import tkinter as tk
from tkinter import font, ttk

from .gui_theme import DARK, UI, colors, corner_pixels

ASSETS = Path(__file__).with_name("assets")


def face(px=14, bold=False, family=UI):
    return (family, -px, "bold" if bold else "normal")


def label(parent, text="", *, size=14, bold=False, color=None, **kw):
    return tk.Label(parent, text=text, fg=color or colors(parent).ink, bg=parent["bg"], font=face(size, bold),
                    anchor="w", padx=0, pady=0, borderwidth=0, **kw)


def row(parent, bg=None, **kw):
    return tk.Frame(parent, bg=bg or parent["bg"], **kw)


def line(parent, color=None, **kw):
    row(parent, color or colors(parent).line, height=1).pack(fill="x", **kw)


class Art:
    def __init__(self, root):
        self.team = tk.PhotoImage(master=root)
        self.solo = tk.PhotoImage(master=root)
        self.icons = {}
        self.load(root)
        root.iconphoto(True, self.icons["brand"])

    def load(self, root):
        # Replace pixels, not PhotoImage objects. Existing Labels and Canvases keep their handles.
        suffix = "-dark" if colors(root) is DARK else ""
        self.team.configure(file=ASSETS / f"team{suffix}.png")
        self.solo.configure(file=ASSETS / f"solo{suffix}.png")
        sheet = tk.PhotoImage(master=root, file=ASSETS / f"icons{suffix}.png")
        names = ("brand auto quick team review main worker advisor tasks settings folder save drafts attach "
                 "bug code search test eye copy arrow launch down file check tasks_on settings_on cli lock report "
                 "git moon sun keys library next success info close copy_on ready unavailable radio "
                 "collapse expand worker_idle advisor_idle")
        for i, name in enumerate(names.split()):
            size = 40 if i < 8 or name.endswith("_idle") else 20
            x, y = 40 * i + (40 - size) // 2, (40 - size) // 2
            if name not in self.icons:
                self.icons[name] = tk.PhotoImage(master=root, width=size, height=size)
            root.tk.call(self.icons[name], "copy", sheet, "-from", x, y, x + size, y + size,
                         "-compositingrule", "set")

    def __getitem__(self, name):
        return self.icons[name]


def _corners(canvas, radius, fill, border, width):
    """Rasterize only four small corners, shared by all like controls in a window.

    Tk's canvas polygons have aliased edges on Windows. Blend the two circular
    boundaries against the parent in PPM so the offline app still needs only Tk.
    """
    root = canvas.winfo_toplevel()
    cache = root.__dict__.setdefault("_corners", {})
    background = canvas["bg"]
    key = radius, fill, border, width, background
    if key not in cache:
        rows = corner_pixels(radius, fill, border, width, background)
        header = f"P6 {radius} {radius} 255\n".encode("ascii")
        cache[key] = [tk.PhotoImage(master=root, format="PPM", data=header + b"".join(
            b"".join(row[::dx]) for row in rows[::dy])) for dy in (1, -1) for dx in (1, -1)]
    return cache[key]


def rounded(c, w, h, radius, fill, border, width=1):
    c.delete("box")
    r = min(radius, w // 2, h // 2)
    if r < width:
        return
    c.create_rectangle(0, 0, w, h, fill=border, outline="", tags="box")
    c.create_rectangle(width, width, w-width, h-width, fill=fill, outline="", tags="box")
    for image, (x, y) in zip(_corners(c, r, fill, border, width), ((0, 0), (w-r, 0), (0, h-r), (w-r, h-r))):
        c.create_image(x, y, image=image, anchor="nw", tags="box")
    c.tag_lower("box")


class Panel(tk.Canvas):
    """Rounded border with a normal Tk layout area inside it."""
    def __init__(self, parent, fill=None, border=None, radius=16, pad=1, **kw):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, bd=0, **kw)
        self.fill = fill or colors(self).surface
        self.border = border or colors(self).line
        self.radius = radius
        self.inner = row(self, self.fill)
        inset = max(pad, radius // 3)
        self.inner.place(x=inset, y=inset, relwidth=1, relheight=1, width=-inset*2, height=-inset*2)
        self.bind("<Configure>", self.draw)

    def draw(self, event=None):
        rounded(self, self.winfo_width(), self.winfo_height(), self.radius, self.fill, self.border)

    def outline(self, color):
        self.border = color
        self.draw()

    def recolor(self, replace):
        self.fill = replace.get(self.fill, self.fill)
        self.border = replace.get(self.border, self.border)
        self.draw()


def badge(parent, text="", *, image=None, fill=None, color=None, size=12, bold=False, height=26):
    """A non-interactive caption. Keep it a Label so live text and theme changes are native."""
    p = colors(parent)
    bg = fill or p.tint
    shell = Panel(parent, fill=bg, border=bg, height=height, radius=7, width=1)
    caption = label(shell.inner, text, size=size, bold=bold, color=color or p.accent, image=image or "", compound="left")
    caption.pack(expand=True, fill="x")
    caption.configure(anchor="center")
    shell.configure(width=caption.winfo_reqwidth() + 22)
    return shell, caption


def button_colors(style, p, background):
    # Background, text, border and hover for each action type.
    return {
        "normal": (p.surface, p.ink, p.line, p.hover),
        "primary": (p.primary, "#ffffff", p.primary, p.pressed),
        "tint": (p.tint, p.accent, p.tint, p.select),
        "flat": (background, p.muted, background, p.hover),
        "link": (background, p.accent, background, p.tint),
        "nav": (background, p.ink, background, p.line),
        "active": (p.tint, p.accent, p.tint, p.select),
        "danger": (p.danger, p.red, p.danger, p.hover),
    }[style]


class Button(tk.Canvas):
    def __init__(self, parent, text, command, *, icon=None, end=None, style="normal", size=14,
                 bold=False, height=40, padding=15, width=None, radius=9, shortcut="", **kw):
        self.font = font.Font(root=parent, font=face(size, bold))
        self.style, self.text, self.icon, self.end = style, text, icon, end
        self.command, self.enabled, self.hover = command, True, False
        self.navigation = style in ("nav", "active")
        self.radius, self.shortcut = radius, shortcut
        self.pressed = False
        self.icon_only = False
        self.tip = self.tip_id = None
        self.gap = 10 if self.navigation else 6
        width = width or self.content_width() + padding * 2
        super().__init__(parent, height=height, width=width, bg=parent["bg"], takefocus=True,
                         highlightthickness=0, bd=0, cursor="hand2", **kw)
        self.bind("<Configure>", self.draw)
        self.bind("<Enter>", lambda e: self.highlight(True))
        self.bind("<Leave>", lambda e: self.highlight(False))
        self.bind("<FocusIn>", self.draw)
        self.bind("<FocusOut>", self.draw)
        self.bind("<Button-1>", self.press)
        self.bind("<ButtonRelease-1>", self.release)
        if self.navigation:
            self.bind("<Unmap>", self.hide_tip)
            self.bind("<Button-1>", self.hide_tip, add=True)
        for key in ("<space>", "<Return>"):
            self.bind(key, self.invoke)

    def press(self, event):
        if self.enabled:
            self.pressed = True
            self.focus_set()
            self.draw()

    def release(self, event):
        pressed = self.pressed
        self.pressed = False
        self.draw()
        if pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self, event=None):
        if self.enabled:
            self.command()
        return "break"

    def content_width(self):
        return self.font.measure(self.text) + sum(im.width() + self.gap for im in (self.icon, self.end) if im)

    def highlight(self, hover):
        self.hover = hover
        if self.icon_only and hover:
            self.tip_id = self.after(350, self.show_tip)
        elif not hover:
            self.hide_tip()
        self.draw()

    def show_tip(self):
        self.tip_id = None
        root = self.winfo_toplevel()
        if not self.icon_only or not self.hover or root.grab_current() or self.tip:
            return
        self.tip = label(root, self.text, size=13, color=colors(self).surface)
        self.tip.configure(bg=colors(self).ink, padx=10, pady=6)
        self.tip.place(in_=self, relx=1, x=9, rely=.5, anchor="w")
        self.tip.lift()

    def hide_tip(self, event=None):
        if self.tip_id:
            self.after_cancel(self.tip_id)
            self.tip_id = None
        if self.tip:
            self.tip.destroy()
            self.tip = None

    def set(self, *, text=None, style=None, icon=None, enabled=None):
        if text is not None:
            self.text = text
        if style:
            self.style = style
        if icon:
            self.icon = icon
        if enabled is not None:
            self.enabled = enabled
            self.configure(cursor="hand2" if enabled else "arrow", takefocus=enabled)
        self.draw()

    def draw(self, event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        p = colors(self)
        fill, fg, border, hover = button_colors(self.style, p, self["bg"])
        if not self.enabled:
            fill, fg, border = p.hover, p.muted, p.hover
        elif self.hover:
            fill = hover
            if self.style != "normal":
                border = hover
        if self.enabled and self.pressed:
            fill = border = p.pressed if self.style == "primary" else p.select
        focus = self.focus_get() == self and self.enabled
        if focus:
            border = p.focus
        if fill != self["bg"] or border != fill:
            rounded(self, w, h, self.radius, fill, border, 2 if focus else 1)
        if self.icon_only:
            self.create_image(w//2, h//2, image=self.icon)
            return
        x = 15 if self.navigation else (w - self.content_width()) // 2
        if self.icon:
            self.create_image(x, h // 2, anchor="w", image=self.icon)
            x += self.icon.width() + self.gap
        self.create_text(x, h // 2, anchor="w", fill=fg, text=self.text, font=self.font)
        if self.end:
            self.create_image(x+self.font.measure(self.text)+self.gap, h // 2, anchor="w", image=self.end)
        if self.shortcut:
            self.create_text(w-12, h//2, anchor="e", text=self.shortcut, font=face(12, family="Segoe UI"),
                             fill=p.accent if self.style == "active" else p.muted)

    def recolor(self, replace):
        self.draw()


def dialog(root, title, w=740, h=560):
    win = tk.Toplevel(root, bg=colors(root).surface)
    win.palette = colors(root)
    win.title(f"Triad · {title}")
    win.transient(root)
    x = root.winfo_rootx() + (root.winfo_width() - w) // 2
    y = root.winfo_rooty() + (root.winfo_height() - h) // 2
    win.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
    win.minsize(min(540, w), min(380, h))
    win.bind("<Escape>", lambda e: win.destroy())
    win.grab_set()
    win.focus_set()
    return win


def path_list(parent, *, padx, pady):
    """Keep full project-relative paths reachable even at the minimum dialog size."""
    p = colors(parent)
    panel = Panel(parent, fill=p.bg, border=p.bg, radius=13, width=1, height=1)
    panel.pack(fill="both", expand=True, padx=padx, pady=pady)
    area = panel.inner
    area.columnconfigure(0, weight=1)
    area.rowconfigure(0, weight=1)
    items = tk.Listbox(area, selectmode="extended", exportselection=False, bg=p.bg, fg=p.ink,
                       font=face(14, family="Consolas"), relief="flat", width=1, height=1,
                       highlightthickness=0, selectbackground=p.select, selectforeground=p.ink)
    items.grid(row=0, column=0, sticky="nsew", padx=8, pady=7)

    def scrollbar(orientation, command, y, x, sticky):
        bar = ttk.Scrollbar(area, orient=orientation, command=command)
        bar.grid(row=y, column=x, sticky=sticky)

        def update(first, last):
            bar.set(first, last)
            if float(first) == 0 and float(last) == 1:
                bar.grid_remove()
            elif not bar.winfo_manager():
                bar.grid()

        return update

    items.configure(xscrollcommand=scrollbar("horizontal", items.xview, 1, 0, "ew"),
                    yscrollcommand=scrollbar("vertical", items.yview, 0, 1, "ns"))
    return items


def auto_scrollbar(widget):
    """Reveal the scrollbar only when the packed text or list has hidden rows."""
    bar = ttk.Scrollbar(widget.master, command=widget.yview)

    def scroll(first, last):
        bar.set(first, last)
        if float(first) == 0 and float(last) == 1:
            bar.pack_forget()
        elif not bar.winfo_manager():
            bar.pack(side="right", before=widget, fill="y", padx=(0, 2), pady=5)

    widget.configure(yscrollcommand=scroll)


def scroll_text(parent, *, family=UI, **kw):
    p = colors(parent)
    panel = Panel(parent, fill=p.bg, border=p.bg, width=1, height=1, radius=14)
    panel.pack(fill="both", expand=True, padx=22 if isinstance(parent, tk.Toplevel) else 0)
    body = panel.inner
    text = tk.Text(body, bg=p.bg, fg=p.ink, insertbackground=p.accent, selectbackground=p.select,
                   selectforeground=p.ink, wrap="word", font=face(14, family=family), padx=12, pady=10,
                   bd=0, highlightthickness=0, width=1, height=1, spacing2=2, **kw)
    text.pack(fill="both", expand=True)
    auto_scrollbar(text)
    if kw.get("undo"):
        text.bind("<FocusIn>", lambda e: panel.outline(p.focus))
        text.bind("<FocusOut>", lambda e: panel.outline(p.bg))
    return text


def reader(parent, content, *, diff=False):
    p = colors(parent)
    text = scroll_text(parent, family="Consolas")
    if diff:
        text.tag_configure("add", foreground=p.green, background=p.bg)
        text.tag_configure("remove", foreground=p.red, background=p.danger)
        text.tag_configure("title", foreground=p.blue, font=face(14, True, "Consolas"))
        for value in content.splitlines(keepends=True):
            tag = "title" if value.startswith(("@@", "WOULD", "+++", "---")) else ""
            text.insert("end", value, tag or {"+": "add", "-": "remove", "W": "remove"}.get(value[:1], ""))
    else:
        text.insert("1.0", content)
    text.configure(state="disabled")
    return text
