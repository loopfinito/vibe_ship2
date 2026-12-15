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


@app.post("/ships")
def create_ship():
    body = request.get_json()
    name = body.get("name") if isinstance(body, dict) else None
    if not isinstance(name, str) or not name.strip():
        abort(400, "name is required and must be a non-empty string")
    name = name.strip()
    if len(name) > MAX_NAME_LENGTH:
        abort(400, f"name must be at most {MAX_NAME_LENGTH} characters")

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
