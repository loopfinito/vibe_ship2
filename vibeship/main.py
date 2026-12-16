import math
import os
import sqlite3

from flask import Flask, abort, g, jsonify, request
from werkzeug.exceptions import HTTPException

MAX_NAME_LENGTH = 100

app = Flask(__name__)


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(os.environ.get("VIBESHIP_DB", "vibeship.db"))
        g.db.row_factory = sqlite3.Row
        g.db.execute(
            "CREATE TABLE IF NOT EXISTS ships ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)"
        )
        g.db.execute(
            "CREATE TABLE IF NOT EXISTS planets ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
            "x REAL NOT NULL, y REAL NOT NULL)"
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


@app.post("/ships")
def create_ship():
    name = parse_name(request.get_json())

    db = get_db()
    with db:
        ship_id = db.execute("INSERT INTO ships (name) VALUES (?)", (name,)).lastrowid
    return jsonify(id=ship_id, name=name), 201


@app.get("/ships")
def list_ships():
    rows = get_db().execute("SELECT id, name FROM ships ORDER BY id")
    return jsonify([dict(row) for row in rows])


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
    with db:
        planet_id = db.execute(
            "INSERT INTO planets (name, x, y) VALUES (?, ?, ?)", (name, x, y)
        ).lastrowid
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
