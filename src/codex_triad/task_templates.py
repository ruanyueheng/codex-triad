"""Portable task templates. Only the edited template definition is persisted."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from uuid import uuid4

from .storage import assert_ordinary_files, atomic_write
from .workflow import MODES, WorkflowError


_FIELD = re.compile(r"\{\{([\w][\w -]{0,29})\}\}")
_FILE = re.compile(r"[0-9a-f]{32}\.json")
_FORMAT = "codex-triad.task-template.v1"
_MAX_BYTES = 64 * 1024


def _valid_text(value, limit, *, lines=False):
    return (isinstance(value, str) and 0 < len(value) <= limit and value.strip()
            and all(c.isprintable() or (lines and c in "\n\t") for c in value))


@dataclass(frozen=True)
class TaskTemplate:
    name: str
    mode: str
    body: str
    checks: tuple[str, ...]

    def __post_init__(self):
        if not _valid_text(self.name, 48):
            raise WorkflowError("请填写 1 到 48 字的模板名称。")
        if not isinstance(self.mode, str) or self.mode not in MODES:
            raise WorkflowError("请选择有效的协作方式。")
        if not _valid_text(self.body, 6000, lines=True):
            raise WorkflowError("请填写任务正文，最多 6000 字。")
        if (not isinstance(self.checks, tuple) or not 1 <= len(self.checks) <= 16
                or not all(_valid_text(check, 300) for check in self.checks)):
            raise WorkflowError("请填写 1 到 16 条验收标准，每条最多 300 字。")
        rest = _FIELD.sub("", self.pattern)
        if "{{" in rest or "}}" in rest or any(key != key.strip() for key in self.fields):
            raise WorkflowError("请用 {{字段名}} 标记填写项，名称最多 30 字，可用文字、数字、空格、下划线或短横线。")
        if len(self.fields) > 12:
            raise WorkflowError("一个模板最多支持 12 个不同的填写项。")

    @property
    def pattern(self) -> str:
        return self.body.strip() + "\n\n验收标准\n" + "\n".join(f"- {c.strip()}" for c in self.checks)

    @property
    def fields(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(_FIELD.findall(self.pattern)))

    def render(self, values: dict[str, str], *, preview=False) -> str:
        """Substitute once. Entered text is never interpreted as another field."""
        def substitute(match):
            key = match[1]
            value = values.get(key, "").strip()
            if not value:
                if preview:
                    return match[0]
                raise WorkflowError(f"请填写“{key}”。")
            if not _valid_text(value, 1000, lines=True):
                raise WorkflowError(f"“{key}”最多 1000 字，请去掉不可见字符。")
            return value

        return _FIELD.sub(substitute, self.pattern)

    def encode(self) -> bytes:
        data = {"format": _FORMAT, "name": self.name, "mode": self.mode,
                "body": self.body, "checks": self.checks}
        return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    @classmethod
    def read(cls, path: Path) -> TaskTemplate:
        if not path.is_file():
            raise WorkflowError("未找到模板文件。")
        with path.open("rb") as stream:
            raw = stream.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise WorkflowError("模板文件超过 64 KiB。")
        try:
            data = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, RecursionError) as exc:
            raise WorkflowError("无法解析模板，请使用 UTF-8 JSON 文件。") from exc
        if (not isinstance(data, dict) or set(data) != {"format", "name", "mode", "body", "checks"}
                or data["format"] != _FORMAT or not isinstance(data["checks"], list)):
            raise WorkflowError("请选择 Triad 导出的任务模板，检查格式版本与字段。")
        return cls(data["name"], data["mode"], data["body"], tuple(data["checks"]))

    def export(self, path: Path):
        if path.suffix.lower() != ".json":
            raise WorkflowError("请使用 .json 扩展名。")
        try:
            with path.open("xb") as stream:
                stream.write(self.encode())
        except FileExistsError as exc:
            raise WorkflowError("目标文件已存在，请换一个文件名。") from exc


EXAMPLES = (
    TaskTemplate("提交前审查", "review", "只读审查 {{模块}} 的改动，重点核对 {{关注点}}。",
                 ("按影响排序，每条问题附文件位置和复现条件。", "列出 {{模块}} 还缺少的测试和未能验证的部分。")),
    TaskTemplate("接口变更", "team", "调整 {{接口}} 以支持 {{新行为}}。先查明现有调用方式，再更新实现和文档。",
                 ("已有调用方保持兼容。", "为 {{新行为}} 补充正常和异常输入测试，报告实际结果。")),
    TaskTemplate("回归修复", "auto", "在 {{触发条件}} 下复现 {{问题}}，查明原因后修复。",
                 ("修复前能复现，修复后符合 {{预期行为}}。", "补充回归测试，说明验证范围。")),
)


def draft_template(mode: str, text: str) -> TaskTemplate:
    """Only recognize known section titles. Never reuse draft values or paths here."""
    sections = ("使用场景", "复现步骤", "约束条件", "影响范围", "测试范围", "注意事项")
    keys = {line.partition("：")[0].strip() for line in text.splitlines() if "：" in line}
    body = ["只读审查 {{审查对象}}。" if mode == "review" else "{{任务目标}}"]
    for key in sections:
        if key in keys:
            body.append(key + "：{{" + key + "}}")
    check = "预期结果" if "预期结果" in keys else "验收要求"
    return TaskTemplate("新建模板", mode, "\n".join(body), ("{{" + check + "}}",))


class TemplateLibrary:
    """Per-user library, intentionally separate from per-project drafts."""
    def __init__(self, home: Path | None = None):
        self.home = home or Path.home()
        self.folder = self.home / ".codex-triad" / "templates"

    def _path(self, key: str) -> Path:
        if not _FILE.fullmatch(key):
            raise WorkflowError("模板文件名无效。")
        target = self.folder / key
        assert_ordinary_files(self.home, [target])
        return target

    def entries(self) -> list[tuple[str, TaskTemplate | None]]:
        assert_ordinary_files(self.home, [self.folder / ".probe"])
        results = []
        for path in self.folder.glob("*.json"):
            if _FILE.fullmatch(path.name):
                try:
                    template = TaskTemplate.read(self._path(path.name))
                except (OSError, ValueError):
                    template = None
                results.append((path.name, template))
        return sorted(results, key=lambda pair: pair[1].name.casefold() if pair[1] else "")

    def save(self, template: TaskTemplate, key: str | None = None) -> str:
        path = self._path(key if key is not None else f"{uuid4().hex}.json")
        if any(other != key and item and item.name.casefold() == template.name.casefold()
               for other, item in self.entries()):
            raise WorkflowError("已有同名模板，请更换名称或编辑原模板。")
        atomic_write(path, template.encode())
        return path.name

    def remove(self, key: str):
        self._path(key).unlink(missing_ok=True)
