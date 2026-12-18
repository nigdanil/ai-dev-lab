import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from orchestrator.patch import (
    REPO, BRANCH, PATCH_MARKER, apply_checked_patch, apply_pr,
    get_matching_pr, read_patch_comment, validate_patch_headers,
)

SHA = "a" * 40
PATHS = {"backend/go.mod", "backend/main.go", "backend/main_test.go"}
DIFF = """diff --git a/backend/main.go b/backend/main.go
index 1111111..2222222 100644
--- a/backend/main.go
+++ b/backend/main.go
@@ -1 +1 @@
-old
+new
"""


def comment(diff=DIFF, sha=SHA, author="nigdanil"):
    return {"id": 42, "issue_url": f"https://api.github.com/repos/{REPO}/issues/5",
            "user": {"login": author}, "body": PATCH_MARKER + "\n\n" + "\x60\x60\x60json\n"
            + json.dumps({"protocol_version": 1, "task_id": "DEV-001", "head_sha": sha, "patch": diff}) + "\n\x60\x60\x60"}


def pr():
    return {"number": 5, "title": "[DEV-001] Health", "state": "open", "draft": False,
            "head": {"ref": BRANCH, "sha": SHA, "repo": {"full_name": REPO}},
            "base": {"ref": "main", "repo": {"full_name": REPO}}}


class PatchTests(unittest.TestCase):
    def test_select_pr(self):
        self.assertEqual(get_matching_pr(pr(), 5), SHA)
        for changes in ({"state": "closed"}, {"draft": True}, {"title": "wrong"}, {"head": {"ref": BRANCH, "sha": SHA, "repo": {"full_name": "other/repo"}}}):
            with self.assertRaises(ValueError):
                get_matching_pr({**pr(), **changes}, 5)

    def test_select_comment(self):
        self.assertEqual(read_patch_comment(comment(), 5, 42, "nigdanil", SHA), DIFF)
        for item in (comment(sha="b"*40), comment(author="other"), {**comment(), "id": 99},
                     {**comment(), "issue_url": f"https://api.github.com/repos/{REPO}/issues/6"}):
            with self.assertRaises(ValueError):
                read_patch_comment(item, 5, 42, "nigdanil", SHA)

    def test_diff_headers(self):
        self.assertEqual(validate_patch_headers(DIFF, PATHS), {"backend/main.go"})
        for invalid in (
            DIFF.replace("backend/main.go", ".github/workflows/bootstrap.yml"),
            DIFF.replace("+++ b/backend/main.go", "+++ b/other.go"),
            DIFF.replace("100644", "100755"),
            DIFF + DIFF,
            DIFF.replace("index ", "rename from "),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_patch_headers(invalid, PATHS)

    def test_real_git_check_and_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.run(["git", *args], cwd=root, check=True, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True, encoding="utf-8").stdout
            git("init", "-q")
            git("config", "user.email", "test@example.invalid")
            git("config", "user.name", "Test")
            git("config", "core.autocrlf", "false")
            (root / "backend").mkdir()
            for p in PATHS:
                (root / p).write_text("old\n", encoding="utf-8", newline="\n")
            git("add", "backend")
            git("commit", "-qm", "base")
            (root / "backend/main.go").write_text("new\n", encoding="utf-8", newline="\n")
            diff = git("diff", "--", "backend/main.go")
            git("restore", "backend/main.go")
            # Patch file outside Git worktree so untracked check remains meaningful.
            with tempfile.TemporaryDirectory() as outside:
                file = Path(outside) / "architect.patch"
                file.write_text(diff, encoding="utf-8", newline="\n")
                files = apply_checked_patch(root, file, diff, PATHS)
                self.assertEqual(files["backend/main.go"], "new\n")
                self.assertEqual(files["backend/go.mod"], "old\n")
                self.assertEqual(git("diff", "--cached", "--name-only").strip(), "backend/main.go")

    def test_never_push_failed_sandbox(self):
        args = SimpleNamespace(pr=5, comment_id=42, review_author="nigdanil", publish=True)
        with tempfile.TemporaryDirectory() as tmp, \
                patch("orchestrator.patch.get_task", return_value={"allowed_paths": list(PATHS)}), \
                patch("orchestrator.patch.require_publish_base"), \
                patch("orchestrator.patch.run_cmd"), \
                patch("orchestrator.patch.read_pr", return_value=SHA), \
                patch("orchestrator.patch.api", return_value=comment()), \
                patch("orchestrator.patch.git", return_value=SHA) as git, \
                patch("orchestrator.patch.check_pr_files"), \
                patch("orchestrator.patch.new_run_dir", return_value=Path(tmp)), \
                patch("orchestrator.patch.apply_checked_patch", return_value={p:"new\n" for p in PATHS}), \
                patch("orchestrator.patch.sandbox_check", return_value=(1, "fail")):
            self.assertEqual(apply_pr(args, Path(tmp)), 1)
            self.assertFalse(any("push" in call.args for call in git.call_args_list))

    def test_stale_after_test_never_pushes(self):
        args = SimpleNamespace(pr=5, comment_id=42, review_author="nigdanil", publish=True)
        with tempfile.TemporaryDirectory() as tmp, \
                patch("orchestrator.patch.get_task", return_value={"allowed_paths": list(PATHS)}), \
                patch("orchestrator.patch.require_publish_base"), \
                patch("orchestrator.patch.run_cmd"), \
                patch("orchestrator.patch.read_pr", side_effect=[SHA, "b"*40]), \
                patch("orchestrator.patch.api", return_value=comment()), \
                patch("orchestrator.patch.git", return_value=SHA) as git, \
                patch("orchestrator.patch.check_pr_files"), \
                patch("orchestrator.patch.new_run_dir", return_value=Path(tmp)), \
                patch("orchestrator.patch.apply_checked_patch", return_value={p:"new\n" for p in PATHS}), \
                patch("orchestrator.patch.sandbox_check", return_value=(0, "pass")):
            with self.assertRaisesRegex(ValueError, "PR head changed"):
                apply_pr(args, Path(tmp))
            self.assertFalse(any("push" in call.args for call in git.call_args_list))

    def test_publish_only_normal_push_to_pr_branch(self):
        args = SimpleNamespace(pr=5, comment_id=42, review_author="nigdanil", publish=True)
        new = "b" * 40
        files = {p:"new\n" for p in PATHS}
        def fake_git(root, *args):
            if args == ("rev-parse", "FETCH_HEAD"):
                return SHA
            if args[0] == "ls-remote":
                return f"{SHA}\trefs/heads/{BRANCH}"
            if args == ("rev-parse", "HEAD"):
                return new
            if args == ("rev-parse", "HEAD^"):
                return SHA
            if args[:2] == ("diff", "--name-status"):
                return "M\tbackend/main.go"
            return ""
        with tempfile.TemporaryDirectory() as tmp, \
                patch("orchestrator.patch.get_task", return_value={"allowed_paths": list(PATHS)}), \
                patch("orchestrator.patch.require_publish_base"), \
                patch("orchestrator.patch.run_cmd"), \
                patch("orchestrator.patch.read_pr", return_value=SHA), \
                patch("orchestrator.patch.api", return_value=comment()), \
                patch("orchestrator.patch.git", side_effect=fake_git) as git, \
                patch("orchestrator.patch.git_blob", return_value="new\n"), \
                patch("orchestrator.patch.check_pr_files"), \
                patch("orchestrator.patch.new_run_dir", return_value=Path(tmp)), \
                patch("orchestrator.patch.apply_checked_patch", return_value=files), \
                patch("orchestrator.patch.sandbox_check", return_value=(0, "pass")):
            self.assertEqual(apply_pr(args, Path(tmp)), 0)
            pushes = [call.args[1:] for call in git.call_args_list if "push" in call.args]
            self.assertEqual(pushes, [("push", "origin", f"HEAD:refs/heads/{BRANCH}")])

    def test_dry_run_never_pushes(self):
        args = SimpleNamespace(pr=5, comment_id=42, review_author="nigdanil", publish=False)
        with tempfile.TemporaryDirectory() as tmp, \
                patch("orchestrator.patch.get_task", return_value={"allowed_paths": list(PATHS)}), \
                patch("orchestrator.patch.require_publish_base"), \
                patch("orchestrator.patch.run_cmd"), \
                patch("orchestrator.patch.read_pr", return_value=SHA), \
                patch("orchestrator.patch.api", return_value=comment()), \
                patch("orchestrator.patch.git", return_value=SHA) as git, \
                patch("orchestrator.patch.check_pr_files"), \
                patch("orchestrator.patch.new_run_dir", return_value=Path(tmp)), \
                patch("orchestrator.patch.apply_checked_patch", return_value={p:"new\n" for p in PATHS}), \
                patch("orchestrator.patch.sandbox_check", return_value=(0, "pass")):
            self.assertEqual(apply_pr(args, Path(tmp)), 0)
            self.assertFalse(any("push" in call.args for call in git.call_args_list))


if __name__ == "__main__":
    unittest.main()
