"""Moved to galaxia_interface.errors (application_layer/interface/), the contract the server and this
library share. Re-exported here, the same module (`galaxia_app.errors is galaxia_interface.errors`), so
that `galaxia_app.errors`, as apps written before the move import it, keeps working."""

import sys

from galaxia_interface import errors as _moved

sys.modules[__name__] = _moved
