"""The envelope a message between agents goes in, and a watch's news (DESIGN.md, "Step 19b": coordination): written
for the receiver, and read back -- by `galaxia actors` (what an actor was last asked) and by Chat's backend, which knows a
message by its envelope (the same patterns).

    envelope(sender, text)     `text` as the receiver gets it: its first line who it is from and how to answer, a
                               blank line, the message -- from a coordinator agent (its scope's label, its id) or from
                               another actor (its id, its name)
    update(n, target, name, how, text)   a watch's news: which watch, what became of the actor watched, then `text`
    opened(text)               either read back; None for a message in neither (also those from before coordinator
                               agents had scopes: "the coordinator agent", "the coordinator agent", answered to
                               `coordinator`)
"""

import json
import re
from typing import Any, Dict, Optional

from galaxia.agents.organization.reach import ALIASES   # what `send`, `show` and `when` take for a coordinator agent

# The envelope a message goes in, its first line saying who it is from and how to answer, then a blank line, then the
# message: from a coordinator agent (the node it is over, `everything` or its label as JSON, and its id to answer to),
# or from another actor (its id, and its name as JSON). ENVELOPE reads it back (as the page's `envelope` does, the same
# pattern) -- also with its lines made one, as data.py's `last_user_message` has a message, and as those from before
# coordinator agents had nodes said it ("the coordinator agent", "the coordinator agent", answered to `coordinator`). A
# watch's news (`update`) is no one's message: its first line says which watch and what became of the actor watched,
# then what it was asked and said last, and the watcher's note (UPDATE reads it back).
FROM_COORDINATOR = 'Message from the coordinator agent{over} (answer it with: galaxia actors send {id} "..."):'
FROM_ACTOR = 'Message from actor {id}{name} (answer it with: galaxia actors send {id} "..."):'
ENVELOPE = re.compile(r'^Message from (the (?:gatherer|coordinator) agent(?: over (everything|"(?:[^"\\]|\\.)*"))?|'
                      r'actor ([\w-]+)(?:, ("(?:[^"\\]|\\.)*"))?)'
                      r'(?: \(answer it with: (?:(?:galaxia|ag) actors send ([\w-]+) )?[^\n]*?\))?:\s+([\s\S]*)$')
UPDATE_HEAD = "Update (you asked with `galaxia actors when`, watch {n}): actor {id}{name} is done: {how}."
UPDATE = re.compile(r'^Update \(you asked with `(?:galaxia|ag) actors when`, watch (\d+)\): actor ([\w-]+)(?: \(("(?:[^"\\]|\\.)*")\))?'
                    r' is done: ([^\n]*?)\.(?:\s+([\s\S]*))?$')


def envelope(sender: Dict[str, Any], text: str) -> str:
    """`text` as the receiver gets it, from `sender`: {"kind": "coordinator", "id": its id, "over": the label of its scope
    (its scope's label; "everything" for all)}, or {"kind": "actor", "id": its id, "name": its name or None}."""
    if sender["kind"] == "coordinator":
        over = sender.get("over")
        head = FROM_COORDINATOR.format(over="" if not over else " over everything" if over == "everything"
                                       else f" over {json.dumps(over)}", id=sender.get("id") or "coordinator")
    else:
        head = FROM_ACTOR.format(id=sender["id"], name=f", {json.dumps(sender['name'])}" if sender.get("name") else "")
    return f"{head}\n\n{text.strip()}"


def update(n: int, target: str, name: Optional[str], how: str, text: str) -> str:
    """A watch's news, watch `n`'s: the actor `target` (its `name`) is done (`how`), then `text`."""
    head = UPDATE_HEAD.format(n=n, id=target, name=f" ({json.dumps(name)})" if name else "", how=how)
    return f"{head}\n\n{text.strip()}" if text.strip() else head


def opened(text: str) -> Optional[Dict[str, Any]]:
    """A message's envelope read back: {"from": "actor", "id", "name", "text"}, or {"from": "coordinator", "id" (its, to
    answer to: None in one from before), "name": None, "over" (its node's label; None in one from before), "text"} --
    or a watch's news, {"from": "update", "id" (the actor watched), "name", "how", "watch", "text"}; None for a message
    in neither."""
    m = UPDATE.match(text or "")
    if m is not None:
        try:
            name = json.loads(m.group(3)) if m.group(3) else None
        except ValueError:
            name = None
        return {"from": "update", "id": m.group(2), "name": name, "how": m.group(4), "watch": int(m.group(1)),
                "text": m.group(5) or ""}
    m = ENVELOPE.match(text or "")
    if m is None:
        return None
    if m.group(1).startswith("the "):                  # a coordinator agent's: its old names too
        over = m.group(2)
        try:
            over = json.loads(over) if over and over != "everything" else over
        except ValueError:
            over = None
        reply = m.group(5)
        return {"from": "coordinator", "id": None if not reply or reply.lower() in ALIASES else reply, "name": None,
                "over": over, "text": m.group(6)}
    try:
        name = json.loads(m.group(4)) if m.group(4) else None
    except ValueError:
        name = None
    return {"from": "actor", "id": m.group(3), "name": name, "text": m.group(6)}


def unwrapped(text: Optional[str]) -> Optional[str]:
    """A message as a list says it: one in an envelope, by whom it is from, then its words (reach.py's until step
    22.4a)."""
    got = opened(text or "")
    if got is None:
        return text
    if got["from"] == "update":
        return f"(update) actor {got['id']} is done: {got['how']}"
    who = ("the coordinator agent" + (f" over {got['over']}" if got.get("over") else "")) \
        if got["from"] == "coordinator" else f"actor {got['id']}"
    return f"(from {who}) {got['text']}"
