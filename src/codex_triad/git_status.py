"""Read local Git changes without uploading file contents or invoking a shell."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess

from .storage import InstallationError, assert_ordinary_files


GIT_SCOPES = ("all", "staged", "working")
SCOPE_LABELS = {
    "all": "全部改动",
    "staged": "已暂存",
    "working": "未暂存 / 未跟踪",
}


class GitStatusError(ValueError):
    """The project cannot provide a trustworthy local Git status."""


@dataclass(frozen=True)
class GitChange:
    """One path reported by ``git status --porcelain=v1 -z``."""

    path: str
    index_status: str
    worktree_status: str
    old_path: str | None = None

    def __post_init__(self):
        _relative_name(self.path)
        if (not isinstance(self.index_status, str) or len(self.index_status) != 1
                or self.index_status not in " MADRCUT?"):
            raise GitStatusError("Git 索引状态无效。")
        if (not isinstance(self.worktree_status, str) or len(self.worktree_status) != 1
                or self.worktree_status not in " MADRCUT?"):
            raise GitStatusError("Git 工作区状态无效。")
        rename = self.index_status in "RC" or self.worktree_status in "RC"
        if rename:
            if self.old_path is None:
                raise GitStatusError("Git 的重命名记录缺少原路径。")
            _relative_name(self.old_path)
        elif self.old_path is not None:
            raise GitStatusError("Git 状态包含多余的原路径。")
        if "?" in (self.index_status, self.worktree_status) and (self.index_status, self.worktree_status) != ("?", "?"):
            raise GitStatusError("Git 的未跟踪状态无效。")

    @property
    def status(self) -> str:
        return self.index_status + self.worktree_status

    @property
    def is_staged(self) -> bool:
        return self.index_status not in (" ", "?")

    @property
    def is_working(self) -> bool:
        return self.worktree_status != " "

    @property
    def display(self) -> str:
        if self.old_path:
            return f"{self.status}  {self.old_path}  →  {self.path}"
        return f"{self.status}  {self.path}"


def _relative_name(name: str) -> str:
    if not isinstance(name, str) or not name or not name.isprintable():
        raise GitStatusError("Git 返回了无法显示的文件名。")
    path = Path(name)
    if path.anchor or ".." in path.parts or not path.parts:
        raise GitStatusError("Git 返回了项目目录之外的路径。")
    return path.as_posix()


def parse_status(output: str, prefix: str = "") -> tuple[GitChange, ...]:
    """Parse NUL-delimited porcelain v1, including its separate rename source."""
    def local_path(name: str) -> str:
        if not name.startswith(prefix):
            raise GitStatusError("Git 返回了项目目录之外的路径。")
        return _relative_name(name[len(prefix):])

    parts = output.split("\0")
    changes: list[GitChange] = []
    index = 0
    while index < len(parts) and parts[index]:
        entry = parts[index]
        if len(entry) < 4 or entry[2] != " ":
            raise GitStatusError("无法解析 Git 状态记录。")
        index_status, worktree_status = entry[:2]
        path = local_path(entry[3:])
        old_path = None
        if index_status in ("R", "C") or worktree_status in ("R", "C"):
            if index + 1 >= len(parts) or not parts[index + 1]:
                raise GitStatusError("Git 的重命名记录缺少原路径。")
            old_path = local_path(parts[index + 1])
            index += 1
        changes.append(GitChange(path, index_status, worktree_status, old_path))
        index += 1
    return tuple(changes)


def _git_output(project: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=project,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            timeout=10,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitStatusError("无法读取 Git 状态，请确认已安装 Git。") from exc
    if result.returncode:
        detail = (result.stderr or "").strip()
        if "not a git repository" in detail.lower():
            raise GitStatusError("当前项目不是 Git 仓库。")
        raise GitStatusError(f"读取 Git 状态失败：{detail[:220] or '未知错误'}")
    return result.stdout


def list_changes(project: Path) -> tuple[GitChange, ...]:
    """Return status metadata relative to the selected project, including in a monorepo."""
    project = project.resolve()
    if not project.is_dir():
        raise GitStatusError("项目目录不存在。")
    # Porcelain paths stay root-relative even when the pathspec limits the result.
    prefix = _git_output(project, "rev-parse", "--show-prefix").removesuffix("\n")
    return parse_status(_git_output(project, "--no-optional-locks", "status", "--porcelain=v1", "-z",
                                    "--untracked-files=all", "--", "."), prefix)


def index_snapshot(project: Path, changes: tuple[GitChange, ...]) -> str:
    """Include index object IDs, so a second git add cannot hide behind the same XY status."""
    names = [c.path for c in changes if c.index_status != "?"]
    if not names:
        return ""
    return _git_output(project, "--literal-pathspecs", "ls-files", "--stage", "-z", "--", *names)


def in_scope(change: GitChange, scope: str) -> bool:
    if scope not in GIT_SCOPES:
        raise GitStatusError(f"未知的 Git 改动范围：{scope}")
    if scope == "staged":
        return change.is_staged
    if scope == "working":
        return change.is_working
    return change.is_staged or change.is_working


def select_changes(project: Path, scope: str) -> tuple[GitChange, ...]:
    """List the current paths that belong to a user-visible review scope."""
    return tuple(change for change in list_changes(project) if in_scope(change, scope))


def validate_selection(project: Path, scope: str, changes: tuple[GitChange, ...]) -> tuple[GitChange, ...]:
    """Recheck a selected scope and exact statuses immediately before prompt creation."""
    if scope not in GIT_SCOPES:
        raise GitStatusError(f"未知的 Git 改动范围：{scope}")
    if not changes:
        raise GitStatusError("请至少选择一项 Git 改动。")
    current = {change.path: change for change in list_changes(project)}
    for expected in changes:
        actual = current.get(expected.path)
        if actual != expected or not in_scope(actual, scope):
            raise GitStatusError(f"Git 改动范围已变化，请重新选择：{expected.display}")
    paths = [project / change.path for change in changes]
    paths.extend(project / change.old_path for change in changes if change.old_path)
    try:
        assert_ordinary_files(project, paths)
    except InstallationError as exc:
        raise GitStatusError(f"所选 Git 改动包含链接、共享文件或不安全路径：{exc}") from exc
    return changes
