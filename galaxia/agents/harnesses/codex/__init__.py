"""Codex (`codex`): its class, everything of it Galaxia knows.

    facts.py    what it is: its calls (the Responses API), items, tools, its rollout of a thread, its screen
    adaptor.py  its items as the context manager's events, and the context back as items
    hook.py     the context manager as its hook, in its hook server; its tokens counted as OpenAI reports them
    launch.py   one run of it: its provider pointed at its hook server, its own compaction off, its limit, its thread

Its quirks, each in its place: it picks its thread's id at its first call, so a session the platform starts is kept
under the platform's id (`picks_session_id`: the hook's /a/<channel>/); it compacts anyway past 90% of its model's
window, and gives a model its catalog does not have a window of 272,000 -- capping a window that is set there too --
which its launch states in the hook's URL for the context manager to keep under (launch.py's FALLBACK_WINDOW,
`harness_limit`); its own background server is left out (`--no-daemon`, where its version has it); its sandbox keeps
a command from reaching this machine's own addresses, so what an agent runs to reach the platform (`ag actors`, the
apps) says to run with escalated permissions (ag/cli/actors.py, ag/cli/pylib/agapps.py, and the context manager's
own instructions: ag/ag_policies/proactive_context_manager/core/prompts.py)."""

from typing import Any, Dict, List

from .facts import Codex as CodexFacts


class Codex(CodexFacts):
    """Codex as Galaxia runs it: its facts, its adaptor and hook by name, its settings' defaults, its launch."""
    adaptor = "galaxia.agents.harnesses.codex.adaptor:CodexAdaptor"
    hook = "galaxia.agents.harnesses.codex.hook:CodexContextManager"
    hooked_env = ("CODEX_OSS_BASE_URL",)      # (an OSS provider's: the others' base_url is a `-c` of its command line)
    defaults = {"command": ["codex"], "provider": "", "port": 4013, "log_dir": "", "env": {}}
    setting_notes = {
        "command": "the command that runs the harness",
        "provider": "the model provider to hook (\"\": the one codex would use)",
        "port": "the first port a hook server tries",
        "log_dir": "if set, each request the hook changed, before and after",
        "env": "extra environment for this harness only",
    }
    environment = (("AG_CODEX_AG_ROLE", "developer", "`user`: send the Gatherer's messages to Codex as user "
                                                     "messages instead of developer messages."),)

    def launch(self, run, settings: Dict[str, Any], home: str):
        from . import launch
        return launch.launch(self, run, settings, home)

    def describe(self, settings: Dict[str, Any], env: Dict[str, str]) -> List[str]:
        from . import launch
        return launch.describe(settings, env)
