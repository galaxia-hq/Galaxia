"""What an agent asks of the others that only reads (the view, DESIGN.md "Step 19b"): `ag actors list | coordinators |
show | who`, and, for the application's own answers to `ag actors` (the list's folders), whom an asker reaches and the
agent a name names for it -- each a function of the agent layer's coordination (`coordination`: actors.py's Coordination), whose
Reacher says who reaches whom (coordination/reach.py).

    listed(coordination, actor, every)     the actors of its group, those not closed (`every`: all), each one's id, name,
                                   status, harness, directory, what it was last asked and its recap -- and the
                                   coordinator agents over it, the nearest first; a coordinator agent's: those its
                                   scope covers
    coordinators_of(coordination, actor)   the coordinator agents over the asker, the nearest first -- and, a coordinator
                                   agent's, those under it
    show(coordination, actor, ref)         one actor: that, what it said last, and the files its latest turn changed (`latest`)
    who(coordination, actor, path)         the actors that changed a file lately, the latest first (files.py's `writers`):
                                   those the asker reaches in full, any other by its id and group alone
    reach_of(coordination, actor), find(coordination, actor, ref, ownable)
                                   what the asker can name, and the agent `ref` names for it, for the application
    latest(group, channel, cwd)    of an agent's latest turn: what it was asked, what it said, what it is doing, the
                                   files it changed
    Records                        what coordination reads of agents from the view, handed to it where the agent
                                   layer is wired (service.py): a group's agents as the home lists them, some of them,
                                   an agent's latest turn
"""

import os
import time
from typing import Callable, Dict, List, Optional

from galaxia.agents.coordination import reach as reaching
from galaxia.agents.coordination.reach import Reach
from galaxia.agents.model import status as status_words
from galaxia.agents.model.agent import Listed
from galaxia.agents.store import db as store
from galaxia.agents.view import calls as readings, events, files, home as view_home
from galaxia.agents.model import event_types


WHO_SECONDS = 24 * 3600         # how far back `who` looks


def latest(group: str, channel: str, cwd: Optional[str]) -> dict:
    """Of the actor's latest turn, read from its events (events.py: the agent layer knows no turn -- its latest message
    that opens one, and what came after it): {turns (how many of its messages opened one), asked (that message's
    words), said (the last it said since), now (what it is doing: {kind: "call", id, text} for its latest call with no
    result yet, {kind: "thinking"}; None: neither), changed (the files its calls since changed, as ag's hook found them
    or, a call it did not check, as the call says: not in a temporary folder)}; {turns: 0} before its first."""
    conn = store.group_db(group)
    if conn is None:
        return {"turns": 0}
    try:
        opens = events.openings(conn, channel)
        if not opens:
            return {"turns": 0}
        got = events.page(conn, channel, after=opens[-1] - 1, skip=LATEST_SKIP, limit=events.MOST, preview=None,
                          cwd=cwd or "")
    finally:
        conn.close()
    asked = said = now = None
    changed: Dict[str, None] = {}
    touched, written = set(), []
    for e in got["events"]:
        if e["type"] == "file_touched":
            t = e["payload"] if isinstance(e["payload"], dict) else {}
            touched.add(t.get("call"))
            if t.get("how") in ("created", "modified", "deleted") and isinstance(t.get("path"), str) \
                    and not (e.get("reading") or {}).get("ags"):
                changed.setdefault(t["path"])
            continue
        if asked is None and e["row"] == opens[-1]:
            asked = e["properties"].get("words")
        for p in e["parts"]:
            kind = p.get("kind")
            if kind == "call":
                now = {"kind": "call", "id": p.get("id"), "text": (p.get("files") or {}).get("label") or p.get("label")}
                written.append((p.get("id"), (p.get("files") or {}).get("writes") or []))
            elif kind == "result" and (now or {}).get("id") == p.get("id"):
                now = None
            elif kind == "text" and p.get("role") == "assistant" and (p.get("text") or "").strip():
                said, now = p["text"], None
            elif kind == "thinking":
                now = {"kind": "thinking"}
    for cid, paths in written:                       # a call ag's hook did not check: the files it says it writes
        if cid not in touched:
            for path in paths:
                changed.setdefault(path)
    return {"turns": len(opens), "asked": asked, "now": now, "said": said,
            "changed": [p for p in changed if not readings.temporary(p)]}


#: What `_latest` reads none of: the model calls, the tasks' activity, an answer's pieces as they came.
LATEST_SKIP = (event_types.MODEL_CALL, event_types.TASK_ACTIVITY, event_types.REPLY_PART, event_types.REPLY_END)


def listed(coordination, actor: str, every: bool = False) -> dict:
    sc = coordination.reacher.reach(actor)
    me, over = sc.me, [a["channel"] for a in sc.over]
    shown = [a for a in sc.agents if every or a.get("status") != status_words.CLOSED or a["channel"] == me["channel"]
             or coordination.reacher.is_coordinator(a)]
    shown.sort(key=lambda a: (a["channel"] not in over, over.index(a["channel"]) if a["channel"] in over else 0,
                              -(a.get("last") or 0)))
    saved = {g: coordination.reacher.saved(g) for g in {a.get("group") or sc.g for a in shown}}
    return {"gatherer": sc.g, "you": me["channel"], "node": sc.label,
            "actors": [coordination.reacher.shown(a, me, saved[a.get("group") or sc.g]) for a in shown],
            "over": [coordination.reacher.shown(a, me) for a in sc.over], "closed": len(sc.agents) - len(shown)}


def coordinators_of(coordination, actor: str) -> dict:
    """The coordinator agents over the asker, the nearest first, and -- a coordinator agent's -- those under it."""
    sc = coordination.reacher.reach(actor)
    return {"you": sc.me["channel"], "node": sc.label,
            "over": [coordination.reacher.shown(a, sc.me) for a in sc.over],
            "under": [coordination.reacher.shown(a, sc.me) for a in sc.inside]}


def show(coordination, actor: str, ref: str) -> dict:
    sc = coordination.reacher.reach(actor)
    a = coordination.reacher.target(sc, ref)
    g = a.get("group") or sc.g
    got = latest(g, a["channel"], a.get("cwd"))
    return {**coordination.reacher.shown(a, sc.me, coordination.reacher.saved(g)),
            "said": reaching.clip(got.get("said"), reaching.SAID_CHARS),
            "asked": reaching.clip(reaching.unwrapped(got.get("asked")), reaching.SAID_CHARS)
            or coordination.reacher.shown(a, sc.me)["asked"],
            "turns": got.get("turns", 0), "now": got.get("now"), "changed": got.get("changed") or []}


def who(coordination, actor: str, path: str) -> dict:
    """The actors that changed the file lately: those the asker reaches, in full; any other, by its id and its group
    alone (`other`), nothing of its work -- so an actor in a conflict across groups can name it."""
    sc = coordination.reacher.reach(actor)
    path = (path or "").strip()
    if not path:
        raise reaching.CoordinationError("which file?")
    full = os.path.normpath(os.path.join(sc.me.get("cwd") or os.getcwd(), os.path.expanduser(path)))
    found = files.writers([os.path.dirname(full)], time.time() - WHO_SECONDS).get(os.path.basename(full), [])
    by = {a["channel"]: a for a in sc.agents}
    out = []
    for w in found:
        if w["channel"] in by:
            out.append({**coordination.reacher.shown(by[w["channel"]], sc.me), "how": w["how"], "at": w["at"]})
        elif not str(w.get("gatherer") or "").startswith(reaching.ALONE):
            out.append({"id": w["channel"], "channel": w["channel"], "group": w.get("gatherer"), "other": True,
                        "how": w["how"], "at": w["at"]})
    return {"path": full, "actors": out}


def reach_of(coordination, actor: str) -> dict:
    """What the asker can name, for the application: {gatherer, you, coordinator, label, agents: [each as `ag
    actors` shows it, with `started_as`, `group`, `coordinator` and `status`], over: [ids, the nearest first]}."""
    sc = coordination.reacher.reach(actor)
    return {"gatherer": sc.g, "you": sc.me["channel"], "coordinator": sc.coordinator is not None, "label": sc.label,
            "agents": [_plainly(coordination, a, sc) for a in sc.agents], "over": [a["channel"] for a in sc.over]}


def find(coordination, actor: str, ref: str, ownable: bool = False) -> dict:
    """The agent `ref` names for the asker (`_target`: `coordinator` the nearest over it), as `reach` lists one;
    `ownable`: never a coordinator agent, as saving and filing refuse one. CoordinationError for none."""
    sc = coordination.reacher.reach(actor)
    a = _ownable(coordination, sc, ref) if ownable else coordination.reacher.target(sc, ref)
    return _plainly(coordination, a, sc)


def _plainly(coordination, a: dict, sc: Reach) -> dict:
    s = a.get("session") or {}
    return {**coordination.reacher.shown(a, sc.me), "started_as": s.get("started_as"), "group": a.get("group") or sc.g,
            "coordinator": coordination.reacher.is_coordinator(a), "status": a.get("status"), "last": a.get("last")}


def _ownable(coordination, sc: Reach, ref: str) -> dict:
    a = coordination.reacher.target(sc, ref)
    if coordination.reacher.is_coordinator(a):
        raise reaching.CoordinationError("a coordinator agent is not saved or put in a folder: it stays over its scope")
    return a


class Records:
    """What coordination reads of agents, from the view (reach.py's `records`): the home's records of a group's agents
    (home.py's `group_agents`), of some of them (home.py's `actors`), an agent's latest turn (`latest`) -- each read
    with what `given()` says of the agent layer's other parts now (home.py's Given: the state follower, once it runs;
    the application's titles of groups). Made, and handed to coordination, where the agent layer is wired."""

    def __init__(self, given: Callable[[], "view_home.Given"] = lambda: view_home.NOTHING):
        self.given = given

    def group(self, group: str, rows: List[Listed]) -> List[dict]:
        return view_home.group_agents(group, rows, self.given())

    def of(self, group: str, channels, rows: List[Listed]) -> List[dict]:
        return view_home.actors(group, set(channels), rows, self.given())

    def latest(self, group: str, channel: str, cwd: Optional[str]) -> dict:
        return latest(group, channel, cwd)
