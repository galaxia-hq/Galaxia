"""OpenCode (`opencode`): its class. OpenCode runs the context manager inside itself, its TypeScript plugin here --
setup.ts (the plugin it loads), context_manager.ts (its hook), adaptor.ts, to_events.ts and to_messages.ts -- so it has
no hook server; known to the rest by its name and look alone (facts.py).

    launch.py   one run of it: the plugin added through OPENCODE_CONFIG_CONTENT, its group the plugin's option"""

from typing import Any, Dict, List

from .facts import OpenCode


class Opencode(OpenCode):
    """OpenCode as Galaxia runs it: its look (facts.py), its adaptor by name, its settings' defaults, its launch."""
    adaptor = "galaxia/agents/harnesses/opencode/adaptor.ts:OpencodeAdaptor"
    defaults = {"command": ["opencode"], "env": {}}
    setting_notes = {"command": "the opencode to run", "env": "extra environment for opencode"}
    environment = (("AG_OPENCODE_TIMEOUT_MS", "300000", "How long a model call waits for the Gatherer."),
                   ("AG_OPENCODE_COMPACTION", "off", "`allow`: keep OpenCode's own compaction on."))

    def launch(self, run, settings: Dict[str, Any], home: str):
        from . import launch
        return launch.launch(self, run, settings, home)

    def describe(self, settings: Dict[str, Any], env: Dict[str, str]) -> List[str]:
        from . import launch
        return launch.describe(settings, env)
