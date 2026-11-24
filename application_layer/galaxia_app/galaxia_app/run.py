"""`python -m galaxia_app.run module:Class`: an App subclass (galaxia_app's) run as an app's process -- what a
manifest's `[backend] command` says for an app written in Python: `["python", "-m", "galaxia_app.run",
"backend:Notepad"]`, run in the app's folder (which is put first on sys.path, so its modules import by name)."""

import importlib
import os
import sys
from typing import List, Optional

from .app import App, run, take_stdio


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or ":" not in argv[0]:
        print("usage: python -m galaxia_app.run module:Class", file=sys.stderr)
        return 2
    module, name = argv[0].split(":", 1)
    take_stdio()                                    # first: what its module prints as it is imported is the log's
    sys.path.insert(0, os.getcwd())                 # the app's folder: the dashboard starts it there
    cls = getattr(importlib.import_module(module), name)
    if not (isinstance(cls, type) and issubclass(cls, App)):
        print(f"galaxia_app.run: {argv[0]} is not a galaxia_app App", file=sys.stderr)
        return 2
    run(cls)
    return 0


if __name__ == "__main__":
    sys.exit(main())
