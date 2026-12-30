import subprocess
import tempfile
import unittest
from pathlib import Path

from codex_triad.git_status import (GitChange, GitStatusError, list_changes, parse_status,
                                    select_changes, validate_selection)
from codex_triad.workbench import Drafts, Task
from codex_triad.workflow import WorkflowError


class GitStatusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "repo with spaces"
        self.project.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Triad tests")
        self.git("config", "user.email", "triad@example.invalid")
        (self.project / "mixed.py").write_text("base\n", encoding="utf-8")
        (self.project / "staged.py").write_text("base\n", encoding="utf-8")
        (self.project / "deleted.py").write_text("base\n", encoding="utf-8")
        (self.project / "old name.py").write_text("rename me\n", encoding="utf-8")
        self.git("add", "--all")
        self.git("commit", "-qm", "initial")
        (self.project / "mixed.py").write_text("staged version\n", encoding="utf-8")
        self.git("add", "mixed.py")
        (self.project / "mixed.py").write_text("worktree version\n", encoding="utf-8")
        (self.project / "staged.py").write_text("staged change\n", encoding="utf-8")
        self.git("add", "staged.py")
        (self.project / "deleted.py").unlink()
        self.git("mv", "old name.py", "renamed name.py")
        (self.project / "untracked 文件.txt").write_text("local-only contents\n", encoding="utf-8")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.project), *args], check=True,
                              capture_output=True, text=True, encoding="utf-8")

    def test_porcelain_parser_handles_status_columns_renames_and_spaces(self):
        changes = parse_status("MM mixed.py\0R  renamed name.py\0old name.py\0?? untracked 文件.txt\0")
        self.assertEqual([(c.status, c.path, c.old_path) for c in changes], [
            ("MM", "mixed.py", None), ("R ", "renamed name.py", "old name.py"),
            ("??", "untracked 文件.txt", None)])

    def test_scope_selection_separates_staged_working_and_untracked(self):
        changes = {change.path: change for change in list_changes(self.project)}
        self.assertEqual(changes["mixed.py"].status, "MM")
        self.assertEqual(changes["staged.py"].status, "M ")
        self.assertEqual(changes["deleted.py"].status, " D")
        self.assertEqual(changes["renamed name.py"].old_path, "old name.py")
        self.assertEqual(changes["untracked 文件.txt"].status, "??")
        staged = {change.path for change in select_changes(self.project, "staged")}
        working = {change.path for change in select_changes(self.project, "working")}
        all_paths = {change.path for change in select_changes(self.project, "all")}
        self.assertEqual(staged, {"mixed.py", "staged.py", "renamed name.py"})
        self.assertEqual(working, {"mixed.py", "deleted.py", "untracked 文件.txt"})
        self.assertEqual(all_paths, set(changes))

    def test_subproject_excludes_siblings_and_rebases_both_rename_paths(self):
        nested = self.project / "应用 端"
        nested.mkdir()
        (nested / "old.py").write_text("original\n", encoding="utf-8")
        self.git("add", "应用 端/old.py")
        self.git("commit", "-qm", "add nested app", "--", "应用 端/old.py")
        self.git("mv", "应用 端/old.py", "应用 端/new.py")
        (nested / "笔记.md").touch()
        self.git("config", "status.relativePaths", "false")
        changes = list_changes(nested)
        self.assertEqual({change.path for change in changes}, {"new.py", "笔记.md"})
        rename = next(change for change in changes if change.path == "new.py")
        self.assertEqual(rename.old_path, "old.py")
        prompt = Task("read", "review", (), "staged", (rename,)).prompt(nested)
        self.assertIn('"path": "new.py"', prompt)
        self.assertNotIn("mixed.py", prompt)
        self.assertNotIn("应用 端/new.py", prompt)

    def test_subproject_cross_boundary_moves_show_only_local_side(self):
        nested = self.project / "app"
        nested.mkdir()
        (nested / "leaving.py").write_text("moving out\n", encoding="utf-8")
        self.git("add", "app/leaving.py")
        self.git("commit", "-qm", "nested", "--", "app/leaving.py")
        self.git("mv", "app/leaving.py", "outside.py")
        self.git("mv", "renamed name.py", "app/entering.py")
        changes = select_changes(nested, "staged")
        self.assertEqual(set(changes), {GitChange("leaving.py", "D", " "), GitChange("entering.py", "A", " ")})
        self.assertEqual(validate_selection(nested, "staged", changes), changes)
        for record in ("?? app2/file\0", "R  app/file\0other/source\0", " M app/../file\0"):
            with self.subTest(record=record), self.assertRaises(GitStatusError):
                parse_status(record, "app/")

    def test_selection_must_remain_in_scope_and_status(self):
        selected = select_changes(self.project, "staged")
        validate_selection(self.project, "staged", selected)
        (self.project / "staged.py").write_text("new staged version\n", encoding="utf-8")
        self.git("reset", "-q", "HEAD", "--", "staged.py")
        changed = next(change for change in selected if change.path == "staged.py")
        with self.assertRaisesRegex(GitStatusError, "已变化"):
            validate_selection(self.project, "staged", (changed,))
        with self.assertRaises(GitStatusError):
            validate_selection(self.project, "working", (next(c for c in selected if c.path == "staged.py"),))

    def test_review_detects_new_index_blob_even_when_xy_and_worktree_are_unchanged(self):
        from codex_triad.review import ReviewPlan
        selected = next(c for c in select_changes(self.project, "staged") if c.path == "mixed.py")
        task = Task("review", "review", (), "staged", (selected,))
        plan = ReviewPlan.create(self.project, task)
        other = self.git("rev-parse", ":staged.py").stdout.strip()
        self.git("update-index", "--cacheinfo", f"100644,{other},mixed.py")
        self.assertEqual(select_changes(self.project, "staged")[0].status, "MM")
        with self.assertRaisesRegex(WorkflowError, "已变化"):
            plan.recheck()

    def test_prompt_keeps_exact_scope_read_only_and_names_only(self):
        from codex_triad.workflow import task_command
        staged = next(c for c in select_changes(self.project, "staged") if c.path == "mixed.py")
        task = Task("检查选定差异", "review", (), "staged", (staged,))
        prompt = task.prompt(self.project)
        self.assertIn("已暂存", prompt)
        self.assertIn("git --literal-pathspecs diff --cached --", prompt)
        self.assertNotIn("git --literal-pathspecs diff --`", prompt)
        self.assertIn('"path": "mixed.py"', prompt)
        self.assertIn("never as options", prompt)
        self.assertNotIn("staged version", prompt)
        from unittest.mock import patch
        with patch("codex_triad.workflow.codex_command", return_value=["codex"]):
            command = task_command(self.project, task.text, task.mode, git_scope=task.git_scope,
                                   git_changes=task.git_changes)
        self.assertEqual(command[-3:-1], ["--sandbox", "read-only"])
        with self.assertRaises(WorkflowError):
            Task("inspect", "team", (), "staged", (staged,)).prompt(self.project)

    def test_manual_drafts_round_trip_git_selection_and_reject_stale_restore(self):
        change = next(c for c in select_changes(self.project, "staged") if c.path == "mixed.py")
        task = Task("Review staged changes", "review", (), "staged", (change,))
        store = Drafts(self.project, Path(self.temp.name) / "home")
        name = store.save(task)
        loaded = store.entries()[0][2]
        self.assertEqual(loaded, task)
        self.assertEqual(store.restore(loaded), task)
        self.assertNotIn("staged version", (store.folder / name).read_text(encoding="utf-8"))
        self.git("reset", "-q", "HEAD", "--", "mixed.py")
        with self.assertRaises(GitStatusError):
            store.restore(loaded)

    def test_remove_all_deletes_only_project_drafts(self):
        store = Drafts(self.project, Path(self.temp.name) / "home")
        store.save(Task("one"))
        store.save(Task("two"))
        store.folder.mkdir(parents=True, exist_ok=True)
        keep = store.folder / "keep.me"
        keep.write_text("unrelated", encoding="utf-8")
        self.assertEqual(store.remove_all(), 2)
        self.assertEqual(store.entries(), [])
        self.assertEqual(keep.read_text(encoding="utf-8"), "unrelated")

    def test_non_repo_and_malformed_status_fail_closed(self):
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        with self.assertRaisesRegex(GitStatusError, "不是 Git 仓库"):
            list_changes(outside)
        for status in ("? x\0", "MM ../outside\0", "R  new\0"):
            with self.subTest(status=status), self.assertRaises(GitStatusError):
                parse_status(status)


if __name__ == "__main__":
    unittest.main()
