"""The event types the toolkit knows, and how a policy groups them.

The type names are the agent layer's (its catalog, as the policy interface
re-exports it: galaxia.agents.context.interface.event_types): each policy's events.py declares
them as its types. The tools take a `Groups` and never a policy's constants:
a policy that groups the types differently passes its own. The defaults are
grouped as the policies use them. A type in no group is not the
toolkit's business: never loaded, counted or returned.
"""

from dataclasses import dataclass
from typing import Tuple

from galaxia.agents.context.interface.event_types import (AGENT_MESSAGE, AGENT_REASONING, CONTEXT, CONVERSATION, TOOL_CALL,  # noqa: F401
                                         TOOL_OUTPUT, USER_MESSAGE)

#: The types the toolkit knows: the conversation's (each type's meaning is the catalog's).
TYPES = CONVERSATION


@dataclass(frozen=True)
class Groups:
    """The groups of event types the tools distinguish, by type name.

    Attributes:
        user: types whose events open a turn: a real request from the user.
        messages: types rendered in the messages-only parts (the request
            index, earlier messages, related tasks, ranking, task sizes).
        tools: types rendered only in the full parts (a previous task,
            summaries; segmentation counts them).
        pinned: types carried verbatim wherever they are and never rendered
            into a section (instructions, injected context, notices).
        verbatim: types returned only where the history is returned as it
            was (the running task; everything before a build) and never
            read: not rendered, not shown to a model call, not counted in a
            task's size (the model's encrypted reasoning).
    """
    user: Tuple[str, ...] = (USER_MESSAGE,)
    messages: Tuple[str, ...] = (USER_MESSAGE, AGENT_MESSAGE)
    tools: Tuple[str, ...] = (TOOL_CALL, TOOL_OUTPUT)
    pinned: Tuple[str, ...] = (CONTEXT,)
    verbatim: Tuple[str, ...] = (AGENT_REASONING,)

    @property
    def history(self) -> Tuple[str, ...]:
        """Every type in any group: what a policy using these groups loads."""
        return tuple(dict.fromkeys(self.user + self.messages + self.tools + self.pinned + self.verbatim))
