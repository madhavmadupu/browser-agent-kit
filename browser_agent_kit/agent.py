"""Playwright browser agent with a persistent Chrome profile.

Why a persistent profile matters: a cloud browser runs on a foreign
network with a fresh profile, so sites that check IP, cookies, or
fingerprint block it with 403 or a bot check. A home machine has the
user's real IP and a real logged-in Chrome profile. This agent keeps
that profile on disk, reuses it across runs, and only asks the user to
sign in once, in the browser, by hand.

Security rules, enforced by design:
- No password, token, or code is ever written to a file, log, or chat
  by this agent. Sign-in is manual, in the browser window.
- The profile directory holds cookies and session state. It is in
  .gitignore and must never be committed, copied, or shared.
- The agent never disables web security or uses a stolen session.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

DEFAULT_PROFILE_DIR = Path.home() / ".browser-agent-kit" / "profile"
DEFAULT_SHOTS_DIR = Path("shots")


class BrowserAgent:
    """A small, auditable browser agent built on Playwright.

    Playwright is imported lazily, so `python -m browser_agent_kit.cli
    --help` and the unit tests work even when Playwright is not
    installed yet. Any method that needs a live browser raises a clear
    error telling the user to run the setup steps in docs/setup-linux.md.
    """

    def __init__(
        self,
        profile_dir: str | Path | None = None,
        headless: bool = False,
        timeout_ms: int = 30_000,
        shots_dir: str | Path | None = None,
    ) -> None:
        self.profile_dir = Path(profile_dir) if profile_dir else DEFAULT_PROFILE_DIR
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.shots_dir = Path(shots_dir) if shots_dir else DEFAULT_SHOTS_DIR
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = None
        self._context = None
        self._page = None

    # -- lifecycle -----------------------------------------------------

    def start(self) -> None:
        """Launch Chromium with the persistent profile."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RuntimeError(
                "Playwright is not installed. Run: "
                "pip install -r requirements.txt && "
                "python -m playwright install chromium"
            ) from exc
        self._playwright = sync_playwright().start()
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._context = self._playwright.chromium.launch_persistent_context(
            str(self.profile_dir),
            headless=self.headless,
            timeout=self.timeout_ms,
            args=["--no-first-run", "--disable-dev-shm-usage"],
        )
        self._context.set_default_timeout(self.timeout_ms)
        self._page = self._context.pages[0] if self._context.pages else self._context.new_page()

    def stop(self) -> None:
        """Close the browser cleanly, keeping the profile on disk."""
        if self._context is not None:
            self._context.close()
            self._context = None
        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None
        self._page = None

    def __enter__(self) -> "BrowserAgent":
        self.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.stop()

    # -- helpers -------------------------------------------------------

    def _require_page(self):
        if self._page is None:
            raise RuntimeError("Browser is not started. Call start() first.")
        return self._page

    # -- actions -------------------------------------------------------

    def navigate(self, url: str) -> dict:
        """Go to a URL and wait for the page to settle."""
        page = self._require_page()
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        return {"url": page.url, "title": page.title()}

    def read(self, max_chars: int = 20_000) -> dict:
        """Return the visible text, title, and URL of the current page."""
        page = self._require_page()
        text = page.inner_text("body") if page.locator("body").count() else ""
        return {
            "url": page.url,
            "title": page.title(),
            "text": text[:max_chars],
            "truncated": len(text) > max_chars,
        }

    def click(self, selector: str) -> dict:
        """Click an element, waiting for it to be visible first."""
        page = self._require_page()
        page.locator(selector).first.wait_for(state="visible")
        page.locator(selector).first.click()
        page.wait_for_timeout(500)
        return {"clicked": selector, "url": page.url}

    def fill(self, selector: str, value: str) -> dict:
        """Fill a text field. Never use this for a password."""
        if "password" in selector.lower():
            raise ValueError(
                "Refusing to fill a password field. "
                "Sign in by hand in the browser window instead."
            )
        page = self._require_page()
        page.locator(selector).first.fill(value)
        return {"filled": selector}

    def press(self, key: str) -> dict:
        """Press a keyboard key, for example Enter or Escape."""
        page = self._require_page()
        page.keyboard.press(key)
        page.wait_for_timeout(300)
        return {"pressed": key, "url": page.url}

    def scroll(self, y: int = 800) -> dict:
        """Scroll the page down by y pixels."""
        page = self._require_page()
        page.mouse.wheel(0, y)
        page.wait_for_timeout(300)
        return {"scrolled": y}

    def wait(self, seconds: float = 2.0) -> dict:
        """Wait a fixed number of seconds."""
        time.sleep(seconds)
        return {"waited_seconds": seconds}

    def screenshot(self, path: str | None = None) -> dict:
        """Save a screenshot, return its path."""
        page = self._require_page()
        target = Path(path) if path else self.shots_dir / f"shot-{int(time.time())}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(target))
        return {"screenshot": str(target)}

    def get_text(self, selector: str) -> dict:
        """Return the text of one element."""
        page = self._require_page()
        return {"selector": selector, "text": page.locator(selector).first.inner_text()}

    def get_links(self, max_links: int = 100) -> dict:
        """Return links on the current page, as text and href pairs."""
        page = self._require_page()
        links = page.eval_on_selector_all(
            "a[href]",
            "(els) => els.map(e => ({text: e.innerText.trim(), href: e.href}))",
        )
        return {"url": page.url, "links": links[:max_links]}

    def evaluate(self, script: str) -> dict:
        """Run a read-only JavaScript expression and return its result."""
        page = self._require_page()
        return {"result": page.evaluate(script)}

    def wait_for_signin(self, timeout_seconds: int = 120) -> dict:
        """Wait for the user to sign in by hand in the browser window.

        This is the only sign-in path in this kit. The agent prints a
        message, waits, and checks every few seconds whether the page
        URL has changed away from a sign-in page. It never asks for,
        reads, or stores a password, code, or token.
        """
        page = self._require_page()
        deadline = time.time() + timeout_seconds
        print("Sign in by hand in the browser window, then come back here.")
        print("This agent will not ask for your password or code.")
        while time.time() < deadline:
            url = page.url
            if "signin" not in url and "login" not in url and "auth" not in url:
                return {"signed_in_url": url}
            time.sleep(3)
        raise TimeoutError(
            f"No sign-in detected within {timeout_seconds} seconds. "
            "Sign in by hand and run the task again."
        )

    # -- task runner ---------------------------------------------------

    def run_step(self, step: dict) -> dict:
        """Run one task step, return its result dict."""
        action = step["action"]
        if action == "navigate":
            return self.navigate(step["url"])
        if action == "read":
            return self.read()
        if action == "click":
            return self.click(step["selector"])
        if action == "fill":
            return self.fill(step["selector"], step["value"])
        if action == "wait":
            return self.wait(float(step.get("seconds", 2.0)))
        if action == "screenshot":
            return self.screenshot(step.get("path"))
        if action == "press":
            return self.press(step["key"])
        if action == "scroll":
            return self.scroll(int(step.get("y", 800)))
        if action == "signin_wait":
            return self.wait_for_signin(int(step.get("timeout_seconds", 120)))
        if action == "get_text":
            return self.get_text(step["selector"])
        if action == "get_links":
            return self.get_links(int(step.get("max_links", 100)))
        if action == "evaluate":
            return self.evaluate(step["script"])
        raise ValueError(f"Unsupported action: {action!r}")

    def run_task(self, task: dict) -> list[dict]:
        """Run every step in a task, in order, return all results."""
        from .tasks import validate_task

        validate_task(task)
        if task.get("start_url"):
            self.navigate(task["start_url"])
        results: list[dict] = []
        for index, step in enumerate(task["steps"]):
            result = self.run_step(step)
            result = {"step": index, "action": step["action"], **result}
            results.append(result)
            print(json.dumps(result, default=str)[:500])
        return results
