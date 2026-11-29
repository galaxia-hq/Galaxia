"""Claude Code (`claude`): its class, everything of it Galaxia knows.

    facts.py    what it is: its calls (the Anthropic Messages API), pieces, tools, its record of a session, its screen
    adaptor.py  its messages as the context manager's events, and the context back as messages
    hook.py     the context manager as its hook, in its hook server; its tokens counted by Anthropic's count_tokens
    launch.py   one run of it: its API pointed at its hook server, its limit asked of it (/context), its session

Its quirks, each in its place: it refuses `--session-id` for a session it has a record of already, even one closed
before its first call ("Session ID ... is already in use"; facts.py's `record_path`, which the runtime asks before it
starts one: galaxia/agents/runtime/sessions.py's `resumes`); it can show a menu as it starts, before its message box (a
folder's access, an update: facts.py's MENU_FOOT, `menu_shown`); a session's name (`/rename`) shows in its message
box's top rule, which is still its box (facts.py's `box`); it compacts by itself at its auto-compact window less its
buffer, which its launch asks it and states in the hook's URL for the context manager to keep under (launch.py's
`harness_limit`); it turns tool search off and says what each call is only to a first-party host unless told
(launch.py: ENABLE_TOOL_SEARCH, CLAUDE_CODE_GATEWAY_HINT_HEADERS)."""

from typing import Any, Dict, List

from .facts import ClaudeCode


class Claude(ClaudeCode):
    """Claude Code as Galaxia runs it: its facts (ClaudeCode), its adaptor and hook by name, its settings' defaults, its
    launch."""
    adaptor = "galaxia.agents.harnesses.claude.adaptor:ClaudeAdaptor"
    hook = "galaxia.agents.harnesses.claude.hook:ClaudeContextManager"
    #: the variables its launch points at its hook server: one the platform's own environment has, pointing at a hook
    #: server, is its session's, not to be passed on (galaxia/agents/runtime/launch.py's `agent_env`)
    hooked_env = ("ANTHROPIC_BASE_URL",)
    defaults = {"command": ["claude"], "upstream": "", "port": 4113, "log_dir": "", "trace_root": "",
                "system_messages": "", "env": {}, "permission_hook": True}
    setting_notes = {
        "command": "the Claude Code to run",
        "upstream": "where its API calls go (\"\": ANTHROPIC_BASE_URL as set, else Anthropic's)",
        "port": "the first port a hook server tries",
        "log_dir": "if set, each request the hook changed, before and after",
        "trace_root": "if set, every model call there: the request as the model got it, and its answer",
        "system_messages": "\"keep\" / \"user\" for every request (\"\": chosen by each request's model)",
        "env": "extra environment for Claude Code (and nothing else)",
        "permission_hook": "its permission prompts reported to the platform as they are asked",
    }

    def launch(self, run, settings: Dict[str, Any], home: str):
        from . import launch
        return launch.launch(self, run, settings, home)

    def describe(self, settings: Dict[str, Any], env: Dict[str, str]) -> List[str]:
        from . import launch
        return launch.describe(settings, env)
