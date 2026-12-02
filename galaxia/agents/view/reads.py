"""An agent's model calls, as the read log keeps them (the view, DESIGN.md "Step 19b": events.py's "its model calls"):
each read's size -- ag's own count of what it sent (`sent_tokens`), the harness's preamble, ag's count at the call
(`recorded_tokens`), the policy's (`est_tokens`), the provider's (`real_tokens`) -- its rebuilds, the agent's tasks and
builds, the context model calls made for it, every token it was sent by kind; what one read put in its context; the
agent's own events from row to row, as items.

    agent(group, channel, llm)      one agent over time (AgentAPI's `detail`): its reads, what is pending, what the
                                    user wrote as it worked (`typed`, less what ag has stored since: `unstored`),
                                    what was stored after its latest read, its tasks, builds and new-task checks, the
                                    model calls for it (`llm`: `llm_calls()`), its usage
    read(group, read_id)            what a read put in the context, by kind (AgentAPI's `read_by_kind`)
    context(group, read_id)         every item of it, in order, with its text (AgentAPI's `read`)
    history(group, channel, a, b)   the agent's own events from row a to b, as items: a task's messages
    sent_by_read(conn, channel, tables)   {read: ag's count of all it returned}, by the sizes stored now
    llm_calls()                     the context model calls, as its call log keeps them

A REBUILD is a read whose context comes from another build than the agent's read before it: the condensed history was
replaced. A database written before a column existed reads as None there. Nothing here writes anything.
"""


import sqlite3
import glob
import json
import os
import threading
import time
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from galaxia.agents.model.plain import NO_OBJECT, is_list, is_object
from galaxia.agents.model.records import Typed
from galaxia.agents.store import agent_records
from galaxia.agents.store import db as store, log as agent_log
from galaxia.core import home as paths
from galaxia.agents.view import parts as view_parts
from galaxia.agents.model.agent import GroupId


_USAGE: Dict[Tuple[Any, ...], Tuple[Any, Dict[str, Any]]] = {}   # (database, channel) -> (its last read, its usage): reads only add up


def _channel_items(tables: Set[Any]) -> str:
    """SQL, a subquery over `:channel`, for the items every read of a channel returned: (read_id, position, row_id,
    made_id). ag keeps them as stays (each item's run through its context's reads: those with the same properties),
    and the stays that span a read are its items; an older file's read log is one row per item, as an older ag left
    it (`_read_items` a table) or as ag keeps it aside until it is moved (`_read_items_old`)."""
    channel = f"ifnull(r.{agent_log.CHANNEL}, '') = :channel"
    if "_read_items" in tables:                     # a table: not moved to stays (yet)
        return f"(SELECT i.read_id, i.position, i.row_id, i.made_id FROM _read_items i JOIN _reads r ON r.read_id = i.read_id AND {channel})"
    old = (" UNION ALL SELECT i.read_id, i.position, i.row_id, i.made_id FROM _read_items_old i "
           f"JOIN _reads r ON r.read_id = i.read_id AND {channel}") if "_read_items_old" in tables else ""
    return ("(SELECT r.read_id, s.position, s.row_id, s.made_id FROM _reads r JOIN _stays s ON s.context_id = r.context_id "
            f"AND s.from_read <= r.read_id AND (s.to_read IS NULL OR s.to_read >= r.read_id) WHERE {channel}{old})")


#: Each read's sum from the stays without listing any read's items: a stay adds its item's size at the read it
#: came in at and takes it off after the last read it was in; each read's sum is what has been added up to it, in
#: its context.
SENT_BY_STAYS = f"""
WITH r AS (SELECT read_id, context_id, lead(read_id) OVER (PARTITION BY context_id ORDER BY read_id) AS nxt
           FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = :channel),
s AS (SELECT s.from_read, s.to_read, coalesce(e.tokens, m.tokens, 0) AS tok FROM _stays s
      LEFT JOIN events e ON e.row_id = s.row_id LEFT JOIN _made_items m ON m.made_id = s.made_id
      WHERE s.context_id IN (SELECT context_id FROM r)),
d AS (SELECT from_read AS at, tok FROM s UNION ALL SELECT r.nxt, -s.tok FROM s JOIN r ON r.read_id = s.to_read
      WHERE r.nxt IS NOT NULL),
g AS (SELECT at, sum(tok) AS t FROM d GROUP BY at)
SELECT r.read_id, sum(coalesce(g.t, 0)) OVER (PARTITION BY r.context_id ORDER BY r.read_id) FROM r LEFT JOIN g ON g.at = r.read_id"""


def sent_by_read(conn: sqlite3.Connection, channel: str, tables: Set[Any]) -> Dict[int, int]:
    """{read_id: ag's count of all it returned} for each read of the channel, by the sizes stored now."""
    if "_stays" in tables and not {"_read_items", "_read_items_old"} & tables:
        return dict(conn.execute(SENT_BY_STAYS, {"channel": channel}))
    return dict(conn.execute(
        f"SELECT i.read_id, coalesce(sum(e.tokens), 0) + coalesce(sum(m.tokens), 0) FROM {_channel_items(tables)} i "
        "LEFT JOIN events e ON e.row_id = i.row_id LEFT JOIN _made_items m ON m.made_id = i.made_id GROUP BY i.read_id",
        {"channel": channel}))


def _usage(conn: sqlite3.Connection, channel: str, tables: Set[Any]) -> Dict[str, Any]:
    """Every item every read of the channel sent, added up by kind and name -- each message
    counted once per call it went in -- with the harness's preamble of each call (PREAMBLE):
    {tokens, entries: [{group, name, items, tokens}], not_counted}, the groups as read() names
    them (an event before its read's cut is KEPT, after it RECENT); `not_counted` is what the
    provider counted beyond them, over the calls it counted. Kept until the channel's next read:
    a long agent's sum is a scan of every read."""
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    last = conn.execute(f"SELECT max(read_id) FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ?", (channel,)).fetchone()[0]
    kept = _USAGE.get((path, channel))
    if kept and kept[0] == last:
        return dict(kept[1])
    cut = ("LEFT JOIN _builds b ON b.build_id = CAST(r.basis AS INTEGER) " if "_builds" in tables else "")
    since = "b.open_from_row IS NULL OR i.row_id >= b.open_from_row" if cut else "1"
    rows = conn.execute(
        f"SELECT CASE WHEN i.row_id IS NULL THEN 'made' WHEN {since} THEN 'recent' ELSE 'kept' END AS kind, "
        "coalesce(t.name, m.name, '?') AS item, count(*) AS n, sum(coalesce(e.tokens, m.tokens, 0)) AS tok "
        f"FROM {_channel_items(tables)} i JOIN _reads r ON r.read_id = i.read_id {cut}"
        "LEFT JOIN events e ON e.row_id = i.row_id LEFT JOIN event_types t ON t.event_type_id = e.event_type_id "
        "LEFT JOIN _made_items m ON m.made_id = i.made_id GROUP BY 1, 2", {"channel": channel}).fetchall()
    entries: List[Dict[str, Any]] = [{"group": RECENT if r["kind"] == "recent" else KEPT if r["kind"] == "kept"
                else AG_KINDS.get(r["item"], "ag's sections"), "name": r["item"], "items": r["n"], "tokens": r["tok"] or 0}
               for r in rows]
    cols = agent_log.columns(conn, "_reads")
    pre = "preamble_json" if "preamble_json" in cols else "NULL"
    real = "real_tokens" if "real_tokens" in cols else "NULL"
    per_read = conn.execute(f"SELECT read_id, {pre}, {real} FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ?", (channel,)).fetchall()
    ids = {r[0]: _preamble_ids(r[1]) for r in per_read}
    known = _preambles(conn, [i for v in ids.values() for i in v])
    by_name: Dict[str, Dict[str, Any]] = {}
    for v in ids.values():
        for i in v:
            if i in known:
                e = by_name.setdefault(known[i]["name"], {"group": PREAMBLE, "name": known[i]["name"], "items": 0, "tokens": 0})
                e["items"] += 1
                e["tokens"] += known[i]["tokens"]
    entries += list(by_name.values())
    sent = sent_by_read(conn, channel, tables)
    not_counted = sum(max(0, r[2] - sent.get(r[0], 0) - sum(known[i]["tokens"] for i in ids[r[0]] if i in known))
                      for r in per_read if r[2])
    usage: Dict[str, Any] = {"tokens": sum(e["tokens"] for e in entries), "entries": entries, "not_counted": not_counted}
    _USAGE[(path, channel)] = (last, usage)
    return dict(usage)


# ---------------------------------------------------------------- one agent over time

def agent(group: GroupId, channel: str, llm: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """One agent over time, as the module says. `llm` is the context model calls
    (`llm_calls()`), when the caller has them already."""
    conn = store.group_db(group)
    if conn is None:
        return {"error": f"no database for gatherer {group!r}"}
    try:
        if not agent_log.channels_kept(conn):
            return dict(agent_log.NOTHING_YET)
        return _agent(conn, group, channel, llm if llm is not None else llm_calls())
    finally:
        conn.close()


def _agent(conn: sqlite3.Connection, group: GroupId, channel: str, llm: List[Dict[str, Any]]) -> Dict[str, Any]:
    tables, read_cols = agent_log.tables(conn), agent_log.columns(conn, "_reads")
    sizes = [c for c in ("est_tokens", "real_tokens", "limit_tokens") if c in read_cols]
    recorded = "sent_tokens" if "sent_tokens" in read_cols else "NULL"
    reads: List[Dict[str, Any]] = []
    for r in conn.execute(f"SELECT read_id, read_at, row_id, basis{''.join(', ' + c for c in sizes)}, "
                          f"{recorded} AS recorded FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ? ORDER BY read_id", (channel,)):
        reads.append({"read_id": r["read_id"], "at": agent_log.seconds(r["read_at"]), "row_id": r["row_id"],
                      "basis": r["basis"], "recorded_tokens": r["recorded"],
                      **{k: (r[k] if k in sizes else None) for k in ("est_tokens", "real_tokens", "limit_tokens")}})
    tasks: List[Dict[str, Any]] = []
    if "tasks" in tables:
        times = dict(conn.execute(f"SELECT row_id, inserted_at FROM events WHERE ifnull({agent_log.CHANNEL}, '') = ?", (channel,)))
        for r in conn.execute("SELECT task_index, name, description, first_row, last_row, tokens FROM tasks "
                              "WHERE channel_key = ? ORDER BY task_index", (channel,)):
            tasks.append({"index": r["task_index"], "name": r["name"], "description": r["description"],
                          "first_row": r["first_row"], "last_row": r["last_row"], "tokens": r["tokens"],
                          "started": agent_log.seconds(times.get(r["first_row"])), "ended": agent_log.seconds(times.get(r["last_row"]))})
    sent = sent_by_read(conn, channel, tables)     # ag's count of all it sent: what each read returned, added up
    pre = dict(conn.execute(f"SELECT read_id, preamble_json FROM _reads WHERE ifnull({agent_log.CHANNEL}, '') = ?", (channel,))) \
        if "preamble_json" in read_cols else {}
    known = _preambles(conn, [i for raw in pre.values() for i in _preamble_ids(raw)])
    for r in reads:
        r["sent_tokens"] = sent.get(r["read_id"])
        ids = _preamble_ids(pre.get(r["read_id"]))
        # the harness's preamble the call stated (None: none recorded -- a call from before ag kept it)
        r["preamble_tokens"] = sum(known[i]["tokens"] for i in ids if i in known) if ids else None
    starts = sorted(t["started"] for t in tasks if t["started"] is not None)
    for i, r in enumerate(reads):          # the tasks begun by then (a read may answer an older event)
        r["tasks"] = sum(1 for s in starts if r["at"] is not None and s <= r["at"])
        r["rebuild"] = i > 0 and r["basis"] != reads[i - 1]["basis"]
    builds: List[Dict[str, Any]] = []
    if "_builds" in tables:
        cols = agent_log.columns(conn, "_builds")
        for r in conn.execute(f"SELECT build_id, status, started_at, finished_at, through_row, error"
                              f"{', reason' if 'reason' in cols else ''} FROM _builds WHERE channel_key = ? "
                              f"ORDER BY build_id", (channel,)):
            builds.append({"build_id": r["build_id"], "status": r["status"], "started": agent_log.seconds(r["started_at"]),
                           "finished": agent_log.seconds(r["finished_at"]), "through_row": r["through_row"],
                           "error": r["error"], "reason": r["reason"] if "reason" in cols else None})
    checks: List[Dict[str, Any]] = []
    if "_boundaries" in tables:
        for r in conn.execute("SELECT row_id, asked_at, decided_at, new_task, why FROM _boundaries "
                              "WHERE channel_key = ? ORDER BY row_id", (channel,)):
            checks.append({"row_id": r["row_id"], "asked": agent_log.seconds(r["asked_at"]), "decided": agent_log.seconds(r["decided_at"]),
                           "new_task": bool(r["new_task"]) if r["new_task"] is not None else None, "why": r["why"]})
    mine = [c for c in llm if _belongs(c, group, channel, builds, checks)]
    usage = _usage(conn, channel, tables)
    usage.update(calls=len(reads), real_tokens=sum(r["real_tokens"] or 0 for r in reads),
                 real_calls=sum(1 for r in reads if r["real_tokens"]))
    harness = agent_records.harness_in(conn, channel)
    return {"gatherer": group, "channel": channel, "harness": harness, "reads": reads,
            "pending": _pending(conn, channel, tables),
            "typed": [t.said() for t in unstored(conn, channel, agent_records.typed(conn, channel))],
            "after_read": _after_read(conn, channel, tables, reads[-1]["row_id"] if reads else None),
            "tasks": tasks, "builds": builds,
            "checks": checks, "rebuilds": sum(1 for r in reads if r["rebuild"]), "llm": _llm_summary(mine), "usage": usage,
            "llm_attributed_by_time": sum(1 for c in mine if not c.get("job"))}


def unstored(conn: sqlite3.Connection, channel: str, typed: List[Typed]) -> List[Typed]:
    """What the user wrote to the session as it worked (`typed`), less each message that opened a turn ag has stored since. ag
    stores a call's messages before the call goes on to the model, so every turn that ended before a message was sent
    was stored before it: a user message stored after it is its own, or a later one's -- and so is a call ag read after
    it: a message sent again, as it was taken back (Esc), is kept again where it was first stored, at its first time.
    (Matched by when, not by its words: ag may store them otherwise, an image's say.)"""
    opening = [q.sent for q in typed if q.sent is not None and not q.joins]
    if not opening:
        return typed
    got = conn.execute(f"SELECT e.inserted_at FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
                       f"WHERE ifnull(e.{agent_log.CHANNEL}, '') = ? AND t.name = 'user_message' ORDER BY e.row_id DESC LIMIT 1",
                       (channel,)).fetchone()
    read = (agent_records.newest_reads(conn, channel, 1) or [None])[0]
    stored = max([t for t in (agent_log.seconds(got[0]) if got else None, agent_log.seconds(read.read_at) if read else None) if t],
                 default=None)
    return [q for q in typed if q.sent is None or q.joins or stored is None or stored < q.sent]


#: What the model answered that no call has carried back yet (the store's `_pending`): the latest context's tail.
PENDING = "Pending"
#: An event stored after the one the latest read responded to: in no read's context yet.
AFTER_READ = "Stored since the latest call"
_tokenizer: Any = None


def _count(text: str) -> int:
    """ag's own count of a pending event's text (pending rows keep none): tiktoken's o200k_base, as
    the store's default; characters / 4 without tiktoken."""
    global _tokenizer
    if not text:
        return 0
    if _tokenizer is None:
        try:
            import tiktoken
            _tokenizer = tiktoken.get_encoding("o200k_base")
        except Exception:  # noqa: BLE001 - no tiktoken, or no encoding file
            _tokenizer = False
    if _tokenizer:
        try:
            return len(_tokenizer.encode(text, disallowed_special=()))
        except Exception:  # noqa: BLE001
            pass
    return max(1, len(text) // 4)


def _pending(conn: sqlite3.Connection, channel: str, tables: Set[Any]) -> List[Dict[str, Any]]:
    """The channel's pending events, oldest first, as `context` lists items (group PENDING): each one's
    type, size by ag's own count, time and text (at most TEXT_CHARS; `clipped` says how much more).
    [] when the channel has none: its last call carried them all (`replies`)."""
    items: List[Dict[str, Any]] = []
    for r in agent_records.replies(conn, channel, tables):
        text = r.text if r.text else agent_log.readable(r.payload_json)
        items.append({"position": None, "group": PENDING, "name": r.type, "tokens": _count(r.text or ""),
                      "row_id": None, "made_id": None, "at": agent_log.seconds(r.received_at),
                      "clipped": max(0, len(text or "") - view_parts.TEXT_CHARS), "text": (text or "")[:view_parts.TEXT_CHARS]})
    return items


def _after_read(conn: sqlite3.Connection, channel: str, tables: Set[Any], row_id: Optional[int]) -> List[Dict[str, Any]]:
    """What the channel has that its latest read's context does not, oldest first: the events stored
    after the one that read responded to (`row_id`) -- by a call that logged no read, such as a
    harness's read-only side call, which stores the turn's final answer and clears it from pending --
    merged by time (`inserted_at`, `received_at`) with the pending events. Just the pending ones
    before any read (`row_id` None)."""
    items: List[Dict[str, Any]] = []
    if row_id is not None:
        for r in conn.execute(
                "SELECT e.row_id, t.name AS type, e.tokens, e.text, e.payload_json, e.inserted_at FROM events e "
                f"LEFT JOIN event_types t ON t.event_type_id = e.event_type_id WHERE ifnull(e.{agent_log.CHANNEL}, '') = ? AND e.row_id > ? "
                f"AND {agent_log.NOT_RECORD} ORDER BY e.row_id LIMIT ?", (channel, row_id, HISTORY_ITEMS)):
            text = r["text"] if r["text"] else agent_log.readable(r["payload_json"])
            items.append({"position": None, "group": AFTER_READ, "name": r["type"] or "?", "tokens": r["tokens"] or 0,
                          "row_id": r["row_id"], "made_id": None, "at": agent_log.seconds(r["inserted_at"]),
                          "clipped": max(0, len(text or "") - view_parts.TEXT_CHARS), "text": (text or "")[:view_parts.TEXT_CHARS]})
    stored = len(items)
    items += _pending(conn, channel, tables)
    order = sorted(range(len(items)), key=lambda i: (items[i]["at"] or 0, i >= stored, i))   # a tie: stored first
    return [items[i] for i in order]


# ---------------------------------------------------------------- what a read held

#: The agent's own events, verbatim: since the cut of the build the read was made from (all of
#: them before any build), and those kept from before it (its preamble, the pinned rows).
RECENT, KEPT = "Recent history", "Kept from before the cut"
#: What the harness sent besides its messages (its system prompt, its tools), as it stated them.
PREAMBLE = "Harness preamble"


def _preamble_ids(raw: Any) -> List[int]:
    try:
        ids: Any = json.loads(raw) if raw else []
    except ValueError:
        return []
    return [i for i in ids if isinstance(i, int)] if is_list(ids) else []


def _preambles(conn: sqlite3.Connection, ids: Iterable[int]) -> Dict[int, Dict[str, Any]]:
    """The _preambles with these ids: {id: {name, text, tokens}}; {} in a file from before them."""
    ids = sorted(set(ids))
    if not ids or "_preambles" not in agent_log.tables(conn):
        return {}
    rows = conn.execute(f"SELECT preamble_id, name, text, tokens FROM _preambles WHERE preamble_id IN ({', '.join('?' * len(ids))})", ids)
    return {r[0]: {"name": r[1], "text": r[2], "tokens": r[3] or 0} for r in rows}
#: ag's own messages by name, as the read's breakdown groups them; any other name is a section of its own.
AG_KINDS = {"environment_update": "File-change notices", "parallel_request": "Other agents' requests",
            "context_stream": "Stream messages", "gatherer_guide": "Gatherer guide"}


def _items(conn: sqlite3.Connection, read_id: int) -> Tuple[Any, Any, List[Dict[str, Any]]]:
    """(the read's row, the cut of its build or None, its items in order): each item's place,
    group (RECENT / KEPT for the agent's own events, AG_KINDS or "ag's sections" for ag's),
    name (the event type, or the made item's name), size (the manager's own count), the event
    row or made item it is, and its text (an event's readable text, else its payload; a made
    item's text)."""
    meta = conn.execute("SELECT * FROM _reads WHERE read_id = ?", (read_id,)).fetchone()
    cut = None                           # where the build the read was made from cut the history
    if meta is not None and meta["basis"] and str(meta["basis"]).isdigit() and "_builds" in agent_log.tables(conn):
        found = conn.execute("SELECT open_from_row FROM _builds WHERE build_id = ?", (int(meta["basis"]),)).fetchone()
        cut = found[0] if found else None
    rows = conn.execute(
        "SELECT i.position, i.row_id, i.made_id, t.name AS type, e.tokens AS etok, e.text AS etext, "
        "e.payload_json AS payload, e.inserted_at AS at, m.name AS made, m.tokens AS mtok, m.item_json AS item "
        "FROM _read_items i LEFT JOIN events e ON e.row_id = i.row_id "
        "LEFT JOIN event_types t ON t.event_type_id = e.event_type_id "
        "LEFT JOIN _made_items m ON m.made_id = i.made_id WHERE i.read_id = ? ORDER BY i.position",
        (read_id,)).fetchall()
    items: List[Dict[str, Any]] = []
    for r in rows:
        if r["row_id"] is not None:              # the agent's own, verbatim
            group = RECENT if cut is None or r["row_id"] >= cut else KEPT
            name, tokens, text = r["type"] or "?", r["etok"] or 0, r["etext"] if r["etext"] else agent_log.readable(r["payload"])
        else:
            name, tokens = r["made"] or "?", r["mtok"] or 0
            group = AG_KINDS.get(name, "ag's sections")
            try:
                made: Any = json.loads(r["item"]) if r["item"] else {}
            except ValueError:
                made = {}
            text = made.get("text") if is_object(made) and isinstance(made.get("text"), str) else r["item"]
        items.append({"position": r["position"], "group": group, "name": name, "tokens": tokens,
                      "row_id": r["row_id"], "made_id": r["made_id"], "at": agent_log.seconds(r["at"]), "text": text or ""})
    return meta, cut, items


def read(group: GroupId, read_id: int) -> Dict[str, Any]:
    """What read `read_id` put in the context: each item's kind and size (the manager's own
    count; all of them add up to its `sent_tokens`), grouped as the agent's own events,
    verbatim, by event type -- RECENT (since the cut of the read's build) and KEPT (before
    it) -- and ag's own messages, by name."""
    conn = store.group_db(group)
    if conn is None:
        return {"error": f"no database for gatherer {group!r}"}
    try:
        meta, cut, items = _items(conn, read_id)
        groups: Dict[str, Dict[str, Any]] = {}
        for it in items:
            g = groups.setdefault(it["group"], {"group": it["group"], "tokens": 0, "items": 0, "by_name": {}})
            g["tokens"] += it["tokens"]
            g["items"] += 1
            n = g["by_name"].setdefault(it["name"], {"name": it["name"], "tokens": 0, "items": 0})
            n["tokens"] += it["tokens"]
            n["items"] += 1
        return {"read_id": read_id, "cut": cut, "at": agent_log.seconds(meta["read_at"]) if meta else None,
                "real_tokens": meta["real_tokens"] if meta is not None and "real_tokens" in meta.keys() else None,
                "groups": [dict(g, by_name=sorted(g["by_name"].values(), key=lambda n: -n["tokens"]))
                           for g in sorted(groups.values(), key=lambda g: -g["tokens"])]}
    finally:
        conn.close()


HISTORY_ITEMS = 3000        # the most events `history` returns at once


def history(group: GroupId, channel: str, first_row: int, last_row: Optional[int] = None) -> Dict[str, Any]:
    """The channel's own events from row `first_row` to `last_row` (None: to its newest), in
    order, as `context` lists items: each one's type, size, time and text (at most
    TEXT_CHARS; `clipped` says how much more), at most HISTORY_ITEMS of them (`more` counts
    the rest) -- a task's messages, or those since the last task. To its newest, they end with
    the channel's pending events (`_pending`): what the model answered that no call has stored yet."""
    conn = store.group_db(group)
    if conn is None:
        return {"error": f"no database for gatherer {group!r}"}
    try:
        if not agent_log.channels_kept(conn):
            return dict(agent_log.NOTHING_YET)
        top = last_row if last_row is not None else 2 ** 62
        where = f"ifnull(e.{agent_log.CHANNEL}, '') = ? AND e.row_id >= ? AND e.row_id <= ? AND {agent_log.NOT_RECORD}"
        n = conn.execute(f"SELECT count(*) FROM events e WHERE {where}", (channel, first_row, top)).fetchone()[0]
        items: List[Dict[str, Any]] = []
        for r in conn.execute(
                "SELECT e.row_id, t.name AS type, e.tokens, e.text, e.payload_json, e.inserted_at FROM events e "
                f"LEFT JOIN event_types t ON t.event_type_id = e.event_type_id WHERE {where} ORDER BY e.row_id LIMIT ?",
                (channel, first_row, top, HISTORY_ITEMS)):
            text = r["text"] if r["text"] else agent_log.readable(r["payload_json"])
            items.append({"row_id": r["row_id"], "name": r["type"] or "?", "tokens": r["tokens"] or 0,
                          "at": agent_log.seconds(r["inserted_at"]), "clipped": max(0, len(text or "") - view_parts.TEXT_CHARS),
                          "text": (text or "")[:view_parts.TEXT_CHARS]})
        if last_row is None:               # to its newest: what the model answered since, no call has carried yet
            items += _pending(conn, channel, agent_log.tables(conn))
        return {"first_row": first_row, "last_row": last_row, "items": items, "more": max(0, n - len(items))}
    finally:
        conn.close()


def context(group: GroupId, read_id: int) -> Dict[str, Any]:
    """Every item read `read_id` put in the context, in the order the model got them: its
    group, name, size and text (at most TEXT_CHARS of it; `clipped` says how much more)."""
    conn = store.group_db(group)
    if conn is None:
        return {"error": f"no database for gatherer {group!r}"}
    try:
        meta, cut, items = _items(conn, read_id)
        ids = _preamble_ids(meta["preamble_json"]) if meta is not None and "preamble_json" in meta.keys() else []
        known = _preambles(conn, ids)
        preamble: List[Dict[str, Any]] = [{"position": None, "group": PREAMBLE, "name": known[i]["name"], "tokens": known[i]["tokens"],
                     "row_id": None, "made_id": None, "at": None, "text": known[i]["text"]} for i in ids if i in known]
        for it in preamble + items:
            it["clipped"] = max(0, len(it["text"]) - view_parts.TEXT_CHARS)
            it["text"] = it["text"][:view_parts.TEXT_CHARS]
        real = meta["real_tokens"] if meta is not None and "real_tokens" in meta.keys() else None
        counted = sum(it["tokens"] for it in preamble + items)
        return {"read_id": read_id, "cut": cut, "at": agent_log.seconds(meta["read_at"]) if meta else None,
                "basis": meta["basis"] if meta is not None else None, "real_tokens": real,
                "tokens": sum(it["tokens"] for it in items), "preamble": preamble,
                "not_counted": max(0, real - counted) if real else None, "items": items}
    finally:
        conn.close()


# ---------------------------------------------------------------- the context model's own model calls

LLM_SECONDS = 10.0          # how long the context model's call log is reused before it is read again (`CallLog`)


class CallLog:
    """The context model's call log (`llm_calls`), read at most every LLM_SECONDS: polling reads it often. `changed`: a call
    was logged (ag's notification), read again next time. One kept by the agent side (service.py's `build`)."""

    def __init__(self):
        self.lock, self.at, self.calls = threading.Lock(), 0.0, []

    def get(self):
        with self.lock:
            if time.time() - self.at > LLM_SECONDS:
                self.calls, self.at = llm_calls(), time.time()
            return self.calls

    def changed(self) -> None:
        with self.lock:
            self.at = 0.0


def llm_calls() -> List[Dict[str, Any]]:
    """The context model calls, as its call log keeps them (<home>/logs/llm): each one's
    purpose, model, start, seconds, tokens in and out, error, and the job it ran for when
    the worker named it (`job`: group, job, id, properties)."""
    out: List[Dict[str, Any]] = []
    for path in sorted(glob.glob(os.path.join(paths.llm_log_dir(), "*.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                rec: Dict[str, Any] = json.load(fh)
        except (OSError, ValueError):
            continue
        usage: Dict[str, Any] = rec.get("usage") or {}
        tin = usage.get("prompt_tokens", usage.get("input_tokens"))
        tout = usage.get("completion_tokens", usage.get("output_tokens"))
        out.append({"purpose": rec.get("purpose"), "model": rec.get("model"), "started": agent_log.seconds(rec.get("started")),
                    "seconds": rec.get("seconds"), "tokens_in": tin if isinstance(tin, int) else 0,
                    "tokens_out": tout if isinstance(tout, int) else 0, "error": rec.get("error"),
                    "job": rec.get("job") if is_object(rec.get("job")) else None})
    return out


def _belongs(call: Dict[str, Any], group: GroupId, channel: str, builds: List[Dict[str, Any]], checks: List[Dict[str, Any]]) -> bool:
    """Whether a model call was made for this agent: as its job says, else (a log from before
    jobs were named) by time -- within one of its builds, or one of its new-task checks."""
    job = call.get("job")
    if job:
        return job.get("gatherer") == group and (job.get("properties") or NO_OBJECT).get("channel") in (channel, None)
    t = call.get("started")
    if t is None:
        return False
    if call.get("purpose") == "boundary":
        return any(c["asked"] and c["asked"] - 1 <= t <= (c["decided"] or c["asked"]) + 1 for c in checks)
    return any(b["started"] and b["started"] - 1 <= t <= (b["finished"] or time.time()) + 1 for b in builds)


def _cost(model: Optional[str], tin: int, tout: int) -> Optional[float]:
    """The call's cost in USD by LiteLLM's price table, None when it has no price for the model."""
    if not model or "/" not in model or model.split("/", 1)[0] in ("codex", "claude-code"):
        return None
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")    # the price table it ships: no fetch
    os.environ.setdefault("LITELLM_LOG", "ERROR")
    try:
        import litellm
        a, b = litellm.cost_per_token(model=model, prompt_tokens=tin, completion_tokens=tout)
        return float(a) + float(b)
    except Exception:  # noqa: BLE001 - an unpriced model costs "unknown", not an error
        return None


def _llm_summary(calls: List[Dict[str, Any]]) -> Dict[str, Any]:
    by: Dict[str, Dict[str, Any]] = {}
    for c in calls:
        p = by.setdefault(c["purpose"] or "?", {"purpose": c["purpose"] or "?", "calls": 0, "tokens_in": 0,
                                                "tokens_out": 0, "seconds": 0.0, "errors": 0, "cost": 0.0,
                                                "unpriced": 0, "models": set()})
        p["calls"] += 1
        p["tokens_in"] += c["tokens_in"]
        p["tokens_out"] += c["tokens_out"]
        p["seconds"] += c["seconds"] or 0
        p["errors"] += 1 if c["error"] else 0
        p["models"].add(c["model"] or "?")
        cost = _cost(c["model"], c["tokens_in"], c["tokens_out"])
        if cost is None:
            p["unpriced"] += 1
        else:
            p["cost"] += cost
    rows: List[Dict[str, Any]] = [dict(p, models=sorted(p["models"]), seconds=round(p["seconds"], 1)) for p in by.values()]
    rows.sort(key=lambda p: -p["calls"])
    total = {k: sum(p[k] for p in rows) for k in ("calls", "tokens_in", "tokens_out", "errors", "cost", "unpriced")}
    return {"by_purpose": rows, "total": total,
            "calls": [{k: c[k] for k in ("purpose", "started", "seconds", "tokens_in", "tokens_out")} for c in calls]}
