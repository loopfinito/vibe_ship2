import math
import os
import sqlite3
import time as clock
from contextlib import contextmanager

from flask import Flask, abort, g, jsonify, request
from werkzeug.exceptions import HTTPException

from vibeship.traffic import Ship, World

MAX_NAME_LENGTH = 100
MAX_ID = 2**63 - 1  # largest integer SQLite can store

# Columns of the ships table holding the travel state, named like the Ship fields.
STATE_COLUMNS = ("status", "route_position", "x", "y", "since", "until")
STATE = ", ".join(STATE_COLUMNS)

app = Flask(__name__)


def now() -> float:
    return clock.time()


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(os.environ.get("VIBESHIP_DB", "vibeship.db"))
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute(
            "CREATE TABLE IF NOT EXISTS ships ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)"
        )
        g.db.execute(
            "CREATE TABLE IF NOT EXISTS planets ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
            "x REAL NOT NULL, y REAL NOT NULL)"
        )
        g.db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS planets_name ON planets (name)"
        )
        g.db.execute(
            "CREATE TABLE IF NOT EXISTS ship_destinations ("
            "ship_id INTEGER NOT NULL REFERENCES ships (id) ON DELETE CASCADE, "
            "position INTEGER NOT NULL, "
            "planet_id INTEGER NOT NULL REFERENCES planets (id) ON DELETE CASCADE, "
            "PRIMARY KEY (ship_id, position))"
        )
        add_travel_columns(g.db)
        g.db.execute(
            "CREATE TABLE IF NOT EXISTS simulation ("
            "id INTEGER PRIMARY KEY CHECK (id = 1), "
            "time REAL NOT NULL, updated_at REAL NOT NULL)"
        )
    return g.db


def add_travel_columns(db):
    """Add the speed and travel state to a ships table that lacks them."""
    def missing():
        return "speed" not in [row["name"] for row in db.execute("PRAGMA table_info(ships)")]

    if missing():
        with db:
            db.execute("BEGIN IMMEDIATE")
            # another request may have added them while this one waited for the lock
            if missing():
                for column in (
                    "speed REAL NOT NULL DEFAULT 1",
                    "status TEXT NOT NULL DEFAULT 'idle'",
                    "route_position INTEGER",
                    "x REAL",
                    "y REAL",
                    "since REAL",
                    "until REAL",
                ):
                    db.execute(f"ALTER TABLE ships ADD COLUMN {column}")


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.errorhandler(HTTPException)
def json_error(error):
    response = error.get_response()
    response.data = app.json.dumps({"error": error.description})
    response.content_type = "application/json"
    return response


def parse_name(body) -> str:
    name = body.get("name") if isinstance(body, dict) else None
    if not isinstance(name, str) or not name.strip():
        abort(400, "name is required and must be a non-empty string")
    name = name.strip()
    if len(name) > MAX_NAME_LENGTH:
        abort(400, f"name must be at most {MAX_NAME_LENGTH} characters")
    return name


def to_finite_float(value) -> float | None:
    # bool is a subclass of int, so it has to be excluded explicitly
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            value = float(value)
        except OverflowError:
            return None
        if math.isfinite(value):
            return value
    return None


def parse_coordinate(body, key) -> float:
    value = to_finite_float(body.get(key))
    if value is None:
        abort(400, f"{key} is required and must be a finite number")
    return value


def parse_speed(body) -> float:
    value = to_finite_float(body.get("speed", 1))
    if value is None or value <= 0:
        abort(400, "speed must be a finite number greater than 0")
    return value


def resolve_destinations(db, value) -> list[int]:
    """Turn a planet name, or a list of planet ids and names, into planet ids."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        abort(400, "destinations must be a planet name or a list of planet ids and names")

    planet_ids = []
    for item in value:
        if isinstance(item, str):
            query, key = "SELECT id FROM planets WHERE name = ?", item.strip()
        elif isinstance(item, int) and not isinstance(item, bool):
            query, key = "SELECT id FROM planets WHERE id = ?", item
        else:
            abort(400, "destinations must only contain planet ids and names")
        too_large = isinstance(key, int) and abs(key) > MAX_ID
        row = None if too_large else db.execute(query, (key,)).fetchone()
        if row is None:
            abort(400, f"destinations contains an unknown planet: {app.json.dumps(item)}")
        planet_ids.append(row["id"])
    return planet_ids


def save_destinations(db, ship_id, planet_ids):
    db.executemany(
        "INSERT INTO ship_destinations (ship_id, position, planet_id) VALUES (?, ?, ?)",
        [(ship_id, position, pid) for position, pid in enumerate(planet_ids)],
    )


def load_world(db) -> World:
    planets = {
        row["id"]: (row["x"], row["y"]) for row in db.execute("SELECT id, x, y FROM planets")
    }
    routes = {}
    for row in db.execute(
        "SELECT ship_id, position, planet_id FROM ship_destinations ORDER BY ship_id, position"
    ):
        routes.setdefault(row["ship_id"], {})[row["position"]] = row["planet_id"]
    ships = [
        Ship(**row, route=routes.get(row["id"], {}))
        for row in db.execute(f"SELECT id, name, speed, {STATE} FROM ships ORDER BY id")
    ]
    return World(planets, ships)


def advance_time(db) -> float:
    """Move the simulation time forward by the clock time elapsed since the last call.

    Ships only know the simulation time, which lets them pause while the server is
    stopped: see resume().
    """
    clock_time = now()
    row = db.execute("SELECT time, updated_at FROM simulation").fetchone()
    if row is None:
        # Ships saved before this table existed continue from their last event.
        time = db.execute("SELECT COALESCE(MAX(since), 0) FROM ships").fetchone()[0]
    else:
        time = row["time"] + max(0.0, clock_time - row["updated_at"])
    db.execute("INSERT OR REPLACE INTO simulation VALUES (1, ?, ?)", (time, clock_time))
    return time


def resume():
    """Restart the simulation where it was saved, ignoring the time since then."""
    db = get_db()
    with db:
        db.execute("UPDATE simulation SET updated_at = ?", (now(),))


@contextmanager
def current_world():
    """Give the world as it is now, in a transaction that saves it at the end.

    The transaction takes the write lock first, so requests are handled one by one.
    """
    db = get_db()
    with db:
        db.execute("BEGIN IMMEDIATE")
        world = load_world(db)
        before = {ship.id: ship_state(ship) for ship in world.ships.values()}
        time = advance_time(db)
        world.advance(time)
        yield db, world, time
        db.executemany(
            f"UPDATE ships SET ({STATE}) = (?, ?, ?, ?, ?, ?) WHERE id = ?",
            [
                (*ship_state(ship), ship.id)
                for ship in world.ships.values()
                if ship_state(ship) != before.get(ship.id)
            ],
        )


def ship_state(ship):
    return tuple(getattr(ship, column) for column in STATE_COLUMNS)


def ship_json(world, ship, time):
    x, y = world.position(ship, time)
    seconds_left = None
    if ship.until is not None and math.isfinite(ship.until):
        seconds_left = max(0.0, ship.until - time)
    return {
        "id": ship.id,
        "name": ship.name,
        "speed": ship.speed,
        "destinations": list(ship.route.values()),
        "status": ship.status,
        "x": x,
        "y": y,
        "planet_id": ship.planet_id,
        "seconds_left": seconds_left,
    }


@app.post("/ships")
def create_ship():
    body = request.get_json()
    name = parse_name(body)
    speed = parse_speed(body)

    with current_world() as (db, world, time):
        ship_id = db.execute(
            "INSERT INTO ships (name, speed) VALUES (?, ?)", (name, speed)
        ).lastrowid
        destinations = resolve_destinations(db, body.get("destinations", []))
        save_destinations(db, ship_id, destinations)
        ship = Ship(ship_id, name, speed, route=dict(enumerate(destinations)))
        world.ships[ship_id] = ship
        world.advance(time)
        return jsonify(ship_json(world, ship, time)), 201


@app.get("/ships")
def list_ships():
    with current_world() as (_db, world, time):
        return jsonify(ships_json(world, time))


@app.put(f"/ships/<int(max={MAX_ID}):ship_id>/destinations")
def replace_ship_destinations(ship_id):
    body = request.get_json()
    if not isinstance(body, dict) or "destinations" not in body:
        abort(400, "destinations is required")

    with current_world() as (db, world, time):
        ship = world.ships.get(ship_id)
        if ship is None:
            abort(404, "Ship not found")
        destinations = resolve_destinations(db, body["destinations"])
        db.execute("DELETE FROM ship_destinations WHERE ship_id = ?", (ship_id,))
        save_destinations(db, ship_id, destinations)
        world.reroute(ship, dict(enumerate(destinations)), time)
        return jsonify(ship_json(world, ship, time))


@app.delete("/ships/<int:ship_id>")
def delete_ship(ship_id):
    with current_world() as (db, world, time):
        ship = world.ships.get(ship_id)
        if ship is None:
            abort(404, "Ship not found")
        world.remove_ship(ship, time)
        db.execute("DELETE FROM ships WHERE id = ?", (ship_id,))
    return "", 204


def planets_json(db, world):
    planets = []
    for row in db.execute("SELECT id, name, x, y FROM planets ORDER BY id"):
        port = world.ports[row["id"]]
        queue = [ship_id for _since, ship_id in port.queue]
        planets.append({**row, "port": {"docked": sorted(port.docked), "queue": queue}})
    return planets


def ships_json(world, time):
    return [ship_json(world, ship, time) for ship in world.ships.values()]


@app.get("/")
def web_app():
    return app.send_static_file("index.html")


@app.get("/world")
def get_world():
    with current_world() as (db, world, time):
        return jsonify(planets=planets_json(db, world), ships=ships_json(world, time))


@app.post("/planets")
def create_planet():
    body = request.get_json()
    name = parse_name(body)
    x = parse_coordinate(body, "x")
    y = parse_coordinate(body, "y")

    db = get_db()
    try:
        with db:
            planet_id = db.execute(
                "INSERT INTO planets (name, x, y) VALUES (?, ?, ?)", (name, x, y)
            ).lastrowid
    except sqlite3.IntegrityError:
        abort(409, "A planet with this name already exists")
    port = {"docked": [], "queue": []}
    return jsonify(id=planet_id, name=name, x=x, y=y, port=port), 201


@app.get("/planets")
def list_planets():
    with current_world() as (db, world, _time):
        return jsonify(planets_json(db, world))


@app.delete("/planets/<int:planet_id>")
def delete_planet(planet_id):
    with current_world() as (db, world, time):
        if planet_id not in world.planets:
            abort(404, "Planet not found")
        world.remove_planet(planet_id, time)
        db.execute("DELETE FROM planets WHERE id = ?", (planet_id,))
    return "", 204
