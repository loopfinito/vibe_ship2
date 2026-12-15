import pytest

from vibeship.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VIBESHIP_DB", str(tmp_path / "test.db"))
    return app.test_client()


def test_create_ship(client):
    response = client.post("/ships", json={"name": "  Nautilus "})
    assert response.status_code == 201
    ship = response.get_json()
    assert ship["name"] == "Nautilus"
    assert client.get("/ships").get_json() == [ship]


@pytest.mark.parametrize(
    "body", [{}, [], {"name": ""}, {"name": "   "}, {"name": 42}, {"name": "x" * 101}]
)
def test_create_ship_requires_valid_name(client, body):
    response = client.post("/ships", json=body)
    assert response.status_code == 400
    assert "name" in response.get_json()["error"]
    assert client.get("/ships").get_json() == []


def test_create_ship_rejects_malformed_json(client):
    response = client.post("/ships", data="{", content_type="application/json")
    assert response.status_code == 400
    assert response.get_json()["error"]


def test_delete_ship(client):
    first = client.post("/ships", json={"name": "Nautilus"}).get_json()
    second = client.post("/ships", json={"name": "Argo"}).get_json()
    assert client.delete(f"/ships/{first['id']}").status_code == 204
    assert client.get("/ships").get_json() == [second]


def test_delete_unknown_ship(client):
    response = client.delete("/ships/999")
    assert response.status_code == 404
    assert response.get_json() == {"error": "Ship not found"}
