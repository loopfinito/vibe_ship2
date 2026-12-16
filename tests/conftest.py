import pytest

from vibeship.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VIBESHIP_DB", str(tmp_path / "test.db"))
    return app.test_client()
