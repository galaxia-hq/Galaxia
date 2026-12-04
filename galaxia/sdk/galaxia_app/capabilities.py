"""Moved to galaxia_interface.capabilities (galaxia/sdk/), the contract the platform and this
library share. Re-exported here, the same module (`galaxia_app.capabilities is galaxia_interface.capabilities`), so
that `galaxia_app.capabilities`, as apps written before the move import it, keeps working."""

import sys

from galaxia_interface import capabilities as _moved

sys.modules[__name__] = _moved
