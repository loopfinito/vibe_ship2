### VibeShip2 

## VibeShip2 construction steps

Step 1 : build an API to build / create / delete a ship. Each ship has a name.
Step 2 : build an API to create / delete a planet. Each planet has a name, and (x,y) coordinates.

Status: steps 1 and 2 done. The API can create, list and delete ships and planets.

## What has been built

- `vibeship/main.py`: the Flask API, storing ships and planets in a SQLite database
- `tests/`: the pytest test suite
- `pyproject.toml`: project metadata, dependencies and pytest configuration

## Install

Requires Python 3.11 or later.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "flask>=2.2" pytest
```

## Run

```bash
flask --app vibeship.main run
```

The API listens on http://127.0.0.1:5000. This is Flask's development server, not meant for production.

Ships and planets are saved in `vibeship.db` in the current directory, created on first use. Set the `VIBESHIP_DB` environment variable to use another file.

## API

| Method | Path | Description | Success |
| --- | --- | --- | --- |
| `POST` | `/ships` | Create a ship | `201` and the ship |
| `GET` | `/ships` | List all ships, ordered by id | `200` and a list of ships |
| `DELETE` | `/ships/<id>` | Delete a ship | `204`, no content |
| `POST` | `/planets` | Create a planet | `201` and the planet |
| `GET` | `/planets` | List all planets, ordered by id | `200` and a list of planets |
| `DELETE` | `/planets/<id>` | Delete a planet | `204`, no content |

A ship has an `id`, assigned automatically, and a `name`. The name is required and limited to 100 characters; surrounding spaces are removed. Names do not have to be unique.

A planet has an `id`, a `name` following the same rules, and `x` and `y` coordinates. Both coordinates are required and must be finite numbers; they can be negative or decimal. Several planets can share the same coordinates.

Errors are returned as JSON, for example `{"error": "Ship not found"}`: `400` for an invalid name, invalid coordinates or malformed JSON, `404` for an unknown ship or planet.

```bash
curl -X POST http://127.0.0.1:5000/ships -H "Content-Type: application/json" -d '{"name": "Nautilus"}'
curl http://127.0.0.1:5000/ships
curl -X DELETE http://127.0.0.1:5000/ships/1

curl -X POST http://127.0.0.1:5000/planets -H "Content-Type: application/json" -d '{"name": "Mars", "x": 12.5, "y": -3}'
curl http://127.0.0.1:5000/planets
curl -X DELETE http://127.0.0.1:5000/planets/1
```

## Test

```bash
python -m pytest
```
