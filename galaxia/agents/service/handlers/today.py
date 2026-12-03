"""What execution and organization refuse made AgentAPI's Refused, for the calls the handlers make of them (DESIGN.md,
stage 2; the runtime's errors, which organization's are, until step 22.5 puts them in model/).

    with today_errors():
        parts.execution.send(...)       # a SessionError raises Refused; NotAtBox's `box` in its details
"""

import contextlib

from galaxia.agents.execution.runtime.errors import NotAtBox, SessionError

from galaxia.agents.model.errors import Refused


@contextlib.contextmanager
def today_errors():
    try:
        yield
    except NotAtBox as exc:
        raise Refused(str(exc), {"box": exc.box}) from exc
    except SessionError as exc:
        raise Refused(str(exc)) from exc
