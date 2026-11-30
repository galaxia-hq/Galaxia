"""The coordinator agents over the list's folders (the design "Coordinator agents over folders"): which one is over which
node of the tree (kept.py's `overs`; none, its group's), starting one, and what the agent layer is told of each: its
SCOPE (tree.py's `scope`), set through AgentAPI (`set_scope`) -- after every change of the folders and groups
(`follow`), and all of them at the platform's start (`follow_at_start`), so they never drift.

    node_of(row, overs)             a coordinator agent's node (tree.py's)
    by_node(agents)                 {node: its coordinator agent's session}: one a node, the first made
    start(agents, node, cwd, harness)   the coordinator agent over `node` ("all", "groups:<id>", "group:<name>" or a
                                    group's name, "folder:<id>"), started (with no message yet) if it has none: in its
                                    group -- one above groups on its own, run under a group under its node (AgentAPI's
                                    `start`, role COORDINATOR, `alone`) -- then its node kept and its scope set
    follow(agents)                  every coordinator agent's scope worked out from the tree now, and those that changed
                                    set (a repeat changes nothing; what the agent layer has asked of it once, then
                                    kept as they are set); one whose node is gone (its folder deleted) closed, once a
                                    platform's run -- it is over nothing now, and no message goes to it
    with_over(row)                  a session's row as the page reads it: its node beside it (`over`)
"""

import os
import sys
import threading
import time
from typing import Dict, List, Optional

from galaxia.agents.api import COORDINATOR, AgentAPIError, Refused, Scope, StartSpec

from .. import titles
from . import kept
from .tree import ALONE, Tree, above_groups, group_node, kind, node_of

_starting = threading.RLock()
_following = threading.RLock()  # one `follow` at a time: the tree read and the scopes set from it together, so the
#                                 last tree read is the one whose scopes stay (a folder change's, a start's, the start of
#                                 the platform's) -- never an older read's set after a newer one's (`_known` keeps it)
_closed: set = set()            # the coordinator agents closed for a node gone, by this platform's run
_known: Dict[tuple, tuple] = {}  # (id(agents), its home's agent database) -> (agents, {coordinator: its scope as the
#                                  agent layer has it}): read once (AgentAPI's `scopes`), then kept as this platform
#                                  sets them -- it alone sets them
START_TRIES = 60                # at the platform's start: tries to set every scope, while the agent side comes up
START_WAIT = 1.0                # seconds between them


def tree(agents) -> Tree:
    """The list's tree, read now, with the groups' titles the reader gave."""
    return Tree(agents.group_names(), titles.stored())


def crews(rows: List[dict]) -> List[dict]:
    """The coordinator agents among the sessions `rows`, the first made first."""
    return sorted((r for r in rows if r.get("role") == COORDINATOR), key=lambda r: r.get("created_at") or "")


def by_node(agents, rows: Optional[List[dict]] = None) -> Dict[str, dict]:
    """{node: its coordinator agent's session}, as the platform keeps them: one a node, the first made."""
    rows = agents.sessions() if rows is None else rows
    overs = kept.overs()
    out: Dict[str, dict] = {}
    for r in crews(rows):
        out.setdefault(node_of(r, overs), r)
    return out


def with_over(row: dict, overs: Optional[Dict[str, str]] = None) -> dict:
    """A session's row with the node its coordinator agent is over (None: its group's, or no coordinator agent)."""
    overs = kept.overs() if overs is None else overs
    return {**row, "over": overs.get(row.get("session_id") or "")}


def start(agents, node: str, cwd: Optional[str] = None, harness: Optional[str] = None) -> dict:
    """The coordinator agent over `node` (module doc), started if it has none -> its session (`with_over`). Refused: an
    actor on its own (no coordinator agent is over one), a node not there; or the agent layer's refusal."""
    node = str(node or "").strip()
    if node.startswith(ALONE):
        raise Refused("an actor on its own has no coordinator agent")
    node = node if kind(node) else group_node(node)
    t = tree(agents)
    if t.path(node) is None:
        raise Refused(f"no folder {node} in this home to put a coordinator agent over")
    above = above_groups(node)
    if above and not kept.merged():
        raise Refused("a coordinator agent over several groups needs the home's one database: run `ag home merge` "
                      "first")
    with _starting:
        rows = agents.sessions()
        row = by_node(agents, rows).get(node)
        if row is not None:
            return with_over(row)
        if not above:
            spec = StartSpec(group=t.group_of(node) or "", cwd=cwd or "", harness=harness or "", role=COORDINATOR)
        else:
            reads = t.reads(node)
            latest = sorted((r for r in rows if r["gatherer"] in reads and r.get("role") != COORDINATOR),
                            key=lambda r: r.get("created_at") or "", reverse=True)
            under = latest[0]["gatherer"] if latest else (reads or t.groups or [""])[0]   # the group latest at work
            if not under:
                raise Refused("no group in this home to run a coordinator agent under")
            spec = StartSpec(group=under, cwd=cwd or "", harness=harness or "", role=COORDINATOR, alone=True)
        agent = agents.start(spec).agent
        if kind(node) != "group":
            kept.set_over([agent], node)
        follow(agents)
    return with_over(agents.session(agent))


def follow(agents) -> Dict[str, Scope]:
    """Every coordinator agent's scope worked out from the tree now (tree.py's `scope`), and set where it differs from
    the agent layer's -> {agent: its scope}. One over a node no longer there is closed, once (module doc). One at a
    time (`_following`)."""
    with _following:
        return _follow(agents)


def _follow(agents) -> Dict[str, Scope]:
    rows = agents.sessions()
    mine = crews(rows)
    if not mine:
        return {}
    overs = kept.overs()
    nodes = {r["session_id"]: node_of(r, overs) for r in mine}
    member = {r["session_id"]: str(r.get("gatherer") or "") for r in mine}
    t = tree(agents)
    have = _had(agents)
    out: Dict[str, Scope] = {}
    for r in mine:
        c = r["session_id"]
        want = out[c] = t.scope(nodes[c], nodes, member, mine=c)
        if have.get(c) != want:
            try:
                agents.set_scope(c, want)
            except Exception:
                have.pop(c, None)                    # (not known now: asked again next time)
                raise
            have[c] = want
        if t.path(nodes[c]) is None and c not in _closed:
            _closed.add(c)
            try:
                if r.get("pid") or r.get("terminal"):
                    agents.stop(c)
            except AgentAPIError:
                pass
    return out


def _had(agents) -> Dict[str, Scope]:
    """The scopes the agent layer has (`_known`): asked of it the first time, for this AgentAPI on this home."""
    where = kept.agents_database()
    try:
        st = os.stat(where)
        key = (id(agents), where, st.st_dev, st.st_ino)
    except OSError:                                  # (no database yet: asked each time)
        return dict(agents.scopes())
    kept_for = _known.get(key)
    if kept_for is None or kept_for[0] is not agents:
        kept_for = _known[key] = (agents, dict(agents.scopes()))
    return kept_for[1]


def follow_at_start(agents) -> None:
    """Every scope set as the platform starts (`follow`), tried again while the agent side comes up; on a thread of its
    own, so the platform's start does not wait for it."""
    def run():
        for _ in range(START_TRIES):
            try:
                follow(agents)
                return
            except Exception as exc:  # noqa: BLE001 - tried again; said once it gives up
                last = exc
            time.sleep(START_WAIT)
        print(f"platform: the coordinator agents' scopes not set: {last!r}", file=sys.stderr, flush=True)
    threading.Thread(target=run, name="folders-scopes", daemon=True).start()
