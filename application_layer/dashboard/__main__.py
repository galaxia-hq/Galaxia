"""Deprecated: `python -m application_layer.dashboard`, the server by its old name (this package's doc)."""

import sys

from application_layer.server.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
