"""Run the server and the thread moving the ships: python -m vibeship"""

import argparse

from vibeship.main import app, resume
from vibeship.mover import Mover


def main():
    parser = argparse.ArgumentParser(prog="python -m vibeship")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()

    with app.app_context():
        resume()
    Mover().start()
    app.run(port=args.port)


if __name__ == "__main__":
    main()
