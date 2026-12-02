"""Who calls the agent service, and as whom a call is answered (DESIGN.md, "One API, two kinds of caller"; "As built
(22.4b)"): the one place a call's caller is read. agent_api.json names two callers -- the platform, which may make every
call, and an agent (its shell's `galaxia actors`), which may make the calls of the group "actors" alone -- and utils/rpc
refuses a call its caller may not make (each op's `callers`). Here, the rest: an agent's call is answered as that agent.

    caller(hello, link)   the agent service's rpc `caller=`: a connection's hello read -- "platform", or "agent:<its
                          id>" (the id kept on the connection) -- as the interface's kinds of caller; none, for a hello
                          that names none (it may only ask whether the service answers: every call names its
                          callers); Refused for any other
    answering(request)    (a context manager) the call `request` asks answered as its caller: process.py's `_call`
    asker(actor)          the agent a `galaxia actors` call asks as: an agent caller's own id -- an `actor` given
                          besides refused, as no agent asks as another -- the platform's (or a call in this process,
                          with no caller: a test's, the in-process platform's), the one `actor` names

Who the caller is, is taken as its hello says it: the agent's id as its environment has it (its harness's session, else
GALAXIA_AGENT), never verified -- the not-enforced TODO of step 19b, which this is the one place to close (by the
caller's process, as the supervisor knows it, against the agent it runs).
"""

import contextlib
import contextvars
import re
from typing import Any, Dict, Generator, Optional, Tuple

from galaxia.agents.model.errors import Invalid, Refused
from galaxia.utils import rpc

PLATFORM, AGENT = "platform", "agent"
AGENT_PREFIX = AGENT + ":"
AGENT_ID = re.compile(r"[\w.:-]{1,200}")      # an agent's id as a hello names it (a session's, a thread's)
#: Of the call being answered (`answering`): its caller's kind, and an agent's id
_CALLER: "contextvars.ContextVar[Optional[Tuple[str, Optional[str]]]]" = contextvars.ContextVar("agent_service_caller",
                                                                                                default=None)


def caller(hello: Dict[str, Any], link: Any) -> Optional[str]:
    """A connection's caller, from its hello (module doc): PLATFORM, or AGENT with its id on the connection (its
    `data["agent"]`); None for a hello that names none -- one that asks whether the service answers (core/services'
    `ensure`, `galaxia status`: rpc's `ping`), which may make no call, every one naming its callers. Refused, the
    connection closed, for a hello that names another."""
    said = hello.get("caller")
    if said is None:
        return None
    if said == PLATFORM:
        return PLATFORM
    if isinstance(said, str) and said.startswith(AGENT_PREFIX) and AGENT_ID.fullmatch(said[len(AGENT_PREFIX):]):
        link.data["agent"] = said[len(AGENT_PREFIX):]
        return AGENT
    raise rpc.Refused(f"the agent service answers the platform, or an agent as `agent:<its id>`, not {said}")


@contextlib.contextmanager
def answering(request: Optional[Any]) -> Generator[None, None, None]:
    """The call `request` (utils/rpc's Request; None: one made in this process) answered as its caller."""
    if request is None:
        yield
        return
    kind = request.caller
    token = _CALLER.set((kind, request.link.data.get("agent") if kind == AGENT else None))
    try:
        yield
    finally:
        _CALLER.reset(token)


def calling() -> Tuple[str, Optional[str]]:
    """(the kind of caller of the call being answered, an agent caller's id): the platform's for a call made in this
    process."""
    return _CALLER.get() or (PLATFORM, None)


def asker(actor: Optional[str]) -> str:
    """The agent a `galaxia actors` call asks as (module doc). Refused: an agent naming another to ask as; Invalid: the
    platform naming none."""
    kind, agent = calling()
    if kind == AGENT:
        if actor is not None and actor != agent:
            raise Refused("an agent asks as itself: `actor` is the platform's to name")
        if not agent:
            raise Refused("which agent asks? Its hello names none")
        return agent
    if not actor:
        raise Invalid("which actor asks? `actor`: its id")
    return actor


__all__ = ["AGENT", "PLATFORM", "answering", "asker", "caller", "calling"]
