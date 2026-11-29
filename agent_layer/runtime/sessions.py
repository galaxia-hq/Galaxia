"""Sessions started from the page: a headless agent per session, run through ag, that the page
sends messages to. Each is an ordinary ag session -- a channel of its gatherer, shown like any
other actor -- and the agent layer's own table, `sessions` in its database (home_kit's store:
<home>/agent_layer/agent.db), keeps which ones it started:

    session_id       the session's id, chosen here, which ag makes the gatherer's channel: Claude Code's own
                     (--session-id); for a harness that picks its session's id only at its first call (codex's
                     thread, agy's conversation), the channel ag keeps that session in (`ag --channel`), for good
    gatherer         the gatherer it joined (ag makes a new one on its first call)
    harness          the harness it runs on, as harness_kit names it (of `HARNESSES`: those it can start)
    cwd              where the agent runs
    permission_mode  Claude Code's --permission-mode: auto (the default), acceptEdits, plan, ...; for codex,
                     auto is --approve-for-me, bypassPermissions its bypass, any other none (codex asks)
    model            the model it runs (-m), NULL: the harness's own default
    harness_id       the harness's own id for it, where that is not `session_id` (codex's thread, agy's conversation),
                     once its first call named it (`own_id`); NULL: the same, or not known yet
    started_as       (sessions from before `ag --channel`) the id one was started under, before it was renamed to the
                     harness's once its first call named that; NULL for any other
    created_at       when it was started (ISO, UTC)
    turns            how many of its turns have ended: after the first, a restart resumes it
    status           starting / running / idle / terminal / stopped / failed, as last seen
    last_error       why its last turn or process failed, if one did
    kept             when (epoch seconds) its process was ended by the platform stopping -- a restart, a
                     crash -- or put away by it (`put_away`), not closed: it shows Idle, not Closed, until it
                     is opened again (here or elsewhere) or closed from the list; 0 when not kept
    ended            when (epoch seconds) the platform's last process for it ended -- closed from the list,
                     exited, hung up; not a codex turn's own end -- what tells it Closed where ag cannot tell
                     whether a process runs (no /proc: macOS); 0 when none has
    role             what the session is for, besides its messages: "coordinator", a coordinator agent
                     (coordination.py), run with that role's instructions added to its harness's own on every run
                     (`instructions`); or, as JSON, {"app": name, "key": instance}: the actor an app started with
                     it (app_agents.py), attached to it -- its tools and instructions what the application gives it
                     (`extra_args`) -- or {"<name>": key}, one from before the app was one (adopted: app_agents.py's
                     `adopt_all`); NULL, an actor like any other
    over             a coordinator agent's NODE, the part of the list it is over (coordinators.py): "all", "groups:<id>",
                     "group:<name>" or "folder:<id>"; NULL, its group's

The agent is one long-running process, `claude -p --input-format stream-json --output-format stream-json ...` as
its harness's class launches it (launch.py's `launched`: the one launch path, `ag claude`'s too): each message is a
line on its stdin, a turn, and each turn ends with a `result` line on its stdout. A message sent while a turn runs
waits for it. Between turns it gives way (`hold`, yielding): another process opening the session -- a terminal
resuming it -- stops it and takes the session over; before the next turn it stops giving way, and if it was taken
meanwhile the message is refused. A process that is gone (taken
over, exited, the platform restarted) is started again on the next message, resuming the session
(`--resume`) once it has had a turn, or its harness has saved it (`resumes`).

Any Claude Code session of a gatherer can be messaged so, not only one started here (`adopt`: it
joins the table, to be resumed in the directory its calls named) -- while no other process has it
open. ag records which process has each session open (`_open` in the gatherer's database: its
launcher's claim, and each call's), and refuses a second one; the platform asks the same before
it starts one (`holder`), and its own agent, claimed as it is launched, is refused like any other. The
platform never takes a session from another live process, idle or not: only once it has ended. What the agent said is not kept here:
the page reads it from the gatherer, like every actor's history. Its stderr, and every line it
printed, go to its log in the agent layer's own folder, <home>/agent_layer/logs/<session_id>.log.

A session can be opened in a TERMINAL instead (`terminal`): Claude Code's own interactive UI,
`claude ...` with no `-p` as its class launches it, in a pseudo-terminal the page draws (xterm.js) --
the same process `ag claude` in a terminal outside would run, less its notes on what it set up, so it shows and
asks what it would there (the trust dialog, permission prompts) and its keys are its own. The page
gets what it prints (`output`, kept the last TERM_KEEP bytes so a page that comes back redraws it) and sends what is typed (`type`) and
the window's size (`resize`). A full screen draws only what changed, so once what is kept no longer holds the
last time it was drawn whole, a page replaying it would miss whatever has not changed since -- Claude Code's
input box, its status line: its process is made to draw it all again (`redraw`). Opening it ends the session's idle `-p` agent first; from then on the
terminal has the session, and a message sent from any view is typed into it -- pasted, then Enter --
until it is closed (`stop`) or exits. Unix only: it needs `pty` (TERMINALS).

Which a message OPENS, when the session has no terminal open, is the home's config.toml's to say
(`chat_mode`): `[platform] chat = "terminal"`, the default, opens its terminal, the message given as its
first prompt (after `--`, so it is never read as an option), so the session is always seen in its own UI;
`chat = "headless"` sends it to the `-p` agent above. Either way, a turn the agent is running takes
the message after it, in the agent.

A session whose process the platform's own end took (`close`, or a platform gone without one: what
it last recorded running) is KEPT: not closed by anyone, so shown Idle with no process, to be picked
up by its next message or terminal. So is one whose process the platform PUT AWAY (`put_away`): an
actor saved for later, left unused (saved.py's `Rest`). Closing it (`stop`), or its process ending any
other way, clears it.

A session that NEVER STARTED -- made (`create`), but no process of it ever had a turn, so its gatherer has
nothing of it -- can be DISCARDED (`discard`): its row deleted, with every row the platform keeps of it as an
actor (store.py's `discard_actor`), so it is listed nowhere, as if it had never been made.

CODEX runs the same ways, launched by its class: in a terminal, its own interactive UI (`codex
[resume <id>]`); headless, a process per turn, `codex exec --json
[resume <id>] -` with the message on its stdin, ending with the turn. Codex chooses its thread's id,
at its first call; a codex session started here is kept under the platform's id all the same, from that
call on: its launch is given it (the run's channel, `ag --channel <id>`'s) and keeps the run's own thread there. The id is the
session's for good. Codex's own (`harness_id`, `own_id`) is what the platform resumes it by and finds its
records by, and it comes with that first call: in the gatherer, its turns' `model_call` events name it,
and `codex exec`'s `thread.started` names it too.

ANTIGRAVITY (agy) runs in a terminal only, its own interactive UI, whatever `chat_mode` says (its headless
mode is not built): it chooses its conversation's id too, so it is kept under the platform's id as a codex
session is.

A new gatherer, with no session yet, is made by the context code, here (`new_gatherer`: what `ag new <name>` does).

A plain SHELL is no session: the Terminal app's (github.com/szeighami/galaxia-terminal).

The runtime's modules: this one keeps the table, and what is known of a session from it and from its gatherer
(`stored`, `holder`, `resumes`, `own_id`, `took_back`, ...); launch.py how an agent is launched (its names here too:
`agent_env`, `contributed_args`, ...), by its harness's class (galaxia/agents/harnesses/); errors.py what the runtime
refuses (`SessionError`, `NotAtBox`); drivers/ what holds an agent's process -- its terminal (drivers/terminal.py) or
headless (drivers/headless.py), each started first and launched after (drivers/later.py); and registry.py `Sessions`,
importable from here as before.

The context code (ag's home and store) is called here directly: a new group made, a session held. What still runs as
a process of its own until the context server has its socket (step 18) -- a build, the Gatherer's model asked or set --
runs the context code's command line, on this Python (launch.py's `home_command`)."""

import os
import re
import shutil
import sqlite3
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

from galaxia.agents import harnesses
from galaxia.agents.model import roles
from agent_layer.runtime.errors import NotAtBox, SessionError  # noqa: F401 - the runtime's errors, by these names
from agent_layer.runtime.launch import (  # noqa: F401 - how an agent is launched, by the names its callers use
    ACTOR_VAR, PLATFORM_VAR, PARENT_SESSION, actor_env, agent_env, channel_of, contributed_args, entry_env, home_command,
    instructions, picks_id, taken_tools, trusts_folders)
from home_kit import home, own, ptys, store

TERMINALS = ptys.AVAILABLE                      # a terminal needs a pseudo-terminal: Unix only
HARNESSES = tuple(harnesses.runnable())     # the harnesses a session can be started on here (harness_kit's)
PERMISSION_MODES = ("auto", "acceptEdits", "plan", "bypassPermissions", "dontAsk", "manual")
CHAT_MODES = ("terminal", "headless")          # what a message opens for a session with no terminal (`chat_mode`)
COORDINATOR = "coordinator"                    # the role of a coordinator agent (coordination.py)
ROLES = (COORDINATOR,)
ALONE = "self:"                                 # an actor on its own's group of one, `self:<channel>` (groups.py)
SENT_KEPT = 20                                  # a session's latest messages from Chat kept in memory (`send`)
GATHERER = re.compile(r"[A-Za-z0-9._-]+")      # the names ag takes
SHOWN_SECONDS = 1.0                # a permission dialog shown with none recorded this long: what its screen shows is what
#                                    it asks (data.py's `shown_ask`) -- its hook, where it calls one, records it sooner
DIALOG = "dialog"                  # what an ask is that only a terminal's screen shows (data.py's `shown_ask`): a pick


SCHEMA = """CREATE TABLE IF NOT EXISTS sessions (
    session_id      TEXT PRIMARY KEY,
    gatherer        TEXT NOT NULL,
    harness         TEXT NOT NULL,
    cwd             TEXT NOT NULL,
    permission_mode TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    turns           INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL,
    last_error      TEXT,
    kept            REAL NOT NULL DEFAULT 0,
    model           TEXT,
    started_as      TEXT,
    ended           REAL NOT NULL DEFAULT 0,
    role            TEXT,
    over            TEXT,
    harness_id      TEXT
)"""
COLUMNS = ("session_id", "gatherer", "harness", "cwd", "permission_mode", "created_at", "turns", "status", "last_error",
           "kept", "model", "started_as", "ended", "role", "over", "harness_id")
ADDED = (("kept", "REAL NOT NULL DEFAULT 0"), ("model", "TEXT"), ("started_as", "TEXT"),
         ("ended", "REAL NOT NULL DEFAULT 0"), ("role", "TEXT"), ("over", "TEXT"),
         ("harness_id", "TEXT"))   # columns a table from before lacks


def _added(conn: sqlite3.Connection, column: str) -> None:
    if column == "ended":                # what had run and stopped, not kept: ended by now
        conn.execute("UPDATE sessions SET ended = ? WHERE status IN ('stopped', 'failed') AND kept = 0 AND turns > 0",
                     (time.time(),))


store.table("sessions", SCHEMA, added=ADDED, on_added=_added, actor="session_id", merged=store.MOVE)


def log_path(session_id: str) -> str:
    """Where the session's process writes: its stderr, every line it printed, and the platform's own lines."""
    return own.log_file(session_id)


def _insert(conn: sqlite3.Connection, **row) -> None:
    """A row put in the table, by its columns' names (of COLUMNS): any not given takes its default (SCHEMA's)."""
    unknown = set(row) - set(COLUMNS)
    if unknown:
        raise ValueError(f"no such column: {', '.join(sorted(unknown))}")
    conn.execute(f"INSERT INTO sessions ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))


def stored() -> List[dict]:
    """The sessions the table has, newest first, read-only: [] when there is no table yet."""
    with store.reading(rows=True) as conn:
        if conn is None or not store.has(conn, "sessions"):
            return []
        # a table from before `kept`, `model`, `started_as`, `ended`, `role`, `over`, `harness_id` (read before any
        # write has added them): none
        return [{"kept": 0, "model": None, "started_as": None, "ended": 0, "role": None, "over": None, "harness_id": None,
                 **dict(r)}
                for r in conn.execute("SELECT * FROM sessions ORDER BY created_at DESC")]


def _has_calls(gatherer: str, session_id: str) -> bool:
    """Whether the session made a model call: Claude Code has saved it, so it can be resumed."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return False
    try:
        return conn.execute("SELECT 1 FROM _reads WHERE ifnull(p_channel, '') = ? LIMIT 1", (session_id,)).fetchone() is not None
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def resumes(s: dict) -> bool:
    """Whether the session `s` (a row of the table) is resumed when it starts, not started anew: it has had a turn, or
    made a call, or its harness keeps a record of it already (harness_kit's `record_path`). Claude Code writes its record
    once its first message is entered, before any call, and then refuses to start a session of that id again
    ("Session ID ... is already in use"): one closed before its first call was recorded is resumed so."""
    if s["turns"] or _has_calls(s["gatherer"], s["session_id"]):
        return True
    h = harnesses.get(s["harness"])
    try:
        return bool(h and h.record_path(own_id(s), s.get("cwd")))
    except OSError:
        return False


SESSION_ID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def holder(gatherer: str, session_id: str) -> Optional[dict]:
    """The process that has the session open, as the gatherer says, and still runs: {pid, by} -- its
    `_open` row (ag's launcher's claim, or a call's), else the process its newest call named. None:
    none, or none that can be told."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return None
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        rows = []
        if "_open" in tables:
            rows += [(r["pid"], r["pid_started"], r["opened_by"]) for r in conn.execute(
                "SELECT pid, pid_started, opened_by FROM _open WHERE session = ?", (session_id,))]
        cols = {r[1] for r in conn.execute("PRAGMA table_info(_reads)")} if "_reads" in tables else set()
        if {"pid", "pid_started", "p_channel"} <= cols:
            rows += [(r["pid"], r["pid_started"], "call") for r in conn.execute(
                "SELECT pid, pid_started FROM _reads WHERE ifnull(p_channel, '') = ? AND pid IS NOT NULL ORDER BY read_id DESC LIMIT 1",
                (session_id,))]
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    for pid, started, by in rows:
        if home.process_alive(pid, started):
            return {"pid": pid, "by": by}
    return None


def _session_cwd(gatherer: str, session_id: str) -> Optional[str]:
    """Where the session's calls said it works: the newest read's `cwd`."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return None
    try:
        r = conn.execute("SELECT p_cwd FROM _reads WHERE ifnull(p_channel, '') = ? AND p_cwd IS NOT NULL ORDER BY read_id DESC LIMIT 1",
                         (session_id,)).fetchone()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    return r[0] if r else None


def _headless_of(harness: Optional[str]) -> Optional[str]:
    """How `harness` runs headless (harness_kit's `headless`: "session", "turn"), None where it cannot: a message to a
    session of it then opens its terminal, whatever `chat_mode` says."""
    h = harnesses.get(harness)
    return h.headless if h is not None else None


def takes_back(harness: Optional[str]) -> bool:
    """Whether `harness`, stopped (Esc) before any of its answer came, puts the message back in its message box
    (harness_kit's `esc_takes_back`): `took_back` then asks whether it has."""
    h = harnesses.get(harness)
    return bool(h and h.esc_takes_back)


def _session_harness(gatherer: str, session_id: str) -> str:
    """The harness a session of the gatherer runs on, as its hook recorded it (data.py's `harness_of`): harness_kit's
    DEFAULT when none says."""
    from agent_layer.log.data import harness_of  # data imports this module: asked here, once it is loaded
    got = harness_of(gatherer, session_id)
    return got if got in HARNESSES else harnesses.DEFAULT


def _named_id(gatherer: str, channel: str) -> Optional[str]:
    """The harness's own id for the session kept in `channel` under another (`ag --channel`), as the newest of its
    turns' calls recorded it (its `model_call`'s `session`); None: none named (one kept under its own id, or no call
    yet)."""
    conn = store.gatherer(gatherer)
    if conn is None:
        return None
    try:
        row = conn.execute(
            "SELECT json_extract(e.payload_json, '$.session') FROM events e WHERE ifnull(e.p_channel, '') = ? "
            "AND e.event_type_id = (SELECT event_type_id FROM event_types WHERE name = 'model_call') "
            "AND json_extract(e.payload_json, '$.session') IS NOT NULL ORDER BY e.row_id DESC LIMIT 1", (channel,)).fetchone()
    except sqlite3.Error:                        # a gatherer from before events
        return None
    finally:
        conn.close()
    return row[0] if row else None


def own_id(s: dict) -> str:
    """The harness's own id for the session `s` (a row of the table) -- what it is resumed, renamed and found by in the
    harness's own records: `harness_id` where its first call named it (codex's thread, agy's conversation, kept under
    the session's id: `ag --channel`), as the gatherer has it where the row does not yet; else the session's id."""
    if s.get("harness_id"):
        return s["harness_id"]
    return (picks_id(s.get("harness")) and _named_id(s["gatherer"], s["session_id"])) or s["session_id"]


def _why(session_id: str) -> Optional[str]:
    """What ag said last, in the session's log ("ag: ..."): why its process ended, if it said."""
    try:
        with open(log_path(session_id), encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()[-200:]
    except OSError:
        return None
    said = [l.strip()[4:] for l in lines if l.startswith("ag: ")]
    return said[-1] if said else None


def known_role(role: str) -> bool:
    """Whether `role` is one a session may have: one of ROLES, or an app's actor's (app_agents.py's `role_of`): the
    actor an app started, {"app": name, "key": instance}, or one from before it was an app, {"<name>": key}."""
    if role in ROLES:
        return True
    return roles.role_of({"role": role}) is not None


def new_gatherer(name: str) -> dict:
    """A new gatherer named `name`, made by the context code (ag's home, here: what `ag new` does) with the home's
    default policy and pollers: {name}. Refused when one has the name already."""
    name = (name or "").strip()
    if not GATHERER.fullmatch(name):
        raise SessionError("a gatherer name can only contain letters, digits, '.', '_' and '-'")
    if os.path.isdir(home.gatherer_dir(name)):
        raise SessionError(f"there is a gatherer {name} already")
    from ag.ag_harness.home import ConfigError, home as ag_home
    from ag.ag_harness.store import paths
    try:
        with paths.at(home.HOME):
            ag_home(home.HOME).new_gatherer(name)
    except (ConfigError, OSError) as exc:
        raise SessionError(str(exc) or f"could not make gatherer {name}") from exc
    return {"name": name}


def hold(gatherer: str, session_id: str, pid: int, yields: bool) -> Optional[bool]:
    """The process `pid`, which has the session open, gives way to another's claim (`yields`: idle, it may be stopped)
    or stops giving way (a turn begins), by the context code (ag's store, here: what `ag home hold` does): whether it
    still has the session -- False once another took it (or it never had it); None where that cannot be told."""
    from ag.ag_harness.store import operations, paths, schema
    from ag.ag_harness.store.notify import notify
    from ag.ag_harness.store.processes import identity
    process = identity(pid)
    try:
        with paths.at(home.HOME):
            if process is None or not os.path.exists(paths.db_path(gatherer)):
                return False
            kept = operations.hold(schema.connect(gatherer), session_id, process, yields)
            if kept:
                notify(gatherer, "open")
    except sqlite3.Error:
        return None
    return kept


def available(environ: Optional[Dict[str, str]] = None) -> List[str]:
    """The harnesses a new session can run on here, of HARNESSES: those ag's config.toml has an entry for
    ([cli.harnesses.<name>]; every one, before ag first wrote its [cli]) whose command is on the PATH --
    the agent's, or the one the entry's own env sets."""
    try:
        import tomllib
        with open(os.path.join(home.HOME, "config.toml"), "rb") as fh:
            cli = tomllib.load(fh).get("cli")
    except FileNotFoundError:
        cli = None
    except (OSError, ValueError):                 # unreadable, or not TOML: ag runs none
        return []
    entries = {name: {} for name in HARNESSES} if not isinstance(cli, dict) else cli.get("harnesses")
    path = agent_env(environ).get("PATH")
    found = []
    for name in HARNESSES:
        entry = entries.get(name) if isinstance(entries, dict) else None
        if not isinstance(entry, dict):
            continue
        command = entry.get("command") or [name]
        command = [command] if isinstance(command, str) else command
        env = entry.get("env") if isinstance(entry.get("env"), dict) else {}
        where = env.get("PATH") or path
        if isinstance(command, list) and command and shutil.which(os.path.expanduser(str(command[0])),
                                                                   path=os.path.expanduser(str(where)) if where else None):
            found.append(name)
    return found


def chat_mode() -> str:
    """What a message opens for a session with no terminal open, of CHAT_MODES: the home's config.toml's
    `[platform] chat`; "terminal" when it says none (or none of them), or cannot be read -- and always
    "headless" where there are no terminals (TERMINALS)."""
    if not TERMINALS:
        return "headless"
    try:
        import tomllib
        with open(os.path.join(home.HOME, "config.toml"), "rb") as fh:
            platform = tomllib.load(fh).get("platform")
    except (OSError, ValueError):
        return "terminal"
    mode = platform.get("chat") if isinstance(platform, dict) else None
    return mode if mode in CHAT_MODES else "terminal"


_models: Dict[str, dict] = {}           # harness -> {"at": when asked, "models": [...]}
MODELS_KEEP = 600                       # how long a harness's list of models is kept before it is asked again


def models(harness: str) -> dict:
    """The models a new session of `harness` can run on, as the harness says (harness_kit's `models`): {"models":
    [{slug, name, description}], "default": the one its config names, if any}. Codex's from its catalog; none for
    Claude Code, which runs its own default. Kept MODELS_KEEP once a harness has listed some."""
    h = harnesses.get(harness)
    if h is None:
        return {"models": [], "default": None}
    kept = _models.get(harness)
    if kept and time.time() - kept["at"] < MODELS_KEEP:
        return kept["value"]
    value = h.models({**agent_env(), **entry_env(harness)})
    if value.get("models"):
        _models[harness] = {"at": time.time(), "value": value}
    return value


def timestamp() -> str:
    """Now, as the table and the logs write it: ISO, UTC, to the second."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def took_back(gatherer: str, channel: str, stopped: float) -> bool:
    """Whether Claude Code has put the message it was stopped on back in its input box, untouched: its newest call
    was hung up on before the answer came (the hook server's HUNG_UP), and the last thing typed into its terminal was
    the key that stopped it (`stopped`, its time; 0: something else was), after the call before that one -- in this
    turn. (Not after the stopped call's own read: ag may still have been reading for it.) Not where the call took no
    message back: one later in a turn, or one Claude Code's record says it kept, the turn interrupted once its answer had
    begun (data.py's `withdrawn_reads`)."""
    if not stopped:
        return False
    from agent_layer.log import data                   # data imports this module
    conn = store.gatherer(gatherer)
    if conn is None:
        return False
    try:                                               # the hang-up as ag kept it on the read, or the hook's `call_failed`
        last = data._newest_reads(conn, channel, 2) or []
        if not last or last[0]["error_status"] != data.HUNG_UP:
            return False
        if len(last) > 1 and (data._seconds(last[1]["read_at"]) or 0) >= stopped:
            return False
        read = last[0]["read_id"]
        got = data.withdrawn_reads(conn, channel, data._tables(conn), data.interrupts(data.record_of(conn, channel)),
                                   read).get(read)
        return got is None or (bool(got["said"]) and not got["kept"])    # none withdrawn: not known, as before
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def __getattr__(name: str):
    """`Sessions`, the registry of the sessions started from the page (registry.py), loaded once asked: it imports this
    module, which its callers import it from."""
    if name == "Sessions":
        from agent_layer.runtime.registry import Sessions
        return Sessions
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
