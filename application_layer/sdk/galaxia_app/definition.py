"""Moved to galaxia_interface.definition (application_layer/interface/), the contract the server and this
library share. Re-exported here, the same module (`galaxia_app.definition is galaxia_interface.definition`), so
that `galaxia_app.definition`, as apps written before the move import it, keeps working."""

import sys

from galaxia_interface import definition as _moved

sys.modules[__name__] = _moved
