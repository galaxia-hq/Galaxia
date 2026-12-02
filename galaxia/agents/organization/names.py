"""The reader's name for an actor: kept in its group, as an event of the platform's (organization's name record).

    record(group, channel, name)     a `name` event by "user" in the actor's channel, put in with ag's own code in
                                        this process (galaxia/core/log/writer.py: what `ag home insert` did): what the
                                        list shows ahead of any name the harness gave (the view's agents.py); "" takes the reader's
                                        name back
    clean(name)                      a name as it is kept: one line, its spaces single, at most NAME_CHARS

Its harness is told it too, by execution (the agent service's rename: protocols/execution.py's Runtime `tell_name`, in
the harness's own store; Execution's `rename`, typed into the terminal it runs in once its turn is over).
"""

from typing import Optional

from galaxia.core.log import writer
from galaxia.agents.organization import members as store_groups
from galaxia.agents.model.agent import GroupId
from galaxia.core import home

NAME_CHARS = 120                # the longest name kept, as the home shows names
BY = "user"                     # who gave it, as the `name` event says


class NamingError(ValueError):
    pass


def clean(name: Optional[str]) -> str:
    """A name as it is kept: one line, its spaces single, at most NAME_CHARS."""
    return " ".join((name or "").split())[:NAME_CHARS].strip()


def record(group: GroupId, channel: str, name: str) -> None:
    """The reader's name for the actor (or "": none), a `name` event in its channel, put in with ag's code (the log's
    writer), waited for. NamingError, in ag's words, where it was not."""
    if not group or not channel:
        raise NamingError("which actor?")
    event = {"type": "name", "payload": {"text": clean(name), "by": BY}}
    try:
        writer.insert(home.galaxia(), store_groups.runs_under(group), [event], {"channel": channel})
    except (writer.NoLog, writer.NotWritten, ValueError) as exc:
        raise NamingError(str(exc)) from None
