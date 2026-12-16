import re


def test_web_app_and_its_files_are_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert page.mimetype == "text/html"
    files = re.findall(r'(?:src|href)="(/[^"]+)"', page.text)
    assert files
    for file in files:
        assert client.get(file).status_code == 200


def test_world_matches_the_lists(client):
    client.post("/planets", json={"name": "Mars", "x": 1, "y": 2})
    for _ in range(4):
        client.post("/ships", json={"name": "Argo", "destinations": "Mars"})
    world = client.get("/world").get_json()
    assert world == {
        "planets": client.get("/planets").get_json(),
        "ships": client.get("/ships").get_json(),
    }
    assert world["planets"][0]["port"] == {"docked": [1, 2, 3], "queue": [4]}
