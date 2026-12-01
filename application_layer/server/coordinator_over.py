"""Which coordinator agent is over which part of the list: the platform's own record, in galaxia.db (step 21's home move
carried each `sessions.over` of the agent layer's table into it, and dropped the column) -- "all", "groups:<id>",
"folder:<id>"; an agent not named is over its group's.

    overs()                  {agent: the node it is over}: {} while none is
    set_over(agents, over)   the coordinator agents `agents` over the node `over` from now on (None: their group's)"""

import sqlite3
from typing import Dict, Iterable, Optional

from . import store

SCHEMA = "CREATE TABLE IF NOT EXISTS coordinator_over (agent TEXT PRIMARY KEY, over TEXT NOT NULL)"
store.table("coordinator_over", SCHEMA)    # (no group's: an agent's id is the home's)


def overs() -> Dict[str, str]:
    with store.reading() as conn:
        if conn is None:
            return {}
        try:
            return {a: o for a, o in conn.execute("SELECT agent, over FROM coordinator_over WHERE over != ''")}
        except sqlite3.OperationalError:            # no such table yet: none is over a node of its own
            return {}


def set_over(agents: Iterable[str], over: Optional[str]) -> None:
    agents = list(agents)
    if not agents:
        return
    with store.transaction("coordinator_over") as conn:
        if over:
            conn.executemany("INSERT OR REPLACE INTO coordinator_over (agent, over) VALUES (?, ?)",
                             [(a, over) for a in agents])
        else:
            conn.executemany("DELETE FROM coordinator_over WHERE agent = ?", [(a,) for a in agents])
