"""What an agent says a message of its is (DESIGN.md, "message type"): every agent is told (the platform's told.ts,
CHAT) to begin each message it writes with `[type=persistent_message]` or `[type=progress_update]`.

    persistent_message   what the user needs even if they didn't care how the agent did its work or what it was doing
                         at any moment: shown whole where it came (Chat folds it only with its turn)
    progress_update      what the user would want only while watching the agent work: folded once it is past

The marker counts only at the very start of a message (spaces before it aside), and only as one of these two; then it
is taken off the message's words wherever they are shown (`unmarked`: knowledge/history/parts.py's text parts, which
every view reads), and the type goes beside them (a text part's `message_type`). A message without it, or with a
malformed one, has no type: its words as written, and Chat's rule of old for it (a turn's last message whole). The
stored event keeps the marker: the agent's own context shows its messages as it wrote them. Standard library only."""

import re
from typing import Optional, Tuple

PERSISTENT_MESSAGE = "persistent_message"
PROGRESS_UPDATE = "progress_update"
#: The message types an agent may give.
TYPES = (PERSISTENT_MESSAGE, PROGRESS_UPDATE)

#: A marker at a message's very start: `[type=<one of TYPES>]` (spaces inside and before it let be), and the blank lines
#: after it, which go with it.
MARKER = re.compile(r"\A\s*\[\s*type\s*=\s*(persistent_message|progress_update)\s*\][ \t]*(?:\r?\n)*")


def unmarked(text: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """A message's words -> (its type: one of TYPES, None where it gives none; its words without the marker). A marker
    anywhere but at the start, or not one of TYPES, is no marker: the words come back as they are."""
    if not isinstance(text, str):
        return None, text
    m = MARKER.match(text)
    if m is None:
        return None, text
    return m.group(1), text[m.end():]
