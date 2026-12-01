"""The reader's name for an actor: kept in its group, as an event of the platform's, and given to its harness.

    record(group, channel, name)     a `name` event by "user" in the actor's channel, put in with ag's own code in
                                        this process (galaxia/core/log/writer.py: what `ag home insert` did): what the
                                        list shows ahead of any name the harness gave (the view's agents.py); "" takes the reader's
                                        name back
    in_store(harness, channel, name, cwd)   the name given in the harness's own store (harness_kit's `rename`): Claude
                                        Code's record of the session, codex's state -- where its list of sessions to
                                        resume, and its next run, read it

A session running in the platform's terminal is also told, by its own command (`rename_command`: Claude Code's and
codex's `/rename`), once its turn is over: sessions.py's `rename`.
"""

from typing import Optional

from galaxia.agents import harnesses
from galaxia.core.log import writer
from galaxia.agents.runtime import sessions
from galaxia.agents.store import groups as store_groups
from galaxia.agents.model.agent import GroupId, HarnessName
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


def in_store(harness: Optional[HarnessName], channel: str, name: str, cwd: Optional[str] = None) -> str:
    """The name given in the harness's own store: what was done, in a few words. Raises harnesses.RenameError where
    it was not (no rules for the harness, its record not found, it refused the name)."""
    h = harnesses.get(harness)
    if h is None:
        raise harnesses.RenameError(f"renaming isn't supported for {harness or 'this harness'}")
    return h.rename(channel, clean(name), env=sessions.agent_env(), cwd=cwd)     # its own record, where it keeps one
