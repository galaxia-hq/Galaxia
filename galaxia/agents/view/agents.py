"""Who exists (the view, DESIGN.md "Step 19b"): the agents the agent layer started, as AgentAPI's `session` and
`sessions` give them -- each with what its runtime holds of it now (its queue, its terminal, its process) -- the home's
groups, and what a new agent can run on here.

    sessions(registry)                 every agent started here, newest first
    session(registry, agent)           one of them; NotFound for one not started here
    group_names()                      the home's groups, by name (but those merged into another)
    has_calls(group, agent)            whether it has made a model call (its harness has saved it then)
    runs_under(group)                  the group ag runs a write of `group`'s under (an agent on its own's: the one it left)
    harnesses(), models(harness)       what a new agent can run on here, and a harness's models
    start_options()                    what a new agent can start with: permission modes, terminals, harnesses
    home_records(registry, group, agents)  those agents of the group as the home lists them, read for them alone

`registry` is the runtime's (runtime/registry.py's Sessions); None, where none runs (a page made with no server): no
agent started here.
"""

import sqlite3
from typing import Any, Dict, List, Sequence

from galaxia.agents import harnesses as kinds
from galaxia.agents.coordination import groups
from galaxia.agents.log import data
from galaxia.agents.model.errors import NotFound, Refused
from galaxia.agents.model.types import AgentId, Harness
from galaxia.agents.runtime import sessions as runtime


def sessions(registry) -> List[Dict[str, Any]]:
    """Every session started from the platform, newest first, as its table has it (the registry's `list`)."""
    return registry.list() if registry is not None else []


def session(registry, agent: AgentId) -> Dict[str, Any]:
    """The agent's session, as `sessions` lists it."""
    row = next((x for x in sessions(registry) if x["session_id"] == agent), None)
    if row is None:
        raise NotFound(f"no session {agent} started from the platform")
    return row


def group_names() -> List[str]:
    """The home's groups, by name (data.py's `gatherer_names`): each with a log or a config of its own, but those
    merged into another."""
    return data.gatherer_names()


def has_calls(group: str, agent: AgentId) -> bool:
    """Whether the agent has made a model call (sessions.py's `_has_calls`): its harness has saved it then."""
    return runtime._has_calls(group, agent)


def runs_under(group: str) -> str:
    """The group ag runs a write of `group`'s under (groups.py's `runs_under`): `group` -- or, an agent on its own's
    (`self:<id>`), the group it left: ag keeps a log for the home's groups alone."""
    return groups.runs_under(group)


def harnesses() -> List[Harness]:
    """Those a new session can run on here (sessions.py's `available`), as harness_kit knows each: its label,
    whether it runs in a terminal and headless; harness_kit's DEFAULT first, the one `start` takes for none."""
    out = []
    for name in sorted(runtime.available(), key=lambda n: n != kinds.DEFAULT):
        h = kinds.get(name)
        if h is not None:
            out.append(Harness(name=name, label=h.label or name, default=name == kinds.DEFAULT,
                               terminal=h.runs_in_terminal, headless=bool(h.headless)))
    return out


def models(harness: str) -> Dict[str, Any]:
    """As the harness lists them (sessions.py's `models`)."""
    return runtime.models(harness)


def start_options() -> Dict[str, Any]:
    return {"permission_modes": list(runtime.PERMISSION_MODES), "terminals": runtime.TERMINALS,
            "harnesses": runtime.available()}


def home_records(registry, group: str, agents: Sequence[AgentId]) -> List[Dict[str, Any]]:
    """The records of those agents of the group, each with its session, as the home lists them (data.py's
    `actors`): read for them alone."""
    try:
        return data.actors(group, set(agents), sessions(registry))
    except sqlite3.Error as exc:
        raise Refused(f"{group}'s records were not read: {exc}") from exc
