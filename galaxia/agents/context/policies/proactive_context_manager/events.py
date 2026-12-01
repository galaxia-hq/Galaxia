r"""The event types the proactive context manager accepts: its contract with the harness side.

The types `proactive_context_manager` accepts are:

| type | events of this type |
|---|---|
| `user_message` | A request from the user; opens a turn. |
| `agent_message` | The model's answer. |
| `tool_call`, `tool_output` | A request to run a tool, and its result. |
| `context` | Text the harness puts in front of the model (instructions, injected context, compaction summaries). Kept verbatim. |
| `agent_reasoning` | The model's own reasoning: sent back as it was, never read or counted. |
| `environment_update` | Something in the environment changed. Payload: `subject` (what changed, named as the agent would name it), `what` (a sentence saying what happened), `timestamp`, `source`. |
| `context_stream` | A message from a stream the user is part of (a chat channel, a ticket). Payload: `stream`, `author`, `text`, `timestamp`. |

Every name is the agent layer's (its catalog: galaxia.agents.context.interface.event_types); the first five are
the conversation's (ag_policies/tools/groups.py), and the two outside types what an agent is
told (TOLD): a context source that makes them feeds this policy. In a group running this
policy the eight are ids 1 to 8, in this order (reasoning last, so the others keep their ids).
"""

from typing import Any

from galaxia.agents.context.interface import Event, EventType
from galaxia.agents.context.interface.event_types import CALL_ID, CONTEXT_STREAM, ENVIRONMENT_UPDATE  # noqa: F401
from galaxia.agents.context.policies.tools.groups import AGENT_MESSAGE, AGENT_REASONING, CONTEXT, TOOL_CALL, TOOL_OUTPUT, USER_MESSAGE
from galaxia.agents.context.policies.tools.channel import CHANNEL_PROPERTY
from galaxia.agents.context.policies.tools.cwd import CWD_PROPERTY
from galaxia.agents.context.policies.tools.poller import POLLER_PROPERTY

# The two types for what happens OUTSIDE the conversation (the catalog's TOLD): ENVIRONMENT_UPDATE, something in the
# agent's environment changed (a file on disk, a service, a build), CONTEXT_STREAM, a message from a stream the user is
# part of (a chat channel, a ticket, a feed) that may say what a request leaves unsaid. Neither is conversation: the
# policy decides when one is worth telling the model.

ENVIRONMENT_UPDATE_TYPE = EventType(ENVIRONMENT_UPDATE, (CHANNEL_PROPERTY, POLLER_PROPERTY, CWD_PROPERTY))
CONTEXT_STREAM_TYPE = EventType(CONTEXT_STREAM, (CHANNEL_PROPERTY, POLLER_PROPERTY))


def environment_update(type_id: int, subject: str, what: str, timestamp: Any, source: str = "") -> Event:
    """An ENVIRONMENT_UPDATE event: payload {"subject", "what", "timestamp",
    "source"}; its id is the source, the subject and the timestamp."""
    return Event(type_id, {"subject": subject, "what": what, "timestamp": timestamp, "source": source},
                 id=f"environment_update:{source}:{subject}@{timestamp}", text=f"{subject}: {what}" if what else subject)


def context_stream(type_id: int, stream: str, author: str, text: str, timestamp: Any) -> Event:
    """A CONTEXT_STREAM event: payload {"stream", "author", "text",
    "timestamp"}; its id is the stream and the timestamp."""
    return Event(type_id, {"stream": stream, "author": author, "text": text, "timestamp": timestamp},
                 id=f"context_stream:{stream}:{timestamp}", text=f"{author} in {stream}: {text}")

# CALL_ID: the property a harness's adaptor gives a tool call and its output alike, which pairs them (core/assembly.py's
# `get_call_output_pairs`).

USER_MESSAGE_TYPE = EventType(USER_MESSAGE, (CHANNEL_PROPERTY, CWD_PROPERTY))
AGENT_MESSAGE_TYPE = EventType(AGENT_MESSAGE, (CHANNEL_PROPERTY, CWD_PROPERTY))
TOOL_CALL_TYPE = EventType(TOOL_CALL, (CHANNEL_PROPERTY, CWD_PROPERTY))
TOOL_OUTPUT_TYPE = EventType(TOOL_OUTPUT, (CHANNEL_PROPERTY, CWD_PROPERTY))
CONTEXT_TYPE = EventType(CONTEXT, (CHANNEL_PROPERTY, CWD_PROPERTY))
AGENT_REASONING_TYPE = EventType(AGENT_REASONING, (CHANNEL_PROPERTY, CWD_PROPERTY))


EVENT_TYPES = (USER_MESSAGE_TYPE, AGENT_MESSAGE_TYPE, TOOL_CALL_TYPE, TOOL_OUTPUT_TYPE, CONTEXT_TYPE,
               ENVIRONMENT_UPDATE_TYPE, CONTEXT_STREAM_TYPE, AGENT_REASONING_TYPE)

__all__ = ["EVENT_TYPES", "ENVIRONMENT_UPDATE", "CONTEXT_STREAM", "ENVIRONMENT_UPDATE_TYPE", "CONTEXT_STREAM_TYPE",
           "environment_update", "context_stream"]
