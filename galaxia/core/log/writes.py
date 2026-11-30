"""Writes by group: what the platform (apps' events and its records, after its capability check) and the agent layer
(its records, the runtime's facts, the platform's actions: galaxia/agents/log/writer.py) put in a group's log -- to the
home's log service (service.py), the group's database where core's home says (`log_db`). The types declared first,
once a process for each database; an event's type declared where it is not, and the properties it carries declared
on it (the service's `add_types`: the rule the agent layer's `events_of` had). A group with no database yet (before
its first agent's first call) is NoLog; a write the service could not be reached for says LOG_DOWN (the platform holds
it and tries again, the agent layer's writer tries again).

With no log service for the home (a test's platform with its agent layer in its own process; an agent layer with
none), written here by the log's own code (store.py), the doorbell rung after (doorbell.py), as `follow` would tell.
Standard library and galaxia.core alone.

    Writes(home)          .insert(group, events, properties, types, tag) -> rows   (NoLog, NotWritten, ValueError)
                          .has_log(group), .one_log()
    plain_type(t)         an event type as plain data: {"name", "properties": [{"name", "required", "identifies"}]}
"""

import json
import os
import sqlite3
import threading
from typing import Any, Dict, List, Optional, Sequence

from galaxia.core import home as homes
from galaxia.core.clients import log as log_client

NO_LOG = "no database for gatherer"
LOG_DOWN = "the log service does not answer"     # what a write it could not reach says: held and tried again (app_host)


class NoLog(LookupError):
    """The group has no log yet: its first agent's first event makes it."""


class NotWritten(RuntimeError):
    """The log refused the write, or the log service could not be reached: in its own words."""


def plain_type(t: Any) -> dict:
    if isinstance(t, dict):
        return t
    return {"name": t.name, "properties": [{"name": p.name, "required": bool(p.required),
                                            "identifies": bool(p.identifies)} for p in t.properties]}


class Writes:
    def __init__(self, home: str, ag_home: Optional[str] = None, service: Optional[bool] = None):
        """`home`: Galaxia's; `ag_home`: ag's in it (its ag/ by default: where the doorbell's listeners are);
        `service`: whether the home runs a log service to write through -- True: always (one down is LOG_DOWN, never
        written here), False: never, None: where its socket is."""
        self.home, self.ag_home, self.service = home, ag_home or os.path.join(home, "ag"), service
        self.declared: Dict[str, set] = {}          # database -> the types declared there by this process (as JSON)
        self.lock = threading.Lock()

    def one_log(self) -> bool:
        """Whether every group's log is the home's one database (core's home `log_db`)."""
        return os.path.isfile(os.path.join(self.ag_home, "context.db"))

    def has_log(self, group: str) -> bool:
        return os.path.exists(homes.log_db(self.home, group))

    def socket(self) -> Optional[str]:
        path = homes.log_socket(self.home)
        if self.service is not None:
            return path if self.service else None
        return path if os.path.exists(path) else None

    def insert(self, group: str, events: Sequence[Dict[str, Any]], properties: Optional[Dict[str, Any]] = None,
               types: Sequence[Any] = (), tag: Optional[Dict[str, Any]] = None,
               db: Optional[str] = None) -> List[Optional[int]]:
        """The events put in `group`'s log, each with `properties` beside its own (the call's win), `types` declared
        first -> each event's row (None: stored already)."""
        db = db or homes.log_db(self.home, group)
        if not os.path.exists(db):
            raise NoLog(f"{NO_LOG} {group}")
        given = dict(properties or {})
        evs = []
        for e in events:
            if not isinstance(e, dict) or not isinstance(e.get("type"), str) or not e["type"] or "payload" not in e:
                raise ValueError(f"not an event: {str(e)[:120]}")
            own = e.get("properties") if isinstance(e.get("properties"), dict) else {}
            evs.append({"type": e["type"], "id": e.get("id") or None, "payload": e["payload"],
                        **({"text": e["text"]} if isinstance(e.get("text"), str) else {}),
                        **({"tokens": e["tokens"]} if isinstance(e.get("tokens"), int) else {}),
                        "properties": {k: v for k, v in {**own, **given}.items() if v is not None}})
        try:
            json.dumps(evs)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"not JSON: {exc}") from None
        plain = [plain_type(t) for t in types]
        path = self.socket()
        if path is None:
            return self._here(db, (tag or {}).get("gatherer") or group, evs, plain, set(given))
        client = log_client.shared(path)
        try:
            with self.lock:
                done = self.declared.setdefault(db, set())
                todo = [t for t in plain if json.dumps(t, sort_keys=True) not in done]
            if todo:
                client.call("declare", db=db, types=todo, tag=tag or {"gatherer": group})
                with self.lock:
                    done.update(json.dumps(t, sort_keys=True) for t in todo)
            return client.call("insert", db=db, events=evs, add_types=True, given=sorted(given),
                               tag=tag or {"gatherer": group})["rows"]
        except log_client.LogRefused as exc:
            if "no database" in str(exc):
                raise NoLog(f"{NO_LOG} {group}") from None
            raise NotWritten(str(exc)) from None
        except log_client.LogDown as exc:
            raise NotWritten(f"{LOG_DOWN}: {exc}") from None

    def _here(self, db: str, group: str, evs: List[dict], types: List[dict], given: set) -> List[Optional[int]]:
        """No log service: written here, by the log's code, the doorbell rung after (module doc)."""
        from galaxia.core.log import doorbell, schema, store
        conn = sqlite3.connect(db, timeout=8, isolation_level=None)
        try:
            conn.execute("PRAGMA busy_timeout=8000")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("BEGIN IMMEDIATE")
            try:
                schema.create(conn)
                if types:
                    store.declare(conn, types)
                sp = store.spec(conn)
                wanted: Dict[str, dict] = {}
                for e in evs:
                    have = sp.types.get(sp.by_name[e["type"]], ("", {}))[1] if e["type"] in sp.by_name else None
                    missing = [k for k in e["properties"] if have is None or (k not in have and k not in given)]
                    if have is None or missing:
                        wanted.setdefault(e["type"], {}).update(dict.fromkeys(missing))
                if wanted:
                    store.declare(conn, [{"name": n, "properties": [{"name": k} for k in ps]} for n, ps in wanted.items()])
                    sp = store.spec(conn)
                rows = []
                for e in evs:
                    tid = sp.by_name[e["type"]]
                    values = store.values(sp, tid, e["properties"])
                    if e["id"] and store.stored(conn, sp, values, e["id"]):
                        store.revive(conn, sp, values, e["id"])
                        rows.append(None)
                        continue
                    raw = json.dumps(e["payload"], sort_keys=True, ensure_ascii=False)
                    text = e.get("text")
                    tokens = e.get("tokens") if isinstance(e.get("tokens"), int) else \
                        store.rough_tokens(raw if text is None else text)
                    rows.append(store.insert_row(conn, sp.names, (store.now(), e["id"], tid, raw, tokens, text, *values)))
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        except (sqlite3.Error, LookupError, TypeError, ValueError) as exc:
            raise NotWritten(f"{type(exc).__name__}: {exc}") from None
        finally:
            conn.close()
        last = max((r for r in rows if r is not None), default=None)
        if last is not None:
            for props in {json.dumps(e["properties"], sort_keys=True) for e in evs}:
                doorbell.ring(os.path.join(self.ag_home, "listeners"), group, "events", json.loads(props), last)
        return rows
