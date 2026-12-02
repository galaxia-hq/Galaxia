"""NOTIFICATIONS an app sends the user (galaxia_interface's manifest.NOTICE_TYPES): what one may say (`made`), and which
are open from an instance's records (`still_open`) -- as an agent's `asked` is open until its `ask_settled` -- kept
between reads of the home from what was written since (`Kept`), with where each instance sits: the platform's own
record of it (since step 22.4c; the agent layer's placement.py read it too before). Standard library, galaxia_app
and galaxia.core's home only."""

import json
import os
import secrets
import threading
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from galaxia_interface.manifest import (NOTICE_KEY_CHARS, NOTICE_TEXT_CHARS, NOTICE_TITLE_CHARS, NOTICE_TYPES,
                                        NOTICE_WHERE_BYTES, SHOWS)

from galaxia.core import home as homes

from .app_backend import AppError


def _line(text: Any, most: int, what: str, need: bool = False) -> str:
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise AppError(f"notify: {what} is text")
    said = " ".join(text.split())
    if need and not said:
        raise AppError(f"notify: a {what}, please")
    return said if len(said) <= most else said[:most - 1].rstrip() + "…"


def made(title: Any, text: Any = "", key: Any = None, show: Any = ("ag",), where: Any = None) -> dict:
    """An `app_notified` record's payload, after the host's checks: {id, key, title, text, show, where}. Its title
    and text one line each (cut to fit), `show` some of SHOWS -- where it pops up; none: only listed, as every one is
    -- `where` JSON of at most NOTICE_WHERE_BYTES."""
    shows = [show] if isinstance(show, str) else list(show or ())
    if not all(isinstance(x, str) and x in SHOWS for x in shows):
        raise AppError(f"notify: show is some of {', '.join(SHOWS)}")
    if key is not None and (not isinstance(key, str) or not key.strip() or len(key) > NOTICE_KEY_CHARS):
        raise AppError(f"notify: a key is text of at most {NOTICE_KEY_CHARS} characters")
    try:
        size = len(json.dumps(where))
    except (TypeError, ValueError):
        raise AppError("notify: where is JSON") from None
    if size > NOTICE_WHERE_BYTES:
        raise AppError(f"notify: where is at most {NOTICE_WHERE_BYTES} bytes of JSON")
    return {"id": secrets.token_hex(6), "key": key.strip() if key else None,
            "title": _line(title, NOTICE_TITLE_CHARS, "title", need=True),
            "text": _line(text, NOTICE_TEXT_CHARS, "text"),
            "show": [x for x in SHOWS if x in shows], "where": where}


def settled(which: Any, how: str) -> dict:
    """An `app_notice_settled` record's payload: {id} or {key} -- an id is 12 hex characters; else a key -- and `how`."""
    if not isinstance(which, str) or not which.strip():
        raise AppError("which notification: its id, or its key?")
    which = which.strip()
    is_id = len(which) == 12 and all(c in "0123456789abcdef" for c in which)
    return {("id" if is_id else "key"): which, "how": how}


def still_open(records: Iterable[Tuple[str, str, dict]],
               before: Optional[Dict[str, List[dict]]] = None) -> Dict[str, List[dict]]:
    """{instance: its open notifications, oldest first} from its records [(kind, instance, payload)], in order:
    each `app_notified` not settled since -- by its id, or its key -- nor taken the place of by a newer one of its key,
    its instance not closed since (`app_closed`). Each {id, key, title, text, show, where, at}. `before`: what was open
    before these records (its answer for those before them), from which they go on: the same answer as all of them read
    from the start."""
    out: Dict[str, List[dict]] = {i: list(ns) for i, ns in (before or {}).items()}
    for kind, inst, p in records:
        if not inst or not isinstance(p, dict):
            continue
        if kind == "app_closed":
            out.pop(inst, None)
        elif kind == "app_notified" and p.get("id") and p.get("title"):
            have = [n for n in out.get(inst, []) if not (p.get("key") and n.get("key") == p.get("key"))]
            have.append({k: p.get(k) for k in ("id", "key", "title", "text", "show", "where", "at")})
            out[inst] = have
        elif kind == "app_notice_settled":
            have = out.get(inst, [])
            out[inst] = [n for n in have
                         if not ((p.get("id") and n["id"] == p["id"]) or (p.get("key") and n.get("key") == p["key"]))]
    return {i: ns for i, ns in out.items() if ns}


def newest(notices: Sequence[dict]) -> Optional[float]:
    """When the newest of them came: what the reader's last look at the instance is compared with."""
    return max((n.get("at") or 0 for n in notices), default=0) or None


#: The host's records `Kept` reads: an instance's notifications and its close (views/home.py's NOTICE_RECORDS), and where
#: it is -- the group it was opened in, and one it moved to since (as the host's `_load` reads them).
OPENED, REGROUPED, CLOSED = "app_opened", "app_regrouped", "app_closed"
KEPT_TYPES = (*NOTICE_TYPES, CLOSED, OPENED, REGROUPED)


def logs_read(agent_home: dict) -> List[str]:
    """The groups of the agent layer's home `agent_home` (AgentAPI's `home_agents`) whose log it read: each not refused
    (its `error`), of a home whose log is there -- none before its first event (core's home.py `log_db`, as the host's
    writer asks it: galaxia/core/log/writes.py's `has_log`). The groups the page lists apps for."""
    home = agent_home.get("home")
    if not (isinstance(home, str) and os.path.exists(homes.log_db(home))):
        return []
    return [g["name"] for g in agent_home.get("gatherers") or () if "error" not in g]


class Kept:
    """Each group's apps' open notifications, kept between reads of the home (views/home.py's `home`): the host's records
    read on from the newest row read -- AgentAPI's `app_events`, once a read of the home: of the home's one database (each
    group's own, before one) -- so a read costs what was written since, not every notification ever sent, which a read
    of the agent layer's home carried whole (its `app_records`, before step 22.4c) and the page's list re-made on every
    change. Where each instance is comes from its records (`where`): the group it was opened in (`app_opened`), the one
    it moved to since (`app_regrouped`); in a database of one group's own, that group. Each
    instance's open ones go on from those before (`still_open`'s `before`). A database made again -- the newest record
    read no longer there as it was -- is read from its start; so is another home."""

    def __init__(self):
        self.lock = threading.Lock()
        self.home: Optional[tuple] = None                    # (home, merged) of what is kept
        self.read_to: Dict[str, tuple] = {}                  # a database ("": the home's one; else its group) ->
        #                                                      (the newest row read there, its type, when it was stored)
        self.where: Dict[str, str] = {}                      # instance -> its group
        self.app: Dict[str, Optional[str]] = {}              # instance -> its app
        self.open: Dict[str, List[dict]] = {}                # instance -> its open notifications

    def read(self, agents, agent_home: dict) -> None:
        """What was written since the last read, read: of the agent layer's home `agent_home` (AgentAPI's
        `home_agents`'s answer) -- its groups, whether it is the home's one database -- by `agents` (AgentAPI)."""
        merged = bool(agent_home.get("merged"))
        logs = logs_read(agent_home)
        with self.lock:
            if self.home != (agent_home.get("home"), merged):
                self._reset((agent_home.get("home"), merged))
            for db, group in ([("", logs[0])] if merged and logs else [] if merged else [(g, g) for g in logs]):
                self._read(agents, db, group, merged)

    def _reset(self, home: tuple) -> None:
        self.home, self.read_to, self.where, self.app, self.open = home, {}, {}, {}, {}

    def _forget(self, db: str, group: str, merged: bool) -> None:
        """What was read of the database `db` forgotten: the home's one, all of it; a group's own, its instances'."""
        if merged:
            return self._reset(self.home)
        self.read_to.pop(db, None)
        for inst in [i for i, g in self.where.items() if g == group]:
            self.where.pop(inst, None)
            self.app.pop(inst, None)
            self.open.pop(inst, None)

    def _read(self, agents, db: str, group: str, merged: bool) -> None:
        to = self.read_to.get(db)
        got = agents.app_events(group, KEPT_TYPES, after=to[0] - 1 if to else 0)
        if to:                                               # the newest read, as it was: else made again
            if not got or (got[0].row, got[0].type, got[0].at) != to:
                self._forget(db, group, merged)
                return self._read(agents, db, group, merged)
            got = got[1:]
        records: List[Tuple[str, str, dict]] = []
        for e in got:
            inst = (e.properties or {}).get("instance")
            if not inst:
                continue
            payload = e.payload if isinstance(e.payload, dict) else {}
            if not merged:
                self.where[inst] = group
            elif e.type == OPENED and isinstance(payload.get("instance"), dict) and payload["instance"].get("gatherer"):
                self.where[inst] = str(payload["instance"]["gatherer"])
            elif e.type == REGROUPED and inst in self.where and payload.get("group"):
                self.where[inst] = str(payload["group"])
            if e.type in (*NOTICE_TYPES, CLOSED):
                self.app[inst] = (e.properties or {}).get("app")
                records.append((e.type, inst, payload))
        if records:
            changed = {inst for _, inst, _ in records}
            got_open = still_open(records, {i: self.open[i] for i in changed if i in self.open})
            for inst in changed:
                self.open.pop(inst, None)
            self.open.update(got_open)
        if got:
            last = got[-1]
            self.read_to[db] = (last.row, last.type, last.at)

    def of(self, group: str) -> Dict[str, dict]:
        """The group's apps' open notifications, as `open_notices` has them of its records: {instance: {app, notices,
        last}}."""
        with self.lock:
            return {inst: {"app": self.app.get(inst), "notices": list(ns), "last": newest(ns)}
                    for inst, ns in self.open.items() if self.where.get(inst) == group}
