"""An app's own agents (DESIGN.md, "Step 20c", "Attachments: the platform's"): the agent an app started for one of its
instances -- DocWriter's, Paper news's picker, made by app_agents.py's `start` or an app's own `start_agent` -- the app
host's record of it, beside the instance's attachments (app_host.py's `app_attached` records: who may USE an instance;
this, whom it was STARTED FOR, at most one an instance). In the application's own database (<home>/galaxia.db,
store.py), table `own_agents`, one row an agent:

    agent      its id, as the agent layer started it
    app        the app it is the own agent of
    instance   that app's instance (its id: an instance's id is the home's, whatever group it is in)

What reads it: the page, which shows an app's agent by its record's `role`, {"app": name, "key": instance} as JSON --
the agent layer said it so before attachments were the platform's (views/home.py fills it in: `role`); `galaxia actors`,
which names an app's agent by its app (application_side.py's `app_agents`, which the agent layer asks); a move of agents between groups, which takes an
app's own agent with its instance (application_side.py's AppInstance `own_agents`); and a group's merge, whose
instance closed for the other group's one of its app leaves its own agent the other one's (`repoint`). Access is not
this table's: an agent uses an instance through its task or its group (access.py).

The agent layer's rows from before (its table's `app` and `app_instance`, or a role kept as JSON) were put in this table
by step 21's one-time home move, which dropped those columns; `taken_in` puts such rows in where none is kept (the test
harness's sessions from before: api/test_control.py).

    every()                   {agent: (app, instance)}
    of(agent)                 its (app, instance); None for an agent no app started
    of_instance(instance)     the agents an instance was started for
    put(agent, app, instance) the agent the instance's own from now on
    repoint(instance, app, to)   an instance's own agents the instance `to`'s (of `app`) from now on
    forget(agent)             no longer any app's (the agent discarded)
    taken_in(rows)            the agent layer's rows from before, {agent: (app, instance)}, put in where none is kept
    role(app, key), role_of(said)   an app's agent's role as the page reads it, and read back
    said(session), in_home(home)    a session (AgentAPI's `session`), or every agent of the home, given its role as the
                              page reads it, where an app started it (in place)
"""

import json
import threading
from typing import Any, Dict, List, Mapping, Optional, Tuple

from . import store

SCHEMA = """CREATE TABLE IF NOT EXISTS own_agents (
    agent    TEXT PRIMARY KEY,
    app      TEXT NOT NULL,
    instance TEXT NOT NULL
)"""
store.table("own_agents", SCHEMA)          # (no group's: an agent's id and an instance's are the home's)

_lock = threading.Lock()
_kept: Dict[str, Dict[str, Tuple[str, str]]] = {}      # the database's path -> its rows, read once, kept as written


def _rows() -> Dict[str, Tuple[str, str]]:
    key = store.path()
    with _lock:
        if key in _kept:
            return _kept[key]
    got: Dict[str, Tuple[str, str]] = {}
    with store.reading() as conn:
        if conn is not None and store.has(conn, "own_agents"):
            got = {a: (app, i) for a, app, i in conn.execute("SELECT agent, app, instance FROM own_agents")}
    with _lock:
        return _kept.setdefault(key, got)


def every() -> Dict[str, Tuple[str, str]]:
    return dict(_rows())


def of(agent: str) -> Optional[Tuple[str, str]]:
    return _rows().get(agent)


def of_instance(instance: str) -> List[str]:
    return sorted(a for a, (_, i) in _rows().items() if i == instance)


def _write(rows: Mapping[str, Optional[Tuple[str, str]]]) -> None:
    """Each agent's row put in, or (None) taken out, in one transaction; then kept so."""
    if not rows:
        return
    current = _rows()
    with store.transaction("own_agents") as conn:
        for agent, made in rows.items():
            if made is None:
                conn.execute("DELETE FROM own_agents WHERE agent = ?", (agent,))
            else:
                conn.execute("INSERT INTO own_agents (agent, app, instance) VALUES (?, ?, ?) "
                             "ON CONFLICT (agent) DO UPDATE SET app = excluded.app, instance = excluded.instance",
                             (agent, made[0], made[1]))
    with _lock:
        for agent, made in rows.items():
            if made is None:
                current.pop(agent, None)
            else:
                current[agent] = made


def put(agent: str, app: str, instance: str) -> None:
    if of(agent) != (app, instance):
        _write({agent: (app, instance)})


def repoint(instance: str, app: str, to: str) -> List[str]:
    """The agents `instance` was started for, `to`'s (an instance of `app`) from now on -> them."""
    agents = of_instance(instance)
    _write({a: (app, to) for a in agents})
    return agents


def forget(agent: str) -> None:
    if of(agent) is not None:
        _write({agent: None})


def taken_in(rows: Mapping[str, Tuple[str, str]]) -> int:
    """The agent layer's rows from before (module doc) put in for each agent this table keeps none of -> how many."""
    kept = _rows()
    new = {a: made for a, made in rows.items() if a not in kept}
    _write(new)
    return len(new)


def said(session: dict) -> dict:
    """The session (AgentAPI's `session`, as the platform's routes give it) with its role as the page reads it, where an
    app started it -- the agent layer's own role (a coordinator's) left as it is -> it, changed in place."""
    got = of(str(session.get("session_id") or ""))
    if got is not None and not session.get("role"):
        session["role"] = role(*got)
    return session


def in_home(home: dict) -> dict:
    """Every agent of the agent layer's home (`home_agents`) started here by an app: its record's `role` and its
    session's, as the page reads them (app-actors.ts's `appRole`) -> it, changed in place."""
    rows = _rows()
    if not rows:
        return home
    for g in home.get("gatherers") or []:
        for a in g.get("agents") or []:
            got = rows.get(a.get("channel") or "")
            s = a.get("session")
            if got is not None and isinstance(s, dict) and not s.get("role"):
                s["role"] = a["role"] = role(*got)
    return home


def role(app: str, key: str) -> str:
    """An app's agent's role as the page reads it (app-actors.ts's `appRole`): {"app": name, "key": instance}, as JSON."""
    return json.dumps({"app": app, "key": key})


def role_of(said: Any) -> Optional[Tuple[str, str]]:
    """(app, instance id) a role names -- given as it is, or a session's (its `role`): {"app": name, "key": id}, or an
    app's own older form, {"<name>": key}; None for any other (a coordinator's, none)."""
    if isinstance(said, dict):
        said = said.get("role")
    try:
        got = json.loads(said or "null")
    except (TypeError, ValueError):
        return None
    if not isinstance(got, dict):
        return None
    if isinstance(got.get("app"), str) and isinstance(got.get("key"), str):
        return got["app"], got["key"]
    if len(got) == 1:
        (name, key), = got.items()
        if isinstance(key, str):
            return name, key
    return None
