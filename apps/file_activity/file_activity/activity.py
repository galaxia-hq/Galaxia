"""What each tool call of an agent's did to files, found on disk as the calls ran -- not told from what the calls say
alone -- recorded as events of the agent's (`file_touched`) through the app's host, for the platform's Files views
(Chat's, the Files app's, LaTeX's who-changed, `galaxia actors who`). Followed from the log as the agents' calls are
stored (the host's `watched`), the agents' folders watched (galaxia/utils/files/watch.py) from their first call on:

    an answer of the agent's ends (`reply_end`),   `started`: the files its calls name (its `reply_part`s), looked at
    its calls recorded as it streamed               as they are now (touches.py's `before`); the agent's folder watched,
                                                    the changes reported taken from when the answer began to come back
                                                    (the hook's `began`, else its call's `model_call`) -- a harness may
                                                    run a call as soon as it has streamed in
    the agent's next call stores the results        `arrived`: a moment later (SETTLE after they were stored), each call
    of those calls (`tool_output`)                  checked (touches.py's `check`): what it read and changed, where the
                                                    files say so -- and recorded (`file_touched`)

Results stored before their answer's end was seen (codex runs a call as soon as the answer has streamed it) wait for
it (END_WAIT), and are checked against it once it comes. A call that already has records (the hook's, before this app
recorded them: the switch from it) is not recorded again: the app watches `file_touched` too, and in its first minutes
holds what it found a little (SWITCH_WAIT) for such records to come -- the files looked at when the hook looked at them,
only the storing later. Nothing here holds up a model call: it runs beside them.

An agent whose machine tools an executor runs (DESIGN.md, "Step 23"): the executor records what each of its file
calls read and changed, exactly (`file_touched` of its own, the `app` property its), on the machine it runs on. A
call of the agent's own that edits files (an edit, a write, a patch: Codex's apply_patch, whose file reads and writes
reach the executor without the call's id) in an answer during which the executor recorded files for it is the
executor's to record: it is not recorded here too (EDITS) -- here it would be found a second time, or, the executor on
another machine, as touching nothing.

A galaxia_exec program's calls (DESIGN.md, "Step 33") are the platform's records (`exec_call`), each as it came back,
with the id its executor's records of it carry, `<run>:<n>` (PROGRAM_CALL; the feed hands each machine call as its call
and result: `program`). A file tool's (read, write, replace, grep, glob) is its executor's to record, exactly. A command
(`run`), which its executor does not record, is checked here as a shell call is, over its own time (`program_ran`) --
with no look at its files before it ran, its calls being known only as each comes back: what it changed is told from
the watcher and the lines last seen of the file (a file a program's file tool wrote: not seen since), only what changed
while it ran (`_theirs`: a write of the program's file tool just before it, reported late; `_after`: a change after it
came back, its next calls'). Its output cut (the record's) is not its whole: its reads unsplit. Its times are the
platform's (exec_call's at and took), its files' the machine's they are on: the two clocks taken as the same.
"""
import os
import queue
import re
import threading
import time
from collections import OrderedDict
from typing import Callable, Dict, List, Optional, Tuple

from galaxia.utils.files import touches
from galaxia.utils.files.touches import Shape, ToolCall
from galaxia.utils.files.watch import LAG, Watcher

SETTLE = 0.3                # seconds after a call's results are stored before they are checked: the watcher's last
                            # reports of what the calls changed, to come in (macOS's come in ~20 ms)
END_WAIT = 10.0             # seconds results stored before their answer's end wait for it
SEEN_FILES = 256            # the files whose lines, as last seen, are kept: a change to one no call names
SEEN_BYTES = 32 << 20       # is shown at its lines
KEPT_CALLS = 20_000         # calls seen recorded (theirs or the hook's), and calls seen made, kept by id
SWITCH_SPAN, SWITCH_WAIT = 180.0, 2.0   # in its first SWITCH_SPAN seconds, what each check found is held SWITCH_WAIT
                                        # before it is stored, for the hook's records of the same calls to come (an
                                        # update from the hook to this app): a call they record is not recorded again
APP = "file_activity"       # this app's name: a `file_touched` another app put in is an executor's (module doc)
EDITS = (Shape.EDIT, Shape.WRITE, Shape.PATCH)   # the calls an executor's records stand for (module doc)
CHANGES = ("created", "modified", "deleted")     # a record's `how` that changes its file
#: A galaxia_exec program's call's id (the platform's exec.ts's CALL_ID): its run's, and its place in it.
PROGRAM_CALL = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:\d+$")


#: What a call did to a file, as the event that records it (`file_touched`): the hook's record, its id the same, so
#: one made by both (the switch from it) is one event.
record = touches.record


class _Kept(OrderedDict):
    def keep(self, key, value=True) -> None:
        self[key] = value
        self.move_to_end(key)
        while len(self) > KEPT_CALLS:
            self.popitem(last=False)


class Activity:
    """The app's: `take(events)` for each watched batch, in order. `insert(events, group, channel)` stores records;
    `log(line)` says what happened."""

    def __init__(self, insert: Callable[[List[dict], str, str], None], log: Callable[[str], None] = lambda line: None,
                 watcher: Optional[Watcher] = ..., born: Optional[float] = None,
                 look_back: Optional[Callable[[str, str, int], List[dict]]] = None):
        self.insert, self.log, self.look_back = insert, log, look_back
        self.watcher = Watcher(log=log) if watcher is ... else watcher
        if self.watcher is not None and hasattr(self.watcher, "_backend"):
            self.watcher._backend()                      # the system's watcher made now, not on the first call's events
        self.born = time.time() if born is None else born
        self.lock = threading.Lock()
        self.answers: Dict[Tuple[str, str], Dict[str, dict]] = {}   # (channel, answer id) -> its calls so far, by id
        self.began: Dict[Tuple[str, str], float] = {}               # (channel, answer id) -> its first piece's time
        self.turn_at: Dict[str, float] = {}                         # channel -> its newest call's time (`model_call`)
        self.open: Dict[str, dict] = {}                             # channel -> the answer whose calls run
        self.early: Dict[str, dict] = {}                            # channel -> results stored before their answer's end
        self.calls = _Kept()                                        # call id -> the call (its `tool_call`), any channel
        self.recorded = _Kept()                                     # call ids with records already
        self.executed: Dict[str, float] = {}                        # channel -> when an executor last recorded for it
        self.seen: "OrderedDict[str, List[str]]" = OrderedDict()
        self.ended = _Kept()                                        # a program's call's id -> when it came back
        self.wrote = _Kept()                                        # a program's call's id -> what its executor wrote
        self.checks: "queue.Queue" = queue.Queue()                  # checks, done one at a time in the order due
        threading.Thread(target=self._checking_in_order, name="files-check", daemon=True).start()

    # -- what the host hands

    def take(self, events: List[dict]) -> None:
        """A batch of what agents did, in the order it was stored: each call's results arrive with the call that carried
        them -- those a batch holds of one call, together, before that agent's next answer is taken."""
        results: Dict[str, dict] = {}                               # channel -> {at, group, cwd, results}
        for e in events:
            try:
                if e.get("type") in ("model_call", "reply_part", "reply_end") and e.get("agent") in results:
                    self._arrive(e["agent"], results.pop(e["agent"]))    # its next call, or answer: these first
                self._one(e, results)
            except Exception as exc:  # noqa: BLE001 - one event's trouble is its own
                self.log(f"[{e.get('agent')}] files: an event not read ({exc!r})")
        for channel, got in results.items():
            self._arrive(channel, got)

    def _arrive(self, channel: str, got: dict) -> None:
        self.arrived(channel, got["group"], got["cwd"], got["results"], got["calls"], got["at"], got["db"], got["row"])

    def _one(self, e: dict, results: dict) -> None:
        typ, channel, cwd = e.get("type"), str(e.get("agent") or ""), e.get("cwd")
        if not channel:
            return
        if cwd and self.watcher is not None:
            self.watcher.watch(cwd)
        payload = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        props = e.get("properties") or {}
        if typ == "model_call":
            if payload.get("kind") in ("turn", None) and isinstance(e.get("at"), (int, float)):
                self.turn_at[channel] = e["at"]
        elif typ == "file_touched":
            cid = payload.get("call") or props.get("call_id")
            if cid:
                with self.lock:
                    self.recorded.keep(cid)
            if props.get("app") and props.get("app") != APP:        # an executor's (module doc)
                with self.lock:
                    self.executed[channel] = max(self.executed.get(channel, 0.0), e.get("at") or time.time())
                    path = payload.get("path")
                    if isinstance(cid, str) and PROGRAM_CALL.match(cid) and payload.get("how") in CHANGES \
                            and isinstance(path, str):                  # a program's file tool's change: the lines
                        self.wrote.keep(cid, self.wrote.get(cid, frozenset()) | {path})   # last seen of it, no more
                        self.seen.pop(path, None)
        elif typ == "exec_call":
            ran = e.get("program")
            if isinstance(ran, dict) and isinstance(ran.get("at"), (int, float)):
                with self.lock:
                    self.ended.keep(ran["call"]["id"], ran["at"])
                self.program_ran(channel, e.get("group"), cwd, ran)
        elif typ == "reply_part":
            answer = str(props.get("answer_id") or "")
            key = (channel, answer)
            with self.lock:
                self.began.setdefault(key, e.get("at") or time.time())
                calls = self.answers.setdefault(key, {})
                for p in e.get("parts") or []:
                    if p.get("kind") == "call" and p.get("id") and not p.get("server"):
                        calls[p["id"]] = p
        elif typ == "reply_end":
            answer = str(props.get("answer_id") or "")
            key = (channel, answer)
            with self.lock:
                calls = self.answers.pop(key, {})
                first = self.began.pop(key, None)
                for k in [k for k in self.answers if k[0] == channel]:   # an answer of the channel's never ended
                    self.answers.pop(k, None)
                    self.began.pop(k, None)
            began = payload.get("began") if isinstance(payload.get("began"), (int, float)) else None
            since = began or self.turn_at.get(channel) or first
            self.started(channel, cwd, calls, since)
        elif typ == "tool_call":
            for p in e.get("parts") or []:
                if p.get("kind") == "call" and p.get("id") and not p.get("server"):
                    with self.lock:
                        self.calls.keep(p["id"], p)
        elif typ == "tool_output":
            got = results.setdefault(channel, {"at": e.get("at") or time.time(), "group": e.get("group"),
                                               "cwd": cwd, "results": OrderedDict(), "calls": {}, "db": e.get("db"),
                                               "row": e.get("row")})
            for p in e.get("parts") or []:
                if p.get("kind") == "result" and p.get("id"):
                    got["results"][p["id"]] = p
        if typ in ("tool_call",) and channel in results:            # a call stored with its results (one request)
            for p in e.get("parts") or []:
                if p.get("kind") == "call" and p.get("id"):
                    results[channel]["calls"][p["id"]] = p

    # -- a galaxia_exec program's commands

    def program_ran(self, channel: str, group: Optional[str], cwd: Optional[str], ran: dict) -> None:
        """A program's machine call came back (the feed's `program`: its call and result, from when to when it ran): a
        command checked SETTLE after, as a shell call is, over its own time -- no look at its files before it ran (its
        calls are known only as each comes back): what it changed is told from the watcher and the lines last seen. A
        file tool's call (a read, a write, an edit, a search) is its executor's to record (module doc)."""
        call = ToolCall.of(ran["call"])
        if (call.view or {}).get("shape") != Shape.SHELL or not call.id or not isinstance(ran.get("began"), (int, float)):
            return
        res = ran.get("result") or {}
        text = None if res.get("own") is False else str(res.get("text") or "")     # cut: its reads unsplit
        run, _, n = call.id.rpartition(":")
        opened = {"at": ran["began"], "was": {}, "run": run, "n": int(n) if n.isdigit() else 0, "ended": ran["at"]}
        self.checks.put((ran["at"] + SETTLE, (channel, group, cwd, [(call.id, call, text, bool(res.get("error")))],
                                              opened, ran["at"])))

    def _theirs(self, opened: dict) -> set:
        """The files an earlier call of the same program had its executor write, not changed since that call came back
        (by their modification time): not the command's, though the watcher may report them in its time -- a write
        just before it, reported late."""
        out = set()
        with self.lock:
            wrote = [(self.wrote.get(f"{opened['run']}:{m}"), self.ended.get(f"{opened['run']}:{m}"))
                     for m in range(1, opened["n"])]
        for paths, ended in wrote:
            for path in paths or ():
                try:
                    if ended is not None and os.stat(path).st_mtime <= ended + LAG:
                        out.add(path)
                except OSError:
                    continue
        return out

    @staticmethod
    def _after(watched: dict, ended: float) -> set:
        """The files changed after a program's command came back (by their modification time): its next calls',
        reported in the time its check waits for reports (SETTLE)."""
        out = set()
        for path in watched:
            try:
                if os.stat(path).st_mtime > ended + LAG:
                    out.add(path)
            except OSError:
                continue
        return out

    # -- an answer's end, and its calls' results

    @staticmethod
    def _opened(cwd: Optional[str], calls: Dict[str, dict], since: Optional[float]) -> dict:
        """An answer's calls and the files they name, as they are now (`touches.before`)."""
        tools = {cid: ToolCall.of(p) for cid, p in calls.items()}
        named = {}
        for cid, call in tools.items():                   # a script's own calls: the files they name
            if call.calls:
                for n, inner in enumerate(call.calls):
                    named[f"{cid}#{n}"] = inner
            else:
                named[cid] = call
        return {"at": since or time.time(), "calls": tools, "parts": calls, "cwd": cwd,
                "was": touches.before(named, cwd)}

    def started(self, channel: str, cwd: Optional[str], calls: Dict[str, dict], since: Optional[float]) -> None:
        """An answer of the agent's has ended: the files its calls name, as they are now (`touches.before`)."""
        try:
            if not calls:
                self.open.pop(channel, None)
                return
            opened = self._opened(cwd, calls, since)
            tools = opened["calls"]
            if cwd and self.watcher is not None:
                self.watcher.watch(cwd)
            early = self.early.get(channel)
            if early is not None and any(i in tools for i in early["ids"]):     # its calls' results came first
                early["opened"] = opened
                early["end"].set()
                return
            self.open[channel] = opened
        except Exception as exc:  # noqa: BLE001
            self.log(f"[{channel}] files: not looked at before the calls ran: {exc!r}")

    def arrived(self, channel: str, group: Optional[str], cwd: Optional[str], results: Dict[str, dict],
                stored: Dict[str, dict], at: float, db: Optional[str] = None, row: Optional[int] = None) -> None:
        """Results of the agent's calls were stored: checked SETTLE after, against their answer (`started`) -- or, its
        end not seen, against it as the log has it (`_answer`: the app started since); or, stored before its end,
        once it is (END_WAIT at most)."""
        try:
            ids = list(results)
            opened = self.open.pop(channel, None)
            if opened is not None and ids and not any(i in opened["calls"] for i in ids):
                opened = None                             # an earlier answer's: not these results'
            if opened is None and ids and channel not in self.early:
                opened = self._answer(channel, cwd, ids, db, row)
            if opened is None and ids:
                early = self.early[channel] = {"ids": ids, "end": threading.Event(), "opened": None}
                threading.Thread(target=self._later, args=(channel, group, cwd, results, stored, early, at),
                                 name="files-early", daemon=True).start()
            else:
                self._checking(channel, group, cwd, results, stored, opened, at)
        except Exception as exc:  # noqa: BLE001
            self.log(f"[{channel}] files: not checked: {exc!r}")

    def _answer(self, channel: str, cwd: Optional[str], ids: List[str], db: Optional[str],
                row: Optional[int]) -> Optional[dict]:
        """The answer that made calls `ids`, as the log has it before row `row` -- one whose end this app did not see (it
        started since, or the call ran longer than it has kept it), or whose end was never stored (the hook that had it
        restarted before it stored it; codex's results, stored before their answer's end): its calls looked at now, its
        window from when it began (its end's `began`, else its call's `model_call`, else its first piece). None: no
        piece of it there (waited for, as results before their answer's end are)."""
        if self.look_back is None or not db or not row:
            return None
        try:
            got = self.look_back(db, channel, row)
        except Exception as exc:  # noqa: BLE001
            self.log(f"[{channel}] files: its answer not looked back for ({exc!r})")
            return None
        answer, calls, began, ended, turn, first = None, {}, None, False, None, None
        for e in got:                                     # newest first
            props = e.get("properties") or {}
            if e.get("type") == "reply_part" and answer is None:
                if any(p.get("kind") == "call" and p.get("id") in ids for p in e.get("parts") or []):
                    answer = props.get("answer_id")
            if e.get("type") == "model_call" and answer is not None and turn is None and \
                    (e.get("payload") or {}).get("kind") in ("turn", None):
                turn = e.get("at")
        if answer is None:
            return None
        for e in got:
            props = e.get("properties") or {}
            if props.get("answer_id") != answer:
                continue
            if e.get("type") == "reply_end":
                ended = True
                p = e.get("payload") or {}
                began = p.get("began") if isinstance(p.get("began"), (int, float)) else None
            elif e.get("type") == "reply_part":
                for p in e.get("parts") or []:
                    if p.get("kind") == "call" and p.get("id") and not p.get("server"):
                        calls[p["id"]] = p
                first = e.get("at")
        if not calls:
            return None
        self.log(f"[{channel}] files: its answer's end not seen here: as the log has it"
                 + ("" if ended else " (its end not stored)"))
        return self._opened(cwd, dict(reversed(list(calls.items()))), began or turn or first)

    def _later(self, channel, group, cwd, results, stored, early, at) -> None:
        early["end"].wait(END_WAIT)
        if self.early.get(channel) is early:
            del self.early[channel]
        self._checking(channel, group, cwd, results, stored, early["opened"], at)

    def _checking(self, channel: str, group: Optional[str], cwd: Optional[str], results: Dict[str, dict],
                  stored: Dict[str, dict], opened: Optional[dict], at: float) -> None:
        """The results of `opened`'s calls (None: of the calls stored with them, or seen before) checked."""
        try:
            if opened:
                calls = dict(opened["parts"])
                ids = [i for i in calls if i in results]
                cwd = opened["cwd"] or cwd
            else:
                with self.lock:
                    calls = {i: stored.get(i) or self.calls.get(i) for i in results}
                calls = {i: p for i, p in calls.items() if p}
                ids = [i for i in results if i in calls]
            entries = []
            for i in ids:
                part, res = calls[i], results[i]
                call = ToolCall.of(part)
                script = res.get("script") if isinstance(res.get("script"), list) else None
                if call.calls and script:                    # a script: the calls it made, each with its own result
                    for n, inner in enumerate(script):
                        own = call.calls[n] if n < len(call.calls) else ToolCall(None, inner.get("name") or "",
                                                                                  inner.get("input"))
                        r = inner.get("result")
                        if r is None:
                            continue
                        entries.append((inner.get("id") or f"{i}#{n}",
                                        ToolCall(inner.get("id"), inner.get("name") or own.name, inner.get("input"),
                                                 own.action, view=own.view),
                                        None if r.get("own") is False else r.get("text") or "",   # its output in
                                        bool(r.get("error"))))                                    # the script's: where?
                    continue
                text = res.get("shown") if res.get("shown") is not None else res.get("text")
                entries.append((i, call, text or "", bool(res.get("error"))))
            if not entries:
                return
            self.checks.put((at + SETTLE, (channel, group, cwd, entries, opened, at)))
        except Exception as exc:  # noqa: BLE001
            self.log(f"[{channel}] files: not checked: {exc!r}")

    def _checking_in_order(self) -> None:
        """Each check once it is due (SETTLE after its results were stored), one at a time, in the order the results
        were stored: what one call changed is looked at before the next call's check takes the files' lines as seen."""
        while True:
            due, args = self.checks.get()
            wait = due - time.time()
            if wait > 0:
                time.sleep(wait)
            self._check(*args)

    def _check(self, channel: str, group: Optional[str], cwd: Optional[str], entries: list, opened: Optional[dict],
               at: float) -> None:
        try:
            with self.lock:
                done = [e for e in entries if e[0] in self.recorded]
                executed = self.executed.get(channel)
            if done:                                     # recorded already (the hook's, before the switch)
                entries = [e for e in entries if e[0] not in self.recorded]
                if not entries:
                    return
            if executed is not None and executed >= (opened["at"] - LAG if opened else 0.0):
                entries = [e for e in entries if (e[1].view or {}).get("shape") not in EDITS]   # the executor's
                if not entries:
                    return
            found = self.touches(cwd, entries, opened, at + SETTLE)
            events = [record(t) for t in found if isinstance(t.get("call_id"), str) and t["call_id"]]
            files = len({t["path"] for t in found if t.get("path")})
            if not (events and group):
                return
            if time.time() - self.born < SWITCH_SPAN:        # the hook's records of the same calls may yet come
                timer = threading.Timer(SWITCH_WAIT, self._keep, args=(channel, group, events, len(entries), files))
                timer.daemon = True
                timer.start()
            else:
                self._keep(channel, group, events, len(entries), files)
        except Exception as exc:  # noqa: BLE001
            self.log(f"[{channel}] files: not checked: {exc!r}")

    def _keep(self, channel: str, group: str, events: List[dict], checked: int, files: int) -> None:
        """The records stored -- but those of a call recorded meanwhile (the hook's, before the switch)."""
        try:
            with self.lock:
                events = [e for e in events if e["payload"]["call"] not in self.recorded]
                for e in events:
                    self.recorded.keep(e["payload"]["call"])
            if events:
                self.insert(events, group, channel)
            self.log(f"[{channel}] files: {checked} calls checked, {files} files: {len(events)} recorded")
        except Exception as exc:  # noqa: BLE001
            self.log(f"[{channel}] files: not recorded: {exc!r}")

    def touches(self, cwd: Optional[str], entries: list, opened: Optional[dict], until: float) -> List[dict]:
        """What the calls did to files (touches.check), the changes the watcher saw from when the answer began to
        `until` among them; the lines of each file they touched kept, as now seen (the hook's own rules, as were)."""
        watched = self.watcher.between(opened["at"], until) if opened and self.watcher is not None else {}
        if opened and "run" in opened:                    # a program's command: only what changed while it ran
            for path in self._theirs(opened) | self._after(watched, opened["ended"]):
                watched.pop(path, None)
        was = dict(opened["was"]) if opened else {}
        for path, look in list(was.items()):
            if look is None or look.mtime < opened["at"] - LAG:
                continue
            del was[path]                                  # changed by a call run as it streamed in
            if look.birth is not None and look.birth >= opened["at"] - LAG:
                watched[path] = "created"
            else:
                watched.setdefault(path, "modified")
        with self.lock:
            seen = dict(self.seen)
        out = touches.check(entries, cwd, was, watched, seen)
        with self.lock:
            for path in {t["path"] for t in out if t.get("path")}:
                now = touches.look(path)
                self.seen.pop(path, None)
                if now is not None and now.lines is not None:
                    self.seen[path] = now.lines
            size = sum(len(t) + 1 for lines in self.seen.values() for t in lines)
            while self.seen and (size > SEEN_BYTES or len(self.seen) > SEEN_FILES):   # the newest kept
                _, lines = self.seen.popitem(last=False)
                size -= sum(len(t) + 1 for t in lines)
        return out

    def close(self) -> None:
        for early in list(self.early.values()):
            early["end"].set()
        if self.watcher is not None:
            self.watcher.close()
