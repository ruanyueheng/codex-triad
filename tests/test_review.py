"""Exercise the monitored review without credentials, external calls or a real model."""
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch

from codex_triad.evidence import EXAMPLE, verify_runtime
from codex_triad.installer import install
from codex_triad.review import Finding, ReviewPlan, parse_answer, repair_task, run_review
from codex_triad.templates import Settings
from codex_triad.workbench import Drafts, Task, Timeline
from codex_triad.workflow import WorkflowError


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.project = self.home / "项目"
        self.project.mkdir()
        (self.project / "one.py").write_text("private file contents")
        (self.project / "other.py").touch()
        self.task = Task("private prompt", "review", ("one.py",))
        self.finding = Finding("one.py", "private finding", "empty input", "returns an empty list")
        self.answer = json.dumps({"summary": "private summary", "findings": [asdict(self.finding)]})
        data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.root = data["root"]["thread"]["id"]
        self.children = data["children"]["data"]
        self.events = data["notifications"]
        self.turn = self.events[-1]["params"]["turn"]
        self.turn["items"][0]["text"] = self.answer
        self.started = dict(data["root"], cwd=str(self.project), approvalPolicy="never",
                            sandbox={"type": "readOnly", "networkAccess": False})
        self.started["thread"]["ephemeral"] = True
        self.stop = Event()
        self.history = []
        self.client = Mock(events=[])
        self.calls = {}

        def call(method, params, **kw):
            self.calls[method] = params
            if method == "thread/read":
                return {"thread": next(c for c in self.children if c["id"] == params["threadId"])}
            return {"initialize": {}, "thread/start": self.started, "turn/start": {"turn": {"id": self.turn["id"]}},
                    "turn/interrupt": {}}[method]

        self.client.call.side_effect = call
        self.enterContext(patch("codex_triad.review.Client", return_value=self.client))
        self.enterContext(patch("codex_triad.review.codex_command", return_value=["fake-codex"]))

    def review(self, *, installed=True):
        if installed:
            install(self.project, Settings())
        plan = ReviewPlan.create(self.project, self.task)
        return run_review(plan, self.stop, self.history.append)

    def test_live_review_uses_exact_turn_and_exports_only_protocol_metadata(self):
        early = [{"method": "thread/started", "params": {"thread": dict(t, preview="private preview")}}
                 for t in self.children]
        self.events[0]["params"]["item"]["extra"] = "private message"
        self.client.events = early + self.events
        result = self.review()
        self.assertIn("private prompt", self.calls["turn/start"]["input"][0]["text"])
        self.assertNotIn("private file contents", self.calls["turn/start"]["input"][0]["text"])
        self.assertEqual(self.calls["turn/start"]["sandboxPolicy"], {"type": "readOnly", "networkAccess": False})
        self.assertEqual(self.calls["thread/start"]["approvalPolicy"], "never")
        self.assertTrue(self.calls["thread/start"]["ephemeral"])
        self.assertEqual(self.calls["turn/start"]["outputSchema"]["required"], ["summary", "findings"])
        self.client.receive.assert_not_called()
        self.client.close.assert_called_once()
        self.assertNotIn("thread/list", self.calls)
        self.assertNotIn("thread/read", self.calls)
        self.assertEqual(result.inspection["collaboration_status"], "PASS")
        self.assertEqual([state for _, state in self.history[-1]], ["completed"] * 3)
        self.assertEqual(len(self.history), 7)
        self.assertEqual(result.findings, (self.finding,))
        self.assertEqual(result.summary, "private summary")
        self.assertFalse(list(self.home.glob("*.json")))
        path = self.home / "review.json"
        result.save_record(self.project, path)
        for text in ("private", "agentPath", "one.py", "agentMessage", "questions", "items", "message"):
            self.assertNotIn(text, path.read_text())
        self.assertEqual(verify_runtime(path), result.inspection["verification"])
        self.assertEqual(Timeline.read(path, self.project).overlap, 2746)
        with self.assertRaises(FileExistsError):
            result.save_record(self.project, path)
        with self.assertRaises(WorkflowError):
            result.save_record(self.project, self.project / "record.json")

    def test_missing_thread_notifications_only_query_observed_children_without_turns(self):
        self.client.receive.side_effect = self.events
        result = self.review()
        reads = [c.args[1] for c in self.client.call.call_args_list if c.args[0] == "thread/read"]
        self.assertEqual({read["threadId"] for read in reads}, {c["id"] for c in self.children})
        self.assertTrue(all(read["includeTurns"] is False for read in reads))
        self.assertEqual(result.inspection["collaboration_status"], "PASS")

    def test_mismatched_model_preserves_completed_turn_and_findings_without_a_pass(self):
        self.children[0]["model"] = "unexpected"
        self.client.receive.side_effect = self.events
        result = self.review()
        self.assertEqual(result.inspection["task_status"], "COMPLETED")
        self.assertEqual(result.inspection["collaboration_status"], "INVALID")
        self.assertEqual(result.findings, (self.finding,))

    def test_main_model_fallback_stops_before_generating(self):
        self.started["model"] = "unrequested-model"
        with self.assertRaisesRegex(WorkflowError, "主模型"):
            self.review()
        self.assertNotIn("turn/start", self.calls)

    def test_interrupted_child_is_not_masked_by_later_completion(self):
        import copy
        interrupted = copy.deepcopy(self.events[0])
        interrupted["params"]["item"]["kind"] = "interrupted"
        self.client.receive.side_effect = [self.events[0], interrupted, *self.events[1:]]
        result = self.review()
        self.assertEqual(result.inspection["task_status"], "COMPLETED")
        self.assertEqual(result.inspection["collaboration_status"], "INCOMPLETE")

    def test_unconfigured_project_and_unobserved_roles_do_not_produce_pass(self):
        for installed in (False, True):
            with self.subTest(installed=installed):
                self.client.receive.side_effect = [self.events[-1]]
                result = self.review(installed=installed)
                self.assertEqual(result.inspection["task_status"], "COMPLETED")
                self.assertEqual(result.inspection["collaboration_status"], "NOT_OBSERVED" if installed else "NOT_CHECKED")
                if not installed:
                    self.assertNotIn("model", self.calls["thread/start"])
                    self.assertIn("without delegation", self.calls["turn/start"]["input"][0]["text"])

    def test_failed_turn_does_not_unlock_findings(self):
        self.turn["status"] = "failed"
        self.client.receive.side_effect = self.events
        result = self.review()
        self.assertEqual(result.inspection["task_status"], "FAILED")
        self.assertEqual(result.inspection["collaboration_status"], "NOT_CHECKED")
        self.assertFalse(result.findings)

    def test_mismatched_sandbox_directory_or_retention_blocks_prompt(self):
        for key, value in (("sandbox", {"type": "workspaceWrite"}), ("sandbox", {"type": "readOnly", "networkAccess": True}),
                           ("cwd", str(self.home)), ("approvalPolicy", "on-request"), ("thread", {"ephemeral": False})):
            with self.subTest(key=key), patch.dict(self.started, {key: value}), self.assertRaises(WorkflowError):
                self.review(installed=False)
            self.assertNotIn("turn/start", self.calls)
        self.assertEqual(self.client.close.call_count, 5)

    def test_interactive_request_disconnect_and_timeout_interrupt_current_turn(self):
        for event, error in (({"id": 1, "method": "item/commandExecution/requestApproval"}, PermissionError),
                             (RuntimeError("disconnected"), RuntimeError), (TimeoutError(), TimeoutError)):
            self.client.receive.side_effect = [event]
            self.calls.clear()
            with self.subTest(error=error), self.assertRaises(error):
                self.review(installed=False)
            self.assertEqual(self.calls["turn/interrupt"], {"threadId": self.root, "turnId": self.turn["id"]})
        self.assertEqual(self.client.close.call_count, 3)

    def test_cancel_interrupts_without_drain_or_retry(self):
        def receive():
            self.stop.set()
            return self.events[0]
        self.client.receive.side_effect = receive
        with self.assertRaises(InterruptedError):
            self.review(installed=False)
        self.assertIn("turn/interrupt", self.calls)
        self.client.close.assert_called_once()
        self.client.receive.assert_called_once()

    def test_invalid_output_cannot_silently_become_a_clean_review(self):
        for answer in ("", "plain report", "null", '{"summary":"s","findings":[{}]}',
                       '{"summary":"s","findings":[{"path":1}]}'):
            summary, items = parse_answer(answer)
            self.assertIn("未收到可解析", summary)
            self.assertFalse(items)

    def test_repair_is_separate_and_bound_to_current_project_and_scope(self):
        plan = ReviewPlan.create(self.project, self.task)
        fix = repair_task(self.project, (self.finding,), plan)
        self.assertEqual(fix.files, ("one.py",))
        self.assertEqual(fix.mode, "auto")
        self.assertIsNone(fix.git_scope)
        self.assertIn("private finding", fix.text)
        self.assertIn("returns an empty list", fix.text)
        self.assertNotIn(self.task.text, fix.text)
        self.assertFalse(Drafts(self.project, self.home).entries())
        for path in ("other.py", "../one.py", "absent.py", ""):
            with self.subTest(path=path), self.assertRaises(WorkflowError):
                repair_task(self.project, (Finding(path, "issue", "", "pass"),), plan)
        with self.assertRaises(WorkflowError):
            repair_task(self.home, (self.finding,), plan)
        (self.project / "one.py").write_text("changed")
        with self.assertRaisesRegex(WorkflowError, "已变化"):
            repair_task(self.project, (self.finding,), plan)
        with self.assertRaisesRegex(WorkflowError, "已变化"):
            run_review(plan, self.stop, self.history.append)
        self.assertNotIn("turn/start", self.calls)

    def test_repair_requires_explicit_complete_selection(self):
        for selection in ((), (Finding("one.py", "", "", "expected"),), (Finding("one.py", "issue", "", ""),)):
            with self.subTest(selection=selection), self.assertRaises(WorkflowError):
                repair_task(self.project, selection)
        with self.assertRaises(WorkflowError):
            ReviewPlan.create(self.project, Task("implement", "team"))
