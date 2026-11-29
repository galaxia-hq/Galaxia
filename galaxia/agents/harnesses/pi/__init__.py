"""Pi (`pi`, pi.dev): its class. Pi runs the context manager inside itself, its TypeScript plugin here -- setup.ts (the
extension it loads; this repository's root package.json names it), context_manager.ts (its hook), adaptor.ts,
to_events.ts and to_messages.ts -- so it has no hook server; known to the rest by its name and look alone (facts.py).

    launch.py   one run of it: the extension loaded by `-e` (unless pi's settings install it), its group a flag"""

from typing import Any, Dict, List

from .facts import Pi as PiFacts


class Pi(PiFacts):
    """Pi as Galaxia runs it: its look (facts.py), its adaptor by name, its settings' defaults, its launch."""
    adaptor = "galaxia/agents/harnesses/pi/adaptor.ts:PiAdaptor"
    defaults = {"command": ["pi"], "env": {}}
    setting_notes = {"command": "the pi to run", "env": "extra environment for pi"}
    environment = (("AG_PI_TIMEOUT_MS", "300000", "How long a model call waits for the Gatherer."),
                   ("AG_PI_COMPACTION", "off", "`allow`: keep Pi's own compaction on."))

    def launch(self, run, settings: Dict[str, Any], home: str):
        from . import launch
        return launch.launch(self, run, settings, home)

    def describe(self, settings: Dict[str, Any], env: Dict[str, str]) -> List[str]:
        from . import launch
        return launch.describe(settings, env)
