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

from .agent import BrowserAgent, ProfileBusyError
from .tasks import load_task, task_summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="browser-agent-kit",
        description="Drive a local Chrome profile with Playwright, fast and auditable.",
    )
    parser.add_argument("--profile", default=None, help="Profile directory to reuse")
    parser.add_argument("--headless", action="store_true", help="Run without a visible window")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout in seconds")
    parser.add_argument("--attach", metavar="CDP_URL", default=None,
                        help="Attach to a running Chrome, e.g. http://127.0.0.1:9222 (shares its logins)")
    parser.add_argument("--channel", default="chrome",
                        help="Browser channel: chrome (real Chrome, default) or chromium")
    parser.add_argument("--allow-evaluate", action="store_true",
                        help="Allow the evaluate action (arbitrary JS) in task files")
    parser.add_argument("--allow-any-scheme", action="store_true",
                        help="Allow non-http(s) URLs such as file://")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="Open a URL and print its title and text")
    check.add_argument("url")

    run = sub.add_parser("run", help="Run a JSON task file")
    run.add_argument("task_file")
    run.add_argument("--out", default=None, help="Write the full JSON report to this file")

    signin = sub.add_parser("signin", help="Open a sign-in page and wait for manual sign-in")
    signin.add_argument("url")
    signin.add_argument("--timeout-seconds", type=int, default=120)
    signin.add_argument("--cookie", default=None, help="Cookie name that proves sign-in (e.g. SID)")
    signin.add_argument("--selector", default=None, help="Logged-in-only element that proves sign-in")
    dl = sub.add_parser("download", help="Download a file by URL or by clicking a selector")
    dl.add_argument("--url", default=None)
    dl.add_argument("--page", default=None, help="Page to open first (for --selector)")
    dl.add_argument("--selector", default=None)
    dl.add_argument("--dest", default=None)

    ss = sub.add_parser("session", help="Check sign-in by cookie name / selector (non-blocking)")
    ss.add_argument("url")
    ss.add_argument("--cookie", default=None)
    ss.add_argument("--selector", default=None)

    det = sub.add_parser("detect", help="Open URL, report captcha/2FA/login wall/bot block")
    det.add_argument("url")
    det.add_argument("--guard", action="store_true", help="Notify Madhav and wait until cleared")
    det.add_argument("--wait", type=int, default=600, help="Seconds --guard waits for you")

    qr = sub.add_parser("qr", help="QR login: send the QR image to Discord #alerts, wait for scan")
    qr.add_argument("url")
    qr.add_argument("--cookie", default=None)
    qr.add_argument("--selector", default=None, help="Logged-in-only element")
    qr.add_argument("--url-gone", default=None, help="Signed in once the URL no longer contains this (e.g. /login)")
    qr.add_argument("--qr-selector", default=None)
    qr.add_argument("--text", default="Scan this with your phone")
    qr.add_argument("--wait", type=int, default=300)
    qr.add_argument("--refresh", type=int, default=90)
    qr.add_argument("--no-notify", action="store_true")

    otp = sub.add_parser("otp", help="Type a 2FA code into a field, submit, verify login")
    otp.add_argument("selector", help="CSS selector of the code field")
    otp.add_argument("code", help="The code Madhav gave you (never stored)")
    otp.add_argument("--url", default=None, help="Page to open first (default: use the already-open tab that shows the field)")
    otp.add_argument("--submit", default=None, help="Submit button selector (default: press Enter)")
    otp.add_argument("--cookie", default=None)
    otp.add_argument("--check-selector", default=None)
    otp.add_argument("--url-gone", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    agent = BrowserAgent(
        profile_dir=args.profile,
        headless=args.headless,
        timeout_ms=args.timeout * 1000,
        attach=args.attach,
        channel=None if args.channel == "chromium" else args.channel,
        allow_evaluate=args.allow_evaluate,
        allow_any_scheme=args.allow_any_scheme,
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
                report = agent.run_task(task, out=args.out)
                if not report["ok"]:
                    print(f"Task failed at step {report['failed_step']}: {report['error']}",
                          file=sys.stderr)
                    return 3
            elif args.command == "download":
                if args.page:
                    agent.navigate(args.page)
                print(json.dumps(agent.download(args.url, args.selector, args.dest), indent=2))
            elif args.command == "session":
                res = agent.check_signed_in(args.cookie, args.selector, args.url)
                print(json.dumps(res, indent=2))
                return 0 if res["signed_in"] else 5
            elif args.command == "detect":
                agent.navigate(args.url)
                res = agent.guard(wait_seconds=args.wait) if args.guard else {"blocker": agent.detect_blocker()}
                print(json.dumps(res, indent=2))
            elif args.command == "qr":
                from .handoff import qr_login
                res = qr_login(agent, args.url, cookie=args.cookie, selector=args.selector,
                               url_gone=args.url_gone, qr_selector=args.qr_selector, text=args.text,
                               wait_seconds=args.wait, refresh_seconds=args.refresh,
                               notify=not args.no_notify)
                print(json.dumps(res, indent=2))
                return 0 if res["signed_in"] else 2
            elif args.command == "otp":
                from .handoff import enter_otp
                res = enter_otp(agent, args.selector, args.code, url=args.url, submit=args.submit,
                                cookie=args.cookie, check_selector=args.check_selector,
                                url_gone=args.url_gone)
                print(json.dumps(res, indent=2))
                return 0 if res.get("verified") else 5
            elif args.command == "signin":
                agent.navigate(args.url)
                result = agent.wait_for_signin(args.timeout_seconds, cookie=args.cookie, selector=args.selector)
                print(json.dumps(result, indent=2))
                print("Signed in. The session is saved in your profile.")
    except ProfileBusyError as exc:
        print(f"Busy: {exc}", file=sys.stderr)
        return 4
    except (RuntimeError, ValueError, PermissionError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except TimeoutError as exc:
        print(f"Timed out: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
