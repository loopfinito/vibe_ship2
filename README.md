VibeShip2 

VibeShip2 construction steps

Step1 : build an API to build / create / delete a ship. Each ship have a name.

Status: done. The API can create, list and delete ships.

## What has been built

- `vibeship/main.py`: the Flask API, storing ships in a SQLite database
- `tests/test_ships.py`: the pytest test suite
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

Ships are saved in `vibeship.db` in the current directory, created on first use. Set the `VIBESHIP_DB` environment variable to use another file.

## API

| Method | Path | Description | Success |
| --- | --- | --- | --- |
| `POST` | `/ships` | Create a ship | `201` and the ship |
| `GET` | `/ships` | List all ships, ordered by id | `200` and a list of ships |
| `DELETE` | `/ships/<id>` | Delete a ship | `204`, no content |

A ship has an `id`, assigned automatically, and a `name`. The name is required and limited to 100 characters; surrounding spaces are removed. Names do not have to be unique.

Errors are returned as JSON, for example `{"error": "Ship not found"}`: `400` for an invalid name or malformed JSON, `404` for an unknown ship.

```bash
curl -X POST http://127.0.0.1:5000/ships -H "Content-Type: application/json" -d '{"name": "Nautilus"}'
curl http://127.0.0.1:5000/ships
curl -X DELETE http://127.0.0.1:5000/ships/1
```

## Test

```bash
python -m pytest
```
