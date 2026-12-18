"""Use the official GitHub CLI to create and synchronize the private Coffee board.

Run from any directory with gh authenticated as nigdanil (project scope).
Only the named project and seven fixed issues are changed.
"""
import argparse
import json
import re
import subprocess
import time

OWNER = "nigdanil"
REPO = "nigdanil/ai-dev-lab"
TITLE = "AI Dev Lab — Coffee Shop"
ISSUES = tuple(range(7, 14))
STAGES = ("Queue", "In progress", "In review", "Done", "Blocked")
FIELD = "Lab stage"


def gh(*args, parse=True):
    result = subprocess.run(["gh", *map(str, args)], check=True,
                            capture_output=True, text=True, encoding="utf-8")
    return json.loads(result.stdout) if parse else result.stdout


def stage_of(issue):
    if issue["state"].upper() == "CLOSED":
        return "Done"
    matches = re.findall(r"^<!-- coffee-status: (Queue|In progress|In review|Done|Blocked) -->$",
                         issue.get("body") or "", re.MULTILINE)
    return matches[0] if len(matches) == 1 else "Queue"


def setup():
    if gh("api", "user")["login"] != OWNER:
        raise RuntimeError("Wrong GitHub account; expected " + OWNER)
    if gh("repo", "view", REPO, "--json", "isPrivate")["isPrivate"] is not True:
        raise RuntimeError("Repository must be private")
    projects = gh("project", "list", "--owner", OWNER, "--limit", 100, "--format", "json")["projects"]
    matches = [p for p in projects if p["title"] == TITLE]
    if len(matches) > 1:
        raise RuntimeError("Duplicate project names; select one manually")
    if matches:
        p = matches[0]
    else:
        p = gh("project", "create", "--owner", OWNER, "--title", TITLE, "--format", "json")
    number = p["number"]
    p = gh("project", "view", number, "--owner", OWNER, "--format", "json")
    if p.get("public") is not False or p.get("closed"):
        raise RuntimeError("Refusing to attach private issues to non-private/closed project")
    # link is native GitHub Projects functionality; repeated linking is safe.
    gh("project", "link", number, "--owner", OWNER, "--repo", REPO, parse=False)
    fields = gh("project", "field-list", number, "--owner", OWNER, "--format", "json")["fields"]
    custom = [f for f in fields if f["name"] == FIELD]
    if not custom:
        gh("project", "field-create", number, "--owner", OWNER, "--name", FIELD,
           "--data-type", "SINGLE_SELECT", "--single-select-options", ",".join(STAGES),
           "--format", "json")
        fields = gh("project", "field-list", number, "--owner", OWNER, "--format", "json")["fields"]
        custom = [f for f in fields if f["name"] == FIELD]
    if len(custom) != 1 or not set(STAGES) <= {o["name"] for o in custom[0].get("options", [])}:
        raise RuntimeError("Unexpected project field options; no changes made to issue status")
    print("Project:", p["url"], flush=True)
    return p, custom[0], next((f for f in fields if f["name"] == "Status"), None)


def set_field(p, item, field, value):
    if not field:
        return
    opts = {o["name"]: o["id"] for o in field.get("options", [])}
    if value not in opts:
        return
    gh("project", "item-edit", "--project-id", p["id"], "--id", item["id"],
       "--field-id", field["id"], "--single-select-option-id", opts[value], parse=False)


def sync(p, field, status_field):
    number = p["number"]
    current = gh("project", "view", number, "--owner", OWNER, "--format", "json")
    if current.get("public") is not False or current.get("closed"):
        raise RuntimeError("Project no longer private and open")
    items = gh("project", "item-list", number, "--owner", OWNER, "--limit", 100, "--format", "json")["items"]
    by_url = {i.get("content", {}).get("url"): i for i in items if i.get("content")}
    for n in ISSUES:
        issue = gh("issue", "view", n, "--repo", REPO, "--json", "state,body,url,title")
        expected = f"https://github.com/{REPO}/issues/{n}"
        if issue["url"] != expected:
            raise RuntimeError("Unexpected issue URL")
        item = by_url.get(expected)
        stage = stage_of(issue)
        native = {"Queue": "Todo", "In progress": "In Progress", "In review": "In Progress",
                  "Done": "Done", "Blocked": "In Progress"}[stage]
        if item is None:
            item = gh("project", "item-add", number, "--owner", OWNER, "--url", expected, "--format", "json")
        if item.get("status") != native:
            set_field(p, item, status_field, native)
        if item.get("lab stage", item.get(FIELD, item.get("labStage"))) != stage:
            set_field(p, item, field, stage)
        print(f"#{n}: {stage}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Sync every 60 seconds until Ctrl+C")
    args = parser.parse_args()
    p, field, status = setup()
    while True:
        sync(p, field, status)
        if not args.watch:
            break
        time.sleep(60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped")
    except subprocess.CalledProcessError as exc:
        # CLI stderr may include sensitive context; do not dump it into logs or GitHub.
        raise SystemExit(f"GitHub CLI command failed (exit {exc.returncode}). Check gh auth status and project scope.")
