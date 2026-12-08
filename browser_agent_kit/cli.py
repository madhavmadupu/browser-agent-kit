"""Command line interface for Browser Agent Kit.

Usage:
    python -m browser_agent_kit.cli check https://example.com
    python -m browser_agent_kit.cli run examples/check_page.json
    python -m browser_agent_kit.cli run examples/register_event.json --headless
    python -m browser_agent_kit.cli signin https://example.com/login
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import BrowserAgent
from .tasks import load_task, task_summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="browser-agent-kit",
        description="Drive a local Chrome profile with Playwright, fast and auditable.",
    )
    parser.add_argument("--profile", default=None, help="Profile directory to reuse")
    parser.add_argument("--headless", action="store_true", help="Run without a visible window")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout in seconds")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="Open a URL and print its title and text")
    check.add_argument("url")

    run = sub.add_parser("run", help="Run a JSON task file")
    run.add_argument("task_file")

    signin = sub.add_parser("signin", help="Open a sign-in page and wait for manual sign-in")
    signin.add_argument("url")
    signin.add_argument("--timeout-seconds", type=int, default=120)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    agent = BrowserAgent(
        profile_dir=args.profile,
        headless=args.headless,
        timeout_ms=args.timeout * 1000,
    )
    try:
        with agent:
            if args.command == "check":
                info = agent.navigate(args.url)
                print(json.dumps(info, indent=2))
                print(json.dumps(agent.read(), indent=2)[:4000])
            elif args.command == "run":
                task = load_task(args.task_file)
                print(task_summary(task))
                agent.run_task(task)
            elif args.command == "signin":
                agent.navigate(args.url)
                result = agent.wait_for_signin(args.timeout_seconds)
                print(json.dumps(result, indent=2))
                print("Signed in. The session is saved in your profile.")
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except TimeoutError as exc:
        print(f"Timed out: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
