"""Today's errors made AgentAPI's, for the calls done with today's code (DESIGN.md, stage 2).

    with today_errors():
        parts.sessions.send(...)        # a SessionError raises Refused; NotAtBox's `box` in its details
"""

import contextlib

from galaxia.agents.runtime import sessions

from galaxia.agents.model.errors import Refused


@contextlib.contextmanager
def today_errors():
    try:
        yield
    except sessions.NotAtBox as exc:
        raise Refused(str(exc), {"box": exc.box}) from exc
    except sessions.SessionError as exc:
        raise Refused(str(exc)) from exc
