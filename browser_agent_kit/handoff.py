"""Human-handoff helpers: QR-code login and OTP/2FA entry.

Security rules (same as the rest of the kit):
- Codes are typed once and never stored, logged or echoed (results show only the length).
- No captcha solving or bypass. Captchas keep the screenshot-and-alert handoff (agent.guard).
- Passwords are never typed (agent.fill refuses password selectors).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.request
import uuid
from pathlib import Path

ALERTS_CHANNEL = "1548931784916340757"

# Tried in order; first visible match wins. Override with --qr-selector.
QR_SELECTORS = [
    "div[class*='qrCode'] canvas, div[class*='qrCode']",      # Discord web
    "div[data-ref] canvas, canvas[aria-label*='scan' i]",     # WhatsApp web
    "canvas[aria-label*='QR' i], img[alt*='QR' i], svg[aria-label*='QR' i]",
    "[class*='qr' i] canvas, [class*='qr' i] img, [class*='qr' i] svg",
    "[data-testid*='qr' i]",
]
REFRESH_BUTTON = re.compile(r"refresh|reload|regenerate|new (qr|code)|try again", re.I)


def _bot_token() -> str:
    env = Path.home() / ".jarvis" / ".env"
    for line in env.read_text().splitlines():
        if line.startswith("DISCORD_BOT_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("DISCORD_BOT_TOKEN not found in ~/.jarvis/.env")


def post_image(path: str, text: str, channel: str = ALERTS_CHANNEL) -> str:
    """Upload an image with text to a Discord channel (notify cannot attach files).

    Returns the Discord message id. Raises on failure.
    """
    data = Path(path).read_bytes()
    boundary = uuid.uuid4().hex
    name = Path(path).name
    payload = json.dumps({"content": text, "attachments": [{"id": 0, "filename": name}]})
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\n'
        f"Content-Type: application/json\r\n\r\n{payload}\r\n".encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="files[0]"; filename="{name}"\r\n'
        f"Content-Type: image/png\r\n\r\n".encode() + data + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel}/messages",
        data=b"".join(parts), method="POST",
        headers={
            "Authorization": f"Bot {_bot_token()}",
            "User-Agent": "BlackBirdOps/1.0 (personal assistant; +https://syntave.com)",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read())
    if not body.get("attachments"):
        raise RuntimeError("Discord accepted the message but returned no attachment")
    return body["id"]


def find_qr(page, selector: str | None = None):
    """Return a visible locator for the QR element, or None."""
    for sel in ([selector] if selector else QR_SELECTORS):
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                box = loc.bounding_box()
                if box and box["width"] >= 60 and box["height"] >= 60:
                    return loc
        except Exception:
            continue
    return None


def _logged_in(agent, cookie, selector, url_gone, page=None) -> bool:
    page = page or agent._require_page()
    if url_gone and url_gone not in page.url:
        return True
    if cookie and cookie in {c["name"] for c in agent._context.cookies()}:
        return True
    if selector:
        try:
            return page.locator(selector).first.is_visible()
        except Exception:
            return False
    return False


def qr_login(agent, url: str, *, cookie: str | None = None, selector: str | None = None,
             url_gone: str | None = None, qr_selector: str | None = None,
             text: str = "Scan this with your phone", wait_seconds: int = 300,
             refresh_seconds: int = 90, shot_dir: str | None = None, notify: bool = True) -> dict:
    """Open a login page, send its QR to Discord #alerts, poll until signed in.

    Re-sends the QR when it changes (rotates/expires) or every refresh_seconds, after
    clicking a refresh button if the page shows one. Signed in = cookie present, selector
    visible, or URL no longer contains url_gone (at least one condition required).
    """
    if not (cookie or selector or url_gone):
        raise ValueError("qr_login needs --cookie, --selector or --url-gone to know when you're in")
    agent.navigate(url)
    page = agent._require_page()
    shots = Path(shot_dir or Path.home() / ".browser-agent-kit" / "shots")
    shots.mkdir(parents=True, exist_ok=True)
    if _logged_in(agent, cookie, selector, url_gone):
        return {"signed_in": True, "already": True, "qr_sent": 0, "url": page.url}
    deadline = time.time() + wait_seconds
    sent, last_hash, last_sent, ids = 0, None, 0.0, []
    while time.time() < deadline:
        if _logged_in(agent, cookie, selector, url_gone):
            return {"signed_in": True, "qr_sent": sent, "message_ids": ids, "url": page.url}
        qr = find_qr(page, qr_selector)
        if qr is None:
            time.sleep(2)
            continue
        now = time.time()
        expired = now - last_sent >= refresh_seconds
        if expired and sent:
            for btn in page.get_by_role("button").all()[:15]:
                try:
                    if REFRESH_BUTTON.search(btn.inner_text(timeout=500) or "") and btn.is_visible():
                        btn.click()
                        page.wait_for_timeout(1500)
                        break
                except Exception:
                    continue
            qr = find_qr(page, qr_selector) or qr
        png = qr.screenshot()
        h = hashlib.sha1(png).hexdigest()
        changed = last_hash is not None and h != last_hash and now - last_sent >= 20
        if sent == 0 or expired or changed:
            f = shots / f"qr-{int(now)}.png"
            f.write_bytes(png)
            if notify:
                ids.append(post_image(str(f), f"{text} ({page.url.split('?')[0]})"))
            sent += 1
            last_hash, last_sent = h, now
        time.sleep(3)
    return {"signed_in": False, "qr_sent": sent, "message_ids": ids, "url": page.url,
            "error": "timed out waiting for QR scan"}


def enter_otp(agent, selector: str, code: str, *, url: str | None = None,
              submit: str | None = None, cookie: str | None = None,
              check_selector: str | None = None, url_gone: str | None = None,
              wait_seconds: int = 15) -> dict:
    """Type a one-time code into a field, submit, verify login. Code is never stored or echoed."""
    code = re.sub(r"[\s-]", "", code)
    if not re.fullmatch(r"[A-Za-z0-9]{4,12}", code):
        raise ValueError("That does not look like an OTP code (4-12 letters/digits)")
    if url:
        agent.navigate(url)
    page = agent._require_page()
    if not url:
        # Mid-login 2FA lives in an existing tab: find the open tab that shows the field.
        for cand in agent._context.pages:
            try:
                if cand.locator(selector).first.is_visible():
                    page = cand
                    break
            except Exception:
                continue
        else:
            raise RuntimeError(f"No open tab shows {selector!r}; pass --url or fix the selector")
    field = page.locator(selector).first
    field.wait_for(state="visible")
    field.fill("")
    field.type(code, delay=60)
    if submit:
        page.locator(submit).first.click()
    else:
        page.keyboard.press("Enter")
    n = len(code)
    code = None  # noqa: F841  (drop the reference)
    res = {"typed": True, "code_length": n, "submitted": submit or "Enter"}
    if not (cookie or check_selector or url_gone):
        res["verified"] = None
        res["note"] = "no session check given; unverified"
        return res
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        page.wait_for_timeout(1000)
        if _logged_in(agent, cookie, check_selector, url_gone, page):
            res.update(verified=True, url=page.url)
            return res
    res.update(verified=False, url=page.url)
    return res
