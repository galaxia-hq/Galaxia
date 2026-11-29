"""The home's agents at once (the view, DESIGN.md "Step 19b"): every group and its agents, with their status, as one
read -- what the platform folds its own records into for the page (its folders, avatars, what the reader saw) -- and the
same written into a page with no server.

    agents(registry, known, app_record_types)   every group and its agents (data.py's `home`), read with no change of
                                                groups half made (groups.py's `settled`); with each group, the records
                                                of `app_record_types` the app host kept of its instances
    snapshot(app_record_types)                  the agents' part of a page with no server (data.py's `snapshot`)

`known`: the agents kept between reads (data.py's Kept), the agent service's; None, read whole.
"""

import sqlite3
from typing import Any, Dict, Optional, Sequence

from galaxia.agents.coordination import groups
from galaxia.agents.log import data
from galaxia.agents.model.errors import Refused

from . import agents as who


def agents(registry, known, app_record_types: Sequence[str] = ()) -> Dict[str, Any]:
    """Refused: the platform's database stayed locked (sqlite's OperationalError), the home not read now."""
    try:
        with groups.settled():
            return data.home(who.sessions(registry), known, app_record_types)
    except sqlite3.OperationalError as exc:
        raise Refused(str(exc)) from exc


def snapshot(app_record_types: Sequence[str] = ()) -> Optional[Dict[str, Any]]:
    return data.snapshot(app_record_types)
