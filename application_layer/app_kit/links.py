"""Links to things in apps: galaxia_app's links.py, this module the same one (an app reads its links with nothing
of the dashboard's)."""

import sys

from galaxia_app import links as _links

sys.modules[__name__] = _links
