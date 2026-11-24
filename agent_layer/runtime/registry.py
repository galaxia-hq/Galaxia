"""The sessions started from the page, and their processes (sessions.py's module doc): `Sessions`, importable from
sessions.py as before. Each session's process is held by a driver -- its terminal (drivers/terminal.py) or its agent
run headless (drivers/headless.py) -- launched as launch.py says."""

import os
import shlex
import subprocess
import threading
import time
import uuid
from typing import Callable, Dict, List, Optional

import harness_kit

from agent_layer.api.contributions import NO_CONTRIBUTIONS, ContributionsProvider
from agent_layer.api.types import ToolServer
from agent_layer.runtime import actions, answers, facts, launch, sessions
from agent_layer.runtime.drivers.headless import HeadlessAgent
from agent_layer.runtime.drivers.terminal import Terminal, clamped
from agent_layer.runtime.errors import NotAtBox, SessionError
from agent_layer.runtime.sessions import ALONE, COLUMNS, GATHERER, PERMISSION_MODES, ROLES, SESSION_ID, SENT_KEPT
from home_kit import ptys, store

TOOLS_WAIT = 10.0                  # a terminal's first message waits for its MCP servers to list their tools at most this
                                   # long after its message box first shows (`_first_message`), then goes without them
TOOLS_TAKEN = 0.2                  # once they have: how long the harness is given to take the list in
BOX_POLL = 0.25                    # how often a first message looks again for its terminal's message box, while a dialog has it


class Sessions:
    """The sessions started from the page, and their agents. Thread-safe: the server's handlers
    share one. `on_change(gatherer, session_id)` is told each time a session's state changes (the
    server rings its streams with it). `contributions`: what the application gives each agent at its
    launch (agent_layer/api/contributions.py), asked as it starts; None, nothing."""

    def __init__(self, on_change: Optional[Callable[[str, str], None]] = None,
                 contributions: Optional[ContributionsProvider] = None):
        self.on_change = on_change
        self.contributions = contributions or NO_CONTRIBUTIONS
        self.lock = threading.RLock()
        self.agents: Dict[str, HeadlessAgent] = {}
        self.terms: Dict[str, Terminal] = {}      # by session id; a shell's by its own (`shell`)
        self._shells: Dict[str, dict] = {}       # the shells open, by id: {id, gatherer, cwd, since}
        self.answered: Dict[str, dict] = {}      # each session's last answer typed from the page (`answer`)
        self.renames: Dict[str, str] = {}        # each session's command naming it, held for its turn's end (`rename`)
        self.sent: Dict[str, List[dict]] = {}    # each session's latest messages from Chat ({cid, text, at}), kept as each
        #                                          came, before it was typed: Chat's view (chat_view.py) knows them at once
        self.closing = False            # the dashboard stopping: what ends now is kept
        conn = self._db()               # a process from before is gone: what it was running stopped, and kept
        try:
            live = "WHERE status IN ('starting', 'running', 'idle', 'terminal')"
            self.stopped_at_start = [r["session_id"] for r in conn.execute(f"SELECT session_id FROM sessions {live}")]
            conn.execute(f"UPDATE sessions SET status = 'stopped', kept = ? {live}", (time.time(),))
        finally:
            conn.close()

    def _db(self):
        return store.write("sessions", rows=True)

    def extra_args(self, s: dict) -> List[str]:
        """What the session `s` (a row of the table) is started with besides its harness's own options: what the
        application gives it (`contributions`), as its harness takes it (`contributed_args`)."""
        return launch.contributed_args(self.contributions.launch(s), s)

    def _row(self, session_id: str) -> Optional[dict]:
        conn = self._db()
        try:
            r = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
            return dict(r) if r else None
        finally:
            conn.close()

    def record_stopped_at_start(self) -> None:
        """The sessions a process from before left running, stopped and kept as this one started, kept as facts
        (facts.py) -- once facts are kept at all (`actions.ENABLED`), which the server sets after making this."""
        for session_id in self.stopped_at_start:
            row = self._row(session_id)
            if row is not None:
                facts.state(row["gatherer"], session_id, row)
        self.stopped_at_start = []

    def set_role(self, session_id: str, role: Optional[str]) -> None:
        """An app's actor whose instance another app took over (app_agents.py's `adopt_all`): its role, that app's."""
        self._set(session_id, role=role)

    def _set(self, session_id: str, **values) -> None:
        conn = self._db()
        try:
            conn.execute(f"UPDATE sessions SET {', '.join(k + ' = ?' for k in values)} WHERE session_id = ?",
                         (*values.values(), session_id))
            row = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
        finally:
            conn.close()
        if row is not None:
            if set(values) & set(facts.STATE_FIELDS):            # what it did, kept as a fact for `state` (facts.py)
                facts.state(row["gatherer"], session_id, dict(row))
            self._changed(row["gatherer"], session_id)

    def _changed(self, gatherer: str, session_id: str) -> None:
        if self.on_change is not None:
            try:
                self.on_change(gatherer, session_id)
            except Exception:  # noqa: BLE001 - a listener's trouble is not the session's
                pass

    def own(self, session_id: str) -> str:
        """The harness's own id for the session (`own_id`): the session's id for one the table does not have."""
        s = self._row(session_id)
        return self._own(s) if s is not None else session_id

    def _own(self, s: dict) -> str:
        """The harness's own id for the session `s` (a row), `own_id` -- kept as its `harness_id` once the gatherer
        names it, where the row had none."""
        got = sessions.own_id(s)
        if got != s["session_id"] and not s.get("harness_id"):
            self._set(s["session_id"], harness_id=got)
        return got

    def chat_row(self, session_id: str) -> Optional[dict]:
        """What Chat's view (chat_view.py) takes of a session the table has: {ended, queued (its messages waiting), sent
        (its latest messages from Chat, as each came), stopped_at (when a key that stops a turn was the last typed into
        its terminal; None: something else was), box (since then, what its message box shows: a Box, or None), shown (the
        permission dialog its terminal shows: `watch_shown`), harness} -- None for one it does not have."""
        s = self._row(session_id)
        if s is None:
            return None
        with self.lock:
            a, t = self.agents.get(session_id), self.terms.get(session_id)
        got = {"ended": s.get("ended") or 0, "queued": list(a.queue) if a else [], "sent": list(self.sent.get(session_id, ())),
               "stopped_at": (t.stopped or None) if t else None, "box": None, "shown": t.shown if t else None,
               "harness": s.get("harness")}
        if t is not None and t.stopped:                  # what its box shows since the stop key, as its screen has it
            got["box"] = t.box()
        return got

    def list(self) -> List[dict]:
        """Every session the table has, newest first, each with `queued` (its messages waiting), `pid` (the
        dashboard's process for it), `since` (when that started), `terminal` (whether that is a terminal) and
        `fullscreen` (whether it runs Claude Code's full screen), `answer` (the last answer typed from the page,
        `answer`), `typed` (when anything was last typed into its terminal) and `stopped_at` (when what was last typed
        there was a key that stops a turn alone; None: something else was -- after its call before, its message taken
        back is still in Claude Code's input box untouched: data.py's `taken_back`'s `since`, `took_back`) and `sent` (its
        latest messages from Chat, {cid, text, at}, as each came: `send`)."""
        with self.lock:
            out = []
            for s in sessions.stored():
                a, t = self.agents.get(s["session_id"]), self.terms.get(s["session_id"])
                out.append({**s, "queued": list(a.queue) if a else [], "terminal": t is not None,
                            "answer": self.answered.get(s["session_id"]), "typed": t.typed if t else None,
                            "stopped_at": (t.stopped or None) if t else None, "shown": t.shown if t else None,
                            "fullscreen": bool(t and t.fullscreen), "pid": t.pid if t else a.pid if a else None,
                            "since": t.since if t else a.since if a else None,
                            "sent": list(self.sent.get(s["session_id"], ()))})
            return out

    def create(self, gatherer: str, cwd: str, permission_mode: str = "auto", harness: str = harness_kit.DEFAULT,
               model: Optional[str] = None, role: Optional[str] = None, alone: bool = False,
               over: Optional[str] = None) -> dict:
        """A new session of `harness` in `gatherer` (a new gatherer if none has the name), to run in `cwd`
        on `model` (None: the harness's default), for `role` (`known_role`; None: an actor like any other). Its agent starts
        with its first message. `alone`: listed on its own, its row's group its group of one (`self:<its id>`), run under
        `gatherer` -- its `group` record is the caller's to write (groups.py's `start_alone`). `over`: a coordinator
        agent's node (coordinators.py)."""
        gatherer = (gatherer or "").strip()
        if not GATHERER.fullmatch(gatherer):
            raise SessionError("a gatherer name can only contain letters, digits, '.', '_' and '-'")
        cwd = os.path.abspath(os.path.expanduser((cwd or "").strip() or "."))
        if not os.path.isdir(cwd):
            raise SessionError(f"no directory {cwd}")
        if permission_mode not in PERMISSION_MODES:
            raise SessionError(f"permission mode {permission_mode!r}: one of {', '.join(PERMISSION_MODES)}")
        if harness not in sessions.HARNESSES:
            raise SessionError(f"harness {harness!r}: one of {', '.join(sessions.HARNESSES)}")
        model = (model or "").strip() or None
        if model and not sessions.re.fullmatch(r"[A-Za-z0-9._:/@-]+", model):
            raise SessionError(f"{model!r} isn't a valid model name")
        if role is not None and not sessions.known_role(role):
            raise SessionError(f"role {role!r}: one of {', '.join(ROLES)}, or an app's actor's ({{\"app\": ..., \"key\": ...}})")
        session_id = str(uuid.uuid4())
        conn = self._db()
        try:
            sessions._insert(conn, session_id=session_id, gatherer=ALONE + session_id if alone else gatherer,
                             harness=harness, cwd=cwd, permission_mode=permission_mode, created_at=sessions.timestamp(),
                             status="stopped", model=model, role=role, over=over)
        finally:
            conn.close()
        made = self._row(session_id)
        facts.made(made["gatherer"], session_id, made)
        self._changed(ALONE + session_id if alone else gatherer, session_id)
        return made

    def adopt(self, gatherer: str, session_id: str) -> dict:
        """A session of `gatherer` not started here, taken into the table so the page can message it:
        resumed in the directory its calls named, permissions auto. The one there already, if it is."""
        if not GATHERER.fullmatch(gatherer or "") or not SESSION_ID.fullmatch(session_id or ""):
            raise SessionError("not a session of a gatherer")
        with self.lock:
            s = self._row(session_id)
            if s is not None:
                return s
            cwd = sessions._session_cwd(gatherer, session_id)
            if not cwd or not os.path.isdir(cwd):
                raise SessionError(f"can't resume session {session_id}: its directory is missing"
                                   + (f" ({cwd})" if cwd else ""))
            conn = self._db()
            try:
                sessions._insert(conn, session_id=session_id, gatherer=gatherer,
                                 harness=sessions._session_harness(gatherer, session_id), cwd=cwd, permission_mode="auto",
                                 created_at=sessions.timestamp(), turns=1, status="stopped")
            finally:
                conn.close()
            taken = self._row(session_id)
            facts.made(gatherer, session_id, taken, adopted=True)
            self._changed(gatherer, session_id)
            return taken

    def send(self, session_id: str, text: str, cols: int = 120, rows: int = 32, fullscreen: bool = False,
             cid: Optional[str] = None) -> dict:
        """The message to the session: typed into its terminal, if one is open -- only into its message box, empty: refused
        (NotAtBox) while a dialog, a menu, a question or a permission it asks has the keys, or while something typed
        there is not sent (`at_box`); else, as `chat_mode` says, its
        terminal opened (`cols` x `rows`, `fullscreen` as `terminal` takes it) with the message its first
        prompt, or a turn of its agent -- now, or, while one runs, after it -- the agent started if it is not
        running. A turn of the agent's running or waiting takes it in either mode. The session as `list` has it;
        the message kept in its gatherer as sent from Chat (actions.py's `chat_sent`). `cid`: the send's id,
        as the page that sent it knows it (one made here if none): kept with it, before it is typed (`sent`), and with
        `chat_sent` -- Chat's view tells the message it became by it."""
        sent = {"cid": str(cid or f"chat:{uuid.uuid4().hex}")[:80], "text": (text or "").strip(), "at": time.time()}
        if sent["text"] and not sent["text"].startswith("/"):
            with self.lock:
                kept = self.sent.setdefault(session_id, [])
                kept.append(sent)
                del kept[:-SENT_KEPT]
            row = self._row(session_id)
            if row is not None:                  # Chat's view has it at once
                self._changed(row["gatherer"], session_id)
        try:
            got = self._send(session_id, text, cols, rows, fullscreen)
        except Exception:
            with self.lock:                      # not sent: not kept
                kept = self.sent.get(session_id, [])
                if sent in kept:
                    kept.remove(sent)
            raise
        text, sid = sent["text"], got.get("session_id")
        if sid != session_id:
            with self.lock:
                for x in self.sent.pop(session_id, []):
                    self.sent.setdefault(sid, []).append(x)
        actions.chat_sent(got.get("gatherer"), sid, text, sent["at"], sent["cid"])
        return got

    def _send(self, session_id: str, text: str, cols: int, rows: int, fullscreen: bool) -> dict:
        text = (text or "").strip()
        if not text:
            raise SessionError("the message is empty")
        t = self.terms.get(session_id)
        if t is not None and t.kept:                 # its terminal being put away: once it has ended, a process of its own
            t.gone()
        with self.lock:
            a = self.agents.get(session_id)
            s = self._row(session_id)
            opens = session_id not in self.terms and s is not None \
                and (sessions.chat_mode() == "terminal" or not sessions._headless_of(s["harness"])) \
                and not (a is not None and a.running() and (a.busy or a.queue))
        if opens:                                    # outside the lock: an idle agent's end is recorded by its reader
            return self.terminal(session_id, cols, rows, fullscreen, prompt=text)
        t, s = self.terms.get(session_id), self._row(session_id)    # its terminal, open: typed only into its message box
        clear = t.at_box(s) if t is not None and t.exited is None and s is not None else None   # (outside the lock:
        #                                                                                       it may wait on its screen)
        with self.lock:
            s = self._row(session_id)
            if s is None:
                raise SessionError(f"no session {session_id} started from the dashboard")
            if session_id in self.terms:             # its terminal has it: typed there
                t = self.terms[session_id]
                if clear is None:
                    clear = sessions.takes_back(s["harness"]) and sessions.took_back(s["gatherer"], session_id, t.stopped)
                t.paste(text, clear=clear)
                return next(x for x in self.list() if x["session_id"] == session_id)
            a = self.agents.get(session_id)
            if sessions._headless_of(s["harness"]) == "turn":     # a process per turn: this one now, or after the one running
                if a is not None and a.running():
                    a.queue.append(text)
                    self._changed(s["gatherer"], session_id)
                else:
                    held = sessions.holder(s["gatherer"], session_id) if s["turns"] else None
                    if held is not None:
                        raise SessionError(f"the session is open in another process ({held['pid']}). Close it there first.")
                    self._exec(s, text)
                return next(x for x in self.list() if x["session_id"] == s["session_id"] or x["session_id"] == session_id)
            if a is not None and a.kept and a.running():   # being put away: the process after it takes it
                a.queue.append(text)
                self._changed(s["gatherer"], session_id)
                return next(x for x in self.list() if x["session_id"] == session_id)
            if a is not None and a.taken:
                raise SessionError("another process took over the session. Close it there first.")
            if a is None or not a.running():
                held = sessions.holder(s["gatherer"], session_id)
                if held is not None:
                    raise SessionError(f"the session is open in another process ({held['pid']}). Close it there first.")
                a = self._start(s)
            a.queue.append(text)
            if not a.busy:
                self._next(session_id, a)
            else:
                self._changed(s["gatherer"], session_id)        # it waits: shown as waiting
            return next(x for x in self.list() if x["session_id"] == session_id)

    def stop(self, session_id: str) -> dict:
        """The session's agent ended: its stdin closed, so it exits and the session shows Closed until
        the next message resumes it; a kept session with no process is closed so at once, and so is one that ran
        and has no process now (its end recorded now: `ended`), unless a process outside has it open. In the middle
        of a turn, the turn is cut off (its process group terminated) and what waits is dropped. A terminal is closed as a terminal window is: hung up,
        whatever it was doing, and its end recorded before this returns, so the session can be opened
        again straight away. The session as `list` has it."""
        with self.lock:
            s = self._row(session_id)
            if s is None:
                raise SessionError(f"no session {session_id} started from the dashboard")
            t = self.terms.get(session_id)
            if t is not None:
                t.hang_up()
            a = self.agents.get(session_id)
            if t is None and s["kept"] and (a is None or not a.running()):
                self._set(session_id, kept=0, ended=s["kept"])   # kept, with no process: closed now, as asked
                return next(x for x in self.list() if x["session_id"] == session_id)
            if t is None and s["turns"] and (a is None or not a.running()):
                # one that ran, with no process of the dashboard's now -- listed Idle all the same, used since it
                # ended (an app's note to it, say): closed now, as asked, unless a process outside has it open
                held = sessions.holder(s["gatherer"], session_id)
                if held is not None:
                    raise SessionError(f"the session is open in another process ({held['pid']}). Close it there.")
                self._set(session_id, ended=time.time())
                return next(x for x in self.list() if x["session_id"] == session_id)
        if t is not None:                            # its end recorded by its reader, which takes the lock
            t.gone()
            with self.lock:
                return next(x for x in self.list() if x["session_id"] == session_id)
        with self.lock:
            a = self.agents.get(session_id)
            if a is None or not a.running():
                raise SessionError("the dashboard has no process open for this session")
            a.ended = True
            a.queue.clear()
            a.end_input()                        # the reader records its end: stopped
            if a.busy:                           # mid-turn: it would finish the turn first
                a.cut_off()
            return next(x for x in self.list() if x["session_id"] == session_id)

    def discard(self, session_id: str) -> None:
        """A session that never started, forgotten (module doc): its row deleted, and the dashboard's rows of it as an
        actor (store.discard_actor). Refused while a process of the dashboard's runs for it, or a message waits for one, and
        once a turn of it has ended; that its gatherer has no conversation of it is the caller's to tell (data.py's
        `has_conversation`)."""
        with self.lock:
            s = self._row(session_id)
            if s is None:
                raise SessionError(f"no session {session_id} started from the dashboard")
            a = self.agents.get(session_id)
            if session_id in self.terms or (a is not None and (a.running() or a.queue)) \
                    or s["status"] in ("starting", "running", "idle", "terminal"):
                raise SessionError("it's running. Close it first.")
            if s["turns"]:
                raise SessionError("it has already had a turn. Close it instead.")
            with store.transaction("sessions") as conn:  # its row and every one kept of it as an actor; a task it
                store.discard_actor(conn, s["gatherer"], session_id)   # was one of two in, gone
            for kept in (self.agents, self.answered, self.renames, self.sent):
                kept.pop(session_id, None)
        facts.discarded(s["gatherer"], session_id)
        self._changed(s["gatherer"], session_id)

    def put_away(self, session_id: str, before: float) -> bool:
        """The session's process ended as the dashboard's own end ends it, its end KEPT (module doc) -- shown
        Idle, and resumed by its next message or terminal -- if nothing was done with it since `before`: not
        started since, nothing typed into its terminal, no answer being typed into it, no turn of its agent's
        running or waiting. Whether it was put away; a terminal's end is recorded before this returns. Which
        processes, and when, is saved.py's (`Rest`)."""
        with self.lock:
            t, a = self.terms.get(session_id), self.agents.get(session_id)
            if t is not None:
                if t.answering or t.since >= before or t.typed >= before:
                    return False
                t.kept = True
                t.log.write(f"--- {sessions.timestamp()} put away\n")
                t.hang_up()
            elif a is not None and a.running() and a.since < before \
                    and not (a.busy or a.queue or a.ended or a.taken or a.kept):
                a.kept = True
                a.log.write(f"--- {sessions.timestamp()} put away\n")
                a.end_input()                        # idle: it exits, and its reader records the end
            else:
                return False
        if t is not None:                            # its end recorded by its reader, which takes the lock
            t.gone()
        return True

    def _headless(self, s: dict, resume: bool) -> List[str]:
        """ag's command line that runs the session headless, as its harness says (launch.py's `headless_command`)."""
        return launch.headless_command(s, resume, self._own, self.extra_args)

    def _log(self, session_id: str):
        """The session's log (sessions.py's `log_path`), open to add to."""
        os.makedirs(os.path.dirname(sessions.log_path(session_id)), exist_ok=True)
        return open(sessions.log_path(session_id), "a", encoding="utf-8", buffering=1)

    def _start(self, s: dict) -> HeadlessAgent:
        """A session's agent run headless, one process for the session (its harness's `headless` "session"): each
        message a line on its stdin (`_next`), each turn's end an event on its stdout (`_read`)."""
        sid = s["session_id"]
        told = launch.instructions(s)
        argv = self._headless(s, sessions.resumes(s))
        log = self._log(sid)
        log.write(f"--- {sessions.timestamp()} {shlex.join(launch.unsaid(argv, told))}\n")
        try:
            a = HeadlessAgent.start(argv, s["cwd"], launch.actor_env(s, launch.agent_env()), log)
        except OSError as exc:
            log.close()
            self._set(sid, status="failed", last_error=f"could not run ag: {exc}")
            raise SessionError(f"could not run ag: {exc}") from exc
        self.agents[sid] = a
        self._set(sid, status="starting", last_error=None, kept=0)
        a.reader = threading.Thread(target=self._read, args=(sid, a), daemon=True)
        a.reader.start()
        return a

    def _exec(self, s: dict, text: str) -> HeadlessAgent:
        """A turn of a harness run headless a process per turn (its `headless` "turn": `codex exec`), the message on its
        stdin (the lock held)."""
        sid = s["session_id"]
        told = launch.instructions(s)
        argv = self._headless(s, sessions.resumes(s))
        h = harness_kit.get(s["harness"])
        log = self._log(sid)
        log.write(f"--- {sessions.timestamp()} {shlex.join(launch.unsaid(argv, told))}\n")
        try:
            a = HeadlessAgent.start(argv, s["cwd"], launch.actor_env(s, launch.agent_env()), log)
        except OSError as exc:
            log.close()
            self._set(sid, status="failed", last_error=f"could not run ag: {exc}")
            raise SessionError(f"could not run ag: {exc}") from exc
        a.busy = True
        self.agents[sid] = a
        a.give_last(h.headless_message(text))
        self._set(sid, status="running", last_error=None, kept=0)
        a.reader = threading.Thread(target=self._read_exec, args=(sid, a), daemon=True)
        a.reader.start()
        return a

    def _read_exec(self, session_id: str, a: HeadlessAgent) -> None:
        """A turn's output, until its process exits, as its harness reads it (`headless_event`): the harness's own id for
        the session (codex's thread: kept as its `harness_id`), its end, an error; then the next waiting message, as a
        turn of its own."""
        h = harness_kit.get((self._row(session_id) or {}).get("harness"))
        error = None
        done = False
        for got in a.events(h):
            if got.get("session") and got["session"] != session_id \
                    and (self._row(session_id) or {}).get("harness_id") != got["session"]:
                self._set(session_id, harness_id=got["session"])
            if got.get("ended"):
                done = True
            if got.get("error"):
                error = got["error"]
        code = a.finish()
        with self.lock:
            a.log.write(f"--- {sessions.timestamp()} exited {code}\n")
            a.log.close()
            if self.agents.get(session_id) is a:
                del self.agents[session_id]
            s = self._row(session_id)
            if s is None:
                return
            if done or error:
                s["turns"] += 1 if done else 0
            ok = done and not error
            self._set(session_id, turns=s["turns"], status="stopped" if ok or a.ended else "failed",
                      **({"ended": time.time()} if a.ended else      # a turn's own end leaves it ready, not closed:
                         {"kept": time.time()} if ok else {}),       # Idle, though its process is gone
                      **({} if ok or a.ended else {"last_error": error or sessions._why(session_id) or
                                                   f"{h.label if h else 'the agent'} exited ({code}); see {sessions.log_path(session_id)}"}))
            if a.queue and not a.ended and not self.closing:     # what was sent meanwhile: the next turn
                b = self._exec(self._row(session_id), a.queue.pop(0))
                b.queue = a.queue

    def _hold(self, session_id: str, a: HeadlessAgent, yields: bool) -> Optional[bool]:
        """The agent's process gives way to another opening the session (`yields`), or stops giving
        way: `ag home hold`. Whether it still has the session; None when ag could not be asked."""
        s = self._row(session_id)
        if s is None:
            return None
        try:
            done = subprocess.run([*launch.ag_command(), "home", "hold", s["gatherer"], session_id, "--pid", str(a.pid),
                                   "--yields" if yields else "--keeps"], env=launch.agent_env(), capture_output=True,
                                  timeout=30, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError, SessionError):
            return None
        return {0: True, 3: False}.get(done.returncode)

    def _next(self, session_id: str, a: HeadlessAgent) -> None:
        """The next waiting message to the agent, as a turn (the lock held). One that was giving way
        stops first; if another process took the session meanwhile, the message is refused."""
        if not a.queue:
            return
        if a.yielding:
            if self._hold(session_id, a, False) is False:
                a.taken = True
                a.queue.clear()
                self._set(session_id, status="failed",
                          last_error="another process took over the session. Close it there first.")
                return
            a.yielding = False
        text = a.queue.pop(0)
        try:
            a.give(harness_kit.get((self._row(session_id) or {}).get("harness")).headless_message(text))
        except (OSError, ValueError) as exc:
            a.queue.insert(0, text)
            self._set(session_id, status="failed", last_error=f"the agent is gone: {exc}")
            return
        a.busy = True
        self._set(session_id, status="running")

    def _read(self, session_id: str, a: HeadlessAgent) -> None:
        """The agent's stdout, until it exits: each turn's end, and the next waiting message sent."""
        h = harness_kit.get((self._row(session_id) or {}).get("harness"))
        for got in a.events(h):
            if not got.get("ended"):                 # a turn's end, as its harness says
                continue
            with self.lock:
                a.busy = False
                s = self._row(session_id) or {"turns": 0}
                error = got.get("error")
                self._set(session_id, turns=s["turns"] + 1, status="idle", last_error=error)
                if a.queue:
                    self._next(session_id, a)
                else:                                # nothing waits: idle, it gives way
                    a.yielding = self._hold(session_id, a, True) is True
        code = a.finish()
        with self.lock:
            a.log.write(f"--- {sessions.timestamp()} exited {code}\n")
            a.log.close()
            if self.agents.get(session_id) is a:
                del self.agents[session_id]
                waiting = bool(a.queue) and not a.taken
                ok = a.ended or self.closing or a.kept or ((code == 0 or a.yielding or a.taken) and not a.busy)   # as asked
                s = self._row(session_id)
                if a.ended and a.busy and s and not s["turns"] and sessions._has_calls(s["gatherer"], session_id):
                    self._set(session_id, turns=1)   # cut off in its first turn, after a call: Claude Code kept it, resumed
                self._set(session_id, status="stopped" if ok else "failed", ended=time.time(),
                          kept=time.time() if (self.closing or a.kept) and not a.taken else 0,
                          **({} if ok else {"last_error": sessions._why(session_id) or
                                            f"the agent exited ({code}); see {sessions.log_path(session_id)}"}))
                if waiting:                  # messages sent while it was ending: a new process takes them
                    s = self._row(session_id)
                    try:
                        b = self._start(s)
                        b.queue = a.queue
                        self._next(session_id, b)
                    except SessionError:
                        pass

    def terminal(self, session_id: str, cols: int = 120, rows: int = 32, fullscreen: bool = False,
                 prompt: Optional[str] = None) -> dict:
        """The session opened in a terminal, `cols` x `rows`: its interactive Claude Code, started unless
        it runs already -- in its classic screen, or with `fullscreen` the screen its settings choose --
        with `prompt` its first message (typed into it, if it runs already). Its idle `-p` agent is ended
        first; refused while that one's turn runs, or while another process has the session open. The
        session as `list` has it."""
        if not sessions.TERMINALS:
            raise SessionError("a terminal needs a Unix pseudo-terminal, which this system does not have")
        with self.lock:
            s = self._row(session_id)
            if s is None:
                raise SessionError(f"no session {session_id} started from the dashboard")
            if session_id not in self.terms:
                a = self.agents.get(session_id)
                if a is not None and a.running():
                    if a.busy or a.queue:
                        raise SessionError("a turn is running. Wait for it to end.")
                    a.queue.clear()
                    try:
                        a.proc.stdin.close()
                    except OSError:
                        pass
            else:
                a = None
        if a is not None:                            # its end recorded outside the lock: the reader takes it
            try:
                a.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                a.proc.terminate()
            if a.reader is not None:
                a.reader.join(timeout=5)
        with self.lock:
            if session_id not in self.terms:
                held = sessions.holder(s["gatherer"], session_id)
                if held is not None:
                    raise SessionError(f"the session is open in another process ({held['pid']}). Close it there first.")
                row = self._row(session_id)
                tools = launch.taken_tools(self.contributions.launch(row), row) if prompt else []
                t = self._start_terminal(row, cols, rows, fullscreen, prompt, typed_later=bool(tools))
                if tools:                            # typed in once its tools are there, not on its command line
                    threading.Thread(target=self._first_message, args=(session_id, t, prompt, tools), daemon=True).start()
            else:                                    # open already (opened meanwhile): the prompt typed into it
                self.resize(session_id, cols, rows)
                if prompt:
                    self.terms[session_id].paste(prompt)
            return next(x for x in self.list() if x["session_id"] == session_id)

    def _first_message(self, session_id: str, t: Terminal, text: str, tools: List[ToolServer]) -> None:
        """`text`, the first message of the terminal `t` just started for the session, typed into it once the harness has
        its tools: into its message box (`at_box`) -- waited for while a dialog has the keys (a new folder's trust
        prompt), as a harness keeps a message from its command line behind one -- once each of the application's tool
        servers it was given as MCP servers (`tools`: the apps' gateway, `taken_tools`) has listed them (its
        contributions' `listed`) since the terminal started, TOOLS_TAKEN before; or TOOLS_WAIT after its box first
        showed (Claude Code connects its servers only once its folder is trusted). Claude Code and codex start a turn
        without waiting for their MCP servers, and keep the tools a turn starts with to its end: a message on the command
        line goes before the application's servers have listed theirs, and its turn runs without them (job_apps
        2026-11-03: a Browser's actor restarted for a message from Chat had none of its browser tools)."""
        def late(s: dict) -> List[str]:              # its servers not listed since its start, or only just
            now = time.time()
            return [server.url for server in tools
                    if not t.since <= (self.contributions.listed(s, server) or 0) <= now - TOOLS_TAKEN]
        shown = None                                 # when its box first showed
        while True:
            s = self._row(session_id)
            if s is None or t.exited is not None or self.terms.get(session_id) is not t:
                return                               # closed meanwhile, or another terminal has it
            try:
                clear = t.at_box(s)
            except NotAtBox:
                time.sleep(BOX_POLL)
                continue
            shown = shown or time.time()
            missing = late(s)
            if not missing or time.time() >= shown + TOOLS_WAIT:
                break
            time.sleep(0.05)
        with self.lock:
            if self.terms.get(session_id) is not t or t.exited is not None:
                return
            t.paste(text, clear=bool(clear))
        t.note(f"its tools not listed {TOOLS_WAIT:g}s after its message box showed ({', '.join(missing)}): the "
               f"message sent without them" if missing else
               f"its tools listed {time.time() - t.since:.2f}s after its start: the message sent")

    def _start_terminal(self, s: dict, cols: int, rows: int, fullscreen: bool = False,
                        prompt: Optional[str] = None, typed_later: bool = False) -> Terminal:
        """The session `s`'s terminal started, `cols` x `rows`, with `prompt` its first message: on its command line, or,
        with `typed_later`, typed into it later (`terminal`'s `_first_message`, once its tools are listed). Registered in
        `terms` with what it was started with already on it: a reader not holding the lock (`type`'s `unsent`) never
        sees it without."""
        sid = s["session_id"]
        resume = sessions.resumes(s)
        argv, env, first, told, untrusted = launch.terminal_command(s, resume, fullscreen, prompt, typed_later,
                                                                     self._own, self.extra_args)
        log = self._log(sid)
        log.write(f"--- {sessions.timestamp()} terminal{' (full screen)' if fullscreen else ''} "
                  f"{shlex.join(launch.unsaid(argv[:len(argv) - len(first)], told))}"
                  f"{' -- <the message sent>' if first else ''}\n")       # the message not logged: a line of it is no line of ag's
        if untrusted:
            log.write(f"--- its folder not trusted ahead ({untrusted}): it may ask in its terminal first\n")
        try:
            pid, fd = ptys.spawn(argv, env, s["cwd"], cols, rows)
        except OSError as exc:
            log.close()
            self._set(sid, status="failed", last_error=f"could not open a terminal: {exc}")
            raise SessionError(f"could not open a terminal: {exc}") from exc
        t = Terminal(pid, fd, log, fullscreen, cols, rows)
        t.session_id, t.harness, t.gatherer = sid, s["harness"], s["gatherer"]
        t.row = lambda: self._row(sid) if self.terms.get(sid) is t else None
        t.on_change = self._changed
        t.prompt = prompt
        if prompt:
            t.typed = time.time()
            if not typed_later:
                t.prompted = t.typed
        self.terms[sid] = t
        if resume and not s["turns"]:
            self._set(sid, turns=1)
        self._set(sid, status="terminal", last_error=None, kept=0)
        t.reader = threading.Thread(target=self._read_terminal, args=(sid, t), daemon=True)
        t.reader.start()
        return t

    def shell(self, gatherer: str, cwd: str, cols: int = 120, rows: int = 32, folder: Optional[int] = None) -> dict:
        """A new shell (module doc), listed under `gatherer` -- in its folder `folder` (folders.py), for as long as it
        runs, if given: the user's login shell in `cwd`, in a terminal `cols` x `rows`, in the environment a session's
        terminal has. The shell as `shells` has it."""
        if not sessions.TERMINALS:
            raise SessionError("a terminal needs a Unix pseudo-terminal, which this system does not have")
        gatherer = (gatherer or "").strip()
        if not GATHERER.fullmatch(gatherer):
            raise SessionError("a gatherer name can only contain letters, digits, '.', '_' and '-'")
        cwd = os.path.abspath(os.path.expanduser((cwd or "").strip() or "~"))
        if not os.path.isdir(cwd):
            raise SessionError(f"no directory {cwd}")
        program = sessions.login_shell()
        env = {**{k: v for k, v in launch.agent_env().items() if k not in launch.OUTER_TERMINAL and k != "OLDPWD"},
               "TERM": "xterm-256color", "COLORTERM": "truecolor", "PWD": cwd, "SHELL": program}
        cols, rows = clamped(cols, rows)
        with self.lock:
            shell_id = "shell:" + uuid.uuid4().hex[:12]
            try:
                pid, fd = ptys.spawn(["-" + os.path.basename(program)], env, cwd, cols, rows, executable=program)
            except OSError as exc:
                raise SessionError(f"could not open a terminal: {exc}") from exc
            t = Terminal(pid, fd, open(os.devnull, "w", encoding="utf-8"))    # nothing of a shell's logged
            t.session_id = shell_id
            self.terms[shell_id] = t
            self._shells[shell_id] = {"id": shell_id, "gatherer": gatherer, "cwd": cwd, "since": t.since, "folder": folder}
            t.reader = threading.Thread(target=self._read_terminal, args=(shell_id, t), daemon=True)
            t.reader.start()
            self._changed(gatherer, shell_id)
            return dict(self._shells[shell_id])

    def shells(self) -> List[dict]:
        """The shells open (`shell`), the oldest first: {id, gatherer, cwd, since, folder}."""
        with self.lock:
            return sorted((dict(s) for s in self._shells.values()), key=lambda s: s["since"])

    def close_shell(self, shell_id: str) -> None:
        """The shell's terminal closed as a window is: hung up, and gone from `shells` before this returns."""
        with self.lock:
            t = self.terms.get(shell_id) if shell_id in self._shells else None
            if t is None:
                raise SessionError(f"no shell {shell_id} open")
            t.hang_up()
        t.gone()                                     # its end recorded by its reader, which takes the lock

    def _read_terminal(self, session_id: str, t: Terminal) -> None:
        """What the terminal prints, until it exits (its driver's `follow`); then its end recorded."""
        code = t.follow()
        with self.lock:
            t.log.write(f"--- {sessions.timestamp()} terminal exited {code}\n")
            t.log.close()
            if self.terms.get(session_id) is t:
                del self.terms[session_id]
                shell = self._shells.pop(session_id, None)
                if shell is not None:                # a shell: gone from the list
                    self._changed(shell["gatherer"], session_id)
                    return
                s = self._row(session_id)
                self._set(session_id, status="stopped", ended=time.time(), kept=time.time() if self.closing or t.kept else 0,
                          **({"turns": max(1, s["turns"])} if s and sessions._has_calls(s["gatherer"], session_id) else {}))
                if t.restart and code == 0 and not self.closing and s is not None:     # it updated itself (`_pick`)
                    threading.Thread(target=self._restart, args=(session_id, t), daemon=True).start()

    def output(self, session_id: str, since: int, wait: float = 0.0):
        """What the session's terminal printed after byte `since`, waiting up to `wait` seconds for
        something: (bytes, where they end, whether they start further back than asked -- what was
        kept, all of it; exit code or None). None when it has no terminal."""
        t = self.terms.get(session_id)
        if t is None:
            return None
        return t.output(since, wait)

    def redraw(self, session_id: str) -> None:
        """The session's full-screen terminal drawn all again by its process, where what is kept of what it printed
        (`output`) no longer holds the last time it was (its driver's `redraw`)."""
        t = self.terms.get(session_id)
        if t is not None:
            t.redraw()

    def type(self, session_id: str, data: str) -> None:
        """What was typed in the page, to the session's terminal, as typed (its driver's `type`: a key that stops a turn
        held while the dashboard's own keys go in)."""
        t = self.terms.get(session_id)
        if t is None:
            raise SessionError("the session has no terminal open")
        t.type(data)

    def rename(self, session_id: str, command: str) -> bool:
        """The harness's command that names the session (harness_kit's `rename_command`: the harness's `/rename ...`),
        held to be typed into its terminal once its turn is over (`rename_due`), in place of one held before: True,
        or False when the dashboard runs no terminal for it (nothing is held)."""
        with self.lock:
            t = self.terms.get(session_id)
            if t is None or t.exited is not None:
                self.renames.pop(session_id, None)
                return False
            self.renames[session_id] = command
            return True

    def rename_due(self, idle) -> List[str]:
        """Each command held by `rename` typed into its session's terminal, where the session is in `idle` -- its turn
        over and nothing asked, so its terminal waits on a prompt, not in a dialog where Enter would pick an option --
        and its input box is the harness's alone (its driver's `box_is_free`). The sessions it was typed for."""
        typed = []
        idle = set(idle)
        with self.lock:
            for sid in [x for x in self.renames if x in idle]:
                t = self.terms.get(sid)
                if t is None or t.exited is not None:
                    self.renames.pop(sid)
                    continue
                if not t.box_is_free(self._row(sid) or {}):
                    continue
                t.paste(self.renames.pop(sid))
                typed.append(sid)
        return typed

    def answer(self, session_id: str, ask: dict, choice: dict) -> dict:
        """What the session's terminal asks (data.py's `asking`: a question, a plan to approve, a permission) answered
        with `choice` (answers.py): its keys typed into the terminal one at a time, ANSWER_GAP apart, as if picked
        there. Refused where the dashboard has no terminal for the session, or where something was typed into
        it since it asked -- its dialog may no longer be as it first showed -- or, codex's, where the terminal
        opened after it asked: codex does not ask again on resuming. A permission is refused too where the terminal
        opened after it asked (the process that asked is gone, and its dialog with it) or its screen shows no dialog
        (`dialog`: the keys would go into its message box); once its keys are in, its dialog closing is what
        settles it here (`watch_closing`). -> the answer, as `list` then has it: {call (what it answered: data.py's `id`),
        summary, expect (what the harness's result for the call will hold), at}. A dialog only its screen shows: `_pick`."""
        if ask.get("kind") == sessions.DIALOG:
            return self._pick(session_id, ask, choice)
        permission = ask.get("kind") == answers.PERMISSION
        with self.lock:
            t = self.terms.get(session_id)
            if t is None:
                # An actor the dashboard runs headless, with no terminal, is answered by its driver instead (its
                # session's own asks): not here, by keys.
                raise SessionError("the dashboard doesn't run this session's terminal. Answer it in the terminal that does.")
            if t.answering:
                raise SessionError("an answer is already being typed")
            from agent_layer.log import data         # data imports the runtime
            typed = max(t.typed or 0, data.typed_at((self._row(session_id) or {}).get("gatherer") or "", session_id) or 0)
            if typed and ask.get("at") and typed >= ask["at"]:      # here, or as the gatherer kept it (terminal_input)
                raise SessionError("something was typed in the terminal since the question appeared. Answer it there.")
            rules = harness_kit.get(ask.get("harness") or harness_kit.DEFAULT)
            if (permission or rules is not None and not rules.asks_shown_again) and ask.get("at") and t.since > ask["at"]:
                raise SessionError("the terminal was reopened and no longer shows this question. Answer in a message.")
            shown = t.dialog() if permission else None
            if permission and shown is None:
                raise SessionError("the terminal doesn't show the question. Answer it there.")
            keys = answers.keys(ask, choice, shown)      # AnswerError, a ValueError: a choice that does not fit
            sent = {"call": ask.get("id") or ask.get("call"), "summary": answers.summary(ask, choice),
                    "expect": answers.expected(ask, choice), "at": time.time()}
            self.answered[session_id] = sent
            t.answering = True
            gatherer = (self._row(session_id) or {}).get("gatherer")
        actions.answer_given(gatherer, session_id, sent)        # kept in its gatherer
        after = (lambda: t.watch_closing(gatherer, sent, shown)) if permission else None
        threading.Thread(target=t.type_keys, args=(keys, after), daemon=True).start()
        self._changed(gatherer, session_id)
        return sent

    def _pick(self, session_id: str, ask: dict, choice: dict) -> dict:
        """A dialog the session's terminal shows that no hook reported (data.py's `shown_ask`: a menu its harness shows
        as it starts -- an update, a folder to trust -- or a permission only its screen says it asks) answered by
        picking one of its options (`choice`: {"pick": its place}): its cursor moved there, seen there, then Enter
        (harness_kit's `pick_keys`). Refused where the dashboard has no terminal for the session, something was typed
        into it since it showed, or its screen no longer shows it as it was asked. An option its harness ends after, to
        update itself (`restarts`), has its terminal started again once it ends well (`_restart`). Nothing is kept in
        its gatherer: no model has had any of it. -> the answer, as `answer`'s."""
        with self.lock:
            t = self.terms.get(session_id)
            if t is None:
                raise SessionError("the dashboard doesn't run this session's terminal. Answer it in the terminal that does.")
            if t.answering:
                raise SessionError("an answer is already being typed")
            if t.typed and ask.get("at") and t.typed >= ask["at"]:
                raise SessionError("something was typed in the terminal since this appeared. Answer it there.")
            h = harness_kit.get(t.harness or "")
            shown = t.dialog(menus=True)
            if h is None or shown is None or (shown["title"], shown["question"], shown["options"]) != (
                    ask.get("title"), ask.get("said"), ask.get("options")):
                raise SessionError("the terminal no longer shows this. Answer it there.")
            place = choice.get("pick") if isinstance(choice, dict) else None
            keys = h.pick_keys(shown, place)         # AnswerError: no such option
            sent = {"call": ask.get("id"), "summary": shown["options"][place], "expect": [], "at": time.time()}
            self.answered[session_id] = sent
            t.answering = True
            t.restart = place in (shown.get("restarts") or [])
            gatherer = (self._row(session_id) or {}).get("gatherer")
        t.note(f"picked {shown['options'][place]!r} in {shown['title'] or 'its menu'!r} from the page"
               f"{': started again once it ends' if t.restart else ''}")
        threading.Thread(target=t.type_keys, args=(keys, None), daemon=True).start()
        self._changed(gatherer, session_id)
        return sent

    def _restart(self, session_id: str, t: Terminal) -> None:
        """The session's terminal `t` started again as it was -- its size, its screen, the message it was started with --
        once its harness ended it to update itself, at a pick of the reader's (`_pick`'s `restarts`): the message,
        not sent before it ended, goes this time."""
        size = (t.screen.cols, t.screen.rows) if t.screen is not None else (120, 32)
        try:
            self.terminal(session_id, *size, fullscreen=t.fullscreen, prompt=t.prompt)
        except SessionError as exc:
            log = open(sessions.log_path(session_id), "a", encoding="utf-8")
            with log:
                log.write(f"--- {sessions.timestamp()} not started again after its update: {exc}\n")

    def resize(self, session_id: str, cols: int, rows: int) -> None:
        """The terminal is `cols` x `rows` now: its process is told (SIGWINCH)."""
        t = self.terms.get(session_id)
        if t is None:
            raise SessionError("the session has no terminal open")
        t.resize(cols, rows)

    def close(self) -> None:
        """Every agent's stdin closed, so each ends after its turn; any still running after 5 s is
        stopped; every terminal hung up, and killed if still there after 5 s. Returns once each one's
        end is recorded. Each is kept: the dashboard's end did not close it."""
        with self.lock:
            self.closing = True
            terms = list(self.terms.values())
            for t in terms:
                t.hang_up()
            agents = list(self.agents.values())
            for a in agents:
                a.queue.clear()          # nothing more to send: not started again
        for a in agents:
            try:
                a.proc.stdin.close()
            except OSError:
                pass
        for a in agents:
            try:
                a.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                a.proc.terminate()
        for a in agents:
            if a.reader is not None:
                a.reader.join(timeout=5)
        for t in terms:
            if t.reader is not None:
                t.reader.join(timeout=5)
                if t.reader.is_alive():
                    t.kill()
                    t.reader.join(timeout=2)
