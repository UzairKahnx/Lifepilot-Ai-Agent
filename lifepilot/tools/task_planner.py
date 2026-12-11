"""In-memory task planner for LifePilot.

Maintains a simple to-do list in a JSON file so the agent can add, complete,
and list tasks across turns. This is the fourth core productivity tool.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

TOOL_NAME = "task_planner"
TOOL_DESCRIPTION = (
    "Manage a to-do list. Actions: 'add' (requires task and optional priority "
    "high/medium/low), 'complete' (requires task_id), 'list' (no arguments), "
    "'clear' (no arguments). Use this whenever the user asks to remember a "
    "task, plan their day, mark something done, or see what's on their plate."
)

STORE = Path(__file__).resolve().parent.parent / "workspace" / "tasks.json"


def _load() -> list[dict]:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    if not STORE.exists():
        return []
    try:
        return json.loads(STORE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def _save(tasks: list[dict]) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(tasks, indent=2), encoding="utf-8")


def run(action: str, task: str = "", priority: str = "medium", task_id: str = "") -> str:
    """Execute a planner action and return a readable status string."""
    action = (action or "").strip().lower()
    tasks = _load()

    if action == "add":
        if not task.strip():
            return "Error: 'task' is required to add an item."
        priority = priority.lower() if priority.lower() in {"high", "medium", "low"} else "medium"
        new = {
            "id": len(tasks) + 1,
            "task": task.strip(),
            "priority": priority,
            "done": False,
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        tasks.append(new)
        _save(tasks)
        return f"Added task #{new['id']}: {new['task']} (priority: {priority})."

    if action == "complete":
        try:
            target = int(task_id)
        except (TypeError, ValueError):
            return "Error: 'task_id' must be an integer."
        for item in tasks:
            if item["id"] == target:
                item["done"] = True
                _save(tasks)
                return f"Completed task #{target}: {item['task']}"
        return f"No task found with id {target}."

    if action == "list":
        if not tasks:
            return "Your task list is empty."
        lines = ["Your tasks:"]
        for item in tasks:
            mark = "x" if item["done"] else " "
            lines.append(
                f"  [{mark}] #{item['id']} ({item['priority']}) {item['task']}"
            )
        return "\n".join(lines)

    if action == "clear":
        _save([])
        return "Cleared all tasks."

    return "Error: unknown action. Use 'add', 'complete', 'list', or 'clear'."
