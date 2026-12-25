"""Simulation of ships flying between planets and docking at their space ports.

Nothing runs in the background: every state stores when it began and when it
ends, and World.advance() replays, in order, all that happened up to a given time.
"""

import heapq
import math
from bisect import insort
from dataclasses import dataclass, field

PORT_SLOTS = 3
STAY_SECONDS = 10

IDLE = "idle"
TRAVELLING = "travelling"
WAITING = "waiting"
DOCKED = "docked"

# At the same instant, departures come first so that arrivals find the freed slots.
DEPARTURE, ARRIVAL = 0, 1


@dataclass
class Ship:
    id: int
    name: str
    speed: float
    status: str = IDLE
    # Key in `route` of the planet where the ship is, or is flying to.
    route_position: int | None = None
    # Where the ship is, or where its current flight started.
    x: float | None = None
    y: float | None = None
    since: float | None = None  # when the current status began
    until: float | None = None  # when the flight or the stay ends
    # Position in the list of destinations -> planet id, in order.
    route: dict[int, int] = field(default_factory=dict)

    @property
    def planet_id(self) -> int | None:
        return self.route.get(self.route_position)

    def next_route_position(self) -> int:
        """The next stop, going back to the first one after the last."""
        if self.route_position is not None:
            for position in self.route:
                if position > self.route_position:
                    return position
        return next(iter(self.route))


@dataclass
class Port:
    docked: set[int] = field(default_factory=set)
    queue: list[tuple[float, int]] = field(default_factory=list)  # (since, ship id)


class World:
    def __init__(self, planets: dict[int, tuple[float, float]], ships: list[Ship]):
        self.planets = planets
        self.ships = {ship.id: ship for ship in ships}
        self.ports = {planet_id: Port() for planet_id in planets}
        self._events = []
        for ship in ships:
            if ship.status == DOCKED:
                self.ports[ship.planet_id].docked.add(ship.id)
            elif ship.status == WAITING:
                insort(self.ports[ship.planet_id].queue, (ship.since, ship.id))

    def advance(self, now: float):
        """Replay everything up to `now`, then start idle ships having a route."""
        self._events = []
        for ship in self.ships.values():
            self._schedule(ship)
        self._run_events(now)

        for ship in self.ships.values():
            if ship.status == IDLE and ship.route:
                if ship.x is None:
                    ship.x, ship.y = self.planets[next(iter(ship.route.values()))]
                self._fly_to_next(ship, now)
        self._run_events(now)

    def reroute(self, ship: Ship, route: dict[int, int], now: float):
        """Give a ship a new route, starting from its current position."""
        ship.x, ship.y = self.position(ship, now)
        self._leave_port(ship, now)
        self._set_status(ship, IDLE, now)
        ship.route = route
        ship.route_position = None
        self.advance(now)

    def remove_ship(self, ship: Ship, now: float):
        self._leave_port(ship, now)
        del self.ships[ship.id]

    def remove_planet(self, planet_id: int, now: float):
        """Remove a planet; ships there or heading there go to their next stop."""
        for ship in self.ships.values():
            affected = ship.planet_id == planet_id
            if affected:
                ship.x, ship.y = self.position(ship, now)
            ship.route = {p: pid for p, pid in ship.route.items() if pid != planet_id}
            if affected and ship.route:
                self._fly_to_next(ship, now)
            elif affected:
                ship.route_position = None
                self._set_status(ship, IDLE, now)
        del self.planets[planet_id]
        del self.ports[planet_id]
        self.advance(now)

    def position(self, ship: Ship, now: float) -> tuple[float | None, float | None]:
        if ship.status != TRAVELLING:
            return ship.x, ship.y
        x, y = self.planets[ship.planet_id]
        if now >= ship.until:
            return x, y
        done = max(0.0, (now - ship.since) / (ship.until - ship.since))
        return ship.x * (1 - done) + x * done, ship.y * (1 - done) + y * done

    def _run_events(self, now):
        while self._events and self._events[0][0] <= now:
            time, kind, ship_id = heapq.heappop(self._events)
            ship = self.ships[ship_id]
            if kind == ARRIVAL:
                self._arrive(ship, time)
            else:
                self._leave_port(ship, time)
                self._fly_to_next(ship, time)

    def _schedule(self, ship):
        if ship.status == TRAVELLING:
            heapq.heappush(self._events, (ship.until, ARRIVAL, ship.id))
        elif ship.status == DOCKED:
            heapq.heappush(self._events, (ship.until, DEPARTURE, ship.id))

    def _set_status(self, ship, status, since, until=None):
        ship.status, ship.since, ship.until = status, since, until
        self._schedule(ship)

    def _fly_to_next(self, ship, time):
        ship.route_position = ship.next_route_position()
        x, y = self.planets[ship.planet_id]
        duration = math.hypot(x - ship.x, y - ship.y) / ship.speed
        self._set_status(ship, TRAVELLING, time, time + duration)

    def _arrive(self, ship, time):
        ship.x, ship.y = self.planets[ship.planet_id]
        port = self.ports[ship.planet_id]
        if len(port.docked) < PORT_SLOTS:
            self._dock(ship, port, time)
        else:
            insort(port.queue, (time, ship.id))
            self._set_status(ship, WAITING, time)

    def _dock(self, ship, port, time):
        port.docked.add(ship.id)
        self._set_status(ship, DOCKED, time, time + STAY_SECONDS)

    def _leave_port(self, ship, time):
        """Free the slot or the place in the queue that the ship holds, if any."""
        if ship.status == WAITING:
            self.ports[ship.planet_id].queue.remove((ship.since, ship.id))
        elif ship.status == DOCKED:
            port = self.ports[ship.planet_id]
            port.docked.remove(ship.id)
            if port.queue:
                _, next_id = port.queue.pop(0)
                self._dock(self.ships[next_id], port, time)
