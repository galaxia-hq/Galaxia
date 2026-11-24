"""What the runtime did to an agent, kept in ag's log as events of its channel (DESIGN.md, "The agent layer": the
runtime reports what it did as events, and never decides status; `state` reads them). ag's policies read only their
own event types, so none of these reaches a model.

    session_made       harness, cwd, permission_mode, model, role, over, adopted: a session the runtime runs, made (or
                       one started elsewhere, taken in to be messaged: `adopted`)
    session_state      status, turns, last_error, kept, ended: its runtime row as it is now, each time one of these
                       changed -- status: starting | running (a headless turn) | idle (between headless turns) |
                       terminal (its terminal open) | stopped | failed; kept: when its process was ended to be resumed
                       (0: not); ended: when it was closed (0: not)
    session_discarded  a session that never started, forgotten

Each carries `at`, when it happened, and `seq`, its place among this process's facts. They are written by one thread,
in the order they happened, so ag's rows keep that order for a channel; a write that fails is a line in the dashboard's
log, never in the way of what the runtime does. Only a runtime that serves a page writes them (`actions.ENABLED`).
"""

import itertools
import queue
import threading
import time
from typing import Optional

from agent_layer.runtime import actions

SESSION_MADE, SESSION_STATE, SESSION_DISCARDED = "session_made", "session_state", "session_discarded"
FACTS = (SESSION_MADE, SESSION_STATE, SESSION_DISCARDED)
STATE_FIELDS = ("status", "turns", "last_error", "kept", "ended")

_order = itertools.count(1)
_waiting: "queue.Queue" = queue.Queue()
_writer: Optional[threading.Thread] = None
_writer_lock = threading.Lock()


def made(gatherer: str, channel: str, row: dict, adopted: bool = False) -> None:
    _put(gatherer, channel, SESSION_MADE, adopted=adopted,
         **{k: row.get(k) for k in ("harness", "cwd", "permission_mode", "model", "role", "over")})


def state(gatherer: str, channel: str, row: dict) -> None:
    _put(gatherer, channel, SESSION_STATE, **{k: row.get(k) for k in STATE_FIELDS})


def discarded(gatherer: str, channel: str) -> None:
    _put(gatherer, channel, SESSION_DISCARDED)


def _put(gatherer: Optional[str], channel: Optional[str], kind: str, **payload) -> None:
    if not actions.ENABLED or not gatherer or not channel:
        return
    event = actions._event(kind, seq=next(_order), **payload)
    _waiting.put((gatherer, channel, event))
    _ensure_writer()


def _ensure_writer() -> None:
    global _writer
    with _writer_lock:
        if _writer is None or not _writer.is_alive():
            _writer = threading.Thread(target=_write_all, name="runtime-facts", daemon=True)
            _writer.start()


def _write_all() -> None:
    while True:
        gatherer, channel, event = _waiting.get()
        try:
            actions.record(gatherer, channel, [event], wait=True)
        finally:
            _waiting.task_done()


def flushed(timeout: float = 10.0) -> bool:
    """Whether every fact put so far has been written (or given up on) within `timeout` seconds: for tests."""
    end = time.time() + timeout
    while _waiting.unfinished_tasks and time.time() < end:
        time.sleep(0.02)
    return not _waiting.unfinished_tasks
