"""View verified local App Server records. This view never starts a Codex task."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog

from .gui_theme import colors
from .gui_widgets import Button, Panel, dialog, face, label, row
from .storage import InstallationError
from .workbench import Timeline

PACKAGE = Path(__file__).resolve().parent
EXAMPLE = PACKAGE / "assets/cli-runtime-20261023.json"
if PACKAGE.parent.name == "src":
    EXAMPLE = PACKAGE.parent.parent / "evaluation/cli-runtime-20261023.json"
TRACKS = (("triad_explorer", "代码探索", "accent"), ("triad_researcher", "资料研究", "blue"),
          ("triad_architect", "顾问审查", "amber"))


def chart(parent, data):
    p = colors(parent)
    stats = Panel(parent, fill=p.subtle, border=p.line, height=86, width=1)
    stats.pack(fill="x", pady=(18, 14))
    for key, ms in (("子线程时间跨度", data.span), ("两名工作者并行", data.overlap), ("等待顾问启动", data.wait)):
        metric = row(stats.inner)
        metric.pack(side="left", expand=True)
        label(metric, key, color=p.muted, size=13).pack(anchor="w")
        label(metric, f"{ms / 1000:.3f} s", size=22, bold=True, color=p.ink).pack(anchor="w", pady=(2, 0))
    label(parent, f"主协调    {data.main}      /      核对依据    {data.baseline}", color=p.ink, size=13).pack(anchor="w")
    canvas = tk.Canvas(parent, background=p.surface, highlightthickness=0, width=1, height=185)
    canvas.pack(fill="both", expand=True, pady=(4, 10))

    def draw(event):
        canvas.delete("all")
        left, width = 166, max(1, event.width - 251)
        step = (event.height - 32) / len(TRACKS)
        for n in range(5):
            x = left + width * n / 4
            canvas.create_line(x, 31, x, event.height, fill=p.line, dash=(2, 4))
            canvas.create_text(x, 15, text=f"{data.span*n/4000:.1f} s", fill=p.muted, font=face(12))
        for i, (key, title, color) in enumerate(TRACKS):
            color = getattr(p, color)
            record = data.roles[key]
            start, end = record["started_ms"] - data.origin, record["completed_ms"] - data.origin
            y = 32 + step * (i + .5)
            canvas.create_text(0, y-10, text=title, anchor="w", fill=p.ink, font=face(14, True))
            model = record["model"]
            canvas.create_text(0, y+10, text=model if len(model) < 21 else model[:18]+"…", anchor="w",
                               fill=p.muted, font=face(12))
            canvas.create_line(left, y, left + width, y, fill=p.bg, width=15)
            x1, x2 = left + start * width / data.span, left + end * width / data.span
            canvas.create_line(x1, y, max(x1+1, x2), y, fill=color, width=15)
            canvas.create_text(event.width-1, y, text=f"{(end-start)/1000:.3f} s", anchor="e",
                               fill=color, font=face(13, True))

    canvas.bind("<Configure>", draw)


def open_report(app):
    p = colors(app.root)
    sheet = dialog(app.root, "协作复盘", 806, 612)
    sheet.minsize(660, 515)
    head = row(sheet)
    head.pack(fill="x", padx=26, pady=(22, 12))
    label(head, "协作复盘", size=23, bold=True).pack(side="left")
    panel = row(sheet)
    panel.pack(fill="both", expand=True, padx=26)
    bottom = row(sheet, p.bg)
    bottom.pack(side="bottom", fill="x")
    label(bottom, "仅核对导入记录中的线程、模型和时序。无法证明服务端身份或当前账号权限。",
          color=p.muted, size=13, wraplength=615, justify="left").pack(side="left", padx=24, pady=17)
    Button(bottom, "关闭", sheet.destroy, height=34, size=13).pack(side="right", padx=(0, 24), pady=10)

    def load(path=None):
        example = path is not None
        if not example:
            selected = filedialog.askopenfilename(parent=sheet, title="导入运行记录", filetypes=[("运行记录", "*.json")])
            if not selected:
                return
            path = Path(selected)
        for child in panel.winfo_children():
            child.destroy()
        try:
            from .workbench import Timeline
            project = None if example else app.current_project()
            inspection = Timeline.inspect(path, project)
            data = Timeline.read(path, project) if inspection["collaboration_status"] == "PASS" else None
        except (OSError, ValueError, InstallationError, RuntimeError) as exc:
            from .evidence import inspect_runtime
            inspection = inspect_runtime(path, None)
            if inspection["task_status"] == "UNKNOWN":
                inspection["detail"] = "无法读取项目设置或所选运行记录，因此不能确认主回合状态与协作结果。"
            else:
                inspection["detail"] = "主回合状态来自记录；项目设置不可读，因此未核对角色与模型分配。"
            inspection["reason"] = str(exc)
            data = None
        source = "历史示例   /   2026-10-23   ·   Codex CLI 0.163.0" if example else path.name
        task_titles = {"COMPLETED": "主回合已完成", "FAILED": "主回合失败",
                       "INTERRUPTED": "主回合已中断", "IN_PROGRESS": "主回合仍在运行", "UNKNOWN": "主回合状态未知"}
        collab_titles = {"PASS": "协作证据通过", "NOT_OBSERVED": "未观察到完整委派记录",
                         "INCOMPLETE": "协作证据不完整", "NOT_CHECKED": "未核验协作", "INVALID": "协作记录无法核验"}
        task_status = inspection["task_status"]
        collaboration_status = inspection["collaboration_status"]
        task_color = p.accent if task_status == "COMPLETED" else p.red if task_status in ("FAILED", "INTERRUPTED") else p.muted
        evidence_color = p.accent if collaboration_status == "PASS" else p.red if collaboration_status == "INVALID" else p.amber
        label(panel, task_titles.get(task_status, task_titles["UNKNOWN"]), color=task_color, size=17, bold=True).pack(anchor="w", pady=(8, 3))
        label(panel, f"{collab_titles.get(collaboration_status, collab_titles['INVALID'])}   /   {source[:58]}",
              color=evidence_color, size=14, bold=True).pack(anchor="w", pady=(0, 7))
        label(panel, inspection["detail"], color=p.ink, size=13, wraplength=620, justify="left").pack(anchor="w")
        if inspection.get("reason"):
            label(panel, inspection["reason"][:420], color=p.muted, size=12, wraplength=620, justify="left").pack(anchor="w", pady=(7, 0))
        if data is not None:
            chart(panel, data)
        elif collaboration_status != "PASS":
            label(panel, "只有完整的角色、模型与时序记录才会显示通过时间线；状态缺失不等于任务失败。",
                  color=p.muted, size=13, wraplength=620, justify="left").pack(anchor="w", pady=(14, 0))

    Button(head, "导入运行记录", load, style="primary", height=38, bold=True).pack(side="right")
    if EXAMPLE and EXAMPLE.is_file():
        Button(head, "查看历史示例", lambda: load(EXAMPLE), height=38).pack(side="right", padx=10)
        load(EXAMPLE)
    else:
        label(panel, "导入运行记录，查看协作时间线", size=19, bold=True).pack(anchor="w", pady=(46, 12))
        label(panel, "选择与 report --runtime-evidence 相同的 JSON 文件。将按当前项目的安装记录核对模型，"
              "未安装时使用内置默认模型。", size=14, color=p.muted, wraplength=590, justify="left").pack(anchor="w")
