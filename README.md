### VibeShip2 

## VibeShip2 construction steps

Step 1 : build an API to build / create / delete a ship. Each ship has a name.
Step 2 : build an API to create / delete a planet. Each planet has a name, and (x,y) coordinates.
Step 3 : complete the API of a ship. A ship can have a list of destinations that are the list of the id of the planet. You can give as a user a list of id or the name of a planet.

Status: steps 1, 2 and 3 done. The API can create, list and delete ships and planets, and set the destinations of a ship.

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
| `PUT` | `/ships/<id>/destinations` | Replace the destinations of a ship | `200` and the ship |
| `DELETE` | `/ships/<id>` | Delete a ship | `204`, no content |
| `POST` | `/planets` | Create a planet | `201` and the planet |
| `GET` | `/planets` | List all planets, ordered by id | `200` and a list of planets |
| `DELETE` | `/planets/<id>` | Delete a planet | `204`, no content |

A ship has an `id`, assigned automatically, and a `name`. The name is required and limited to 100 characters; surrounding spaces are removed. Ship names do not have to be unique.

A ship also has `destinations`, an ordered list of planet ids, empty by default. It can be set when creating the ship and replaced later:

- Give a list of planet ids and names, such as `[1, "Venus"]`, or a single name, such as `"Mars"`. Responses always contain ids.
- A number is always an id and a string is always a name. Names are case-sensitive.
- The same planet can appear several times. An empty list removes all destinations.
- If any planet is unknown, the request is refused and nothing is saved.

A planet has an `id`, a `name` with the same length rules but which must be unique, and `x` and `y` coordinates. Both coordinates are required and must be finite numbers; they can be negative or decimal. Several planets can share the same coordinates. Deleting a planet also removes it from the destinations of every ship.

Errors are returned as JSON, for example `{"error": "Ship not found"}`: `400` for an invalid name, invalid coordinates, invalid destinations or malformed JSON, `404` for an unknown ship or planet in the URL, `409` for a planet name that already exists.

```bash
curl -X POST http://127.0.0.1:5000/ships -H "Content-Type: application/json" -d '{"name": "Nautilus"}'
curl http://127.0.0.1:5000/ships
curl -X DELETE http://127.0.0.1:5000/ships/1

curl -X POST http://127.0.0.1:5000/planets -H "Content-Type: application/json" -d '{"name": "Mars", "x": 12.5, "y": -3}'
curl http://127.0.0.1:5000/planets
curl -X DELETE http://127.0.0.1:5000/planets/1

curl -X POST http://127.0.0.1:5000/planets -H "Content-Type: application/json" -d '{"name": "Venus", "x": 3, "y": 4}'
curl -X POST http://127.0.0.1:5000/ships -H "Content-Type: application/json" -d '{"name": "Argo", "destinations": ["Venus"]}'
curl -X PUT http://127.0.0.1:5000/ships/2/destinations -H "Content-Type: application/json" -d '{"destinations": []}'
```

## Test

```bash
python -m pytest
```
