"""The agent side of the platform's process, made in one place (DESIGN.md, stages 2-3): what runs agents and follows
ag, built from today's code and handed to LocalAgentAPI. The application layer's Server calls `build` and holds only
the LocalAgentAPI it answers; stage 7 moves this into the agent layer's own process.

    build(live_updates, contributions, application)
                                 the parts, made and wired (nothing started that follows ag: `start_watching` does)
    CallLog                      the Gatherer's call log, read at most every LLM_SECONDS
"""

import threading
import time
from typing import Optional

from galaxia.agents.model.application import Application, NoApplication
from galaxia.agents.coordination import actors as coordination, scopes
from galaxia.agents.view import actors as view_actors, home as view_home
from galaxia.agents.view import reads as view_reads
from galaxia.agents.runtime import sessions

from galaxia.agents.model.contributions import ContributionsProvider
from .parts import AgentParts
from .rings import RingsHub

LLM_SECONDS = 10.0          # how long the Gatherer's call log is reused before it is read again


class CallLog:
    """The Gatherer's call log, read at most every LLM_SECONDS: polling reads it often."""

    def __init__(self):
        self.lock, self.at, self.calls = threading.Lock(), 0.0, []

    def get(self):
        with self.lock:
            if time.time() - self.at > LLM_SECONDS:
                self.calls, self.at = view_reads.llm_calls(), time.time()
            return self.calls

    def changed(self) -> None:
        """A call was logged: read the log again next time."""
        with self.lock:
            self.at = 0.0


def build(live_updates: bool, contributions: Optional[ContributionsProvider] = None,
          application: Optional[Application] = None):
    """The agent side, made: the hub every change is rung on, the call log, the agents kept between reads of the home
    (when live), the sessions started from the platform -- each agent given at launch what the application contributes
    (`contributions`: galaxia/agents/model/contributions.py; None, nothing) -- and coordination, which reads the
    application's records and tells it of changes of groups through `application`, its side
    (galaxia/agents/model/application.py; None: the agent layer alone). A LocalAgentAPI over them."""
    from . import LocalAgentAPI
    calls, hub = CallLog(), RingsHub()          # each change rung kept for the application's hub (`rings`)
    hub.on_llm = calls.changed
    known = view_home.Kept() if live_updates else None    # told what changes in place
    hub.on_change = known.changed if known else None                                         # by ag's notifications
    application = application if application is not None else NoApplication()
    started = sessions.Sessions(on_change=hub.ring,                    # a session's state: its gatherer's streams
                                contributions=contributions,
                                on_discarded=application.agent_discarded,   # the application's own rows of it
                                instructions=scopes.instructions)            # what a coordinator agent is told
    view_home.GROUP_TITLES = application.group_titles                     # coordinators named after a titled group
    crew = coordination.Coordination(started, hub.ring, watch=live_updates, application=application,
                                     records=view_actors.Records())      # what it reads of agents: the view's
    return LocalAgentAPI(AgentParts(sessions=started, hub=hub, crew=crew, known=known, calls=calls,
                                    live_updates=live_updates, application=application))
