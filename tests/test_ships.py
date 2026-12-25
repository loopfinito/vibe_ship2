import pytest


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


@pytest.fixture
def planets(client):
    return {
        name: client.post("/planets", json={"name": name, "x": 1, "y": 2}).get_json()["id"]
        for name in ("Mars", "Venus", "5")
    }


def test_create_ship_without_destinations(client):
    ship = client.post("/ships", json={"name": "Argo"}).get_json()
    assert ship["destinations"] == []


# Planet ids are 1 (Mars), 2 (Venus) and 3 (a planet named "5").
VALID_DESTINATIONS = [
    ([], []),
    ([2, 1], [2, 1]),
    (["Venus", "Mars"], [2, 1]),
    ([1, " Venus ", 1], [1, 2, 1]),
    ("Mars", [1]),
    ("5", [3]),
]
INVALID_DESTINATIONS = [
    None, 1, True, {}, "", "Pluto", "mars", [1, "Pluto"], [1, 999], [1, True],
    [1, None], [1.0], [[1]], [10**30], [-(10**30)],
]


@pytest.mark.parametrize("destinations, expected", VALID_DESTINATIONS)
def test_create_ship_with_destinations(client, planets, destinations, expected):
    response = client.post("/ships", json={"name": "Argo", "destinations": destinations})
    assert response.status_code == 201
    ship = response.get_json()
    assert ship["destinations"] == expected
    assert client.get("/ships").get_json() == [ship]


@pytest.mark.parametrize("destinations", INVALID_DESTINATIONS)
def test_create_ship_rejects_invalid_destinations(client, planets, destinations):
    response = client.post("/ships", json={"name": "Argo", "destinations": destinations})
    assert response.status_code == 400
    assert "destinations" in response.get_json()["error"]
    assert client.get("/ships").get_json() == []


@pytest.mark.parametrize("destinations, expected", VALID_DESTINATIONS)
def test_replace_destinations(client, planets, destinations, expected):
    other = client.post("/ships", json={"name": "Nautilus", "destinations": [1]}).get_json()
    ship = client.post("/ships", json={"name": "Argo", "destinations": [3, 3]}).get_json()
    response = client.put(
        f"/ships/{ship['id']}/destinations", json={"destinations": destinations}
    )
    assert response.status_code == 200
    updated = response.get_json()
    assert (updated["id"], updated["name"]) == (ship["id"], "Argo")
    assert updated["destinations"] == expected
    assert client.get("/ships").get_json() == [other, updated]


@pytest.mark.parametrize(
    "body", [[], {}, *({"destinations": value} for value in INVALID_DESTINATIONS)]
)
def test_replace_destinations_keeps_old_list_on_error(client, planets, body):
    ship = client.post("/ships", json={"name": "Argo", "destinations": [3, 1]}).get_json()
    response = client.put(f"/ships/{ship['id']}/destinations", json=body)
    assert response.status_code == 400
    assert "destinations" in response.get_json()["error"]
    assert client.get("/ships").get_json() == [ship]


@pytest.mark.parametrize("ship_id", [999, 10**30])
def test_replace_destinations_of_unknown_ship(client, ship_id):
    response = client.put(f"/ships/{ship_id}/destinations", json={"destinations": []})
    assert response.status_code == 404


def test_delete_ship_with_destinations(client, planets):
    ship = client.post("/ships", json={"name": "Argo", "destinations": [1, 2]}).get_json()
    assert client.delete(f"/ships/{ship['id']}").status_code == 204
    assert client.get("/ships").get_json() == []
    assert len(client.get("/planets").get_json()) == 3
