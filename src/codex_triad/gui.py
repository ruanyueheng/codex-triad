"""Local task workbench. Only the graphical entry points import Tk."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tkinter as tk
from tkinter import filedialog, font, messagebox, ttk

from . import __version__
from .checker import diagnose
from .git_status import GitStatusError, GIT_SCOPES, SCOPE_LABELS, select_changes
from .gui_drafts import DraftWindow
from .gui_report import example_panel, open_report
from .gui_review import ReviewWindow
from .gui_settings import SettingsPage
from .gui_templates import TemplateWindow
from .gui_theme import DARK, LIGHT, load_appearance, save_appearance, style_controls, switch_palette
from .gui_widgets import (Art, Button, Panel, auto_scrollbar, badge, dialog, face, label, line,
                          path_list, reader, rounded, row)
from .storage import InstallationError
from .workbench import Drafts, PLACEHOLDERS, ROLES, TEMPLATES, Task
from .workflow import WorkflowError, codex_command, project_files, project_models

# Title, short explanation, and planned roles in the same order as ROLES.
MODES = {
    "auto": ("自动协作", "按需分配任务", ("规划与实现", "按需调查", "按需审查")),
    "quick": ("快速处理", "单人直接完成", ("独立完成", "不委派", "不委派")),
    "team": ("多人协作", "并行调查与审查", ("整合与验证", "并行调查", "审查变更")),
    "review": ("只做审查", "仅分析，不改动", ("汇总问题", "按需核查", "按需评审")),
}
ERRORS = (OSError, ValueError, InstallationError, RuntimeError)
LICENSES = Path(__file__).resolve().with_name("licenses")


class ModeCard(tk.Canvas):
    def __init__(self, parent, mode, app):
        super().__init__(parent, width=1, height=116, bg=parent["bg"], bd=0, highlightthickness=0,
                         cursor="hand2", takefocus=True)
        self.mode, self.app = mode, app
        self.hover = False
        for event in ("<Configure>", "<FocusIn>", "<FocusOut>", "<Leave>", "<Enter>"):
            self.bind(event, self.draw)
        for event in ("<Button-1>", "<space>", "<Return>"):
            self.bind(event, self.select)
        for event, step in (("<Left>", -1), ("<Right>", 1)):
            self.bind(event, lambda e, step=step: self.move(step))

    def move(self, step):
        modes = list(MODES)
        self.app.cards[modes[(modes.index(self.mode) + step) % len(modes)]].select()
        return "break"

    def select(self, event=None):
        self.focus_set()
        self.app.select_mode(self.mode)
        return "break"

    def draw(self, event=None):
        if event and event.type in (tk.EventType.Enter, tk.EventType.Leave):
            self.hover = event.type == tk.EventType.Enter
        selected = self.app.mode.get() == self.mode
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        focus = self.focus_get() == self
        p = self.app.palette
        border = p.primary if selected else p.focus if focus else p.track if self.hover else p.line
        fill = p.subtle if selected else p.surface
        rounded(self, w, h, 12, fill, border, 2 if selected or focus else 1)
        if selected or self.hover or focus:
            self.create_image(w-22, 22, image=self.app.art["check" if selected else "radio"])
        title, subtitle, _ = MODES[self.mode]
        x = 15 if w >= 140 else 11
        self.create_image(x-2, 10 if h > 104 else 5, image=self.app.art[self.mode], anchor="nw")
        bottom = h - (20 if h > 104 else 17)
        self.create_text(x, bottom-23, anchor="w", text=title, font=face(15, True), fill=p.accent if selected else p.ink)
        self.create_text(x, bottom, anchor="w", text=subtitle, font=face(12), fill=p.muted)


class TaskWindow:
    @property
    def palette(self):
        return self.root.palette

    def __init__(self, root: tk.Tk, project: Path | None):
        self.root, self.process = root, None
        root.title("Codex Triad · 任务工作台")
        w = min(1240, max(920, root.winfo_screenwidth() - 48))
        h = min(794, max(620, root.winfo_screenheight() - 96))
        root.geometry(f"{w}x{h}")
        root.minsize(920, 620)
        root.palette = DARK if load_appearance(Path.home()) == "dark" else LIGHT
        root.configure(bg=self.palette.bg)
        style_controls(root)
        self.art = Art(root)
        self.project = tk.StringVar(root, str(project.resolve()) if project is not None else "")
        self.mode = tk.StringVar(root, "auto")
        self.status = tk.StringVar(root)
        self.saved_draft = None
        self.files = ()
        self.file_project = None
        self.git_scope = None
        self.git_changes = ()
        self.git_project = None
        self.cards, self.roles, self.model_vars = {}, {}, {}
        self.role_icons, self.role_models = {}, {}
        self.last_project = None
        self.refresh_id = None
        self.path_pending = False
        self.page = "tasks"
        self.navigation()
        self.body = row(root)
        self.body.pack(fill="both", expand=True, padx=26, pady=(24, 0))
        self.preview_visible = True
        self.side = Panel(self.body, radius=15, width=302, height=1)
        self.sidebar(self.side.inner)
        self.left = row(self.body)
        self.left.pack(side="left", fill="both", expand=True)
        self.title_bar = row(self.left)
        self.title_bar.pack(fill="x", pady=(0, 18))
        self.heading = label(self.title_bar, "新建任务", size=26, bold=True)
        self.heading.pack(side="left")
        self.preview_toggle = Button(self.title_bar, "收起预览", self.toggle_preview, icon=self.art["collapse"],
                                     height=32, size=13, padding=10, radius=8)
        self.preview_toggle.pack(side="right", padx=(10, 0))
        try:
            codex_command()
            cli = "已找到 Codex CLI"
            self.has_cli = True
        except WorkflowError:
            cli = "未找到 CLI，可复制指令"
            self.has_cli = False
        indicator = self.art["ready" if self.has_cli else "unavailable"]
        label(self.title_bar, " " + cli, image=indicator, compound="left", color=self.palette.muted,
              size=13).pack(side="right", padx=5)
        self.folder_bar()
        self.message = label(self.left, textvariable=self.status, size=12, color=self.palette.muted, justify="left")
        self.message.pack(side="bottom", anchor="w", pady=(10, 20), fill="x")
        self.composer = row(self.left)
        self.composer.pack(fill="both", expand=True)
        self.editor(self.composer)
        self.settings = SettingsPage(self)
        self.project.trace_add("write", self.project_changed)
        self.select_mode("auto")
        self.refresh_project()
        self.task.focus_set()
        for key, command in (("Return", self.launch), ("s", self.save), ("p", self.preview),
                             ("Shift-C", self.copy), ("n", self.clear)):
            callback = self.shortcut(command)
            if key != "Shift-C":
                root.bind(f"<Control-{key}>", callback)
            self.task.bind(f"<Control-{key}>", callback)
        for key, command in (("<Control-t>", self.templates), ("<Control-o>", self.browse),
                             ("<Control-1>", lambda: self.show("tasks")), ("<Control-2>", lambda: self.show("settings")),
                             ("<Control-3>", lambda: open_report(self)), ("<Control-g>", self.review_changes),
                             ("<Control-r>", self.review),
                             ("<Control-Shift-D>", self.drafts), ("<Control-Shift-I>", self.toggle_preview),
                             ("<F1>", self.shortcuts)):
            callback = self.shortcut(command, any_page=True)
            root.bind(key, callback)
            self.task.bind(key, callback)
        root.bind("<Configure>", self.resize)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.layout = None
        self.resize()

    def shortcut(self, command, *, any_page=False):
        def fire(event):
            if (any_page or self.page == "tasks") and self.root.grab_current() is None:
                command()
                return "break"
        return fire

    def toggle_preview(self):
        self.preview_visible = not self.preview_visible
        if self.preview_visible:
            self.preview_toggle.set(text="收起预览", icon=self.art["collapse"], style="normal")
        else:
            if self.root.focus_get() == self.manage:
                self.preview_toggle.focus_set()
            self.preview_toggle.set(text="展开预览", icon=self.art["expand"], style="tint")
        self.resize()
        if self.page == "tasks" and self.root.focus_get() == self.preview_toggle:
            self.task.focus_set()

    def resize(self, event=None):
        if event and event.widget != self.root:
            return
        width, height = self.root.winfo_width(), self.root.winfo_height()
        small, narrow, tight = height < 746, width < 1100, width < 1000
        rail = 72 if narrow else 210
        margin = 18 if tight else 26
        side = 270 if tight else 302
        reserved = side + margin if self.preview_visible else 0
        self.message.configure(wraplength=max(460, width - rail - reserved - 2 * margin - 5))
        layout = small, narrow, tight, self.preview_visible, height < 782
        if self.layout == layout:
            return
        self.layout = layout
        self.nav.configure(width=rail)
        if self.example:
            if narrow or height < 782:
                self.example.pack_forget()
            else:
                self.example.pack(side="bottom", fill="x", padx=15, pady=(0, 18))
        for button in self.nav_items:
            button.hide_tip()
            button.icon_only = narrow
            button.draw()
        for item in (self.brand_text, self.workspace_label, self.manage_label):
            if narrow:
                item.grid_remove()
            else:
                item.grid()
        if narrow or small:
            self.version.grid_remove()
        else:
            self.version.grid()
        self.brand_icon.grid_configure(padx=(0, 0 if narrow else 9))
        self.nav_links.pack_configure(padx=13)
        self.nav_footer.pack_configure(padx=13)
        self.body.pack_configure(padx=margin, pady=(14 if small else 25, 0))
        self.side.configure(width=side)
        if self.preview_visible:
            self.side.pack(before=self.left, side="right", fill="y", padx=(margin, 0), pady=(0, 15 if small else 24))
        else:
            self.side.pack_forget()
        self.health_hint.configure(wraplength=side-55)
        self.title_bar.pack_configure(pady=(0, 10 if small else 18))
        self.mode_header.pack_configure(pady=(16, 10) if small else (26, 14))
        self.actions.pack_configure(pady=(14 if small else 26, 0))
        self.editor_box.pack_configure(pady=(12 if small else 18, 0))
        self.editor_title.pack_configure(pady=(4, 0) if small else (10, 2))
        self.task.pack_configure(pady=(6 if small else 10, 0))
        self.template_bar.pack_configure(pady=(9 if small else 14, 0))
        self.message.pack_configure(pady=(8, 10) if small else (12, 20))
        self.art_box.configure(height=182 if small else 202)
        for card in self.cards.values():
            card.configure(height=96 if small else 112)

    def navigation(self):
        self.nav = row(self.root, self.palette.nav, width=210)
        self.nav.pack(side="left", fill="y")
        self.nav.pack_propagate(False)
        brand = row(self.nav)
        brand.pack(pady=(24, 30))
        self.brand_icon = label(brand, image=self.art["brand"])
        self.brand_icon.grid(row=0, column=0, padx=(0, 9))
        self.brand_text = tk.Label(brand, text="Codex Triad", font=face(20, True, "Segoe UI"),
                                   bg=self.palette.nav, fg=self.palette.ink, padx=0, bd=0)
        self.brand_text.grid(row=0, column=1)
        self.nav_links = row(self.nav)
        self.nav_links.pack(fill="x", padx=12)
        self.nav_footer = row(self.nav)
        self.nav_footer.pack(side="bottom", fill="x", padx=12, pady=(0, 19))
        self.nav_items, self.tabs = [], {}
        for area in (self.nav_links, self.nav_footer):
            area.columnconfigure(0, weight=1)

        def section(title, index):
            caption = label(self.nav_links, title, size=12, bold=True, color=self.palette.muted)
            caption.grid(row=index, column=0, sticky="w", padx=16, pady=(0, 7))
            return caption

        def item(area, index, title, icon, command, shortcut="", active=False):
            button = Button(area, title, command, icon=self.art[icon], style="active" if active else "nav",
                            height=41, width=1, size=14, shortcut=shortcut)
            button.grid(row=index, column=0, sticky="ew", pady=2)
            self.nav_items.append(button)
            return button

        self.workspace_label = section("工作空间", 0)
        self.tabs["tasks"] = item(self.nav_links, 1, "任务工作台", "tasks", lambda: self.show("tasks"), "Ctrl+1", True)
        item(self.nav_links, 2, "Git 审查", "git", self.review_changes, "Ctrl+G")
        item(self.nav_links, 3, "审查与修复", "bug", self.review, "Ctrl+R")
        self.library_button = item(self.nav_links, 4, "模板库", "library", self.templates, "Ctrl+T")
        item(self.nav_links, 5, "草稿箱", "drafts", self.drafts, "Ctrl+Shift+D")
        row(self.nav_links, self.palette.line, height=1).grid(row=6, column=0, sticky="ew", padx=9, pady=18)
        self.manage_label = section("项目", 7)
        self.tabs["settings"] = item(self.nav_links, 8, "项目设置", "settings", lambda: self.show("settings"), "Ctrl+2")
        item(self.nav_links, 9, "协作复盘", "report", lambda: open_report(self), "Ctrl+3")
        self.appearance = item(self.nav_footer, 0, "深色模式", "moon", self.toggle_theme)
        self.theme_caption()
        item(self.nav_footer, 1, "键盘快捷键", "keys", self.shortcuts, "F1")
        self.example = example_panel(self.nav, self)
        self.version = label(self.nav_footer, f"Codex Triad    v{__version__}", size=12, color=self.palette.muted)
        self.version.grid(row=2, column=0, sticky="w", padx=16, pady=(12, 0))

    def theme_caption(self):
        light = self.palette is LIGHT
        self.appearance.set(text="深色模式" if light else "浅色模式", icon=self.art["moon" if light else "sun"])

    def toggle_theme(self):
        if self.root.grab_current() is not None:
            return
        switch_palette(self.root, DARK if self.palette is LIGHT else LIGHT)
        self.art.load(self.root)
        self.theme_caption()
        self.style_fields()
        for card in self.cards.values():
            card.draw()
        try:
            save_appearance(Path.home(), "dark" if self.palette is DARK else "light")
        except ERRORS:
            self.notify("外观已切换，本机偏好无法保存。", error=True)

    def shortcuts(self):
        sheet = dialog(self.root, "键盘快捷键", 496, 600)
        sheet.minsize(420, 552)
        head = row(sheet)
        head.pack(fill="x", padx=25, pady=(21, 14))
        label(head, image=self.art["keys"]).pack(side="left", padx=(0, 9))
        label(head, "键盘快捷键", size=21, bold=True).pack(side="left")
        line(sheet, padx=25, pady=(0, 10))
        for action, key in (("任务工作台 / 项目设置", "Ctrl + 1  /  Ctrl + 2"), ("切换项目目录", "Ctrl + O"),
                            ("Git 审查 / 协作复盘", "Ctrl + G  /  Ctrl + 3"), ("审查与修复", "Ctrl + R"),
                            ("展开 / 收起预览栏", "Ctrl + Shift + I"),
                            ("模板库", "Ctrl + T"), ("草稿箱", "Ctrl + Shift + D"), ("清空当前任务", "Ctrl + N"),
                            ("保存草稿", "Ctrl + S"), ("搜索草稿或 Git 路径", "Ctrl + F"),
                            ("下一个 / 上一个填写项", "Tab  /  Shift + Tab"), ("预览指令", "Ctrl + P"),
                            ("复制指令", "Ctrl + Shift + C"), ("在 Codex 中启动", "Ctrl + Enter"),
                            ("快捷键 / 关闭对话框", "F1  /  Esc")):
            if key == "Ctrl + Enter" and not self.has_cli:
                continue
            lane = row(sheet)
            lane.pack(fill="x", padx=26, expand=True)
            label(lane, action).pack(side="left")
            shortcut, _ = badge(lane, key, fill=self.palette.bg, color=self.palette.ink, height=26, bold=True)
            shortcut.pack(side="right")
        footer = row(sheet)
        footer.pack(fill="x", padx=24, pady=18)
        if (LICENSES / "Codex-Triad.txt").is_file():
            def notices():
                try:
                    content = "\n\n".join(f"{path.stem}\n\n{path.read_text(encoding='utf-8-sig', errors='replace')}"
                                          for path in sorted(LICENSES.glob("*.txt")))
                except OSError as exc:
                    messagebox.showerror("许可说明", str(exc), parent=sheet)
                    return
                sheet.destroy()
                window = dialog(self.root, "许可说明")
                label(window, f"Codex Triad   v{__version__}    /    许可说明", size=18, bold=True).pack(
                    anchor="w", padx=20, pady=16)
                Button(window, "关闭", window.destroy, height=35).pack(side="bottom", anchor="e", padx=20, pady=12)
                reader(window, content)

            Button(footer, "许可说明", notices, style="link", height=36).pack(side="left")
        Button(footer, "关闭", sheet.destroy, height=36).pack(side="right")

    def folder_bar(self):
        bar = Panel(self.left, height=50, width=1, radius=11)
        bar.pack(fill="x")
        box = bar.inner
        label(box, image=self.art["folder"]).pack(side="left", padx=(13, 8))
        label(box, "项目", size=13, bold=True).pack(side="left", padx=(0, 12))
        row(box, self.palette.line, width=1, height=16).pack(side="left", padx=(0, 12))
        self.folder_button = Button(box, "切换目录", self.browse, style="link", size=13, height=32,
                                    padding=13, bold=True)
        self.folder_button.pack(side="right", padx=5)
        self.path_font = font.Font(root=box, font=face(15, family="Segoe UI"))
        self.path_entry = tk.Entry(box, textvariable=self.project, font=self.path_font, fg=self.palette.ink,
                                   bg=self.palette.surface, insertbackground=self.palette.accent, bd=0, highlightthickness=0)
        self.path_entry.pack(side="left", fill="x", expand=True)
        self.path_hint = label(self.path_entry, cursor="xterm")

        def edit_path(event):
            self.path_entry.focus_set()
            self.path_entry.icursor("end")
            self.path_entry.xview_moveto(1)

        self.path_hint.bind("<Button-1>", edit_path)
        self.path_entry.bind("<Configure>", self.path_placeholder)

        def focus(event):
            bar.outline(self.palette.focus if event.type == tk.EventType.FocusIn else self.palette.line)
            self.path_placeholder()

        self.path_entry.bind("<FocusIn>", focus)
        self.path_entry.bind("<FocusOut>", focus)
        self.path_entry.bind("<FocusOut>", self.leave_path, add=True)
        self.path_entry.bind("<Return>", lambda e: self.commit_path())
        self.path_entry.bind("<Escape>", self.restore_path)
        self.path_entry.xview_moveto(1)
        self.path_placeholder()

    def path_placeholder(self, event=None):
        value = self.project.get().strip()
        if event is None:
            self.folder_button.set(text="切换目录" if value else "选择项目", style="link" if value else "primary")
        width = self.path_entry.winfo_width() - 4
        if self.path_entry.focus_get() == self.path_entry or (value and self.path_font.measure(value) <= width):
            self.path_hint.place_forget()
            return
        if value:
            # Only elide the display label. Editing, copying and project checks use the full path.
            path = Path(value)
            tail = path.name
            prefix = path.anchor + "…" + os.sep
            for part in reversed(path.parts[1:-1]):
                candidate = part + os.sep + tail
                if self.path_font.measure(prefix + candidate) > width:
                    break
                tail = candidate
            caption = prefix + tail
            if self.path_font.measure(caption) > width:
                # A single folder name can itself be wider than the entry.
                start, end = 0, len(value)
                while start < end:
                    mid = (start + end) // 2
                    if self.path_font.measure("…" + value[mid:]) <= width:
                        end = mid
                    else:
                        start = mid + 1
                caption = "…" + value[start:]
            self.path_hint.configure(text=caption, font=self.path_font, fg=self.palette.ink)
        else:
            self.path_hint.configure(text="选择或输入项目目录", font=face(13), fg=self.palette.muted)
        self.path_hint.place(x=0, rely=.5, relwidth=1, relheight=1, anchor="w")

    def sidebar(self, parent):
        p = self.palette
        top = row(parent)
        top.pack(fill="x", padx=16, pady=(15, 0))
        self.preview_title = label(top, "协作预览", size=18, bold=True)
        self.preview_title.pack(side="left")
        mode, self.mode_badge = badge(top, MODES["auto"][0], bold=True, height=28)
        mode.pack(side="right")
        bottom = row(parent)
        bottom.pack(side="bottom", fill="x", padx=16, pady=(12, 16))
        line(bottom, pady=(0, 16))
        status = row(bottom)
        status.pack(fill="x", pady=(0, 6))
        self.dot = label(status, "●", size=15, color=p.green)
        self.dot.pack(side="left", padx=(0, 7))
        self.health = label(status, size=14, bold=True)
        self.health.pack(side="left")
        self.health_hint = label(bottom, size=13, color=p.muted, wraplength=245, justify="left")
        self.health_hint.pack(anchor="w", pady=(0, 16))
        self.manage = Button(bottom, "配置团队模型", self.sidebar_action, end=self.art["arrow"], style="tint",
                             height=42, bold=True)
        self.manage.pack(fill="x")
        self.art_box = row(parent, height=206)
        self.art_box.pack(fill="x", expand=True)
        self.art_box.pack_propagate(False)
        self.illustration = label(self.art_box, image=self.art.team)
        self.illustration.place(relx=.5, rely=.5, anchor="center")
        for index, (role, title) in enumerate(ROLES.items()):
            if index:
                line(parent, padx=19)
            lane = row(parent)
            lane.pack(fill="x", padx=16, pady=10, expand=True)
            self.role_icons[role] = label(lane, image=self.art[role])
            self.role_icons[role].pack(side="left", padx=(0, 12))
            info = row(lane)
            info.pack(fill="x", expand=True)
            head = row(info)
            head.pack(fill="x")
            label(head, title, size=15, bold=True).pack(side="left")
            hint = label(head, size=12, color=p.muted)
            hint.pack(side="right")
            self.roles[role] = hint
            self.model_vars[role] = tk.StringVar(self.root)
            self.role_models[role] = label(info, textvariable=self.model_vars[role], color=p.muted, size=14, width=1)
            self.role_models[role].pack(fill="x", pady=(4, 0))

    def preview_roles(self):
        solo = self.page == "tasks" and self.mode.get() == "quick"
        self.illustration.configure(image=self.art.solo if solo else self.art.team)
        for role in ("worker", "advisor"):
            self.role_icons[role].configure(image=self.art[role + "_idle" if solo else role])
            if solo:
                self.role_models[role].pack_forget()
            else:
                self.role_models[role].pack(fill="x", pady=(4, 0))

    def editor(self, parent):
        self.editor_box = Panel(parent, width=1, height=1, radius=14)
        self.editor_box.pack(fill="both", expand=True)
        box = self.editor_box.inner
        self.editor_title = row(box, height=28)
        self.editor_title.pack(fill="x", padx=(14, 10))
        self.editor_title.pack_propagate(False)
        label(self.editor_title, "任务描述", size=16, bold=True).pack(side="left")
        self.field_button = Button(self.editor_title, "", self.tab_field, style="tint", size=12,
                                   bold=True, height=27, width=114)
        self.clear_button = Button(self.editor_title, "清空任务", self.clear, style="flat", size=12,
                                   padding=9, height=28)
        self.count = label(self.editor_title, "0 字", color=self.palette.muted, size=13)
        self.count.pack(side="right", padx=(0, 6))
        self.draft_state = label(self.editor_title, size=12)
        self.draft_state.pack(side="right", padx=(0, 12))
        tools = row(box)
        tools.pack(side="bottom", fill="x", padx=8, pady=(7, 6))
        line(box, side="bottom", padx=14, pady=(4, 0))
        Button(tools, "Git 改动", self.review_changes, icon=self.art["git"], style="flat", size=13,
               height=31, padding=5).pack(side="left")
        Button(tools, "关联文件", self.attach, icon=self.art["attach"], style="flat", size=13,
               height=31, padding=7).pack(side="left", padx=(4, 0))
        self.git_button = Button(tools, "", self.review_changes, style="tint", size=12,
                                 height=29, width=94)
        self.file_button = Button(tools, "", self.manage_files, style="tint", size=12, height=29, width=98)
        Button(tools, "保存草稿", self.save, style="link", icon=self.art["save"],
               size=13, height=31, padding=7).pack(side="right")
        self.task = tk.Text(box, bd=0, highlightthickness=0, height=1, width=1, undo=True,
                            wrap="word", bg=self.palette.surface, fg=self.palette.ink, insertbackground=self.palette.accent, spacing2=4,
                            spacing3=5, font=face(16), selectbackground=self.palette.select, selectforeground=self.palette.ink)
        self.task.pack(fill="both", expand=True, padx=13, pady=(10, 0))
        auto_scrollbar(self.task)
        self.placeholder = label(self.task, "描述你希望完成的任务，或选择下方模板…", color=self.palette.muted, size=15)
        self.placeholder.place(x=3, y=1)
        self.placeholder.bind("<Button-1>", lambda e: self.task.focus_set())
        self.task.bind("<<Modified>>", self.edited)
        self.task.bind("<FocusIn>", lambda e: self.editor_box.outline(self.palette.focus))
        self.task.bind("<FocusOut>", lambda e: self.editor_box.outline(self.palette.line))
        self.style_fields()
        self.task.bind("<Button-1>", self.pick_field)
        self.task.bind("<Tab>", self.tab_field)
        self.task.bind("<Shift-Tab>", lambda e: self.tab_field(back=True))
        if self.root.tk.call("tk", "windowingsystem") == "x11":
            self.task.bind("<ISO_Left_Tab>", lambda e: self.tab_field(back=True))
        self.template_bar = row(parent)
        self.template_bar.pack(fill="x")
        label(self.template_bar, "快捷模板", size=13, color=self.palette.muted).pack(side="left", padx=(0, 3))
        self.samples = {}
        self.starter = Panel(self.task, width=1, height=68, radius=10, fill=self.palette.subtle, border=self.palette.subtle)
        label(self.starter.inner, image=self.art["review"]).pack(side="left", padx=(9, 12))
        self.samples["读懂项目"] = Button(self.starter.inner, "读懂项目", lambda: self.use_sample("读懂项目"),
                                         end=self.art["arrow"], style="normal", padding=12, height=34, size=13)
        self.samples["读懂项目"].pack(side="right", padx=12)
        label(self.starter.inner, "第一次接手这个项目？", bold=True).pack(anchor="w", pady=(10, 3))
        label(self.starter.inner, "填入只读任务，梳理入口、调用流程和测试。", size=12, color=self.palette.muted).pack(anchor="w")
        for name, icon in (("修复问题", "bug"), ("开发功能", "code"), ("审查改动", "search"), ("补充测试", "test")):
            btn = Button(self.template_bar, name, lambda n=name: self.use_sample(n), icon=self.art[icon],
                         style="normal", padding=12, height=35, size=13)
            btn.pack(side="left", padx=(7, 0))
            self.samples[name] = btn
        self.mode_header = row(parent)
        self.mode_header.pack(fill="x")
        label(self.mode_header, "协作方式", size=18, bold=True).pack(side="left")
        self.mode_hint = label(self.mode_header, color=self.palette.muted, size=13)
        self.mode_hint.pack(side="right")
        self.review_button = Button(self.mode_header, "审查与修复", self.review, icon=self.art["report"],
                                    style="tint", size=13, height=30, padding=10)
        cards = row(parent)
        cards.pack(fill="x")
        for i, mode in enumerate(MODES):
            card = ModeCard(cards, mode, self)
            cards.columnconfigure(i, weight=1, uniform="mode")
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))
            self.cards[mode] = card
        self.actions = row(parent)
        self.actions.pack(fill="x")
        self.start_button = Button(self.actions, "在 Codex 中启动", self.launch, style="primary",
                                   end=self.art["launch"], height=45, width=182, size=15, bold=True)
        self.start_button.pack(side="right")
        self.preview_button = Button(self.actions, "预览指令", self.preview, icon=self.art["eye"], height=45, padding=17)
        self.preview_button.pack(side="left")
        self.copy_button = Button(self.actions, "复制指令", self.copy, icon=self.art["copy"], height=45, padding=17)
        if self.has_cli:
            self.copy_button.pack(side="left", padx=10)
        else:
            self.start_button.pack_forget()
            self.copy_button.set(style="primary", icon=self.art["copy_on"])
            self.copy_button.configure(width=168)
            self.copy_button.pack(side="right")

    def notify(self, text="", *, error=False, success=False):
        hint = ("按 Ctrl + Enter 启动新会话，执行任务可能消耗模型额度。" if self.has_cli else
                "Ctrl + Shift + C 复制指令，可粘贴到已有对话。")
        self.status.set(text or hint)
        color = self.palette.red if error else self.palette.green if success else self.palette.accent
        self.message.configure(fg=color if text else self.palette.muted)

    def current_project(self):
        value = self.project.get().strip()
        if not value:
            raise WorkflowError("请先选择项目目录。")
        project = Path(value).expanduser().resolve()
        if not project.is_dir():
            raise WorkflowError("找不到这个项目目录，请重新选择。")
        if self.path_pending and project != self.last_project and self.settings.changed():
            raise WorkflowError("请先按 Enter 确认切换项目，或按 Esc 恢复原目录。")
        return project

    def browse(self):
        selected = filedialog.askdirectory(parent=self.root, title="选择项目目录", mustexist=True,
                                           initialdir=str(self.last_project or Path.home()))
        if selected:
            self.project.set(selected)
            self.commit_path()
            self.path_entry.xview_moveto(1)

    def restore_path(self, event=None):
        self.project.set(str(self.last_project or ""))
        self.refresh_project(keep_form=True)
        if self.page == "tasks" and not (self.files or self.git_changes):
            self.notify("已恢复原目录。")
        return "break"

    def cancel_path_timer(self):
        if self.refresh_id:
            self.root.after_cancel(self.refresh_id)
            self.refresh_id = None

    def leave_path(self, event=None):
        if self.path_pending:
            self.cancel_path_timer()
            self.refresh_id = self.root.after_idle(self.commit_path)

    def commit_path(self):
        self.cancel_path_timer()
        # A confirmation dialog can itself move focus out of the path field.
        self.path_pending = False
        if self.settings.changed():
            try:
                target = self.current_project()
            except ERRORS as exc:
                self.restore_path()
                self.notify(f"{exc} 已保留原项目及未应用的设置。", error=True)
                return "break"
            if target != self.last_project and not messagebox.askyesno(
                    "切换项目", f"切换到 {target} 会放弃当前未应用的模型设置。继续吗？",
                    default="no", parent=self.root):
                return self.restore_path()
        self.refresh_project(keep_form=True)
        return "break"

    def project_changed(self, *_):
        self.path_placeholder()
        self.path_pending = True
        self.update_draft_state()
        self.cancel_path_timer()
        self.refresh_id = self.root.after(320, self.check_path)

    def check_path(self):
        self.refresh_id = None
        if self.settings.changed() and self.path_entry.focus_get() == self.path_entry:
            self.notify("按 Enter 确认目录，按 Esc 恢复原目录。")
            return
        self.commit_path()

    def refresh_project(self, *, keep_form=False):
        self.cancel_path_timer()
        self.path_pending = False
        self.checks = []
        project = None
        try:
            project = self.current_project()
            self.checks = diagnose(project, probe_client=False)
            models = project_models(project)
            failed = [c for c in self.checks if c.level == "FAIL"]
            warnings = [c for c in self.checks if c.level == "WARN"]
            if failed and failed[0].code == "MISSING_CONFIG":
                title, hint, color = "沿用会话设置", "此项目尚未配置团队模型。", self.palette.blue
            elif failed or warnings:
                title, hint, color = "项目配置待检查", "打开项目设置查看具体问题。", self.palette.amber
            else:
                title, hint, color = "项目配置检查通过", "实际模型以新会话为准。", self.palette.green
        except ERRORS:
            if not self.project.get().strip():
                models = {"main": "拆解任务，整合结果", "worker": "探索代码，查找资料", "advisor": "检查风险和遗漏"}
                title, hint, color = "尚未选择项目", "选择目录后可查看团队配置。", self.palette.blue
            else:
                models = {r: "暂不可读" for r in ROLES}
                title, hint, color = "无法读取项目配置", "请检查项目目录和配置文件。", self.palette.amber
        if self.last_project != project:
            self.settings.assignment = None
        self.last_project = project
        self.update_draft_state()
        for role, value in models.items():
            self.model_vars[role].set(value)
        self.health.configure(text=title)
        self.health_hint.configure(text=hint)
        self.dot.configure(fg=color)
        if self.page == "settings":
            self.settings.load(project, keep_form=keep_form)
        elif self.git_changes and self.git_project != project:
            self.notify("项目已切换，请重新选择 Git 改动范围或切回原项目。", error=True)
        elif self.files and self.file_project != project:
            self.notify("项目已切换，请移除原项目关联文件或切回原项目。", error=True)
        elif keep_form:
            self.notify()

    def sidebar_action(self):
        if self.page == "tasks":
            self.show("settings")
        else:
            self.show("tasks")

    def show(self, page):
        if page == self.page:
            return
        if self.settings.changed() and not self.settings.is_current(self.settings.assignment):
            self.commit_path()
        self.page = page
        self.root.title("Codex Triad · " + ("项目设置" if page == "settings" else "任务工作台"))
        for name, button in self.tabs.items():
            active = page == name
            button.set(style="active" if active else "nav")
        if page == "settings":
            self.composer.pack_forget()
            self.settings.frame.pack(fill="both", expand=True)
            self.heading.configure(text="项目设置")
            self.preview_title.configure(text="模型分配预览")
            self.mode_badge.configure(text="目标设置")
            self.preview_roles()
            self.manage.set(text="返回任务工作台")
            self.refresh_project(keep_form=True)
        else:
            self.settings.frame.pack_forget()
            self.composer.pack(fill="both", expand=True)
            self.heading.configure(text="新建任务")
            self.preview_title.configure(text="协作预览")
            self.manage.set(text="配置团队模型")
            self.task.focus_set()
            self.select_mode(self.mode.get())
            self.refresh_project()

    def select_mode(self, mode):
        self.mode.set(mode)
        self.update_draft_state()
        for card in self.cards.values():
            card.draw()
        name, _, jobs = MODES[mode]
        self.mode_badge.configure(text=name)
        self.preview_roles()
        for role, job in zip(ROLES, jobs):
            self.roles[role].configure(text=job)
        review_hint = "新会话启用只读沙箱" if self.has_cli else "复制指令不改变对话权限"
        self.mode_hint.configure(text={"auto": "根据任务复杂度决定是否分工", "quick": "由主协调直接实现并验证",
                                      "team": "实际分工取决于客户端", "review": review_hint}[mode])
        if mode == "review":
            self.review_button.pack(side="right", before=self.mode_hint, padx=(12, 0))
        else:
            self.review_button.pack_forget()
        if self.git_changes and mode != "review":
            self.notify("已选择 Git 改动范围，只能用于只读审查。请切回只做审查，或清除 Git 范围。", error=True)
        else:
            self.notify("启动可能消耗额度。复制指令不会改变已有对话的权限。" if mode == "review" and self.has_cli else "")

    def edited(self, event=None):
        if not self.task.edit_modified():
            return
        self.task.edit_modified(False)
        text = self.task.get("1.0", "end-1c")
        self.count.configure(text=f"{len(text)} 字")
        self.update_draft_state(text)
        self.task.tag_remove("field", "1.0", "end")
        fields = self.field_ranges(text)
        if fields:
            for start, end in fields:
                self.task.tag_add("field", start, end)
            self.field_button.set(text=f"待填 {len(fields)} 项  ·  Tab")
            self.field_button.pack(side="left", padx=(10, 0))
        else:
            self.field_button.pack_forget()
        if text:
            self.placeholder.place_forget()
        else:
            self.placeholder.place(x=3, y=1)

    def clear(self):
        if (self.files or self.git_changes or self.task.get("1.0", "end-1c").strip()) and not messagebox.askyesno(
                "清空任务", "清空任务文字、文件关联和 Git 选择吗？已保存的草稿会保留。", parent=self.root):
            return
        self.task.delete("1.0", "end")
        self.task.edit_reset()
        self.saved_draft = None
        self.set_files((), None)
        self.set_git_changes(None, (), None)
        self.select_mode("auto")
        self.task.focus_set()

    def style_fields(self):
        self.task.tag_configure("field", foreground=self.palette.accent, background=self.palette.tint)
        self.task.tag_lower("field", "sel")

    def field_ranges(self, text):
        # Ask Tk for character indices so an emoji before a field doesn't offset the selection.
        fields = []
        for marker in PLACEHOLDERS:
            if marker not in text:
                continue
            start = "1.0"
            while pos := self.task.search(marker, start, stopindex="end"):
                start = self.task.index(f"{pos}+{len(marker)}c")
                fields.append((pos, start))
        return sorted(fields, key=lambda pair: tuple(map(int, pair[0].split("."))))

    def select_field(self, pos, end):
        self.task.focus_set()
        self.task.tag_remove("sel", "1.0", "end")
        self.task.tag_add("sel", pos, end)
        self.task.mark_set("insert", end)
        self.task.see(pos)
        return "break"

    def pick_field(self, event):
        index = f"@{event.x},{event.y}"
        if "field" in self.task.tag_names(index):
            for pos, end in self.field_ranges(self.task.get("1.0", "end-1c")):
                if self.task.compare(pos, "<=", index) and self.task.compare(index, "<", end):
                    return self.select_field(pos, end)

    def tab_field(self, event=None, *, back=False):
        fields = self.field_ranges(self.task.get("1.0", "end-1c"))
        if not fields:
            target = self.task.tk_focusPrev() if back else self.task.tk_focusNext()
            target.focus_set()
            return "break"
        if back:
            anchor = "sel.first" if self.task.tag_ranges("sel") else "insert"
            target = next((f for f in reversed(fields) if self.task.compare(f[0], "<", anchor)), fields[-1])
        else:
            target = next((f for f in fields if self.task.compare(f[0], ">=", "insert")), fields[0])
        return self.select_field(*target)

    def templates(self, draft=None):
        return TemplateWindow(self, MODES, draft)

    def use_sample(self, name):
        if self.task.get("1.0", "end-1c").strip():
            self.notify("已保留现有内容。清空输入框后可以使用新模板。")
            return
        mode, text = TEMPLATES[name]
        self.task.delete("1.0", "end")
        self.task.insert("1.0", text)
        self.task.edit_separator()
        self.select_mode(mode)
        self.task.focus_set()
        if any(field in text for field in PLACEHOLDERS):
            self.task.mark_set("insert", "1.0")
            self.tab_field()
            self.notify("点击高亮文字即可替换。按 Tab 前进，Shift + Tab 返回。")

    def set_git_changes(self, scope, changes, project):
        self.git_scope = scope if changes else None
        self.git_changes = tuple(changes)
        self.git_project = project if changes else None
        self.update_draft_state()
        if changes:
            compact_scope = {"all": "全部", "staged": "暂存", "working": "工作区"}[scope]
            self.git_button.set(text=f"{len(changes)} 项{compact_scope}")
            self.git_button.pack(side="left", padx=(4, 0))
        else:
            self.git_button.pack_forget()

    def review(self):
        if not self.project.get().strip():
            self.browse()
            if not self.project.get().strip():
                return
        try:
            project = self.current_project()
            return ReviewWindow(self, project, self.snapshot(project))
        except ERRORS as exc:
            self.notify(str(exc), error=True)

    def review_changes(self):
        if not self.project.get().strip():
            self.browse()
            if not self.project.get().strip():
                return
        try:
            project = self.current_project()
        except ERRORS as exc:
            self.notify(str(exc), error=True)
            return
        sheet = dialog(self.root, "Git 审查", 760, 530)
        header = row(sheet)
        header.pack(fill="x", padx=23, pady=(18, 6))
        label(header, image=self.art["git"]).pack(side="left", padx=(0, 8))
        label(header, "选择审查文件", size=20, bold=True).pack(side="left")
        count = label(header, size=13, color=self.palette.accent, bold=True)
        count.pack(side="right")
        label(sheet, str(project), size=12, color=self.palette.muted, wraplength=490).pack(anchor="w", padx=23)
        controls = row(sheet)
        controls.pack(fill="x", padx=23, pady=(17, 8))
        scope_names = {SCOPE_LABELS[key]: key for key in GIT_SCOPES}
        scope_var = tk.StringVar(sheet, SCOPE_LABELS.get(self.git_scope, SCOPE_LABELS["all"]))
        scope_box = ttk.Combobox(controls, textvariable=scope_var, values=tuple(scope_names),
                                 state="readonly", width=16)
        scope_box.pack(side="left")
        query = tk.StringVar(sheet)
        label(controls, "搜索路径", color=self.palette.muted, size=13).pack(side="left", padx=(16, 8))
        search = ttk.Entry(controls, textvariable=query, width=1, font=face(14))
        search.pack(side="left", fill="x", expand=True)
        listing = path_list(sheet, padx=23, pady=6)
        status = label(sheet, size=12, color=self.palette.muted, wraplength=490, justify="left")
        status.pack(anchor="w", padx=23, pady=(3, 10))
        # Each scope has its own pending selection. A failed read must not erase it.
        pending = {self.git_scope: set(self.git_changes)} if self.git_project == project else {}
        loaded_scope = None
        entries = visible = ()

        def remember():
            if loaded_scope is None:
                return set()
            chosen = pending[loaded_scope]
            chosen.difference_update(visible)
            chosen.update(visible[i] for i in listing.curselection())
            return chosen

        def update_selection(event=None):
            chosen = remember()
            hidden = len(chosen) - len(listing.curselection())
            detail = f"    ·    显示 {len(visible)}" if query.get() else ""
            count.configure(text=f"已选 {len(chosen)} / {len(entries)}{detail}")
            if hidden:
                status.configure(text=f"筛选外还有 {hidden} 项已选。按 Esc 展开全部路径，核对后再关联。", fg=self.palette.amber)
            elif entries and not visible:
                status.configure(text="没有匹配的路径。按 Esc 清空搜索。", fg=self.palette.muted)
            elif entries:
                status.configure(text="全选仅作用于当前列表。按 Esc 清空搜索。" if query.get() else
                                 "仅在本机读取路径和状态，不上传 diff。启动前会再次核对。", fg=self.palette.muted)
            return hidden

        def filter_paths(*_):
            nonlocal visible
            chosen = remember()
            term = query.get().casefold().replace("\\", "/")
            visible = tuple(change for change in entries if term in change.path.casefold()
                            or term in (change.old_path or "").casefold()) if term else entries
            listing.delete(0, "end")
            if visible:
                listing.insert("end", *(change.display for change in visible))
            for i, change in enumerate(visible):
                if change in chosen:
                    listing.selection_set(i)
            all_button.set(enabled=bool(visible))
            apply_button.set(enabled=bool(visible or chosen))
            if selected := listing.curselection():
                listing.activate(selected[0])
                listing.selection_anchor(selected[0])
                listing.see(selected[0])
            update_selection()

        def refresh(*_):
            nonlocal entries, visible, loaded_scope
            selected_scope = scope_names[scope_var.get()]
            remember()
            same_scope = selected_scope == loaded_scope
            if same_scope:
                left, top = listing.xview()[0], listing.yview()[0]
            visible = ()
            listing.delete(0, "end")
            try:
                entries = select_changes(project, selected_scope)
            except (GitStatusError, OSError, RuntimeError) as exc:
                entries, loaded_scope = (), None
                filter_paths()
                status.configure(text=str(exc), fg=self.palette.red)
                return
            loaded_scope = selected_scope
            chosen = pending.setdefault(loaded_scope, set())
            previous = len(chosen)
            chosen.intersection_update(entries)
            dropped = previous - len(chosen)
            filter_paths()
            if same_scope:
                listing.xview_moveto(left)
                listing.yview_moveto(top)
            if dropped:
                status.configure(text=f"{dropped} 项路径或状态已变化，已取消选中。请重新核对。", fg=self.palette.amber)
            elif not entries:
                status.configure(text="当前范围没有可选改动。", fg=self.palette.muted)

        def select_all():
            listing.selection_set(0, "end")
            update_selection()

        def clear_selection():
            self.set_git_changes(None, (), None)
            sheet.destroy()
            self.notify("已清除 Git 改动范围，可继续编辑任务或切换协作方式。")

        def apply_selection(event=None):
            if not entries or loaded_scope != scope_names[scope_var.get()]:
                return
            if update_selection():
                query.set("")
                listing.focus_set()
                status.configure(text="已展开筛选外的选择。请核对完整列表，再确认关联。", fg=self.palette.amber)
                return "break"
            indexes = listing.curselection()
            if not indexes:
                status.configure(text="请至少选择一项改动。", fg=self.palette.red)
                return
            self.show("tasks")
            self.set_git_changes(loaded_scope, tuple(visible[i] for i in indexes), project)
            self.select_mode("review")
            if not self.task.get("1.0", "end-1c").strip():
                self.task.insert("1.0", "审查所选 Git 改动，重点检查行为回归、错误处理和测试遗漏。请按影响排序，附文件位置及复现方法，不修改文件。")
                self.task.edit_separator()
            sheet.destroy()
            self.notify("已选定只读范围。按 Ctrl+R 在这里审查、复盘或生成修复草稿。")

        tools = row(sheet)
        tools.pack(fill="x", padx=23, pady=(0, 17))
        all_button = Button(tools, "全选", select_all, height=36, size=13)
        all_button.pack(side="left")
        Button(tools, "清除 Git 范围", clear_selection, height=36, size=12).pack(side="left", padx=6)
        apply_button = Button(tools, "关联所选并切换只读审查", apply_selection, style="primary", height=38,
                              size=13, bold=True)
        apply_button.pack(side="right")
        Button(tools, "取消", sheet.destroy, height=36, size=13).pack(side="right", padx=8)
        Button(controls, "刷新", refresh, height=34, size=13).pack(side="right", padx=(10, 0))
        query.trace_add("write", filter_paths)
        sheet.bind("<Control-f>", lambda e: search.focus_set())
        sheet.bind("<Escape>", lambda e: query.set("") if query.get() else sheet.destroy())
        search.bind("<Down>", lambda e: listing.focus_set())
        scope_box.bind("<<ComboboxSelected>>", refresh)
        listing.bind("<<ListboxSelect>>", update_selection)
        listing.bind("<Double-Button-1>", apply_selection)
        listing.bind("<Return>", apply_selection)
        refresh()
        listing.focus_set()

    def set_files(self, files, project):
        self.files = files
        self.file_project = project if files else None
        self.update_draft_state()
        if files:
            text = f"{len(files)} 个文件"
            if len(files) == 1:
                name = Path(files[0]).name
                text = name if len(name) <= 9 else name[:7] + "…"
            self.file_button.set(text=text)
            self.file_button.pack(side="left", padx=6)
        else:
            self.file_button.pack_forget()

    def attach(self):
        try:
            project = self.current_project()
            self.snapshot(project)
            paths = filedialog.askopenfilenames(parent=self.root, title="关联项目文件", initialdir=str(project))
            if not paths:
                return
            try:
                refs = tuple(Path(p).relative_to(project).as_posix() for p in paths)
            except ValueError:
                raise WorkflowError("请只选择当前项目目录中的文件。") from None
            self.set_files(project_files(project, self.files + refs), project)
            self.notify("指令仅附上相对路径。点击文件名可查看或移除关联。")
        except ERRORS as exc:
            self.notify(str(exc), error=True)

    def manage_files(self):
        sheet = dialog(self.root, "关联文件", 570, 380)
        header = row(sheet)
        header.pack(fill="x", padx=22, pady=(20, 8))
        label(header, image=self.art["attach"]).pack(side="left", padx=(0, 8))
        label(header, "关联文件", size=20, bold=True).pack(side="left")
        label(sheet, str(self.file_project), color=self.palette.muted, size=13, wraplength=515).pack(anchor="w", padx=22)
        items = path_list(sheet, padx=22, pady=16)
        items.insert("end", *self.files)
        items.selection_set(0)

        def remove():
            self.set_files(tuple(f for i, f in enumerate(self.files) if i not in items.curselection()), self.file_project)
            sheet.destroy()
            self.notify("已更新关联文件，磁盘文件不变。")

        Button(sheet, "移除选中关联", remove, style="danger").pack(side="left", padx=22, pady=(0, 18))
        Button(sheet, "完成", sheet.destroy, style="primary").pack(side="right", padx=22, pady=(0, 18))

    def snapshot(self, project, text=None):
        if self.files and self.file_project != project:
            raise WorkflowError("关联文件来自另一项目，请先移除关联或切回原项目。")
        if self.git_changes and self.git_project != project:
            raise WorkflowError("Git 改动来自另一项目，请重新选择审查范围。")
        return Task(self.task.get("1.0", "end-1c") if text is None else text, self.mode.get(), self.files,
                    self.git_scope, self.git_changes)

    def update_draft_state(self, text=None):
        # No filesystem calls on the typing path. Only an explicit save creates a draft.
        if text is None:
            text = self.task.get("1.0", "end-1c")
        if text or self.files or self.git_changes:
            self.starter.place_forget()
            if not self.clear_button.winfo_manager():
                self.clear_button.pack(side="right", before=self.count, padx=(3, 0))
        else:
            self.clear_button.pack_forget()
            self.starter.place(x=2, relwidth=1, width=-4, rely=1, y=-8, anchor="sw")
        if not (text.strip() or self.files or self.git_changes):
            self.draft_state.configure(text="")
            return
        saved = not self.path_pending and self.matches_draft(self.last_project, text)
        self.draft_state.configure(text="草稿已保存" if saved else "未保存",
                                   fg=self.palette.green if saved else self.palette.muted)

    def matches_draft(self, project, text):
        if not self.saved_draft or project != self.saved_draft[0]:
            return False
        try:
            return self.snapshot(project, text) == self.saved_draft[1]
        except WorkflowError:
            return False

    def save(self):
        try:
            project = self.current_project()
            task = self.snapshot(project)
            name = Drafts(project).save(task)
            self.saved_draft = (project, task, name)
            self.update_draft_state()
            self.notify("草稿已按项目保存到本机，内容以明文存放在用户目录。", success=True)
            return True
        except ERRORS as exc:
            self.notify(str(exc), error=True)
            return False

    def unsaved_task(self):
        text = self.task.get("1.0", "end-1c")
        if not (self.files or self.git_changes or text.strip()):
            return False
        try:
            return not self.matches_draft(self.current_project(), text)
        except ERRORS:
            return True

    def close(self):
        if self.root.grab_current() is not None:
            return
        if self.settings.changed() and not messagebox.askyesno(
                "项目设置尚未应用", "关闭会放弃尚未应用的模型设置。要继续关闭吗？", default="no", parent=self.root):
            self.show("settings")
            return
        if self.unsaved_task():
            answer = messagebox.askyesnocancel(
                "任务尚未保存", "关闭前要将当前任务另存为本机草稿吗？\n\n"
                "草稿以明文保存，包含任务和关联路径。选择“否”将放弃本次编辑。",
                default="cancel", parent=self.root)
            if answer is None:
                return
            if answer:
                self.show("tasks")
                if not self.save():
                    return
        self.root.destroy()

    def drafts(self):
        try:
            store = Drafts(self.current_project())
            rows = store.entries()
        except ERRORS as exc:
            self.notify(str(exc), error=True)
            return
        return DraftWindow(self, store, rows, MODES)

    def restore_draft(self, task, source):
        self.show("tasks")
        self.task.delete("1.0", "end")
        self.task.insert("1.0", task.text)
        self.task.edit_reset()
        self.set_files(task.files, source[0])
        self.set_git_changes(task.git_scope, task.git_changes, source[0])
        self.saved_draft = source
        self.select_mode(task.mode)
        self.task.focus_set()
        self.notify("已恢复草稿，请确认内容后再启动。")

    def prompt(self):
        project = self.current_project()
        return self.snapshot(project).prompt(project)

    def copy(self, prompt=None):
        try:
            current = self.prompt()
            if prompt is not None and current != prompt:
                raise WorkflowError("任务内容发生变化，请关闭预览并重新核对。")
            prompt = current
            self.root.clipboard_clear()
            self.root.clipboard_append(prompt)
            self.notify("指令已复制，粘贴到 Codex 对话即可。已有对话的权限保持不变。", success=True)
            return True
        except (*ERRORS, tk.TclError) as exc:
            self.notify(str(exc), error=True)
            return False

    def preview(self):
        try:
            prompt = self.prompt()
        except ERRORS as exc:
            self.notify(str(exc), error=True)
            return
        sheet = dialog(self.root, "预览指令", 800, 590)
        top = row(sheet)
        top.pack(fill="x", padx=22, pady=(16, 8))
        mode = self.mode.get()
        label(top, image=self.art[mode]).pack(side="left", padx=(0, 9))
        label(top, "预览指令", size=21, bold=True).pack(side="left")
        tag, _ = badge(top, MODES[mode][0], bold=True)
        tag.pack(side="left", padx=12)
        label(top, f"{len(prompt)} 字", color=self.palette.muted, size=13).pack(side="right")
        details = ["指令将包含下方完整内容"]
        if self.files:
            details.append(f"{len(self.files)} 个关联文件")
        if self.git_changes:
            details.append(f"Git · {SCOPE_LABELS[self.git_scope]} {len(self.git_changes)} 项")
        label(sheet, "    /    ".join(details), color=self.palette.muted, size=13).pack(anchor="w", padx=22, pady=(0, 14))
        tools = row(sheet)
        tools.pack(side="bottom", fill="x", padx=22, pady=15)
        hint = label(tools, "复制不会改变已有对话的权限。" if mode == "review" else "Ctrl + Shift + C 复制完整指令",
                     color=self.palette.muted, size=12, justify="left")

        def copy_preview(event=None):
            if self.copy(prompt):
                sheet.destroy()
            else:
                hint.configure(text=self.status.get(), fg=self.palette.red)
            return "break"

        sheet.bind("<Control-Shift-C>", copy_preview)
        Button(tools, "复制指令", copy_preview, icon=self.art["copy_on"], style="primary", bold=True).pack(side="right")
        Button(tools, "继续编辑", sheet.destroy).pack(side="right", padx=10)
        hint.pack(side="left", fill="x", expand=True)
        hint.bind("<Configure>", lambda event: hint.configure(wraplength=max(100, event.width-10)))
        reader(sheet, prompt)

    def launch(self):
        if not self.has_cli:
            self.notify("未找到 Codex CLI，请复制指令到已有对话。", error=True)
            return
        if self.process is not None and self.process.poll() is None:
            self.notify("Codex 会话已在运行，请在新窗口继续。")
            return
        try:
            project = self.current_project()
            command = self.snapshot(project).command(project)
            if os.name == "nt":
                self.process = subprocess.Popen(command, cwd=project, creationflags=subprocess.CREATE_NEW_CONSOLE)
            elif shutil.which("x-terminal-emulator"):
                self.process = subprocess.Popen(["x-terminal-emulator", "-e", *command], cwd=project)
            else:
                raise WorkflowError("没有可用的终端启动器，请复制指令到 Codex 对话。")
        except ERRORS as exc:
            self.notify(f"未启动。{exc}", error=True)
            return
        self.start_button.set(enabled=False, text="会话运行中")
        self.notify("已打开 Codex 终端窗口；请在该会话查看任务进度和完成结果。")
        self.root.after(1000, self.check_session)

    def check_session(self):
        if self.process.poll() is None:
            self.root.after(1000, self.check_session)
            return
        code = self.process.returncode
        self.notify("Codex 启动窗口已关闭。" if code == 0 else f"Codex 已退出（状态 {code}）。请查看终端错误。", error=bool(code))
        self.start_button.set(enabled=True, text="在 Codex 中启动")


def main(project: Path | None = None):
    root = tk.Tk()
    TaskWindow(root, project)
    root.mainloop()


if __name__ == "__main__":
    main()
