import pytest
from browser_agent_kit import handoff


class Dummy:
    attach = None
    def _require_page(self):
        raise AssertionError("must not touch the browser")


def test_otp_rejects_non_codes():
    for bad in ["", "12", "x" * 20, "12;34!"]:
        with pytest.raises(ValueError):
            handoff.enter_otp(Dummy(), "#c", bad)


def test_qr_needs_success_condition():
    with pytest.raises(ValueError):
        handoff.qr_login(Dummy(), "https://example.com")


def test_post_image_requires_attachment(tmp_path, monkeypatch):
    class R:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b'{"id": "1", "attachments": []}'
    monkeypatch.setattr(handoff, "_bot_token", lambda: "x")
    monkeypatch.setattr(handoff.urllib.request, "urlopen", lambda *a, **k: R())
    f = tmp_path / "a.png"; f.write_bytes(b"png")
    with pytest.raises(RuntimeError):
        handoff.post_image(str(f), "hi")
