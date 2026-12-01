"""What the view says an agent asks and the page's choice, written as the tests write them (dicts: status.py's
`ask_view` / `shown_ask`, a choice as AgentAPI's `answer` takes it), typed as the runtime takes them -- the model's Asked
and Choice, as AgentAPI's edge types them -- for answers.py's calls and the registry's `answer`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.model.ask import Asked, Choice  # noqa: E402
from galaxia.agents.runtime import answers as typed  # noqa: E402


def keys(ask, choice, shown=None):
    return typed.keys(Asked.of(ask), Choice.of(choice), shown)


def expected(ask, choice):
    return typed.expected(Asked.of(ask), Choice.of(choice))


def summary(ask, choice):
    return typed.summary(Asked.of(ask), Choice.of(choice))


def answer(sessions, session_id, ask, choice):
    """The registry's `answer` (sessions.py's Sessions) of what the view says it asks, with the page's choice."""
    return sessions.answer(session_id, Asked.of(ask), Choice.of(choice))
