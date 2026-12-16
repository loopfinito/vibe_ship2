import copy
import random
import sqlite3

import pytest

from vibeship.traffic import DOCKED, PORT_SLOTS, WAITING, Ship, World


@pytest.fixture
def api(client, clock):
    return Api(client, clock)


class Api:
    """Planets 1 (A, at 0,0), 2 (B, at 30,40: 50 away) and 3 (C, at 0,100)."""

    def __init__(self, client, clock):
        self.client, self.clock = client, clock
        for name, x, y in (("A", 0, 0), ("B", 30, 40), ("C", 0, 100)):
            client.post("/planets", json={"name": name, "x": x, "y": y})

    def add(self, *destinations, **fields):
        body = {"name": "Argo", "destinations": list(destinations), **fields}
        response = self.client.post("/ships", json=body)
        assert response.status_code == 201
        return response.get_json()["id"]

    def wait(self, seconds):
        self.clock.time += seconds

    def ship(self, ship_id):
        return next(s for s in self.client.get("/ships").get_json() if s["id"] == ship_id)

    def state(self, ship_id):
        ship = self.ship(ship_id)
        return ship["status"], ship["planet_id"], ship["seconds_left"]

    def position(self, ship_id):
        ship = self.ship(ship_id)
        return ship["x"], ship["y"]

    def port(self, planet_id):
        planets = self.client.get("/planets").get_json()
        port = next(p["port"] for p in planets if p["id"] == planet_id)
        return port["docked"], port["queue"]

    def reroute(self, ship_id, *destinations):
        url = f"/ships/{ship_id}/destinations"
        response = self.client.put(url, json={"destinations": list(destinations)})
        assert response.status_code == 200
        return response.get_json()


def test_ship_without_destinations_is_idle(api):
    ship = api.ship(api.add())
    assert ship["status"] == "idle"
    assert ship["speed"] == 1
    assert [ship[k] for k in ("x", "y", "planet_id", "seconds_left")] == [None] * 4


def test_ship_flies_between_its_destinations_in_a_loop(api):
    ship = api.add(1, 2, speed=5)  # 10 s per flight
    assert api.state(ship) == ("docked", 1, 10)
    assert api.port(1) == ([ship], [])
    api.wait(9)
    assert api.state(ship) == ("docked", 1, 1)
    api.wait(1)
    assert api.state(ship) == ("travelling", 2, 10)
    assert api.port(1) == ([], [])
    api.wait(5)
    assert api.position(ship) == (15, 20)
    api.wait(5)
    assert api.state(ship) == ("docked", 2, 10)
    assert api.position(ship) == (30, 40)
    api.wait(10)
    assert api.state(ship) == ("travelling", 1, 10)
    api.wait(10)
    assert api.state(ship) == ("docked", 1, 10)


def test_long_absence_is_caught_up(api):
    ship = api.add(1, 2, speed=5)  # the whole loop takes 40 s
    api.wait(40 * 1000 + 15)
    assert api.state(ship) == ("travelling", 2, 5)


def test_port_queue_is_first_come_first_served(api):
    ships = []
    for _ in range(5):
        ships.append(api.add(1, 2))
        api.wait(1)
    assert api.port(1) == (ships[:3], ships[3:])
    assert api.state(ships[3]) == ("waiting", 1, None)
    assert api.position(ships[3]) == (0, 0)
    api.wait(5)  # ship 0 leaves after 10 s
    assert api.port(1) == (ships[1:4], ships[4:])
    assert api.state(ships[3]) == ("docked", 1, 10)  # the stay starts at docking
    api.wait(1)
    assert api.port(1) == (ships[2:5], [])


def test_arrival_finds_the_slot_freed_at_the_same_instant(api):
    late = api.add(2, 1, speed=5)  # reaches A after 20 s
    api.wait(10)
    docked = [api.add(1, 3) for _ in range(3)]
    assert api.port(1) == (docked, [])
    api.wait(10)
    assert api.port(1) == ([late], [])


def test_single_destination_goes_behind_waiting_ships(api):
    ships = [api.add(1) for _ in range(4)]
    api.wait(10)
    # ships 0 to 2 leave, 3 docks first, then 0 and 1 come back
    assert api.port(1) == ([ships[0], ships[1], ships[3]], [ships[2]])


def test_reroute_in_flight_starts_from_current_position(api):
    ship = api.add(1, 2, speed=5)
    api.wait(15)
    rerouted = api.reroute(ship, 1)
    assert (rerouted["x"], rerouted["y"]) == (15, 20)
    assert (rerouted["status"], rerouted["planet_id"]) == ("travelling", 1)
    assert rerouted["seconds_left"] == 5
    api.wait(5)
    assert api.state(ship) == ("docked", 1, 10)


def test_reroute_frees_slot_and_queue(api):
    ships = [api.add(1) for _ in range(5)]
    api.reroute(ships[3], 2)
    assert api.port(1) == (ships[:3], [ships[4]])
    api.reroute(ships[0], 2)
    assert api.port(1) == ([ships[1], ships[2], ships[4]], [])
    assert api.state(ships[0]) == ("travelling", 2, 50)


def test_clear_then_restart_keeps_position(api):
    ship = api.add(2)
    cleared = api.reroute(ship)
    assert (cleared["status"], cleared["x"], cleared["y"]) == ("idle", 30, 40)
    assert api.port(2) == ([], [])
    api.wait(100)
    api.reroute(ship, 1)
    assert api.state(ship) == ("travelling", 1, 50)


def test_failed_reroute_changes_nothing(api):
    ship = api.add(1, 2)
    api.wait(12)
    before = api.ship(ship)
    url = f"/ships/{ship}/destinations"
    assert api.client.put(url, json={"destinations": [99]}).status_code == 400
    assert api.ship(ship) == before


def test_delete_ship_frees_its_slot(api):
    ships = [api.add(1) for _ in range(4)]
    assert api.client.delete(f"/ships/{ships[1]}").status_code == 204
    assert api.port(1) == ([ships[0], ships[2], ships[3]], [])


def test_delete_planet_sends_ships_to_next_destination(api):
    docked = [api.add(2, 1) for _ in range(3)]
    waiting = api.add(2, 3)
    stranded = api.add(2)
    flying = api.add(1, 2, 3, speed=5)
    api.wait(5)
    assert api.client.delete("/planets/2").status_code == 204
    for ship in docked:
        assert api.state(ship) == ("travelling", 1, 50)
    assert api.state(waiting)[:2] == ("travelling", 3)
    assert api.state(stranded) == ("idle", None, None)
    assert api.position(stranded) == (30, 40)
    assert api.state(flying) == ("docked", 1, 5)
    api.wait(5)
    assert api.state(flying) == ("travelling", 3, 20)


def test_delete_planet_while_flying_to_it(api):
    ship = api.add(1, 2, speed=5)
    api.wait(15)
    assert api.client.delete("/planets/2").status_code == 204
    assert api.position(ship) == (15, 20)
    assert api.state(ship) == ("travelling", 1, 5)


@pytest.mark.parametrize("speed", [0, -1, None, "2", True, float("inf"), float("nan")])
def test_speed_must_be_positive(api, speed):
    response = api.client.post("/ships", json={"name": "Argo", "speed": speed})
    assert response.status_code == 400
    assert "speed" in response.get_json()["error"]
    assert api.client.get("/ships").get_json() == []


def test_endless_flight_gives_valid_json(api):
    for name, x in (("Far", 1e308), ("Other side", -1e308)):
        api.client.post("/planets", json={"name": name, "x": x, "y": 0})
    ship = api.add("Far", "Other side", speed=1e-9)
    api.wait(20)
    assert api.state(ship) == ("travelling", 5, None)
    assert "NaN" not in api.client.get("/ships").text
    assert "Infinity" not in api.client.get("/ships").text


def test_ships_stay_still_when_the_clock_goes_backwards(api):
    ship = api.add(1, 2, speed=5)
    api.wait(15)
    before = api.ship(ship)
    api.wait(-100)
    assert api.ship(ship) == before
    api.wait(5)
    assert api.state(ship) == ("docked", 2, 10)


def test_many_small_steps_give_the_same_state_as_one_jump():
    rng = random.Random(4)
    planets = {i: (rng.randint(0, 9), rng.randint(0, 9)) for i in range(4)}
    ships = [
        Ship(i, "s", rng.choice([0.5, 1, 3]), route=dict(enumerate(rng.choices(range(4), k=3))))
        for i in range(30)
    ]
    stepped = World(planets, ships)
    stepped.advance(0)
    jumped = copy.deepcopy(stepped)
    jumped.advance(1000)
    for step in range(1, 2001):
        # rebuild the world each time, as each request does
        stepped = World(planets, list(stepped.ships.values()))
        stepped.advance(step / 2)
        for planet_id, port in stepped.ports.items():
            assert len(port.docked) <= PORT_SLOTS
            assert not port.queue or len(port.docked) == PORT_SLOTS
            here = [s for s in stepped.ships.values() if s.planet_id == planet_id]
            assert port.docked == {s.id for s in here if s.status == DOCKED}
            assert {i for _, i in port.queue} == {s.id for s in here if s.status == WAITING}
    assert stepped.ships == jumped.ships


def test_database_from_step_3_is_upgraded(client, tmp_path):
    db = sqlite3.connect(tmp_path / "test.db")
    db.executescript("""
        CREATE TABLE ships (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL);
        CREATE TABLE planets (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            x REAL NOT NULL, y REAL NOT NULL);
        CREATE TABLE ship_destinations (
            ship_id INTEGER NOT NULL REFERENCES ships (id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            planet_id INTEGER NOT NULL REFERENCES planets (id) ON DELETE CASCADE,
            PRIMARY KEY (ship_id, position));
        INSERT INTO ships (name) VALUES ('Argo'), ('Nautilus');
        INSERT INTO planets (name, x, y) VALUES ('Mars', 1, 2);
        INSERT INTO ship_destinations VALUES (1, 0, 1);
    """)
    db.close()
    argo, nautilus = client.get("/ships").get_json()
    assert (argo["name"], argo["speed"], argo["status"]) == ("Argo", 1, "docked")
    assert (nautilus["name"], nautilus["status"]) == ("Nautilus", "idle")
