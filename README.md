### VibeShip2 

## VibeShip2 construction steps

- Step 1 : build an API to build / create / delete a ship. Each ship has a name.
- Step 2 : build an API to create / delete a planet. Each planet has a name, and (x,y) coordinates.
- Step 3 : complete the API of a ship. A ship can have a list of destinations that are the list of the id of the planet. You can give as a user a list of id or the name of a planet.
- Step 4 : a ship has a speed, and go from a planet to another one. Each planet has 1 space port. The space port can take up to 3 ships at a time with 3 slots. It has a queue for ships waiting for a slot. A ship stays 10 seconds per planet before going to the next destination.
- Step 5 : there is a thread for moving the ship
- Step 6 : produce a web app that shows planet and ships

Status: steps 1 to 6 done. The API can create, list and delete ships and planets, and set the destinations of a ship. Ships fly between their destinations and queue for a slot at each space port. A thread moves them, and a web app shows them live.

## What has been built

- `vibeship/main.py`: the Flask API, storing ships and planets in a SQLite database
- `vibeship/traffic.py`: the simulation of flights and space ports
- `vibeship/mover.py`: the thread moving the ships every second
- `vibeship/__main__.py`: the command starting the thread and the server
- `vibeship/static/`: the web app, in plain HTML, CSS and JavaScript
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
python -m vibeship
```

Open http://127.0.0.1:5000 to see the web app; the API is at the same address. Use `--port` to choose another port. This is Flask's development server, not meant for production.

Ships and planets are saved in `vibeship.db` in the current directory, created on first use. Set the `VIBESHIP_DB` environment variable to use another file.

## Web app

The web app shows the planets, their space ports and the ships moving in real time. Click a planet or a ship, on the map or in the list, to see its details. It is view only: use the API to make changes. It needs a browser from 2024 or later.

On the map, each planet is surrounded by its 3 slots, with the waiting ships lined up above. Planets at the same coordinates share one marker; click it again to go from one to the next.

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
| `GET` | `/world` | Planets and ships at the same instant | `200` and `{"planets": [...], "ships": [...]}` |

A ship has an `id`, assigned automatically, and a `name`. The name is required and limited to 100 characters; surrounding spaces are removed. Ship names do not have to be unique.

A ship also has `destinations`, an ordered list of planet ids, empty by default. It can be set when creating the ship and replaced later:

- Give a list of planet ids and names, such as `[1, "Venus"]`, or a single name, such as `"Mars"`. Responses always contain ids.
- A number is always an id and a string is always a name. Names are case-sensitive.
- The same planet can appear several times. An empty list removes all destinations.
- If any planet is unknown, the request is refused and nothing is saved.

A ship has a `speed`, in coordinate units per second: at speed 2, a distance of 10 takes 5 seconds. It is optional when creating the ship, must be greater than 0, is 1 by default and cannot be changed later.

A planet has an `id`, a `name` with the same length rules but which must be unique, and `x` and `y` coordinates. Both coordinates are required and must be finite numbers; they can be negative or decimal. Several planets can share the same coordinates. Deleting a planet also removes it from the destinations of every ship.

### Travel and space ports

A ship starts as soon as it has destinations. It appears at the first one, then visits the others in order and goes back to the first, forever.

- Each planet has one space port with 3 slots. A ship that finds no free slot waits in the queue, first come, first served.
- A ship stays 10 seconds in its slot, counted from docking, then flies to its next destination.
- Replacing the destinations takes effect at once: the ship leaves its slot or the queue and flies from its current position to the first new destination.
- If the planet where a ship is, or is heading, is deleted, the ship flies to its next destination.
- A ship without destinations stays where it is.

Ships have these read-only fields:

| Field | Meaning |
| --- | --- |
| `status` | `idle` (no destinations), `travelling`, `waiting` (in a queue) or `docked` |
| `x`, `y` | Current position, `null` if the ship never had a destination |
| `planet_id` | Planet where the ship is docked or waiting, or is flying to, otherwise `null` |
| `seconds_left` | Time until arrival or departure, `null` when waiting or idle |

Planets have a read-only `port`, for example `{"docked": [1, 2, 3], "queue": [4]}`, with the ids of the ships; the queue is in order.

A thread moves the ships every second, and each request brings them up to the exact moment. Ships pause while the server is stopped and continue from there when it starts again with `python -m vibeship`.

Errors are returned as JSON, for example `{"error": "Ship not found"}`: `400` for an invalid name, invalid coordinates, invalid speed, invalid destinations or malformed JSON, `404` for an unknown ship or planet in the URL, `409` for a planet name that already exists.

```bash
curl -X POST http://127.0.0.1:5000/ships -H "Content-Type: application/json" -d '{"name": "Nautilus"}'
curl http://127.0.0.1:5000/ships
curl -X DELETE http://127.0.0.1:5000/ships/1

curl -X POST http://127.0.0.1:5000/planets -H "Content-Type: application/json" -d '{"name": "Mars", "x": 12.5, "y": -3}'
curl http://127.0.0.1:5000/planets
curl -X DELETE http://127.0.0.1:5000/planets/1

curl -X POST http://127.0.0.1:5000/planets -H "Content-Type: application/json" -d '{"name": "Venus", "x": 3, "y": 4}'
curl -X POST http://127.0.0.1:5000/ships -H "Content-Type: application/json" -d '{"name": "Argo", "speed": 2, "destinations": ["Venus"]}'
curl -X PUT http://127.0.0.1:5000/ships/2/destinations -H "Content-Type: application/json" -d '{"destinations": []}'
```

## Test

```bash
python -m pytest
```
