"""The sessions started from the page (sessions.py's module doc): `Sessions`, importable from sessions.py as before --
a registry of RUNNERS, one per session (runner.py), each with its own lock and its commands run in order on its own
thread. The registry hands each command to its session's runner and, where the caller needs an answer, waits for it:
the page's answers are as they were. Two sessions' commands run at once; one session's slow step holds up its own.

LOCKING. `lock` guards the table of runners alone (`runners`), and is never held across anything else: not a command,
not a read of the table in agent.db, not a runner's own lock. A runner's lock is held across its own steps and its
readers' records (runner.py); `list` reads each runner's state without it.

A runner is made for a session the table has, as a command first comes for it (`_runner_of`); for one taken in
(`adopt`), before it is there. What only reads -- a terminal's output, the list, Chat's row -- waits for no command:
it reads the runner's drivers as they are.
"""

import os
import sys
import threading
import time
import uuid
from typing import Callable, Dict, List, Optional

from galaxia.agents import harnesses
from galaxia.agents.model.contributions import NO_CONTRIBUTIONS, ContributionsProvider
from agent_layer.runtime import actions, facts, launch, sessions
from agent_layer.runtime.drivers import held
from agent_layer.runtime.drivers.terminal import STOP_KEYS
from agent_layer.runtime.errors import SessionError
from agent_layer.runtime.runner import Runner
from agent_layer.runtime.sessions import ALONE, COLUMNS, GATHERER, PERMISSION_MODES, ROLES, SESSION_ID, SENT_KEPT
from home_kit import store

CLOSE_WAIT = 5.0                   # the platform's end: how long the commands still running are waited for, all told


class Sessions:
    """The sessions started from the page, and their agents. Thread-safe: the server's handlers share one.
    `on_change(gatherer, session_id)` is told each time a session's state changes (the server rings its streams with
    it). `contributions`: what the application gives each agent at its launch (galaxia/agents/model/contributions.py), asked
    as it starts; None, nothing. `on_discarded(gatherer, session_id)` is told of a session discarded, once its rows are
    gone (the application's side, which lets go of its own: galaxia/agents/model/application.py's `agent_discarded`)."""

    def __init__(self, on_change: Optional[Callable[[str, str], None]] = None,
                 contributions: Optional[ContributionsProvider] = None,
                 on_discarded: Optional[Callable[[str, str], None]] = None):
        self.on_change = on_change
        self.on_discarded = on_discarded
        self.contributions = contributions or NO_CONTRIBUTIONS
        self.lock = threading.Lock()                # `runners`, the table of them, alone
        self.runners: Dict[str, Runner] = {}       # each session's runner, by its id, once a command came for it
        self.closing = False            # the platform stopping: what ends now is kept, and no command is taken
        self.detached = False           # this process let go of its agents: the supervisor holds them on (`detach`)
        # what the supervisor held for this process's sessions while none was there (drivers/held.py): taken back
        # (`reattach`), each its newest; the rest let go of
        self.held = held.held()
        conn = self._db()               # a process from before is gone: what it was running stopped, and kept --
        try:                            # but what the supervisor held meanwhile, taken back
            live = "WHERE status IN ('starting', 'running', 'idle', 'terminal')"
            running = [r["session_id"] for r in conn.execute(f"SELECT session_id FROM sessions {live}")]
            known = {r["session_id"] for r in conn.execute("SELECT session_id FROM sessions")}
            self.stopped_at_start = [sid for sid in running if sid not in self.held]
            conn.executemany("UPDATE sessions SET status = 'stopped', kept = ? WHERE session_id = ?",
                             [(time.time(), sid) for sid in self.stopped_at_start])
        finally:
            conn.close()
        for sid in [sid for sid in self.held if sid not in known]:
            for listing in self.held.pop(sid):           # no session of the table: nothing to take back
                held.let_go(listing["name"])
        # this Python's own ag, asked once (a process of its own, about 0.25 s): ahead of what needs it first -- an
        # agent's environment, its start -- not on it
        threading.Thread(target=launch.own_ag, name="own-ag", daemon=True).start()

    # -- the runners

    def _runner(self, session_id: str, make: bool = True) -> Optional[Runner]:
        """The session's runner; made now, with `make`, if it has none."""
        with self.lock:
            runner = self.runners.get(session_id)
            if runner is None and make:
                runner = self.runners[session_id] = Runner(self, session_id)
            return runner

    def _runner_of(self, session_id: str) -> Optional[Runner]:
        """The runner of a session the table has; None for one it does not have (and has no runner for)."""
        runner = self._runner(session_id, make=False)
        if runner is None and self._row(session_id) is not None:
            runner = self._runner(session_id)
        return runner

    @property
    def renames(self) -> Dict[str, str]:
        """Each session's command naming it, held for its turn's end (`rename`)."""
        with self.lock:
            runners = list(self.runners.values())
        return {r.session_id: r.rename_held for r in runners if r.rename_held is not None}

    # -- the table

    def _db(self):
        return store.write("sessions", rows=True)

    def extra_args(self, s: dict) -> List[str]:
        """What the session `s` (a row of the table) is started with besides its harness's own options: what the
        application gives it (`contributions`), as its harness takes it (launch.py's `contributed_args`)."""
        return launch.contributed_args(self.contributions.launch(s), s)

    def _row(self, session_id: str) -> Optional[dict]:
        conn = self._db()
        try:
            r = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
            return dict(r) if r else None
        finally:
            conn.close()

    def keep_facts_of_all_once(self) -> None:
        """Every session of the table given its facts, once for a home (facts.py's `keep_all_once`), in the background:
        those kept from before facts were."""
        conn = self._db()
        try:
            rows = [dict(r) for r in conn.execute(f"SELECT {', '.join(COLUMNS)} FROM sessions")]
        finally:
            conn.close()
        threading.Thread(target=facts.keep_all_once, args=(rows,), name="runtime-facts-all", daemon=True).start()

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

    # -- what the page reads: no runner waited for

    def list(self) -> List[dict]:
        """Every session the table has, newest first, each with `queued` (its messages waiting), `pid` (the
        platform's process for it), `since` (when that started), `terminal` (whether that is a terminal) and
        `fullscreen` (whether it runs Claude Code's full screen), `answer` (the last answer typed from the page,
        `answer`), `typed` (when anything was last typed into its terminal) and `stopped_at` (when what was last typed
        there was a key that stops a turn alone; None: something else was -- after its call before, its message taken
        back is still in Claude Code's input box untouched: data.py's `taken_back`'s `since`, `took_back`), `box` (since
        that key, what its message box shows) and `sent` (its latest messages from Chat, {cid,
        text, at}, as each came: `send`)."""
        with self.lock:
            runners = dict(self.runners)
        return [self._listed(s, runners.get(s["session_id"])) for s in sessions.stored()]

    def listed(self, session_id: str) -> dict:
        """The session as `list` has it."""
        return next(x for x in self.list() if x["session_id"] == session_id)

    @staticmethod
    def _listed(s: dict, runner: Optional[Runner]) -> dict:
        a, t = (runner.agent, runner.terminal) if runner is not None else (None, None)
        return {**s, "queued": list(a.queue) if a else [], "terminal": t is not None,
                "answer": runner.answered if runner is not None else None, "typed": t.typed if t else None,
                "stopped_at": (t.stopped or None) if t else None, "shown": t.shown if t else None,
                "box": t.box() if t is not None and t.stopped else None,
                "fullscreen": bool(t and t.fullscreen), "pid": t.pid if t else a.pid if a else None,
                "since": t.since if t else a.since if a else None,
                "sent": list(runner.sent) if runner is not None else []}

    def output(self, session_id: str, since: int, wait: float = 0.0):
        """What the session's terminal printed after byte `since`, waiting up to `wait` seconds for
        something: (bytes, where they end, whether they start further back than asked -- what was
        kept, all of it; exit code or None). None when it has no terminal."""
        runner = self._runner(session_id, make=False)
        t = runner.terminal if runner is not None else None
        if t is None:
            return None
        return t.output(since, wait)

    def redraw(self, session_id: str) -> None:
        """The session's full-screen terminal drawn all again by its process, where what is kept of what it printed
        (`output`) no longer holds the last time it was (its driver's `redraw`)."""
        runner = self._runner(session_id, make=False)
        t = runner.terminal if runner is not None else None
        if t is not None:
            t.redraw()

    # -- sessions made

    def create(self, gatherer: str, cwd: str, permission_mode: str = "auto", harness: str = harnesses.DEFAULT,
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
        s = self._row(session_id)
        if s is not None:
            return s
        runner = self._runner(session_id)            # one at a time: by its runner, made before its row is there
        return runner.call(runner.adopt, gatherer)

    # -- commands, each run by the session's runner: the answer waited for

    def send(self, session_id: str, text: str, cols: int = 120, rows: int = 32, fullscreen: bool = False,
             cid: Optional[str] = None) -> dict:
        """The message to the session: typed into its terminal, if one is open -- only into its message box, empty: refused
        (NotAtBox) while a dialog, a menu, a question or a permission it asks has the keys, or while something typed
        there is not sent (its driver's `at_box`); else, as `chat_mode` says, its
        terminal opened (`cols` x `rows`, `fullscreen` as `terminal` takes it) with the message its first
        prompt, or a turn of its agent -- now, or, while one runs, after it -- the agent started if it is not
        running. A turn of the agent's running or waiting takes it in either mode. The session as `list` has it;
        the message kept in its gatherer as sent from Chat (actions.py's `chat_sent`). `cid`: the send's id,
        as the page that sent it knows it (one made here if none): kept with it, before it is typed (`sent`), and with
        `chat_sent` -- Chat's view tells the message it became by it."""
        sent = {"cid": str(cid or f"chat:{uuid.uuid4().hex}")[:80], "text": (text or "").strip(), "at": time.time()}
        kept = None
        if sent["text"] and not sent["text"].startswith("/"):
            row = self._row(session_id)
            if row is not None:                  # Chat's view has it at once
                kept = self._runner(session_id)
                with kept.lock:
                    kept.sent.append(sent)
                    del kept.sent[:-SENT_KEPT]
                self._changed(row["gatherer"], session_id)
        try:
            got = self._send(session_id, text, cols, rows, fullscreen)
        except Exception:
            if kept is not None:                 # not sent: not kept
                with kept.lock:
                    if sent in kept.sent:
                        kept.sent.remove(sent)
            raise
        actions.chat_sent(got.get("gatherer"), got.get("session_id"), sent["text"], sent["at"], sent["cid"])
        return got

    def _send(self, session_id: str, text: str, cols: int, rows: int, fullscreen: bool) -> dict:
        text = (text or "").strip()
        if not text:
            raise SessionError("the message is empty")
        runner = self._runner_of(session_id)
        if runner is None:
            raise SessionError(f"no session {session_id} started from the platform")
        return runner.call(runner.send, text, cols, rows, fullscreen)

    def stop(self, session_id: str) -> dict:
        """The session's agent ended: its stdin closed, so it exits and the session shows Closed until
        the next message resumes it; a kept session with no process is closed so at once, and so is one that ran
        and has no process now (its end recorded now: `ended`), unless a process outside has it open. In the middle
        of a turn, the turn is cut off (its process group terminated) and what waits is dropped. A terminal is closed as a terminal window is: hung up,
        whatever it was doing, and its end recorded before this returns, so the session can be opened
        again straight away. The session as `list` has it."""
        runner = self._runner_of(session_id)
        if runner is None:
            raise SessionError(f"no session {session_id} started from the platform")
        return runner.call(runner.stop)

    def discard(self, session_id: str) -> None:
        """A session that never started, forgotten (module doc): its row deleted, and the agent layer's rows of it as an
        actor (store.discard_actor); then the application told (`on_discarded`), which lets go of its own -- what it
        answers said, the session forgotten all the same. Refused while a process of the platform's runs for it, or a
        message waits for one, and once a turn of it has ended; that its gatherer has no conversation of it is the caller's to tell (data.py's
        `has_conversation`)."""
        runner = self._runner_of(session_id)
        if runner is None:
            raise SessionError(f"no session {session_id} started from the platform")
        s = runner.call(runner.discard)
        with self.lock:
            if self.runners.get(session_id) is runner:
                del self.runners[session_id]
        facts.discarded(s["gatherer"], session_id)
        if self.on_discarded is not None:
            try:
                self.on_discarded(s["gatherer"], session_id)
            except Exception as exc:  # noqa: BLE001 - its own rows: what went wrong said, the discard done
                print(f"platform: the application's rows of {session_id} not let go: {exc}", file=sys.stderr,
                      flush=True)
        self._changed(s["gatherer"], session_id)

    def put_away(self, session_id: str, before: float) -> bool:
        """The session's process ended as the platform's own end ends it, its end KEPT (module doc) -- shown
        Idle, and resumed by its next message or terminal -- if nothing was done with it since `before`: not
        started since, nothing typed into its terminal, no answer being typed into it, no turn of its agent's
        running or waiting, no command of it running or waiting. Whether it was put away; a terminal's end is recorded
        before this returns. Which processes, and when, is saved.py's (`Rest`)."""
        runner = self._runner(session_id, make=False)
        if runner is None:
            return False
        try:
            done, put = runner.call_if_free(runner.put_away, before)
        except SessionError:
            return False
        return bool(done and put)

    def terminal(self, session_id: str, cols: int = 120, rows: int = 32, fullscreen: bool = False,
                 prompt: Optional[str] = None) -> dict:
        """The session opened in a terminal, `cols` x `rows`: its interactive Claude Code, started unless
        it runs already -- in its classic screen, or with `fullscreen` the screen its settings choose --
        with `prompt` its first message (typed into it, if it runs already). Its idle `-p` agent is ended
        first; refused while that one's turn runs, or while another process has the session open. The
        session as `list` has it."""
        if not sessions.TERMINALS:
            raise SessionError("a terminal needs a Unix pseudo-terminal, which this system does not have")
        runner = self._runner_of(session_id)
        if runner is None:
            raise SessionError(f"no session {session_id} started from the platform")
        return runner.call(runner.open_terminal, cols, rows, fullscreen, prompt)

    def type(self, session_id: str, data: str) -> None:
        """What was typed in the page, to the session's terminal, as typed (its driver's `type`: a key that stops a turn
        held while the platform's own keys go in). Such a key (Esc) goes to the terminal at once, not behind the
        runner's commands -- a message waiting on its screen for its box, BOX_SETTLE -- which the terminal holds it
        for instead (`keys_ahead`): answered in milliseconds, typed after them; any other key in its place among
        them."""
        runner = self._runner(session_id, make=False)
        if runner is None:
            raise SessionError("the session has no terminal open")
        if data in STOP_KEYS:
            runner.type(data)
            return
        runner.call(runner.type, data)

    def resize(self, session_id: str, cols: int, rows: int) -> None:
        """The terminal is `cols` x `rows` now: its process is told (SIGWINCH)."""
        runner = self._runner(session_id, make=False)
        if runner is None:
            raise SessionError("the session has no terminal open")
        runner.call(runner.resize, cols, rows)

    def rename(self, session_id: str, command: str) -> bool:
        """The harness's command that names the session (harness_kit's `rename_command`: the harness's `/rename ...`),
        held to be typed into its terminal once its turn is over (`rename_due`), in place of one held before: True,
        or False when the platform runs no terminal for it (nothing is held)."""
        runner = self._runner(session_id, make=False)
        if runner is None:
            return False
        return runner.call(runner.rename, command)

    def rename_due(self, idle) -> List[str]:
        """Each command held by `rename` typed into its session's terminal, where the session is in `idle` -- its turn
        over and nothing asked, so its terminal waits on a prompt, not in a dialog where Enter would pick an option --
        and its input box is the harness's alone (its driver's `box_is_free`); a session with a command of its own
        running or waiting, held for the next time. The sessions it was typed for."""
        idle = set(idle)
        with self.lock:
            due = [r for sid, r in self.runners.items() if sid in idle and r.rename_held is not None]
        typed = []
        for runner in due:
            try:
                done, was_typed = runner.call_if_free(runner.type_rename)
            except SessionError:
                continue
            if done and was_typed:
                typed.append(runner.session_id)
        return typed

    def answer(self, session_id: str, ask: dict, choice: dict) -> dict:
        """What the session's terminal asks (data.py's `asking`: a question, a plan to approve, a permission) answered
        with `choice` (answers.py): its keys typed into the terminal one at a time, ANSWER_GAP apart, as if picked
        there. Refused where the platform has no terminal for the session, or where something was typed into
        it since it asked -- its dialog may no longer be as it first showed -- or, codex's, where the terminal
        opened after it asked: codex does not ask again on resuming. A permission is refused too where the terminal
        opened after it asked (the process that asked is gone, and its dialog with it) or its screen shows no dialog
        (its driver's `dialog`: the keys would go into its message box); once its keys are in, its dialog closing is
        what settles it here (`watch_closing`). -> the answer, as `list` then has it: {call (what it answered: data.py's
        `id`), summary, expect (what the harness's result for the call will hold), at}. A dialog only its screen shows
        (sessions.py's DIALOG): one of its options picked."""
        runner = self._runner(session_id, make=False)
        if runner is None:
            raise SessionError("the platform doesn't run this session's terminal. Answer it in the terminal that does.")
        return runner.call(runner.answer, ask, choice)

    # -- the platform's end

    def reattach(self) -> List[str]:
        """What the supervisor held for this process's sessions while no agent service was there taken back, each
        session's newest process (runner.py's `reattach`): its terminal, or its headless agent. The others -- an
        older one ending as the newest started -- let go of. -> the sessions taken back."""
        taken = []
        for sid, listings in list(self.held.items()):
            newest, *older = sorted(listings, key=lambda p: (p.get("state") == "running", p.get("started") or 0),
                                    reverse=True)
            for listing in older:
                held.let_go(listing["name"])
            try:
                self._runner(sid).reattach(newest)
                taken.append(sid)
            except Exception as exc:  # noqa: BLE001 - one not taken back is let go of; the rest go on
                print(f"agent service: session {sid} not taken back ({exc!r}): its process let go of", file=sys.stderr,
                      flush=True)
                held.let_go(newest["name"])
        self.held = {}
        return taken

    def detach(self) -> None:
        """This process lets go of its agents, which the supervisor holds on (the agent service stopping under one,
        to be started again): no command taken from now on, none ended, no end recorded (`close` does nothing after)."""
        with self.lock:
            self.closing = self.detached = True
            runners = list(self.runners.values())
        for runner in runners:
            runner.detach()

    def close(self) -> None:
        """Every agent's stdin closed, so each ends after its turn; any still running after 5 s is
        stopped; every terminal hung up, and killed if still there after 5 s. Returns once each one's
        end is recorded. Each is kept: the platform's end did not close it. The commands waiting are refused, and
        those after; those running given CLOSE_WAIT, all told. Nothing, once this process has let go of them
        (`detach`)."""
        if self.detached:
            return
        with self.lock:
            self.closing = True
            runners = list(self.runners.values())
        for runner in runners:
            runner.begin_close()
        for runner in runners:
            runner.finish_close()
        end = time.time() + CLOSE_WAIT
        for runner in runners:
            runner.join(end - time.time())
