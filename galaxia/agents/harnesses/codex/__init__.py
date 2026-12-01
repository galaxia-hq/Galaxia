"""Codex (`codex`): its class, everything of it Galaxia knows.

    its plugin's parts (DESIGN.md, "Step 20c": harnesses/contract.py), a module each, moved at step 20c from its old
    facts and launch modules: info.py, files.py, transcript.py (its calls, items, tools), record.py (its record of a session),
    terminal.py (its screen), launcher.py (one run of it), calls.py (its adaptor, adaptor.py, and its hook, hook.py, by
    name)

Its quirks, each in its place: it picks its thread's id at its first call, so a session the platform starts is kept
under the platform's id (`picks_session_id`: the hook's /a/<channel>/); it compacts anyway past 90% of its model's
window, and gives a model its catalog does not have a window of 272,000 -- capping a window that is set there too --
which its launch states in the hook's URL for the context manager to keep under (launcher.py's FALLBACK_WINDOW,
`harness_limit`); its own background server is left out (`--no-daemon`, where its version has it); its sandbox keeps
a command from reaching this machine's own addresses, so what an agent runs to reach the platform (`galaxia actors`, the
apps) says to run with escalated permissions (galaxia/cli/actors.py, galaxia/cli/pylib/agapps.py, and the context manager's
own instructions: galaxia/agents/context/policies/proactive_context_manager/core/prompts.py)."""


from ..base import Harness
from .calls import CodexCalls
from .files import CodexFiles
from .info import CodexInfo
from .launcher import CodexLauncher
from .record import CodexRecord
from .terminal import CodexTerminal
from .transcript import CodexTranscript


class Codex(CodexLauncher, CodexTerminal, CodexRecord, CodexTranscript, CodexFiles, CodexCalls, CodexInfo, Harness):
    """Its parts together, each of its own module (DESIGN.md, "Step 20c": the harness one plugin)."""
