"""The context manager: the group's database, run under a policy.

`Manager` is the one implementation of `galaxia.agents.context.interface.ContextManager`. It
owns what every policy shares -- creating a group, its event types, storing
events, finding them again, logging reads -- and hands the one question that
differs between policies, what the context is, to its `Policy`
(galaxia/agents/context/interface/policy.py):

    Manager(policy)
      .init(group, types)        shared tables, policy.init(store), the policy's event types, then `types`
      .insert(group, event)      a row in `events`; the policy is not involved
      .read(group, row_id)       the context sources (`sources`), policy.read(store, Read(...)), then the read log

What happens outside the conversation comes in through the group's CONTEXT SOURCES (since step 20; ag's pollers
before them): apps' parts the agent layer runs, asked before each read with a conversation, their answers stored
before the policy builds the context (`sources`, the server's: galaxia/agents/context/sources/asking.py).
`insert` only stores.

The tokenizer counts each event at insert: the one given, else the
policy's, else tiktoken; a policy without one is given it, so both count
alike.
"""

import os
from dataclasses import replace
from datetime import datetime
from typing import Callable, Iterable, List, Optional, Tuple

from galaxia.agents.context.interface import AG, ContextManager, Event, EventType, Tokenizer, is_ag
from galaxia.agents.context.interface.policy import COMPACTION, READER, Context, Policy, Read
from .store import log as events_log
from .store import operations as store
from .store import schema
from .store import paths
from .store.paths import db_path
from .store.gatherer import Store, StoreGroups
from .feed import changed as notify
from .store.overlay import Overlay
from galaxia.agents.context.diagnostics import warn
from galaxia.agents.context.tokenizers import Tiktoken


def _stopping(stopped: Optional[Callable[[], bool]]) -> dict:
    """A `Read`'s `stopped`, when the caller gave one: whether the harness has given up on the call."""
    return {"stopped": stopped} if stopped is not None else {}


class Manager(ContextManager):
    def __init__(self, policy: Policy, tokenizer: Optional[Tokenizer] = None):
        self.policy = policy
        self.name = policy.name
        self.tokenizer = tokenizer or getattr(policy, "tokenizer", None) or Tiktoken()
        # What the policy is given when its constructor was not: the tokenizer
        # events are counted with, and Gatherers, to open a group's store
        # outside a read (a background job).
        if getattr(policy, "tokenizer", None) is None:
            policy.tokenizer = self.tokenizer
        if getattr(policy, "gatherers", None) is None:
            policy.gatherers = StoreGroups()
        #: The context sources asked before a read with a conversation (galaxia/agents/context/sources/asking.py's
        #: Asker, the server's, set per request with the request's folder, `cwd`); None: none.
        self.sources = None
        self.cwd: Optional[str] = None
        self._prepared = set()          # database files this manager has set up
        self._specs = {}                # database file -> its properties (store.Spec), while no type is added

    def _conn(self, gatherer_id: str):
        """The process's connection to the group, with the shared tables and
        the policy's in place (checked once per file per manager)."""
        conn = schema.connection(gatherer_id)
        path = db_path(gatherer_id)
        if path not in self._prepared:
            schema.create(conn)
            self._prepare(conn, gatherer_id)
            self._prepared.add(path)
        return conn

    def store(self, gatherer_id: str) -> Store:
        """The gatherer's store, as a policy is given it (galaxia.agents.context.interface.GathererStore)."""
        return Store(self._conn(gatherer_id), gatherer_id)

    def _prepare(self, conn, gatherer_id: str) -> None:
        """The policy's tables, then the types it expects (its contract with
        the harness), in its order, so their ids are the same in every
        group it runs -- and with them a column for every property they
        declare, so whatever the policy's events may carry has its place."""
        self.policy.init(Store(conn, gatherer_id))
        store.register_types(conn, list(self.policy.event_types))

    def init(self, gatherer_id: str, event_types: Iterable[EventType] = ()) -> None:
        """The shared tables; the policy's tables and the types it expects;
        then a row in `event_types` for each of `event_types` (by name, in
        order): a new type, or new properties for one already there."""
        self._specs.pop(db_path(gatherer_id), None)
        conn = schema.connect(gatherer_id)
        try:
            self._prepare(conn, gatherer_id)
            store.register_types(conn, list(event_types))
        finally:
            conn.close()

    def add_event_type(self, gatherer_id: str, event_type: EventType) -> int:
        """One more row in `event_types`, unless the name is defined already;
        either way, that type's id."""
        self._specs.pop(db_path(gatherer_id), None)
        return store.register_type(self._conn(gatherer_id), event_type)

    def _spec(self, gatherer_id: str, type_id=None):
        """The group's properties, as last loaded; loaded again when `type_id`
        is not among its types (added since, maybe by another process)."""
        path = db_path(gatherer_id)
        spec = self._specs.get(path)
        if spec is None or (type_id is not None and type_id not in spec.types):
            spec = self._specs[path] = store.spec(self._conn(gatherer_id))
        return spec

    def insert(self, gatherer_id: str, event: Event) -> Optional[int]:
        """One row in `events`, in its own transaction. Returns the event's
        `row_id`, or None if it was already stored: a duplicate is the same
        event id with the same identifying properties (whatever the others
        say), and the first insert wins. Without an
        id, every insert is a new row. Its `tokens` are stored as given, else
        the tokenizer's count of the payload's JSON. Creates the database if
        `init` was not called. The context sources are not asked: `read` does that.

        Raises:
            TypeError: `event` is not an Event with an int `type_id`, or its
                payload is not JSON-serializable. Nothing is stored.
            LookupError: the group has no event type with that id.
            ValueError: its properties are not what its type declares.
        """
        return self.insert_kept(gatherer_id, event, [])

    def insert_kept(self, gatherer_id: str, event: Event, kept: List[int]) -> Optional[int]:
        """Not part of the interface: `insert`, with the rows of an event the harness took back (`withdraw`) and
        sends again -- in reads again -- added to `kept` (`store.insert`)."""
        rows, back = self.insert_events(gatherer_id, [event])
        kept.extend(back)
        return rows[0]

    def insert_events(self, gatherer_id: str, events: List[Event]) -> Tuple[List[Optional[int]], List[int]]:
        """Not part of the interface: `insert` of each of `events`, in order -> (each one's row id, None where stored
        already; the rows of those the harness took back and sends again). Through the log service, where this process
        writes through one, in one request (`store.insert_events`: what its `follow` tells, in place of the doorbell);
        else each in its own transaction here, the doorbell rung after each."""
        if not events:
            return [], []
        conn = self._conn(gatherer_id)
        spec = self._spec(gatherer_id)
        if any(getattr(e, "type_id", None) not in spec.types for e in events):
            spec = self._specs[db_path(gatherer_id)] = store.spec(conn)      # a type added since, maybe elsewhere
        if self.remote:
            return store.insert_events(conn, events, self.tokenizer, spec, tag={"gatherer": gatherer_id})
        rows, kept = [], []
        for event in events:
            back: List[int] = []
            row_id = store.insert(conn, event, self.tokenizer, spec, kept=back)
            if row_id is not None:
                notify(gatherer_id, "events", event.properties, row_id)
            elif back:                                   # in reads again
                notify(gatherer_id, "events", event.properties)
            rows.append(row_id)
            kept += back
        return rows, kept

    @property
    def remote(self) -> bool:
        """Whether this process writes events through the home's log service (store/log.py): then its `follow`, not the
        doorbell, tells of them."""
        return events_log.service() is not None

    def locate(self, gatherer_id: str, event_id: str, *, properties: Optional[dict] = None) -> Optional[int]:
        """The row id of the event with this id that a read with `properties`
        sees (with them, or with them unset; whichever came first), or None."""
        if not os.path.exists(db_path(gatherer_id)):
            return None
        return store.locate(self._conn(gatherer_id), properties, event_id)

    def latest(self, gatherer_id: str, properties: Optional[dict], n: int, types: Optional[list] = None,
               counted: Optional[list] = None) -> List[tuple]:
        """Not part of the interface: (event id, payload) of the `n` events last stored with these
        properties -- of these `types` alone, when given; `n` counting those of `counted` alone, when given --
        oldest first (`store.latest`): where a harness that re-sends its history picks it up."""
        if not os.path.exists(db_path(gatherer_id)):
            return []
        return store.latest(schema.connection(gatherer_id), properties, n, types, counted)   # a read: no tables to set up

    def latest_row(self, gatherer_id: str, properties: Optional[dict], types: Optional[list] = None) -> Optional[int]:
        """Not part of the interface: the row of the newest event `latest` would name (`store.latest_row`), None
        if there is none."""
        if not os.path.exists(db_path(gatherer_id)):
            return None
        return store.latest_row(schema.connection(gatherer_id), properties, types)

    def event_types(self, gatherer_id: str) -> List[EventType]:
        """The gatherer's types, in the order defined, with their ids."""
        if not os.path.exists(db_path(gatherer_id)):
            return []
        return store.event_types(self._conn(gatherer_id))

    def last_inserted_at(self, gatherer_id: str) -> Optional[float]:
        """Not part of the interface: when the group's most recent event was
        stored, as seconds since the epoch (UTC), or None when it has none."""
        if not os.path.exists(db_path(gatherer_id)):
            return None
        stamp = store.last_inserted_at(self._conn(gatherer_id))
        return datetime.fromisoformat(stamp).timestamp() if stamp else None

    # ------------------------------------------------------------ reads

    def read(self, gatherer_id: str, row_id: int, *, properties: Optional[dict] = None) -> list:
        """The policy's context for the next model call of `properties`, in
        response to the event `row_id`, logged as a read (with that row id,
        the policy's name and its basis). First the context sources are asked
        (`sources`) and what they answer is stored after
        everything inserted so far, so the context is built from it too. A
        group with no database reads as empty, and asks none."""
        return self._context(gatherer_id, row_id, properties)[0].items

    def _context(self, gatherer_id: str, row_id: int, properties: Optional[dict],
                 limit: Optional[int] = None, preamble: Optional[List[dict]] = None,
                 process: Optional[dict] = None, run: Optional[str] = None,
                 stopped: Optional[Callable[[], bool]] = None) -> Tuple[Context, Optional[int]]:
        """(the policy's context, the read_id it was logged as; None: an empty context, not logged).
        `limit` is the harness's own limit the call stated (`Read.limit`); `preamble` what it sends
        besides its messages ([{name, text}]), kept with the read, as are `process`, the harness's process
        that made the call ({"pid", "started"}), and `run`, the harness's run that made it. `stopped`: whether
        the harness has given up on the call (`Read.stopped`)."""
        if not os.path.exists(db_path(gatherer_id)):
            return Context(), None
        if self.sources is not None:
            try:
                self.sources.ask(self, gatherer_id, properties, self.cwd)
            except Exception as exc:  # noqa: BLE001 - a source never fails a read
                warn(f"context sources not asked: {exc!r}")
        conn = self._conn(gatherer_id)
        ids = [store.record_preamble(conn, p["name"], p["text"], self.tokenizer) for p in preamble or ()]
        ctx = self.policy.read(Store(conn, gatherer_id), Read(gatherer_id, dict(properties or {}), row_id, limit,
                                                              fixed_tokens=store.preamble_tokens(conn, preamble),
                                                              **_stopping(stopped)))
        read_id = None
        if ctx.items:
            read_id = store.record_read(conn, properties, ctx.refs, manager=self.policy.name, basis=ctx.basis,
                                        row_id=row_id, est_tokens=ctx.tokens, limit_tokens=limit, preamble_ids=ids,
                                        sent_tokens=self.sent_tokens(conn, ctx, preamble), process=process, run=run)
            notify(gatherer_id, "read", properties, read_id)
        return ctx, read_id

    @staticmethod
    def sent_tokens(conn, ctx: Context, preamble: Optional[List[dict]]) -> int:
        """All a read's context sends -- every item, and the preamble -- by the sizes stored now."""
        rows = store.rows_by_id(conn, [r.row_id for r in ctx.refs if r.row_id is not None])
        made = store.made_items(conn, [r.made_id for r in ctx.refs if r.made_id is not None])
        return (sum(rows[r.row_id].tokens or 0 for r in ctx.refs if r.row_id in rows)
                + sum(made[r.made_id][2] or 0 for r in ctx.refs if r.made_id in made)
                + store.preamble_tokens(conn, preamble))

    def compacted(self, gatherer_id: str, row_id: int, *, properties: Optional[dict] = None,
                  limit: Optional[int] = None, preamble: Optional[List[dict]] = None,
                  stopped: Optional[Callable[[], bool]] = None) -> str:
        """Not part of the interface: the harness compacted its own history, in response to the event
        `row_id` -- the policy is asked to build now, and waited for (`Policy.request_build`, COMPACTION),
        until the harness gives up on the call (`stopped`). What it came to, in the policy's words; "" for a
        policy that does not build, or a group with no database."""
        if not os.path.exists(db_path(gatherer_id)):
            return ""
        conn = self._conn(gatherer_id)
        got = self.policy.request_build(Store(conn, gatherer_id),
                                        Read(gatherer_id, dict(properties or {}), row_id, limit,
                                             fixed_tokens=store.preamble_tokens(conn, preamble), **_stopping(stopped)),
                                        COMPACTION, wait=True)
        return got.get("status") or ("failed" if "failed" in got else "")

    def requested(self, gatherer_id: str, *, properties: Optional[dict] = None, min_messages: int = 0) -> dict:
        """Not part of the interface: a build a reader asked for, outside any call (`Policy.request_build`,
        READER): started in the background, not waited for. What came of it, in the policy's words; {} for a
        policy that does not build, or a group with no database."""
        if not os.path.exists(db_path(gatherer_id)):
            return {}
        conn = self._conn(gatherer_id)
        return self.policy.request_build(Store(conn, gatherer_id),
                                         Read(gatherer_id, dict(properties or {}), store.high_water(conn)),
                                         READER, min_messages=min_messages)

    def context_only(self, gatherer_id: str, row_id: int, *, properties: Optional[dict] = None,
                     limit: Optional[int] = None, preamble: Optional[List[dict]] = None) -> Tuple[List[dict], dict]:
        """Not part of the interface: the policy's context for `properties` in response to the event
        `row_id`, as `read_logged` answers it, but read only -- the group's state is as it was:
        no source asked, no read logged, no build or check started, and whatever else the policy writes
        as it reads (its notices, a build it adopts, a step it stubs) written to copies of the tables it
        writes, thrown away after (`Overlay`: the database read in place). For a harness's side call (a
        prompt suggestion) that should see the context the next call would, without being one, and
        costs what that read does. (events, {"tokens", "budget", "basis", "sent_tokens"}); ([], {}) for
        a group with no database."""
        if not os.path.exists(db_path(gatherer_id)):
            return [], {}
        conn = self._conn(gatherer_id)                  # (its -wal and -shm kept: what a read-only one reads)
        side = Overlay(db_path(gatherer_id), paths.log_db())
        try:
            jobs, self.policy.jobs = getattr(self.policy, "jobs", None), None
            try:
                ctx = self.policy.read(Store(side, gatherer_id, paths.log_db(), quiet=True),
                                       Read(gatherer_id, dict(properties or {}), row_id, limit,
                                            fixed_tokens=store.preamble_tokens(conn, preamble)))
            finally:
                self.policy.jobs = jobs
            sizes = {"tokens": ctx.tokens, "budget": ctx.budget, "basis": ctx.basis}
            if not ctx.items:
                return [], sizes
            sizes["sent_tokens"] = self.sent_tokens(side, ctx, preamble)
            opened = store.basis_opened(side, properties, ctx.basis)     # no read made from it before: now
            return self.as_events(side, ctx, made_ids=False,
                                  opened=row_id if opened is None and ctx.basis is not None else opened), sizes
        finally:
            side.close()

    def read_events(self, gatherer_id: str, row_id: int, *, properties: Optional[dict] = None) -> List[dict]:
        """Not part of the interface: `read`, as events -- what the server
        answers. A stored event comes back as it was given, `{"type": its
        type's name, "id": its id, "payload": its payload}`; the policy's own
        message is an `ag` message, `{"type": "ag", "name", "text"}`
        (galaxia/agents/context/interface/format.py). Any other item a policy made is left
        out."""
        return self.read_logged(gatherer_id, row_id, properties=properties)[0]

    def read_logged(self, gatherer_id: str, row_id: int, *, properties: Optional[dict] = None,
                    limit: Optional[int] = None, preamble: Optional[List[dict]] = None,
                    process: Optional[dict] = None, run: Optional[str] = None,
                    stopped: Optional[Callable[[], bool]] = None) -> Tuple[List[dict], Optional[int], dict]:
        """Not part of the interface: `read_events`, with the read_id the read
        was logged as (None: nothing returned, nothing logged) -- what the
        provider's count of the call is later recorded against (`record_real_tokens`) --
        and its sizes by the policy's count: {"tokens", "budget", "basis"} (`Context`: what the
        policy budgets, its budget, and what it was built from), and "sent_tokens", all the call sends -- every
        item and the preamble -- as the provider counts it too. `limit` is the harness's
        own limit the call stated (`Read.limit`); `preamble`, what it sends besides its
        messages ([{name, text}]); `process`, the harness's process that made the call ({"pid", "started"});
        `run`, the harness's run that made it, as its launcher named it; `stopped`, whether the harness has
        given up on the call (`Read.stopped`: a read waiting for its build returns then)."""
        ctx, read_id = self._context(gatherer_id, row_id, properties, limit, preamble, process, run, stopped)
        sizes = {"tokens": ctx.tokens, "budget": ctx.budget, "basis": ctx.basis}
        if not ctx.items:
            return [], None, sizes
        conn = self._conn(gatherer_id)
        sizes["sent_tokens"] = self.sent_tokens(conn, ctx, preamble)          # as the read log keeps it
        return self.as_events(conn, ctx, opened=store.basis_opened(conn, properties, ctx.basis)), read_id, sizes

    @staticmethod
    def as_events(conn, ctx: Context, made_ids: bool = True, opened: Optional[int] = None) -> List[dict]:
        """A context as the server answers it: a stored event as it was given, `{"type", "id",
        "payload"}`, with its size as stored (`tokens`) and whether that is the provider's count
        (`counted`) -- and, when the context switched to its basis at the row `opened`
        (`store.basis_opened`), `before_basis` on an event from before that row and `opens_basis` on
        that row's; the policy's own message an `ag` message, `{"type": "ag", "name", "text"}`, with
        its `made_id` (unless `made_ids` is false: an id a read-only read made names nothing)."""
        rows = store.rows_by_id(conn, [r.row_id for r in ctx.refs if r.row_id is not None])
        counted = store.counted_rows(conn, rows)
        out = []
        for item, ref in zip(ctx.items, ctx.refs):
            if ref.row_id is not None and ref.row_id in rows:
                row = rows[ref.row_id]
                event = {"type": row.type.name, "id": row.event_id, "payload": row.payload,
                         "tokens": row.tokens, "counted": row.row_id in counted}
                if opened is not None and row.row_id <= opened:
                    event["before_basis" if row.row_id < opened else "opens_basis"] = True
                out.append(event)
            elif is_ag(item):
                ag = {"type": AG, "name": item.get("name"), "text": item["text"]}
                out.append(dict(ag, made_id=ref.made_id) if made_ids else ag)
        return out

    def claim(self, gatherer_id: str, session: str, process: dict, by: str = "call") -> dict:
        """Not part of the interface: `process` ({"pid", "started"}) opens `session`, unless another
        process that still runs has it open and does not yield (`store.claim`): {"claimed", "holder"?,
        "took_over"?}."""
        got = store.claim(self._conn(gatherer_id), session, process, by)
        if got["claimed"]:
            notify(gatherer_id, "open")          # no property named: every stream of the group looks
        return got

    def record_real_tokens(self, gatherer_id: str, read_id: int, tokens: int) -> bool:
        """Not part of the interface: record the provider's count of the context
        read `read_id` returned -- the model call's input tokens, reported after
        it -- for the policy to see on the read log (`last_read`). Whether that
        read exists."""
        if not os.path.exists(db_path(gatherer_id)):
            return False
        found = store.record_real_tokens(self._conn(gatherer_id), read_id, tokens)
        if found:
            notify(gatherer_id, "counts", None, read_id)
        return found

    def record_gap(self, gatherer_id: str, properties: Optional[dict], at: Optional[str] = None,
                   process: Optional[dict] = None, run: Optional[str] = None) -> Optional[int]:
        """Not part of the interface: a gap in the read log (`store.record_gap`) -- a call whose read was cut off, the
        context server restarted under it. Its read_id; None for a group with no database."""
        if not os.path.exists(db_path(gatherer_id)):
            return None
        read_id = store.record_gap(self._conn(gatherer_id), properties, at=at, process=process, run=run)
        notify(gatherer_id, "read", properties, read_id)
        return read_id

    def withdraw(self, gatherer_id: str, properties: Optional[dict], row_ids, read_id: Optional[int] = None) -> int:
        """Not part of the interface: withdraw these events (`store.withdraw`) -- the harness took them back: stored
        for a model call it hung up on, and not in what it sends after. They stay stored but are in no read, until
        it sends one again. How many were withdrawn."""
        if not os.path.exists(db_path(gatherer_id)):
            return 0
        n = store.withdraw(self._conn(gatherer_id), row_ids, read_id, properties, tag={"gatherer": gatherer_id})
        if n and not self.remote:
            notify(gatherer_id, "events", properties)
        return n

    def record_counts(self, gatherer_id: str, properties: Optional[dict], events: dict, made: dict,
                      preamble: list, left_out: Optional[dict] = None) -> dict:
        """Not part of the interface: sizes the model's provider counted after the fact -- of
        events by id, made items by id, preamble parts (name, text, tokens) -- in place of the
        tokenizer's (`store.record_counts`): what the policy then sizes contexts by."""
        if not os.path.exists(db_path(gatherer_id)):
            return {"events": 0, "made": 0, "preamble": 0}
        counted = store.record_counts(self._conn(gatherer_id), properties, events, made, preamble, left_out,
                                      tag={"gatherer": gatherer_id})
        if counted["made"] or counted["preamble"] or left_out or (counted["events"] and not self.remote):
            notify(gatherer_id, "counts", properties)          # (the events' told by the log service's follow)
        return counted

    def uncounted(self, gatherer_id: str, properties: Optional[dict], event_ids) -> List[str]:
        """Not part of the interface: those of the events with these ids (and properties) the model's
        provider has not counted yet (`store.uncounted`): what a harness that counts them still has to."""
        if not os.path.exists(db_path(gatherer_id)):
            return []
        return store.uncounted(self._conn(gatherer_id), properties, event_ids)

    def insert_at(self, gatherer_id: str, events: List[Event], times: List[Optional[str]]) -> None:
        """Not part of the interface: `events` stored in one transaction, each at its time (`times`, UTC, ISO; None:
        now) -- what happened before they were recorded as events, copied in once (`store.insert_many`: one stored
        already skipped). The context sources are not asked."""
        if events:
            store.insert_many(self._conn(gatherer_id), events, self.tokenizer, times, tag={"gatherer": gatherer_id})
            if not self.remote:
                notify(gatherer_id, "events", None)

    def old_tables(self, gatherer_id: str, by: Optional[str] = None, types=(), first: int = 0) -> dict:
        """Not part of the interface: what an older file's tables kept that are no longer kept (`store.old_tables`),
        for the harness side to copy into events once; {} with no database."""
        if not os.path.exists(db_path(gatherer_id)):
            return {}
        return store.old_tables(self._conn(gatherer_id), by, types, first)

    def mark_migrated(self, gatherer_id: str, name: str) -> None:
        """Not part of the interface: that the one-time copy `name` was made (`store.mark_migrated`)."""
        store.mark_migrated(self._conn(gatherer_id), name)

    def bulk_load(self, gatherer_id: str, events, *, properties: Optional[dict] = None):
        """Not part of the interface: store a whole recorded history in one
        transaction (`store.insert_many`: duplicates skipped, nothing stored
        on an error), each event with `properties` besides its own (its own
        win), then let the policy prepare from it (`Policy.bulk_loaded`, with
        `properties`); returns what the policy returns. The context sources are not
        asked."""
        conn = self._conn(gatherer_id)
        given = dict(properties or {})
        events = [replace(e, properties={**given, **(e.properties or {})}) if given and isinstance(e, Event) else e
                  for e in events]
        store.insert_many(conn, events, self.tokenizer, tag={"gatherer": gatherer_id})
        if not self.remote:
            notify(gatherer_id, "events", given)
        return self.policy.bulk_loaded(Store(conn, gatherer_id), gatherer_id, given)
