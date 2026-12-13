"""Local workbench state. No Tk, background client calls or implicit task persistence."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import tomllib
from uuid import uuid4

from .evidence import verify_runtime
from .installer import _previous_settings, _read_state, install
from .storage import (MANAGED_PATHS, assert_ordinary_files, assert_safe_paths, atomic_write,
                      ensure_no_pending, read_bytes, read_text)
from .templates import EFFORTS, Settings
from .workflow import MODES, WorkflowError, project_files, task_command, task_prompt

ROLES = {"main": "主协调", "worker": "工作者", "advisor": "顾问"}
TEMPLATES = {
    "修复问题": ("auto", "修复[遇到的问题]。\n复现步骤：[如何触发]\n预期结果：[正确行为]\n请先复现，再修复并补充回归测试。"),
    "开发功能": ("team", "实现[功能名称]。\n使用场景：[用户和场景]\n验收标准：[可验证的结果]\n请完成实现并验证主要流程。"),
    "审查改动": ("review", "审查当前工作区的未提交改动，重点检查行为回归、错误处理和测试遗漏。请按影响排序，附文件位置及复现方法，不修改文件。"),
    "补充测试": ("quick", "为[目标模块]补充测试，覆盖正常输入、边界情况和错误分支。遵循现有测试风格，运行相关测试并报告结果。"),
}
PLACEHOLDERS = {s for _, template in TEMPLATES.values() for s in re.findall(r"\[[^\]]+\]", template)}


@dataclass(frozen=True)
class Task:
    text: str
    mode: str = "auto"
    files: tuple[str, ...] = ()

    def validate(self):
        if not self.text.strip():
            raise WorkflowError("请先写下任务，或选择一个快捷模板。")
        if any(field in self.text for field in PLACEHOLDERS):
            raise WorkflowError("请填写模板中方括号标出的内容。")

    def prompt(self, project: Path) -> str:
        self.validate()
        return task_prompt(self.text.strip(), self.mode, project=project, files=self.files)

    def command(self, project: Path) -> list[str]:
        self.validate()
        return task_command(project, self.text.strip(), self.mode, files=self.files)


class Drafts:
    """One private file per explicit save, grouped by canonical project, outside the checkout."""

    def __init__(self, project: Path, home: Path | None = None):
        self.project = project.resolve()
        key = hashlib.sha256(os.fsencode(os.path.normcase(self.project))).hexdigest()
        self.home = home or Path.home()
        self.folder = self.home / ".codex-triad" / "drafts" / key

    def _path(self, name: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{32}\.json", name):
            raise WorkflowError("草稿名称无效。")
        path = self.folder / name
        assert_ordinary_files(self.home, [path])
        return path

    def save(self, task: Task) -> str:
        if not task.text.strip():
            raise WorkflowError("输入任务后可以保存草稿。")
        path = self._path(f"{uuid4().hex}.json")
        data = {"version": 1, "saved": datetime.now().isoformat(sep=" ", timespec="microseconds"), **asdict(task)}
        atomic_write(path, json.dumps(data, ensure_ascii=False).encode("utf-8"))
        return path.name

    def entries(self):
        # Keep malformed entries removable without opening a draft or following arbitrary paths.
        assert_ordinary_files(self.home, [self.folder / ".probe"])
        rows = []
        for path in self.folder.glob("*.json"):
            if not re.fullmatch(r"[0-9a-f]{32}\.json", path.name):
                continue
            path = self._path(path.name)
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if (not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("saved"), str)
                        or not isinstance(data.get("text"), str) or not data["text"].strip()
                        or not isinstance(data.get("mode"), str) or data["mode"] not in MODES
                        or not isinstance(data.get("files"), list) or not all(isinstance(f, str) for f in data["files"])):
                    raise ValueError
                rows.append((data["saved"], path.name, Task(data["text"], data["mode"], tuple(data["files"]))))
            except (OSError, ValueError, RecursionError):
                rows.append(("", path.name, None))
        return sorted(rows, reverse=True)

    def remove(self, name):
        self._path(name).unlink(missing_ok=True)

    def restore(self, task: Task) -> Task:
        # Revalidate even if a previous session accepted the paths.
        return Task(task.text, task.mode, project_files(self.project, task.files) if task.files else ())


@dataclass(frozen=True)
class Assignment:
    """Targets edited in the form may differ from user-owned values preserved by install."""
    project: Path
    state: dict | None
    models: dict[str, str]
    efforts: dict[str, str]
    limit: int

    @classmethod
    def read(cls, project: Path) -> Assignment:
        project = project.resolve()
        ensure_no_pending(project)
        assert_safe_paths(project, [project / f for f in MANAGED_PATHS])
        state = _read_state(project)
        current = _previous_settings(state)
        if current:
            return cls(project, state, {r: getattr(current, r + "_model") for r in ROLES},
                       {r: getattr(current, r + "_effort") for r in ROLES}, current.max_subagents)
        config = tomllib.loads(read_text(project / ".codex/config.toml"))
        agents = config.get("agents", {})
        if not isinstance(agents, dict):
            raise WorkflowError("请检查 config.toml 中的 [agents] 设置。")
        models = {"main": config.get("model"), "worker": agents.get("default_subagent_model"), "advisor": None}
        efforts = {"main": config.get("model_reasoning_effort"),
                   "worker": agents.get("default_subagent_reasoning_effort"), "advisor": None}
        defaults = Settings()
        limit = agents.get("max_concurrent_threads_per_session", agents.get("max_threads", defaults.max_subagents))
        return cls(project, None, {k: v if isinstance(v, str) else "" for k, v in models.items()},
                   {k: v if v in EFFORTS else getattr(defaults, k + "_effort") for k, v in efforts.items()}, limit)

    def preview(self, models: dict[str, str], efforts: dict[str, str], limit: str) -> InstallPreview:
        if not limit.isdecimal() or not 1 <= int(limit) <= 16:
            raise WorkflowError("并发上限应为 1 到 16 之间的整数。")
        for role in ROLES:
            if not models[role]:
                raise WorkflowError(f"请填写{ROLES[role]}的模型 ID，或读取客户端模型列表。")
        settings = Settings(**{r + "_model": models[r] for r in ROLES},
                            **{r + "_effort": efforts[r] for r in ROLES}, max_subagents=int(limit))
        # Only changed manual selections should lose automatic CLI refresh on the next init.
        state = self.state or {}
        auto = tuple(r for r in state.get("auto_model_roles", []) if self.models[r] == models[r])
        auto_efforts = tuple(r for r in state.get("auto_effort_roles", []) if r in auto and self.efforts[r] == efforts[r])
        paths = [self.project / f for f in MANAGED_PATHS]
        assert_safe_paths(self.project, paths)
        inputs = {p: read_bytes(p) for p in paths}
        options = dict(expected_state=self.state, expected_files=inputs,
                       auto_model_roles=auto, auto_effort_roles=auto_efforts)
        lines = install(self.project, settings, dry_run=True, **options)
        return InstallPreview(self.project, settings, options, lines)


@dataclass(frozen=True)
class InstallPreview:
    project: Path
    settings: Settings
    options: dict
    lines: list[str]

    def apply(self):
        return install(self.project, self.settings, **self.options)


@dataclass(frozen=True)
class Timeline:
    main: str
    roles: dict
    origin: int
    span: int
    overlap: int
    wait: int
    baseline: str

    @classmethod
    def read(cls, path: Path, project: Path | None = None) -> Timeline:
        settings = None
        if project is not None:
            project = project.resolve()
            ensure_no_pending(project)
            assert_safe_paths(project, [project / ".codex/triad-state.json"])
            settings = _previous_settings(_read_state(project))
        result = verify_runtime(path, settings or Settings())
        roles = result["roles"]
        workers = [roles[r] for r in ("triad_explorer", "triad_researcher")]
        first = min(r["started_ms"] for r in workers)
        last = max(r["completed_ms"] for r in workers)
        overlap = min(r["completed_ms"] for r in workers) - max(r["started_ms"] for r in workers)
        advisor = roles["triad_architect"]
        return cls(result["root_model"], roles, first, advisor["completed_ms"] - first,
                   overlap, advisor["started_ms"] - last, "项目安装记录" if settings else "内置默认模型")
