import pytest

from vibeship import main


class Clock:
    """Time seen by the API; it only moves when a test changes it."""

    time = 1_000_000.0


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(main, "now", lambda: clock.time)
    return clock


@pytest.fixture
def client(tmp_path, monkeypatch, clock):
    monkeypatch.setenv("VIBESHIP_DB", str(tmp_path / "test.db"))
    return main.app.test_client()
