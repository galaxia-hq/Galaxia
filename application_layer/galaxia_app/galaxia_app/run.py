"""DEPRECATED (an app's backend is a plain program now: `connect()`, `galaxia.run()`, its manifest's command running it,
`["python", "-m", "notepad.backend"]`): `python -m galaxia_app.run module:Class`, an App subclass run as an app's
process -- what a manifest's `[backend] command` said for an app written as a class: `["python", "-m",
"galaxia_app.run", "backend:Notepad"]`, run in the app's folder (which is put first on sys.path, so its modules import by name); its
clock held behind the computer's when GALAXIA_CLOCK_BEHIND says so (app.py's `held_clock`: a test harness's)."""

import importlib
import os
import sys
from typing import List, Optional

from .app import App, held_clock, run, take_stdio


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or ":" not in argv[0]:
        print("usage: python -m galaxia_app.run module:Class", file=sys.stderr)
        return 2
    module, name = argv[0].split(":", 1)
    take_stdio()                                    # first: what its module prints as it is imported is the log's
    held_clock()                                    # and a test harness's clock, before its module takes time.time
    sys.path.insert(0, os.getcwd())                 # the app's folder: the dashboard starts it there
    cls = getattr(importlib.import_module(module), name)
    if not (isinstance(cls, type) and issubclass(cls, App)):
        print(f"galaxia_app.run: {argv[0]} is not a galaxia_app App", file=sys.stderr)
        return 2
    run(cls)
    return 0


if __name__ == "__main__":
    sys.exit(main())
