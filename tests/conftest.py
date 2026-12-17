import pytest


@pytest.fixture(autouse=True)
def _search_backend_available(monkeypatch):
    """Runs pick a search backend up front; tests that care remove this."""
    monkeypatch.setenv("VFC_ALLOW_DDG", "1")
