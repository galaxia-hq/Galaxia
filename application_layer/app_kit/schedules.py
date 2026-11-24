"""An app's schedules: galaxia_app's schedules.py, this module the same one (its manifest reads them)."""

import sys

from galaxia_app import schedules as _schedules

sys.modules[__name__] = _schedules
