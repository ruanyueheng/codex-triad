"""Shared Tk controls and artwork for the local workbench."""
from pathlib import Path
import tkinter as tk
from tkinter import font, ttk

BG, WHITE, INK, MUTED, LINE = "#f4f7f7", "#ffffff", "#142e34", "#596f77", "#d9e3e4"
TEAL, MINT, DARK, DIM, RED = "#00796b", "#e4f6f0", "#102c33", "#a5c1c5", "#ac4628"
ASSETS = Path(__file__).with_name("assets")
UI = "Microsoft YaHei UI"


def face(px=14, bold=False, family=UI):
    return (family, -px, "bold" if bold else "normal")


def label(parent, text="", *, size=14, bold=False, color=INK, **kw):
    return tk.Label(parent, text=text, fg=color, bg=parent["bg"], font=face(size, bold),
                    anchor="w", padx=0, pady=0, borderwidth=0, **kw)


def row(parent, bg=None, **kw):
    return tk.Frame(parent, bg=bg or parent["bg"], **kw)


def line(parent, color=LINE, **kw):
    row(parent, color, height=1).pack(fill="x", **kw)


class Art:
    def __init__(self, root):
        self.team = tk.PhotoImage(master=root, file=ASSETS / "team.png")
        sheet = tk.PhotoImage(master=root, file=ASSETS / "icons.png")
        self.icons = {}
        names = ("brand auto quick team review main worker advisor tasks settings folder save drafts attach "
                 "bug code search test eye copy arrow launch down file check tasks_on settings_on cli lock report")
        for i, name in enumerate(names.split()):
            size = 40 if i < 8 else 20
            x, y = 40 * i + (40 - size) // 2, (40 - size) // 2
            image = tk.PhotoImage(master=root, width=size, height=size)
            root.tk.call(image, "copy", sheet, "-from", x, y, x + size, y + size)
            self.icons[name] = image
        root.iconphoto(True, self.icons["brand"])

    def __getitem__(self, name):
        return self.icons[name]


def rounded(c, w, h, radius, fill, border, width=1):
    c.delete("box")
    # Use integer insets. Tk rounds half-pixels inconsistently on scaled Windows displays.
    a = 1
    x, y = w - 1, h - 1
    r = min(radius, w // 2, h // 2)
    points = (a+r, a, x-r, a, x, a, x, a+r, x, y-r, x, y, x-r, y, a+r, y, a, y, a, y-r, a, a+r, a, a)
    c.create_polygon(*points, smooth=True, splinesteps=16, fill=fill, outline=border, width=width, tags="box")
    c.tag_lower("box")


class Panel(tk.Canvas):
    """Rounded border with a normal Tk layout area inside it."""
    def __init__(self, parent, fill=WHITE, border=LINE, radius=15, pad=1, **kw):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, bd=0, **kw)
        self.fill, self.border, self.radius = fill, border, radius
        self.inner = row(self, fill)
        inset = max(pad, radius // 3)
        self.inner.place(x=inset, y=inset, relwidth=1, relheight=1, width=-inset*2, height=-inset*2)
        self.bind("<Configure>", self.draw)

    def draw(self, event=None):
        rounded(self, self.winfo_width(), self.winfo_height(), self.radius, self.fill, self.border)

    def outline(self, color):
        self.border = color
        self.itemconfigure("box", outline=color)


# fill, foreground, outline and hover fill
STYLES = {
    "normal": (WHITE, INK, LINE, "#ecf4f4"),
    "primary": (TEAL, WHITE, TEAL, "#005f55"),
    "tint": (MINT, TEAL, MINT, "#d2efe6"),
    "flat": (WHITE, MUTED, WHITE, "#eef5f4"),
    "link": (WHITE, TEAL, WHITE, MINT),
    "night": ("#1b3e45", "#bdf4e6", "#30545a", "#26515a"),
    "danger": ("#fff0ec", RED, "#fff0ec", "#ffe2da"),
}


class Button(tk.Canvas):
    def __init__(self, parent, text, command, *, icon=None, end=None, style="normal", size=14,
                 bold=False, height=40, padding=15, width=None, **kw):
        self.font = font.Font(root=parent, font=face(size, bold))
        self.style, self.text, self.icon, self.end = style, text, icon, end
        self.command, self.enabled, self.hover = command, True, False
        self.gap = 6
        width = width or self.content_width() + padding * 2
        super().__init__(parent, height=height, width=width, bg=parent["bg"], takefocus=True,
                         highlightthickness=0, bd=0, cursor="hand2", **kw)
        self.bind("<Configure>", self.draw)
        self.bind("<Enter>", lambda e: self.highlight(True))
        self.bind("<Leave>", lambda e: self.highlight(False))
        self.bind("<FocusIn>", self.draw)
        self.bind("<FocusOut>", self.draw)
        self.bind("<Button-1>", lambda e: self.focus_set())
        self.bind("<ButtonRelease-1>", self.release)
        for key in ("<space>", "<Return>"):
            self.bind(key, self.invoke)

    def release(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self, event=None):
        if self.enabled:
            self.command()
        return "break"

    def content_width(self):
        return self.font.measure(self.text) + sum(im.width() + self.gap for im in (self.icon, self.end) if im)

    def highlight(self, hover):
        self.hover = hover
        self.draw()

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
        fill, fg, border, hover = STYLES[self.style]
        if not self.enabled:
            fill, fg, border = "#e1e9e9", MUTED, LINE
        elif self.hover:
            fill = hover
        focus = self.focus_get() == self and self.enabled
        if focus:
            border = "#5cb9a9"
        rounded(self, w, h, 9, fill, border, 2 if focus else 1)
        x = (w - self.content_width()) // 2
        if self.icon:
            self.create_image(x, h // 2, anchor="w", image=self.icon)
            x += self.icon.width() + self.gap
        self.create_text(x, h // 2, anchor="w", fill=fg, text=self.text, font=self.font)
        if self.end:
            self.create_image(x+self.font.measure(self.text)+self.gap, h // 2, anchor="w", image=self.end)


def dialog(root, title, w=740, h=560):
    win = tk.Toplevel(root, bg=WHITE)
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


def reader(parent, content, *, diff=False):
    body = row(parent, BG)
    body.pack(fill="both", expand=True)
    text = tk.Text(body, bg=BG, fg=INK, wrap="word", font=face(14, family="Consolas"),
                   padx=16, pady=14, bd=0, highlightthickness=0, width=1, height=1, spacing2=2)
    bar = ttk.Scrollbar(body, command=text.yview)
    text.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    text.pack(fill="both", expand=True)
    if diff:
        text.tag_configure("add", foreground="#096456", background="#e0f4ed")
        text.tag_configure("remove", foreground=RED, background="#ffebe5")
        text.tag_configure("title", foreground="#245d98", font=face(14, True, "Consolas"))
        for value in content.splitlines(keepends=True):
            tag = "title" if value.startswith(("@@", "WOULD", "+++", "---")) else ""
            text.insert("end", value, tag or {"+": "add", "-": "remove", "W": "remove"}.get(value[:1], ""))
    else:
        text.insert("1.0", content)
    text.configure(state="disabled")
    return text
