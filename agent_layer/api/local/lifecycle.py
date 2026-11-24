"""The agent side's life in the dashboard's process, and what the Server's home read and streams still take of it
whole (DESIGN.md, "Transitional calls"): all transitional, gone once the agent layer has its own process (stage 7) and
pages are sent patches (stage 6). Each answers what JSON holds: nothing live -- the hub, a lock -- crosses.

    rings(since)             the changes rung on the agent layer's hub after a version, then each as it comes: what the
                             application's own hub, which its streams and apps wait on, is rung with (rings.py)
    start_watching()         ag followed: its notifications, the fallback check, an older gatherer's tables, the first
                             read; and `state`, in shadow mode (agent_layer/state/shadow.py): compared with each home read
    serve_at(url)            where agents' `ag actors` reach the dashboard
    listening()              how the home's changes are known, as the dashboard says when it starts
    shutdown()               everything of the agent side stopped, its feeds ended
    home_agents(app_record_types)
                             every group and its agents, as the home lists them, read with no change of groups half
                             made; the app records of those types of each group's instances (handed to `state`'s
                             shadow to compare, unchanged); then names queued for agents' terminals typed where a turn
                             is over
    start_options()          what a new agent can start with: permission modes, terminals, harnesses
    home_branches()          the agents' branches as the home lists them (files by their path in the project)
    tree_text(actor, where)  dashboard_ls: the dashboard as an agent walks it
    chat_view(agent, group)  what Chat shows of an agent
    snapshot(app_record_types)
                             the agents' part of the home as a page shows it without a server
"""

import sqlite3
import sys
import threading
from typing import Any, Dict, Iterator, List, Optional, Sequence

from agent_layer.coordination import groups
from agent_layer.log import data
from agent_layer.runtime import actions, launch, migrating, sessions
from agent_layer.state import live

from ..errors import Refused
from ..types import Ring, Version
from .parts import AgentParts
from .today import today_errors


class LifecycleCalls:
    parts: AgentParts

    def rings(self, since: Optional[Version] = None) -> Iterator[Ring]:
        """The agent layer's hub's changes after version `since` (None: from now on), each as it comes, until it shuts
        down (rings.py's `RingsHub.rings`). Over parts with no hub of rings -- the log's calls alone -- none ever."""
        rings = getattr(self.parts.hub, "rings", None)
        return rings(since) if rings is not None else iter(())

    def start_watching(self) -> None:
        parts = self.parts
        if not parts.live_updates:
            return
        parts.keeps_actions = not actions.ENABLED        # the reader's actions kept in the gatherers (actions.py)
        actions.ENABLED = True
        if parts.sessions is not None:                  # and the runtime's facts (facts.py): those of its start first,
            parts.sessions.record_stopped_at_start()    # and every session's from before facts were kept, once
            parts.sessions.keep_facts_of_all_once()
        parts.migrating = migrating.start(parts.hub.ring)  # an older gatherer's tables, once
        parts.listener = live.Listener(parts.hub)
        parts.fallback = live.Fallback(parts.hub)
        if parts.known is not None:                     # its agents all read once, now: a page's first read waits less
            threading.Thread(target=lambda: data.home([], parts.known), name="ag-home-first", daemon=True).start()
        self._follow_state()

    def _follow_state(self) -> None:
        """`state` followed beside today's status, in shadow mode (DESIGN.md, stage 4: agent_layer/state/shadow.py):
        what it says is compared with each home read, never shown. Should it fail, the dashboard goes on without it."""
        from agent_layer.state.follow import Follower
        from agent_layer.state.shadow import Shadow
        try:
            follower = Follower(keep=True, version=lambda: self.parts.hub.version)
            self.state_shadow = Shadow(follower)
            self.state_follower = follower.start(self.parts.hub)
        except Exception as exc:  # noqa: BLE001 - never in the dashboard's way
            self.state_follower = self.state_shadow = None
            print(f"dashboard: state not followed: {exc!r}", file=sys.stderr, flush=True)

    def serve_at(self, url: str) -> None:
        launch.DASHBOARD = url

    def listening(self) -> str:
        listener = self.parts.listener
        if listener is not None and listener.ok:
            return "ag's notifications"
        return f"a check of the files every {live.FALLBACK_SECONDS:g}s"

    def shutdown(self) -> None:
        parts = self.parts
        for part in (parts.listener, parts.fallback, parts.crew, parts.branches, self.state_follower):
            if part is not None:
                part.close()
        if hasattr(parts.hub, "rings"):                 # its feeds ended (rings.py)
            parts.hub.close()
        if parts.keeps_actions:
            actions.ENABLED = False
        if parts.sessions is not None:
            parts.sessions.close()

    def home_agents(self, app_record_types: Sequence[str] = ()) -> Dict[str, Any]:
        """Every group and its agents (data.py's `home`), as the agent layer reads them, with no change of groups half
        made (groups.py's `settled`: one being made waited for, up to SETTLE_SECONDS): what the application folds its
        own records into, which a change of groups brings along once it has told the application. With each group
        read, the records of `app_record_types` the app host kept of its instances, oldest first (`app_records`). Then
        a name held for an agent's terminal is typed there, once its turn is over (`_renames_due`). Refused: the
        dashboard's database stayed locked (sqlite's OperationalError), the home not read now."""
        started = self.parts.sessions
        shadow, bounds = self.state_shadow, None
        if shadow is not None:                          # where the log ends as it is read: what data.py may have seen
            try:
                bounds = shadow.bounds()
            except Exception as exc:  # noqa: BLE001 - the home is read all the same
                shadow.follower.say(f"state: not compared: {exc!r}")
        try:
            with groups.settled():
                home = data.home(started.list() if started is not None else [], self.parts.known, app_record_types)
        except sqlite3.OperationalError as exc:
            raise Refused(str(exc)) from exc
        if bounds is not None:                          # compared once the follower has caught up, in its thread
            try:
                shadow.offer(home, bounds)
            except Exception as exc:  # noqa: BLE001
                shadow.follower.say(f"state: not compared: {exc!r}")
        self._renames_due(home)
        return home

    def _renames_due(self, home: Dict[str, Any]) -> None:
        """Names queued for agents' terminals typed where a turn is over, of the agents the home lists."""
        started = self.parts.sessions
        if started is not None and started.renames:
            started.rename_due(agent["channel"] for group in home["gatherers"] for agent in group["agents"]
                               if agent.get("turn_over") and agent.get("status") not in (data.ASKING, data.RUNNING))

    def start_options(self) -> Dict[str, Any]:
        return {"permission_modes": list(sessions.PERMISSION_MODES), "terminals": sessions.TERMINALS,
                "harnesses": sessions.available()}

    def home_branches(self) -> List[Dict[str, Any]]:
        return self.parts.branches.listed() if self.parts.branches is not None else []

    def tree_text(self, actor: str, where: str) -> str:
        with today_errors():
            return self.parts.crew.tree_text(actor, where)

    def chat_view(self, agent: str, *, group: str) -> Dict[str, Any]:
        from agent_layer.log import chat_view
        started = self.parts.sessions
        return chat_view.of(group, agent, started.chat_row(agent) if started is not None else None)

    def snapshot(self, app_record_types: Sequence[str] = ()) -> Optional[Dict[str, Any]]:
        """The agents' part of a page with no server (data.py's `snapshot`): `home_agents`, every agent over time, its
        last read's contents. The application folds in its own (ag_dashboard/views/home.py)."""
        return data.snapshot(app_record_types)
