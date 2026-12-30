"""Project-scoped model editing and local diagnostics in the workbench."""
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import messagebox, ttk

from .gui_widgets import Button, Panel, dialog, face, label, line, reader, row
from .models import ROLE_FAMILIES, discover_models, latest_model
from .storage import InstallationError
from .templates import EFFORTS
from .workbench import Assignment, ROLES

ERRORS = (ValueError, OSError, InstallationError, RuntimeError)
ROLE_HINTS = {
    "main": "规划步骤、整合结果并验证交付。",
    "worker": "并行调查代码、资料和可行方案。",
    "advisor": "独立审查重要改动，指出风险和遗漏。",
}
ADVICE = {
    "MISSING_CONFIG": "首次使用可以直接启动任务。需要固定团队时，请填写三个模型后预览差异。",
    "BAD_CONFIG": "请按下方位置修正 .codex/config.toml 的格式，再重新读取项目。",
    "NO_MANIFEST": "未找到 Triad 安装记录。请先核对项目已有的角色和配置。",
    "MISSING_AGENT": "缺少角色文件。重新预览配置，检查是否补齐所列文件。",
    "MISSING_POLICY": "请检查 AGENTS.md 中的 Triad 规则，预览配置可查看拟添加的内容。",
    "MODIFIED_AGENT": "角色文件有本地修改，请先检查差异并手动合并。",
    "MODIFIED_POLICY": "AGENTS.md 中的 Triad 规则已被编辑，请手动核对。",
    "MAIN_MISMATCH": "现有主模型或推理强度与目标不同。请核对 config.toml 中保留的值。",
    "DEFAULT_MODEL": "项目默认工作者设置与目标不同，请检查 [agents] 中的现有值。",
    "AGENTS_DISABLED": "请检查项目中 [agents] 和 [features] 是否允许多代理协作。",
    "UNSAFE_PROJECT": "项目路径或上次写入状态异常，请先阅读下方原因。",
}


class SettingsPage:
    def __init__(self, app):
        self.app = app
        self.frame = row(app.left)
        self.models, self.efforts, self.catalog = {}, {}, {}
        self.assignment = None
        self.pending = None
        title = row(self.frame)
        title.pack(fill="x", pady=(13, 8))
        label(title, "团队模型", size=18, bold=True).pack(side="left")
        self.pending_label = label(title, size=12, bold=True, color=self.palette.amber)
        self.pending_label.pack(side="left", padx=(12, 0))
        self.lookup = Button(title, "读取模型列表", self.fetch, icon=app.art["search"], height=35, size=13, width=143)
        self.lookup.pack(side="right")
        note = "可能联网，不发起生成" if app.has_cli else "未找到 CLI，可手动填写"
        label(title, note, color=self.palette.muted, size=12).pack(side="right", padx=11)
        form = Panel(self.frame, height=241, width=1, radius=13)
        form.pack(fill="both", expand=True)
        box = form.inner
        head = row(box)
        head.pack(fill="x", padx=17, pady=(10, 3))
        label(head, "职责", color=self.palette.muted, size=13, width=13).pack(side="left")
        label(head, "模型 ID  ·  可手动输入", color=self.palette.muted, size=13).pack(side="left")
        label(head, "推理强度", color=self.palette.muted, size=13, width=13).pack(side="right")
        self.variables, self.notes, self.revert = {}, {}, {}
        for index, (role, name) in enumerate(ROLES.items()):
            if index:
                line(box, padx=17)
            group = row(box)
            group.pack(fill="x", padx=17, expand=True)
            lane = row(group)
            lane.pack(fill="x")
            label(lane, image=app.art[role]).pack(side="left", padx=(0, 8))
            label(lane, name, size=14, bold=True, width=6).pack(side="left")
            model_id, effort = tk.StringVar(lane), tk.StringVar(lane)
            self.variables[role] = model_id, effort
            choice = ttk.Combobox(lane, textvariable=effort, font=face(14), width=10, state="readonly",
                                  values=EFFORTS, style="Triad.TCombobox")
            choice.pack(side="right")
            model = ttk.Combobox(lane, textvariable=model_id, font=face(14), style="Triad.TCombobox", width=8)
            model.pack(side="left", fill="x", expand=True, padx=(0, 13))
            model.bind("<<ComboboxSelected>>", lambda e, r=role: self.adjust(r, reset=True))
            model.bind("<FocusOut>", lambda e, r=role: self.adjust(r))
            self.models[role], self.efforts[role] = model, choice
            detail = row(group, height=24)
            detail.pack(fill="x", padx=(102, 0))
            detail.pack_propagate(False)
            self.revert[role] = Button(detail, "还原此项", lambda r=role: self.restore(r),
                                       style="link", size=12, padding=5, height=24)
            self.notes[role] = label(detail, size=12, width=1, color=self.palette.muted)
            self.notes[role].pack(side="left", fill="x", expand=True)
            for variable in self.variables[role]:
                variable.trace_add("write", lambda *_, r=role: self.reflect(r))
        line(box, padx=17, pady=(5, 0))
        limit = row(box)
        limit.pack(fill="x", padx=17, pady=10)
        label(limit, "并发上限", size=14, bold=True, width=11).pack(side="left")
        self.limit_value = tk.StringVar(limit)
        self.limit = ttk.Spinbox(limit, from_=1, to=16, width=6, font=face(14), textvariable=self.limit_value)
        self.limit.pack(side="left")
        self.notes["limit"] = label(limit, size=12, color=self.palette.muted)
        self.notes["limit"].pack(side="left", padx=14)
        self.revert["limit"] = Button(limit, "还原此项", lambda: self.restore("limit"), style="link",
                                      size=12, padding=5, height=24)
        self.limit_value.trace_add("write", lambda *_: self.show_changes())
        info = row(self.frame)
        info.pack(fill="x", pady=(16, 0))
        label(info, "项目配置检查", size=17, bold=True).pack(side="left")
        self.details_button = Button(info, "查看详情", self.details, height=34, size=13, padding=12)
        self.details_button.pack(side="right")
        self.summary = label(info, size=13, color=self.palette.muted)
        self.summary.pack(side="left", padx=15)
        buttons = row(self.frame)
        buttons.pack(side="bottom", fill="x", pady=(12, 0))
        self.preview_button = Button(buttons, "预览配置差异", self.preview, style="primary", height=44,
                                     width=160, bold=True)
        self.preview_button.pack(side="right")
        Button(buttons, "重新读取项目", self.reload, height=44).pack(side="left")

    @property
    def palette(self):
        return self.app.root.palette

    def changes(self):
        saved = self.assignment
        if saved is None:
            return {}
        edits = {}
        for role, (model, effort) in self.variables.items():
            if model.get().strip() != saved.models[role] or effort.get() != saved.efforts[role]:
                edits[role] = f"原值  {saved.models[role] or '未指定'}  ·  {saved.efforts[role]}"
        if self.limit_value.get() != str(saved.limit):
            edits["limit"] = f"原值  {saved.limit}"
        return edits

    def changed(self):
        return bool(self.changes())

    def show_changes(self):
        changes = self.changes()
        self.pending_label.configure(text=f"{len(changes)} 项待应用" if changes else "")
        for key, note in self.notes.items():
            if key in changes:
                note.configure(text=changes[key], fg=self.palette.amber)
                self.revert[key].pack(side="right")
            else:
                note.configure(text=ROLE_HINTS.get(key, "最多同时运行的子代理数量，范围 1–16。"), fg=self.palette.muted)
                self.revert[key].pack_forget()

    def restore(self, key):
        if not self.is_current(self.assignment):
            return
        if key == "limit":
            self.limit.set(self.assignment.limit)
        else:
            self.models[key].set(self.assignment.models[key])
            self.adjust(key)
            self.efforts[key].set(self.assignment.efforts[key])
        self.app.notify("已还原这一项，项目文件未改变。")

    def reload(self):
        if not self.changed() or messagebox.askyesno(
                "重新读取项目", "放弃本次模型设置并重新读取项目吗？", default="no", parent=self.app.root):
            self.app.refresh_project()

    def reflect(self, role):
        if self.app.page != "settings" or self.assignment is None:
            return
        model, effort = self.variables[role]
        self.app.model_vars[role].set(model.get().strip() or "请选择或输入模型")
        self.app.roles[role].configure(text=effort.get())
        self.show_changes()

    def load(self, project, *, keep_form=False):
        issues = [c for c in self.app.checks if c.level in ("WARN", "FAIL")]
        empty = not self.app.project.get().strip()
        if empty:
            status = "选择项目后自动检查"
        elif not self.app.checks:
            status = "无法检查项目"
        elif any(c.code == "MISSING_CONFIG" for c in issues):
            status = "未配置，可在上方填写模型"
        elif issues:
            status = f"{len(issues)} 项需要检查"
        else:
            status = "本地配置已通过"
        self.details_button.set(enabled=bool(self.app.checks))
        self.summary.configure(text=status, fg=self.palette.muted if issues or not self.app.checks else self.palette.green)
        if keep_form and self.is_current(self.assignment):
            for role in ROLES:
                self.reflect(role)
            self.app.notify("已保留本次选择。重新读取项目会放弃未写入的修改。")
            return
        self.assignment = None
        self.catalog = {}
        self.preview_button.set(enabled=False)
        self.lookup.set(enabled=False)
        for role in ROLES:
            self.app.roles[role].configure(text="")
            self.models[role].configure(values=(), state="disabled")
            self.models[role].set("")
            self.efforts[role].configure(values=EFFORTS, state="disabled")
            self.efforts[role].set("")
        self.limit.configure(state="disabled")
        self.limit.set("")
        if not project:
            if empty:
                self.app.notify("选择项目目录后，即可设置模型和并发上限。")
            else:
                self.app.notify("请先选择有效的项目目录。", error=True)
            return
        try:
            self.assignment = Assignment.read(project)
        except ERRORS as exc:
            self.app.notify(f"无法载入配置。{exc}", error=True)
            return
        for role in ROLES:
            self.models[role].configure(state="normal")
            self.efforts[role].configure(state="readonly")
            self.models[role].set(self.assignment.models[role])
            self.efforts[role].set(self.assignment.efforts[role])
        self.limit.configure(state="normal")
        self.limit.set(self.assignment.limit)
        self.lookup.set(enabled=self.app.has_cli and self.pending is None)
        self.preview_button.set(enabled=True)
        self.app.notify("这里显示目标配置。预览并确认后才会写入项目。")

    def adjust(self, role, reset=False):
        model = self.catalog.get(self.models[role].get().strip())
        widget = self.efforts[role]
        widget.configure(values=model["efforts"] if model else EFFORTS)
        if model and (reset or widget.get() not in model["efforts"]):
            widget.set(model["default_effort"])

    def fetch(self):
        if self.pending or not self.assignment or self.app.page != "settings":
            return
        assignment = self.assignment
        if not self.is_current(assignment):
            return
        self.lookup.set(text="正在读取…", enabled=False)
        self.app.notify("正在读取客户端模型列表，可继续编辑任务。")
        results = self.pending = Queue()

        def worker():
            try:
                results.put(discover_models(assignment.project))
            except Exception as exc:
                results.put(exc)

        def poll():
            try:
                found = results.get_nowait()
            except Empty:
                self.frame.after(100, poll)
                return
            self.pending = None
            self.lookup.set(text="读取模型列表", enabled=bool(self.assignment))
            if not self.is_current(assignment):
                return
            if isinstance(found, Exception):
                if self.app.page == "settings":
                    self.app.notify("读取失败，请检查 Codex CLI 和登录状态，或手动输入模型 ID。", error=True)
                return
            self.catalog = {item["model"]: item for item in found}
            for role, model in self.models.items():
                model.configure(values=list(self.catalog))
                if not model.get().strip():
                    match = latest_model(found, ROLE_FAMILIES[role])
                    if match:
                        model.set(match["model"])
                self.adjust(role)
            if self.app.page == "settings":
                self.app.notify(f"已读取 {len(found)} 个模型，请核对选项。列表无法证明实际调用权限。")

        Thread(target=worker, daemon=True).start()
        self.frame.after(100, poll)

    def is_current(self, assignment):
        try:
            return (self.assignment is assignment and assignment is not None
                    and self.app.current_project() == assignment.project)
        except ERRORS:
            return False

    def details(self):
        if self.app.path_pending:
            self.app.commit_path()
        checks = sorted(self.app.checks, key=lambda c: ("FAIL", "WARN", "UNKNOWN", "PASS").index(c.level))
        sheet = dialog(self.app.root, "项目配置检查")
        head = row(sheet)
        head.pack(fill="x", padx=22, pady=(20, 8))
        label(head, image=self.app.art["settings"]).pack(side="left", padx=(0, 9))
        label(head, "项目配置检查", size=21, bold=True).pack(side="left")
        label(sheet, "仅检查本地文件，未验证客户端权限、实际模型或任务执行。", color=self.palette.muted).pack(
            anchor="w", padx=22, pady=(0, 16))
        Button(sheet, "关闭", sheet.destroy).pack(side="bottom", anchor="e", padx=22, pady=15)
        levels = {"PASS": "通过", "WARN": "提示", "FAIL": "问题", "UNKNOWN": "未知"}
        text = "\n\n".join(f"{levels[c.level]}  ·  {c.code}\n"
                           + (ADVICE[c.code] + "\n" if c.code in ADVICE else "") + c.message for c in checks)
        reader(sheet, text or "项目路径不可用，请重新选择。")

    def preview(self):
        assignment = self.assignment
        if not self.is_current(assignment):
            self.app.notify("请重新读取当前项目的设置。", error=True)
            return
        try:
            for role in ROLES:
                self.adjust(role)
            plan = assignment.preview({r: w.get().strip() for r, w in self.models.items()},
                                      {r: w.get() for r, w in self.efforts.items()}, self.limit.get())
        except ERRORS as exc:
            messagebox.showerror("无法预览配置", str(exc), parent=self.app.root)
            return
        sheet = dialog(self.app.root, "预览配置差异", 800, 610)
        count = sum(line.startswith("WOULD INSTALL ") for line in plan.lines)
        head = row(sheet)
        head.pack(fill="x", padx=22, pady=(18, 5))
        label(head, "配置差异", size=21, bold=True).pack(side="left")
        label(head, f"{count} 个文件", size=13, color=self.palette.muted).pack(side="right")
        label(sheet, str(plan.project), color=self.palette.muted, size=13, wraplength=735).pack(anchor="w", padx=22)
        warnings = any(line.startswith("WARNING ") for line in plan.lines)
        note = "部分用户配置会保留，请核对下方 WARNING。" if warnings else "请检查下方差异。仅确认后才会写入该项目。"
        label(sheet, note if count else "无需写入。", color=self.palette.red if warnings else self.palette.accent, size=13).pack(
            anchor="w", padx=22, pady=(4, 12))
        tools = row(sheet)
        tools.pack(side="bottom", fill="x", padx=22, pady=15)

        def apply():
            if not self.is_current(assignment):
                sheet.destroy()
                self.app.notify("目录已改变，请重新预览。", error=True)
                return
            try:
                plan.apply()
            except ERRORS as exc:
                messagebox.showerror("无法应用配置", f"请重新读取并核对项目配置。\n{exc}", parent=sheet)
                sheet.destroy()
                return
            sheet.destroy()
            self.app.refresh_project()
            self.app.notify("已写入当前项目。请检查配置结果，新会话会重新读取项目设置。", success=True)

        if count:
            Button(tools, "确认写入项目", apply, style="primary", bold=True).pack(side="right")
        Button(tools, "返回编辑", sheet.destroy).pack(side="right", padx=10)
        reader(sheet, "\n".join(plan.lines), diff=True)
