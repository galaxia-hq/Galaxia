"""Moved to galaxia_interface.manifest (application_layer/interface/), the contract the server and this
library share. Re-exported here, the same module (`galaxia_app.manifest is galaxia_interface.manifest`), so
that `galaxia_app.manifest`, as apps written before the move import it, keeps working."""

import sys

from galaxia_interface import manifest as _moved

sys.modules[__name__] = _moved
