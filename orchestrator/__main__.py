"""Read-only validation of task manifests. No model or GitHub credentials required."""
import argparse
import json
import re
import sys
from pathlib import Path, PurePosixPath

TASK_PATTERN = re.compile(r"[A-Z][A-Z0-9]*-[0-9]{3}")
COMMAND_IDS = {"go_unit", "health_contract"}


def validate_task(task, source):
    def fail(message):
        raise ValueError(f"{source}: {message}")

    if not isinstance(task, dict):
        fail("task must be a JSON object")
    if type(task.get("schema_version")) is not int or task["schema_version"] != 1:
        fail("unsupported schema_version")
    task_id = task.get("task_id")
    if not isinstance(task_id, str) or not TASK_PATTERN.fullmatch(task_id):
        fail("invalid task_id")
    if Path(source).stem != task_id:
        fail("filename must match task_id")
    for key in ("title", "description"):
        if not isinstance(task.get(key), str) or not task[key].strip():
            fail(f"missing {key}")
    paths = task.get("allowed_paths")
    if not isinstance(paths, list) or not paths:
        fail("allowed_paths must be a non-empty list")
    seen = set()
    for path in paths:
        if not isinstance(path, str) or not path or "\\" in path:
            fail("invalid allowed path")
        parsed = PurePosixPath(path)
        if parsed.is_absolute() or any(p in {"..", "."} for p in path.split("/")) or str(parsed) != path:
            fail(f"unsafe or noncanonical path: {path}")
        if len(parsed.parts) < 2 or parsed.parts[0] not in {"backend", "frontend", "database"}:
            fail(f"path outside implementation trees: {path}")
        if any(part.startswith(".") for part in parsed.parts) or parsed.suffix.lower() in {".pem", ".key"}:
            fail(f"protected path: {path}")
        if path in seen:
            fail(f"duplicate allowed path: {path}")
        seen.add(path)
    requirements = task.get("requirements")
    if not isinstance(requirements, list) or not requirements or not all(isinstance(x, str) and x.strip() for x in requirements):
        fail("invalid requirements")
    checks = task.get("acceptance")
    if not isinstance(checks, list) or not checks:
        fail("acceptance must be a non-empty list")
    for check in checks:
        if not isinstance(check, dict) or not isinstance(check.get("command_id"), str) or check["command_id"] not in COMMAND_IDS or not isinstance(check.get("name"), str) or not check["name"].strip():
            fail("unknown acceptance command ID or invalid name")
    limit = task.get("max_attempts")
    if type(limit) is not int or not 1 <= limit <= 3:
        fail("max_attempts must be between 1 and 3")
    return task


def load_tasks(root):
    tasks = []
    for path in sorted((root / "tasks").glob("*.json")):
        tasks.append(validate_task(json.loads(path.read_text(encoding="utf-8")), path.name))
    if not tasks:
        raise ValueError("no tasks found")
    return tasks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["validate", "list"])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        tasks = load_tasks(args.root)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if args.command == "validate":
        print(f"Validated {len(tasks)} task manifest(s)")
    else:
        for task in tasks:
            print(f"{task['task_id']}: {task['title']} ({len(task['acceptance'])} acceptance checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
