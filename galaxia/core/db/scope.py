"""What a copy of the server's databases holds (DESIGN.md, step 45, R2): its scope, the server's copies.json's word for
it -- "whole", or {"groups": [...]}, by group (the default: an instance on another machine holds its groups' data
alone; copying every group to a machine is the user's call, 2026-12-10). Standard library and galaxia.core alone.

BY GROUP. The copy's channels: each channel whose latest `group` record in the log names one of its groups -- or,
with none yet, whose agents.db row was started in one (the agent layer's rule, organization/members.py and runtime's
agents.py). Each table of each database has a rule (RULES): a condition on its rows, written with {channels} and
{groups} (the temp tables the service fills: `prepare`); None, every row (structure, bookkeeping, no one's words); a
table with no rule is not copied (made, empty: said once by the service). An event is kept where its channel is the
copy's, or, with none, where its type is one of SHARED_EVENTS (the list's structure: apps opened, closed, regrouped,
folders) -- an app's call, a message sent, an environment's update, with no channel, are not. A row kept because
another refers to it: a preamble, by a read kept (`DEPENDS`). A channel that joins the copy's groups: its rows sent
whole with the next answer (`joined`), its earlier events with them while they are few (JOIN_EVENTS), else the copy
starts again; one that leaves them, or the scope itself changed: the copy starts again (a fresh snapshot), so nothing
out of its scope stays on the machine.

    scope_of(listed)          a copies.json entry's scope: None (whole) or the set of its groups
    fingerprint(groups)       what a copy holds of its scope, to tell it changed
    channels(log, agents, groups)   the copy's channels now, read on the service's connections
    prepare(conn, channels, groups, joined)   the temp tables the conditions read, filled
    keep(db)                  {table: its condition (None: every row)} of a database by its file's name; a table
                              absent: not copied
"""

import hashlib
import json
import os
import sqlite3
from typing import Any, Dict, Iterable, List, Optional, Set, cast

from galaxia.core import home as homes

SHARED_EVENTS = ("app_opened", "app_closed", "app_regrouped", "folder")
JOIN_EVENTS = 20000                      # a joining channel's earlier events sent with the answer, at most (all of them)
CHANNELS, GROUPS, JOINED = "temp._scope_channels", "temp._scope_groups", "temp._scope_joined"

_IN_C = "IN (SELECT c FROM {channels})"
_IN_G = "IN (SELECT g FROM {groups})"

#: (a channel's agent: its session's id; galaxia.db's group-named tables by their group)
RULES: Dict[str, Dict[str, Optional[str]]] = {
    homes.LOG_DB: {
        "events": f"(p_channel {_IN_C} OR (p_channel IS NULL AND event_type_id IN (SELECT event_type_id FROM "
                  "main.event_types WHERE name IN (" + ", ".join(f"'{t}'" for t in SHARED_EVENTS) + "))))",
        "_withdrawn": f"row_id IN (SELECT row_id FROM main.events WHERE p_channel {_IN_C})",
        "event_types": None, "event_type_properties": None,
    },
    homes.CONTEXT_DB: {
        "_boundaries": f"channel_key {_IN_C}", "_builds": f"channel_key {_IN_C}", "tasks": f"channel_key {_IN_C}",
        "_made_items": f"p_channel {_IN_C}", "_reads": f"p_channel {_IN_C}",
        "_contexts": f"json_extract(key, '$.channel') {_IN_C}",
        "_stays": f"context_id IN (SELECT context_id FROM main._contexts WHERE json_extract(key, '$.channel') {_IN_C})",
        "cleaned_messages": f"build_id IN (SELECT build_id FROM main._builds WHERE channel_key {_IN_C})",
        "_preambles": f"preamble_id IN (SELECT j.value FROM main._reads r, json_each(r.preamble_json) j WHERE "
                      f"r.p_channel {_IN_C})",
        "_polls": "(instr(name, ' {{') = 0 OR json_extract(substr(name, instr(name, ' {{') + 1), '$.channel') "
                  + _IN_C + ")",                       # ({{: a brace, once the rule is formatted)
        "_group_policies": f"group_name {_IN_G}",
        "_open": None, "_migrated": None, "_made_folded": None,
    },
}
#: (a context.db made by the context side's schema where no log is beside it carries the events side too: the log's)
RULES[homes.CONTEXT_DB].update(RULES[homes.LOG_DB])
RULES.update({
    "agents.db": {
        "sessions": f"session_id {_IN_C}", "agent_states": f"agent {_IN_C}", "run_tokens": f"agent {_IN_C}",
        "claims": f"session {_IN_C}", "git_found": f"session {_IN_C}", "home_index_channels": f"channel {_IN_C}",
        "scopes": f"agent {_IN_C}", "old_rule": f"agent {_IN_C}",
        "home_index": None, "git_read": None, "agent_state_rows": None, "old_rule_taken": None,
        "old_rule_stored_taken": None, "runtime_facts_kept": None, "instances": None, "shared_settings": None,
        "watches": None,
    },
    "galaxia.db": {
        **{t: f"group_name {_IN_G}" for t in ("avatars", "filed", "folders", "folders_changed", "hiding", "saved",
                                               "seen", "tasked", "tasks", "tasks_grouped", "titles", "touched",
                                               "placed", "gatherers_filed", "tasks_left", "tasks_own_only")},
        "nodes": f"(grp IS NULL OR grp {_IN_G})", "groups": f"name {_IN_G}",
        **{t: None for t in ("coordinator_over", "gatherer_folders", "grants", "home_instances", "items", "lead_folders",
                             "lead_subagents", "node_numbers", "own_agents", "untie_pending")},
    },
})

#: {(database, table): (the table it refers to, a function: a kept row's [columns, row] -> the keys it refers to)}
DEPENDS = {(homes.CONTEXT_DB, "_reads"): "_preambles"}


def scope_of(listed: Dict[str, Any]) -> Optional[Set[str]]:
    """A copies.json entry's scope: None for "whole"; its groups (a set, perhaps empty) for {"groups": [...]} -- and
    for an entry that says neither: by group, no group (nothing of anyone's), never the whole by default."""
    scope: Any = listed.get("scope")
    if scope == "whole":
        return None
    groups: Any = cast(Dict[str, Any], scope).get("groups") if isinstance(scope, dict) else None
    return {str(g) for g in cast(List[Any], groups)} if isinstance(groups, list) else set()


def fingerprint(groups: Optional[Iterable[str]]) -> str:
    if groups is None:
        return "whole"
    return "groups:" + hashlib.sha256(json.dumps(sorted(groups)).encode()).hexdigest()[:16]


def keep(db: str) -> Dict[str, Optional[str]]:
    """{table: its condition} for the database named `db` (a path or a file name)."""
    return RULES.get(os.path.basename(db), {})


def channels(log: Optional[sqlite3.Connection], agents: Optional[sqlite3.Connection], groups: Set[str]) -> Set[str]:
    """The channels of `groups` now (module doc): the log's latest `group` record of each, else its agents.db row's --
    read on the service's connections to the log and agents.db (None: not there)."""
    out: Set[str] = set()
    recorded: Set[str] = set()
    if log is not None:
        try:
            latest: Dict[str, Optional[str]] = {}
            for ch, payload in log.execute(
                    "SELECT p_channel, payload_json FROM events WHERE event_type_id = (SELECT event_type_id FROM "
                    "event_types WHERE name = 'group') AND p_channel IS NOT NULL ORDER BY row_id"):
                try:
                    g = json.loads(payload).get("group")
                except (ValueError, AttributeError):
                    g = None
                latest[ch] = g if isinstance(g, str) else None
            recorded = set(latest)
            out |= {ch for ch, g in latest.items() if g in groups}
        except sqlite3.OperationalError as exc:
            if "no such" not in str(exc):
                raise
    if agents is not None:
        try:
            for sid, g in agents.execute("SELECT session_id, group_name FROM sessions"):
                if sid not in recorded and g in groups:
                    out.add(sid)
        except sqlite3.OperationalError as exc:
            if "no such" not in str(exc):
                raise
    return out


def prepare(conn: sqlite3.Connection, chans: Iterable[str], groups: Iterable[str],
            joined: Iterable[str] = ()) -> None:
    """The temp tables the conditions read (CHANNELS, GROUPS, JOINED) made in `conn` and filled."""
    for table, col, values in ((CHANNELS, "c", chans), (GROUPS, "g", groups), (JOINED, "c", joined)):
        conn.execute(f"CREATE TEMP TABLE IF NOT EXISTS {table.split('.')[1]} ({col} TEXT PRIMARY KEY)")
        conn.execute(f"DELETE FROM {table}")
        conn.executemany(f"INSERT OR IGNORE INTO {table} VALUES (?)", [(v,) for v in values])


def condition(template: Optional[str], joined: bool = False) -> Optional[str]:
    """A rule's condition, its channels the copy's (or, `joined`, those joining it alone)."""
    if template is None:
        return None
    return template.format(channels=JOINED if joined else CHANNELS, groups=GROUPS)


def preambles(columns: List[str], rows: Iterable[List[Any]]) -> List[int]:
    """The preambles kept reads refer to (`DEPENDS`)."""
    at = columns.index("preamble_json") if "preamble_json" in columns else -1
    out: List[int] = []
    if at < 0:
        return out
    for r in rows:
        v = r[at + 1] if len(r) == len(columns) + 1 else r[at]          # (a rowid table's rows lead with the rowid)
        try:
            ids: Any = json.loads(v) if isinstance(v, str) else []
        except ValueError:
            ids = []
        out += [i for i in cast(List[Any], ids) if isinstance(i, int)] if isinstance(ids, list) else []
    return out
