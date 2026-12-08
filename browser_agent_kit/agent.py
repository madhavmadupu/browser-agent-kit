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

import fcntl
import json
import time
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_PROFILE_DIR = Path.home() / ".browser-agent-kit" / "profile"
DEFAULT_SHOTS_DIR = Path("shots")
ALLOWED_SCHEMES = {"http", "https"}
# URL fragments that mean "still on a sign-in, challenge or verification page".
CHALLENGE_MARKERS = (
    "signin", "sign-in", "login", "log-in", "logon", "auth", "challenge",
    "captcha", "verify", "2fa", "mfa", "checkpoint", "recaptcha", "consent",
)


class ProfileBusyError(RuntimeError):
    """Another process is already using this profile."""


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
        attach: str | None = None,
        channel: str | None = "chrome",
        allow_evaluate: bool = False,
        allow_any_scheme: bool = False,
    ) -> None:
        self.profile_dir = Path(profile_dir) if profile_dir else DEFAULT_PROFILE_DIR
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.shots_dir = Path(shots_dir) if shots_dir else DEFAULT_SHOTS_DIR
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        self.attach = attach
        self.channel = channel
        self.allow_evaluate = allow_evaluate
        self.allow_any_scheme = allow_any_scheme
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._lock_file = None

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
        if self.attach:
            self._playwright = sync_playwright().start()
            try:
                self._browser = self._playwright.chromium.connect_over_cdp(self.attach)
            except Exception as exc:
                self._playwright.stop()
                self._playwright = None
                raise RuntimeError(
                    f"Could not attach to {self.attach}. Is Chrome running "
                    f"with --remote-debugging-port? ({exc})"
                ) from exc
            self._context = (
                self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()
            )
            self._context.set_default_timeout(self.timeout_ms)
            # Own tab, so the user's open tabs are never touched.
            self._page = self._context.new_page()
            return

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._acquire_lock()
        self._playwright = sync_playwright().start()
        kwargs = dict(
            headless=self.headless,
            timeout=self.timeout_ms,
            args=["--no-first-run", "--disable-dev-shm-usage"],
        )
        try:
            try:
                self._context = self._playwright.chromium.launch_persistent_context(
                    str(self.profile_dir), channel=self.channel, **kwargs
                )
            except Exception as exc:
                if self.channel and "Executable doesn't exist" in str(exc):
                    # Real Chrome not installed, fall back to bundled Chromium.
                    self._context = self._playwright.chromium.launch_persistent_context(
                        str(self.profile_dir), **kwargs
                    )
                else:
                    raise
        except Exception:
            self._playwright.stop()
            self._playwright = None
            self._release_lock()
            raise
        self._context.set_default_timeout(self.timeout_ms)
        self._page = self._context.pages[0] if self._context.pages else self._context.new_page()

    def _acquire_lock(self) -> None:
        """Take an exclusive lock on the profile, or fail with a clear message."""
        lock_path = self.profile_dir.parent / (self.profile_dir.name + ".lock")
        self._lock_file = open(lock_path, "w")
        try:
            fcntl.flock(self._lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self._lock_file.close()
            self._lock_file = None
            raise ProfileBusyError(
                f"Profile {self.profile_dir} is in use by another run. "
                "Wait for it to finish, use --profile for a separate one, "
                "or use --attach to share a running Chrome."
            ) from exc

    def _release_lock(self) -> None:
        if self._lock_file is not None:
            try:
                fcntl.flock(self._lock_file, fcntl.LOCK_UN)
            finally:
                self._lock_file.close()
                self._lock_file = None

    def stop(self) -> None:
        """Close the browser cleanly, keeping the profile on disk."""
        if self.attach:
            # Only close our own tab. The shared Chrome keeps running.
            if self._page is not None:
                try:
                    self._page.close()
                except Exception:
                    pass
            self._context = None
            self._browser = None
        elif self._context is not None:
            self._context.close()
            self._context = None
        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None
        self._page = None
        self._release_lock()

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
        scheme = urlparse(url).scheme.lower()
        if scheme not in ALLOWED_SCHEMES and not self.allow_any_scheme:
            raise ValueError(
                f"Refusing to open {scheme or 'scheme-less'!r} URL. "
                "Only http and https are allowed (use --allow-any-scheme to override)."
            )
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
        if not self.allow_evaluate:
            raise PermissionError(
                "The evaluate action is disabled. Re-run with --allow-evaluate "
                "only for task files you wrote or reviewed."
            )
        page = self._require_page()
        return {"result": page.evaluate(script)}

    @staticmethod
    def _looks_like_signin(url: str) -> bool:
        parsed = urlparse(url)
        haystack = (parsed.netloc.split(":")[0].split(".")[0] + parsed.path).lower()
        return parsed.scheme not in ALLOWED_SCHEMES or any(m in haystack for m in CHALLENGE_MARKERS)

    def wait_for_signin(
        self,
        timeout_seconds: int = 120,
        cookie: str | None = None,
        selector: str | None = None,
    ) -> dict:
        """Wait for the user to sign in by hand in the browser window.

        Success is decided, strongest first, by:
        1. `cookie`: a named cookie exists (for example SID for Google),
        2. `selector`: a logged-in-only element is visible,
        3. fallback heuristic: the URL has left every sign-in and
           challenge marker and stayed there for two checks in a row.
        The result says which check passed. Heuristic results are marked
        "confidence": "low". It never asks for, reads, or stores a
        password, code, or token (only cookie names are looked at).
        """
        page = self._require_page()
        deadline = time.time() + timeout_seconds
        print("Sign in by hand in the browser window, then come back here.")
        print("This agent will not ask for your password or code.")
        stable = 0
        while time.time() < deadline:
            url = page.url
            if cookie:
                names = {c["name"] for c in self._context.cookies()}
                if cookie in names:
                    return {"signed_in_url": url, "check": f"cookie:{cookie}", "confidence": "high"}
            elif selector:
                try:
                    if page.locator(selector).first.is_visible():
                        return {"signed_in_url": url, "check": f"selector:{selector}", "confidence": "high"}
                except Exception:
                    pass
            else:
                stable = 0 if self._looks_like_signin(url) else stable + 1
                if stable >= 2:
                    return {"signed_in_url": url, "check": "url-heuristic", "confidence": "low"}
            time.sleep(3)
        raise TimeoutError(
            f"No sign-in detected within {timeout_seconds} seconds. "
            "Sign in by hand and run the task again."
        )


    # -- downloads, session check, blockers ----------------------------

    def download(self, url: str | None = None, selector: str | None = None,
                 dest_dir: str | None = None) -> dict:
        """Download a file by URL or by clicking a selector. Returns path and size."""
        if not url and not selector:
            raise ValueError("download needs a url or a selector")
        page = self._require_page()
        out = Path(dest_dir or Path.home() / ".browser-agent-kit" / "downloads").expanduser()
        out.mkdir(parents=True, exist_ok=True)
        if selector:
            with page.expect_download(timeout=self.timeout_ms) as info:
                page.locator(selector).first.click()
            dl = info.value
            name = dl.suggested_filename
            target = out / name
            dl.save_as(str(target))
        else:
            scheme = urlparse(url).scheme.lower()
            if scheme not in ALLOWED_SCHEMES and not self.allow_any_scheme:
                raise ValueError("download: only http(s) URLs are allowed")
            resp = self._context.request.get(url, timeout=self.timeout_ms)
            if not resp.ok:
                raise RuntimeError(f"download failed: HTTP {resp.status} for {url}")
            name = Path(urlparse(url).path).name or "download.bin"
            target = out / name
            target.write_bytes(resp.body())
        n, base = 1, target
        size = target.stat().st_size
        if size == 0:
            raise RuntimeError(f"download produced an empty file: {target}")
        return {"path": str(target), "size": size, "name": name}

    def check_signed_in(self, cookie: str | None = None, selector: str | None = None,
                        url: str | None = None) -> dict:
        """Non-blocking sign-in check by cookie name and/or logged-in-only selector."""
        if url:
            self.navigate(url)
        page = self._require_page()
        res = {"url": page.url, "checks": {}}
        if cookie:
            res["checks"][f"cookie:{cookie}"] = cookie in {c["name"] for c in self._context.cookies()}
        if selector:
            try:
                page.locator(selector).first.wait_for(state="visible", timeout=min(self.timeout_ms, 8000))
                res["checks"][f"selector:{selector}"] = True
            except Exception:
                res["checks"][f"selector:{selector}"] = False
        if not res["checks"]:
            raise ValueError("check_signed_in needs a cookie and/or selector")
        res["signed_in"] = all(res["checks"].values())
        return res

    def detect_blocker(self) -> dict | None:
        """Detect captcha / 2FA / login wall / bot block on the current page.

        Detection only: it never solves or bypasses anything. Returns
        {"kind", "what_to_do", "url"} or None.
        """
        page = self._require_page()
        url = page.url
        try:
            text = page.inner_text("body")[:6000].lower()
        except Exception:
            text = ""
        try:
            title = page.title().lower()
        except Exception:
            title = ""
        frames = " ".join(f.url for f in page.frames).lower()
        has_pw = False
        try:
            has_pw = page.locator("input[type=password]:visible").count() > 0
        except Exception:
            pass
        kind = None
        if any(k in frames for k in ("recaptcha", "hcaptcha", "challenges.cloudflare.com", "arkoselabs")) \
                or any(k in text for k in ("i'm not a robot", "i am not a robot", "solve the puzzle", "select all images")):
            kind = "captcha"
        elif any(k in text for k in ("verify you are human", "unusual traffic", "access denied", "are you a robot",
                                      "request blocked", "checking your browser", "just a moment")) \
                or "just a moment" in title:
            kind = "bot_block"
        elif any(k in text for k in ("two-factor", "2-step verification", "verification code", "enter the code",
                                      "authentication code", "approve this sign-in", "check your phone")):
            kind = "2fa"
        elif has_pw or self._looks_like_signin(url):
            kind = "login_wall"
        if not kind:
            return None
        todo = {
            "captcha": "solve the captcha",
            "bot_block": "clear the bot check (click through / wait)",
            "2fa": "complete the 2FA prompt (code or phone approval)",
            "login_wall": "log in",
        }[kind]
        return {"kind": kind, "url": url, "what_to_do": todo}

    def guard(self, notify: bool = True, wait_seconds: int = 600, shot: str | None = None) -> dict:
        """If a blocker is present: stop, screenshot, notify Madhav, wait until it clears."""
        b = self.detect_blocker()
        if not b:
            return {"blocked": False}
        import subprocess
        b["screenshot"] = self.screenshot(shot)["screenshot"]
        host = urlparse(b["url"]).netloc
        msg = f"Jarvis needs you over AnyDesk: {b['what_to_do']} on {host} in Jarvis Chrome, then I'll continue."
        if notify:
            notify_bin = Path.home() / ".jarvis" / "bin" / "notify"
            if notify_bin.exists():
                subprocess.run([str(notify_bin), msg, "Browser blocked"], timeout=30, check=False)
        b["message"] = msg
        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            time.sleep(5)
            if not self.detect_blocker():
                b["resumed"] = True
                return {"blocked": True, **b}
        b["resumed"] = False
        return {"blocked": True, **b}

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
            return self.wait_for_signin(
                int(step.get("timeout_seconds", 120)),
                cookie=step.get("cookie"),
                selector=step.get("selector"),
            )
        if action == "get_text":
            return self.get_text(step["selector"])
        if action == "get_links":
            return self.get_links(int(step.get("max_links", 100)))
        if action == "evaluate":
            return self.evaluate(step["script"])
        if action == "download":
            return self.download(step.get("url"), step.get("selector"), step.get("dest_dir"))
        if action == "check_signed_in":
            return self.check_signed_in(step.get("cookie"), step.get("selector"), step.get("url"))
        if action == "detect_blocker":
            return {"blocker": self.detect_blocker()}
        if action == "guard":
            return self.guard(wait_seconds=int(step.get("wait_seconds", 600)))
        raise ValueError(f"Unsupported action: {action!r}")

    def run_task(self, task: dict, out: str | Path | None = None) -> dict:
        """Run every step in order. Stops at the first failure.

        Returns {"ok", "results", "failed_step", "error"}. Results of the
        steps that did run are always kept. On failure a screenshot is
        saved. With `out`, the full untruncated report is written as JSON.
        """
        from .tasks import validate_task

        validate_task(task)
        results: list[dict] = []
        report: dict = {"name": task.get("name"), "ok": True, "results": results,
                        "failed_step": None, "error": None}
        try:
            if task.get("start_url"):
                self.navigate(task["start_url"])
            for index, step in enumerate(task["steps"]):
                try:
                    result = self.run_step(step)
                except Exception as exc:  # report and stop, keep earlier results
                    shot = None
                    try:
                        shot = self.screenshot(
                            str(self.shots_dir / f"fail-{time.strftime('%Y%m%d-%H%M%S')}-step{index}.png")
                        )["screenshot"]
                    except Exception:
                        pass
                    failure = {"step": index, "action": step["action"], "ok": False,
                               "error": f"{type(exc).__name__}: {exc}", "screenshot": shot}
                    results.append(failure)
                    report.update(ok=False, failed_step=index, error=failure["error"])
                    print(json.dumps(failure, default=str)[:500])
                    break
                result = {"step": index, "action": step["action"], "ok": True, **result}
                results.append(result)
                print(json.dumps(result, default=str)[:500])
        finally:
            if out:
                out_path = Path(out)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        return report
