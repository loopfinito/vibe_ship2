import pytest


def test_create_planet(client):
    response = client.post("/planets", json={"name": "  Mars ", "x": -3, "y": 4.5})
    assert response.status_code == 201
    planet = response.get_json()
    port = {"docked": [], "queue": []}
    assert planet == {"id": planet["id"], "name": "Mars", "x": -3, "y": 4.5, "port": port}
    assert client.get("/planets").get_json() == [planet]


def test_create_planet_at_origin(client):
    response = client.post("/planets", json={"name": "Origin", "x": 0, "y": 0})
    assert response.status_code == 201


@pytest.mark.parametrize("body", [[], {}, {"name": " "}, {"name": 42}, {"name": "x" * 101}])
def test_create_planet_requires_valid_name(client, body):
    if isinstance(body, dict):
        body = {**body, "x": 1, "y": 2}
    response = client.post("/planets", json=body)
    assert response.status_code == 400
    assert "name" in response.get_json()["error"]
    assert client.get("/planets").get_json() == []


@pytest.mark.parametrize("key", ["x", "y"])
@pytest.mark.parametrize(
    "value", [None, "1", True, [1], float("nan"), float("inf"), 10**400]
)
def test_create_planet_rejects_invalid_coordinate(client, key, value):
    body = {"name": "Mars", "x": 1, "y": 2, key: value}
    response = client.post("/planets", json=body)
    assert response.status_code == 400
    assert response.get_json()["error"].startswith(f"{key} is required")
    assert client.get("/planets").get_json() == []


@pytest.mark.parametrize("key", ["x", "y"])
def test_create_planet_requires_both_coordinates(client, key):
    body = {"name": "Mars", "x": 1, "y": 2}
    del body[key]
    assert client.post("/planets", json=body).status_code == 400


def test_delete_planet(client):
    first = client.post("/planets", json={"name": "Mars", "x": 1, "y": 2}).get_json()
    second = client.post("/planets", json={"name": "Venus", "x": 3, "y": 4}).get_json()
    assert client.delete(f"/planets/{first['id']}").status_code == 204
    assert client.get("/planets").get_json() == [second]


def test_delete_unknown_planet(client):
    response = client.delete("/planets/999")
    assert response.status_code == 404
    assert response.get_json() == {"error": "Planet not found"}


def test_create_planet_rejects_duplicate_name(client):
    planet = client.post("/planets", json={"name": "Mars", "x": 1, "y": 2}).get_json()
    response = client.post("/planets", json={"name": " Mars ", "x": 3, "y": 4})
    assert response.status_code == 409
    assert response.get_json() == {"error": "A planet with this name already exists"}
    assert client.get("/planets").get_json() == [planet]


def test_delete_planet_removes_it_from_ships(client):
    mars = client.post("/planets", json={"name": "Mars", "x": 1, "y": 2}).get_json()["id"]
    venus = client.post("/planets", json={"name": "Venus", "x": 3, "y": 4}).get_json()["id"]
    earth = client.post("/planets", json={"name": "Earth", "x": 0, "y": 0}).get_json()["id"]
    client.post("/ships", json={"name": "Argo", "destinations": [venus, mars, earth, mars]})
    assert client.delete(f"/planets/{mars}").status_code == 204
    assert client.get("/ships").get_json()[0]["destinations"] == [venus, earth]
