"""Who calls the agent service, and as whom a call is answered (DESIGN.md, "One API, two kinds of caller"; "As built
(22.4b)"; "Step 32", 32.2b): the one place a call's caller is read. agent_api.json names two callers -- the platform,
which may make every call, and an agent (its shell's `galaxia actors`), which may make the calls of the group "actors"
alone -- and utils/rpc refuses a call its caller may not make (each op's `callers`). Here, the rest: an agent's call is
answered as that agent.

    caller(hello, link)   the agent service's rpc `caller=`: a connection's hello read -- "platform", or "agent:<its
                          id>" with its run's token (`token`: GALAXIA_RUN_TOKEN, galaxia/utils/run_token.py), the id
                          kept on the connection once the token says it is that agent's run -- as the interface's kinds
                          of caller; none, for a hello that names none (it may only ask whether the service answers:
                          every call names its callers); Refused for any other, and for an agent's hello its token does
                          not bear out
    run_of(actor, token)  AgentAPI's `run_of`, the same rule for the platform's routes: as whom a call made as `actor`
                          with `token` is answered (RunOf), or Refused
    answering(request)    (a context manager) the call `request` asks answered as its caller: process.py's `_call`
    asker(actor)          the agent a `galaxia actors` call asks as: an agent caller's own id -- an `actor` given
                          besides refused, as no agent asks as another -- the platform's (or a call in this process,
                          with no caller: a test's, the in-process platform's), the one `actor` names

Who an agent caller is: since 32.2b, the run whose token its hello carries -- the agent service gives each run it
launches one (execution/runtime/run_tokens.py, which reads the rule), and the agent the hello names must be that run's.
A hello with no token is taken as it says, as before 32.2b -- the agent's id as its environment has it (its harness's
session, else GALAXIA_AGENT) -- but never as an agent whose run was given one: a run started before the update, or
not by the agent service, until the old rule goes (DESIGN.md, 32.2b, "The old rule"). The token is not kept on the
connection once read.
"""

import contextlib
import contextvars
import re
from typing import Any, Dict, Generator, Optional, Tuple

from galaxia.agents.execution.runtime import run_tokens
from galaxia.agents.model.errors import AgentAPIError, Invalid, Refused
from galaxia.agents.protocols.agent_api import RunOf
from galaxia.utils import rpc

PLATFORM, AGENT = "platform", "agent"
AGENT_PREFIX = AGENT + ":"
AGENT_ID = re.compile(r"[\w.:-]{1,200}")      # an agent's id as a hello names it (a session's, a thread's)
TOKEN = "token"                               # the hello's field carrying an agent's run token
#: Of the call being answered (`answering`): its caller's kind, and an agent's id
_CALLER: "contextvars.ContextVar[Optional[Tuple[str, Optional[str]]]]" = contextvars.ContextVar("agent_service_caller",
                                                                                                default=None)


def caller(hello: Dict[str, Any], link: Any) -> Optional[str]:
    """A connection's caller, from its hello (module doc): PLATFORM, or AGENT with its id on the connection (its
    `data["agent"]`); None for a hello that names none -- one that asks whether the service answers (core/services'
    `ensure`, `galaxia status`: rpc's `ping`), which may make no call, every one naming its callers. Refused, the
    connection closed, for a hello that names another, or an agent its run's token does not bear out."""
    said = hello.get("caller")
    token = hello.pop(TOKEN, None)                  # (read once, not kept with the hello)
    if said is None:
        return None
    if said == PLATFORM:
        return PLATFORM
    if isinstance(said, str) and said.startswith(AGENT_PREFIX) and AGENT_ID.fullmatch(said[len(AGENT_PREFIX):]):
        agent = said[len(AGENT_PREFIX):]
        if token is not None and not isinstance(token, str):
            raise rpc.Refused("an agent's hello carries its run's token as text")
        try:
            run_tokens.check(agent, token or None)
        except AgentAPIError as exc:
            raise rpc.Refused(str(exc)) from None      # (run_tokens.py's words: why, and what to do instead)
        link.data["agent"] = agent
        return AGENT
    raise rpc.Refused(f"the agent service answers the platform, or an agent as `agent:<its id>`, not {said}")


def run_of(actor: str, token: Optional[str] = None) -> RunOf:
    """As whom a call the platform carries for `actor` with `token` (none: no token) is answered (module doc): RunOf
    -- `agent`, the actor; `proven`, whether a token showed it its run's (False: taken as said, a run from before
    32.2b). Refused: a token that is not `actor`'s run's, or none where its run was given one; Invalid: no actor."""
    actor = (actor or "").strip()
    if not actor:
        raise Invalid("which actor? `actor`: its id")
    proven = run_tokens.check(actor, token or None) is not None
    return RunOf(agent=actor, proven=proven)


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


__all__ = ["AGENT", "PLATFORM", "answering", "asker", "caller", "calling", "run_of"]
