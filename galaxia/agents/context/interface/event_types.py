"""The event types and properties the agent layer writes and reads, as a policy names them: the agent layer's catalog
(galaxia/agents/model/event_types.py), re-exported -- the conversation's types (USER_MESSAGE, ... CONVERSATION), what
an agent is told (TOLD), the records (RECORDS: read for what they say, never as the conversation) and the properties
(CHANNEL, CWD, POLLER, ACTION, ...). A policy registers the types it accepts (`Policy.event_types`, by these names) and
declares the records of the agent layer's it reads besides (`Policy.reads`: GROUP, ROLE, ...); a `group` record's
group of one is ALONE + its channel (the agent layer's model's)."""

from galaxia.agents.model.event_types import *  # noqa: F401,F403
from galaxia.agents.model.event_types import (CONVERSATION, TOLD, HOOK_RECORDS, HARNESS_FACTS, RUNTIME_FACTS,  # noqa: F401
                                              RUNTIME_ACTIONS, COORDINATION, PLATFORM_RECORDS, APP_RECORDS, RECORDS,
                                              EVENT_PROPERTIES, PROPERTIES, is_record)
from galaxia.agents.model.group import ALONE  # noqa: F401 - a `group` record's group of one: `self:<its channel>`
