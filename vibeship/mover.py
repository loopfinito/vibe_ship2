"""Background thread moving the ships, even when no request comes in."""

import threading

from vibeship.main import app, current_world

INTERVAL_SECONDS = 1


class Mover(threading.Thread):
    def __init__(self, interval: float = INTERVAL_SECONDS):
        super().__init__(name="ship-mover", daemon=True)
        self.interval = interval
        self._stop_requested = threading.Event()

    def run(self):
        while not self._stop_requested.wait(self.interval):
            try:
                # entering current_world() moves the ships, leaving it saves them
                with app.app_context(), current_world():
                    pass
            except Exception:  # noqa: BLE001
                app.logger.exception("Could not move the ships, trying again")

    def stop(self):
        self._stop_requested.set()
        self.join()
