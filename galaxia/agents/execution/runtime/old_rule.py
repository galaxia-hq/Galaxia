"""The runs still on the old rule (DESIGN.md, "Step 32", 32.3a): agents.db's `old_rule`, execution's -- the agents whose
live run has no run token (run_tokens.py) because it started before runs were given one, each kept answered as it
says (run_tokens.check's "no token") until it ends or is started again with a token. Every other call made as an agent
with no token is refused.

ONCE, as the agent service first starts on this code (`take`: before it answers any call; `old_rule_taken` says it
was), each run that is live then and has no token is listed:
- **waiting** -- a run the agent service holds (a terminal, a headless process): started again with a token once its
  turn is over (`due`), its conversation kept;
- **kept** -- a run it does not hold, which it cannot start again: one started outside it (`galaxia <harness>` in a
  shell before 32.3a, another tool) that the home shows open -- at work, or idle and active within RECENT. It keeps the
  old rule until it ends: the home shows it closed, or nothing of it for RECENT; or until it is started with a token.
No run started later is ever listed: from then every run is given a token at its launch (the runner's, and
`galaxia <harness>`'s: launching.py's `named_run`).

STARTED AGAIN (`due`, every TICK seconds in the agent service): a waiting run whose turn is over -- the home says it
idle (or in error), not running, not asking (a permission, a question), not in the background (a command it waits
on), nothing queued for it, its process not starting, nothing typed into its terminal for QUIET seconds and no draft
in its box -- is put away (registry.py's `put_away`, as the platform puts away a run left unused: its process ended,
kept, shown Idle), and, where it had a terminal, that terminal started again at once, as it was (its size, its
screen), resuming its conversation with a token. A headless run's next message starts it again (its process is
started on a message). So a turn is never cut; a coordinator agent and a subagent are started again like any other,
their records untouched (its role, its lead). AT_ONCE at most are coming up at a time, one more each TICK: a home of
many runs from before is not sent a burst of resumes.

A terminal started again is **starting** until it is ready (its message box shows: drivers/terminal.py's `ready`) --
not done while it sits at a menu or a dialog its harness shows as it starts (an update it offers, a folder to trust):
then it is **asking**, "waiting on you: answer it in its Chat or its terminal", what it shows said, until it is answered
and ready (Chat answers a menu as its terminal does: AgentAPI's `answer`, the ask's `dialog:` id). One not
ready after START_WAIT is asking too (look at its terminal). Neither is on the old rule (its new run has a token).
Where its terminal cannot be started again, or ends as it starts, it is **failed**: not on the old rule (no run of it
is live: its next message or terminal starts one, with a token, or says why it can't). Each is listed, with why, so
the user can act.

A row goes once its agent is started with a token (run_tokens.mint), discarded, or -- waiting -- has no live run
any more (it ended on its own). `listed()` is what AgentAPI's `old_rule` answers: the CLI's `galaxia status` and the
Update card say it.
"""

import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

from galaxia.agents import db

TABLE, TAKEN = "old_rule", "old_rule_taken"
WAITING, KEPT, FAILED, STARTING, ASKING = "waiting", "kept", "failed", "starting", "asking"
#: those answered as they say with no token (`exempt`): a failed one has no live run, a starting or asking one a token
EXEMPT = (WAITING, KEPT)
TICK = 2.0                 # how often `due` looks, in the agent service
AT_ONCE = 2                # terminals started again and not ready yet, at most at a time (one more a TICK)
START_WAIT = 120.0         # a terminal started again not ready this long: asking (look at its terminal)
QUIET = 30.0               # a terminal typed into this recently is not started again yet (a draft in its box)
RECENT = 24 * 3600.0       # a run not held here, idle and active this recently, is taken as still open
#: the home's statuses of a run whose turn is over (model/status.py's IDLE, ERROR)
OVER = ("idle", "error")
#: what a run kept, not held by the agent service, is said to be
OUTSIDE = ("started outside Galaxia's agent service (`galaxia <harness>` in a shell, before run tokens): it can't be "
           "started again from here, so it keeps the old rule until it ends. Close it and start it again (from "
           "Galaxia, or `galaxia <harness> --resume <its id>`) to give it a token")

db.table(TABLE, """CREATE TABLE IF NOT EXISTS old_rule (
    agent       TEXT PRIMARY KEY,   -- the agent: its session's id (the runtime's), or its harness's (one outside it)
    group_name  TEXT NOT NULL,      -- its group, as the home listed it then
    state       TEXT NOT NULL,      -- waiting, kept, failed (module doc)
    why         TEXT NOT NULL DEFAULT '',
    since       TEXT NOT NULL       -- when it was listed, or its state last changed (UTC, ISO)
)""", actor="agent", merged=db.MOVE)
db.table(TAKEN, """CREATE TABLE IF NOT EXISTS old_rule_taken (
    at          TEXT NOT NULL       -- when the runs on the old rule were listed: once (`take`)
)""", discarded=False)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def taken(home: Optional[str] = None) -> bool:
    """Whether the runs on the old rule were listed (`take`): until then every run keeps the rule of before."""
    with db.reading(root=home) as conn:
        return conn is not None and db.has(conn, TAKEN) and \
            conn.execute("SELECT 1 FROM old_rule_taken LIMIT 1").fetchone() is not None


def take(waiting: Dict[str, str], kept: Dict[str, str], home: Optional[str] = None) -> bool:
    """The runs on the old rule listed, once (module doc): `waiting` and `kept`, {agent: its group}. Whether this was
    the time (False: listed before, nothing written)."""
    with db.transaction(TABLE, TAKEN, root=home) as conn:
        if conn.execute("SELECT 1 FROM old_rule_taken LIMIT 1").fetchone() is not None:
            return False
        at = _now()
        for agent, group in sorted(waiting.items()):
            conn.execute("INSERT OR REPLACE INTO old_rule (agent, group_name, state, why, since) VALUES (?, ?, ?, ?, ?)",
                         (agent, group, WAITING, "", at))
        for agent, group in sorted(kept.items()):
            if agent not in waiting:
                conn.execute("INSERT OR REPLACE INTO old_rule (agent, group_name, state, why, since) "
                             "VALUES (?, ?, ?, ?, ?)", (agent, group, KEPT, OUTSIDE, at))
        conn.execute("INSERT INTO old_rule_taken (at) VALUES (?)", (at,))
    return True


def rows(home: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every row: {agent, group, state, why, since}, oldest first."""
    with db.reading(root=home) as conn:
        if conn is None or not db.has(conn, TABLE):
            return []
        return [{"agent": r[0], "group": r[1], "state": r[2], "why": r[3], "since": r[4]} for r in conn.execute(
            "SELECT agent, group_name, state, why, since FROM old_rule ORDER BY since, agent")]


def exempt(home: Optional[str] = None) -> Set[str]:
    """The agents a call with no token is answered as (module doc): waiting and kept."""
    return {r["agent"] for r in rows(home) if r["state"] in EXEMPT}


def mark(agent: str, state: str, why: str = "", home: Optional[str] = None) -> None:
    with db.transaction(TABLE, root=home) as conn:
        conn.execute("UPDATE old_rule SET state = ?, why = ?, since = ? WHERE agent = ?", (state, why, _now(), agent))


def drop(agent: str, home: Optional[str] = None, conn: Any = None) -> None:
    """Its row gone (module doc): started with a token, discarded, or no run of it live. In `conn`'s transaction where
    given."""
    if conn is not None:
        if db.has(conn, TABLE):
            conn.execute("DELETE FROM old_rule WHERE agent = ?", (agent,))
        return
    with db.reading(root=home) as reading:
        if reading is None or not db.has(reading, TABLE):
            return
    with db.transaction(TABLE, root=home) as writing:
        writing.execute("DELETE FROM old_rule WHERE agent = ?", (agent,))


# ---------------------------------------------------------------- listed, once


def live_tokenless(held: Iterable[str], tokened: Set[str]) -> Set[str]:
    """Of the agents whose run the agent service holds (`held`), those whose run has no token."""
    return {a for a in held if a and a not in tokened}


def outside(home_agents: Iterable[Dict[str, Any]], started: Set[str], tokened: Set[str], now: float) -> Dict[str, str]:
    """The runs the home shows open that the agent service did not start (none of `started`, its table's) and that
    have no token: at work, or idle and active within RECENT -> {agent: its group}. `home_agents`: the home's agents,
    each {channel, group, status, last}."""
    out: Dict[str, str] = {}
    for a in home_agents:
        agent = str(a.get("channel") or "")
        if not agent or agent in started or agent in tokened:
            continue
        status = str(a.get("status") or "")
        if status == "closed":
            continue
        last = a.get("last")
        recent = isinstance(last, (int, float)) and now - float(last) <= RECENT
        if status in OVER and not recent:
            continue
        out[agent] = str(a.get("group") or "")
    return out


# ---------------------------------------------------------------- started again


class Due:
    """What `due` asks of the agent service, as it is there (process.py makes it): each a function, so a test stands in
    for any.

        held(agent)              -> {"terminal": bool, "cols", "rows", "fullscreen", "starting": bool, "queued": int,
                                     "typed": time or None} of its live run, or None: none live
        status(group, agent)     -> the home's record of it ({status, last, ...}), or None: not read now
        put_away(agent, before)  -> whether its run was put away (registry.py's)
        terminal(agent, cols, rows, fullscreen)
                                 its terminal started again (registry.py's `terminal`); SessionError: not
        tokened(agents)          -> those given a token (run_tokens.py's)
    """

    def __init__(self, held: Callable[[str], Optional[Dict[str, Any]]],
                 status: Callable[[str, str], Optional[Dict[str, Any]]], put_away: Callable[[str, float], bool],
                 terminal: Callable[[str, int, int, bool], Any], tokened: Callable[[Iterable[str]], Set[str]],
                 say: Callable[[str], None] = lambda text: None):
        self.held, self.status, self.put_away, self.terminal = held, status, put_away, terminal
        self.tokened, self.say = tokened, say


def due(d: Due, home: Optional[str] = None, now: Optional[float] = None) -> List[str]:
    """Each waiting run whose turn is over started again with a token -- AT_ONCE at most coming up at a time, one more
    a look -- each started one followed until it is ready, and each row whose run is no more dropped (module doc) ->
    the agents started again (or put away, headless) this time."""
    now = time.time() if now is None else now
    listed = rows(home)
    if not listed:
        return []
    tokened = d.tokened(r["agent"] for r in listed if r["state"] in EXEMPT)
    done: List[str] = []
    for r in listed:
        if r["state"] in (STARTING, ASKING):
            _coming_up(d, r, now, home)
    coming = sum(1 for r in rows(home) if r["state"] == STARTING)
    for r in listed:
        agent, state = r["agent"], r["state"]
        if state in EXEMPT and agent in tokened:     # started with a token meanwhile (mint drops it; a race's left)
            drop(agent, home)
            continue
        if state == WAITING:
            if coming >= AT_ONCE or done:
                continue                              # (one a look, AT_ONCE at most coming up)
            if _restarted(d, r, now, home):
                done.append(agent)
                coming += 1
        elif state == KEPT:
            record = d.status(r["group"], agent)
            if record is not None and _ended(record, now):
                drop(agent, home)
                d.say(f"{agent[:8]}: its run outside the agent service ended: no longer on the old rule")
    return done


def _since(r: Dict[str, Any]) -> float:
    try:
        return datetime.fromisoformat(str(r["since"])).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _coming_up(d: Due, r: Dict[str, Any], now: float, home: Optional[str]) -> None:
    """A terminal started again, followed (module doc): ready -- off the list; at a menu or a dialog, or not ready
    after START_WAIT -- asking; ended -- failed."""
    agent = r["agent"]
    run = d.held(agent)
    if run is None:
        mark(agent, FAILED, "its terminal ended as it started again with a run token: open it again, or send it a "
             "message, to start it", home)
        d.say(f"{agent[:8]}: its terminal ended as it started again")
        return
    asks = run.get("asks")
    if asks:
        why = f"waiting on you: answer it in its Chat or its terminal -- {asks}"
        if r["state"] != ASKING or r["why"] != why:
            mark(agent, ASKING, why, home)
            d.say(f"{agent[:8]}: started again with a run token, {why}")
        return
    if run.get("ready"):
        drop(agent, home)
        d.say(f"{agent[:8]}: started again with a run token and ready, its conversation resumed")
        return
    if r["state"] == STARTING and now - _since(r) > START_WAIT:
        mark(agent, ASKING, f"not ready {int(START_WAIT)} s after it started again with a run token: look at its "
             "terminal", home)


def _ended(record: Dict[str, Any], now: float) -> bool:
    last = record.get("last")
    stale = isinstance(last, (int, float)) and now - float(last) > RECENT
    return record.get("status") == "closed" or (record.get("status") in OVER and stale)


def _restarted(d: Due, r: Dict[str, Any], now: float, home: Optional[str]) -> bool:
    agent = r["agent"]
    run = d.held(agent)
    if run is None:                                   # it ended on its own: its next run is given a token
        drop(agent, home)
        return False
    if run.get("starting") or run.get("queued"):
        return False
    typed = run.get("typed")
    if isinstance(typed, (int, float)) and now - float(typed) < QUIET:
        return False
    record = d.status(r["group"], agent)
    if record is None or record.get("status") not in OVER:
        return False                                  # its turn not over: at work, asking, in the background
    if not d.put_away(agent, now - QUIET):
        return False                                  # something was done with it meanwhile: the next look
    if not run.get("terminal"):
        drop(agent, home)                             # headless: its next message starts it, with a token
        d.say(f"{agent[:8]}: put away to be given a run token; its next message resumes it")
        return True
    try:
        d.terminal(agent, int(run.get("cols") or 120), int(run.get("rows") or 32), bool(run.get("fullscreen")))
    except Exception as exc:  # noqa: BLE001 - said, and listed: its next message or terminal tries again
        why = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        _insert(agent, r["group"], FAILED, f"put away to be given a run token, but its terminal didn't start again: "
                f"{why}", home)
        d.say(f"{agent[:8]}: its terminal didn't start again with a token: {why}")
        return True
    _insert(agent, r["group"], STARTING, "", home)            # (its state says it: coming up in its terminal)
    d.say(f"{agent[:8]}: started again with a run token; followed until it is ready")    # (after: its launch's token
    return True                                                                          # took its row away)


def _insert(agent: str, group: str, state: str, why: str, home: Optional[str]) -> None:
    """Its row as `state` -- written again: the launch's token (run_tokens.mint) dropped it as it started."""
    with db.transaction(TABLE, root=home) as conn:
        conn.execute("INSERT OR REPLACE INTO old_rule (agent, group_name, state, why, since) VALUES (?, ?, ?, ?, ?)",
                     (agent, group, state, why, _now()))


__all__ = ["ASKING", "EXEMPT", "FAILED", "KEPT", "OUTSIDE", "STARTING", "WAITING", "Due", "drop", "due", "exempt",
           "live_tokenless", "mark",
           "outside", "rows", "take", "taken"]
