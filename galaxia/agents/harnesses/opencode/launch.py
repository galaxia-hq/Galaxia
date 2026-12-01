"""(Kept as it was before step 20c, for an agent service started before it: in the window between the update and
its restart it imports this module at its first launch of the harness, its facts.py and base.py the old ones
it has loaded -- launcher.py, the parts, cannot load beside those. Nothing else imports it; deleted at step 21.)

How opencode is started (its class's `launch`, for `ag opencode ...`): opencode, with the context manager's
plugin (setup.ts, beside this) added for this run through
OPENCODE_CONFIG_CONTENT, a config opencode merges over its own -- its other
plugins, its configs and their files stay as they are. opencode drops a
plugin named twice, keeping the last -- this one, merged after your global
and project configs -- so a config that loads this one already is no matter
(though options given it there give way to ag's). The group is the
plugin's `gatherer` option.
An OPENCODE_CONFIG_CONTENT of your own is kept, the plugin added to it.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..launching import Launch, LaunchError, Run

PLUGIN = Path(__file__).resolve().with_name("setup.ts").as_uri()     # opencode's setup


def config_content(existing: str = "", group: Optional[str] = None) -> str:
    """OPENCODE_CONFIG_CONTENT: the one given (if any), with the plugin -- and
    the group as its `gatherer` option."""
    try:
        cfg = json.loads(existing) if existing.strip() else {}
    except ValueError as exc:
        raise LaunchError(f"OPENCODE_CONFIG_CONTENT is not JSON ag can add to: {exc}") from exc
    if not isinstance(cfg, dict):
        raise LaunchError("OPENCODE_CONFIG_CONTENT is not a JSON object")
    plugins = [p for p in cfg.get("plugin") or [] if (p[0] if isinstance(p, list) and p else p) != PLUGIN]
    plugins.append([PLUGIN, {"gatherer": group}] if group else PLUGIN)
    return json.dumps({**cfg, "plugin": plugins})


def launch(h, run: Run, settings: Dict[str, Any], home: str) -> Launch:
    given = run.env.get("OPENCODE_CONFIG_CONTENT", "")
    env = {**run.env, "OPENCODE_CONFIG_CONTENT": config_content(given, run.group)}
    if run.adaptor:
        env["GALAXIA_ADAPTOR"] = run.adaptor                                           # setup.ts loads it
    return Launch([*run.command, *run.args], env)


def describe(settings: Dict[str, Any], env: Dict[str, str]) -> List[str]:
    return [f"plugin: {PLUGIN} (OPENCODE_CONFIG_CONTENT)"]
