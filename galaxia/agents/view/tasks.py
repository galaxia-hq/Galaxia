"""What ag's context made of a group's history (the view, DESIGN.md "Step 19b"): the tasks it segmented each agent's
history into, and each agent's latest build of its own history -- facts of the context's own tables (`tasks`,
`_builds`), read as they are.

    tasks(group, agent)   {tasks, builds}: every task of the group's agents (the agent's alone, with one) --
                          {channel, index, name, description, first_row, last_row, tokens}, by agent and index -- and
                          each agent's latest build of its own -- {build_id, status, reason, started, finished, error}
                          -- with how many user messages it has after the last row those went through (`since`). A
                          join is no build of its own: it ranks the other agents' tasks, and splits nothing of the
                          agent's own. A group with no database, or none stored yet: none of either.
"""

import sqlite3
from typing import Any, Dict, List, Optional, Set

from galaxia.agents.store import log as agent_log
from galaxia.agents.store import db as store
from galaxia.agents.model.agent import GroupId

from .group import CHANNEL, which_rows


def of(conn: sqlite3.Connection, group: GroupId, agent: Optional[str]) -> List[Dict[str, Any]]:
    """The tasks (module doc), of a database open."""
    if "tasks" not in agent_log.tables(conn):
        return []
    which, args = which_rows(conn, group, agent, "channel_key")
    where = f"WHERE 1{which}" if which else ""
    return [{"channel": r["channel_key"], "index": r["task_index"], "name": r["name"], "description": r["description"],
             "first_row": r["first_row"], "last_row": r["last_row"], "tokens": r["tokens"]}
            for r in conn.execute(f"SELECT channel_key, task_index, name, description, first_row, last_row, tokens "
                                  f"FROM tasks {where} ORDER BY channel_key, task_index", args)]


def builds(conn: sqlite3.Connection, group: GroupId, agent: Optional[str]) -> Dict[str, Dict[str, Any]]:
    """Each agent's latest build and its user messages since (module doc), of a database open."""
    tables = agent_log.tables(conn)
    which, args = which_rows(conn, group, agent)
    where = f"WHERE e.{CHANNEL} IS NOT NULL{which}"
    cols: Set[str] = agent_log.columns(conn, "_builds") if "_builds" in tables else set()
    own = "WHERE coalesce(reason, '') != 'join'" if "reason" in cols else ""
    through = dict(conn.execute(f"SELECT channel_key, max(through_row) FROM _builds {own} GROUP BY channel_key")) \
        if "_builds" in tables else {}
    out: Dict[str, Dict[str, Any]] = {}
    for ch, row_id in conn.execute(
            f"SELECT e.{CHANNEL}, e.row_id FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
            f"{where} AND t.name = 'user_message'", args):
        o = out.setdefault(ch, {"since": 0})
        o["since"] += row_id > (through.get(ch) or 0)
    if "_builds" in tables:
        for r in conn.execute(f"SELECT channel_key, build_id, status, started_at, finished_at, error"
                              f"{', reason' if 'reason' in cols else ''} FROM _builds WHERE build_id IN "
                              f"(SELECT max(build_id) FROM _builds {own} GROUP BY channel_key)"):
            if r["channel_key"] in out:
                out[r["channel_key"]].update(build_id=r["build_id"], status=r["status"], started=agent_log.seconds(r["started_at"]),
                                             finished=agent_log.seconds(r["finished_at"]), error=r["error"],
                                             reason=r["reason"] if "reason" in cols else None)
    return out


def tasks(group: GroupId, agent: Optional[str] = None) -> Dict[str, Any]:
    """{tasks, builds} (module doc)."""
    conn = store.group_db(group)
    if conn is None:
        return {"tasks": [], "builds": {}}
    try:
        if not agent_log.channels_kept(conn):
            return {"tasks": [], "builds": {}}
        return {"tasks": of(conn, group, agent), "builds": builds(conn, group, agent)}
    finally:
        conn.close()
