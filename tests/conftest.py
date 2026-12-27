import pytest


@pytest.fixture(autouse=True)
def cli_mode(monkeypatch):
    """Importing the server sets GEO_SERVER_MODE; keep it from leaking between tests."""
    monkeypatch.delenv("GEO_SERVER_MODE", raising=False)
