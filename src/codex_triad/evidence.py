"""Validate supplied App Server records; no network or transcript scraping."""
import json
from pathlib import Path

from .templates import Settings

PACKAGE = Path(__file__).resolve().parent
EXAMPLE = PACKAGE / "examples/cli-runtime-20261023.json"
if PACKAGE.parent.name == "src":
    EXAMPLE = PACKAGE.parent.parent / "evaluation" / EXAMPLE.name


class EvidenceError(ValueError):
    pass


def verify_runtime(path: Path, settings: Settings = Settings()) -> dict:
    try:
        bundle = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as exc:
        raise EvidenceError(f"Runtime evidence rejected: {exc}") from exc
    return _verify_bundle(bundle, settings)


def _verify_bundle(bundle, settings: Settings) -> dict:
    try:
        if not isinstance(bundle, dict) or type(bundle.get("schema_version")) is not int or bundle.get("schema_version") != 1:
            raise ValueError("Expected evidence schema_version 1")
        root = bundle["root"]
        root_id = root["thread"]["id"]
        if not isinstance(root_id, str) or not root_id or root.get("model") != settings.main_model:
            raise ValueError("Root ID/model missing or inconsistent")
        children = bundle["children"]["data"]
        notifications = bundle["notifications"]
        if not isinstance(children, list) or not isinstance(notifications, list):
            raise ValueError("children.data and notifications must be arrays")
        roles = {}
        for child in children:
            role = child.get("agentRole")
            if role not in ("triad_explorer", "triad_researcher", "triad_architect"):
                continue
            if role in roles:
                raise ValueError(f"Duplicate role: {role}")
            parent = child.get("parentThreadId") or child.get("source", {}).get("subAgent", {}).get("thread_spawn", {}).get("parent_thread_id")
            target = settings.advisor_model if role == "triad_architect" else settings.worker_model
            if parent != root_id or child.get("model") != target:
                raise ValueError(f"Parent/model mismatch: {role}")
            child_id = child["id"]
            if not isinstance(child_id, str) or not child_id or child_id == root_id:
                raise ValueError(f"Invalid child ID: {role}")
            roles[role] = {"thread_id": child_id, "model": target, "started_ms": None, "completed_ms": None}
        if len(roles) != 3 or len({v["thread_id"] for v in roles.values()}) != 3:
            raise ValueError("Three distinct role threads are required")
        by_id = {v["thread_id"]: v for v in roles.values()}
        endings = [e.get("params", {}).get("turn", {}) for e in notifications
                   if e.get("method") == "turn/completed" and e.get("params", {}).get("threadId") == root_id]
        if len(endings) != 1 or endings[0].get("status") != "completed":
            raise ValueError("Exactly one successful root turn completion is required")
        turn_id = endings[0].get("id")
        if not isinstance(turn_id, str) or not turn_id:
            raise ValueError("Root turn ID is missing")
        for event in notifications:
            params = event.get("params", {})
            if params.get("threadId") != root_id or params.get("turnId") != turn_id:
                continue
            if event.get("method") not in ("item/started", "item/completed"):
                continue
            item = params.get("item", {})
            if item.get("type") != "subAgentActivity" or item.get("agentThreadId") not in by_id:
                continue
            record = by_id[item["agentThreadId"]]
            kind = item.get("kind")
            if kind == "interrupted":
                raise ValueError("Missing or invalid lifecycle: interrupted child")
            if kind not in ("started", "completed"):
                continue
            moment = params.get("startedAtMs", params.get("completedAtMs"))
            if type(moment) is not int or not 0 <= moment < 2**63:
                raise ValueError("Activity timestamps must be nonnegative 64-bit integers")
            if kind == "started" and item.get("model") != record["model"]:
                raise ValueError("Activity model differs from thread metadata")
            key = kind + "_ms"
            record[key] = moment if record[key] is None else min(record[key], moment)
        for role, record in roles.items():
            if record["started_ms"] is None or record["completed_ms"] is None or record["started_ms"] > record["completed_ms"]:
                raise ValueError(f"Missing or invalid lifecycle: {role}")
        workers = [roles[n] for n in ("triad_explorer", "triad_researcher")]
        if max(v["started_ms"] for v in workers) >= min(v["completed_ms"] for v in workers):
            raise ValueError("Worker execution did not overlap")
        if roles["triad_architect"]["started_ms"] < max(v["completed_ms"] for v in workers):
            raise ValueError("Advisor started before workers completed")
        return {"status": "PASS", "root_thread_id": root_id, "root_model": root["model"],
                "roles": roles, "model_evidence": "CLIENT_RUNTIME", "backend_identity": "UNKNOWN",
                "notice": "Validates supplied protocol records, not their authenticity or account-wide availability."}
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise EvidenceError(f"Runtime evidence rejected: {exc}") from exc


_TASK_STATES = {
    "completed": "COMPLETED",
    "failed": "FAILED",
    "interrupted": "INTERRUPTED",
    "inprogress": "IN_PROGRESS",
    "in_progress": "IN_PROGRESS",
    "running": "IN_PROGRESS",
}
_INCOMPLETE_REASONS = (
    "Three distinct role threads are required",
    "Missing or invalid lifecycle",
    "Worker execution did not overlap",
    "Advisor started before workers completed",
)


def inspect_runtime(path: Path, settings: Settings | None = Settings()) -> dict:
    """Report task outcome separately from whether its collaboration was verified.

    This is a presentation helper: strict verification remains in ``verify_runtime``
    and the CLI continues to reject any evidence that does not meet its full contract.
    """
    try:
        bundle = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as exc:
        return _invalid_record(exc)
    return inspect_bundle(bundle, settings)


def _invalid_record(exc):
    return {"task_status": "UNKNOWN", "collaboration_status": "INVALID",
            "detail": "无法从所选文件确认主回合状态或验证协作记录。",
            "reason": f"Runtime evidence rejected: {exc}", "verification": None}


def inspect_bundle(bundle: dict, settings: Settings | None) -> dict:
    """Inspect the same metadata snapshot used for live replay and file import."""
    try:
        if not isinstance(bundle, dict) or type(bundle.get("schema_version")) is not int or bundle.get("schema_version") != 1:
            raise ValueError("Expected evidence schema_version 1")
        root = bundle["root"]
        root_id = root["thread"]["id"]
        if not isinstance(root_id, str) or not root_id:
            raise ValueError("Root thread ID is missing")
        notifications = bundle["notifications"]
        if not isinstance(notifications, list):
            raise ValueError("notifications must be an array")
        endings = []
        for event in notifications:
            if not isinstance(event, dict) or event.get("method") != "turn/completed":
                continue
            params = event.get("params")
            if not isinstance(params, dict) or params.get("threadId") != root_id:
                continue
            turn = params.get("turn")
            if isinstance(turn, dict):
                endings.append(turn)
        if len(endings) != 1:
            raise ValueError("Exactly one root turn completion is required")
        status = endings[0].get("status")
        if not isinstance(status, str):
            raise ValueError("Root turn status is missing")
        task_status = _TASK_STATES.get(status.lower(), "UNKNOWN")
        if task_status != "COMPLETED":
            return {"task_status": task_status, "collaboration_status": "NOT_CHECKED",
                    "detail": f"主回合状态为 {status}；未将其解释为协作验证结果。", "verification": None}
        if settings is None:
            return {"task_status": task_status, "collaboration_status": "NOT_CHECKED",
                    "detail": "主回合已完成，但项目模型分配不可用，无法核对角色与模型。",
                    "verification": None}
        try:
            # Keep the outcome, chart and exported summary on the same file snapshot.
            result = _verify_bundle(bundle, settings)
        except EvidenceError as exc:
            message = str(exc)
            reason = next((part for part in _INCOMPLETE_REASONS if part in message), None)
            if reason == _INCOMPLETE_REASONS[0]:
                children_info = bundle.get("children")
                children = children_info.get("data", []) if isinstance(children_info, dict) else []
                if not isinstance(children, list):
                    children = []
                roles = {child.get("agentRole") for child in children
                         if isinstance(child, dict) and child.get("agentRole") in
                         ("triad_explorer", "triad_researcher", "triad_architect")}
                collaboration = "NOT_OBSERVED" if not roles else "INCOMPLETE"
            else:
                collaboration = "INCOMPLETE" if reason else "INVALID"
            detail = {
                "NOT_OBSERVED": "主回合已完成，但记录没有已观察到的 Triad 角色线程；可能未委派，也可能没有采集到子线程事件。",
                "INCOMPLETE": "主回合已完成，但角色数量、生命周期或预期执行顺序记录不完整。",
                "INVALID": "主回合已完成，但记录与项目模型分配或证据格式不匹配。",
            }[collaboration]
            return {"task_status": task_status, "collaboration_status": collaboration,
                    "detail": detail, "verification": None, "reason": message}
        return {"task_status": task_status, "collaboration_status": "PASS",
                "detail": "三种角色线程和时序均通过离线核验。", "verification": result}
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        return _invalid_record(exc)
