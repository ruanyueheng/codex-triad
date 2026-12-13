"""View verified local App Server records. This view never starts a Codex task."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog

from .gui_widgets import (BG, Button, DARK, DIM, INK, LINE, MUTED, Panel, RED, TEAL, WHITE,
                          dialog, face, label, row)
from .storage import InstallationError
from .workbench import Timeline

SOURCE = Path(__file__).resolve().parent.parent
EXAMPLE = SOURCE.parent / "evaluation/cli-runtime-20261023.json" if SOURCE.name == "src" else None
TRACKS = (("triad_explorer", "代码探索", "#087e73"), ("triad_researcher", "资料研究", "#416fc1"),
          ("triad_architect", "顾问审查", "#a86118"))


def chart(parent, data):
    stats = Panel(parent, fill=DARK, border=DARK, height=91, width=1)
    stats.pack(fill="x", pady=(18, 14))
    for key, ms in (("子线程时间跨度", data.span), ("两名工作者并行", data.overlap), ("等待顾问启动", data.wait)):
        metric = row(stats.inner)
        metric.pack(side="left", expand=True)
        label(metric, key, color=DIM, size=13).pack(anchor="w")
        label(metric, f"{ms / 1000:.3f} s", size=22, bold=True, color=WHITE).pack(anchor="w", pady=(2, 0))
    label(parent, f"主协调    {data.main}      /      核对依据    {data.baseline}", color=INK, size=13).pack(anchor="w")
    canvas = tk.Canvas(parent, background=WHITE, highlightthickness=0, width=1, height=185)
    canvas.pack(fill="both", expand=True, pady=(4, 10))

    def draw(event):
        canvas.delete("all")
        left, width = 166, max(1, event.width - 251)
        step = (event.height - 32) / len(TRACKS)
        for n in range(5):
            x = left + width * n / 4
            canvas.create_line(x, 31, x, event.height, fill=LINE, dash=(2, 4))
            canvas.create_text(x, 15, text=f"{data.span*n/4000:.1f} s", fill=MUTED, font=face(12))
        for i, (key, title, color) in enumerate(TRACKS):
            record = data.roles[key]
            start, end = record["started_ms"] - data.origin, record["completed_ms"] - data.origin
            y = 32 + step * (i + .5)
            canvas.create_text(0, y-10, text=title, anchor="w", fill=INK, font=face(14, True))
            model = record["model"]
            canvas.create_text(0, y+10, text=model if len(model) < 21 else model[:18]+"…", anchor="w",
                               fill=MUTED, font=face(12))
            canvas.create_line(left, y, left + width, y, fill=BG, width=15)
            x1, x2 = left + start * width / data.span, left + end * width / data.span
            canvas.create_line(x1, y, max(x1+1, x2), y, fill=color, width=15)
            canvas.create_text(event.width-1, y, text=f"{(end-start)/1000:.3f} s", anchor="e",
                               fill=color, font=face(13, True))

    canvas.bind("<Configure>", draw)


def open_report(app):
    sheet = dialog(app.root, "协作复盘", 796, 566)
    sheet.minsize(660, 515)
    head = row(sheet)
    head.pack(fill="x", padx=26, pady=(22, 12))
    label(head, "协作复盘", size=23, bold=True).pack(side="left")
    panel = row(sheet)
    panel.pack(fill="both", expand=True, padx=26)
    bottom = row(sheet, BG)
    bottom.pack(side="bottom", fill="x")
    label(bottom, "仅核对导入记录中的线程、模型和时序。无法证明服务端身份或当前账号权限。",
          color=MUTED, size=13, wraplength=615, justify="left").pack(side="left", padx=24, pady=17)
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
            data = Timeline.read(path, None if example else app.current_project())
        except (OSError, ValueError, InstallationError, RuntimeError) as exc:
            label(panel, "未通过校验", size=18, bold=True, color=RED).pack(anchor="w", pady=(25, 12))
            label(panel, str(exc)[:450], wraplength=600, justify="left").pack(anchor="w")
            label(panel, "请检查模型分配和文件格式。需要原始运行记录，汇总结果无法生成时间线。",
                  color=MUTED, size=13, wraplength=600).pack(anchor="w", pady=14)
            return
        source = "历史示例   /   2026-10-23   ·   Codex CLI 0.163.0" if example else path.name
        label(panel, f"记录校验通过     /     {source[:58]}", color=TEAL, size=14, bold=True).pack(anchor="w")
        chart(panel, data)

    Button(head, "导入运行记录", load, style="primary", height=38, bold=True).pack(side="right")
    if EXAMPLE and EXAMPLE.is_file():
        Button(head, "查看历史示例", lambda: load(EXAMPLE), height=38).pack(side="right", padx=10)
        load(EXAMPLE)
    else:
        label(panel, "导入运行记录，查看协作时间线", size=19, bold=True).pack(anchor="w", pady=(46, 12))
        label(panel, "选择与 report --runtime-evidence 相同的 JSON 文件。将按当前项目的安装记录核对模型，"
              "未安装时使用内置默认模型。", size=14, color=MUTED, wraplength=590, justify="left").pack(anchor="w")
