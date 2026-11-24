"""What an app inserts for agents to see, in ag's own shapes: galaxia_app's events.py, this module the same one."""

import sys

from galaxia_app import events as _events

sys.modules[__name__] = _events
