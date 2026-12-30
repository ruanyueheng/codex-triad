"""Review one task or turn pasted findings into a separate, local repair draft."""
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
from time import monotonic
import tkinter as tk
from tkinter import filedialog, messagebox

from .git_status import SCOPE_LABELS
from .gui_report import COLLAB_TITLES, TASK_TITLES, TRACKS, open_report
from .gui_widgets import Button, Panel, auto_scrollbar, badge, dialog, face, label, line, reader, row, scroll_text
from .review import Finding, ReviewPlan, ReviewResult, repair_task, run_review
from .storage import InstallationError
from .workbench import Drafts
from .workflow import WorkflowError

ERRORS = (OSError, ValueError, InstallationError, RuntimeError)


class ReviewWindow:
    def __init__(self, app, project, task):
        self.app, self.project, self.p = app, project, app.palette
        self.plan = None
        self.result = None
        self.cancel = None
        if app.has_cli and task.mode == "review" and task.text.strip():
            self.plan = ReviewPlan.create(project, task)
        self.win = dialog(app.root, "审查与修复", 848, 620)
        self.win.minsize(680, 536)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Escape>", self.close)
        if self.plan:
            self.prepare()
        else:
            self.manual()

    def layout(self, title, tag):
        for widget in self.win.winfo_children():
            widget.destroy()
        self.head = row(self.win)
        self.head.pack(fill="x", padx=22, pady=(16, 14))
        label(self.head, image=self.app.art["review"]).pack(side="left", padx=(0, 10))
        label(self.head, title, size=21, bold=True).pack(side="left")
        chip, _ = badge(self.head, tag, size=12, bold=True)
        chip.pack(side="left", padx=12)
        self.footer = row(self.win, self.p.bg)
        self.footer.pack(side="bottom", fill="x")
        line(self.footer)
        self.actions = row(self.footer)
        self.actions.pack(side="right", padx=(0, 22), pady=14)
        self.hint = label(self.footer, size=12, color=self.p.muted, justify="left", wraplength=320)
        self.hint.pack(side="left", fill="x", expand=True, padx=(24, 10))
        self.hint.bind("<Configure>", lambda e: self.hint.configure(wraplength=max(100, e.width-5)))
        self.body = row(self.win)
        self.body.pack(fill="both", expand=True, padx=24, pady=(0, 18))

    def action(self, text, command, style="normal"):
        button = Button(self.actions, text, command, style=style, height=39, size=14, bold=style == "primary")
        button.pack(side="right", padx=(8, 0))
        return button

    def prepare(self):
        self.layout("确认只读审查", "临时会话")
        Button(self.head, "粘贴已有发现", self.manual, style="link", height=34, size=13).pack(side="right")
        task, settings = self.plan.task, self.plan.settings
        if task.git_scope:
            scope = f"Git · {SCOPE_LABELS[task.git_scope]}  /  {len(task.git_changes)} 项"
        else:
            scope = f"{len(task.files)} 个关联文件" if task.files else "按任务描述审查"
        top = row(self.body)
        top.pack(fill="x", pady=(0, 12))
        label(top, scope, color=self.p.accent, bold=True).pack(side="right", padx=(12, 0))
        label(top, self.project.name, size=16, bold=True).pack(side="left", fill="x", expand=True)
        if settings:
            roles = (f"主协调   {settings.main_model}     /     两名工作者   {settings.worker_model}"
                     f"     /     顾问   {settings.advisor_model}")
        else:
            roles = "单人审查  ·  沿用客户端模型。配置项目角色后可请求并行调查和顾问复核。"
        label(self.body, roles, size=13, wraplength=625, justify="left", color=self.p.muted).pack(anchor="w")
        tools = row(self.body)
        tools.pack(fill="x", pady=(10, 6))
        caption = label(tools, "审查范围", size=14, bold=True)
        caption.pack(side="left")
        paths = [change.display for change in task.git_changes] or task.files
        preview = f"{task.text.strip()}\n\n{self.project}\n" + "\n".join(paths)

        def toggle():
            full = caption["text"] == "审查范围"
            caption.configure(text="发送给 Codex 的完整指令" if full else "审查范围")
            switch.set(text="返回审查范围" if full else "查看完整指令")
            content.configure(state="normal", font=face(14, family="Consolas") if full else face(14))
            content.delete("1.0", "end")
            content.insert("1.0", self.plan.prompt if full else preview)
            content.configure(state="disabled")
            content.yview_moveto(0)

        switch = Button(tools, "查看完整指令", toggle, style="link", height=30, size=13, padding=5)
        switch.pack(side="right")
        label(self.body, "仅对可信项目启动。Codex 可能读取并发送相关代码给模型。Triad 只在本窗口暂存结果，"
              "另存记录仅含角色、模型、标识、时间和状态。", color=self.p.muted, size=13, wraplength=620,
              justify="left").pack(side="bottom", fill="x", pady=(12, 0))
        content = reader(self.body, preview)
        content.configure(font=face(14), spacing3=6, wrap="char")
        self.hint.configure(text="可能消耗模型额度。只读沙箱，不批准交互请求。")
        self.action("开始只读审查", self.start, "primary")
        self.action("取消", self.close).focus_set()

    def start(self):
        if self.cancel is not None:
            return
        try:
            if (self.app.current_project() != self.project
                    or self.app.snapshot(self.project) != self.plan.task):
                raise WorkflowError("任务已变化，请重新打开审查。")
        except ERRORS as exc:
            self.hint.configure(text=str(exc), fg=self.p.red)
            return
        self.layout("正在只读审查", "实时")
        self.cancel = Event()
        self.events = SimpleQueue()
        self.started = monotonic()
        self.elapsed = label(self.head, "00:00", size=18, bold=True, color=self.p.accent)
        self.elapsed.pack(side="right")
        self.status = label(self.body, "正在连接 Codex…", size=17, bold=True)
        self.status.pack(anchor="w", pady=(4, 12))
        self.observed = []
        panel = Panel(self.body, height=1, width=1, fill=self.p.bg, border=self.p.bg)
        panel.pack(fill="both", expand=True)
        self.live = tk.Canvas(panel.inner, height=1, width=1, bg=self.p.bg, highlightthickness=0)
        self.live.pack(fill="both", expand=True)
        auto_scrollbar(self.live)
        label(self.body, "按本机收到事件的时间绘制。结束后可用客户端时间戳核验协作。",
              color=self.p.muted, size=13).pack(anchor="w", pady=(12, 0))
        self.hint.configure(text="只观察本次会话。主回合最多等待 10 分钟。")
        self.stop = self.action("取消审查", self.close, "danger")

        def worker():
            try:
                result = run_review(self.plan, self.cancel, self.events.put)
            except Exception as exc:
                result = exc
            self.events.put(result)

        Thread(target=worker, daemon=True).start()
        self.poll()

    def draw_live(self):
        c, p = self.live, self.p
        c.delete("all")
        width, height = c.winfo_width(), c.winfo_height()
        if not self.observed:
            c.create_text(width/2, height/2, text="等待客户端确认目录和只读限制…", font=face(14), fill=p.muted)
            return
        now = monotonic() - self.started
        span = max(1, now)
        left, right = 155, max(156, width - 96)
        bottom = max(height, 60 + len(self.observed)*66)
        c.configure(scrollregion=(0, 0, width, bottom))
        for i in range(5):
            x = left + (right-left)*i/4
            c.create_text(x, 24, text=f"{span*i/4:.1f} s", font=face(12), fill=p.muted)
            c.create_line(x, 45, x, bottom-14, dash=(2, 4), fill=p.line)
        for i, (name, color, start, end, state) in enumerate(self.observed):
            y = 55 + (i+.5)*min(90, (bottom-60)/len(self.observed))
            c.create_text(18, y-10, text=name, font=face(15, True), anchor="w", fill=p.ink)
            c.create_text(18, y+12, text=state, anchor="w", font=face(12), fill=color)
            c.create_line(left, y, right, y, width=10, capstyle="round", fill=p.line)
            finish = now if end is None else end
            x1 = left + start*(right-left)/span
            x2 = left + finish*(right-left)/span
            c.create_line(x1, y, max(x1+.1, x2), y, width=10, capstyle="round", fill=color)
            c.create_text(width-14, y, text=f"{finish-start:.1f} s", font=face(13, True), anchor="e", fill=color)
        if len(self.observed) == 1:
            c.create_text(width/2, height*.65, text="尚未观察到子线程，主回合也可能独立完成。", font=face(14), fill=p.muted)

    def poll(self):
        seconds = int(monotonic() - self.started)
        self.elapsed.configure(text=f"{seconds//60:02}:{seconds%60:02}")
        while True:
            try:
                value = self.events.get_nowait()
            except Empty:
                self.draw_live()
                self.win.after(200, self.poll)
                return
            if isinstance(value, tuple):
                if self.cancel.is_set():
                    continue
                completed = sum(state != "started" for _, state in value)
                self.status.configure(text=f"主回合进行中    ·    已观察到 {len(value)} 个子线程，{completed} 个已结束")
                now = monotonic() - self.started
                if not self.observed:
                    self.observed.append(["主回合", self.p.blue, now, None, "进行中"])
                names = {key: (title, getattr(self.p, color)) for key, title, color in TRACKS}
                for i, (role, state) in enumerate(value, 1):
                    if len(self.observed) <= i:
                        title, color = names.get(role, (f"子线程 {i}", self.p.accent))
                        self.observed.append([title, color, now, None, "进行中"])
                    if state == "interrupted":
                        self.observed[i][1:] = [self.p.red, self.observed[i][2], now, "已中断"]
                    elif state == "completed" and self.observed[i][3] is None:
                        self.observed[i][3:] = [now, "已结束"]
                continue
            stopped = self.cancel.is_set()
            self.cancel = None
            if stopped or isinstance(value, InterruptedError):
                self.win.destroy()
                self.app.notify("审查已取消，未保存记录或草稿。已发出的请求仍可能消耗额度。")
            elif isinstance(value, ReviewResult):
                self.result = value
                self.results()
            else:
                self.prepare()
                if isinstance(value, TimeoutError):
                    detail = "等待 Codex 超时，未确认完成。请检查客户端连接。"
                elif isinstance(value, PermissionError):
                    detail = "审查需要权限或交互审批，已停止。"
                elif isinstance(value, (ValueError, InstallationError)):
                    detail = str(value)
                else:
                    detail = "未确认主回合完成。请检查 Codex 登录、连接和客户端版本。"
                self.hint.configure(text=detail[:128], fg=self.p.red)
            return

    def can_leave(self):
        if (hasattr(self, "issue") and self.issue.winfo_exists()
                and (self.issue.get("1.0", "end-1c").strip() or self.reproduce.get() or self.acceptance.get())):
            return messagebox.askyesno("发现尚未保存", "要放弃刚才填写的内容吗？", default="no", parent=self.win)
        return True

    def close(self, event=None):
        if self.cancel is None:
            if self.can_leave():
                self.win.destroy()
        elif not self.cancel.is_set():
            self.cancel.set()
            self.stop.set(enabled=False, text="取消中…")
            self.status.configure(text="正在停止本次会话…")
        return "break"

    def results(self):
        result = self.result
        inspection = result.inspection
        self.layout("审查结果", TASK_TITLES[inspection["task_status"]])
        Button(self.head, "查看复盘", lambda: open_report(self.app, review=result), icon=self.app.art["report"],
               style="tint", height=34, size=13).pack(side="right")
        Button(self.head, "另存记录", self.export, height=34, size=13).pack(side="right", padx=8)
        state = inspection["collaboration_status"]
        top = row(self.body)
        top.pack(fill="x", pady=(0, 12))
        label(top, COLLAB_TITLES[state], size=13, bold=True, color=self.p.green if state == "PASS" else self.p.amber).pack(side="right")
        title = f"{len(result.findings)} 项发现" if result.findings is not None else "未获得结构化结果"
        label(top, title, size=17, bold=True).pack(side="left")
        if result.findings:
            label(top, "仅勾选需要修复的问题", size=13, color=self.p.muted).pack(side="left", padx=12)
        text = scroll_text(self.body)
        text.configure(spacing3=3, wrap="char")
        text.tag_configure("path", foreground=self.p.accent, font=face(14, True))
        text.tag_configure("note", foreground=self.p.muted, font=face(13))
        text.insert("end", result.summary.strip() + "\n", "note")
        self.selected = []
        for i, finding in enumerate(result.findings or (), 1):
            chosen = tk.BooleanVar(self.win)
            self.selected.append(chosen)
            check = tk.Checkbutton(text, text=f"问题 {i}", variable=chosen, command=self.count,
                                   bg=self.p.bg, fg=self.p.ink, selectcolor=self.p.surface,
                                   activebackground=self.p.tint, activeforeground=self.p.ink, font=face(14, True),
                                   highlightbackground=self.p.bg, highlightcolor=self.p.focus, takefocus=True)
            text.insert("end", "\n", "note")
            text.window_create("end", window=check, align="center")
            text.insert("end", f"   {finding.path}\n", "path")
            text.insert("end", finding.issue + "\n")
            text.insert("end", f"复现    {finding.reproduce}\n验收    {finding.acceptance}\n", "note")
        text.configure(state="disabled")
        if self.selected:
            self.save_button = self.action("保存修复草稿", self.save_selected, "primary")
            self.count()
        else:
            self.action("手动填写发现", self.manual)
            self.hint.configure(text="关闭窗口会清除审查正文。记录文件只包含协作元数据。")
        self.action("关闭", self.close)

    def count(self):
        count = sum(var.get() for var in self.selected)
        self.save_button.set(enabled=bool(count))
        self.hint.configure(text=f"已选 {count} 项。仅把勾选内容和路径明文保存到本机，不执行。", fg=self.p.muted)

    def export(self):
        name = filedialog.asksaveasfilename(parent=self.win, title="另存私有记录（含模型与线程 ID，不含审查正文）",
                                            initialdir=Path.home(), initialfile="triad-review.json",
                                            defaultextension=".json", filetypes=[("运行记录", "*.json")])
        if not name:
            return
        try:
            self.result.save_record(self.project, Path(name))
        except FileExistsError:
            self.hint.configure(text="文件已存在，请换一个新文件名。", fg=self.p.red)
        except ERRORS as exc:
            self.hint.configure(text=str(exc), fg=self.p.red)
        else:
            self.hint.configure(text="已另存私有记录，可在协作复盘中导入。请勿公开原文件。", fg=self.p.green)

    def manual(self):
        self.layout("将发现转为修复草稿", "离线")
        if self.plan:
            back = self.results if self.result else self.prepare
            Button(self.head, "返回审查", lambda: back() if self.can_leave() else None, height=34, size=13).pack(side="right")
        elif self.app.has_cli:
            Button(self.head, "选择 Git 改动", self.pick_changes, height=34, size=13).pack(side="right")
        label(self.body, f"项目   {self.project.name}     /     粘贴一条已有的审查发现，原任务将保留。",
              color=self.p.muted, size=13).pack(anchor="w", pady=(0, 6))

        def field(title):
            label(self.body, title, bold=True).pack(anchor="w", pady=(10, 5))
            box = Panel(self.body, fill=self.p.bg, border=self.p.line, height=39, radius=9, width=1)
            box.pack(fill="x")
            entry = tk.Entry(box.inner, bg=self.p.bg, fg=self.p.ink, insertbackground=self.p.accent,
                             selectbackground=self.p.select, selectforeground=self.p.ink,
                             font=face(14), width=1, bd=0, highlightthickness=0)
            entry.pack(side="left", fill="both", expand=True, padx=10)
            entry.bind("<FocusIn>", lambda e: box.outline(self.p.focus))
            entry.bind("<FocusOut>", lambda e: box.outline(self.p.line))
            return entry

        self.path = field("目标文件 · 项目相对路径")
        Button(self.path.master, "选择文件", self.pick_file, style="link", height=30, size=13).pack(side="right")
        if self.plan and len(self.plan.stamps) == 1:
            self.path.insert(0, next(iter(self.plan.stamps)))
        label(self.body, "问题与影响", bold=True).pack(anchor="w", pady=(12, 5))
        self.issue = scroll_text(self.body, undo=True)
        self.reproduce = field("复现步骤（可选）")
        self.acceptance = field("验收条件")
        self.hint.configure(text="只将填写的内容和路径明文保存到本机草稿箱，不执行。")
        self.action("保存修复草稿", self.save_manual, "primary")
        self.action("取消", self.close)
        self.issue.focus_set()

    def pick_changes(self):
        if self.can_leave():
            self.win.destroy()
            self.app.review_changes()

    def pick_file(self):
        name = filedialog.askopenfilename(parent=self.win, title="选择项目文件", initialdir=self.project)
        if not name:
            return
        try:
            relative = Path(name).relative_to(self.project)
        except ValueError:
            self.hint.configure(text="请选择当前项目中的文件。", fg=self.p.red)
            return
        self.path.delete(0, "end")
        self.path.insert(0, relative.as_posix())

    def save_manual(self):
        self.save((Finding(self.path.get(), self.issue.get("1.0", "end-1c").strip(),
                           self.reproduce.get().strip(), self.acceptance.get().strip()),))

    def save_selected(self):
        self.save(tuple(item for item, var in zip(self.result.findings, self.selected) if var.get()))

    def save(self, findings):
        try:
            if self.app.current_project() != self.project:
                raise WorkflowError("项目已切换，请重新核对。")
            task = repair_task(self.project, findings, self.plan)
            Drafts(self.project).save(task)
        except ERRORS as exc:
            self.hint.configure(text=str(exc)[:128], fg=self.p.red)
            return
        notice = f"已将 {len(findings)} 项发现存为独立修复草稿。按 Ctrl+Shift+D 查看，原任务已保留。"
        self.app.notify(notice, success=True)
        if self.result and self.result.findings:
            for item in self.selected:
                item.set(False)
            self.save_button.set(enabled=False)
            self.hint.configure(text=notice, fg=self.p.green)
        else:
            self.win.destroy()
