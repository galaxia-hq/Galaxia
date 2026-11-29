"""Antigravity's CLI (`agy`, the harness "antigravity"): its class, everything of it Galaxia knows.

    facts.py    what it is: its calls (the Gemini API), contents, tools, its record of a conversation, its screen
    adaptor.py  its contents as the context manager's events, and the context back as contents
    hook.py     the context manager as its hook, in its hook server; its tokens counted by Gemini's countTokens
    launch.py   one run of it: on its Gemini API route, pointed at its hook server; its instructions and directory kept

Its quirks, each in its place: it compacts by itself once its count reaches 256,000 tokens, whatever its model's window
and with nothing to turn it off -- its class's OWN_LIMIT, stated in the hook's URL (launch.py) for the context manager
to keep under, as Claude Code's and codex's are; it picks its conversation's id at its first call (`picks_session_id`,
the hook's /a/<channel>/); in a folder it does not trust yet it has no workspace, and names no directory in its calls
-- which once made a second actor of the run's first call -- so its launch keeps the run's directory for its hook
(launch.py's `keep`, hook.py's `Told`); Esc writes the step under way as CANCELED in its record (facts.py's
STATUS_CANCELED: the turn ends there); it has no option for added instructions, so its launch takes
`--append-system-prompt` out and its hook adds them to each call."""

from typing import Any, Dict, List

from .facts import Antigravity


class Agy(Antigravity):
    """agy as Galaxia runs it: its facts (Antigravity), its adaptor and hook by name, its settings' defaults, its
    launch."""
    adaptor = "galaxia.agents.harnesses.agy.adaptor:AntigravityAdaptor"
    hook = "galaxia.agents.harnesses.agy.hook:AntigravityContextManager"
    hooked_env = ("GOOGLE_GEMINI_BASE_URL",)
    #: Where it compacts by itself (agy 1.4.12, measured): its count of a conversation -- the last call's
    #: promptTokenCount and its own estimate of what came since -- at 256,000 tokens, its model's window (1,048,576)
    #: whatever; no setting or variable changes it.
    OWN_LIMIT = 256_000
    defaults = {"command": ["agy"], "port": 4213, "env": {}}
    setting_notes = {
        "command": "Antigravity's CLI, run on its Gemini API route (needs GEMINI_API_KEY)",
        "port": "the first port a hook server tries",
        "env": "extra environment for agy (and nothing else)",
    }

    def launch(self, run, settings: Dict[str, Any], home: str):
        from . import launch
        return launch.launch(self, run, settings, home)
