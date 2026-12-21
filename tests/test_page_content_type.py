from email.message import Message

import pytest

import vfc.search as search_mod


class FakeResponse:
    def __init__(self, body: bytes, content_type: str | None):
        self.body = body
        self.headers = Message()
        if content_type is not None:
            self.headers["Content-Type"] = content_type
        self.asked: list = []

    def read(self, amount=None):
        self.asked.append(amount)
        return self.body if amount is None else self.body[:amount]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(self, response):
        self.response = response

    def open(self, req, timeout=None):
        return self.response


def _serve(monkeypatch, body, content_type):
    response = FakeResponse(body, content_type)
    monkeypatch.setattr(search_mod, "_page_opener", FakeOpener(response))
    return response


@pytest.mark.parametrize(
    "content_type",
    ["application/pdf", "video/mp4", "image/png", "application/octet-stream"],
)
def test_a_file_that_is_not_a_web_page_is_not_used(monkeypatch, content_type):
    _serve(monkeypatch, b"%PDF-1.7\n\x00\xff binary", content_type)
    with pytest.raises(ValueError):
        search_mod.fetch_page("https://example.com/report")


@pytest.mark.parametrize(
    "content_type",
    ["text/html; charset=utf-8", "application/xhtml+xml", "text/plain", None],
)
def test_web_pages_and_plain_text_are_read(monkeypatch, content_type):
    _serve(monkeypatch, b"<p>Twelve people walked on the Moon.</p>", content_type)
    assert "Twelve people walked on the Moon." in search_mod.fetch_page(
        "https://example.com/moon"
    )


def test_a_huge_page_is_not_read_whole(monkeypatch):
    response = _serve(monkeypatch, b"<p>word</p>" * 10, "text/html")
    search_mod.fetch_page("https://example.com/big")
    assert response.asked and all(
        amount is not None and amount <= 10_000_000 for amount in response.asked
    )
