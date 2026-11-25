"""Moved to galaxia_interface.protocol (application_layer/interface/), the contract the server and this
library share. Re-exported here, the same module (`galaxia_app.protocol is galaxia_interface.protocol`), so
that `galaxia_app.protocol`, as apps written before the move import it, keeps working."""

import sys

from galaxia_interface import protocol as _moved

sys.modules[__name__] = _moved
