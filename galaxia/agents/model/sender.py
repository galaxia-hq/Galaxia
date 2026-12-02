"""Who a message an agent was given is from, where Galaxia delivered it from another agent (DESIGN.md, "As built
(22.4b)"): data, written where it is delivered -- execution's `send` is given it, and keeps it in the receiver's
channel as the runtime's `delivered` record (runtime/actions.py) -- and read back as data by Chat, `galaxia actors` and
the policies. What the receiving model reads is the envelope round the message (service/messages.py's `envelope`,
`update`), the same words as before; nothing reads the envelope back but knowledge's one reader of it
(knowledge/history/senders.py), for a message delivered before step 22.4b, which has no record.

A Sender is a dict, as JSON carries it, its keys in this order (the envelope's reader of before gave the same):

    from     ACTOR: another actor's message; COORDINATOR: a coordinator agent's; UPDATE: a watch's news (`galaxia
             actors when`) -- no one's message, about the actor watched
    id       the sender's id: an actor's, a coordinator agent's (None: one from before coordinator agents named theirs,
             answered to `coordinator`); news: the actor watched
    name     an actor's name, None for none; a coordinator agent's: None; news: the actor watched's
    over     a coordinator agent's: the label of the scope it is over ("everything", a folder's path; None: none)
    how      news: what became of the actor watched ("its turn is over", ...)
    watch    news: the watch's number
    text     the message's own words, as the sender gave them (news: what follows its first line)

Standard library only.
"""

from typing import Any, Dict, Optional

ACTOR, COORDINATOR, UPDATE = "actor", "coordinator", "update"
FROM = (ACTOR, COORDINATOR, UPDATE)

Sender = Dict[str, Any]


def actor(id: str, name: Optional[str], text: str) -> Sender:
    """Another actor's message: its id, its name (none: None), the words it sent."""
    return {"from": ACTOR, "id": id, "name": name or None, "text": text.strip()}


def coordinator(id: Optional[str], over: Optional[str], text: str) -> Sender:
    """A coordinator agent's message: its id (None: one that names none), the label of its scope (none: None)."""
    return {"from": COORDINATOR, "id": id or None, "name": None, "over": over or None, "text": text.strip()}


def news(watch: int, target: str, name: Optional[str], how: str, text: str) -> Sender:
    """A watch's news: the actor watched (its id, its name), what became of it, the watch's number, what follows."""
    return {"from": UPDATE, "id": target, "name": name or None, "how": how, "watch": int(watch), "text": text.strip()}


def is_sender(value: Any) -> bool:
    """Whether `value` is a Sender as a record or an answer carries it (JSON's: a dict with a known `from`)."""
    return isinstance(value, dict) and value.get("from") in FROM  # pyright: ignore[reportUnknownMemberType]
