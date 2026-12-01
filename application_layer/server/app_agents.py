"""Apps that start an agent of their own (DESIGN.md, "Apps: the platform"; a manifest's `[agent] start`): DocWriter, say, whose
menu entry makes a new instance in a folder and a new actor there to work with the user in it. Both ways in -- the page's
"+ ⋯" menu (/api/apps/start, api/apps.py) and the gatherer agent's `galaxia actors new --<app>` (coordination's actors.py) -- come
here, so they make the same thing. Each reaches agents through AgentAPI (`agents`, the server's):

    start(agents, host, app, gatherer, cwd, harness, model=None, name=None)
        a new instance of `app` (app_host.py's `open`), in `cwd`; a new agent there (AgentAPI's `start`), recorded as the
        instance's own (own_agents.py: the page shows an app's actor by it, as its role {"app": <name>, "key":
        <instance>}) and attached to the instance before its harness starts, so the tool gateway gives it the app's
        tools, instructions and guard at launch (tool_gateway.py's `contributions`); named once its gatherer has it
        (`name`, else the manifest's `[agent] name`) -> (its session, as the platform's table has it: AgentAPI's
        transitional `session`, its role said as the page reads it; the instance)

    role, role_of      an app's agent's role as the page reads it, and read back (own_agents.py's)
    Messenger(agents)  what the app host is given to pass on an app's own messages to its agents (`send`: AgentAPI's,
                       the app its sender) and to start one of its own with a message (`start`), as Chat sends and as
                       `start` above makes one
    taken_in()         as the server starts: the agent layer's own records of the agents apps started, from before the
                       platform kept them (folders/kept.py's `app_agents`), put in the platform's (own_agents.py's
                       `taken_in`) -- read once there, as nothing writes them since
    adopt_all(agents, host)   at the server's start (`taken_in` first): each session an app of the host started
                       attached to that app's instance -- made, if it is not yet, on the session's folder
                       (app_host.py's `adopt`), once each (the host's events keep it). One whose app is no longer
                       found, whose instance another app took over (its manifest `replaces` the one gone:
                       app_host.py's `_taken_over`), recorded as that app's first
"""

import json
import os
import sys
import threading
import time
from typing import Optional, Tuple

from galaxia.agents.api import AgentAPI, AgentAPIError, NotFound, StartSpec
from application_layer.server.app_backend import AppError, Instance

from . import own_agents, task_links
from .own_agents import role, role_of  # noqa: F401 - an app agent's role, as the page reads it

NAME_WAIT = 600.0           # how long a new actor's first call is waited for, to name it (its gatherer has it then)
NAME_EVERY = 2.0            # seconds between looks for it
NOT_AT_BOX = ("the agent's terminal is showing a dialog or question, or has unsent text. Nothing was sent. Try again "
              "later.")


def taken_in() -> None:
    """The agent layer's records of the agents apps started, from before the platform kept them (folders/kept.py's
    `app_agents`), put in the platform's (own_agents.py's `taken_in`) -- where it keeps none of the agent: read as the
    server starts, before its first read of the home, so every page shows such an agent by its role from the first."""
    from .folders import kept
    try:
        own_agents.taken_in(kept.app_agents())
    except Exception as exc:  # noqa: BLE001 - what was kept before is read again at the next start
        print(f"platform: the agents apps started, as the agent layer kept them, not read ({exc})", file=sys.stderr,
              flush=True)


def adopt_all(agents: AgentAPI, host) -> None:
    """Each app's agent attached to its instance (module doc), the agent layer's records from before read in first."""
    taken_in()
    if host is None:
        return
    for s in agents.sessions():
        got = own_agents.of(s["session_id"])
        if got is not None and got[0] not in host.apps:       # its app gone: taken over by another, if one took it
            try:
                now = host.moved(s["gatherer"], got[1])
            except Exception:  # noqa: BLE001 - one actor's trouble is not the others'
                now = None
            if now is not None and now != got[0]:
                own_agents.put(s["session_id"], now, got[1])
                got = (now, got[1])
        if got is None or got[0] not in host.apps:
            continue
        name, key = got
        try:
            host.adopt(name, s["gatherer"], key, s.get("cwd") or None, s["session_id"])
            if not task_links.link(s["gatherer"], key, s["session_id"]):     # in one task, if either is in none;
                host.detach(s["gatherer"], key, s["session_id"], by="access")   # else not its to use
        except Exception:  # noqa: BLE001 - one actor's trouble is not the others'
            pass


def start(agents: AgentAPI, host, app: str, gatherer: str, cwd: str, harness: str, model: Optional[str] = None,
          name: Optional[str] = None) -> Tuple[dict, Instance]:
    """A new instance of `app` and a new actor working with it (module doc)."""
    m = host.hosted(app).manifest
    if not m.agent.offered:
        raise AppError(f"{m.label} has no agent of its own. Open it and put an actor in its task.")
    cwd = os.path.realpath(os.path.abspath(os.path.expanduser((cwd or "").strip() or ".")))
    if not os.path.isdir(cwd):
        raise AppError(f"no directory {cwd}")
    inst = host.open(app, gatherer, cwd, {}, by="user")
    try:
        agent = agents.start(StartSpec(group=gatherer, cwd=cwd, harness=harness, model=model,
                                       permission_mode="auto")).agent
    except AgentAPIError as exc:
        host.close_instance(gatherer, inst.id)
        raise AppError(str(exc)) from None
    own_agents.put(agent, app, inst.id)                                # the instance's own agent
    if task_links.link(gatherer, inst.id, agent):                     # the app and its agent: one task (a group's
        host.attach(gatherer, inst.id, agent)                          # app: in none, its agent's to use anyway)
    said = name or m.agent.name.format(app=m.label, folder=os.path.basename(cwd.rstrip("/")) or cwd)
    threading.Thread(target=_name, args=(agents, gatherer, agent, said), name=f"ag-{app}-name", daemon=True).start()
    return own_agents.said(agents.session(agent)), inst


class Messenger:
    """An app's messages to its agents (app_host.py's `send_agent`, `start_agent`): AgentAPI's `send`, the app its
    sender -- typed into the agent's terminal as Chat sends a message, the terminal opened and the agent started if
    they are not."""

    def __init__(self, agents: AgentAPI):
        self.agents = agents

    def _started_here(self, channel: str) -> bool:
        """Whether the agent is one of the sessions started from the platform (AgentAPI's transitional `session`)."""
        try:
            self.agents.session(channel)
        except NotFound:
            return False
        return True

    def send(self, gatherer: str, channel: str, text: str, sender: Optional[str] = None) -> None:
        """The message to the agent, in its harness's own screen; one not started here taken in first (`send`'s
        `group`). Refused: 404, it could not be taken in; 409 ("busy": galaxia_interface's Busy), its terminal could not
        take the message now -- try again later."""
        group = None if self._started_here(channel) else gatherer
        try:
            self.agents.send(channel, text, sender=sender, group=group, fullscreen=None)
        except AgentAPIError as exc:
            if group is not None and not self._started_here(channel):      # not taken in: no such agent to message
                raise AppError(f"{channel}: {exc}", 404) from None
            raise AppError(NOT_AT_BOX if "box" in exc.details else str(exc), 409, kind="busy") from None

    def start(self, host, instance: Instance, text: str, name: str, harness: Optional[str], model: Optional[str],
              cwd: str) -> str:
        try:
            agent = self.agents.start(StartSpec(group=instance.gatherer, cwd=cwd, model=model, permission_mode="auto",
                                                harness=harness or "")).agent      # "": the default
        except AgentAPIError as exc:
            raise AppError(str(exc)) from None
        own_agents.put(agent, instance.app, instance.id)                   # the instance's own agent
        if task_links.link(instance.gatherer, instance.id, agent):            # the app and its agent: one task
            host.attach(instance.gatherer, instance.id, agent, by="app")
        threading.Thread(target=_name, args=(self.agents, instance.gatherer, agent, name),
                         name=f"ag-{instance.app}-name", daemon=True).start()
        self.send(instance.gatherer, agent, text, sender=instance.app)
        return agent


def _name(agents: AgentAPI, gatherer: str, agent: str, said: str) -> None:
    """The new actor named `said` once its gatherer has it (its first call: AgentAPI's transitional `has_calls`) -- a
    name is an event there (AgentAPI's `rename`, here alone: no harness named) -- else the list shows it by its first
    message, which an app's page may have written."""
    end = time.time() + NAME_WAIT
    while time.time() < end and not agents.has_calls(agent, group=gatherer):
        time.sleep(NAME_EVERY)
    try:
        agents.rename(agent, said, group=gatherer)
    except AgentAPIError:
        pass
