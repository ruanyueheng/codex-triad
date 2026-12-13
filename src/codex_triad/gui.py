"""Local task workbench. Only the graphical entry points import Tk."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .checker import diagnose
from .gui_report import open_report
from .gui_settings import SettingsPage
from .gui_widgets import (Art, BG, Button, DARK, DIM, INK, LINE, MUTED, Panel, RED,
                          TEAL, WHITE, dialog, face, label, line, reader, rounded, row)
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


class ModeCard(tk.Canvas):
    def __init__(self, parent, mode, app):
        super().__init__(parent, width=1, height=116, bg=BG, bd=0, highlightthickness=0,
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
        border = TEAL if selected else "#69b6a9" if self.hover or focus else LINE
        rounded(self, w, h, 13, "#ebfaf5" if selected else WHITE, border, 2 if selected or focus else 1)
        x, y = w - 22, 22
        self.create_oval(x-8, y-8, x+8, y+8, fill=TEAL if selected else WHITE,
                         outline=TEAL if selected else "#b9c9ce", width=1)
        if selected:
            self.create_image(x, y, image=self.app.art["check"])
        title, subtitle, _ = MODES[self.mode]
        self.create_image(15, 12 if h > 104 else 7, image=self.app.art[self.mode], anchor="nw")
        self.create_text(15, h-43, anchor="w", text=title, font=face(15, True), fill=TEAL if selected else INK)
        self.create_text(15, h-20, anchor="w", text=subtitle, font=face(13), fill=MUTED)


class TaskWindow:
    def __init__(self, root: tk.Tk, project: Path):
        self.root, self.process = root, None
        root.title("Codex Triad · 任务工作台")
        w = min(1160, max(960, root.winfo_screenwidth() - 40))
        h = min(814, max(650, root.winfo_screenheight() - 90))
        root.geometry(f"{w}x{h}")
        root.minsize(960, 650)
        root.configure(bg=BG)
        self.art = Art(root)
        self.project = tk.StringVar(root, str(project.resolve()))
        self.mode = tk.StringVar(root, "auto")
        self.status = tk.StringVar(root)
        self.files = ()
        self.file_project = None
        self.cards, self.roles, self.model_vars = {}, {}, {}
        self.last_project = None
        self.refresh_id = None
        self.header()
        self.body = row(root)
        self.body.pack(fill="both", expand=True, padx=34, pady=(25, 0))
        self.side = Panel(self.body, fill=DARK, border=DARK, radius=19, width=338, height=1)
        self.side.pack(side="right", fill="y", padx=(26, 0), pady=(0, 26))
        self.sidebar(self.side.inner)
        self.left = row(self.body)
        self.left.pack(side="left", fill="both", expand=True)
        self.heading = label(self.left, "新建任务", size=27, bold=True)
        self.heading.pack(anchor="w", pady=(0, 15))
        self.folder_bar()
        self.message = label(self.left, textvariable=self.status, size=13, color=MUTED)
        self.message.pack(side="bottom", anchor="w", pady=(8, 13), fill="x")
        self.composer = row(self.left)
        self.composer.pack(fill="both", expand=True)
        self.editor(self.composer)
        self.settings = SettingsPage(self)
        self.page = "tasks"
        self.project.trace_add("write", self.project_changed)
        self.select_mode("auto")
        self.refresh_project()
        self.task.focus_set()
        root.bind("<Control-Return>", self.shortcut(self.launch))
        root.bind("<Control-s>", self.shortcut(self.save))
        root.bind("<Control-p>", self.shortcut(self.preview))
        root.bind("<Control-n>", self.shortcut(self.clear))
        root.bind("<Configure>", self.resize)
        self.compact = None
        self.resize()

    def shortcut(self, command):
        def fire(event):
            if self.page == "tasks" and self.root.grab_current() is None:
                command()
            return "break"
        return fire

    def resize(self, event=None):
        if event and event.widget != self.root:
            return
        self.message.configure(wraplength=max(480, self.root.winfo_width()-440))
        small = self.root.winfo_height() < 750
        if small == self.compact:
            return
        self.compact = small
        self.body.pack_configure(pady=(15 if small else 25, 0))
        self.side.pack_configure(pady=(0, 17 if small else 26))
        self.heading.pack_configure(pady=(0, 10 if small else 15))
        self.mode_header.pack_configure(pady=(10, 8) if small else (22, 12))
        self.actions.pack_configure(pady=(15 if small else 23, 0))
        self.editor_title.pack_configure(pady=(10, 7) if small else (18, 10))
        self.template_bar.pack_configure(pady=(8 if small else 12, 0))
        self.art_box.configure(height=157 if small else 179)
        for card in self.cards.values():
            card.configure(height=99 if small else 116)

    def header(self):
        bar = row(self.root, WHITE, height=72)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        label(bar, image=self.art["brand"]).pack(side="left", padx=(32, 10))
        tk.Label(bar, text="Codex Triad", bg=WHITE, fg=INK, font=face(23, True, "Segoe UI"),
                 padx=0).pack(side="left")
        row(bar, LINE, width=1, height=26).pack(side="left", padx=(27, 22))
        self.tabs = {}
        for name, text in (("tasks", "任务工作台"), ("settings", "项目设置")):
            active = name == "tasks"
            tab = Button(bar, text, lambda n=name: self.show(n), style="tint" if active else "flat",
                         icon=self.art[name+"_on" if active else name], height=38, bold=True)
            tab.pack(side="left", padx=(0, 6))
            self.tabs[name] = tab
        Button(bar, "协作复盘", lambda: open_report(self), style="flat", icon=self.art["report"],
               height=38, bold=True).pack(side="left")
        Button(bar, "草稿箱", self.drafts, icon=self.art["drafts"], height=37, size=13,
               padding=12).pack(side="right", padx=(20, 34))
        try:
            codex_command()
            cli = "已找到 Codex CLI"
        except WorkflowError:
            cli = "可复制到 Codex"
        label(bar, cli, size=13, color=MUTED).pack(side="right")
        label(bar, image=self.art["cli"]).pack(side="right", padx=7)
        line(self.root)

    def folder_bar(self):
        bar = Panel(self.left, height=48, width=1, radius=11)
        bar.pack(fill="x")
        box = bar.inner
        label(box, image=self.art["folder"]).pack(side="left", padx=(13, 8))
        label(box, "项目", size=13, bold=True).pack(side="left", padx=(0, 12))
        row(box, LINE, width=1, height=16).pack(side="left", padx=(0, 12))
        Button(box, "切换目录", self.browse, style="link", size=13, height=33,
               padding=10, bold=True).pack(side="right", padx=4)
        self.path_entry = tk.Entry(box, textvariable=self.project, font=face(14, family="Segoe UI"),
                                   fg="#324d55", bg=WHITE, insertbackground=TEAL, bd=0, highlightthickness=0)
        self.path_entry.pack(side="left", fill="x", expand=True)
        self.path_entry.bind("<FocusIn>", lambda e: bar.outline(TEAL))
        self.path_entry.bind("<FocusOut>", lambda e: bar.outline(LINE))
        self.path_entry.bind("<Return>", lambda e: self.refresh_project())
        self.path_entry.xview_moveto(1)

    def sidebar(self, parent):
        top = row(parent)
        top.pack(fill="x", padx=19, pady=(18, 0))
        self.preview_title = label(top, "协作预览", color=WHITE, size=18, bold=True)
        self.preview_title.pack(side="left")
        self.mode_badge = label(top, size=13, color="#7aefcf")
        self.mode_badge.pack(side="right")
        self.art_box = row(parent, height=179)
        self.art_box.pack(fill="x", expand=True)
        self.art_box.pack_propagate(False)
        label(self.art_box, image=self.art.team).place(relx=.5, rely=.5, anchor="center")
        for role, title in ROLES.items():
            lane = row(parent)
            lane.pack(fill="x", padx=19, pady=(6, 10), expand=True)
            label(lane, image=self.art[role]).pack(side="left", padx=(0, 12))
            info = row(lane)
            info.pack(fill="x", expand=True)
            head = row(info)
            head.pack(fill="x")
            label(head, title, size=15, bold=True, color=WHITE).pack(side="left")
            hint = label(head, size=13, color=DIM)
            hint.pack(side="right")
            self.roles[role] = hint
            self.model_vars[role] = tk.StringVar(self.root)
            label(info, textvariable=self.model_vars[role], color=DIM, size=13,
                  width=1).pack(fill="x", pady=(4, 0))
        line(parent, "#2d4b52", padx=19, pady=(9, 0))
        bottom = row(parent)
        bottom.pack(side="bottom", fill="x", padx=19, pady=(11, 18))
        status = row(bottom)
        status.pack(fill="x", pady=(0, 6))
        self.dot = label(status, "●", size=12, color="#7aefcf")
        self.dot.pack(side="left", padx=(0, 7))
        self.health = label(status, size=14, color=WHITE, bold=True)
        self.health.pack(side="left")
        self.health_hint = label(bottom, size=13, color=DIM, wraplength=281, justify="left")
        self.health_hint.pack(anchor="w", pady=(0, 13))
        self.manage = Button(bottom, "配置团队模型", self.sidebar_action, end=self.art["arrow"], style="night", height=40)
        self.manage.pack(fill="x")

    def editor(self, parent):
        self.editor_title = row(parent)
        self.editor_title.pack(fill="x")
        label(self.editor_title, "任务描述", size=16, bold=True).pack(side="left")
        self.clear_button = Button(self.editor_title, "清空任务", self.clear, style="normal", size=12,
                                   padding=9, height=28)
        self.count = label(self.editor_title, "0 字", color=MUTED, size=13)
        self.count.pack(side="right")
        self.editor_box = Panel(parent, width=1, height=1, radius=14)
        self.editor_box.pack(fill="both", expand=True)
        box = self.editor_box.inner
        tools = row(box)
        tools.pack(side="bottom", fill="x", padx=9, pady=(3, 5))
        Button(tools, "关联文件", self.attach, icon=self.art["attach"], style="flat", size=13,
               height=31, padding=7).pack(side="left")
        self.file_button = Button(tools, "", self.manage_files, style="tint", size=12, height=29, width=140)
        Button(tools, "保存草稿", self.save, style="link", icon=self.art["save"],
               size=13, height=31, padding=7).pack(side="right")
        self.task = tk.Text(box, bd=0, highlightthickness=0, height=1, width=1, undo=True,
                            wrap="word", bg=WHITE, fg=INK, insertbackground=TEAL, spacing2=3,
                            spacing3=4, font=face(16), selectbackground="#b7eadf", selectforeground=INK)
        scroll = ttk.Scrollbar(box, command=self.task.yview)

        def show_scrollbar(first, last):
            scroll.set(first, last)
            if float(first) == 0 and float(last) == 1:
                scroll.pack_forget()
            elif not scroll.winfo_manager():
                scroll.pack(side="right", before=self.task, fill="y", pady=(10, 0), padx=(0, 4))

        self.task.configure(yscrollcommand=show_scrollbar)
        self.task.pack(fill="both", expand=True, padx=15, pady=(13, 0))
        self.placeholder = label(self.task, "描述你想完成的任务，或从下方选择模板…", color="#7c9096", size=15)
        self.placeholder.place(x=3, y=1)
        self.placeholder.bind("<Button-1>", lambda e: self.task.focus_set())
        self.task.bind("<<Modified>>", self.edited)
        self.task.bind("<FocusIn>", lambda e: self.editor_box.outline("#6eafa6"))
        self.task.bind("<FocusOut>", lambda e: self.editor_box.outline(LINE))
        self.task.bind("<Control-Return>", self.shortcut(self.launch))
        self.task.bind("<Control-s>", self.shortcut(self.save))
        self.task.bind("<Control-p>", self.shortcut(self.preview))
        self.task.bind("<Control-n>", self.shortcut(self.clear))
        self.task.bind("<Tab>", self.tab_field)
        self.template_bar = row(parent)
        self.template_bar.pack(fill="x")
        label(self.template_bar, "快捷模板", color=MUTED, size=13).pack(side="left", padx=(0, 5))
        self.samples = {}
        for name, icon in zip(TEMPLATES, ("bug", "code", "search", "test")):
            btn = Button(self.template_bar, name, lambda n=name: self.use_sample(n), icon=self.art[icon],
                         style="normal", padding=9, height=34, size=13)
            btn.pack(side="left", padx=(7, 0))
            self.samples[name] = btn
        self.mode_header = row(parent)
        self.mode_header.pack(fill="x")
        label(self.mode_header, "协作方式", size=16, bold=True).pack(side="left")
        self.mode_hint = label(self.mode_header, color=MUTED, size=13)
        self.mode_hint.pack(side="right")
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
                                   end=self.art["launch"], height=46, width=183, size=15, bold=True)
        self.start_button.pack(side="right")
        self.preview_button = Button(self.actions, "预览指令", self.preview, icon=self.art["eye"], height=46)
        self.preview_button.pack(side="left")
        Button(self.actions, "复制指令", self.copy, icon=self.art["copy"], height=46).pack(side="left", padx=10)

    def notify(self, text="", *, error=False):
        self.status.set(text or "Ctrl + Enter 启动新会话，执行任务可能消耗模型额度。")
        self.message.configure(fg=RED if error else TEAL if text else MUTED)

    def current_project(self):
        value = self.project.get().strip()
        if not value:
            raise WorkflowError("请先选择项目目录。")
        project = Path(value).expanduser().resolve()
        if not project.is_dir():
            raise WorkflowError("找不到这个项目目录，请重新选择。")
        return project

    def browse(self):
        selected = filedialog.askdirectory(parent=self.root, title="选择项目目录", mustexist=True,
                                           initialdir=str(self.last_project or Path.cwd()))
        if selected:
            self.project.set(selected)
            self.refresh_project()
            self.path_entry.xview_moveto(1)

    def project_changed(self, *_):
        if self.refresh_id:
            self.root.after_cancel(self.refresh_id)
        self.refresh_id = self.root.after(320, self.refresh_project)

    def refresh_project(self, *, keep_form=False):
        if self.refresh_id:
            self.root.after_cancel(self.refresh_id)
            self.refresh_id = None
        self.checks = []
        project = None
        try:
            project = self.current_project()
            self.checks = diagnose(project, probe_client=False)
            models = project_models(project)
            failed = [c for c in self.checks if c.level == "FAIL"]
            warnings = [c for c in self.checks if c.level == "WARN"]
            if failed and failed[0].code == "MISSING_CONFIG":
                title, hint, color = "沿用会话设置", "当前项目还没配置 Triad，仍可启动任务。", "#8cc8ff"
            elif failed or warnings:
                title, hint, color = "项目配置待检查", "打开项目设置查看具体问题。", "#ffcc83"
            else:
                title, hint, color = "项目配置检查通过", "显示项目配置，实际模型以新会话为准。", "#70ead2"
        except ERRORS:
            models = {r: "暂不可读" for r in ROLES}
            title, hint, color = "无法读取项目配置", "请检查项目目录和配置文件。", "#ffcc83"
        if self.last_project != project:
            self.settings.assignment = None
        self.last_project = project
        for role, value in models.items():
            self.model_vars[role].set(value)
        self.health.configure(text=title)
        self.health_hint.configure(text=hint)
        self.dot.configure(fg=color)
        if self.page == "settings":
            self.settings.load(project, keep_form=keep_form)
        elif self.files and self.file_project != project:
            self.notify("项目已切换，请移除原项目关联文件或切回原项目。", error=True)

    def sidebar_action(self):
        if self.page == "tasks":
            self.show("settings")
        else:
            self.show("tasks")

    def show(self, page):
        if page == self.page:
            return
        self.page = page
        for name, button in self.tabs.items():
            active = page == name
            button.set(style="tint" if active else "flat", icon=self.art[name+"_on" if active else name])
        if page == "settings":
            self.composer.pack_forget()
            self.settings.frame.pack(fill="both", expand=True)
            self.heading.configure(text="项目设置")
            self.preview_title.configure(text="模型分配预览")
            self.mode_badge.configure(text="目标设置")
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
        for card in self.cards.values():
            card.draw()
        name, _, jobs = MODES[mode]
        self.mode_badge.configure(text=name)
        for role, job in zip(ROLES, jobs):
            self.roles[role].configure(text=job)
        self.mode_hint.configure(text={"auto": "根据任务复杂度决定是否委派", "quick": "由主协调直接实现并验证",
                                      "team": "请求分工，实际委派取决于客户端", "review": "新会话启用只读沙箱"}[mode])
        self.notify("启动可能消耗额度。复制指令不会改变已有对话的权限。" if mode == "review" else "")

    def edited(self, event=None):
        if not self.task.edit_modified():
            return
        self.task.edit_modified(False)
        text = self.task.get("1.0", "end-1c")
        self.count.configure(text=f"{len(text)} 字")
        if text:
            self.placeholder.place_forget()
            if not self.clear_button.winfo_manager():
                self.clear_button.pack(side="right", before=self.count, padx=(12, 0))
        else:
            self.placeholder.place(x=3, y=1)
            self.clear_button.pack_forget()

    def clear(self):
        if (self.files or self.task.get("1.0", "end-1c").strip()) and not messagebox.askyesno(
                "清空任务", "清空当前输入和文件关联吗？已保存的草稿会保留。", parent=self.root):
            return
        self.task.delete("1.0", "end")
        self.task.edit_reset()
        self.set_files((), None)
        self.select_mode("auto")
        self.task.focus_set()

    def tab_field(self, event=None):
        fields = []
        for marker in PLACEHOLDERS:
            pos = self.task.search(marker, "1.0", stopindex="end")
            if pos:
                fields.append((pos, marker))
        if not fields:
            self.task.tk_focusNext().focus_set()
            return "break"
        fields.sort(key=lambda f: tuple(map(int, f[0].split("."))))
        pos, marker = next((f for f in fields if self.task.compare(f[0], ">=", "insert")), fields[0])
        end = f"{pos}+{len(marker)}c"
        self.task.tag_remove("sel", "1.0", "end")
        self.task.tag_add("sel", pos, end)
        self.task.mark_set("insert", end)
        self.task.see(pos)
        return "break"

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
            self.notify("输入内容替换选中部分，按 Tab 跳到下一处。")

    def set_files(self, files, project):
        self.files = files
        self.file_project = project if files else None
        if files:
            text = f"{len(files)} 个文件 · 管理"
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
        label(sheet, "关联文件", size=20, bold=True).pack(anchor="w", padx=22, pady=(20, 8))
        label(sheet, str(self.file_project), color=MUTED, size=13, wraplength=515).pack(anchor="w", padx=22)
        items = tk.Listbox(sheet, selectmode="extended", bg=BG, fg=INK, font=face(14),
                           relief="flat", height=1, highlightthickness=0, selectbackground=TEAL)
        items.pack(fill="both", expand=True, padx=22, pady=16)
        items.insert("end", *self.files)
        items.selection_set(0)

        def remove():
            self.set_files(tuple(f for i, f in enumerate(self.files) if i not in items.curselection()), self.file_project)
            sheet.destroy()
            self.notify("已更新关联文件，磁盘文件不变。")

        Button(sheet, "移除选中关联", remove, style="danger").pack(side="left", padx=22, pady=(0, 18))
        Button(sheet, "完成", sheet.destroy, style="primary").pack(side="right", padx=22, pady=(0, 18))

    def snapshot(self, project):
        if self.files and self.file_project != project:
            raise WorkflowError("关联文件来自另一项目，请先移除关联或切回原项目。")
        return Task(self.task.get("1.0", "end-1c"), self.mode.get(), self.files)

    def save(self):
        try:
            project = self.current_project()
            Drafts(project).save(self.snapshot(project))
            self.notify("已保存到本机草稿箱。草稿按项目分开，以明文保存在用户目录。")
        except ERRORS as exc:
            self.notify(str(exc), error=True)

    def drafts(self):
        try:
            store = Drafts(self.current_project())
            rows = store.entries()
        except ERRORS as exc:
            self.notify(str(exc), error=True)
            return
        sheet = dialog(self.root, "草稿箱", 700, 470)
        label(sheet, f"草稿箱  /  {store.project.name}", size=20, bold=True).pack(anchor="w", padx=24, pady=(24, 6))
        label(sheet, "仅显示此项目手动保存的本机草稿，保存在 ~/.codex-triad/drafts/。", color=MUTED,
              size=13).pack(anchor="w", padx=24, pady=(0, 16))
        if not rows:
            label(sheet, "还没有草稿。写好任务后按 Ctrl + S 保存。", color=MUTED).pack(expand=True)
            Button(sheet, "关闭", sheet.destroy).pack(pady=20)
            return
        table = ttk.Treeview(sheet, columns=("name", "mode", "time"), show="headings", height=1, selectmode="browse")
        for key, name, width in (("name", "任务描述", 310), ("mode", "协作方式", 90), ("time", "保存时间", 140)):
            table.column(key, width=width, anchor="w")
            table.heading(key, text=name, anchor="w")
        table.pack(fill="both", expand=True, padx=24)
        for i, (saved, _, task) in enumerate(rows):
            title = task.text.strip().splitlines()[0][:44] if task else "无法解析此草稿"
            table.insert("", "end", iid=str(i), values=(title, MODES[task.mode][0] if task else "—", saved[:16]))
        table.selection_set("0")

        def choose(delete=False):
            if not table.selection():
                return
            key = table.selection()[0]
            _, name, task = rows[int(key)]
            try:
                if delete:
                    if messagebox.askyesno("删除草稿", "确定从本机删除这份草稿吗？", parent=sheet):
                        store.remove(name)
                        table.delete(key)
                        if table.get_children():
                            table.selection_set(table.get_children()[0])
                        else:
                            sheet.destroy()
                    return
                if task is None:
                    raise WorkflowError("无法打开损坏的草稿。")
                if self.current_project() != store.project:
                    raise WorkflowError("当前项目已切换，请重新打开草稿箱。")
                try:
                    task = store.restore(task)
                except ERRORS:
                    if not messagebox.askyesno("文件已失效", "无法验证关联文件。只恢复文字和协作方式吗？", parent=sheet):
                        return
                    task = Task(task.text, task.mode)
                if (self.files or self.task.get("1.0", "end-1c").strip()) and not messagebox.askyesno(
                        "恢复草稿", "用草稿替换当前任务和关联文件吗？", parent=sheet):
                    return
                sheet.destroy()
                self.show("tasks")
                self.task.delete("1.0", "end")
                self.task.insert("1.0", task.text)
                self.task.edit_reset()
                self.set_files(task.files, store.project)
                self.select_mode(task.mode)
                self.task.focus_set()
                self.notify("已恢复草稿，请确认内容后再启动。")
            except ERRORS as exc:
                messagebox.showerror("草稿箱", str(exc), parent=sheet)

        buttons = row(sheet)
        buttons.pack(fill="x", padx=24, pady=18)
        Button(buttons, "删除草稿", lambda: choose(True), style="danger").pack(side="left")
        Button(buttons, "恢复草稿", choose, style="primary").pack(side="right")
        Button(buttons, "取消", sheet.destroy).pack(side="right", padx=10)
        table.bind("<Double-1>", lambda e: choose() if table.identify_row(e.y) else None)

    def prompt(self):
        project = self.current_project()
        return self.snapshot(project).prompt(project)

    def copy(self, prompt=None):
        try:
            prompt = prompt or self.prompt()
            self.root.clipboard_clear()
            self.root.clipboard_append(prompt)
            self.notify("指令已复制，粘贴到 Codex 对话即可。已有对话的权限保持不变。")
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
        label(sheet, "预览指令", size=21, bold=True).pack(anchor="w", padx=22, pady=(20, 8))
        label(sheet, f"{MODES[self.mode.get()][0]}    /    {len(self.files)} 个关联文件    /    {len(prompt)} 字",
              color=MUTED).pack(anchor="w", padx=22, pady=(0, 16))
        tools = row(sheet)
        tools.pack(side="bottom", fill="x", padx=22, pady=15)
        Button(tools, "复制指令", lambda: self.copy(prompt) and sheet.destroy(), style="primary").pack(side="right")
        Button(tools, "继续编辑", sheet.destroy).pack(side="right", padx=10)
        reader(sheet, prompt)

    def launch(self):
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
        self.notify("已打开 Codex 窗口，请在那里查看进度并继续对话。")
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
    TaskWindow(root, project or Path.cwd())
    root.mainloop()


if __name__ == "__main__":
    main()
