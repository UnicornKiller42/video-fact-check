import pytest


@pytest.fixture(autouse=True)
def _search_backend_available(monkeypatch):
    """Runs pick a search backend up front; tests that care remove this."""
    monkeypatch.setenv("VFC_ALLOW_DDG", "1")


@pytest.fixture(autouse=True)
def _yt_dlp_version_checked(monkeypatch):
    """Skip the yt-dlp version check; test_yt_dlp_version.py turns it back on."""
    import vfc.transcribe as transcribe_mod

    monkeypatch.setattr(transcribe_mod, "_yt_dlp_checked", True)
