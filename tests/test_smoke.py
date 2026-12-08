"""Smoke tests for Browser Agent Kit.

These tests need no live browser and no login. They check the task
format, the CLI help, and the sign-in instructions. The live browser
path is covered by the examples, which a human runs by hand.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from browser_agent_kit.cli import _build_parser
from browser_agent_kit.signin import signin_instructions
from browser_agent_kit.tasks import TaskError, load_task, task_summary, validate_task

ROOT = Path(__file__).resolve().parents[1]


def test_validate_task_accepts_a_good_task():
    task = {
        "name": "check",
        "steps": [
            {"action": "navigate", "url": "https://example.com"},
            {"action": "read"},
        ],
    }
    assert validate_task(task) is task


def test_validate_task_rejects_an_unknown_action():
    with pytest.raises(TaskError):
        validate_task({"steps": [{"action": "teleport"}]})


def test_validate_task_rejects_a_missing_field():
    with pytest.raises(TaskError):
        validate_task({"steps": [{"action": "click"}]})


def test_validate_task_rejects_empty_steps():
    with pytest.raises(TaskError):
        validate_task({"steps": []})


def test_all_example_tasks_are_valid():
    for path in sorted((ROOT / "examples").glob("*.json")):
        task = load_task(path)
        assert task_summary(task).startswith("Task ")


def test_task_summary_lists_actions():
    task = {"name": "demo", "steps": [{"action": "read"}, {"action": "wait"}]}
    assert "read" in task_summary(task)
    assert "wait" in task_summary(task)


def test_cli_parser_has_check_run_and_signin():
    parser = _build_parser()
    assert parser.parse_args(["check", "https://example.com"]).command == "check"
    assert parser.parse_args(["run", "examples/check_page.json"]).command == "run"
    assert parser.parse_args(["signin", "https://example.com/login"]).command == "signin"


def test_signin_instructions_never_ask_for_a_password():
    text = signin_instructions("https://example.com/login")
    assert "password" in text.lower()
    assert "Do not type your password" in text


def test_agent_refuses_password_fields():
    from browser_agent_kit.agent import BrowserAgent

    agent = BrowserAgent(profile_dir="/tmp/bak-test-profile")
    with pytest.raises(ValueError, match="password"):
        agent.fill("input[type=password]", "secret")
