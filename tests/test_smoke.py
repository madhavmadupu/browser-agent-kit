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


# -- guards and fixes (no browser needed) ------------------------------


def test_navigate_rejects_non_http_schemes():
    from browser_agent_kit.agent import BrowserAgent

    agent = BrowserAgent(profile_dir="/tmp/bak-test-profile")
    for url in ("file:///etc/passwd", "chrome://settings", "javascript:alert(1)"):
        with pytest.raises(ValueError, match="http"):
            agent.navigate(url)


def test_evaluate_disabled_by_default():
    from browser_agent_kit.agent import BrowserAgent

    with pytest.raises(PermissionError):
        BrowserAgent(profile_dir="/tmp/bak-test-profile").evaluate("1+1")


def test_signin_heuristic_flags_challenges():
    from browser_agent_kit.agent import BrowserAgent

    bad = BrowserAgent._looks_like_signin
    assert bad("https://accounts.google.com/signin/v2/challenge/pwd")
    assert bad("https://example.com/login")
    assert bad("https://example.com/captcha")
    assert not bad("https://example.com/dashboard")


def test_profile_lock_blocks_second_run(tmp_path):
    from browser_agent_kit.agent import BrowserAgent, ProfileBusyError

    first = BrowserAgent(profile_dir=tmp_path / "p", shots_dir=tmp_path / "s")
    second = BrowserAgent(profile_dir=tmp_path / "p", shots_dir=tmp_path / "s")
    (tmp_path / "p").mkdir()
    first._acquire_lock()
    try:
        with pytest.raises(ProfileBusyError):
            second._acquire_lock()
    finally:
        first._release_lock()
    second._acquire_lock()
    second._release_lock()


# -- live browser integration against a local page ---------------------


@pytest.fixture()
def local_site(tmp_path):
    import functools
    import http.server
    import threading

    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "index.html").write_text(
        "<title>Local</title><h1>Hello</h1><button id=b onclick=\"this.textContent='clicked'\">go</button>"
    )
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path / "site"))
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/index.html"
    server.shutdown()


def _live_agent(tmp_path):
    pytest.importorskip("playwright")
    from browser_agent_kit.agent import BrowserAgent

    return BrowserAgent(profile_dir=tmp_path / "prof", shots_dir=tmp_path / "shots",
                        headless=True, timeout_ms=5000)


def test_live_task_runs_and_writes_report(local_site, tmp_path):
    task = {"steps": [{"action": "navigate", "url": local_site},
                      {"action": "click", "selector": "#b"},
                      {"action": "get_text", "selector": "#b"}]}
    out = tmp_path / "report.json"
    with _live_agent(tmp_path) as agent:
        report = agent.run_task(task, out=out)
    assert report["ok"] and report["results"][-1]["text"] == "clicked"
    assert json.loads(out.read_text())["ok"] is True


def test_live_failed_step_keeps_partial_results_and_screenshot(local_site, tmp_path):
    task = {"steps": [{"action": "navigate", "url": local_site},
                      {"action": "click", "selector": "#missing"},
                      {"action": "read"}]}
    with _live_agent(tmp_path) as agent:
        agent.timeout_ms = 1000
        agent._context.set_default_timeout(1000)
        report = agent.run_task(task)
    assert not report["ok"] and report["failed_step"] == 1
    assert len(report["results"]) == 2 and report["results"][0]["ok"]
    assert report["results"][1]["screenshot"]
