"""View verified local App Server records. This view never starts a Codex task."""
from pathlib import Path
from time import monotonic
import tkinter as tk
from tkinter import filedialog

from .benchmark import BenchmarkError, summarize
from .evidence import EXAMPLE, inspect_runtime
from .gui_theme import colors
from .gui_widgets import Button, Panel, dialog, face, label, line, row
from .storage import InstallationError
from .workbench import Timeline

TRACKS = (("triad_explorer", "代码探索", "accent"), ("triad_researcher", "资料研究", "green"),
          ("triad_architect", "顾问审查", "violet"))
TASK_TITLES = {"COMPLETED": "主回合已完成", "FAILED": "主回合失败",
               "INTERRUPTED": "主回合已中断", "IN_PROGRESS": "主回合仍在运行", "UNKNOWN": "主回合状态未知"}
COLLAB_TITLES = {"PASS": "协作证据通过", "NOT_OBSERVED": "未观察到完整委派记录",
                 "INCOMPLETE": "协作证据不完整", "NOT_CHECKED": "未核验协作", "INVALID": "协作记录无法核验"}


def example_panel(parent, app):
    try:
        data = Timeline.read(EXAMPLE)
    except (OSError, ValueError):
        return None
    p = colors(parent)
    panel = Panel(parent, width=1, height=124, radius=12)
    title = row(panel.inner)
    title.pack(fill="x", padx=11, pady=(8, 4))
    label(title, "离线示例", size=13, bold=True).pack(side="left")
    label(title, f"{data.span/1000:.3f} s", size=12, color=p.muted).pack(side="right")
    for key, _, color in TRACKS:
        start, end = data.interval(key)
        track = row(panel.inner, p.bg, height=5)
        track.pack(fill="x", padx=12, pady=3)
        row(track, getattr(p, color)).place(relx=start/data.span, relwidth=(end-start)/data.span, relheight=1)
    Button(panel.inner, "回放协作示例", lambda: open_report(app, play=True), end=app.art["arrow"],
           height=30, padding=0, style="link", size=13).pack(fill="x", padx=5, pady=(6, 0))
    return panel


def chart(parent, data, *, play=False):
    p = colors(parent)
    stats = Panel(parent, fill=p.bg, border=p.bg, height=78, width=1, radius=10)
    stats.pack(fill="x", pady=(14, 14))
    for i, (key, ms) in enumerate((("子线程总跨度", data.span), ("工作者并行时长", data.overlap),
                                   ("审查前间隔", data.wait))):
        if i:
            row(stats.inner, p.line, height=42, width=1).pack(side="left")
        metric = row(stats.inner)
        metric.pack(side="left", expand=True)
        label(metric, key, color=p.muted, size=13).pack(anchor="w")
        label(metric, f"{ms / 1000:.3f} s", size=22, bold=True).pack(anchor="w", pady=(2, 0))
    legend = row(parent)
    legend.pack(fill="x", pady=(2, 3))
    label(legend, "协作时间线", size=16, bold=True).pack(side="left")
    label(legend, f"主协调  {data.main[:28]}    ·    {data.baseline}", color=p.muted, size=12).pack(side="right")
    controls = row(parent)
    controls.pack(side="bottom", fill="x", pady=(6, 12))
    canvas = tk.Canvas(parent, background=p.surface, highlightthickness=1, highlightbackground=p.surface,
                       highlightcolor=p.focus, takefocus=True, cursor="hand2", width=1, height=185)
    canvas.pack(fill="both", expand=True, pady=(2, 4))
    position = data.span
    timer = None
    milestones = sorted({ms for key, _, _ in TRACKS for ms in data.interval(key)})
    left = 154

    def width():
        return max(1, canvas.winfo_width() - left - 85)

    def locate(ms):
        return left + ms * width() / data.span

    def bar(start, end, y, color, tag):
        # Inset round caps so the visible ends align with the recorded times.
        x1, x2 = locate(start), locate(end)
        thickness = min(14, max(1, x2-x1))
        center = x1 + thickness/2
        canvas.create_line(center, y, max(center+.1, x2-thickness/2), y, fill=color,
                           width=thickness, capstyle="round", tags=tag)

    def present():
        canvas.delete("progress")
        x = locate(position)
        active = []
        for key, name, color in TRACKS:
            start, end = data.interval(key)
            coords = canvas.coords(key)
            if start < position and coords:
                bar(start, min(position, end), coords[1], getattr(p, color), "progress")
            if start <= position < end:
                active.append(name)
        canvas.create_line(x, 27, x, canvas.winfo_height()-3, fill=p.ink, tags="progress")
        canvas.create_oval(x-4, 23, x+4, 31, fill=p.ink, outline="", tags="progress")
        if position == data.span:
            phase = "回放结束" if timer else "拖动时间线，或用方向键查看各阶段"
        elif active:
            phase = "与".join(active) + ("并行" if len(active) > 1 else "进行中")
        else:
            phase = "工作者已结束，顾问尚未启动"
        caption.configure(text=phase)
        clock.configure(text=f"{position/1000:.3f} / {data.span/1000:.3f} s")

    def pause(event=None):
        nonlocal timer
        if timer:
            canvas.after_cancel(timer)
            timer = None
        if event is None:
            toggle.set(text="开始回放" if position in (0, data.span) else "继续播放")

    def toggle_play(event=None):
        nonlocal position
        if timer:
            pause()
            return "break"
        if position == data.span:
            position = 0
        origin = monotonic() - position / 1000
        toggle.set(text="暂停回放")

        def tick():
            nonlocal position, timer
            position = min(data.span, round((monotonic() - origin) * 1000))
            present()
            if position == data.span:
                pause()
            else:
                timer = canvas.after(33, tick)

        tick()
        return "break"

    def seek(event):
        nonlocal position
        canvas.focus_set()
        if event.keysym == "Left":
            position = max((ms for ms in milestones if ms < position), default=0)
        elif event.keysym == "Right":
            position = min((ms for ms in milestones if ms > position), default=data.span)
        elif event.keysym in ("Home", "End"):
            position = 0 if event.keysym == "Home" else data.span
        else:
            position = round(data.span * min(1, max(0, (event.x-left)/width())))
        pause()
        present()
        return "break"

    toggle = Button(controls, "开始回放", toggle_play, style="tint", size=13, height=34)
    toggle.pack(side="left")
    clock = label(controls, color=p.muted, size=13)
    clock.configure(font=face(13, family="Consolas"))
    clock.pack(side="right")
    caption = label(controls, size=12, color=p.muted)
    caption.pack(side="left", padx=12)

    def draw(event):
        canvas.delete("all")
        step = (event.height - 34) / len(TRACKS)
        digits = 3 if data.span < 1000 else 1
        for n in range(5):
            x = left + width() * n / 4
            canvas.create_line(x, 31, x, event.height, fill=p.line, dash=(2, 4))
            canvas.create_text(x, 12, text=f"{data.span*n/4000:.{digits}f} s", fill=p.muted, font=face(12))
        for i, (key, title, color) in enumerate(TRACKS):
            color = getattr(p, color)
            record = data.roles[key]
            start, end = data.interval(key)
            y = 32 + step * (i + .5)
            canvas.create_text(4, y-9, text=title, anchor="w", fill=p.ink, font=face(14, True))
            model = record["model"]
            canvas.create_text(4, y+10, text=model if len(model) < 19 else model[:16]+"…", anchor="w",
                               fill=p.muted, font=face(12))
            canvas.create_line(left+7, y, left+width()-7, y, fill=p.bg, width=14, capstyle="round")
            bar(start, end, y, p.track, key)
            canvas.create_text(event.width-4, y, text=f"{(end-start)/1000:.3f} s", anchor="e",
                               fill=color, font=face(13, True))
        present()

    canvas.bind("<Configure>", draw)
    canvas.bind("<Button-1>", seek)
    canvas.bind("<B1-Motion>", seek)
    for key in ("<Left>", "<Right>", "<Home>", "<End>"):
        canvas.bind(key, seek)
        toggle.bind(key, seek)
    canvas.bind("<space>", toggle_play)
    canvas.bind("<Destroy>", pause)
    if play:
        toggle_play()


def comparison(parent, path):
    """Reuse the CLI's paired validation, including failures and unknown totals."""
    p = colors(parent)
    label(parent, "单人基线与 Triad", size=18, bold=True).pack(anchor="w", pady=(6, 3))
    try:
        runs = summarize(path, paired=True)
    except BenchmarkError as exc:
        label(parent, "无法配对，请检查 CSV", color=p.red, bold=True).pack(anchor="w", pady=(20, 8))
        label(parent, str(exc)[:320], wraplength=580, justify="left", color=p.muted).pack(anchor="w")
        label(parent, "每个任务和配对编号都需要 baseline、triad 各一行。请保留失败原因，核对客户端版本、"
              "项目快照、提示词版本和验收命令。", wraplength=580, justify="left").pack(anchor="w", pady=12)
        return
    label(parent, f"{runs[0].sample_count} 组配对    ·    保留失败样本    /    {path.name[:42]}",
          color=p.muted, size=13).pack(anchor="w", pady=(0, 12))
    table = Panel(parent, height=1, width=1, border=p.bg, fill=p.bg, radius=12)
    table.pack(fill="both", expand=True, pady=(0, 12))
    for col in range(3):
        table.inner.columnconfigure(col, weight=1, uniform="metrics")
    metrics = (("策略", lambda r: "单人基线" if r.strategy == "baseline" else "Triad"),
               ("成功率", lambda r: f"{r.success_count/r.sample_count:.1%}  ({r.success_count}/{r.sample_count})"),
               ("失败次数", lambda r: r.sample_count-r.success_count),
               ("用时中位数", lambda r: f"{r.median_seconds:,.3f} s"),
               ("输入 token 总数", lambda r: r.total_input_tokens),
               ("输出 token 总数", lambda r: r.total_output_tokens),
               ("费用合计 · USD", lambda r: None if r.total_cost_usd is None else f"{r.total_cost_usd:,.6f}"),
               ("平均质量评分", lambda r: None if r.mean_quality_score is None else f"{r.mean_quality_score:.3f}"))
    for i, (title, metric) in enumerate(metrics):
        table.inner.rowconfigure(i, weight=1)
        for j, value in enumerate((title, *(metric(r) for r in runs))):
            color = p.muted if j == 0 or value is None else p.accent if i == 0 else p.ink
            cell = label(table.inner, "未知" if value is None else str(value), color=color, bold=i < 2, size=14)
            cell.configure(anchor="e" if j else "w")
            cell.grid(row=i, column=j, sticky="ew", padx=18)


def open_report(app, *, play=False, review=None):
    p = colors(app.root)
    parent = app.root.grab_current() or app.root
    sheet = dialog(parent, "协作复盘", 840, 615)
    if parent != app.root:
        sheet.bind("<Destroy>", lambda e: parent.grab_set() if e.widget == sheet and parent.winfo_exists() else None)
    sheet.minsize(660, 515)
    head = row(sheet)
    head.pack(fill="x", padx=24, pady=(16, 10))
    label(head, image=app.art["report"]).pack(side="left", padx=(0, 9))
    label(head, "协作复盘", size=21, bold=True).pack(side="left")
    panel = row(sheet)
    bottom = row(sheet, p.bg)
    bottom.pack(side="bottom", fill="x")
    line(bottom)
    summary = ""

    def copy_summary():
        if not summary:
            return
        try:
            sheet.clipboard_clear()
            sheet.clipboard_append(summary)
        except tk.TclError:
            hint.configure(text="剪贴板暂时不可用，请重试。", fg=p.red)
            return
        hint.configure(text="已复制角色与相对用时。未包含路径、模型名或线程 ID。", fg=p.green)

    Button(bottom, "关闭", sheet.destroy, height=35, size=13).pack(side="right", padx=(0, 22), pady=10)
    share = Button(bottom, "复制 Markdown", copy_summary, icon=app.art["copy"], height=35, size=13, padding=12)
    share.pack(side="right", padx=9)
    hint = label(bottom, color=p.muted, size=12, wraplength=358, justify="left")
    hint.pack(side="left", padx=(24, 4))

    # Reserve the footer first, so the chart gives up space before the Close button.
    panel.pack(fill="both", expand=True, padx=24)

    def reset():
        nonlocal summary
        summary = ""
        share.set(enabled=False)
        for child in panel.winfo_children():
            child.destroy()

    def compare():
        selected = filedialog.askopenfilename(parent=sheet, title="导入配对试验", filetypes=[("配对试验", "*.csv")])
        if selected:
            reset()
            hint.configure(text="仅汇总导入数据。缺少任一笔数值时，该项显示未知。", fg=p.muted)
            comparison(panel, Path(selected))

    def load(path=None, *, autoplay=False, current=None):
        nonlocal summary
        example = path is not None
        if not example and current is None:
            selected = filedialog.askopenfilename(parent=sheet, title="导入运行记录", filetypes=[("运行记录", "*.json")])
            if not selected:
                return
            path = Path(selected)
        reset()
        hint.configure(text="仅核对客户端记录，无法证明服务端身份或任务质量。", fg=p.muted)
        try:
            if current is not None:
                inspection = current.inspection
            else:
                project = None if example or not app.project.get().strip() else app.current_project()
                inspection = Timeline.inspect(path, project)
            result = inspection["verification"]
            data = Timeline.from_verified(result, current is not None or inspection["installed"]) if result else None
        except (OSError, ValueError, InstallationError, RuntimeError) as exc:
            inspection = inspect_runtime(path, None)
            if inspection["task_status"] == "UNKNOWN":
                inspection["detail"] = "无法读取项目设置或所选运行记录，因此不能确认主回合状态与协作结果。"
            else:
                inspection["detail"] = "主回合状态来自记录；项目设置不可读，因此未核对角色与模型分配。"
            inspection["reason"] = str(exc)
            data = None
        source = "本次只读审查" if current is not None else path.name
        if example:
            source = "离线历史示例    /    2026-10-23    ·    Codex CLI 0.163.0"
        task_status = inspection["task_status"]
        collaboration_status = inspection["collaboration_status"]
        task_color = p.green if task_status == "COMPLETED" else p.red if task_status in ("FAILED", "INTERRUPTED") else p.muted
        evidence_color = p.green if collaboration_status == "PASS" else p.red if collaboration_status == "INVALID" else p.amber
        result = row(panel)
        result.pack(fill="x", pady=(4, 3))
        label(result, "●", color=task_color).pack(side="left", padx=(0, 6))
        label(result, TASK_TITLES[task_status], size=16, bold=True).pack(side="left")
        label(result, COLLAB_TITLES[collaboration_status],
              color=evidence_color, size=13, bold=True).pack(side="left", padx=16)
        label(panel, source[:58], color=p.muted, size=13).pack(anchor="w")
        if data is None:
            label(panel, inspection["detail"], color=p.muted, size=14, wraplength=600,
                  justify="left").pack(anchor="w", pady=(18, 4))
        if inspection.get("reason"):
            label(panel, inspection["reason"][:420], color=p.muted, size=12, wraplength=620, justify="left").pack(anchor="w", pady=(7, 0))
        if data is not None:
            summary = data.markdown(example=example or (path is not None and path.resolve() == EXAMPLE))
            share.set(enabled=True)
            chart(panel, data, play=autoplay)
        elif collaboration_status != "PASS":
            label(panel, "只有完整的角色、模型与时序记录才会显示通过时间线；状态缺失不等于任务失败。",
                  color=p.muted, size=13, wraplength=620, justify="left").pack(anchor="w", pady=(14, 0))

    if review is not None:
        load(current=review)
        return
    Button(head, "导入运行记录", load, style="primary", height=36, size=13, bold=True).pack(side="right")
    Button(head, "对比 CSV", compare, height=36, size=13).pack(side="right", padx=(10, 10))
    if EXAMPLE.is_file():
        Button(head, "查看历史示例", lambda: load(EXAMPLE), height=36, size=13).pack(side="right")
        load(EXAMPLE, autoplay=play)
    else:
        share.set(enabled=False)
        label(panel, "导入运行记录，查看协作时间线", size=19, bold=True).pack(anchor="w", pady=(46, 12))
        label(panel, "选择与 report --runtime-evidence 相同的 JSON 文件。将按当前项目的安装记录核对模型，"
              "未安装时使用内置默认模型。", size=14, color=p.muted, wraplength=590, justify="left").pack(anchor="w")
