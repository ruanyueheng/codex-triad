"""Project-local draft browser. Searching and previewing use only saved metadata and text."""
import tkinter as tk
from tkinter import font, messagebox, ttk

from .git_status import SCOPE_LABELS
from .gui_widgets import Button, Panel, dialog, face, label, line, reader, row
from .storage import InstallationError
from .workbench import Task
from .workflow import WorkflowError

ERRORS = (ValueError, OSError, InstallationError, RuntimeError)


class DraftWindow:
    def __init__(self, app, store, entries, modes):
        self.app, self.store, self.modes = app, store, modes
        self.items = {key: (saved, task) for saved, key, task in entries}
        self.p = app.palette
        size = (900, 564) if entries else (600, 380)
        self.win = dialog(app.root, "草稿箱", *size)
        head = row(self.win)
        head.pack(fill="x", padx=22, pady=(18, 15))
        label(head, image=app.art["drafts"]).pack(side="left", padx=(0, 9))
        label(head, "草稿箱", size=21, bold=True).pack(side="left")
        self.count = label(head, size=13, color=self.p.muted)
        self.count.pack(side="right")
        name = store.project.name or str(store.project)
        label(head, name, size=14, color=self.p.muted).pack(side="left", padx=14)
        line(self.win)
        if not entries:
            self.win.minsize(490, 315)
            empty = row(self.win)
            empty.pack(expand=True)
            label(empty, image=app.art["auto"]).pack()
            label(empty, "当前项目还没有草稿", size=18, bold=True).pack(pady=(14, 7))
            label(empty, "写好任务后按 Ctrl + S，草稿只保存在本机。", color=self.p.muted).pack()
            Button(empty, "关闭", self.win.destroy, height=36, width=90).pack(pady=(20, 0))
            return

        self.win.minsize(760, 440)
        actions = row(self.win)
        actions.pack(side="bottom", fill="x", padx=22, pady=16)
        self.clear = Button(actions, "删除此项目全部草稿", self.clear_project, style="flat", size=12, padding=10)
        self.clear.pack(side="left")
        self.delete = Button(actions, "删除选中草稿", self.delete_one, style="danger", size=12, padding=11)
        self.delete.pack(side="left", padx=8)
        self.restore = Button(actions, "恢复草稿", self.open, style="primary", bold=True, width=108)
        self.restore.pack(side="right")
        self.template = Button(actions, "转为模板", lambda: self.open(as_template=True), style="tint")
        self.template.pack(side="right", padx=10)
        Button(actions, "取消", self.win.destroy).pack(side="right")
        line(self.win, side="bottom")
        body = row(self.win)
        body.pack(fill="both", expand=True, padx=22, pady=16)
        left = row(body, width=322)
        left.pack(side="left", fill="y", padx=(0, 18))
        left.pack_propagate(False)
        search = Panel(left, height=38, width=1, radius=10)
        search.pack(fill="x", pady=(0, 10))
        label(search.inner, image=app.art["search"]).pack(side="left", padx=(8, 6))
        self.query = tk.StringVar(self.win)
        self.reset = Button(search.inner, "清空", lambda: self.query.set(""), style="link", height=30,
                            padding=7, size=12)
        self.search = tk.Entry(search.inner, textvariable=self.query, bg=self.p.surface, fg=self.p.ink,
                               insertbackground=self.p.accent, font=face(14), width=1, bd=0, highlightthickness=0)
        self.search.pack(side="left", fill="both", expand=True)
        hint = label(self.search, "搜索任务、模式或路径", size=13, color=self.p.muted)
        hint.bind("<Button-1>", lambda e: self.search.focus_set())

        def search_style(*_):
            focused = self.search.focus_get() == self.search
            search.outline(self.p.focus if focused else self.p.line)
            if self.query.get():
                hint.place_forget()
                self.reset.pack(side="right", padx=(0, 3))
            else:
                self.reset.pack_forget()
                hint.place(x=4, rely=.5, anchor="w")

        self.search.bind("<FocusIn>", search_style)
        self.search.bind("<FocusOut>", search_style)
        self.query.trace_add("write", search_style)
        search_style()
        self.win.bind("<Control-f>", self.focus_search)
        self.win.bind("<Escape>", self.escape)
        self.search.bind("<Down>", self.focus_list)
        self.search.bind("<Return>", self.focus_list)

        self.title_font = font.Font(root=self.win, font=face(13))
        style = ttk.Style(self.win)
        style.configure("Drafts.Treeview", rowheight=55, font=self.title_font, borderwidth=0, indent=0,
                        background=self.p.surface, fieldbackground=self.p.surface, foreground=self.p.ink)
        self.table = ttk.Treeview(left, show="tree", height=1, style="Drafts.Treeview", selectmode="browse")
        self.table.column("#0", width=1, stretch=True)
        scroll = ttk.Scrollbar(left, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.preview)
        self.table.bind("<Double-1>", lambda e: self.open() if self.table.identify_row(e.y) else None)
        self.table.bind("<Return>", lambda e: self.open())
        self.table.bind("<Delete>", lambda e: self.delete_one())
        self.populate()

        detail = row(body)
        detail.pack(fill="both", expand=True)
        header = row(detail, self.p.tint, height=38)
        header.pack(fill="x")
        header.pack_propagate(False)
        self.mode = label(header, size=14, bold=True, color=self.p.accent)
        self.mode.pack(side="left", padx=14)
        self.time = label(header, size=12, color=self.p.muted)
        self.time.pack(side="right", padx=14)
        self.summary = label(detail, size=12, color=self.p.muted)
        self.summary.pack(side="bottom", fill="x", pady=(11, 0))
        self.text = reader(detail, "")
        self.text.configure(font=face(15), spacing3=5, spacing2=3, wrap="char")
        self.text.tag_configure("section", foreground=self.p.accent, font=face(13, True), spacing1=15)
        self.text.tag_configure("path", foreground=self.p.muted, font=face(13))
        self.query.trace_add("write", self.filter)
        self.filter()
        self.table.focus_set()

    def focus_search(self, event):
        self.search.focus_set()
        self.search.select_range(0, "end")
        return "break"

    def focus_list(self, event):
        self.table.focus_set()
        return "break"

    def escape(self, event):
        if self.query.get():
            self.query.set("")
        else:
            self.win.destroy()
        return "break"

    def selected(self):
        keys = self.table.selection()
        return keys[0] if keys else None

    def populate(self):
        # Build rows once. Filtering can reuse their icons, labels and original order.
        self.search_text = {}
        widths = {}
        for key, (saved, task) in self.items.items():
            title = "无法解析此草稿"
            if task:
                title = task.text.strip().split("\n", 1)[0].expandtabs(4)
                self.search_text[key] = "\n".join((task.text, self.modes[task.mode][0], task.mode,
                                                  *task.files, *(c.display for c in task.git_changes))).casefold()
            else:
                self.search_text[key] = title
            width = 0
            for i, char in enumerate(title):
                if char not in widths:
                    widths[char] = self.title_font.measure(char)
                width += widths[char]
                if width > 216:
                    title = title[:i] + "…"
                    break
            icon = self.app.art[task.mode if task else "info"]
            caption = "  " + title
            if task:
                caption += f"\n  {self.modes[task.mode][0]}   ·   {saved[5:16]}"
            self.table.insert("", "end", iid=key, text=caption, image=icon)

    def filter(self, *_):
        previous = self.selected()
        term = self.query.get().strip().casefold()
        visible = [key for key, text in self.search_text.items() if term in text]
        self.table.set_children("", *visible)
        if visible:
            key = previous if previous in visible else visible[0]
            self.table.selection_set(key)
            self.table.focus(key)
            self.table.see(key)
        elif previous:
            self.table.selection_remove(previous)
            self.table.focus("")
        self.clear.set(enabled=not term)
        self.count.configure(text=f"找到 {len(visible)} / {len(self.items)} 份" if term else f"本机保存  ·  {len(visible)} 份")
        self.preview()

    def preview(self, event=None):
        key = self.selected()
        saved, task = self.items.get(key, ("", None))
        self.restore.set(enabled=task is not None)
        self.template.set(enabled=task is not None)
        self.delete.set(enabled=key is not None)
        self.time.configure(text=saved[:19])
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        if not task:
            self.mode.configure(text="无法解析此草稿" if key else "没有匹配的草稿")
            self.text.insert("end", "草稿格式有误。可以删除这一份，其他草稿不受影响。" if key else "请换个关键词，或按 Esc 清空搜索。")
            self.summary.configure(text="")
        else:
            self.mode.configure(text=self.modes[task.mode][0])
            self.text.insert("end", task.text)
            if task.files:
                self.text.insert("end", "\n关联文件\n", "section")
                self.text.insert("end", "\n".join(task.files), "path")
            if task.git_changes:
                self.text.insert("end", "\nGit 改动  ·  " + SCOPE_LABELS[task.git_scope] + "\n", "section")
                self.text.insert("end", "\n".join(c.display for c in task.git_changes), "path")
            self.summary.configure(text=f"{len(task.text)} 字    ·    {len(task.files)} 个关联文件    ·    {len(task.git_changes)} 项 Git 改动")
        self.text.yview_moveto(0)
        self.text.configure(state="disabled")

    def open(self, *, as_template=False):
        key = self.selected()
        if not key:
            return
        _, task = self.items[key]
        if not task:
            return
        try:
            if self.app.current_project() != self.store.project:
                raise WorkflowError("当前项目已切换，请重新打开草稿箱。")
            if as_template:
                self.win.destroy()
                self.app.templates(task)
                return
            try:
                restored = self.store.restore(task)
            except ERRORS:
                if not messagebox.askyesno("关联内容已失效", "无法验证关联文件或 Git 改动范围。只恢复文字和协作方式吗？",
                                          default="no", parent=self.win):
                    return
                restored = Task(task.text, task.mode)
            has_task = self.app.files or self.app.git_changes or self.app.task.get("1.0", "end-1c").strip()
            if has_task and not messagebox.askyesno(
                    "恢复草稿", "用草稿替换当前任务、文件关联和 Git 审查范围吗？", default="no", parent=self.win):
                return
            self.win.destroy()
            self.app.restore_draft(restored, (self.store.project, task, key))
        except ERRORS as exc:
            messagebox.showerror("草稿箱", str(exc), parent=self.app.root)

    def delete_one(self):
        key = self.selected()
        if key and messagebox.askyesno("删除草稿", "确定从本机删除这份草稿吗？", default="no", parent=self.win):
            self.remove([key])

    def clear_project(self):
        if self.query.get().strip():
            return
        if messagebox.askyesno("删除此项目草稿", f"确定永久删除此项目的全部 {len(self.items)} 份本机草稿吗？此操作不可撤销。",
                               default="no", parent=self.win):
            # Never include files saved by another instance after the user saw the count.
            self.remove(list(self.items))

    def remove(self, keys):
        count = 0
        try:
            for key in keys:
                self.store.remove(key)
                del self.items[key]
                del self.search_text[key]
                self.table.delete(key)
                count += 1
                saved = self.app.saved_draft
                if saved and saved[0] == self.store.project and saved[2] == key:
                    self.app.saved_draft = None
                    self.app.update_draft_state()
        except ERRORS as exc:
            messagebox.showerror("草稿箱", str(exc), parent=self.win)
        if self.items:
            self.filter()
        else:
            self.win.destroy()
        if count:
            self.app.notify(f"已删除此项目的 {count} 份本机草稿。")
