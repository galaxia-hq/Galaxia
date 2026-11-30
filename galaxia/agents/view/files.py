"""What the agent layer reads of the files an agent's calls touched, beside its events (DESIGN.md "Step 11b: the plan",
phase 3: a turn's files and commands are Chat's backend's to make, of the events and the calls' readings --
readings.py):

    image(gatherer, row, call)     the image a call's result holds, as stored in its event
    writers(directories, since)    across the groups, who changed which files lately: what the Files app lists beside
                                   each file (AgentAPI's `writers`), and `ag actors who` (actors.py's `who`)
"""
import base64
import binascii
import json
import sqlite3
from typing import Dict, List, Optional, Tuple

from galaxia.agents.store import groups as store_groups
from galaxia.agents.store import home as paths
from galaxia.agents.store import log as agent_log
from galaxia.agents.store import placement
from galaxia.agents.store import db as store
from galaxia.core.log import query  # the log's read schema: direct reads (step 19)

IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}

def image(gatherer: str, row_id: int, call_id: str) -> Optional[tuple]:
    """The image a call's result holds, as stored in event `row_id`: (media type, bytes), or None.
    Claude Code's {"type": "image", "source": {"media_type", "data"}}, or codex's input_image with a
    data URL."""
    conn = store.gatherer(gatherer)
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

    def found(value, inside: bool):
        if isinstance(value, list):
            for v in value:
                got = found(v, inside)
                if got:
                    return got
        elif isinstance(value, dict):
            mine = inside or value.get("tool_use_id") == call_id or value.get("call_id") == call_id
            src = value.get("source")
            if mine and value.get("type") == "image" and isinstance(src, dict) and src.get("type") == "base64":
                return src.get("media_type"), src.get("data")
            url = value.get("image_url")
            if mine and value.get("type") == "input_image" and isinstance(url, str) and url.startswith("data:"):
                head, _, body = url.partition(",")
                return head[5:].split(";")[0], body
            for v in value.values():
                if isinstance(v, (list, dict)):
                    got = found(v, mine)
                    if got:
                        return got
        return None

    got = found(payload, False)
    if not got or got[0] not in IMAGE_TYPES or not isinstance(got[1], str):
        return None
    try:
        return got[0], base64.b64decode(got[1], validate=False)
    except (ValueError, binascii.Error):
        return None


# ---------------------------------------------------------------- who changed which files lately (the Files app's list)

GUESS_SPAN = 600.0          # seconds: how far apart another actor's change, its call naming the file, may be from a
                            # change no call of an actor's names, to be taken as the one that made it (`_made_by_another`)


def writers(directories: List[str], since: float) -> Dict[str, List[dict]]:
    """The actors that changed a file under any of `directories` since `since` (seconds), by the file's path from
    its directory: [{gatherer, channel, at, how}], each actor's latest change, the latest first -- what ag's hook found
    each tool call did on disk (every gatherer's `file_touched` events; an older gatherer's `_touches`, copied there
    once). Read newest first, by the events' type, and only back to GUESS_SPAN before `since`: the events are in the
    order they came (copied ones, in theirs, before any that came after). A change no call of the actor's names --
    the file changed while its command ran -- is left out when another actor's call that names the file made it
    (`_made_by_another`)."""
    prefixes = [d.rstrip("/") + "/" for d in set(directories)]
    found: Dict[str, List[dict]] = {}               # by path: its changes
    names = store_groups.gatherer_names()
    for gatherer in names[:1] if paths.merged() else names:        # the home's one database: read once
        conn = store.gatherer(gatherer)
        if conn is None:
            continue
        try:
            owner = {ch: g for g in names for ch in placement.members(conn, g)} if paths.merged() else None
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
                mine = gatherer if owner is None else owner.get(r["session"])    # its group's, in the one database
                if mine is not None and any(path.startswith(prefix) for prefix in prefixes):
                    found.setdefault(path, []).append({"gatherer": mine, "channel": r["session"], "at": at,
                                                       "how": t["how"], "named": t.get("named"),
                                                       "lines": _touched_lines(t.get("detail"))})
        except sqlite3.Error:                       # being written, or not ag's: the next listing
            continue
        finally:
            conn.close()
    out: Dict[str, Dict[tuple, dict]] = {}
    for path, changes in found.items():
        for c in changes:
            if c["at"] < since or _made_by_another(c, changes):
                continue
            key = (c["gatherer"], c["channel"])
            for prefix in prefixes:
                if path.startswith(prefix):
                    kept = out.setdefault(path[len(prefix):], {})
                    if key not in kept or c["at"] > kept[key]["at"]:
                        kept[key] = {"gatherer": c["gatherer"], "channel": c["channel"], "at": c["at"], "how": c["how"]}
    return {rel: sorted(by.values(), key=lambda w: -w["at"]) for rel, by in out.items()}


def _touched_lines(detail) -> Tuple[frozenset, frozenset]:
    """The lines a change took out and put in, by its `file_touched` detail (a change's hunks, a file made's lines):
    each stripped, a blank one left out. Neither: not known (a file not seen before, not text)."""
    d = detail if isinstance(detail, dict) else {}
    out, put = set(), set()
    for h in d.get("hunks") or []:
        if isinstance(h, dict):
            out.update(s.strip() for s in h.get("old") or [] if isinstance(s, str) and s.strip())
            put.update(s.strip() for s in h.get("new") or [] if isinstance(s, str) and s.strip())
    put.update(s.strip() for s in d.get("lines") or [] if isinstance(s, str) and s.strip())
    return frozenset(out), frozenset(put)


def _guessed(c: dict) -> bool:
    """Whether change `c` is one no call of its actor's names: the file changed while its command ran (`named`
    false; None, an older record's: not known, taken as named)."""
    return c.get("named") is not None and not c["named"]


def _made_by_another(c: dict, changes: List[dict]) -> bool:
    """Whether change `c`, one no call of its actor's names (`_guessed`), was another actor's: one whose call names
    the file made the same kind of change (a deletion, or else a change) at most GUESS_SPAN seconds from it, its
    lines holding `c`'s -- every line `c` took out among those it took out, every line `c` put in among those it
    put in (taken together, when several made it). Lines not known, on either side: the same kind of change is
    enough. A revert of another actor's change is its own: its lines are the other way round."""
    if not _guessed(c):
        return False
    deleted = c["how"] == "deleted"
    others = [o for o in changes if not _guessed(o) and (o["gatherer"], o["channel"]) != (c["gatherer"], c["channel"])
              and (o["how"] == "deleted") == deleted and abs(o["at"] - c["at"]) <= GUESS_SPAN]
    if not others:
        return False
    out, put = c["lines"]
    if not (out or put) or any(not (o["lines"][0] or o["lines"][1]) for o in others):
        return True
    return out <= frozenset().union(*(o["lines"][0] for o in others)) and put <= frozenset().union(*(o["lines"][1] for o in others))
