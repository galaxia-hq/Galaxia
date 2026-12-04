"""Moved to galaxia_interface.schedules (application_layer/interface/), the contract the server and this
library share. Re-exported here, the same module (`galaxia_app.schedules is galaxia_interface.schedules`), so
that `galaxia_app.schedules`, as apps written before the move import it, keeps working."""

import sys

from galaxia_interface import schedules as _moved

sys.modules[__name__] = _moved
