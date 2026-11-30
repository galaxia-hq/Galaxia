"""Who an agent reaches (DESIGN.md, "Step 19b": coordination): the asker found by its id, the agents it can name, and
the coordinator agents over and under it -- what every `ag actors` answer starts from (coordination/README: actors.py's
actions, watches.py's watches, and the view's reads, view/actors.py, are given one Reacher).

    Reacher(started, application, records)
        asker(actor)             (its group, the asker as an agent, its group's agents)
        reach(actor)             what it reaches (Reach): an actor -- its group's actors, and the coordinator agents
                                 whose scopes cover it, nearest first; a coordinator agent -- the agents its scope
                                 covers (of its group; on its own, of the groups it covers whole), and the coordinator
                                 agents whose scopes its own includes (under) or that include it (over)
        find(group, ref, agents), target(reach, ref), locate(reach, ref), nearest(reach, with_)
                                 the agent a reference names: an id or its start, a name, `coordinator`; in any group
                                 of the home; the coordinator agent of the smallest scope over the asker and others
        shown(agent, me, saved)  an agent as `ag actors` shows it
        scopes(rows)             every coordinator agent's scope (scopes.py's Scopes), each agent's group as the log
                                 has it now

`started`: the runtime's registry of agents; `application`: the application's side (what is saved, the apps);
`records`: what the reacher reads of agents, from the view, handed in where the agent layer is wired (service.py):
`group(group, rows)`, a group's agents as the home lists them; `of(group, channels, rows)`, some of them;
`latest(group, channel, cwd)`, an agent's latest turn (view/actors.py's Records). The doing side never imports the
view: it is given these.
"""

import json
import sqlite3
from typing import List, NamedTuple, Optional, Tuple

from galaxia.agents.coordination import messages as messaging, scopes
from galaxia.agents.coordination.errors import CoordinationError  # noqa: F401 - named here for the rest
from galaxia.agents.coordination.scopes import Scopes, alone as _alone
from galaxia.agents.model import roles, status as status_words
from galaxia.agents.runtime import sessions
from galaxia.agents.store import groups as store_groups, placement, scopes as kept_scopes


COORDINATOR = sessions.COORDINATOR
ASKED_CHARS = 300               # the most of what an actor was asked, in a list
SAID_CHARS = 1500               # the most of what it said last, in `show` and a watch's message
ALONE = "self:"                                     # an actor on its own's group of one (groups.py): no coordinator



class Reach(NamedTuple):
    """Who asks, and what it reaches (Coordination's `_reach`)."""
    g: str                          # the asker's group (a coordinator agent's over several groups: its own, `self:<id>`)
    me: dict                        # the asker, as an agent
    agents: List[dict]              # what it can name: it first, then the others (module doc), each with its `group`
    coordinator: Optional[str]      # the asker's id, a coordinator agent's; None for an actor
    scopes: Scopes                  # every coordinator agent's scope
    rows: List[dict]                # the platform's sessions
    over: List[dict]                # the coordinator agents over it, the nearest first
    inside: List[dict]              # a coordinator agent's: those under it

    @property
    def label(self) -> Optional[str]:
        """A coordinator agent's scope's label; None for an actor."""
        return self.scopes.of(self.coordinator).label if self.coordinator else None


def _said(label: str) -> str:
    return label if label == "everything" else json.dumps(label)


def none_over(sc: Reach, named: List[str], alone: bool = False) -> str:
    """Why no coordinator agent got a message (Coordination's `send`), and what to do then."""
    tell = "Tell the user about it here." if sc.coordinator else (
        "Stop changing what the conflict touches, and end your turn telling the user about it -- what it touches, the "
        "other actor's id, and how you found it: they can settle it, or start a coordinator agent over a folder that "
        "holds you both.")
    you = f"your scope {_said(sc.label or '')}" if sc.coordinator else "you"
    if not named:
        return f"No coordinator agent is over {you}: nothing was sent. " + (tell if sc.coordinator else (
            "If your work conflicts with another actor's, give its id (`--with <id>`) all the same, then: " + tell[0].lower() + tell[1:]))
    who = ("actor " + named[0]) if len(named) == 1 else "actors " + scopes._and(named)
    where = "one of you works on its own" if alone else "no coordinator agent's scope holds you all"
    return f"No coordinator agent is over {you} and {who}: {where}. Nothing was sent. {tell}"


def kept_as(a: dict, keys: dict) -> Optional[str]:
    """The channel the actor `a` is kept as, of {channel: ...} (saved, or filed): its own, else the one it was started
    under (a codex session's from before `ag --channel`, renamed to its thread since), as the page's `savedAs` finds it;
    None: not kept there."""
    started = (a.get("session") or {}).get("started_as")
    return a["channel"] if a["channel"] in keys else started if started and started in keys else None


def unwrapped(text: Optional[str]) -> Optional[str]:
    """A message as a list says it: one in an envelope, by whom it is from, then its words."""
    got = messaging.opened(text or "")
    if got is None:
        return text
    if got["from"] == "update":
        return f"(update) actor {got['id']} is done: {got['how']}"
    who = ("the coordinator agent" + (f" over {got['over']}" if got.get("over") else "")) \
        if got["from"] == "coordinator" else f"actor {got['id']}"
    return f"(from {who}) {got['text']}"


def name_of(a: Optional[dict]) -> Optional[str]:
    n = (a or {}).get("name")
    return (n.get("text") if isinstance(n, dict) else n) or None


def clip(text: Optional[str], chars: int) -> Optional[str]:
    if not text:
        return None
    text = str(text).strip()
    return text if len(text) <= chars else text[:chars].rstrip() + "…"


class Reacher:
    """Who reaches whom (module doc)."""

    def __init__(self, started, application, records):
        self.started, self.application, self.records = started, application, records

    def saved(self, group: str) -> dict:
        """{channel: when saved} of `gatherer`'s actors: the application's."""
        return self.application.saved(group)

    def label(self, app: str) -> str:
        got = self.application.apps().get(app)
        return got.label if got is not None else app

    def app_of(self, s: dict) -> Optional[str]:
        """The app whose actor the session is (its role, roles.py's `role_of`: DocWriter's), of the apps the
        application runs; else None."""
        got = roles.role_of(s)
        return got[0] if got and got[0] in self.application.apps() else None

    def scopes(self, rows: Optional[List[dict]] = None) -> Scopes:
        """Every coordinator agent's scope, as the store keeps them, and an agent's group as the log has it now (the
        home's one database's records), else as its session's row does."""
        rows = self.started.list() if rows is None else rows
        now_in, by_row = placement.groups_now(), {r["session_id"]: r["gatherer"] for r in rows}
        started = {r["started_as"]: r["session_id"] for r in rows if r.get("started_as")}

        def group_of(agent: str) -> Optional[str]:
            agent = started.get(agent, agent)
            return now_in.get(agent) or by_row.get(agent)
        return Scopes(rows, kept_scopes.every(), group_of)

    def asker(self, actor: str) -> Tuple[str, dict, List[dict]]:
        """(its group, the asker as an agent, the group's agents) for the actor whose id is `actor`: a whole id (or the
        one it was started under) among the sessions, then a whole id among the groups' agents (one not run here: in
        its group), and only then an id's start (`ag actors --as <start>`) -- as `find` and `locate` take them."""
        actor = (actor or "").strip()
        if not actor:
            raise CoordinationError("which actor asks? Run `ag actors` from an actor's shell: its harness says which "
                                    f"session it is (or set {sessions.ACTOR_VAR})")
        rows = self.started.list()
        row = next((r for r in rows if actor in (r["session_id"], r.get("started_as"))), None)
        now_in = placement.groups_now()          # an agent's whole id first (one not run here: in its group), then
        if row is None and actor not in now_in:  # its id's start (`ag actors --as`), where it names one session alone
            some = [r for r in rows if r["session_id"].startswith(actor) or (r.get("started_as") or "").startswith(actor)]
            row = some[0] if len(some) == 1 else None
        channel = row["session_id"] if row else actor
        for g in [row["gatherer"]] if row else [now_in[actor]] if actor in now_in else store_groups.group_names():
            try:
                agents = self.records.group(g, rows)
            except sqlite3.Error:
                continue
            mine = [a for a in agents if a["channel"] == channel] or [a for a in agents if a["channel"].startswith(channel)]
            if len(mine) == 1:
                return g, mine[0], agents
        raise CoordinationError(f"no actor {actor} in this platform's home ({sessions.home.GALAXIA})")

    @staticmethod
    def is_coordinator(a: dict) -> bool:
        return (a.get("session") or {}).get("role") == COORDINATOR

    def find(self, group: str, ref: str, agents: List[dict]) -> Optional[dict]:
        """The agent `ref` names among `agents`: an alias of a coordinator agent (the first among them; None for none),
        an id or its start, the id it was started under, or a name."""
        ref = (ref or "").strip()
        if not ref:
            raise CoordinationError("which actor? Give its id (`ag actors` lists them), or `coordinator` for the "
                                    "coordinator agent over you")
        if ref.lower() in messaging.ALIASES:
            return next((a for a in agents if self.is_coordinator(a)), None)

        def ids(a: dict) -> List[str]:
            return [x for x in (a["channel"], (a.get("session") or {}).get("started_as")) if x]
        exact = [a for a in agents if ref in ids(a)]
        if exact:
            return exact[0]
        starts = [a for a in agents if any(x.startswith(ref) for x in ids(a))]
        if len(starts) == 1:
            return starts[0]
        if len(starts) > 1:
            raise CoordinationError(f"{ref} starts {len(starts)} actors' ids: give more of it")
        named = [a for a in agents if name_of(a) and name_of(a).lower() == ref.lower()]
        if len(named) == 1:
            return named[0]
        raise CoordinationError(f"no actor {ref} " + ("in your scope" if any(self.is_coordinator(a) and a.get("you")
                                                                              for a in agents) else "in the group")
                                + (f" ({len(named)} have that name)" if named else ""))

    def reach(self, actor: str) -> Reach:
        """Who asks (`_asker`), and what it reaches (module doc): its group's actors, and the coordinator agents whose
        scopes cover it; a coordinator agent's, the actors its scope covers -- of its group, or, on its own, of the
        groups it covers whole -- and the coordinator agents whose scopes its own includes, or that include it. Each
        agent with its `group`, and a coordinator agent's with its scope's label (`over`)."""
        g, me, agents = self.asker(actor)
        rows = self.started.list()
        sc = self.scopes(rows)
        for a in agents:
            a.setdefault("group", g)
        s = me.get("session") or {}
        if s.get("role") == COORDINATOR:
            mine = sc.of(me["channel"])
            reach: List[dict] = []
            if _alone(g):                        # on its own: the agents of the groups its scope covers whole
                for x in sc.groups_read(me["channel"], store_groups.group_names()):
                    try:
                        reach += [{**a, "group": x} for a in self.records.group(x, rows)]
                    except sqlite3.Error:
                        continue
            else:                                # in a group: those of its group its scope covers
                reach = [a for a in agents if sc.covers(mine, a["channel"], g, (a.get("session") or {}).get("started_as"))]
            under, over = sc.under(me["channel"]), sc.above(me["channel"])
            reach = [a for a in reach if not self.is_coordinator(a) or a["channel"] in set(under)]
        else:
            over = sc.over(me["channel"], g, s.get("started_as"))
            reach = [a for a in agents if not self.is_coordinator(a)]
            under = []
        mine_ids = {a["channel"] for a in reach}
        by_id = {r["session_id"]: r for r in rows}
        extra = [self.agent_of(by_id[c], rows, agents) for c in over + under if c not in mine_ids and c in by_id]
        reach = [a for a in reach if a["channel"] != me["channel"]] + [a for a in extra if a is not None]
        for a in reach + [me]:
            if self.is_coordinator(a):
                a["over"] = sc.of(a["channel"]).label
        me["you"] = True
        found = {a["channel"]: a for a in reach}
        return Reach(g, me, [me] + reach, me["channel"] if s.get("role") == COORDINATOR else None, sc, rows,
                     [found[c] for c in over if c in found], [found[c] for c in under if c in found])

    def agent_of(self, row: dict, rows: List[dict], among: Optional[List[dict]] = None) -> Optional[dict]:
        """The session `row` as an agent, with its group: one of `among`, else read from its group."""
        found = next((a for a in among or [] if a["channel"] == row["session_id"]), None)
        if found is not None:
            return found
        try:
            got = next((a for a in self.records.group(row["gatherer"], rows) if a["channel"] == row["session_id"]), None)
        except sqlite3.Error:
            got = None
        got = got or {"channel": row["session_id"], "session": row, "harness": row["harness"], "cwd": row["cwd"],
                      "status": status_words.IDLE, "role": row.get("role")}
        return {**got, "group": row["gatherer"]}

    def target(self, sc: Reach, ref: str) -> dict:
        """The agent `ref` names in the reach: a coordinator agent's alias, the nearest over the asker."""
        if (ref or "").strip().lower() in messaging.ALIASES:
            if not sc.over:
                raise CoordinationError(none_over(sc, []))
            return sc.over[0]
        return self.find(sc.g, ref, sc.agents)

    def sender(self, sc: Reach) -> dict:
        if self.is_coordinator(sc.me):
            return {"kind": "coordinator", "id": sc.me["channel"], "over": sc.scopes.of(sc.me["channel"]).label}
        return {"kind": "actor", "id": sc.me["channel"], "name": name_of(sc.me)}

    def shown(self, a: dict, me: Optional[dict] = None, saved: Optional[dict] = None) -> dict:
        """An actor as `ag actors` shows it -- by its whole id: a codex thread's opens with the time it was made, so
        codex actors started within a minute share their first characters (a command takes any start of an id that
        names one actor). With `saved` -- its group's (_saved) -- whether it is saved, and its folder: none here (the
        list's folders are the application's, which fills it in)."""
        s = a.get("session") or {}
        app = self.app_of(s)
        mark = {} if saved is None else {"saved": kept_as(a, saved) is not None, "folder": None}
        return {**mark, "id": a["channel"], "channel": a["channel"], "name": name_of(a) or (scopes.COORDINATOR_NAME if self.is_coordinator(a) else None),
                "status": a.get("status"), "harness": a.get("harness") or s.get("harness"), "cwd": a.get("cwd") or s.get("cwd"),
                "asked": clip(unwrapped(a.get("last_user_message")), ASKED_CHARS),
                "recap": clip((a.get("recap") or {}).get("text"), ASKED_CHARS),
                "last": a.get("last"), "you": bool(me) and a["channel"] == me["channel"],
                "gatherer_agent": self.is_coordinator(a),
                **({app: True, "app": {"name": app, "label": self.label(app)}} if app else {}),
                **({"over": a["over"]} if self.is_coordinator(a) and a.get("over") is not None else {}),
                **({"group": a["group"]} if a.get("group") else {})}

    def nearest(self, sc: Reach, with_: List[str]) -> dict:
        """The coordinator agent of the smallest scope over the asker and the actors `with_` names (module doc): one
        whose scope covers each of them -- a coordinator agent asking, includes its own scope -- the asker not."""
        named, others = [], []
        for ref in with_:
            ch, g, started_as = self.locate(sc, ref)
            if ch == sc.me["channel"]:
                raise CoordinationError("--with names you: give the other actor's id")
            named.append(ch)
            others.append((ch, g, started_as))
        me = sc.me["channel"]
        mine = sc.scopes.of(me) if sc.coordinator else None
        s = sc.me.get("session") or {}

        def holds(c: str) -> bool:
            scope = sc.scopes.of(c)
            if mine is not None:
                if not sc.scopes.includes(scope, mine):
                    return False
            elif not sc.scopes.covers(scope, me, sc.g, s.get("started_as")):
                return False
            return all(g is not None and sc.scopes.covers(scope, ch, g, started_as) for ch, g, started_as in others)
        c = sc.scopes.smallest(x for x in sc.scopes.coordinators if x != me and holds(x))
        if c is None:
            raise CoordinationError(none_over(sc, named, alone=any(g is None for _, g, _ in others)
                                               or (mine is None and _alone(sc.g))))
        found = next((a for a in sc.over if a["channel"] == c), None)
        if found is None:
            found = self.agent_of(sc.scopes.rows[c], sc.rows)
            found["over"] = sc.scopes.of(c).label
        return found

    def locate(self, sc: Reach, ref: str) -> Tuple[str, Optional[str], Optional[str]]:
        """(its channel, its group, the id it was started under) of the actor `ref` names, in any group of the home:
        one the asker reaches, else by its id or its start (placement.py's `groups_now`, the sessions started here)."""
        try:
            a = self.find(sc.g, ref, sc.agents)
        except CoordinationError:
            a = None
        if a is not None and not self.is_coordinator(a):
            return a["channel"], a.get("group") or sc.g, (a.get("session") or {}).get("started_as")
        where = dict(placement.groups_now())
        started = {r["session_id"]: r for r in sc.rows}
        for r in sc.rows:
            where.setdefault(r["session_id"], r["gatherer"])
        as_of = {r["started_as"]: r["session_id"] for r in sc.rows if r.get("started_as")}
        ch = as_of.get(ref) or (ref if ref in where else None)
        if ch is None:
            some = sorted({c for c in where if c.startswith(ref)} | {as_of[k] for k in as_of if k.startswith(ref)})
            if len(some) > 1:
                raise CoordinationError(f"{ref} starts {len(some)} actors' ids: give more of it")
            ch = some[0] if some else None
        if ch is None:
            raise CoordinationError(f"no actor {ref} in this home: give the other actor's id, as a file-change notice "
                                    "or `ag actors who <file>` names it")
        group = where.get(ch)
        return ch, None if str(group or "").startswith(ALONE) else group, (started.get(ch) or {}).get("started_as")
