import sqlite3
import time

import pytest

from vibeship import main, mover


@pytest.fixture
def ship(client):
    for name, x in (("A", 0), ("B", 10)):
        client.post("/planets", json={"name": name, "x": x, "y": 0})
    body = {"name": "Argo", "destinations": ["A", "B"]}
    return client.post("/ships", json=body).get_json()


@pytest.fixture
def thread():
    thread = mover.Mover(interval=0.01)
    yield thread
    thread.stop()


def saved_status(tmp_path):
    db = sqlite3.connect(tmp_path / "test.db")
    try:
        return db.execute("SELECT status FROM ships").fetchone()[0]
    finally:
        db.close()


def wait_until(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def resume():
    with main.app.app_context():
        main.resume()


def test_thread_moves_ships_without_requests(ship, clock, thread, tmp_path):
    thread.start()
    clock.time += 12
    wait_until(lambda: saved_status(tmp_path) == "travelling")


def test_thread_survives_an_error(ship, clock, thread, tmp_path, monkeypatch):
    calls = []

    def failing_once():
        calls.append(1)
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        return main.current_world()

    monkeypatch.setattr(mover, "current_world", failing_once)
    clock.time += 12
    thread.start()
    wait_until(lambda: saved_status(tmp_path) == "travelling")


def test_thread_stops(client):
    thread = mover.Mover(interval=0.01)
    thread.start()
    thread.stop()
    assert not thread.is_alive()


def test_ships_pause_while_the_server_is_stopped(client, ship, clock):
    clock.time += 14
    before = client.get("/world").get_json()
    assert before["ships"][0]["x"] == 4
    clock.time += 100_000
    resume()
    assert client.get("/world").get_json() == before
    clock.time += 1
    assert client.get("/ships").get_json()[0]["x"] == 5


def test_resume_on_a_new_database(client):
    resume()
    assert client.get("/ships").get_json() == []


def test_database_from_step_4_continues_from_last_event(client, ship, clock, tmp_path):
    clock.time += 14
    client.get("/ships")
    db = sqlite3.connect(tmp_path / "test.db")
    db.execute("DROP TABLE simulation")
    db.close()
    clock.time += 100_000
    resume()
    ship = client.get("/ships").get_json()[0]
    assert (ship["status"], ship["x"], ship["seconds_left"]) == ("travelling", 0, 10)
