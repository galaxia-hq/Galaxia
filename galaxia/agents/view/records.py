"""The home's record of an agent, typed (DESIGN.md, "Step 20c", phase 5: the home read on read models): what the store
read of it from its log (home_reads.py's AgentRead), and what the view's home read fills it with -- its session, if the
platform started it, its role and the last answer typed from the page (home.py's `with_started`), its status and what it
came of (status.py's `with_state`), whether the page may message it -- and the wire's record of it (AgentAPI's
AgentRecord), made once, at the end (`wire`), its keys in the order they always came, those it lacks left out.

    Entry           an agent as the home lists it
    wire(entry)     its AgentRecord (the JSON the home's read, `home_records` and the platform's home carry)
    wire_all(groups)   every group's agents made wire records, in place
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from galaxia.agents.model.plain import new_list
from galaxia.agents.store.home_reads import AgentRead


@dataclass(slots=True)
class Entry:
    """An agent as the home lists it (module doc): `read`, the store's; `session`, its session as AgentAPI's `session`
    says it (None: not started here); `role`, its session's role where it has one; `answer`, the last answer typed from
    the page, with what came of it; then its status fields, as status.py's `with_state` sets them (`state`, the state's
    own words of them); `wake`, when the clock alone changes it (the home's to watch, never on the wire)."""
    read: AgentRead
    session: Optional[Dict[str, Any]] = None
    role: Optional[str] = None
    answer: Optional[Dict[str, Any]] = None
    status: str = ""
    state: Optional[Dict[str, Any]] = None
    turn_over: bool = True
    stopped: Optional[Dict[str, Any]] = None
    failing: Optional[Dict[str, Any]] = None
    asking: Optional[Dict[str, Any]] = None
    background: List[Dict[str, Any]] = field(default_factory=new_list)
    running: bool = False
    taken_back: Optional[Dict[str, Any]] = None
    wake: Optional[float] = None
    chattable: bool = False
    stated: bool = False                         # its status fields set (`with_state`): on the wire from then on

    @property
    def channel(self) -> str:
        return self.read.channel


def wire(e: Entry) -> Dict[str, Any]:
    """The agent's AgentRecord: its keys in the order the home's reads always laid them out -- the log's read (its
    process's `since` before its holder where its newest call named the process, after it where only the holder is
    known), then its session, role and answer where it has them, then its status fields, then whether it is chattable."""
    a = e.read
    if a.started:                                # one started here with no event yet: of its row alone
        out: Dict[str, Any] = {
            "channel": a.channel, "events": a.events, "last_event": a.last_event, "reads": a.reads,
            "last_read": a.last_read, "cwd": a.cwd, "tasks": a.tasks, "est_tokens": a.est_tokens,
            "real_tokens": a.real_tokens, "limit_tokens": a.limit_tokens, "sent_tokens": a.sent_tokens,
            "harness": a.harness, "last_user_message": a.last_user_message,
            "recap": a.recap.wire() if a.recap is not None else None,
            "name": a.name.wire() if a.name is not None else None,
            "created": a.created, "last": a.last, "building": a.building}
    else:
        out = {"channel": a.channel, "events": a.events, "created": a.created, "last_event": a.last_event,
               "reads": a.reads, "last_read": a.last_read, "cwd": a.cwd, "tasks": a.tasks, "est_tokens": a.est_tokens,
               "real_tokens": a.real_tokens, "limit_tokens": a.limit_tokens, "sent_tokens": a.sent_tokens,
               "pid": a.pid, "alive": a.alive}
        if a.called:
            out["since"] = a.since
            if a.holder is not None:
                out["holder"] = a.holder.wire()
        elif a.holder is not None:
            out["holder"] = a.holder.wire()
            out["since"] = a.since
        out["harness"] = a.harness
        out["last_user_message"] = a.last_user_message
        out["recap"] = a.recap.wire() if a.recap is not None else None
        out["name"] = a.name.wire() if a.name is not None else None
        out["last"] = a.last
        out["building"] = a.building
        out["said_at"] = a.said_at
    if e.session is not None:
        out["session"] = e.session
    if e.role:
        out["role"] = e.role
    if e.answer is not None:
        out["answer"] = e.answer
    if e.stated:
        out["status"] = e.status
        out["state"] = e.state
        out["turn_over"] = e.turn_over
        out["stopped"] = e.stopped
        out["failing"] = e.failing
        out["asking"] = e.asking
        out["background"] = e.background
        out["running"] = e.running
        out["taken_back"] = e.taken_back
        out["chattable"] = e.chattable
    return out


def wire_all(groups: List[Dict[str, Any]]) -> None:
    """Every group's agents -- Entries -- made their wire records, in place."""
    for g in groups:
        g["agents"] = [wire(e) for e in g["agents"]]
