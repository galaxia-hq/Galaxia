"""What the agent layer calls back over its socket (DESIGN.md, "The socket"): the services the application registers as
it connects (client.py), each a named interface whose calls the daemon makes of it (agent_layer/daemon.py), and what
each call does while no application is connected.

    SERVICES             {name: Service}: "contributions" (contributions.py's ContributionsProvider),
                         "application" (application.py's Application) and "documents" (documents.py's Documents: the
                         files shared live, which agents' branches merge into by path)
    Service              a service: its interface, which of its calls go as events, which the application sends the
                         daemon as events, and each call's rule with no application (`away`)
    hints(service, call) the declared types of a call's parameters and answer, which its values are made again by
    serve(service, implementation, call, args)
                         a call back, as the application answers it: its arguments made their types, its answer plain

With no application connected, each call back does what its rule says (`away`):

    QUEUE      it answers nothing (a write, or the application told of a change): kept, in order, and told to the next
               application to connect before anything else (the daemon says it is ready only then)
    LAST       a read: the last answer seen to the same call with the same arguments, else the answer of no application
               (application.py's NoApplication: no titles, nothing saved, no tasks, no apps)
    NOTHING    the answer of no application, said in the daemon's log: an agent launched then is given no tools
    REFUSE     Refused: what only the application can do (start an app's agent)

Standard library only, but for AgentAPI's own.
"""

import functools
import inspect
import typing
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet

from .application import Application, NoApplication
from .contributions import NO_CONTRIBUTIONS, ContributionsProvider
from .documents import Documents, NoDocuments
from .errors import AgentAPIError
from .types import typed

QUEUE, LAST, NOTHING, REFUSE = "queue", "last", "nothing", "refuse"


@dataclass(frozen=True)
class Service:
    """A service the application registers (module doc)."""
    interface: type                                     # the Protocol whose methods are its calls
    away: Dict[str, str]                                # each call's rule with no application connected
    absent: Any                                         # what answers for no application (NOTHING's, LAST's default)
    events: FrozenSet[str] = frozenset()                # the calls the daemon makes as events (no answer)
    told: FrozenSet[str] = frozenset()                  # the events the application sends the daemon of this service
    told_args: Dict[str, Dict[str, Any]] = field(default_factory=dict)   # each one's arguments and their types


SERVICES: Dict[str, Service] = {
    # launch: as an agent is launched. listed: the application tells the daemon, as an event, each time one of its
    # tool servers lists its tools (the server by its url, when), which the daemon keeps and answers `listed` from.
    "contributions": Service(
        ContributionsProvider, away={"launch": NOTHING}, absent=NO_CONTRIBUTIONS,
        told=frozenset({"listed"}), told_args={"listed": {"url": str, "at": float}}),
    # reads and writes answered; groups_changed answered too, made under the change's lock (so the application answers
    # it without calling the daemon on anything that waits for that lock: `home_agents`); folders_closed an event.
    "application": Service(
        Application, absent=NoApplication(), events=frozenset({"folders_closed"}),
        away={"group_titles": LAST, "saved": LAST, "tasks": LAST, "runs_apps": LAST, "apps": LAST,
              "app_instances": LAST, "give_title": QUEUE, "save": QUEUE, "unsave": QUEUE, "start_app_agent": REFUSE,
              "groups_changed": QUEUE, "folders_closed": QUEUE}),
    # every call answered, made while the agent's branches hold their own lock (so the application answers without
    # calling the daemon back on the branches: its `settle` is made holding none of its documents' locks). With no
    # application, none is open: a branch merges into files on disk (documents.py's NoDocuments). Their errors keep
    # their kind across (wire.py's `failure`: DocumentError, Moved).
    "documents": Service(
        Documents, absent=NoDocuments(),
        away={"version": NOTHING, "read": NOTHING, "merge_branch": NOTHING, "settle_branch": NOTHING}),
}


@functools.lru_cache(maxsize=None)
def hints(service: str, call: str) -> Dict[str, Any]:
    """The declared types of `call`'s parameters and its answer ("return"), as its service's interface has them."""
    interface = SERVICES[service].interface
    method = getattr(interface, call, None)
    if method is None or call.startswith("_"):
        raise AgentAPIError(f"{service} has no call {call!r}")
    return typing.get_type_hints(method)


def calls(service: str):
    """The calls of a service: its interface's methods."""
    interface = SERVICES[service].interface
    return sorted(name for name, value in vars(interface).items() if callable(value) and not name.startswith("_"))


def arguments(kinds: Dict[str, Any], args: Dict[str, Any]) -> Dict[str, Any]:
    """`args`, as JSON gave them, each made its declared type again."""
    return {name: typed(kinds.get(name, Any), value) for name, value in args.items()}


def serve(service: str, implementation: Any, call: str, args: Dict[str, Any]) -> Any:
    """A call back of `service`, answered by the application's `implementation`: its answer. Its arguments go by the
    interface's names, and are handed on as the interface takes them -- by position, but for those only named -- as
    an implementation may name its own parameters otherwise."""
    if service not in SERVICES:
        raise AgentAPIError(f"no service {service!r}")
    made = arguments(hints(service, call), args)
    by_position, by_name = [], {}
    for name, parameter in list(inspect.signature(getattr(SERVICES[service].interface, call)).parameters.items())[1:]:
        if name not in made:
            continue
        if parameter.kind == inspect.Parameter.KEYWORD_ONLY:
            by_name[name] = made[name]
        else:
            by_position.append(made[name])
    method: Callable = getattr(implementation, call)
    return method(*by_position, **by_name)
