"""Plain shells, the Terminal app's (DESIGN.md, "The application layer"): the user's own login shell, opened from a
group's row in the directory the page gives it (where a new agent there would start), in a terminal of its own
(home_kit's ptys) that the page draws as it draws an agent's. No agent: no context, not run through ag, and not kept --
it lives as long as the dashboard does. Its id, "shell:" and 12 hex digits (SHELL_ID), which no agent's has, is what
the terminal routes reach it by (api/terminal.py: `output`, `type`, `resize`); it is listed under its group -- in its
folder, if it was opened in one -- until it exits, is closed (`close`), or the folder it is in is (`folders_closed`).

    Shells          the shells open, and what each printed
    login_shell()   the user's shell
"""

import os
import re
import threading
import time
import uuid
from typing import Callable, Dict, List, Optional, Sequence

from agent_layer.api.environment import without_agent
from home_kit import ptys

try:                                    # the user's account, for their shell: Unix only
    import pwd
except ImportError:
    pass

SHELL_ID = re.compile(r"shell:[0-9a-f]{12}")   # a shell's id: never an agent's
GROUP = re.compile(r"[A-Za-z0-9._-]+")         # the names ag takes for a group
KEEP = 512 * 1024                              # how much of what a shell printed is kept, for a page that comes back
NO_TERMINAL = "the session has no terminal open"   # what typing into, or sizing, one not open answers


class ShellError(ValueError):
    """What the shells refuse: the page shows its text."""


def login_shell() -> str:
    """The user's shell: $SHELL, else the one their account names, else /bin/sh -- the first that can be run."""
    try:
        theirs = pwd.getpwuid(os.getuid()).pw_shell
    except (KeyError, NameError):
        theirs = ""
    for program in (os.environ.get("SHELL"), theirs, "/bin/sh"):
        if program and os.path.isabs(program) and os.access(program, os.X_OK):
            return program
    raise ShellError("no shell to run: set SHELL")


class _Shell(ptys.Pty):
    """One shell: its process in its terminal, and what it printed (Pty's), as `Shells` lists it (`listed`)."""

    def __init__(self, pid: int, fd: int, listed: dict):
        super().__init__(pid, fd)
        self.listed = listed
        self.reader: Optional[threading.Thread] = None


class Shells:
    """The shells open (module doc). Thread-safe: the server's routes share one. `on_change(group, shell_id)` is told
    as one opens or ends (the server rings its streams with it)."""

    def __init__(self, on_change: Optional[Callable[[str, str], None]] = None):
        self.on_change = on_change
        self.lock = threading.Lock()             # `running`'s
        self.running: Dict[str, _Shell] = {}     # the shells open, by id

    def open(self, group: str, cwd: str, cols: int = 120, rows: int = 32, folder: Optional[int] = None) -> dict:
        """A new shell, listed under `group` -- in its folder `folder` (the agent layer's id of it), for as long as it
        runs, if given: the user's login shell in `cwd`, as a login shell, in a terminal `cols` x `rows`, in the
        environment the dashboard's agents run in, less what ties one to an agent (agent_layer.api.environment's
        `without_agent`) and the dashboard's own terminal. The shell as `listed` has it: {id, gatherer, cwd, since,
        folder}."""
        if not ptys.AVAILABLE:
            raise ShellError("a terminal needs a Unix pseudo-terminal, which this system does not have")
        group = (group or "").strip()
        if not GROUP.fullmatch(group):
            raise ShellError("a gatherer name can only contain letters, digits, '.', '_' and '-'")
        cwd = os.path.abspath(os.path.expanduser((cwd or "").strip() or "~"))
        if not os.path.isdir(cwd):
            raise ShellError(f"no directory {cwd}")
        program = login_shell()
        env = {**{k: v for k, v in without_agent().items() if k not in ptys.OUTER_TERMINAL and k != "OLDPWD"},
               "TERM": "xterm-256color", "COLORTERM": "truecolor", "PWD": cwd, "SHELL": program}
        cols, rows = max(20, min(int(cols), 500)), max(5, min(int(rows), 200))
        with self.lock:
            shell_id = "shell:" + uuid.uuid4().hex[:12]
            try:
                pid, fd = ptys.spawn(["-" + os.path.basename(program)], env, cwd, cols, rows, executable=program)
            except OSError as exc:
                raise ShellError(f"could not open a terminal: {exc}") from exc
            shell = _Shell(pid, fd, {"id": shell_id, "gatherer": group, "cwd": cwd, "since": time.time(), "folder": folder})
            self.running[shell_id] = shell
            shell.reader = threading.Thread(target=self._follow, args=(shell,), name="ag-shell", daemon=True)
            shell.reader.start()
        self._changed(group, shell_id)
        return dict(shell.listed)

    def listed(self) -> List[dict]:
        """The shells open, the oldest first: {id, gatherer, cwd, since, folder}."""
        with self.lock:
            return sorted((dict(shell.listed) for shell in self.running.values()), key=lambda s: s["since"])

    def close(self, shell_id: str) -> None:
        """The shell's terminal closed as a window is: hung up, and gone from `listed` before this returns."""
        with self.lock:
            shell = self.running.get(shell_id)
        if shell is None:
            raise ShellError(f"no shell {shell_id} open")
        shell.hang_up()
        self._gone(shell)

    def folders_closed(self, group: str, folders: Sequence[int]) -> None:
        """The group's folders `folders` closed: every shell open in one of them closed too."""
        closing = set(folders)
        for listed in self.listed():
            if listed["gatherer"] == group and listed["folder"] in closing:
                try:
                    self.close(listed["id"])
                except ShellError:
                    pass                                # ended meanwhile

    def output(self, shell_id: str, since: int, wait: float = 0.0) -> Optional[ptys.Printed]:
        """What the shell printed after byte `since`, waiting up to `wait` seconds for something (Pty's `after`); None
        when no shell of that id is open."""
        shell = self.running.get(shell_id)
        if shell is None:
            return None
        return shell.after(since, wait)

    def type(self, shell_id: str, data: str) -> None:
        """What was typed in the page, to the shell, as typed."""
        shell = self.running.get(shell_id)
        if shell is None:
            raise ShellError(NO_TERMINAL)
        try:
            shell.write(data.encode("utf-8"))
        except OSError as exc:
            raise ShellError(f"the terminal is gone: {exc}") from exc

    def resize(self, shell_id: str, cols: int, rows: int) -> None:
        """The shell's terminal is `cols` x `rows` now: its process is told (SIGWINCH)."""
        shell = self.running.get(shell_id)
        if shell is None:
            raise ShellError(NO_TERMINAL)
        cols, rows = max(20, min(int(cols), 500)), max(5, min(int(rows), 200))
        try:
            shell.set_size(cols, rows)
        except OSError:
            pass

    def close_all(self) -> None:
        """Every shell hung up, and killed if still there after 5 s: the dashboard's end. Returns once each has ended."""
        with self.lock:
            shells = list(self.running.values())
        for shell in shells:
            shell.hang_up()
        for shell in shells:
            if shell.reader is not None:
                shell.reader.join(timeout=5)
                if shell.reader.is_alive():
                    shell.kill()
                    shell.reader.join(timeout=2)

    def _follow(self, shell: _Shell) -> None:
        """What the shell prints, until it exits: kept, and the pages watching it woken; then it is gone from the list."""
        while True:
            chunk = shell.read()
            if not chunk:
                break
            shell.keep(chunk, KEEP)
        shell.finish()
        with self.lock:
            if self.running.get(shell.listed["id"]) is shell:
                del self.running[shell.listed["id"]]
        self._changed(shell.listed["gatherer"], shell.listed["id"])

    def _gone(self, shell: _Shell) -> None:
        """Once it is hung up, its end recorded by its reader: killed if it is still there after 5 s."""
        if shell.reader is None:
            return
        shell.reader.join(timeout=5)
        if shell.reader.is_alive():
            shell.kill()
            shell.reader.join(timeout=5)

    def _changed(self, group: str, shell_id: str) -> None:
        if self.on_change is not None:
            try:
                self.on_change(group, shell_id)
            except Exception:  # noqa: BLE001 - a listener's trouble is not the shell's
                pass
