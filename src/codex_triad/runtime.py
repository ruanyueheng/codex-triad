"""Collect one App Server turn. Only the metadata allowlist may enter evidence."""
from collections import deque
import queue
import time

from .templates import AGENT_NAMES


def _text(value):
    return value if isinstance(value, str) and value.isprintable() and len(value) <= 256 else None


def _child(thread):
    return {key: _text(thread.get(key)) for key in ("id", "agentRole", "model", "parentThreadId")}


def observe_turn(client, started, turn_id, *, timeout, cancel=None, progress=None):
    """Drain early notifications before reading the stream. Keep final text in memory only."""
    root_id = started["thread"]["id"]
    root = {"model": _text(started.get("model")), "thread": {"id": root_id}}
    if not _text(root_id) or not _text(turn_id):
        raise ValueError("Invalid thread or turn ID")
    deadline = time.monotonic() + timeout
    pending = deque(client.events)
    client.events.clear()
    notifications, children, activity = [], {}, {}
    answer = ""
    while True:
        if cancel is not None and cancel.is_set():
            raise InterruptedError("Review cancelled")
        if time.monotonic() >= deadline:
            raise TimeoutError("turn/completed")
        try:
            event = pending.popleft() if pending else client.receive()
        except queue.Empty:
            continue
        method = event.get("method")
        params = event.get("params", {})
        if method and "id" in event:
            raise PermissionError("Interactive request declined")
        if method == "thread/started":
            child = _child(params["thread"])
            if child["parentThreadId"] == root_id and child["id"]:
                children[child["id"]] = child
        if params.get("threadId") != root_id:
            continue
        if method == "turn/completed":
            turn = params["turn"]
            if turn.get("id") != turn_id:
                continue
            status = _text(turn.get("status"))
            notifications.append({"method": method, "params": {"threadId": root_id,
                                  "turn": {"id": turn_id, "status": status}}})
            for item in turn.get("items", []):
                if item.get("type") == "agentMessage" and item.get("phase") in (None, "final_answer"):
                    answer = item.get("text", "")
            break
        if params.get("turnId") != turn_id or method not in ("item/started", "item/completed"):
            continue
        item = params["item"]
        if item.get("type") == "agentMessage" and method == "item/completed" and item.get("phase") in (None, "final_answer"):
            answer = item.get("text", "")
        if item.get("type") != "subAgentActivity" or item.get("kind") not in ("started", "completed", "interrupted"):
            continue
        ident = _text(item.get("agentThreadId"))
        if not ident or ident == root_id:
            raise ValueError("Invalid activity ID")
        stamp = "startedAtMs" if method == "item/started" else "completedAtMs"
        moment = params.get(stamp)
        kind = item["kind"]
        record = {"type": "subAgentActivity", "kind": kind, "agentThreadId": ident, "model": _text(item.get("model"))}
        notifications.append({"method": method, "params": {"threadId": root_id, "turnId": turn_id,
                              "item": record, stamp: moment if type(moment) is int else None}})
        if activity.get(ident) != kind:
            activity[ident] = kind
            if progress:
                progress(tuple((children.get(key, {}).get("agentRole"), state) for key, state in activity.items()))

    if started["thread"].get("ephemeral"):
        # Temporary children may never appear in thread/list. Read only observed IDs.
        for ident in activity.keys() - children.keys():
            try:
                thread = client.call("thread/read", {"threadId": ident, "includeTurns": False},
                                     cancel=cancel, timeout=5)["thread"]
            except (RuntimeError, TimeoutError, KeyError):
                continue  # A missing child cannot pass verification. Preserve the root outcome.
            if thread.get("id") == ident:
                children[ident] = _child(thread)
    else:
        listed = client.call("thread/list", {"parentThreadId": root_id, "limit": 100,
                                             "sourceKinds": ["subAgentThreadSpawn", "subAgent"]})
        for thread in listed["data"]:
            if thread.get("parentThreadId") == root_id:
                children[thread["id"]] = _child(thread)
    roles = [child for child in children.values() if child["agentRole"] in AGENT_NAMES]
    bundle = {"schema_version": 1, "root": root, "children": {"data": roles}, "notifications": notifications}
    return bundle, answer if status == "completed" and isinstance(answer, str) else ""
