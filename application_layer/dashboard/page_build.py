"""Deprecated: application_layer.server.page_build, by its old name (this package's doc)."""

import sys

from application_layer.server.page_build import *  # noqa: F401,F403 - the module's names, as before
from application_layer.server.page_build import main

if __name__ == "__main__":
    sys.exit(main())
