"""Shadow mode (DESIGN.md, "Plan", stage 4): the reducer's status of each agent (step.py, run by follow.py) set beside
today's (data.py's `status`, as the home lists it, made a StatusCode: `today`) on each read of the home, and every
disagreement kept as one JSON line in <home>/logs/state-shadow.log -- nothing the page or `ag actors` sees changes.

    Shadow(follower)          compares after each of the follower's catch-ups (its `after`)
      bounds()                each source's newest row, taken just before the home is read: an agent the reducer has
                              read past it is not compared that time (data.py has not seen what it has)
      offer(home, bounds, now)  a read of the home (data.py's `home`), to compare once the follower has caught up
      compare(home, bounds, now) -> [line]   the disagreements now, each line as kept, the throttle aside

A line: {at, agent, group, state (the reducer's), today (data.py's, as a StatusCode), row (the reducer's last row of
the agent), read_to (its last row of the agent's database), today_reasons (what data.py's status came of: its turn
over, its latest activity and message, its process, how it stopped, its failing calls, what it asks, its background
tasks, its session's row), state_reasons (the same, as the reducer remembers it)}. A disagreement that lasts is kept
once, then again only once RELOG_SECONDS have passed or either status changed; one that ends is forgotten.

What counts as agreeing: the same StatusCode -- the reducer's STOPPED for a turn cut off by its process's end being
data.py's IDLE (it has no STOPPED: Esc is its IDLE with `stopped`, which `today` makes STOPPED).
"""

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from agent_layer.api.types import StatusCode
from agent_layer.log import tail
from home_kit import home as paths

from . import step as reducer

LOG = "state-shadow.log"
RELOG_SECONDS = 3600.0
TODAY = {"running": StatusCode.RUNNING, "idle": StatusCode.IDLE, "closed": StatusCode.CLOSED,
         "background": StatusCode.BACKGROUND, "asking": StatusCode.ASKING, "error": StatusCode.ERROR}


def today(agent: Dict[str, Any]) -> Optional[StatusCode]:
    """data.py's status of an agent (as the home lists it) as a StatusCode: running while its session starts is
    STARTING; idle after Esc (its `stopped`) STOPPED, and with its session failed FAILED."""
    code = TODAY.get(agent.get("status"))
    session = agent.get("session") or {}
    if code == StatusCode.RUNNING and session.get("status") == "starting":
        return StatusCode.STARTING
    if code == StatusCode.IDLE:
        if (agent.get("stopped") or {}).get("kind") == "interrupted":
            return StatusCode.STOPPED
        if session.get("status") == "failed":
            return StatusCode.FAILED
    return code


def agree(state: Optional[reducer.Tracked], code: Optional[StatusCode], today_code: Optional[StatusCode]) -> bool:
    if code == today_code:
        return True
    return code == StatusCode.STOPPED and state is not None and state.stopped == "closed" \
        and today_code == StatusCode.IDLE


def today_reasons(a: Dict[str, Any]) -> Dict[str, Any]:
    """What data.py's status of the agent came of (module doc)."""
    s = a.get("session") or {}
    failing = a.get("failing") or {}
    return {"status": a.get("status"), "turn_over": a.get("turn_over"), "last": a.get("last"), "said_at": a.get("said_at"),
            "alive": a.get("alive"), "holder": bool(a.get("holder")), "events": a.get("events"), "reads": a.get("reads"),
            "stopped": (a.get("stopped") or {}).get("kind"),
            "failing": {k: failing.get(k) for k in ("at", "attempts", "status", "retrying")} if failing else None,
            "asking": (a.get("asking") or {}).get("kind"), "background": len(a.get("background") or []),
            "session": {k: s.get(k) for k in ("status", "kept", "ended", "pid", "terminal", "since")} if s else None}


def state_reasons(s: reducer.Tracked, now: float) -> Dict[str, Any]:
    """What the reducer's status came of, as it remembers it."""
    m = s.memory
    trouble = reducer.failing(m)
    session = m.get("session")
    return {"turn_over": reducer.over(m), "last": reducer.last(m), "said_at": m.get("said_at"), "events": m.get("events"),
            "reads": m.get("reads"), "stopped": s.stopped, "hung_up": reducer.hung_up(m), "stop": (m.get("stop") or {}).get("how"),
            "failing": {k: trouble.get(k) for k in ("at", "attempts", "status", "retrying")} if trouble else None,
            "asks": len(m.get("asks") or {}), "tasks": len(m.get("tasks") or {}), "background": len(s.background),
            "session": {k: session.get(k) for k in ("status", "kept", "ended", "since")} if session else None,
            "now": now, "due": s.due}


class Shadow:
    def __init__(self, follower, path: Optional[str] = None):
        self.follower = follower
        self.path = path
        self.lock = threading.Lock()
        self.pending: Optional[Tuple[dict, Dict[str, int], float]] = None
        self.logged: Dict[Tuple[str, str], Tuple[tuple, float]] = {}   # (group, agent) -> (its statuses, when kept)
        follower.after.append(self.check)

    def log_path(self) -> str:
        return self.path or os.path.join(paths.HOME, "logs", LOG)

    @staticmethod
    def bounds() -> Dict[str, int]:
        """Each source's newest row, now."""
        out = {}
        for source in tail.sources():
            conn = tail.opened(source)
            if conn is None:
                continue
            try:
                out[source] = tail.newest_row(conn)
            finally:
                conn.close()
        return out

    def offer(self, home: Dict[str, Any], bounds: Dict[str, int], now: Optional[float] = None) -> None:
        """A read of the home (data.py's `home`), compared once the follower has caught up: only what is compared is
        taken of it, so the caller may change it."""
        agents = [(g.get("name"), {**a, "session": dict(a.get("session") or {})})
                  for g in home.get("gatherers") or [] for a in g.get("agents") or []]
        with self.lock:
            self.pending = ({"merged": bool(home.get("merged")), "agents": agents}, dict(bounds),
                            float(home.get("now") or now or time.time()))
        self.follower.wake()

    def check(self) -> None:
        with self.lock:
            pending, self.pending = self.pending, None
        if pending is None or not self.follower.caught_up:
            return
        home, bounds, now = pending
        lines = self.compare(home, bounds, now)
        if lines:
            os.makedirs(os.path.dirname(self.log_path()), exist_ok=True)
            with open(self.log_path(), "a", encoding="utf-8") as fh:
                for line in lines:
                    fh.write(json.dumps(line, default=str) + "\n")

    def compare(self, home: Dict[str, Any], bounds: Dict[str, int], now: float, throttle: bool = True) -> List[dict]:
        """The disagreements between the reducer and the home read at `now` (`home`: {merged, agents: [(group,
        agent)]}, as `offer` keeps it, or data.py's home), each as a line (module doc); `throttle`: those not kept
        lately only."""
        if "agents" not in home:
            home = {"merged": bool(home.get("merged")),
                    "agents": [(g.get("name"), a) for g in home.get("gatherers") or [] for a in g.get("agents") or []]}
        out, seen = [], set()
        for group, a in home["agents"]:
            source = tail.HOME_SOURCE if home["merged"] else group
            agent = a.get("channel")
            s = self.follower.agents().get((source, agent))
            if s is not None and s.memory.get("row", 0) > bounds.get(source, 0):
                continue                                # it has read what data.py had not
            mine = reducer.seen(s, s.memory, now) if s is not None else None     # what it says at the home's read
            code = mine.status if mine is not None and reducer.listed(mine) else None
            theirs = today(a)
            seen.add((group, agent))
            if agree(mine, code, theirs):
                self.logged.pop((group, agent), None)
                continue
            pair = (code.value if code else None, theirs.value if theirs else None)
            kept = self.logged.get((group, agent))
            if throttle and kept is not None and kept[0] == pair and now - kept[1] < RELOG_SECONDS:
                continue
            self.logged[(group, agent)] = (pair, now)
            out.append({"at": now, "agent": agent, "group": group, "state": pair[0], "today": pair[1],
                        "row": s.memory.get("row") if s is not None else None,
                        "read_to": self.follower.at_row(source), "today_reasons": today_reasons(a),
                        "state_reasons": state_reasons(mine, now) if mine is not None else None})
        for key in [k for k in self.logged if k not in seen]:
            del self.logged[key]                         # no longer listed
        return out
