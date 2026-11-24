"""The reducer run over a home from its start, set beside data.py's status of each agent:

    python -m agent_layer.state.replay [--home H] [--group G] [--sessions] [--history N] [--seed S] [--show N]

prints how many agents agree with data.py now, and each disagreement (shadow.py's: the same StatusCode, a turn cut off
by its process's end being data.py's idle). Read-only: the reducer runs in memory (follow.py's Follower, keeping no
snapshot), every database is opened with sqlite's mode=ro, any other open of a file in the home or write to
dashboard.db is refused (`read_only`), and nothing is started.

    --sessions     the runtime's rows (dashboard.db's sessions, read) given to the reducer as the facts it would have
                   kept of them (facts.py: session_made, session_state), for a home from before the runtime kept them
    --history N    also N moments of the home's past: at a quiet moment of an agent -- after one of its events, with
                   none of its for longer than a while -- the reducer's status then set beside data.py's, read over a
                   copy, in memory, of that agent's events and calls up to then (ag's own tables of what runs now --
                   `_open`, `_builds`, `_withdrawn` -- left out, as the reducer has none of them); the runtime's rows
                   left out too, as they are now, not then

Only counts, statuses, rows and agents' ids are printed: none of any session's words.
"""

import argparse
import collections
import contextlib
import os
import random
import sqlite3
import sys
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple

from agent_layer.log import data, tail
from agent_layer.runtime import sessions
from home_kit import home, store

from . import shadow as shadows
from . import step as reducer
from .follow import Follower

QUIET = (1.0, 120.0, 1900.0)     # how long after an agent's event a moment of its past is looked at (`--history`)
MOMENTS = ("user_message", "agent_message", "tool_call", "tool_output", "model_call", "reply_part", "reply_end",
           "call_failed", "turn_stopped", "asked", "ask_settled", "task_started", "task_ended", "message_sent")


@contextlib.contextmanager
def read_only(root: str) -> Iterator[None]:
    """No write to the home while it lasts: dashboard.db's writes refused, and any database in `root` opened other than
    read-only (sqlite's mode=ro) refused -- each with sqlite3.OperationalError, which the readers take for nothing
    kept."""
    root = os.path.realpath(root)
    connect = sqlite3.connect

    def inside(path: str) -> bool:
        path = os.path.realpath(path)
        return path == root or path.startswith(root + os.sep)

    def guarded(database, *args, **kwargs):
        name = os.fspath(database) if not isinstance(database, str) else database
        if name.startswith("file:"):
            path, _, query = name[len("file:"):].partition("?")
            if path not in ("", ":memory:") and "mode=ro" not in query and "mode=memory" not in query and inside(path):
                raise sqlite3.OperationalError(f"replay: read-only ({path})")
        elif name != ":memory:" and inside(name):
            raise sqlite3.OperationalError(f"replay: read-only ({name})")
        return connect(database, *args, **kwargs)

    def refused(*_args, **_kwargs):
        raise sqlite3.OperationalError("replay: read-only (dashboard.db)")

    saved = store.write, store.transaction
    store.write = store.transaction = refused
    sqlite3.connect = guarded
    try:
        yield
    finally:
        sqlite3.connect = connect
        store.write, store.transaction = saved


def run(group: Optional[str] = None, with_sessions: bool = False, now: Optional[float] = None) -> Dict[str, Any]:
    """The reducer over the home (home_kit's HOME) from its start, set beside data.py's home read now: {compared,
    agree, disagreements: [shadow.py's lines], pairs: {(state, today): how many}, only_reducer, seconds}."""
    now = time.time() if now is None else now
    began = time.time()
    follower = Follower(keep=False)
    follower.catch_up(now)
    stored = sessions.stored()
    if with_sessions:
        given_facts(follower, stored, now)
    replayed = time.time() - began
    agents = []
    names = data.gatherer_names() + data.alone_names()
    for name in names:
        if group is not None and name != group:
            continue
        try:
            agents += [(name, a) for a in data.gatherer_actors(name, stored)]
        except sqlite3.Error as exc:
            print(f"replay: {name} not read: {exc}", file=sys.stderr)
    merged = home.merged()
    bounds = {source: follower.at_row(source) for source in tail.sources()}
    lines = shadows.Shadow(follower).compare({"merged": merged, "agents": agents}, bounds, now, throttle=False)
    listed = {(tail.HOME_SOURCE if merged else g, a["channel"]) for g, a in agents}
    only = [k for k, s in follower.agents().items() if reducer.listed(s) and k not in listed
            and (group is None or not merged)]
    return {"compared": len(agents), "agree": len(agents) - len(lines), "disagreements": lines,
            "pairs": collections.Counter((line["state"], line["today"]) for line in lines),
            "only_reducer": len(only), "seconds": replayed}


def given_facts(follower: Follower, stored: List[dict], now: float) -> None:
    """The runtime's rows given to the reducer as the facts it would have kept of them (module doc)."""
    merged = home.merged()
    for row in stored:
        key = (tail.HOME_SOURCE if merged else row["gatherer"], row["session_id"])
        made = data._seconds(row.get("created_at")) or 0.0
        changed = max(row.get("ended") or 0, row.get("kept") or 0) or made
        facts = [{"type": reducer.SESSION_MADE, "at": None, "agent": key[1],
                  "payload": {"at": made, "harness": row.get("harness"), "adopted": False}},
                 {"type": reducer.SESSION_STATE, "at": None, "agent": key[1],
                  "payload": {"at": changed, **{k: row.get(k) for k in ("status", "turns", "last_error", "kept", "ended")}}}]
        with follower.lock:
            for fact in facts:
                follower.states[key] = reducer.step(follower.states.get(key), fact)
                follower.where[key[1]] = key


# ---- moments of the past

def history(n: int, seed: int = 1, group: Optional[str] = None) -> Dict[str, Any]:
    """N quiet moments of agents' pasts (module doc): {compared, agree, disagreements: [{agent, row, after, type,
    state, today, today_reasons, state_reasons}], pairs}."""
    rng = random.Random(seed)
    merged = home.merged()
    wanted = None
    if group is not None and merged:                    # the group's agents now, in the home's one database
        conn = store.gatherer(group)
        try:
            wanted = data.members(conn, group) if conn is not None else set()
        finally:
            if conn is not None:
                conn.close()
    picked: Dict[str, List[tuple]] = {t: [] for t in MOMENTS}
    seen: Dict[str, int] = collections.Counter()
    for source in tail.sources():
        if group is not None and not merged and source != group:
            continue
        for moment in _quiet_moments(source, wanted):
            kind = moment[3]
            seen[kind] += 1
            reservoir = picked[kind]                    # each kind's moments, `n` of all of them in all
            size = max(1, n // len(MOMENTS))
            if len(reservoir) < size:
                reservoir.append(moment)
            else:
                j = rng.randrange(seen[kind])
                if j < size:
                    reservoir[j] = moment
    moments = sorted((m for kind in MOMENTS for m in picked[kind]), key=lambda m: (m[0], m[1], m[2]))   # by agent
    lines, compared = [], 0
    copies: Dict[Tuple[str, str], sqlite3.Connection] = {}
    try:
        for source, agent, row, kind, at, gap, state in moments:
            after = rng.choice([q for q in QUIET if q + 1.0 < gap] or [QUIET[0]])
            now = at + after
            mine = reducer.seen(state, state.memory, now)
            if not reducer.listed(mine):
                continue
            theirs = _then(copies, source, agent, row, now)
            if theirs is None:
                continue
            compared += 1
            code, today = mine.status, shadows.today(theirs)
            if shadows.agree(mine, code, today):
                continue
            lines.append({"agent": agent, "row": row, "after": after, "type": kind, "state": code.value,
                          "today": today.value if today else None, "today_reasons": shadows.today_reasons(theirs),
                          "state_reasons": shadows.state_reasons(mine, now)})
    finally:
        for conn in copies.values():
            conn.close()
    return {"compared": compared, "agree": compared - len(lines), "disagreements": lines,
            "pairs": collections.Counter((line["state"], line["today"]) for line in lines)}


def _quiet_moments(source: str, wanted: Optional[set]) -> Iterator[tuple]:
    """Each agent's events after which none of its came for a second at least: (source, agent, row, type, at, how
    long none came, its state then)."""
    states: Dict[str, reducer.Tracked] = {}
    last: Dict[str, tuple] = {}
    conn = tail.opened(source)
    if conn is None:
        return
    try:
        after = 0
        while True:
            events = tail.events_after(conn, after, 5000)
            for e in events:
                agent = e["agent"]
                if not agent or (wanted is not None and agent not in wanted):
                    continue
                before = last.get(agent)
                if before is not None and e["at"] is not None and before[4] is not None and e["at"] - before[4] >= 1.0:
                    yield before[:5] + (e["at"] - before[4],) + before[5:]
                states[agent] = reducer.step(states.get(agent), e)
                if e["type"] in MOMENTS:
                    last[agent] = (source, agent, e["row"], e["type"], e["at"], states[agent])
                else:
                    last.pop(agent, None)
            if events:
                after = events[-1]["row"]
            if len(events) < 5000:
                break
    finally:
        conn.close()
    for moment in last.values():
        if moment[4] is not None:
            yield moment[:5] + (float("inf"),) + moment[5:]


def _then(copies: Dict[Tuple[str, str], sqlite3.Connection], source: str, agent: str, row: int,
          now: float) -> Optional[dict]:
    """data.py's agent `agent` as it would have read it at `now`, its events up to `row` (module doc)."""
    conn = copies.get((source, agent))
    if conn is None:
        if len(copies) >= 4:                            # (a few agents' copies at a time)
            old = next(iter(copies))
            copies.pop(old).close()
        conn = copies[(source, agent)] = _copy(source, agent)
    for view in ("events", "_reads"):
        conn.execute(f"DROP VIEW IF EXISTS temp.{view}")
    conn.execute(f"CREATE TEMP VIEW events AS SELECT * FROM agent_events WHERE row_id <= {int(row)}")
    conn.execute(f"CREATE TEMP VIEW _reads AS SELECT * FROM agent_reads WHERE seconds(read_at) <= {float(now)!r}")
    try:
        agents = data._agents(conn, now, {agent})
    except sqlite3.Error as exc:
        print(f"replay: {agent} at {row} not read: {exc}", file=sys.stderr)
        return None
    if not agents:
        return None
    group = [{"name": source, "agents": agents, "last": None}]
    data._with_started(group, [], now)
    return group[0]["agents"][0]


def _copy(source: str, agent: str) -> sqlite3.Connection:
    """A database in memory holding the agent's events and calls, read from the source's (read-only), and nothing else
    of it: what a read put in a call (its items) is not there, nor ag's tables of what runs now."""
    conn = sqlite3.connect("file::memory:", uri=True)
    conn.row_factory = sqlite3.Row
    conn.create_function("seconds", 1, data._seconds, deterministic=True)
    conn.execute("ATTACH DATABASE ? AS real", (f"file:{home.db_path(source or 'home')}?mode=ro",))
    conn.execute("CREATE TABLE event_types AS SELECT * FROM real.event_types")
    conn.execute(f"CREATE TABLE agent_events AS SELECT * FROM real.events WHERE ifnull({data.CHANNEL}, '') = ?", (agent,))
    tables = {r[0] for r in conn.execute("SELECT name FROM real.sqlite_master WHERE type = 'table'")}
    if "_reads" in tables:
        conn.execute(f"CREATE TABLE agent_reads AS SELECT * FROM real._reads WHERE ifnull({data.CHANNEL}, '') = ?", (agent,))
    else:
        conn.execute("CREATE TABLE agent_reads (read_id INTEGER, read_at TEXT)")
    conn.execute("CREATE TABLE _read_items (read_id INTEGER, position INTEGER, row_id INTEGER, made_id INTEGER)")
    conn.execute("CREATE TABLE _made_items (made_id INTEGER, tokens INTEGER)")
    conn.commit()
    conn.execute("DETACH DATABASE real")
    return conn


# ---- the command

def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent_layer.state.replay", description=__doc__.split("\n\n")[0])
    parser.add_argument("--home", help="the home to read (default: AG_HOME, else ~/.ag)")
    parser.add_argument("--group", help="one group's agents only")
    parser.add_argument("--sessions", action="store_true", help="the runtime's rows given as its facts")
    parser.add_argument("--history", type=int, default=0, help="also this many moments of the past")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--show", type=int, default=50, help="the most disagreements printed of each (default 50)")
    args = parser.parse_args(argv)
    if args.home:
        home.HOME = os.path.abspath(os.path.expanduser(args.home))
    with read_only(home.HOME):
        now = time.time()
        got = run(args.group, args.sessions, now)
        print(f"now: {got['compared']} agents data.py lists, {got['agree']} agree "
              f"({_rate(got['agree'], got['compared'])}); the reducer read the log in {got['seconds']:.1f}s; "
              f"{got['only_reducer']} more it knows that data.py does not list")
        _print(got, args.show)
        if args.history:
            past = history(args.history, args.seed, args.group)
            print(f"\npast: {past['compared']} moments, {past['agree']} agree ({_rate(past['agree'], past['compared'])})")
            _print(past, args.show)
    return 0


def _rate(part: int, whole: int) -> str:
    return f"{100.0 * part / whole:.1f}%" if whole else "-"


def _print(got: Dict[str, Any], show: int) -> None:
    for (state, today), n in got["pairs"].most_common():
        print(f"  reducer {state} / data.py {today}: {n}")
    for line in got["disagreements"][:show]:
        print("   ", {k: line.get(k) for k in ("group", "agent", "row", "after", "type", "state", "today")},
              "today:", _short(line.get("today_reasons")), "reducer:", _short(line.get("state_reasons")))


def _short(reasons: Optional[dict]) -> dict:
    return {k: v for k, v in (reasons or {}).items() if v not in (None, False, 0, [], {})}


if __name__ == "__main__":
    sys.exit(main())
