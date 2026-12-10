"""The Galaxia instances of one server (DESIGN.md, step 43: several instances of one server, I1): agents.db's
`instances`, execution's -- one row an instance, each Galaxia whose agent service has run on this server's data -- so
that every agent is known to belong to one: the instance that started it (agents.py's `instance` column), the only one
that holds, drives and starts it again (registry.py's `_runner`).

    register(home)          this process's instance recorded -- `home`, the instance's own folder, never the server's --
                            its id (its id.json: core's home.py `home_id`, made once), name, folder, this
                            machine and when it started; the agents kept with no instance -- those of before this step:
                            every one of a whole home, or of the home that was split -- taken as the first instance's
                            (agents.py's `own_unowned`; how many: `taken`) -> its id, agents.py's `own_instance` from then on
    get(instance)           its row: {id, name, home, machine, first_seen, started_at}; None: no such instance
    every()                 every instance, the first first
    refusal(agent, instance)  why this instance does not hold or drive the agent, in plain words: another runs it

An instance is a Galaxia of the server (step 42's split: a home whose data.json names the server's folder); a whole home
is its own server's only instance. The first instance -- the one registered first, `first_seen` -- is the one whose
agents were there before instances were kept: the user's own home, where it was split."""

import os
import socket
import time
from typing import Any, Dict, List, Optional

from galaxia.agents import db

TABLE = "instances"

db.table(TABLE, """CREATE TABLE IF NOT EXISTS instances (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    home        TEXT NOT NULL,
    machine     TEXT NOT NULL,
    first_seen  REAL NOT NULL,
    started_at  REAL NOT NULL
)""")

COLUMNS = ("id", "name", "home", "machine", "first_seen", "started_at")
taken = 0           # how many agents of no instance the last `register` took as the first instance's

#: Why an instance does not drive another's agent (`refusal`), for whoever reads it -- most often the user, on the page.
NOT_MINE = ("{agent} runs on another Galaxia instance of this server -- {name}, at {home} -- not on this one: only the "
            "instance that started an agent holds and drives it. Work with it from there.")
NOT_KNOWN = ("{agent} runs on another Galaxia instance of this server, not on this one: only the instance that started "
             "an agent holds and drives it. Work with it from there.")


def _name(home: str) -> str:
    return os.path.basename(home.rstrip(os.sep)) or home


def register(home: str, now: Optional[float] = None) -> str:
    """(module doc) This process's instance, `home`, recorded; the agents of no instance taken as the first's -> its
    id, set as agents.py's `own_instance`."""
    global taken
    from galaxia.agents.execution.runtime import agents
    from galaxia.core.home import home_id
    home = os.path.abspath(os.path.expanduser(home))
    me = home_id(home)
    at = time.time() if now is None else now
    with db.transaction(TABLE, agents.TABLE) as conn:
        conn.execute("INSERT INTO instances (id, name, home, machine, first_seen, started_at) VALUES (?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT (id) DO UPDATE SET name = excluded.name, home = excluded.home, "
                     "machine = excluded.machine, started_at = excluded.started_at",
                     (me, _name(home), home, socket.gethostname(), at, at))
        first = conn.execute("SELECT id FROM instances ORDER BY first_seen, id LIMIT 1").fetchone()[0]
        taken = agents.own_unowned(conn, first)
    agents.own(me)
    return me


def get(instance: str) -> Optional[Dict[str, Any]]:
    with db.reading(rows=True) as conn:
        if conn is None or not db.has(conn, TABLE):
            return None
        r = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM instances WHERE id = ?", (instance,)).fetchone()
    return dict(r) if r else None


def every() -> List[Dict[str, Any]]:
    with db.reading(rows=True) as conn:
        if conn is None or not db.has(conn, TABLE):
            return []
        return [dict(r) for r in conn.execute(f"SELECT {', '.join(COLUMNS)} FROM instances ORDER BY first_seen, id")]


def refusal(agent: str, instance: Optional[str]) -> str:
    """(module doc) Why this instance does not hold or drive `agent`, which `instance` runs."""
    row = get(instance) if instance else None
    short = agent[:8]
    if row is None:
        return NOT_KNOWN.format(agent=short)
    return NOT_MINE.format(agent=short, name=row["name"], home=row["home"])
