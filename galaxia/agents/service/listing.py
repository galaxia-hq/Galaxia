"""What an agent asks of the others that only reads (the view, DESIGN.md "Step 19b"): `galaxia actors list | coordinators |
show | who`, and, for the application's own answers to `galaxia actors` (the list's folders), whom an asker reaches and the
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
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from galaxia.agents.model.plain import NO_OBJECT, is_object
from galaxia.agents.coordination import reach as reaching
from galaxia.agents.coordination.reach import Reach
from galaxia.agents.model import status as status_words
from galaxia.agents.model.agent import GroupId, Listed
from galaxia.agents.model.home_agent import HomeAgent, LatestTurn
from galaxia.agents.store import db as store
from galaxia.agents.view import calls as readings, events, files, home as view_home
from galaxia.agents.model import event_types


WHO_SECONDS = 24 * 3600         # how far back `who` looks


def latest(group: GroupId, channel: str, cwd: Optional[str]) -> LatestTurn:
    """Of the actor's latest turn, read from its events (events.py: the agent layer knows no turn -- its latest message
    that opens one, and what came after it): {turns (how many of its messages opened one), asked (that message's
    words), said (the last it said since), now (what it is doing: {kind: "call", id, text} for its latest call with no
    result yet, {kind: "thinking"}; None: neither), changed (the files its calls since changed, as ag's hook found them
    or, a call it did not check, as the call says: not in a temporary folder)}; {turns: 0} before its first."""
    conn = store.group_db(group)
    if conn is None:
        return LatestTurn()
    try:
        opens = events.openings(conn, channel)
        if not opens:
            return LatestTurn()
        got = events.page(conn, channel, after=opens[-1] - 1, skip=LATEST_SKIP, limit=events.MOST, preview=None,
                          cwd=cwd or "")
    finally:
        conn.close()
    asked: Any = None
    said: Any = None
    now: Optional[Dict[str, Any]] = None
    changed: Dict[str, None] = {}
    touched: Set[Any] = set()
    written: List[Tuple[Any, Any]] = []
    for e in got["events"]:
        if e["type"] == "file_touched":
            t: Dict[str, Any] = e["payload"] if is_object(e["payload"]) else {}
            touched.add(t.get("call"))
            if t.get("how") in ("created", "modified", "deleted") and isinstance(t.get("path"), str) \
                    and not (e.get("reading") or NO_OBJECT).get("ags"):
                changed.setdefault(t["path"])
            continue
        if asked is None and e["row"] == opens[-1]:
            asked = e["properties"].get("words")
        for p in e["parts"]:
            kind = p.get("kind")
            if kind == "call":
                now = {"kind": "call", "id": p.get("id"), "text": (p.get("files") or NO_OBJECT).get("label") or p.get("label")}
                written.append((p.get("id"), (p.get("files") or NO_OBJECT).get("writes") or []))
            elif kind == "result" and (now or NO_OBJECT).get("id") == p.get("id"):
                now = None
            elif kind == "text" and p.get("role") == "assistant" and (p.get("text") or "").strip():
                said, now = p["text"], None
            elif kind == "thinking":
                now = {"kind": "thinking"}
    for cid, paths in written:                       # a call ag's hook did not check: the files it says it writes
        if cid not in touched:
            for path in paths:
                changed.setdefault(path)
    return LatestTurn(turns=len(opens), asked=asked, now=now, said=said,
                      changed=[p for p in changed if not readings.temporary(p)])


#: What `_latest` reads none of: the model calls, the tasks' activity, an answer's pieces as they came.
LATEST_SKIP = (event_types.MODEL_CALL, event_types.TASK_ACTIVITY, event_types.REPLY_PART, event_types.REPLY_END)


def listed(coordination: Any, actor: str, every: bool = False) -> Dict[str, Any]:
    sc = coordination.reacher.reach(actor)
    me, over = sc.me, [a.id for a in sc.over]
    shown = [a for a in sc.agents if every or a.status != status_words.CLOSED or a.id == me.id or a.coordinator]
    shown.sort(key=lambda a: (a.id not in over, over.index(a.id) if a.id in over else 0, -(a.last or 0)))
    saved = {g: coordination.reacher.saved(g) for g in {a.group or sc.g for a in shown}}
    return {"gatherer": sc.g, "you": me.id, "node": sc.label,
            "actors": [coordination.reacher.shown(a, me, saved[a.group or sc.g]) for a in shown],
            "over": [coordination.reacher.shown(a, me) for a in sc.over], "closed": len(sc.agents) - len(shown)}


def coordinators_of(coordination: Any, actor: str) -> Dict[str, Any]:
    """The coordinator agents over the asker, the nearest first, and -- a coordinator agent's -- those under it."""
    sc = coordination.reacher.reach(actor)
    return {"you": sc.me.id, "node": sc.label,
            "over": [coordination.reacher.shown(a, sc.me) for a in sc.over],
            "under": [coordination.reacher.shown(a, sc.me) for a in sc.inside]}


def show(coordination: Any, actor: str, ref: str) -> Dict[str, Any]:
    sc = coordination.reacher.reach(actor)
    a = coordination.reacher.target(sc, ref)
    g = a.group or sc.g
    got = latest(g, a.id, a.cwd)
    return {**coordination.reacher.shown(a, sc.me, coordination.reacher.saved(g)),
            "said": reaching.clip(got.said, reaching.SAID_CHARS),
            "asked": reaching.clip(reaching.unwrapped(got.asked), reaching.SAID_CHARS)
            or coordination.reacher.shown(a, sc.me)["asked"],
            "turns": got.turns, "now": got.now, "changed": got.changed or []}


def who(coordination: Any, actor: str, path: str) -> Dict[str, Any]:
    """The actors that changed the file lately: those the asker reaches, in full; any other, by its id and its group
    alone (`other`), nothing of its work -- so an actor in a conflict across groups can name it."""
    sc = coordination.reacher.reach(actor)
    path = (path or "").strip()
    if not path:
        raise reaching.CoordinationError("which file?")
    full = os.path.normpath(os.path.join(sc.me.cwd or os.getcwd(), os.path.expanduser(path)))
    found = files.writers([os.path.dirname(full)], time.time() - WHO_SECONDS).get(os.path.basename(full), [])
    by = {a.id: a for a in sc.agents}
    out: List[Dict[str, Any]] = []
    for w in found:
        if w["channel"] in by:
            out.append({**coordination.reacher.shown(by[w["channel"]], sc.me), "how": w["how"], "at": w["at"]})
        elif not str(w.get("gatherer") or "").startswith(reaching.ALONE):
            out.append({"id": w["channel"], "channel": w["channel"], "group": w.get("gatherer"), "other": True,
                        "how": w["how"], "at": w["at"]})
    return {"path": full, "actors": out}


def reach_of(coordination: Any, actor: str) -> Dict[str, Any]:
    """What the asker can name, for the application: {gatherer, you, coordinator, label, agents: [each as `ag
    actors` shows it, with `started_as`, `group`, `coordinator` and `status`], over: [ids, the nearest first]}."""
    sc = coordination.reacher.reach(actor)
    return {"gatherer": sc.g, "you": sc.me.id, "coordinator": sc.coordinator is not None, "label": sc.label,
            "agents": [_plainly(coordination, a, sc) for a in sc.agents], "over": [a.id for a in sc.over]}


def find(coordination: Any, actor: str, ref: str, ownable: bool = False) -> Dict[str, Any]:
    """The agent `ref` names for the asker (`_target`: `coordinator` the nearest over it), as `reach` lists one;
    `ownable`: never a coordinator agent, as saving and filing refuse one. CoordinationError for none."""
    sc = coordination.reacher.reach(actor)
    a = _ownable(coordination, sc, ref) if ownable else coordination.reacher.target(sc, ref)
    return _plainly(coordination, a, sc)


def _plainly(coordination: Any, a: HomeAgent, sc: Reach) -> Dict[str, Any]:
    return {**coordination.reacher.shown(a, sc.me), "started_as": a.started_as, "group": a.group or sc.g,
            "coordinator": a.coordinator, "status": a.status, "last": a.last}


def _ownable(coordination: Any, sc: Reach, ref: str) -> HomeAgent:
    a = coordination.reacher.target(sc, ref)
    if a.coordinator:
        raise reaching.CoordinationError("a coordinator agent is not saved or put in a folder: it stays over its scope")
    return a


class Records:
    """What coordination reads of agents, from the view (reach.py's `records`): the home's records of a group's agents
    (home.py's `group_agents`), of some of them (home.py's `actors`), an agent's latest turn (`latest`) -- each read
    with what `given()` says of the agent layer's other parts now (home.py's Given: the state follower, once it runs;
    the application's titles of groups). Made, and handed to coordination, where the agent layer is wired."""

    def __init__(self, given: Callable[[], "view_home.Given"] = lambda: view_home.NOTHING):
        self.given = given

    def group(self, group: GroupId, rows: List[Listed]) -> List[HomeAgent]:
        return as_home_agents(view_home.group_agents(group, rows, self.given()), rows)

    def of(self, group: GroupId, channels: Iterable[str], rows: List[Listed]) -> List[HomeAgent]:
        return as_home_agents(view_home.actors(group, set(channels), rows, self.given()), rows)

    def latest(self, group: GroupId, channel: str, cwd: Optional[str]) -> LatestTurn:
        return latest(group, channel, cwd)


def as_home_agents(records: List[Dict[str, Any]], rows: List[Listed]) -> List[HomeAgent]:
    """The home's records of some agents (home.py's: each with its session's row, `session`, where it was started
    here -- one of `rows`) as coordination reads them."""
    started = {r.agent.id: r.agent for r in rows}
    out: List[HomeAgent] = []
    for a in records:
        n, recap = a.get("name"), a.get("recap")
        out.append(HomeAgent(id=a["channel"], agent=started.get(a["channel"]) if a.get("session") else None,
                             harness=a.get("harness"), cwd=a.get("cwd"), status=a.get("status"),
                             name=(n.get("text") if is_object(n) else n) or None,
                             asked=a.get("last_user_message"), recap=recap.get("text") if is_object(recap) else None,
                             last=a.get("last"), role=a.get("role"), group=a.get("group")))
    return out
