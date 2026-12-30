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

from .evidence import inspect_runtime, verify_runtime
from .git_status import GitChange, GIT_SCOPES, validate_selection
from .installer import _previous_settings, _read_state, install
from .storage import (MANAGED_PATHS, assert_ordinary_files, assert_safe_paths, atomic_write,
                      ensure_no_pending, read_bytes, read_text)
from .templates import EFFORTS, Settings
from .workflow import MODES, WorkflowError, project_files, task_command, task_prompt

ROLES = {"main": "主协调", "worker": "工作者", "advisor": "顾问"}
TEMPLATES = {
    "读懂项目": ("review", "请为第一次接手此项目的开发者写一份只读导览。\n\n"
             "1. 概括项目用途，列出运行入口、核心模块和测试位置。\n"
             "2. 选一条典型流程，从输入跟到输出，每一步注明文件和符号。\n"
             "3. 根据仓库文档给出最小运行与验证命令，标明未核实的部分。\n\n"
             "只阅读相关源码、测试和文档。不要修改文件、安装依赖或执行项目代码。"),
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
    git_scope: str | None = None
    git_changes: tuple[GitChange, ...] = ()

    def validate(self):
        if not self.text.strip():
            raise WorkflowError("请先写下任务，或选择一个快捷模板。")
        if any(field in self.text for field in PLACEHOLDERS):
            raise WorkflowError("请填写模板中方括号标出的内容。")
        if self.git_scope is None and self.git_changes:
            raise WorkflowError("Git 改动缺少审查范围，请重新选择。")
        if self.git_scope is not None and self.git_scope not in GIT_SCOPES:
            raise WorkflowError("Git 审查范围无效，请重新选择。")
        if self.git_scope is not None and self.mode != "review":
            raise WorkflowError("Git 改动选择仅用于只读审查模式。")
        if self.git_scope is not None and not self.git_changes:
            raise WorkflowError("Git 改动列表为空，请重新选择。")

    def prompt(self, project: Path) -> str:
        self.validate()
        return task_prompt(self.text.strip(), self.mode, project=project, files=self.files,
                           git_scope=self.git_scope, git_changes=self.git_changes)

    def command(self, project: Path) -> list[str]:
        self.validate()
        return task_command(project, self.text.strip(), self.mode, files=self.files,
                            git_scope=self.git_scope, git_changes=self.git_changes)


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
                scope = data.get("git_scope")
                raw_changes = data.get("git_changes", [])
                if not isinstance(raw_changes, list) or (scope is None and raw_changes):
                    raise ValueError
                changes = tuple(GitChange(**item) for item in raw_changes
                                if isinstance(item, dict) and set(item) ==
                                {"path", "index_status", "worktree_status", "old_path"})
                if len(changes) != len(raw_changes) or (scope is not None and scope not in GIT_SCOPES):
                    raise ValueError
                rows.append((data["saved"], path.name,
                             Task(data["text"], data["mode"], tuple(data["files"]), scope, changes)))
            except (OSError, ValueError, TypeError, RecursionError):
                rows.append(("", path.name, None))
        return sorted(rows, reverse=True)

    def remove(self, name):
        self._path(name).unlink(missing_ok=True)

    def remove_all(self) -> int:
        """Delete every recognized task draft for this project; leave unrelated files alone."""
        assert_ordinary_files(self.home, [self.folder / ".probe"])
        removed = 0
        for path in self.folder.glob("*.json"):
            if re.fullmatch(r"[0-9a-f]{32}\.json", path.name):
                self._path(path.name).unlink(missing_ok=True)
                removed += 1
        return removed

    def restore(self, task: Task) -> Task:
        # Revalidate even if a previous session accepted the paths.
        files = project_files(self.project, task.files) if task.files else ()
        if task.git_scope is not None:
            validate_selection(self.project, task.git_scope, task.git_changes)
        return Task(task.text, task.mode, files, task.git_scope, task.git_changes)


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

    @staticmethod
    def project_settings(project: Path | None):
        if project is None:
            return None
        project = project.resolve()
        ensure_no_pending(project)
        assert_safe_paths(project, [project / ".codex/triad-state.json"])
        return _previous_settings(_read_state(project))

    @classmethod
    def inspect(cls, path: Path, project: Path | None = None) -> dict:
        settings = cls.project_settings(project)
        inspection = inspect_runtime(path, settings or Settings())
        inspection["installed"] = settings is not None
        return inspection

    @classmethod
    def read(cls, path: Path, project: Path | None = None) -> Timeline:
        settings = cls.project_settings(project)
        return cls.from_verified(verify_runtime(path, settings or Settings()), settings is not None)

    @classmethod
    def from_verified(cls, result: dict, installed: bool) -> Timeline:
        roles = result["roles"]
        workers = [roles[r] for r in ("triad_explorer", "triad_researcher")]
        first = min(r["started_ms"] for r in workers)
        last = max(r["completed_ms"] for r in workers)
        overlap = min(r["completed_ms"] for r in workers) - max(r["started_ms"] for r in workers)
        advisor = roles["triad_architect"]
        return cls(result["root_model"], roles, first, advisor["completed_ms"] - first, overlap, advisor["started_ms"] - last,
                   "项目安装记录" if installed else "内置默认模型")

    def interval(self, key: str) -> tuple[int, int]:
        role = self.roles[key]
        return role["started_ms"] - self.origin, role["completed_ms"] - self.origin

    def markdown(self, *, example=False) -> str:
        # Only fixed labels and relative times may leave the viewer.
        heading = "### Codex Triad · Collaboration timeline"
        if example:
            heading += " (historical example, 2026-10-23)"
        lines = [heading, "", "Root turn completed. Role, model and timing checks passed.", "",
                 "| Role | Start | End | Duration |", "| --- | ---: | ---: | ---: |"]
        for key, name in (("triad_explorer", "Explorer"), ("triad_researcher", "Researcher"),
                          ("triad_architect", "Advisor")):
            start, end = self.interval(key)
            lines.append(f"| {name} | {start/1000:.3f} s | {end/1000:.3f} s | {(end-start)/1000:.3f} s |")
        lines.extend(["", f"Child span **{self.span/1000:.3f} s** · Worker overlap **{self.overlap/1000:.3f} s** "
                      f"· Gap before review **{self.wait/1000:.3f} s**", "",
                      "Based on supplied client records. Backend identity and task quality remain unverified."])
        return "\n".join(lines)
