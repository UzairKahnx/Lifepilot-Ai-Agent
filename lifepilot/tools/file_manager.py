"""Workspace file reader/writer for LifePilot.

Lets the agent persist notes, plans, and lists to a dedicated ``workspace``
folder and read them back later. Paths are sandboxed to that folder.
"""

from __future__ import annotations

import os
from pathlib import Path

TOOL_NAME = "file_manager"
TOOL_DESCRIPTION = (
    "Read, write, or list text files in the agent's private workspace. "
    "Actions: 'write' (requires filename and content), 'read' (requires "
    "filename), 'list' (no arguments). Use this to save notes, study plans, "
    "shopping lists, journal entries, or to recall something saved earlier. "
    "Filename must be a simple name like 'grocery_list.txt'."
)

WORKSPACE = Path(__file__).resolve().parent.parent / "workspace"


def _safe_path(filename: str) -> Path:
    name = os.path.basename((filename or "").strip())
    if not name or name in {".", ".."}:
        raise ValueError("Invalid filename.")
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    return WORKSPACE / name


def run(action: str, filename: str = "", content: str = "") -> str:
    """Execute a sandboxed file action and return a status message."""
    action = (action or "").strip().lower()
    try:
        if action == "list":
            WORKSPACE.mkdir(parents=True, exist_ok=True)
            files = sorted(p.name for p in WORKSPACE.iterdir() if p.is_file())
            return (
                "Workspace files: " + ", ".join(files)
                if files
                else "The workspace is empty."
            )
        path = _safe_path(filename)
        if action == "write":
            if not content:
                return "Error: 'content' is required for write."
            path.write_text(content, encoding="utf-8")
            return f"Saved '{path.name}' ({len(content)} characters)."
        if action == "read":
            if not path.exists():
                return f"File '{path.name}' does not exist."
            text = path.read_text(encoding="utf-8")
            return f"Contents of '{path.name}':\n{text}"
        return "Error: unknown action. Use 'write', 'read', or 'list'."
    except ValueError as exc:
        return f"Error: {exc}"
    except OSError as exc:
        return f"File error: {exc}"
