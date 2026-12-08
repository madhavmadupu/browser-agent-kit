"""Task format for Browser Agent Kit.

A task is a JSON object with a list of steps. Each step is an action
with its own fields. This keeps the agent deterministic and auditable:
the same task file always produces the same sequence of browser actions.

Example task file (see examples/check_page.json)::

    {
      "name": "check-page",
      "start_url": "https://example.com",
      "steps": [
        {"action": "navigate", "url": "https://example.com"},
        {"action": "read"},
        {"action": "screenshot", "path": "shots/example.png"}
      ]
    }

Supported actions: navigate, read, click, fill, wait, screenshot,
press, scroll, signin_wait, get_text, get_links, evaluate.
"""

from __future__ import annotations

import json
from pathlib import Path

SUPPORTED_ACTIONS = {
    "navigate",
    "read",
    "click",
    "fill",
    "wait",
    "screenshot",
    "press",
    "scroll",
    "signin_wait",
    "get_text",
    "get_links",
    "evaluate",
    "download",
    "check_signed_in",
    "detect_blocker",
    "guard",
}

# Required fields per action. Empty means no required field beyond action.
REQUIRED_FIELDS = {
    "navigate": {"url"},
    "read": set(),
    "click": {"selector"},
    "fill": {"selector", "value"},
    "wait": set(),
    "screenshot": set(),
    "press": {"key"},
    "scroll": set(),
    "signin_wait": set(),
    "get_text": {"selector"},
    "get_links": set(),
    "evaluate": {"script"},
    "download": set(),
    "check_signed_in": set(),
    "detect_blocker": set(),
    "guard": set(),
}


class TaskError(ValueError):
    """Raised when a task file is invalid."""


def load_task(path: str | Path) -> dict:
    """Load and validate a task JSON file, return the task dict."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TaskError(f"Invalid JSON in {path}: {exc}") from exc
    return validate_task(data)


def validate_task(data: dict) -> dict:
    """Validate a task dict, return it unchanged when valid."""
    if not isinstance(data, dict):
        raise TaskError("Task must be a JSON object")
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise TaskError("Task must contain a non-empty 'steps' list")
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise TaskError(f"Step {index} must be an object")
        action = step.get("action")
        if action not in SUPPORTED_ACTIONS:
            raise TaskError(
                f"Step {index} has unsupported action {action!r}. "
                f"Supported: {sorted(SUPPORTED_ACTIONS)}"
            )
        missing = REQUIRED_FIELDS[action] - set(step)
        if missing:
            raise TaskError(
                f"Step {index} action {action!r} is missing fields: "
                f"{sorted(missing)}"
            )
    return data


def task_summary(task: dict) -> str:
    """Return a one line summary of a task, for logging."""
    steps = task.get("steps", [])
    actions = [str(step.get("action")) for step in steps]
    name = task.get("name", "unnamed")
    return f"Task {name!r}: {len(steps)} steps: {', '.join(actions)}"
