"""What the agent layer reads of the files an agent's calls touched, beside its events (DESIGN.md "Step 11b: the plan",
phase 3: a turn's files and commands are Chat's backend's to make, of the events and the calls' readings --
readings.py):

    image(group, row, call)     the image a call's result holds, as stored in its event
    writers(directories, since)    across the groups, who changed which files lately: what the Files app lists beside
                                   each file (AgentAPI's `writers`), and `galaxia actors who` (actors.py's `who`)
"""
import base64
import binascii
import json
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from galaxia.agents.model.plain import is_list, is_object
from galaxia.agents.organization import members as store_groups
from galaxia.core import home as paths
from galaxia.agents import log as agent_log
from galaxia.agents.knowledge.agents import placement
from galaxia.agents import db as store
from galaxia.agents.model.agent import GroupId
from galaxia.core.log import query  # the log's read schema: direct reads (step 19)
from galaxia.utils.files import who  # who changed which files lately, of the records read (the library's rules)

IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}

def image(group: GroupId, row_id: int, call_id: str) -> Optional[Tuple[Any, ...]]:
    """The image a call's result holds, as stored in event `row_id`: (media type, bytes), or None.
    Claude Code's {"type": "image", "source": {"media_type", "data"}}, or codex's input_image with a
    data URL."""
    conn = store.group_db(group)
    if conn is None:
        return None
    try:
        row = conn.execute("SELECT payload_json FROM events WHERE row_id = ?", (row_id,)).fetchone()
    finally:
        conn.close()
    try:
        payload = json.loads(row["payload_json"]) if row else None
    except (TypeError, ValueError):
        return None

    def found(value: Any, inside: bool) -> Optional[Tuple[Any, Any]]:
        if is_list(value):
            for v in value:
                got = found(v, inside)
                if got:
                    return got
        elif is_object(value):
            mine = inside or value.get("tool_use_id") == call_id or value.get("call_id") == call_id
            src = value.get("source")
            if mine and value.get("type") == "image" and is_object(src) and src.get("type") == "base64":
                return src.get("media_type"), src.get("data")
            url = value.get("image_url")
            if mine and value.get("type") == "input_image" and isinstance(url, str) and url.startswith("data:"):
                head, _, body = url.partition(",")
                return head[5:].split(";")[0], body
            for v in value.values():
                if is_list(v) or is_object(v):
                    got = found(v, mine)
                    if got:
                        return got
        return None

    got = found(payload, False)
    data = got[1] if got else None
    if not got or got[0] not in IMAGE_TYPES or not isinstance(data, str):
        return None
    try:
        return got[0], base64.b64decode(data, validate=False)
    except (ValueError, binascii.Error):
        return None


# ---------------------------------------------------------------- who changed which files lately (the Files app's list)

GUESS_SPAN = who.GUESS_SPAN     # how far back before `since` the records are read (the library's rule)


def writers(directories: List[str], since: float) -> Dict[str, List[Dict[str, Any]]]:
    """The actors that changed a file under any of `directories` since `since` (seconds), by the file's path from
    its directory: [{gatherer, channel, at, how}], each actor's latest change, the latest first -- what each tool call
    did on disk, as the file activity app records it (`file_touched`: before step 20, ag's hook's; an older group's
    `_touches`, copied there once). Read newest first, by the events' type, and only back to GUESS_SPAN before
    `since`: the events are in the order they came (copied ones, in theirs, before any that came after). Who of them
    is listed is the library's rule (galaxia/utils/files/who.py): a change no call of the actor's names, left out when
    another actor's call that names the file made it. By the paths' order, the same in every process (`who.writers`);
    the folders read in theirs, not as a set's hashing has them."""
    prefixes = sorted({d.rstrip("/") + "/" for d in directories})
    found: Dict[str, List[Dict[str, Any]]] = {}     # by path: its changes
    names = store_groups.group_names()
    for group in names[:1] if paths.merged() else names:        # the home's one database: read once
        conn = store.group_db(group)
        if conn is None:
            continue
        try:
            owner = {ch: g for g in names for ch in placement.members(conn, g) or ()} if paths.merged() else None
            kind = query.type_ids(conn, ["file_touched"]).get("file_touched")
            if kind is None:
                continue
            for r in conn.execute(f"SELECT {agent_log.CHANNEL} AS session, inserted_at, payload_json FROM events "
                                  "WHERE event_type_id = ? ORDER BY row_id DESC", (kind,)):
                at = agent_log.seconds(r["inserted_at"])
                if at is None or at < since - GUESS_SPAN:
                    break
                t = agent_log.parsed(r["payload_json"]) or {}
                path = t.get("path")
                if t.get("how") not in ("created", "modified", "deleted") or not isinstance(path, str):
                    continue
                mine = group if owner is None else owner.get(r["session"])    # its group's, in the one database
                if mine is not None and any(path.startswith(prefix) for prefix in prefixes):
                    found.setdefault(path, []).append({"gatherer": mine, "channel": r["session"], "at": at,
                                                       "how": t["how"], "named": t.get("named"),
                                                       "lines": who.touched_lines(t.get("detail"))})
        except sqlite3.Error:                       # being written, or not ag's: the next listing
            continue
        finally:
            conn.close()
    return who.writers(found, prefixes, since)


