"""Which of the group's other sessions a session is shown, and which of their user messages are the user's requests.

Not every channel is shown to the others. A channel shares only with those of its GROUP: the latest `group` record
in it (GROUP: the platform's, from the folder the actor is in) names it, and a channel with none is in the database's
own group, "" -- so where no channel has one, every channel shares with every other, as before groups. One in another
group is seen neither by its requests, as parallel messages or in the index, nor by its tasks, ranked into the
sections, nor counts for a join (`get_hidden_sessions`). One whose latest `role` record (ROLE: the agent layer's, for a
coordinator agent) says `private` is seen by no other channel, though it sees theirs -- coordinator agents' records of
before step 26 said so; the agent layer's say it no more, a coordinator agent's channel its group's -- and one whose record lists
groups it `reads` (a coordinator agent over several groups, in a group of its own) sees theirs too, as its own. Nor is
a message the actors send one another (`galaxia actors`, typed into the receiver's conversation as its user's), nor a
watch's news: it is the receiver's to act on, not a request of the user's (`is_user_request`) -- known by the record
the agent layer keeps of its delivery (DELIVERED: who it is from, beside what was typed; `get_delivered`), as its group
and role records are read; a message delivered before step 22.4b, which has none, by its envelope's opening
(`unshared_openings`). The config's `unshared_openings` empty shows them all, as before.

When a channel's group changes -- a `group` record moves it, or another channel into or out of its group, since its
last read (`has_group_changed`) -- what it is shown follows at once (read/parallel.py, build/builds.py's
`rebuild_for_new_group`). A record with no channel -- a stream message, an app's -- that names a group (its payload's
`group`) is shown only to that group's channels (`get_visible_events`)."""

import threading
from typing import AbstractSet, Dict, List, Mapping, NamedTuple, Tuple

from galaxia.agents.context.interface import Row, event_text
from galaxia.agents.context.interface.event_types import CHAT_STORED, DELIVERED, GROUP, ROLE, WORDS
from galaxia.agents.context.interface.policy import TypeIds
from galaxia.agents.context.policies.toolkit.properties import channel_filter, channel_of

# ROLE: a channel's role, as the agent layer records it: {role, private} (`get_hidden_sessions`); GROUP: a channel's
# group, as it records it: {group, ...} (`get_hidden_sessions`), each record an id of its own, naming its channel: a
# read returns an id once, where it was first stored, whatever its channel (the catalog's; the policy's `reads`)
OPENING_CHARS = 600             # how far into a message its opening is looked for, past a harness's wrapper (`is_user_request`)
#: The DELIVERED records read so far, by the store's file (and the type's ids there): [the newest row read, {channel:
#: the words of each message delivered to it}, {cid: its channel}, {cid: the row it was stored as}] (`get_delivered`);
#: one lock for every group's reads
DELIVERED_KEPT: Dict[Tuple, List] = {}
DELIVERED_LOCK = threading.Lock()


class Delivered(NamedTuple):
    """What was delivered to one channel from other agents (`get_delivered`): each message's words (`said`), the rows
    they were stored as, where the call that stored one said so (CHAT_STORED: its delivery's `cid` and the row), and
    each delivery's `cid` -- an app's note sent at last as a message names the note it was kept as by it (the
    platform's note_follow.ts: the note then left out, external_events.py's `make_stream_messages`)."""
    words: AbstractSet[str]
    rows: AbstractSet[int]
    cids: AbstractSet[str] = frozenset()


def get_groups_read(payload: dict) -> frozenset:
    """The groups a `role` record says its channel reads (`reads`: a coordinator agent's over several groups)."""
    listed = payload.get("reads") if isinstance(payload, dict) else None
    return frozenset(str(group) for group in listed if group) if isinstance(listed, list) else frozenset()


class HiddenSessions:
    """The channels one channel is not shown (`in`): the private ones (`private`, a set), and those of another group
    than its own (`own`) and those it `reads` (a set of groups, its role record's): a channel's group is `groups'` for
    it, "" (the database's own group) when it has none."""

    def __init__(self, private: set, groups: Dict[str, str], own: str, reads: frozenset = frozenset()):
        self.private, self.groups, self.own, self.reads = private, groups, own, frozenset(reads)

    def is_shown_group(self, group) -> bool:
        """Whether the channels of `group` are shown: its own group, or one it reads."""
        return group == self.own or group in self.reads

    def is_in_shown_group(self, channel_id) -> bool:
        """Whether `channel_id` is in a group shown, private or not."""
        return self.is_shown_group(self.groups.get(channel_id, ""))

    def __contains__(self, channel_id) -> bool:
        return channel_id in self.private or not self.is_in_shown_group(channel_id)


class Visibility:
    """A part of ProactiveContextManager (policy.py): who a session is shown."""

    def get_hidden_sessions(self, conn, types: TypeIds, channel_id) -> HiddenSessions:
        """The channels `channel_id` is not shown (`in`): those whose latest ROLE record says `private`, and those of
        another group than its own -- a channel's group the latest GROUP record in it names, "" without one."""
        private: Dict[str, bool] = {}
        reads: Dict[str, frozenset] = {}
        group: Dict[str, str] = {}
        role_ids = types.of(ROLE)
        for row in conn.rows(0, types.of(ROLE, GROUP)):
            row_channel = channel_of(row)
            if row_channel is None or not isinstance(row.payload, dict):
                continue
            if row.type.id in role_ids:
                private[row_channel] = bool(row.payload.get("private"))
                reads[row_channel] = get_groups_read(row.payload)
            else:
                group[row_channel] = str(row.payload.get("group") or "")
        return HiddenSessions({session for session, is_private in private.items() if is_private}, group, group.get(channel_id, ""),
                      reads.get(channel_id, frozenset()))

    def has_group_changed(self, conn, types: TypeIds, channel_id, since_row: int) -> bool:
        """Whether what the channel is shown changed groups after `since_row`: a GROUP record stored since moved a
        channel from one group to another (its `was` given, and not its `group`) -- this one, or another into or out
        of this one's group. A first record (no `was`: an actor starting) changes nothing of the others': its
        requests come to them as any new session's do."""
        group_moves, role_ids = [], types.of(ROLE)
        for row in conn.rows(since_row, types.of(GROUP, ROLE)):
            payload = row.payload if isinstance(row.payload, dict) else {}
            if row.type.id in role_ids:
                if channel_of(row) == channel_id and "reads" in payload:
                    return True                       # the groups it reads changed (the platform writes them so)
            elif "was" in payload and str(payload.get("group") or "") != str(payload.get("was") or ""):
                group_moves.append((channel_of(row), str(payload.get("group") or ""), str(payload.get("was") or "")))
        if not group_moves:
            return False
        hidden = self.get_hidden_sessions(conn, types, channel_id)
        return any(moved == channel_id or hidden.is_shown_group(group) or hidden.is_shown_group(was) for moved, group, was in group_moves)

    def get_groups_read_before(self, conn, types: TypeIds, channel_id, row_id: int) -> frozenset:
        """The groups the channel read before the row `row_id`: its latest `role` record before it's."""
        groups_read = frozenset()
        for row in conn.rows(0, types.of(ROLE)):
            if row.row_id >= row_id:
                break
            if channel_of(row) == channel_id and isinstance(row.payload, dict):
                groups_read = get_groups_read(row.payload)
        return groups_read

    def get_delivered(self, conn, types: TypeIds) -> Mapping[str, Delivered]:
        """{channel: what was delivered to it from another agent, or as a watch's news (Delivered)} -- the agent
        layer's DELIVERED records (each the text typed, who it is from, and its send's `cid`), each message's words as
        `said` says them, and the row each was stored as: the CHAT_STORED record of its `cid` (the context service's,
        as it stores it), which knows a message whatever its harness made of its words. Kept between reads, by the
        store's file (DELIVERED_KEPT): a read reads those stored since the last one's alone (a few hundred in a home a
        month old: 15 ms a read, read whole each time); one made again, read again whole."""
        ids = types.of(DELIVERED)
        if not ids:
            return {}
        stored_ids = types.of(CHAT_STORED)
        key = (getattr(conn, "path", None), tuple(sorted(ids | stored_ids)))
        top = conn.high_water()
        with DELIVERED_LOCK:
            kept = DELIVERED_KEPT.get(key)
            if kept is None or kept[0] > top:
                kept = DELIVERED_KEPT[key] = [0, {}, {}, {}]       # newest row; channel -> words; cid -> channel; cid -> row
            for row in conn.rows(kept[0], ids | stored_ids):
                kept[0] = max(kept[0], row.row_id)
                payload = row.payload if isinstance(row.payload, dict) else {}
                cid = payload.get("cid")
                if row.type.id in stored_ids:
                    if isinstance(cid, str) and isinstance(payload.get("row"), int):
                        kept[3][cid] = payload["row"]
                    continue
                row_channel = channel_of(row)
                sender = payload.get("sender")
                if isinstance(sender, dict) and sender.get("by_user") is True:
                    continue                    # (an app carrying the user's own words: their request still)
                if row_channel is not None and isinstance(payload.get("text"), str) and isinstance(sender, dict):
                    kept[1].setdefault(row_channel, set()).add(said(payload["text"]))
                    if isinstance(cid, str) and cid:
                        kept[2][cid] = row_channel
            rows: Dict[str, set] = {}
            cids: Dict[str, set] = {}
            for cid, channel in kept[2].items():
                cids.setdefault(channel, set()).add(cid)
                if cid in kept[3]:
                    rows.setdefault(channel, set()).add(kept[3][cid])
            return {channel: Delivered(frozenset(words), frozenset(rows.get(channel, ())),
                                       frozenset(cids.get(channel, ())))
                    for channel, words in kept[1].items()} if kept[1] else {}

    def is_user_request(self, row: Row, delivered: Mapping[str, Delivered] = {}) -> bool:
        """Whether another channel's user message is shown to this one as its user's request: not a message another
        agent sent it, nor a watch's news -- one its delivery's record names (`delivered`: `get_delivered`'s), by the
        row it was stored as, else its words the same; or, events before step 22.4b (no record of who a message was from), one that opens a line with
        one of `unshared_openings` -- at its start, or past the wrapper its harness put round it (a mid-turn note, a
        paste's tags). The config's `unshared_openings` empty: every one shown."""
        openings = self.config.unshared_openings
        if not openings:
            return True
        sent = delivered.get(channel_of(row) or "")
        if sent:
            if row.row_id in sent.rows:
                return False
            words = row.properties.get(WORDS)          # (its words as its harness's rules read them; else its text)
            if said(words if isinstance(words, str) else event_text(row) or "") in sent.words:
                return False
        head = (event_text(row) or "")[:OPENING_CHARS]
        return not any(line.lstrip().startswith(openings) for line in head.split("\n"))

    def get_visible_events(self, conn, types: TypeIds, channel_id, verbatim_start: int, name: str) -> list:
        """The events of type `name` the channel can see from `verbatim_start` on -- the
        verbatim part of the context; those a build has condensed past are
        not looked at -- in row order."""
        rows = conn.rows(after_row=max(verbatim_start - 1, 0), match=channel_filter(channel_id), type_ids=types.of(name))
        if not any(channel_of(row) is None and isinstance(row.payload, dict) and "group" in row.payload for row in rows):
            return rows
        hidden = self.get_hidden_sessions(conn, types, channel_id)        # a record with no channel, for one group: its channels'
        return [row for row in rows if channel_of(row) is not None or not isinstance(row.payload, dict)
                or hidden.is_shown_group(str(row.payload.get("group", hidden.own) or ""))]


def said(text: str) -> str:
    """A message's words, to match a delivered one with what its harness stored: its spaces as one."""
    return " ".join(text.split())
