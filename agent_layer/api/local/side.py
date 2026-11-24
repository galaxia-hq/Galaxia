"""The agent side of the dashboard's process, made in one place (DESIGN.md, stages 2-3): what runs agents and follows
ag, built from today's code and handed to LocalAgentAPI. The application layer's Server calls `build` and holds only
the LocalAgentAPI it answers; stage 7 moves this into the agent layer's own process.

    build(live_updates, docs, contributions, application)
                                 the parts, made and wired (nothing started that follows ag: `start_watching` does)
    CallLog                      the Gatherer's call log, read at most every LLM_SECONDS
"""

import threading
import time
from typing import Optional

from agent_layer.api.application import Application, NoApplication
from agent_layer.coordination import coordination, folders
from agent_layer.log import data
from agent_layer.runtime import branches, sessions

from ..contributions import ContributionsProvider
from ..documents import Documents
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
                self.calls, self.at = data.llm_calls(), time.time()
            return self.calls

    def changed(self) -> None:
        """A call was logged: read the log again next time."""
        with self.lock:
            self.at = 0.0


def build(live_updates: bool, docs: Documents, contributions: Optional[ContributionsProvider] = None,
          application: Optional[Application] = None):
    """The agent side, made: the hub every change is rung on, the call log, the agents kept between reads of the home
    (when live), the sessions started from the dashboard -- each agent given at launch what the application contributes
    (`contributions`: agent_layer/api/contributions.py; None, nothing) -- the agents' own branches (which merge into the
    files open in the application's Editor by calling its live documents, `docs`, by path: agent_layer/api/documents.py;
    what the application asks of them back comes through AgentAPI), and coordination, which reads
    the application's records and tells it of changes of groups through `application`, its side
    (agent_layer/api/application.py; None: the agent layer alone). A LocalAgentAPI over them."""
    from . import LocalAgentAPI
    calls, hub = CallLog(), RingsHub()          # each change rung kept for the application's hub (`rings`)
    hub.on_llm = calls.changed
    known = data.Kept(lambda group: hub.ring(group, what="list")) if live_updates else None   # told what changed
    hub.on_change = known.changed if known else None                                         # by ag's notifications
    started = sessions.Sessions(on_change=hub.ring,                    # a session's state: its gatherer's streams
                                contributions=contributions)
    owned_branches = branches.Branches(docs, started, hub.ring)        # the actors' own branches
    application = application if application is not None else NoApplication()
    data.GROUP_TITLES = application.group_titles                     # coordinators named after a titled group
    crew = coordination.Coordination(started, hub.ring, watch=live_updates, branched=owned_branches,
                                     application=application)
    folders.ensure()                                                   # its tables, saved.py's folders copied in once
    return LocalAgentAPI(AgentParts(sessions=started, hub=hub, crew=crew, branches=owned_branches, known=known,
                                    calls=calls, live_updates=live_updates, application=application))
