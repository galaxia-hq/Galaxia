"""Moved to galaxia_interface.frames (application_layer/interface/), the contract the server and this
library share. Re-exported here, the same module (`galaxia_app.frames is galaxia_interface.frames`), so
that `galaxia_app.frames`, as apps written before the move import it, keeps working."""

import sys

from galaxia_interface import frames as _moved

sys.modules[__name__] = _moved
