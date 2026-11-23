"""An agent's terminal: open_terminal, type, resize (DESIGN.md, "AgentAPI"), done with today's code until stage 3 moves
it into the agent layer: the terminals the dashboard's sessions run (sessions.py's `terminal`, `type`, `resize`). A
terminal's id is its agent's, the id of its session; or a plain shell's.

Transitional calls (DESIGN.md's table), what today's routes read until the stage that removes them:

    output_after(terminal, since, wait)       what a terminal printed after a byte, as GET /api/terminal streams it to
                                              the page: by where it ends, starting over from what is kept (stage 6)
    start_shell, close_shell, shells          plain shells, which are no agents: the Terminal app's (stage 5)

A SessionError (no terminal open, no pseudo-terminals here, another process holds the session, ...) is Refused, as
today_errors makes it.
"""

from typing import Any, Dict, List, Optional, Tuple

from ..errors import Invalid
from ..types import AgentId
from .parts import AgentParts
from .today import today_errors

Printed = Tuple[bytes, int, bool, Optional[int]]     # output_after's: the bytes, their end, a start over, an exit code


class TerminalCalls:
    parts: AgentParts

    def open_terminal(self, agent: AgentId, cols: int, rows: int, *, fullscreen: bool = False,
                      group: Optional[str] = None) -> str:
        """The agent's terminal, its harness's own screen, started unless it runs already -- in its classic screen, or
        with `fullscreen` the screen its settings choose -- `cols` x `rows` (sessions.py's `terminal`): its id, the
        agent's. An agent of `group` not started here is taken into the dashboard's table first (`adopt`), as `send`
        takes it."""
        started = self.parts.sessions
        with today_errors():
            if group and agent:                          # one not started here: in the table, to be opened
                agent = started.adopt(group, agent)["session_id"]
            started.terminal(agent, cols, rows, fullscreen)
        return agent

    def type(self, terminal: str, data: bytes) -> None:
        """What was typed, as typed (sessions.py's `type`: a key that stops a turn held while the dashboard's own keys
        go in). `data` is UTF-8, the page's keys as it sends them."""
        try:
            text = data.decode("utf-8", "surrogatepass")
        except UnicodeDecodeError as exc:
            raise Invalid(f"what was typed isn't UTF-8: {exc}") from exc
        with today_errors():
            self.parts.sessions.type(terminal, text)

    def resize(self, terminal: str, cols: int, rows: int) -> None:
        """Its process told its new size (sessions.py's `resize`)."""
        with today_errors():
            self.parts.sessions.resize(terminal, cols, rows)

    # -- transitional (module doc) -------------------------------------------------------------------------------------

    def output_after(self, terminal: str, since: int, wait: float = 0.0) -> Optional[Printed]:
        """What the terminal printed after byte `since`, waiting up to `wait` seconds for something (sessions.py's
        `output`): (those bytes, where they end, whether they start further back than asked -- all that is kept --,
        its exit code or None). None: it has no terminal. A reading that starts over has a full screen drawn all
        again by its process (sessions.py's `redraw`), as what is kept may not hold all of it."""
        started = self.parts.sessions
        got = started.output(terminal, since, wait)
        if got is not None and got[2]:
            started.redraw(terminal)
        return got

    def start_shell(self, group: str, cwd: str, *, cols: int = 120, rows: int = 32,
                    folder: Optional[int] = None) -> Dict[str, Any]:
        """A plain shell, the user's login shell, opened in `cwd` and listed under the group -- in its folder `folder`
        (folders.py's id), if given -- for as long as it runs (sessions.py's `shell`): {id, the id of its terminal;
        gatherer, cwd, since, folder}."""
        with today_errors():
            return self.parts.sessions.shell(group, cwd, cols, rows, folder)

    def close_shell(self, shell: str) -> None:
        """The shell's terminal closed as a window is: hung up, and gone from `shells` (sessions.py's `close_shell`)."""
        with today_errors():
            self.parts.sessions.close_shell(shell)

    def shells(self) -> List[Dict[str, Any]]:
        """The plain shells open, the oldest first, each as `start_shell` answers it (sessions.py's `shells`)."""
        return self.parts.sessions.shells()
