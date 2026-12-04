"""Moved to galaxia_interface.events (application_layer/interface/), the contract the server and this
library share. Re-exported here, the same module (`galaxia_app.events is galaxia_interface.events`), so
that `galaxia_app.events`, as apps written before the move import it, keeps working."""

import sys

from galaxia_interface import events as _moved

sys.modules[__name__] = _moved
