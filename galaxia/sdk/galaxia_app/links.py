"""Moved to galaxia_interface.links (galaxia/sdk/), the contract the platform and this
library share. Re-exported here, the same module (`galaxia_app.links is galaxia_interface.links`), so
that `galaxia_app.links`, as apps written before the move import it, keeps working."""

import sys

from galaxia_interface import links as _moved

sys.modules[__name__] = _moved
