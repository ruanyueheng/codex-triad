"""Local template library, editor and live fill preview for the Tk workbench."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .gui_theme import colors
from .gui_widgets import Button, dialog, face, label, line, row
from .storage import InstallationError
from .task_templates import EXAMPLES, TaskTemplate, TemplateLibrary, draft_template
from .workbench import PLACEHOLDERS
from .workflow import WorkflowError

ERRORS = (ValueError, OSError, RuntimeError, InstallationError)


def _text(parent, **kw):
    p = colors(parent)
    body = row(parent, p.bg)
    body.pack(fill="both", expand=True)
    text = tk.Text(body, font=face(14), bd=0, highlightthickness=0, insertbackground=p.accent,
                   fg=p.ink, bg=p.bg, selectbackground=p.select, selectforeground=p.ink, wrap="word", width=1, height=1, padx=14, pady=10,
                   spacing3=4, **kw)
    bar = ttk.Scrollbar(body, command=text.yview)
    bar.pack(side="right", fill="y")
    text.configure(yscrollcommand=bar.set)
    text.pack(fill="both", expand=True)
    return text


class TemplateWindow:
    def __init__(self, app, modes, draft=None, *, store=None):
        self.app = app
        self.palette = colors(app.root)
        self.names = {key: mode[0] for key, mode in modes.items()}
        self.store = store if store is not None else TemplateLibrary()
        self.win = dialog(app.root, "模板库", 860, 590)
        self.win.minsize(750, 520)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Escape>", self.close)
        self.editing = False
        self.current = None
        # Window-local values only. A saved copy and its preset can have identical definitions.
        self.fills = {}
        self.inputs = {}
        self.win.bind("<Destroy>", self.forget_fills)
        self.page = row(self.win)
        self.page.pack(fill="both", expand=True)
        if draft is not None:
            self.edit(draft_template(draft.mode, draft.text), original=draft.text)
        else:
            self.library()

    @property
    def template_id(self):
        if self.current:
            key, template = self.current
            return key or template

    def forget_fills(self, event):
        if event.widget == self.win:
            self.fills.clear()
            self.inputs.clear()

    def close(self, event=None):
        if self.discard(closing=True):
            self.win.destroy()
        return "break"

    def discard(self, *, closing=False):
        warnings = []
        if self.editing and self.form_values() != self.initial:
            warnings.append("模板修改尚未保存。")
        if closing and self.fills:
            warnings.append(f"{len(self.fills)} 份模板的填写内容还未填入任务，关闭后会清空。")
        return not warnings or messagebox.askyesno(
            "放弃修改", "\n".join(warnings) + "\n\n确定放弃吗？", default="no", parent=self.win)

    def reset(self, title, hint):
        for child in self.page.winfo_children():
            child.destroy()
        header = row(self.page)
        header.pack(fill="x", padx=24, pady=(18, 14))
        label(header, image=self.app.art["tasks_on"]).pack(side="left", padx=(0, 9))
        label(header, title, size=21, bold=True).pack(side="left")
        label(header, hint, size=12, color=self.palette.muted).pack(side="left", padx=14)
        line(self.page)
        self.hint = label(self.page, color=self.palette.muted, size=12, wraplength=690, justify="left")
        self.hint.pack(side="bottom", fill="x", padx=24, pady=(2, 14))
        self.actions = row(self.page)
        self.actions.pack(side="bottom", fill="x", padx=24, pady=(12, 8))
        self.body = row(self.page)
        self.body.pack(fill="both", expand=True, padx=24, pady=(17, 0))
        return header

    def error(self, exc):
        self.hint.configure(text=str(exc)[:200], fg=self.palette.red)

    def library(self, select=None):
        self.editing = False
        head = self.reset("模板库", "本机共享 · 适用于所有项目")
        Button(head, "新建模板", self.create, style="primary", height=35, size=13).pack(side="right")
        Button(head, "导入", self.import_template, height=35, size=13).pack(side="right", padx=8)
        sidebar = row(self.body, width=194)
        sidebar.pack(side="left", fill="y", padx=(0, 22))
        sidebar.pack_propagate(False)
        self.detail = row(self.body)
        self.detail.pack(fill="both", expand=True)
        label(sidebar, "内置示例", color=self.palette.muted, size=13).pack(anchor="w", pady=(0, 5))
        self.presets = []
        for template in EXAMPLES:
            button = Button(sidebar, template.name, lambda t=template: self.display(None, t),
                            height=35, style="flat", size=14)
            button.pack(fill="x", pady=2)
            self.presets.append((button, template))
        line(sidebar, pady=13)
        try:
            self.saved = self.store.entries()
            error = None
        except ERRORS as exc:
            error = exc
            self.saved = []
        label(sidebar, f"我的模板  ·  {len(self.saved)}", color=self.palette.muted, size=13).pack(anchor="w", pady=(0, 8))
        if self.saved:
            items = row(sidebar)
            items.pack(fill="both", expand=True)
            self.mine = tk.Listbox(items, bg=self.palette.surface, fg=self.palette.ink, font=face(14), exportselection=False,
                                   relief="flat", bd=0, highlightthickness=0, activestyle="dotbox",
                                   selectbackground=self.palette.tint, selectforeground=self.palette.accent, height=1, width=1)
            scrollbar = ttk.Scrollbar(items, command=self.mine.yview)
            scrollbar.pack(side="right", fill="y")
            self.mine.configure(yscrollcommand=scrollbar.set)
            self.mine.pack(fill="both", expand=True)
            for key, item in self.saved:
                self.mine.insert("end", item.name if item else "无法解析 · " + key[:8])
            self.mine.bind("<<ListboxSelect>>", self.choose)
        else:
            label(sidebar, "保存后会显示在这里", color=self.palette.muted, size=13).pack(anchor="w")
        Button(sidebar, "从当前任务创建", self.from_task, icon=self.app.art["file"],
               height=37, size=13).pack(side="bottom", fill="x", pady=(10, 0))
        self.current = None
        for i, (key, template) in enumerate(self.saved):
            if key == select:
                self.mine.selection_set(i)
                self.mine.see(i)
                self.display(key, template)
                break
        else:
            self.display(None, select if select in EXAMPLES else EXAMPLES[0])
        if error:
            self.error(error)

    def choose(self, event):
        selected = self.mine.curselection()
        if selected:
            self.display(*self.saved[selected[0]])

    def display(self, key, template):
        if (key, template) == self.current:
            return
        self.current = key, template
        self.inputs = {}
        for section in (self.detail, self.actions):
            for child in section.winfo_children():
                child.destroy()
        if self.saved and not key:
            self.mine.selection_clear(0, "end")
        for button, example in self.presets:
            button.set(style="tint" if not key and example == template else "flat")
        if key:
            Button(self.actions, "删除模板", self.remove, style="danger", height=37, size=13).pack(side="left", padx=(0, 8))
        if not template:
            self.error("这份本机模板的格式有误，无法使用。其他模板不受影响。")
            return
        Button(self.actions, "编辑模板" if key else "编辑副本", lambda: self.edit(template, key),
               size=13, height=37).pack(side="left")
        Button(self.actions, "导出模板", self.export, size=13, height=37).pack(side="left", padx=8)
        Button(self.actions, "填入任务", self.apply, style="primary", bold=True, height=38).pack(side="right")
        Button(self.actions, "关闭", self.close, size=13, height=37).pack(side="right", padx=8)
        heading = row(self.detail)
        heading.pack(fill="x", pady=(1, 10))
        label(heading, self.names[template.mode], size=13, color=self.palette.accent, bold=True).pack(side="right", padx=(10, 0))
        label(heading, template.name, size=17, bold=True, wraplength=370, justify="left").pack(side="left")
        remembered = self.fills.get(self.template_id, {})
        fields = template.fields
        if fields:
            # A scrollable two-column form also works with the maximum of twelve fields.
            area = row(self.detail)
            area.pack(fill="x", pady=(0, 10))
            canvas = tk.Canvas(area, bg=self.palette.surface, bd=0, highlightthickness=0, height=min(2, (len(fields)+1)//2)*66)
            if len(fields) > 4:
                bar = ttk.Scrollbar(area, command=canvas.yview)
                bar.pack(side="right", fill="y")
                canvas.configure(yscrollcommand=bar.set)
            canvas.pack(fill="x", expand=True)
            grid = row(canvas)
            container = canvas.create_window(0, 0, anchor="nw", window=grid)
            canvas.bind("<Configure>", lambda e: canvas.itemconfigure(container, width=e.width))
            grid.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
            grid.columnconfigure((0, 1), weight=1, uniform="fields")

            def reveal(event):
                cell = event.widget.master
                y = cell.winfo_y()
                if y < canvas.canvasy(0) or y + cell.winfo_height() > canvas.canvasy(canvas.winfo_height()):
                    canvas.yview_moveto(y / max(1, grid.winfo_height()))

            for i, field in enumerate(fields):
                cell = row(grid, height=66)
                cell.grid(row=i//2, column=i%2, sticky="ew", padx=(0, 6) if not i%2 else (6, 0))
                cell.pack_propagate(False)
                label(cell, field, size=13, color=self.palette.muted).pack(anchor="w")
                value = tk.StringVar(self.win, value=remembered.get(field, ""))
                self.inputs[field] = value
                box = ttk.Entry(cell, textvariable=value, font=face(14), width=1)
                box.pack(fill="x", pady=(4, 8), ipady=4)
                box.bind("<FocusIn>", reveal)
                value.trace_add("write", self.update_preview)
                if not i:
                    box.focus_set()
        top = row(self.detail, self.palette.tint)
        top.pack(fill="x")
        label(top, "任务预览", size=13, bold=True, color=self.palette.accent).pack(side="left", padx=13, pady=9)
        self.count = label(top, size=12, color=self.palette.muted)
        self.count.pack(side="right", padx=13)
        self.preview = _text(self.detail)
        self.preview.tag_configure("field", foreground=self.palette.accent, background=self.palette.tint, font=face(14, True))
        self.update_preview()

    def update_preview(self, *_):
        template = self.current[1]
        values = {k: v.get() for k, v in self.inputs.items() if v.get().strip()}
        if values:
            self.fills[self.template_id] = values
        else:
            self.fills.pop(self.template_id, None)
        self.count.configure(text=f"已填 {len(values)}/{len(self.inputs)}   ·   {len(template.checks)} 条验收标准")
        try:
            rendered = template.render(values, preview=True)
        except ERRORS as exc:
            self.error(exc)
            return
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("end", rendered)
        for field in self.inputs.keys() - values.keys():
            token = "{{" + field + "}}"
            pos = self.preview.search(token, "1.0")
            while pos:
                end = f"{pos}+{len(token)}c"
                self.preview.tag_add("field", pos, end)
                pos = self.preview.search(token, end, stopindex="end")
        self.preview.configure(state="disabled")
        others = len(self.fills) - int(bool(values))
        note = f"另有 {others} 份模板已填写。" if others else ""
        self.hint.configure(text=note + "填写内容仅在本窗口保留，不随模板保存或导出。", fg=self.palette.muted)

    def apply(self):
        template = self.current[1]
        try:
            text = template.render({k: v.get() for k, v in self.inputs.items()})
            app = self.app
            if app.git_changes and template.mode != "review":
                raise WorkflowError("当前已选择 Git 改动。请使用只读模板，或先在工作台清除 Git 范围。")
            warnings = []
            if app.task.get("1.0", "end-1c").strip():
                warnings.append("将替换当前任务文字和协作方式，保留文件和 Git 选择。")
            if self.fills.keys() - {self.template_id}:
                warnings.append("关闭模板库后，其他模板的填写内容会清空。")
            if warnings and not messagebox.askyesno(
                    "填入任务", "\n".join(warnings) + "\n\n确定填入当前预览内容吗？", default="no", parent=self.win):
                return
            self.win.destroy()
            app.show("tasks")
            app.task.delete("1.0", "end")
            app.task.insert("1.0", text)
            app.task.edit_reset()
            app.select_mode(template.mode)
            app.task.focus_set()
            app.notify("已填入任务。请核对内容和协作方式，再预览或启动。")
        except ERRORS as exc:
            self.error(exc)

    def remove(self):
        key, template = self.current
        name = template.name if template else "损坏的模板"
        note = "本次填写内容也会清空。" if key in self.fills else ""
        if messagebox.askyesno("删除模板", f"确定从本机模板库删除“{name}”吗？{note}已保存的草稿会保留。",
                               default="no", parent=self.win):
            try:
                self.store.remove(key)
                self.fills.pop(key, None)
                self.library()
            except ERRORS as exc:
                self.error(exc)

    def export(self):
        template = self.current[1]
        if not messagebox.askyesno("确认导出", f"将导出“{template.name}”的名称、模式、正文和验收标准。"
                                   "请确认模板中没有私密内容。填写值、文件关联和 Git 选择不会导出。", parent=self.win):
            return
        name = filedialog.asksaveasfilename(parent=self.win, title="导出模板为新文件", initialfile="triad-template.json",
                                           defaultextension=".json", filetypes=[("Triad 模板", "*.json")])
        if name:
            try:
                template.export(Path(name))
                self.hint.configure(text="已导出模板。可在另一台设备的模板库中导入。", fg=self.palette.accent)
            except ERRORS as exc:
                self.error(exc)

    def import_template(self):
        name = filedialog.askopenfilename(parent=self.win, title="导入模板", filetypes=[("Triad 模板", "*.json")])
        if name:
            try:
                self.edit(TaskTemplate.read(Path(name)), imported=True)
            except ERRORS as exc:
                self.error(exc)

    def create(self):
        self.edit(draft_template(self.app.mode.get(), ""))

    def from_task(self):
        source = self.app.task.get("1.0", "end-1c")
        if not source.strip():
            self.error("工作台里还没有任务。可以新建模板，或编辑内置示例的副本。")
            return
        self.edit(draft_template(self.app.mode.get(), source), original=source)

    def edit(self, template, key=None, *, original=None, imported=False):
        self.editing = True
        title = "检查导入内容" if imported else "编辑模板" if key else "新建模板"
        head = self.reset(title, "仅保存在本机，所有项目可用")
        if original:
            Button(head, "带入原文", lambda: self.include_text(original), size=13, height=34).pack(side="right")
        form = self.body
        top = row(form)
        top.pack(fill="x")
        label(top, "名称", size=13, color=self.palette.muted).pack(side="left")
        self.name = ttk.Entry(top, font=face(14), width=1)
        self.name.pack(side="left", fill="x", expand=True, padx=(10, 24), ipady=4)
        self.name.insert(0, template.name)
        label(top, "协作方式", size=13, color=self.palette.muted).pack(side="left")
        self.mode = ttk.Combobox(top, values=tuple(self.names.values()), state="readonly", width=12,
                                 style="Triad.TCombobox", font=face(14))
        self.mode.current(list(self.names).index(template.mode))
        self.mode.pack(side="left", padx=(10, 0))
        label(form, "任务正文    ·    用 {{字段名}} 标记填写项，同名项只需填写一次", size=13, color=self.palette.muted).pack(
            anchor="w", pady=(16, 6))
        self.body_text = _text(form, undo=True)
        self.body_text.insert("1.0", template.body)
        label(form, "验收标准    ·    每行一条，也可以使用填写项", size=13, color=self.palette.muted).pack(anchor="w", pady=(12, 6))
        self.checks = _text(form, undo=True)
        self.checks.insert("1.0", "\n".join(template.checks))
        self.hint.configure(text=("导入后请核对模板内容。保存不会执行任务。" if imported else
                                  "默认不带原文和关联路径。请将可变内容替换为填写项。" if original else
                                  "模板按明文保存在 ~/.codex-triad/templates/，请勿填写密钥。"))
        Button(self.actions, "返回模板库", self.back, height=38).pack(side="left")
        Button(self.actions, "保存模板", lambda: self.save(key), style="primary", height=38, bold=True).pack(side="right")
        self.name.focus_set()
        self.name.selection_range(0, "end")
        self.initial = self.form_values()

    def form_values(self):
        return (self.name.get(), tuple(self.names)[self.mode.current()], self.body_text.get("1.0", "end-1c"),
                self.checks.get("1.0", "end-1c"))

    def include_text(self, source):
        if messagebox.askyesno("带入原文", "将用原任务文字替换模板正文。保存和导出前，请移除私密内容和项目路径。", parent=self.win):
            for token in PLACEHOLDERS:
                source = source.replace(token, "{{" + token[1:-1] + "}}")
            self.body_text.delete("1.0", "end")
            self.body_text.insert("1.0", source)
            self.hint.configure(text="已带入原文。请核对正文中的路径、密钥和其他私密内容。", fg=self.palette.red)

    def back(self):
        if self.discard():
            self.library(self.template_id)

    def save(self, key):
        try:
            name, mode, body, checks = self.form_values()
            template = TaskTemplate(name.strip(), mode, body.strip(), tuple(c.strip() for c in checks.splitlines() if c.strip()))
            lost = self.fills.get(key, {}).keys() - set(template.fields)
            if lost and not messagebox.askyesno(
                    "填写项有变化", f"保存将清空 {len(lost)} 个已删除或改名的填写项。继续保存吗？",
                    default="no", parent=self.win):
                return
            # Only rebuild the form (and drop removed fields) after the write succeeds.
            saved_key = self.store.save(template, key)
            self.library(saved_key)
            self.hint.configure(text="已保存到本机模板库。填写内容后可预览任务。", fg=self.palette.accent)
        except ERRORS as exc:
            self.error(exc)
