"""The home's own instances: an instance of an app that comes with Galaxia (first party: Settings, the slots' apps) in no
group -- its group "" (app_host.py's HOME) -- opened, kept and closed as a group's are, but kept here, in the
application's own database (<home>/galaxia/galaxia.db, store.py), not in a group's records: a group's merge, move or
discard never reaches it, and a home with no group has it. Table `home_instances`, one row per instance open:

    id        its id, as every instance has one
    app       its app's name
    instance  the instance as the host lists it (Instance.to_dict, JSON): its folder, title, data, the user's name

The host reads them once (`stored`), keeps each as it opens one or names it (`keep`) and drops it as it closes
(`forget`); only app_host.py calls these."""

import json
from datetime import datetime, timezone
from typing import List

from . import store

SCHEMA = """CREATE TABLE IF NOT EXISTS home_instances (
    id       TEXT PRIMARY KEY,
    app      TEXT NOT NULL,
    instance TEXT NOT NULL,
    at       TEXT NOT NULL
)"""
store.table("home_instances", SCHEMA)                   # (in no group: nothing a group's change does reaches it)


def stored() -> List[dict]:
    """Every instance of the home's own kept, as Instance.to_dict made it, in the order they were opened."""
    with store.reading() as conn:
        if conn is None or not store.has(conn, "home_instances"):
            return []
        out = []
        for (raw,) in conn.execute("SELECT instance FROM home_instances ORDER BY at, id"):
            try:
                got = json.loads(raw)
            except ValueError:
                continue
            if isinstance(got, dict):
                out.append(got)
        return out


def keep(instance: dict) -> None:
    """The instance (Instance.to_dict's) kept as it is now: opened, or named since."""
    with store.transaction("home_instances") as conn:
        conn.execute("INSERT INTO home_instances (id, app, instance, at) VALUES (?, ?, ?, ?) "
                     "ON CONFLICT (id) DO UPDATE SET instance = excluded.instance",
                     (str(instance["id"]), str(instance["app"]), json.dumps(instance),
                      datetime.now(timezone.utc).isoformat()))


def forget(instance_id: str) -> None:
    """The instance closed: no longer kept."""
    with store.transaction("home_instances") as conn:
        conn.execute("DELETE FROM home_instances WHERE id = ?", (instance_id,))
