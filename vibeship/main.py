import math
import os
import sqlite3

from flask import Flask, abort, g, jsonify, request
from werkzeug.exceptions import HTTPException

MAX_NAME_LENGTH = 100
MAX_ID = 2**63 - 1  # largest integer SQLite can store

app = Flask(__name__)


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
    return g.db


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


def parse_coordinate(body, key) -> float:
    value = body.get(key)
    # bool is a subclass of int, so it has to be excluded explicitly
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            value = float(value)
        except OverflowError:
            value = math.inf
        if math.isfinite(value):
            return value
    abort(400, f"{key} is required and must be a finite number")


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


@app.post("/ships")
def create_ship():
    body = request.get_json()
    name = parse_name(body)

    db = get_db()
    with db:
        ship_id = db.execute("INSERT INTO ships (name) VALUES (?)", (name,)).lastrowid
        destinations = resolve_destinations(db, body.get("destinations", []))
        save_destinations(db, ship_id, destinations)
    return jsonify(id=ship_id, name=name, destinations=destinations), 201


@app.get("/ships")
def list_ships():
    db = get_db()
    ships = {
        row["id"]: {**row, "destinations": []}
        for row in db.execute("SELECT id, name FROM ships ORDER BY id")
    }
    for row in db.execute(
        "SELECT ship_id, planet_id FROM ship_destinations ORDER BY ship_id, position"
    ):
        # a ship created since the first query is not in the dict
        if row["ship_id"] in ships:
            ships[row["ship_id"]]["destinations"].append(row["planet_id"])
    return jsonify(list(ships.values()))


@app.put(f"/ships/<int(max={MAX_ID}):ship_id>/destinations")
def replace_ship_destinations(ship_id):
    body = request.get_json()
    if not isinstance(body, dict) or "destinations" not in body:
        abort(400, "destinations is required")

    db = get_db()
    with db:
        db.execute("DELETE FROM ship_destinations WHERE ship_id = ?", (ship_id,))
        ship = db.execute("SELECT id, name FROM ships WHERE id = ?", (ship_id,)).fetchone()
        if ship is None:
            abort(404, "Ship not found")
        destinations = resolve_destinations(db, body["destinations"])
        save_destinations(db, ship_id, destinations)
    return jsonify(**ship, destinations=destinations)


@app.delete("/ships/<int:ship_id>")
def delete_ship(ship_id):
    db = get_db()
    with db:
        deleted = db.execute("DELETE FROM ships WHERE id = ?", (ship_id,)).rowcount
    if not deleted:
        abort(404, "Ship not found")
    return "", 204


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
    return jsonify(id=planet_id, name=name, x=x, y=y), 201


@app.get("/planets")
def list_planets():
    rows = get_db().execute("SELECT id, name, x, y FROM planets ORDER BY id")
    return jsonify([dict(row) for row in rows])


@app.delete("/planets/<int:planet_id>")
def delete_planet(planet_id):
    db = get_db()
    with db:
        deleted = db.execute("DELETE FROM planets WHERE id = ?", (planet_id,)).rowcount
    if not deleted:
        abort(404, "Planet not found")
    return "", 204
