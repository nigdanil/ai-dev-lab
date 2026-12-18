"""Apply an explicitly selected architect patch to the matching open DEV-001 PR."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from orchestrator.runner import (
    IMAGE, REPO, ROOT, get_task, git, new_run_dir, parse_files,
    require_publish_base, run_cmd, safe_path, sandbox_check,
)

PATCH_MARKER = "AI_DEV_LAB_PATCH_V1"
BRANCH = "agent/dev-001"
MAX_PATCH_BYTES = 250_000


def api(root, endpoint):
    result = run_cmd(["gh", "api", "--hostname", "github.com", endpoint], root)
    return json.loads(result.stdout)


def get_matching_pr(pr, number):
    head = pr.get("head") or {}
    base = pr.get("base") or {}
    if (pr.get("number") != number or pr.get("state") != "open"
            or pr.get("draft") is not False
            or not str(pr.get("title", "")).startswith("[DEV-001]")
            or head.get("ref") != BRANCH or base.get("ref") != "main"
            or (head.get("repo") or {}).get("full_name") != REPO
            or (base.get("repo") or {}).get("full_name") != REPO):
        raise ValueError("not the matching open nondraft DEV-001 PR in the private lab")
    sha = head.get("sha", "")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("invalid PR head SHA")
    return sha


def read_pr(root, number):
    return get_matching_pr(api(root, f"repos/{REPO}/pulls/{number}"), number)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate patch key: {key}")
        result[key] = value
    return result


def read_patch_comment(comment, number, comment_id, author, sha):
    if (comment.get("id") != comment_id
            or comment.get("issue_url") != f"https://api.github.com/repos/{REPO}/issues/{number}"
            or (comment.get("user") or {}).get("login") != author):
        raise ValueError("patch comment does not match the selected PR, ID and trusted author")
    body = comment.get("body")
    if not isinstance(body, str) or len(body.encode("utf-8")) > MAX_PATCH_BYTES * 2:
        raise ValueError("invalid or oversized patch comment")
    body = body.replace("\r\n", "\n")
    if not body.startswith(PATCH_MARKER + "\n"):
        raise ValueError("missing exact architect patch marker")
    matches = re.findall(r"^\x60\x60\x60json[ \t]*\n(.*?)\n\x60\x60\x60[ \t]*$", body, re.M | re.S)
    if len(matches) != 1:
        raise ValueError("expected exactly one fenced patch JSON object")
    obj = json.loads(matches[0], object_pairs_hook=unique_pairs)
    if (not isinstance(obj, dict)
            or set(obj) != {"protocol_version", "task_id", "head_sha", "patch"}
            or type(obj["protocol_version"]) is not int or obj["protocol_version"] != 1
            or obj["task_id"] != "DEV-001" or obj["head_sha"] != sha):
        raise ValueError("patch is malformed or stale for current head")
    patch = obj["patch"]
    if (not isinstance(patch, str) or not patch or "\x00" in patch or "\r" in patch
            or len(patch.encode("utf-8")) > MAX_PATCH_BYTES
            or not patch.endswith("\n")):
        raise ValueError("invalid patch text")
    return patch


def validate_patch_headers(patch, allowed):
    """Only ordinary text modifications to existing allowlisted files; no mode/rename/delete."""
    sections = re.split(r"(?m)(?=^diff --git )", patch)
    if sections[0] != "" or len(sections) < 2:
        raise ValueError("expected a Git unified diff")
    paths = set()
    for section in sections[1:]:
        lines = section.splitlines()
        if len(lines) < 5:
            raise ValueError("incomplete diff section")
        match = re.fullmatch(r"diff --git a/([^ ]+) b/([^ ]+)", lines[0])
        if not match or match[1] != match[2] or match[1] not in allowed or match[1] in paths:
            raise ValueError("patch file not allowed, renamed, or repeated")
        path = match[1]
        if (not re.fullmatch(r"index [0-9a-f]{7,64}\.\.[0-9a-f]{7,64} 100644", lines[1])
                or lines[2] != f"--- a/{path}" or lines[3] != f"+++ b/{path}"
                or not lines[4].startswith("@@ ")):
            raise ValueError("patch must modify existing regular text files only")
        paths.add(path)
    return paths


def parse_name_status(output, allowed, statuses):
    paths = set()
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) != 2 or parts[0] not in statuses or parts[1] not in allowed or parts[1] in paths:
            raise ValueError(f"unexpected Git file status: {line[:200]}")
        paths.add(parts[1])
    return paths


def check_pr_files(root, head, allowed):
    base = git(root, "merge-base", "HEAD", head)
    changes = git(root, "diff", "--name-status", "--no-renames", base, head, "--")
    if parse_name_status(changes, allowed, {"A", "M"}) != set(allowed):
        raise ValueError("PR changes must exactly match the task allowlist")
    entries = git(root, "ls-tree", "-r", head, "--", *sorted(allowed))
    found = set()
    for entry in entries.splitlines():
        match = re.fullmatch(r"100644 blob [0-9a-f]{40}\t(.+)", entry)
        if not match or match[1] not in allowed:
            raise ValueError("PR must contain only regular allowlisted text files")
        found.add(match[1])
    if found != set(allowed):
        raise ValueError("missing task file")


def apply_checked_patch(worktree, patch_path, patch, allowed):
    paths = validate_patch_headers(patch, allowed)
    stats = git(worktree, "apply", "--numstat", str(patch_path))
    actual = set()
    for line in stats.splitlines():
        parts = line.split("\t")
        if (len(parts) != 3 or not parts[0].isdigit() or not parts[1].isdigit()
                or parts[2] not in paths or parts[2] in actual):
            raise ValueError("Git patch stats include unexpected or binary files")
        actual.add(parts[2])
    if actual != paths:
        raise ValueError("Git patch paths differ from declared paths")
    git(worktree, "-c", "core.autocrlf=false", "apply", "--check", "--index", str(patch_path))
    git(worktree, "-c", "core.autocrlf=false", "apply", "--index", str(patch_path))
    staged = git(worktree, "diff", "--cached", "--name-status", "--no-renames", "--")
    if parse_name_status(staged, allowed, {"M"}) != paths:
        raise ValueError("unexpected staged patch contents")
    if (git(worktree, "diff", "--cached", "--summary")
            or git(worktree, "diff", "--name-only")
            or git(worktree, "ls-files", "--others", "--exclude-standard")):
        raise ValueError("unexpected mode, unstaged or untracked changes")
    files = {path: safe_path(worktree, path).read_text(encoding="utf-8") for path in allowed}
    return parse_files(json.dumps({"files": files}), allowed)


def apply_pr(args, root):
    task = get_task(root, "DEV-001")
    allowed = set(task["allowed_paths"])
    require_publish_base(root)
    run_cmd(["docker", "image", "inspect", IMAGE], root)
    sha = read_pr(root, args.pr)
    endpoint = f"repos/{REPO}/issues/comments/{args.comment_id}"
    comment = api(root, endpoint)
    patch = read_patch_comment(comment, args.pr, args.comment_id, args.review_author, sha)
    validate_patch_headers(patch, allowed)
    git(root, "fetch", "origin", f"refs/heads/{BRANCH}")
    if git(root, "rev-parse", "FETCH_HEAD") != sha:
        raise ValueError("remote task branch changed; request a fresh patch")
    check_pr_files(root, sha, allowed)
    run_dir = new_run_dir(root)
    patch_path = run_dir / "architect.patch"
    patch_path.write_text(patch, encoding="utf-8", newline="\n")
    worktree = run_dir / "worktree"
    git(root, "-c", "core.autocrlf=false", "worktree", "add", "--detach", str(worktree), sha)
    print(f"Patch worktree: {worktree}", flush=True)
    files = apply_checked_patch(worktree, patch_path, patch, allowed)
    status, logs = sandbox_check(files, root, run_dir, 1)
    print(logs, end="")
    print(f"Sandbox exit code: {status}", flush=True)
    if status != 0:
        print(f"BLOCKED; no push. Inspect {run_dir}", file=sys.stderr)
        return 1
    if not args.publish:
        print(f"Passed; no push. Local staged worktree preserved at {worktree}")
        return 0
    # Revalidate the exact source comment and current PR head before publishing.
    require_publish_base(root)
    if read_pr(root, args.pr) != sha:
        raise ValueError("PR head changed; refusing stale patch")
    if read_patch_comment(api(root, endpoint), args.pr, args.comment_id, args.review_author, sha) != patch:
        raise ValueError("patch comment changed during testing; refusing push")
    remote = git(root, "ls-remote", "--heads", "origin", f"refs/heads/{BRANCH}")
    if remote != f"{sha}\trefs/heads/{BRANCH}":
        raise ValueError("remote branch changed; refusing push")
    git(worktree, "commit", "-m", "fix(DEV-001): apply architect review patch")
    new_head = git(worktree, "rev-parse", "HEAD")
    if git(worktree, "rev-parse", "HEAD^") != sha:
        raise ValueError("patch commit parent does not match reviewed head")
    # Verify committed tree still matches what passed the sandbox (e.g. hooks did not change it).
    committed = {path: git_blob(worktree, new_head, path) for path in allowed}
    if committed != files:
        raise ValueError("committed files differ from tested candidate")
    changed = git(worktree, "diff", "--name-status", "--no-renames", sha, new_head, "--")
    if (parse_name_status(changed, allowed, {"M"}) != validate_patch_headers(patch, allowed)
            or git(worktree, "diff", "--summary", sha, new_head, "--")):
        raise ValueError("commit differs from selected patch paths or modes")
    if read_pr(root, args.pr) != sha:
        raise ValueError("PR head changed before push; refusing stale patch")
    # Ordinary fast-forward push only, never merge/force push.
    git(worktree, "push", "origin", f"HEAD:refs/heads/{BRANCH}")
    git(root, "worktree", "remove", str(worktree))
    print(f"Updated PR #{args.pr}: https://github.com/{REPO}/pull/{args.pr}")
    print(f"New head: {new_head}. Await fresh CI and review; no merge.")
    return 0


def git_blob(root, sha, path):
    result = run_cmd(["git", "show", f"{sha}:{path}"], root)
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pr", type=int)
    parser.add_argument("--comment-id", type=int, required=True)
    parser.add_argument("--review-author", required=True, help="exact trusted GitHub login")
    parser.add_argument("--publish", action="store_true", help="explicitly authorize normal push to existing PR")
    args = parser.parse_args()
    try:
        if args.pr <= 0 or args.comment_id <= 0 or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", args.review_author):
            raise ValueError("invalid PR, comment ID or trusted author")
        return apply_pr(args, ROOT)
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        print("ERROR:", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
