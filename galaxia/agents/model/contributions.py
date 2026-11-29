"""What the application gives each agent it starts (DESIGN.md, "Two layers", rule 3: the agent layer reaches the
application only through what it is given, its contributions), asked of a provider the application hands in when it
builds the agent side (`build(..., contributions=...)`) -- the runtime asks it as it launches an agent:

    launch(session)           what the session's agent is given at launch (types.py's Contributions): the
                              application's tool servers, what its harness runs before its own file edits (a Hook whose
                              `when` is EDIT), and what its instructions say of them
    listed(session, server)   when one of those tool servers last listed its tools (epoch seconds), else None: a
                              terminal's first message waits for that, as its harness starts a turn without waiting for
                              its servers, and keeps the tools a turn starts with to its end (sessions.py's
                              `_first_message`)

The runtime turns what it is given into its harness's own options (harness_kit's `mcp_args`, `instruction_args`,
`edit_guard_args`; sessions.py's `contributed_args`). An EDIT hook given a `url` (and no `command`) is the agent layer's
own guard (galaxia/agents/runtime/edit_guard.py), run before each of the harness's own file edits, as the harness gives
them: it POSTs {"path": the file the edit would change} to the url, which answers {"deny": why} to refuse the edit (null,
or anything else, lets it go) -- the harness's words for the refusal its own. A `command` is run instead, given what
the harness says of the edit on its stdin. `session` is a row of the sessions the runtime keeps, as today's
code has it ({session_id, started_as, gatherer, harness, role, cwd, ...}), until stage 5. Standard library only.

    NO_CONTRIBUTIONS          a provider that gives nothing: the agent side built with none
"""

from typing import Any, Dict, Optional, Protocol

from .types import Contributions, ToolServer

EDIT = "edit"           # a Hook's `when`: before each of the harness's own file edits, its `url` asked (module doc) or
                        # its `command` run, which may refuse the edit


class ContributionsProvider(Protocol):

    def launch(self, session: Dict[str, Any]) -> Contributions:
        """What the session's agent is given at launch (module doc)."""

    def listed(self, session: Dict[str, Any], server: ToolServer) -> Optional[float]:
        """When `server`, one `launch` gave the session, last listed its tools (epoch seconds); None: not yet."""


class _Nothing:
    """Gives no agent anything."""

    def launch(self, session: Dict[str, Any]) -> Contributions:
        return Contributions()

    def listed(self, session: Dict[str, Any], server: ToolServer) -> Optional[float]:
        return None


NO_CONTRIBUTIONS: ContributionsProvider = _Nothing()
