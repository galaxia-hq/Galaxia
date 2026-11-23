"""Apps that start an agent of their own (app_kit/DESIGN.md step 8; a manifest's `[agent] start`): DocWriter, say, whose
menu entry makes a new instance in a folder and a new actor there to work with the user in it. Both ways in -- the page's
"+ ⋯" menu (/api/apps/start, api/apps.py) and the gatherer agent's `ag actors new --<app>` (coordination.py) -- come
here, so they make the same thing. Each reaches agents through AgentAPI (`agents`, the server's):

    start(agents, host, app, gatherer, cwd, harness, model=None, name=None)
        a new instance of `app` (app_host.py's `open`), in `cwd`; a new agent there (AgentAPI's `start`) whose role
        says whose it is, {"app": <name>, "key": <instance>} -- the page shows an app's actor by it -- attached to the
        instance before its harness starts, so the tool gateway gives it the app's tools, instructions and guard at
        launch (tool_gateway.py's `launch_args`); named once its gatherer has it (`name`, else the manifest's
        `[agent] name`) -> (its session, as the dashboard's table has it: AgentAPI's transitional `session`; the
        instance)

    role_of(session)   the app and instance a session's role names: {"app": name, "key": id}, or an app's own older
                       form, {"<name>": key} -- None for any other
    Messenger(agents)  what the app host is given to pass on an app's own messages to its agents (`send`: AgentAPI's,
                       the app its sender) and to start one of its own with a message (`start`), as Chat sends and as
                       `start` above makes one
    adopt_all(agents, host)   each session whose role names an app the host has (an app's actor from before it was
                       an app: DocWriter's, {"docwriter": key}) attached to that app's instance of that key -- made, if
                       it is not yet, on the session's folder (app_host.py's `adopt`): at the server's start, once
                       each (the host's events keep it). One whose role names an app no longer found, whose instance
                       another app took over (its manifest `replaces` the one gone: app_host.py's `_taken_over`), is
                       given that app's role first (AgentAPI's transitional `set_role`)
"""

import json
import os
import threading
import time
from typing import Optional, Tuple

import harness_kit
from agent_layer.api import AgentAPI, AgentAPIError, NotFound, StartSpec
from app_kit import AppError, Instance

from . import task_links

NAME_WAIT = 600.0           # how long a new actor's first call is waited for, to name it (its gatherer has it then)
NAME_EVERY = 2.0            # seconds between looks for it
NOT_AT_BOX = ("the agent's terminal is showing a dialog or question, or has unsent text. Nothing was sent. Try again "
              "later.")


def role(app: str, key: str) -> str:
    return json.dumps({"app": app, "key": key})


def role_of(s: dict) -> Optional[Tuple[str, str]]:
    """(app, instance id) of an app's actor: its role {"app": name, "key": id}, or {"<name>": key} (an app's actor
    from before it was an app, kept so: the host adopts it, app_host.py's `adopt`); None for any other session."""
    try:
        got = json.loads(s.get("role") or "null")
    except (TypeError, ValueError):
        return None
    if not isinstance(got, dict):
        return None
    if isinstance(got.get("app"), str) and isinstance(got.get("key"), str):
        return got["app"], got["key"]
    if len(got) == 1:
        (name, key), = got.items()
        if isinstance(key, str):
            return name, key
    return None


def adopt_all(agents: AgentAPI, host) -> None:
    """Each app's actor from before it was an app attached to its instance (module doc)."""
    if host is None:
        return
    for s in agents.sessions():
        got = role_of(s)
        if got is not None and got[0] not in host.apps:       # its app gone: taken over by another, if one took it
            try:
                now = host.moved(s["gatherer"], got[1])
            except Exception:  # noqa: BLE001 - one actor's trouble is not the others'
                now = None
            if now is not None and now != got[0]:
                agents.set_role(s["session_id"], role(now, got[1]))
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
        agent = agents.start(StartSpec(group=gatherer, cwd=cwd, harness=harness, model=model, permission_mode="auto",
                                       role=role(app, inst.id))).agent
    except AgentAPIError as exc:
        host.close_instance(gatherer, inst.id)
        raise AppError(str(exc)) from None
    if task_links.link(gatherer, inst.id, agent):                     # the app and its agent: one task (a group's
        host.attach(gatherer, inst.id, agent)                          # app: in none, its agent's to use anyway)
    said = name or m.agent.name.format(app=m.label, folder=os.path.basename(cwd.rstrip("/")) or cwd)
    threading.Thread(target=_name, args=(agents, gatherer, agent, said), name=f"ag-{app}-name", daemon=True).start()
    return agents.session(agent), inst


class Messenger:
    """An app's messages to its agents (app_host.py's `send_agent`, `start_agent`): AgentAPI's `send`, the app its
    sender -- typed into the agent's terminal as Chat sends a message, the terminal opened and the agent started if
    they are not."""

    def __init__(self, agents: AgentAPI):
        self.agents = agents

    def _started_here(self, channel: str) -> bool:
        """Whether the agent is one of the sessions started from the dashboard (AgentAPI's transitional `session`)."""
        try:
            self.agents.session(channel)
        except NotFound:
            return False
        return True

    def send(self, gatherer: str, channel: str, text: str, sender: Optional[str] = None) -> None:
        """The message to the agent, in its harness's own screen; one not started here taken in first (`send`'s
        `group`). Refused: 404, it could not be taken in; 409, its terminal could not take the message."""
        group = None if self._started_here(channel) else gatherer
        try:
            self.agents.send(channel, text, sender=sender, group=group, fullscreen=None)
        except AgentAPIError as exc:
            if group is not None and not self._started_here(channel):      # not taken in: no such agent to message
                raise AppError(f"{channel}: {exc}", 404) from None
            raise AppError(NOT_AT_BOX if "box" in exc.details else str(exc), 409) from None

    def start(self, host, instance: Instance, text: str, name: str, harness: Optional[str], model: Optional[str],
              cwd: str) -> str:
        try:
            agent = self.agents.start(StartSpec(group=instance.gatherer, cwd=cwd, model=model, permission_mode="auto",
                                                harness=harness or harness_kit.DEFAULT,
                                                role=role(instance.app, instance.id))).agent
        except AgentAPIError as exc:
            raise AppError(str(exc)) from None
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
